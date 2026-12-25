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

import asyncio
import inspect
import logging
import re
import weakref
from collections.abc import Callable, Collection
from typing import Any

import discord
from discord.ext import commands

from ._extension import remove_registration
from ._types import _Coroutine
from .base import Components
from .decorator_command import BaseCore
from .interaction import ComponentsContext, InteractionContext, ModalSubmitContext

__all__ = ["DetectComponent", "detect_component", "DetectModal", "detect_modal"]

log = logging.getLogger(__name__)

CustomId = str | re.Pattern[str]


def _is_custom_id(value: Any) -> bool:
    return isinstance(value, str) or (
        isinstance(value, re.Pattern) and isinstance(value.pattern, str)
    )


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


class DetectHandler(BaseCore):
    """A function that handles the interactions with a ``custom_id``."""

    def __init__(self, func, custom_id: CustomId):
        if not _is_custom_id(custom_id):
            raise TypeError("custom_id must be a str or a compiled str pattern.")
        self.custom_id = custom_id
        super().__init__(func=func)

    def accepts(self, ctx: InteractionContext) -> bool:
        """Conditions other than the ``custom_id``. ``False`` means no match."""
        return True


class DetectComponent(DetectHandler):
    def __init__(
        self, func, custom_id: CustomId, component_type: type[Components] = None
    ):
        self.type = component_type
        if component_type is not None and not isinstance(self.type_id, int):
            raise TypeError("component_type must be a component class.")
        super().__init__(func=func, custom_id=custom_id)

    @property
    def type_id(self) -> int | None:
        return getattr(self.type, "TYPE", None)

    def accepts(self, ctx: ComponentsContext) -> bool:
        return self.type is None or self.type_id == ctx.component_type


def detect_component(
    cls: classmethod = None,
    custom_id: CustomId = None,
    component_type: type[Components] = None,
):
    """A decorator that transforms a function into a :class:`.DetectComponent`

    ``on_component_complete`` or ``on_component_error`` follow the function. An error
    also reaches :meth:`discord.Client.on_error`.

    Parameters
    ----------
    cls
        The class to construct with.
        You usually don't change ``cls``.
    custom_id: Optional[Union[str, re.Pattern]]
        The custom id for detect component. Defaults to the name of the function.
        A pattern has to match the whole custom id; the function reads the match from
        ``ctx.custom_id_match``.
    component_type: Optional[Type[Components]]
        The component class to detect, e.g. :class:`.Button`. Defaults to every class.
    """
    if cls is None:
        cls = DetectComponent

    def decorator(func):
        _function = func
        if isinstance(func, staticmethod):
            _function = func.__func__

        if not inspect.iscoroutinefunction(_function):
            raise TypeError("Detect Component function must be a coroutine function.")

        new_cls = cls(
            func=_function,
            custom_id=custom_id or _function.__name__,
            component_type=component_type,
        )
        return new_cls

    return decorator


class DetectModal(DetectHandler):
    """A function that handles the submissions of a modal."""


