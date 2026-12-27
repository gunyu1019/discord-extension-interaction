"""MIT License

Copyright (c) 2021 gunyu1019

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

# Passes received components and modals to who waits for them, the handlers or the events.

import asyncio
import inspect
import logging
import re
import weakref
from collections.abc import Callable, Collection
from typing import Any

import discord

from ._types import _Coroutine
from .component_events import (
    CustomId,
    DetectComponent,
    DetectHandler,
    DetectModal,
    _is_custom_id,
)
from .contexts import ComponentsContext, InteractionContext, ModalSubmitContext
from .errors import CheckFailure
from .utils import remove_registration

__all__ = []


log = logging.getLogger(__name__)


def _match_custom_id(
    custom_id: str, accepted: Collection[CustomId]
) -> tuple[bool, re.Match[str] | None]:
    """Whether one of ``accepted`` matches, and the match object if it is a pattern."""
    if custom_id in accepted:
        return True, None
    for pattern in accepted:
        if isinstance(pattern, re.Pattern):
            match = pattern.fullmatch(custom_id)
            if match is not None:
                return True, match
    return False, None


class _Waiter:
    """Someone who waits for one interaction."""

    def __init__(
        self,
        future: asyncio.Future,
        custom_ids: Collection[CustomId] | None,
        check: Callable[[Any], bool] | None,
    ):
        self.future = future
        self.custom_ids = custom_ids  # ``None`` for every custom ID
        self.check = check
        self.coroutine: weakref.ref | None = None

    @property
    def is_waiting(self) -> bool:
        if self.future.done():
            return False
        # A coroutine that was closed or dropped before its first step never got the
        # chance to clean up, e.g. when its task was cancelled right away.
        coroutine = self.coroutine()
        return coroutine is not None and coroutine.cr_frame is not None

    def offer(self, ctx: InteractionContext) -> bool:
        """Hand over the interaction. Returns whether the waiter took it."""
        if not self.is_waiting:
            return False
        if self.custom_ids is not None:
            matched, ctx.custom_id_match = _match_custom_id(
                ctx.custom_id, self.custom_ids
            )
            if not matched:
                return False

        try:
            accepted = self.check is None or self.check(ctx)
        except Exception as error:
            if isinstance(error, StopIteration):
                # A future does not take a StopIteration.
                cause = error
                error = RuntimeError("The check raised StopIteration.")
                error.__cause__ = cause
            if not self.future.done():
                self.future.set_exception(error)
            accepted = False

        # The check may have cancelled the waiter.
        if accepted and not self.future.done():
            self.future.set_result(ctx)
            return True
        ctx.custom_id_match = None
        return False


class CustomIdRouter:
    """Finds the one place that handles an interaction with a ``custom_id``.

    The stages, in this order:

    1. waiters for certain custom IDs, 2. waiters for any custom ID,
    3. all handlers with exactly this custom ID,
    4. the first registered handler whose pattern matches.

    Waiters of one stage are asked in the order in which waiting started. The match
    object of a pattern is set as ``ctx.custom_id_match`` for whoever gets the
    context, ``None`` if there is none.

    Parameters
    ----------
    client: discord.Client
        The client that received the interactions.
    event: str
        The prefix of the ``_complete`` and ``_error`` events of the handlers.
    """

    def __init__(self, client, event: str):
        self._client = client
        self._event = event
        # In the order of registration, which decides between patterns.
        self._handlers: list[DetectHandler] = []
        self._waiters: list[_Waiter] = []
        # The event loop only keeps weak references to tasks.
        self._tasks: set[asyncio.Task] = set()

    # Handlers
    def add_handler(self, handler: DetectHandler) -> None:
        self._handlers.append(handler)
        self._client._record_registration(
            lambda: remove_registration(self._handlers, handler)
        )

    def remove_handler(
        self, custom_id: CustomId, handler: DetectHandler | None = None
    ) -> None:
        """Remove ``handler``, or every handler of the custom ID.

        Raises :exc:`KeyError` if there is no handler for the custom ID.
        """
        registered = self.handlers[custom_id]
        if handler is None:
            for x in registered:
                remove_registration(self._handlers, x)
        elif any(x is handler for x in registered):
            remove_registration(self._handlers, handler)

    @property
    def handlers(self) -> dict[CustomId, list[DetectHandler]]:
        """A copy of the registered handlers, by custom ID."""
        result = {}
        for handler in self._handlers:
            result.setdefault(handler.custom_id, []).append(handler)
        return result

    def find_handlers(
        self, ctx: InteractionContext
    ) -> tuple[list[DetectHandler], re.Match[str] | None]:
        """The handlers to run (stage 3 or 4), and the match object of stage 4."""
        candidates = [x for x in self._handlers if x.accepts(ctx)]
        exact = [x for x in candidates if x.custom_id == ctx.custom_id]
        if exact:
            return exact, None
        for handler in candidates:
            matched, match = _match_custom_id(ctx.custom_id, (handler.custom_id,))
            if matched:
                return [handler], match
        return [], None

    async def run_handlers(self, ctx: InteractionContext) -> bool:
        """Stages 3 and 4. Returns whether there was a handler, even if it failed.

        Each handler dispatches its own ``_complete`` or ``_error`` event. An error
        also reaches ``on_error`` and does not stop the other handlers.
        """
        handlers, ctx.custom_id_match = self.find_handlers(ctx)
        for handler in handlers:
            try:
                await handler.callback(ctx)
            except Exception as error:
                self.dispatch_error(ctx, error)
            else:
                self._client._connection.dispatch(f"{self._event}_complete", ctx)
        return bool(handlers)

    def dispatch_error(self, ctx: InteractionContext, error: Exception) -> None:
        """Dispatch the ``_error`` event, then pass the error to ``client.on_error``."""
        self._client._connection.dispatch(f"{self._event}_error", ctx, error)

        async def fail(_):
            raise error

        # What discord.py runs event listeners with. Unlike dispatch(), this also works
        # for a client that is not logged in, which an ``inline_handler`` can have.
        task = asyncio.create_task(
            self._client._run_event(fail, f"detect_{self._event}", ctx)
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    # Waiters
    def wait(
        self,
        custom_id: CustomId | Collection[CustomId] | None = None,
        check: Callable[[Any], bool] | None = None,
        timeout: float | None = None,
    ) -> _Coroutine[Any]:
        """Wait for an interaction.

        Not a coroutine function: the waiter is registered by the call, and gone once
        the returned coroutine ends for whatever reason.

        Parameters
        ----------
        custom_id
            ``None`` waits for any custom ID (stage 2).
        check
            A synchronous predicate. ``False`` passes the interaction on. If it raises,
            the exception goes to this waiter and the interaction is passed on.
        timeout
            Seconds until :exc:`asyncio.TimeoutError`, counted from the first await.
        """
        custom_ids = None
        if custom_id is not None:
            if isinstance(custom_id, (list, tuple, set, frozenset)):
                custom_ids = tuple(custom_id)
            else:
                custom_ids = (custom_id,)
            if not all(map(_is_custom_id, custom_ids)):
                raise TypeError(
                    "custom_id must be a str, a compiled str pattern or a list of them."
                )
        if inspect.iscoroutinefunction(check):
            raise TypeError("check must not be a coroutine function.")

        waiter = _Waiter(self._client.loop.create_future(), custom_ids, check)

        async def wait():
            future = waiter.future
            try:
                return await asyncio.wait_for(future, timeout)
            except asyncio.TimeoutError:
                # Since Python 3.12 a result that arrives together with the timeout is
                # dropped, but nobody else would handle that interaction any more.
                if future.done() and not future.cancelled():
                    return future.result()
                raise
            finally:
                if waiter in self._waiters:
                    self._waiters.remove(waiter)

        coroutine = wait()
        waiter.coroutine = weakref.ref(coroutine)
        self._waiters = [x for x in self._waiters if x.is_waiting]
        self._waiters.append(waiter)
        return coroutine

    def has_waiter(self, custom_id: str) -> bool:
        """Whether a waiter would be asked about the custom ID."""
        return any(
            waiter.is_waiting
            and (
                waiter.custom_ids is None
                or _match_custom_id(custom_id, waiter.custom_ids)[0]
            )
            for waiter in self._waiters
        )

    def give_to_waiter(self, ctx: InteractionContext) -> bool:
        """Stages 1 and 2. Returns whether a waiter took the interaction."""
        ctx.custom_id_match = None
        specific = [x for x in self._waiters if x.custom_ids is not None]
        anything = [x for x in self._waiters if x.custom_ids is None]
        return any(waiter.offer(ctx) for waiter in specific + anything)


class ComponentEventMixin:
    """Handles received components and modals.

    Attributes
    ----------
    ignore_component_custom_id: list[Union[str, re.Pattern]]
        Components that are handled in another way: ``on_components_cancelled`` is not
        dispatched for them. A pattern has to match the whole custom ID.
    """

    ignore_component_custom_id: list[CustomId]

    def _init_component_events(self) -> None:
        self._component_router = CustomIdRouter(self, "component")
        self._modal_router = CustomIdRouter(self, "modal")
        self.ignore_component_custom_id = []

    def add_detect_component(self, detect_component: DetectComponent, _parent=None):
        """Register a :func:`detect_component` handler.

        The handler receives components with its ``custom_id`` that are not received by
        :meth:`wait_for_component`.

        Parameters
        ----------
        detect_component: DetectComponent
            The handler to register.
        """
        # ``_parent`` is the cog that the function belongs to.
        if _parent is not None:
            detect_component.cog = _parent
        self._component_router.add_handler(detect_component)

    def get_detect_component(self) -> dict[CustomId, list[DetectComponent]]:
        """Get all registered :func:`detect_component` handlers.

        Returns
        -------
        dict[Union[str, re.Pattern], list[DetectComponent]]
            The handlers by ``custom_id``. Changes to the dictionary have no effect on
            the registration.
        """
        return self._component_router.handlers

    def remove_detect_component(
        self, custom_id: CustomId, detect_component: DetectComponent = None
    ):
        """Remove a :func:`detect_component` handler.

        Parameters
        ----------
        custom_id : Union[str, re.Pattern]
            The ``custom_id`` with which the handler was registered.
        detect_component : Optional[DetectComponent]
            The handler to remove. If omitted, all handlers of the ``custom_id`` are
            removed.

        Raises
        ------
        KeyError
            No handler is registered for the ``custom_id``.
        """
        self._component_router.remove_handler(custom_id, detect_component)

    def wait_for_component(
        self, custom_id: CustomId | Collection[CustomId], check=None, timeout=None
    ) -> _Coroutine[ComponentsContext]:
        """Wait until a component with the specified ``custom_id`` is used.

        The return value must be awaited. The waiting starts with the call of the
        method, not with ``await``. The received component is not passed on to
        :func:`detect_component` handlers or other waiting functions.

        Parameters
        ----------
        custom_id : Union[str, re.Pattern, Collection[Union[str, re.Pattern]]]
            The ``custom_id`` to wait for. If a list, tuple or set is specified, the
            first used component is returned. The value is case-sensitive. A pattern
            must match the entire ``custom_id``, and the match object is available as
            ``custom_id_match`` of the returned context.
        check : Optional[Callable[[ComponentsContext], bool]]
            A function that checks whether to accept the component. It must not be a
            coroutine function. If it returns ``False``, the component is passed on to
            the next handler.
        timeout : Optional[float]
            The maximum time to wait in seconds. If omitted, there is no limit.

        Returns
        -------
        ComponentsContext
            The context of the component.

        Raises
        ------
        asyncio.TimeoutError
            The component was not used within the ``timeout``.
        TypeError
            ``custom_id`` is neither a string nor a pattern, or ``check`` is a coroutine
            function.
        """
        if custom_id is None:
            raise TypeError("Use wait_for_global_component to wait for any custom_id.")
        return self._component_router.wait(custom_id, check, timeout)

    def wait_for_global_component(
        self, check=None, timeout=None
    ) -> _Coroutine[ComponentsContext]:
        """Wait until any component is used, regardless of its ``custom_id``.

        The return value must be awaited. Components are passed to
        :meth:`wait_for_component` first.

        Parameters
        ----------
        check : Optional[Callable[[ComponentsContext], bool]]
            A function that checks whether to accept the component. It must not be a
            coroutine function. If it returns ``False``, the component is passed on to
            the next handler.
        timeout : Optional[float]
            The maximum time to wait in seconds. If omitted, there is no limit.

        Returns
        -------
        ComponentsContext
            The context of the component.

        Raises
        ------
        asyncio.TimeoutError
            No component was used within the ``timeout``.
        TypeError
            ``check`` is a coroutine function.
        """
        return self._component_router.wait(None, check, timeout)

    def add_detect_modal(self, detect_modal: DetectModal, _parent=None):
        """Register a :func:`detect_modal` handler.

        The handler receives modals with its ``custom_id`` that are not received by
        :meth:`wait_for_modal`.

        Parameters
        ----------
        detect_modal: DetectModal
            The handler to register.
        """
        # ``_parent`` is the cog that the function belongs to.
        if _parent is not None:
            detect_modal.cog = _parent
        self._modal_router.add_handler(detect_modal)

    def get_detect_modal(self) -> dict[CustomId, list[DetectModal]]:
        """Get all registered :func:`detect_modal` handlers.

        Returns
        -------
        dict[Union[str, re.Pattern], list[DetectModal]]
            The handlers by ``custom_id``. Changes to the dictionary have no effect on
            the registration.
        """
        return self._modal_router.handlers

    def remove_detect_modal(
        self, custom_id: CustomId, detect_modal: DetectModal = None
    ):
        """Remove a :func:`detect_modal` handler.

        Parameters
        ----------
        custom_id : Union[str, re.Pattern]
            The ``custom_id`` with which the handler was registered.
        detect_modal : Optional[DetectModal]
            The handler to remove. If omitted, all handlers of the ``custom_id`` are
            removed.

        Raises
        ------
        KeyError
            No handler is registered for the ``custom_id``.
        """
        self._modal_router.remove_handler(custom_id, detect_modal)

    def wait_for_modal(
        self, custom_id: CustomId | Collection[CustomId], check=None, timeout=None
    ) -> _Coroutine[ModalSubmitContext]:
        """Wait until a modal with the specified ``custom_id`` is submitted.

        The return value must be awaited. The waiting starts with the call of the
        method, not with ``await``. The received modal is not passed on to
        :func:`detect_modal` handlers or ``on_modal``. A modal is passed, in this order,
        to a waiting function, to the handlers with an identical ``custom_id``, to the
        first registered handler with a matching pattern, and to ``on_modal``.

        Parameters
        ----------
        custom_id : Union[str, re.Pattern, Collection[Union[str, re.Pattern]]]
            The ``custom_id`` to wait for, or a list, tuple or set of them. The value is
            case-sensitive. A pattern must match the entire ``custom_id``, and the match
            object is available as ``custom_id_match`` of the returned context.
        check : Optional[Callable[[ModalSubmitContext], bool]]
            A function that checks whether to accept the modal. It must not be a
            coroutine function. If it returns ``False``, the modal is passed on to the
            next handler.
        timeout : Optional[float]
            The maximum time to wait in seconds. If omitted, there is no limit.

        Returns
        -------
        ModalSubmitContext
            The context of the submitted modal.

        Raises
        ------
        asyncio.TimeoutError
            The modal was not submitted within the ``timeout``, including if the user
            closed it.
        TypeError
            ``custom_id`` is neither a string nor a pattern, or ``check`` is a coroutine
            function.
        """
        if custom_id is None:
            raise TypeError("wait_for_modal() needs a custom_id.")
        return self._modal_router.wait(custom_id, check, timeout)

    async def process_components(self, component: ComponentsContext) -> bool:
        """Execute the :func:`detect_component` handlers of a component.

        Called by the client for each received component that was not received by a
        waiting function. :meth:`can_run` is checked first.

        Parameters
        ----------
        component : ComponentsContext
            The context of the component.

        Returns
        -------
        bool
            Whether the component was handled, including rejections and errors.
        """
        if not await self._can_run_component(component):
            return True
        return await self._component_router.run_handlers(component)

    async def _can_run_component(self, ctx: ComponentsContext) -> bool:
        """Ask :meth:`can_run`, and dispatch the matching event if it rejects."""
        try:
            if not await self.can_run(ctx):
                raise CheckFailure("The global check functions failed.")
        except CheckFailure as error:
            self._connection.dispatch("component_permission_error", ctx, error)
        except Exception as error:
            self._component_router.dispatch_error(ctx, error)
        else:
            return True
        return False

    def _is_ignored_component(self, custom_id: str) -> bool:
        ignored = self.ignore_component_custom_id
        if _is_custom_id(ignored):
            ignored = (ignored,)
        return _match_custom_id(custom_id, ignored)[0]

    def _inspect_component(self, interaction: discord.Interaction) -> bool:
        """Whether a ``discord.ui`` View or DynamicItem handles the component.

        Not a coroutine: the callback of a ``discord.ui.View`` may unregister the
        View before :meth:`_receive_component` runs, so whatever depends on
        discord.py's view store has to be read here. An exception raised here would
        reach the gateway connection.

        This follows ``ViewStore.dispatch_view`` of discord.py, which has no public
        way to ask. The result is passed on to :meth:`_receive_component`.
        """
        try:
            store = self._connection._view_store
            custom_id = interaction.data["custom_id"]
            message = interaction.message
            if message is not None and any(
                pattern.fullmatch(custom_id) for pattern in store._dynamic_items
            ):
                return True

            key = (interaction.data["component_type"], custom_id)
            item = None
            if message is not None:
                item = store._views.get(message.id, {}).get(key)
            if item is None:
                item = store._views.get(None, {}).get(key)
            if item is None or item.view is None or item.view.is_finished():
                return False
            # ``None`` in a View that was created without a running event loop.
            # discord.py drops the interactions of such a View.
            return getattr(item.view, "_BaseView__stopped", True) is not None
        except Exception:
            log.warning(
                "Could not find out if a View handles a component. "
                "This version of discord.py may not be supported.",
                exc_info=True,
            )
            return False

    async def _receive_component(
        self, ctx: ComponentsContext, inspected: bool | None = None
    ) -> None:
        """Everything that happens for a component the client received.

        ``inspected`` is the result of :meth:`_inspect_component`, or ``None`` if the
        interaction was not received through ``dispatch()``.
        """
        router = self._component_router
        ctx.custom_id_match = None

        # Someone else answers it. Only who asked for this component gets it as well.
        handled = bool(inspected) or self._is_ignored_component(ctx.custom_id)
        if (
            not handled
            or router.has_waiter(ctx.custom_id)
            or router.find_handlers(ctx)[0]
        ):
            if not await self._can_run_component(ctx):
                handled = True
            elif router.give_to_waiter(ctx) or await router.run_handlers(ctx):
                handled = True

        self._connection.dispatch("components", ctx)
        if not handled:
            self._connection.dispatch("components_cancelled", ctx)

    def _inspect_modal(self, interaction: discord.Interaction) -> bool:
        """Whether a ``discord.ui.Modal`` handles the submission.

        The same as :meth:`_inspect_component` for ``ViewStore.dispatch_modal``: the
        modal is unregistered once its ``on_submit`` is done.
        """
        try:
            return interaction.data["custom_id"] in self._connection._view_store._modals
        except Exception:
            log.warning(
                "Could not find out if a discord.ui.Modal handles a submission. "
                "This version of discord.py may not be supported.",
                exc_info=True,
            )
            return False

    async def _receive_modal(
        self, ctx: ModalSubmitContext, inspected: bool | None = None
    ) -> None:
        """Everything that happens for a modal the client received.

        ``inspected`` is the result of :meth:`_inspect_modal`, or ``None`` if the
        interaction was not received through ``dispatch()``.
        """
        router = self._modal_router
        if router.give_to_waiter(ctx) or await router.run_handlers(ctx):
            return
        if not inspected:
            self._connection.dispatch("modal", ctx)