def detect_modal(custom_id: CustomId = None, *, cls: type[DetectModal] = None):
    """A decorator that transforms a function into a :class:`.DetectModal`

    Register the result with :meth:`Client.add_detect_modal`. A submission that the
    function handles does not dispatch ``on_modal``, so a
    ``client.wait_for("modal")`` does not receive it either: that waits for the
    submissions nobody else handles. ``on_modal_complete`` or ``on_modal_error``
    follow the function. An error also reaches :meth:`discord.Client.on_error`.
    :meth:`Client.can_run` is not asked.

    Parameters
    ----------
    custom_id: Optional[Union[str, re.Pattern]]
        The custom id of the modal. Defaults to the name of the function.
        A pattern has to match the whole custom id; the function reads the match from
        ``ctx.custom_id_match``.
    cls
        The class to construct with. You usually don't change ``cls``.
    """
    if cls is None:
        cls = DetectModal

    def decorator(func):
        _function = func
        if isinstance(func, staticmethod):
            _function = func.__func__

        if not inspect.iscoroutinefunction(_function):
            raise TypeError("Detect Modal function must be a coroutine function.")

        return cls(func=_function, custom_id=custom_id or _function.__name__)

    return decorator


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
        """Register for the detect_component event.

        When the user presses a specific button or makes a selection,
        the appropriate detect_component event for the custom_id is called.

        Parameters
        ----------
        detect_component: DetectComponent
            Coroutine functions that are called when a button is pressed or a selection is made.
        _parent
            These parameters is used for cog.
        """
        if _parent is not None:
            detect_component.cog = _parent
        self._component_router.add_handler(detect_component)
        return

    def get_detect_component(self) -> dict[CustomId, list[DetectComponent]]:
        """Get all of detect_components

        Returns
        -------
        dict[Union[str, re.Pattern], list[DetectComponent]]
            A copy of the registered functions by custom_id.
        """
        return self._component_router.handlers

    def remove_detect_component(
        self, custom_id: CustomId, detect_component: DetectComponent = None
    ):
        """Remove detect_component function.

        If detect_component is empty, all detect_components corresponding to the custom_id are deleted.

        Parameters
        ----------
        custom_id : Union[str, re.Pattern]
            The custom_id the function was registered with.
        detect_component : Optional[DetectComponent]
            The detect_component function to delete, which defaults to None.
            If detect_component is None, delete all detect_components corresponding to custom_id.

        Raises
        ------
        KeyError
            Nothing is registered for the custom_id.
        """
        self._component_router.remove_handler(custom_id, detect_component)
        return

    def wait_for_component(
        self, custom_id: CustomId | Collection[CustomId], check=None, timeout=None
    ) -> _Coroutine[ComponentsContext]:
        """Wait for the component with the specified custom_id to be sent.

        Waiting starts with this call. The component is not passed on to a
        ``detect_component`` function or another waiter once this waiter got it.

        The ``timeout`` parameter is passed to :func:`asyncio.wait_for()`.
        Note that by default it will not time out; if it does,
        it will propagate an :exc:`asyncio.TimeoutError`, which is provided for ease of use.

        Parameters
        ----------
        custom_id : Union[str, re.Pattern, Collection[Union[str, re.Pattern]]]
            The custom ID to wait for, or a list, tuple or set of them, of which the first
            component that is used is returned. It is case sensitive.
            A pattern has to match the whole custom ID; the result has the match
            object as ``custom_id_match``.
        check : Optional[Callable[[ComponentsContext], bool]]
            A predicate to check what to wait for. It must not be a coroutine function.
            If it returns ``False``, the component goes to the next one who waits for it.
        timeout : Optional[float]
            The number of seconds to wait before timing out and raising :exc:`asyncio.TimeoutError`.

        Returns
        -------
            Returns a `ComponentsContext` that satisfies the custom_id.
        """
        if custom_id is None:
            raise TypeError("Use wait_for_global_component to wait for any custom_id.")
        return self._component_router.wait(custom_id, check, timeout)

    def wait_for_global_component(
        self, check=None, timeout=None
    ) -> _Coroutine[ComponentsContext]:
        """Unconstrained by custom_id, waits for any component_id.

        The waiters of :meth:`wait_for_component` are asked first.

        The ``timeout`` parameter is passed to :func:`asyncio.wait_for()`.
        Note that by default it will not time out; if it does,
        it will propagate an :exc:`asyncio.TimeoutError`, which is provided for ease of use.

        Parameters
        ----------
        check : Optional[Callable[[ComponentsContext], bool]]
            A predicate to check what to wait for. It must not be a coroutine function.
            If it returns ``False``, the component goes to the next one who waits for it.
        timeout : Optional[float]
            The number of seconds to wait before timing out and raising :exc:`asyncio.TimeoutError`.

        Returns
        -------
            Returns a :class:`ComponentContext` that satisfies the condition on `check`.
        """
        return self._component_router.wait(None, check, timeout)

    def add_detect_modal(self, detect_modal: DetectModal, _parent=None):
        """Register a :func:`detect_modal` function.

        It handles the submitted modals with its custom_id that no
        :meth:`wait_for_modal` takes.

        Parameters
        ----------
        detect_modal: DetectModal
            The function to call when the modal is submitted.
        _parent
            These parameters is used for cog.
        """
        if _parent is not None:
            detect_modal.cog = _parent
        self._modal_router.add_handler(detect_modal)

    def get_detect_modal(self) -> dict[CustomId, list[DetectModal]]:
        """Get all of detect_modals

        Returns
        -------
        dict[Union[str, re.Pattern], list[DetectModal]]
            A copy of the registered functions by custom_id.
        """
        return self._modal_router.handlers

    def remove_detect_modal(
        self, custom_id: CustomId, detect_modal: DetectModal = None
    ):
        """Remove detect_modal function.

        Parameters
        ----------
        custom_id : Union[str, re.Pattern]
            The custom_id the function was registered with.
        detect_modal : Optional[DetectModal]
            The function to delete. If None, delete all of the custom_id.

        Raises
        ------
        KeyError
            Nothing is registered for the custom_id.
        """
        self._modal_router.remove_handler(custom_id, detect_modal)

    def wait_for_modal(
        self, custom_id: CustomId | Collection[CustomId], check=None, timeout=None
    ) -> _Coroutine[ModalSubmitContext]:
        """Wait for the modal with the specified custom_id to be submitted.

        Waiting starts with this call. A submission this waiter takes is not passed
        on to a ``detect_modal`` function or ``on_modal``. A submission goes, in
        this order, to a waiter, to the functions with exactly its custom_id, to the
        first registered function whose pattern matches, and to ``on_modal``.

        Parameters
        ----------
        custom_id : Union[str, re.Pattern, Collection[Union[str, re.Pattern]]]
            The custom ID to wait for, or a list, tuple or set of them. It is case
            sensitive. A pattern has to match the whole custom ID; the result has
            the match object as ``custom_id_match``.
        check : Optional[Callable[[ModalSubmitContext], bool]]
            A predicate to check what to wait for. It must not be a coroutine
            function. If it returns ``False``, the submission is passed on.
        timeout : Optional[float]
            The number of seconds to wait before timing out and raising
            :exc:`asyncio.TimeoutError`.

        Returns
        -------
            Returns the context of the submission.
        """
        if custom_id is None:
            raise TypeError("wait_for_modal() needs a custom_id.")
        return self._modal_router.wait(custom_id, check, timeout)

    async def process_components(self, component: ComponentsContext) -> bool:
        """Run the ``detect_component`` callbacks registered for the component.

        The client does this on its own for every component it receives, unless a waiter
        got the component. :meth:`can_run` is asked first.

        Parameters
        ----------
        component : ComponentsContext
            The context of the component.

        Returns
        -------
        bool
            Whether the component was handled, which includes a rejection and an error.
        """
        if not await self._can_run_component(component):
            return True
        return await self._component_router.run_handlers(component)

    async def _can_run_component(self, ctx: ComponentsContext) -> bool:
        """Ask :meth:`can_run`, and dispatch the matching event if it rejects."""
        try:
            if not await self.can_run(ctx):
                raise commands.CheckFailure("The global check functions failed.")
        except commands.CheckFailure as error:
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

    async def _receive_modal(self, ctx: ModalSubmitContext) -> None:
        """Everything that happens for a modal the client received."""
        router = self._modal_router
        if router.give_to_waiter(ctx) or await router.run_handlers(ctx):
            return
        self._connection.dispatch("modal", ctx)
