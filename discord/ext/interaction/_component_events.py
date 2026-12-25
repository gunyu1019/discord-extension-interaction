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

import inspect
from typing import Any

import discord
from discord.ext import commands
from discord.state import ConnectionState

from ._types import _Coroutine
from .components import Components
from ._extension import remove_registration
from .core import BaseCore
from .errors import CheckFailure
from .interaction import ComponentsContext, ModalContext

__all__ = ["DetectComponent", "detect_component"]


class DetectComponent(BaseCore):
    def __init__(
        self, func, custom_id, component_type: type[Components] = None, checks=None
    ):
        self.custom_id = custom_id
        self.type = component_type
        self.func = func
        super().__init__(func=func, checks=checks)

    @property
    def type_id(self) -> int | None:
        if isinstance(self.type, Components):
            return self.type.TYPE
        return


def detect_component(
    cls: classmethod = None,
    custom_id: str = None,
    component_type: type[Components] = None,
    checks=None,
):
    """A decorator that transforms a function into a :class:`.DetectComponent`

    Parameters
    ----------
    cls
        The class to construct with.
        You usually don't change ``cls``.
    custom_id: Optional[str]
        The custom id for detect component.
    component_type: Type[Components]
        The component_type for detect component.
    checks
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
            checks=checks,
        )
        return new_cls

    return decorator


class ComponentEventMixin:
    """Handles received components and modals."""

    def _init_component_events(self) -> None:
        self._detect_components: dict[str, list[DetectComponent]] = dict()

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
        name = detect_component.custom_id
        if _parent is not None:
            detect_component.cog = _parent

        if name in self._detect_components:
            self._detect_components[name].append(detect_component)
        else:
            self._detect_components[name] = [detect_component]

        def undo():
            registered = self._detect_components.get(name, [])
            remove_registration(registered, detect_component)
            if not registered:
                self._detect_components.pop(name, None)

        self._record_registration(undo)
        return

    def get_detect_component(self):
        """Get all of detect_components"""
        return self._detect_components

    def remove_detect_component(
        self, custom_id: str, detect_component: DetectComponent = None
    ):
        """Remove detect_component function.

        If detect_component is empty, all detect_components corresponding to the custom_id are deleted.

        Parameters
        ----------
        custom_id : str
            Custom_id value to detect. This can be a Button or a Selection.
        detect_component : Optional[DetectComponent]
            The detect_component function to delete, which defaults to None.
            If detect_component is None, delete all detect_components corresponding to custom_id.
        """
        if detect_component is None:
            self._detect_components.pop(custom_id)
        else:
            for i, x in enumerate(self._detect_components[custom_id]):
                if x == detect_component:
                    self._detect_components[custom_id].pop(i)
                    break
        return

    def wait_for_component(
        self, custom_id: str, check=None, timeout=None
    ) -> _Coroutine[ComponentsContext]:
        """Wait for the component with the specified custom_id to be sent.

        The ``timeout`` parameter is passed to :func:`asyncio.wait_for()`.
        Note that by default it will not time out; if it does,
        it will propagate an :exc:`asyncio.TimeoutError`, which is provided for ease of use.

        Parameters
        ----------
        custom_id : str
            Custom ID for detect component
        check : Optional[Callable[..., bool]]
            A predicate to check what to wait for.
            The arguments must meet the parameters of the event being waited for.
        timeout : Optional[float]
            The number of seconds to wait before timing out and raising :exc:`asyncio.TimeoutError`.

        Returns
        -------
            Returns a `ComponentsContext` that satisfies the custom_id.
        """
        return self._wait_for_component(
            lambda ctx: ctx.custom_id == custom_id and (check is None or check(ctx)),
            timeout,
        )

    def wait_for_global_component(
        self, check=None, timeout=None
    ) -> _Coroutine[ComponentsContext]:
        """Unconstrained by custom_id, waits for any component_id.

        The ``timeout`` parameter is passed to :func:`asyncio.wait_for()`.
        Note that by default it will not time out; if it does,
        it will propagate an :exc:`asyncio.TimeoutError`, which is provided for ease of use.

        Parameters
        ----------
        check : Optional[Callable[..., bool]]
            A predicate to check what to wait for.
            The arguments must meet the parameters of the event being waited for.
        timeout : Optional[float]
            The number of seconds to wait before timing out and raising :exc:`asyncio.TimeoutError`.

        Returns
        -------
            Returns a :class:`ComponentContext` that satisfies the condition on `check`.
        """
        return self._wait_for_component(check or (lambda ctx: True), timeout)

    def _wait_for_component(self, check, timeout) -> _Coroutine[ComponentsContext]:
        def _check(ctx: ComponentsContext) -> bool:
            # dispatch() skips cancelled and timed out waiters before calling this.
            result = check(ctx)
            if result:
                ctx._handled = True
            return result

        # Not a coroutine function: wait_for() registers the waiter right here.
        return self.wait_for("components", check=_check, timeout=timeout)

    async def process_components(self, component: ComponentsContext):
        """Run the ``detect_component`` callbacks registered for the component.

        The client calls this for every received component, before it dispatches the ``components`` event.

        Parameters
        ----------
        component : ComponentsContext
            The context of the component.
        """
        _state: ConnectionState = self._connection

        detect_component = self._detect_components.get(component.custom_id)
        if detect_component is None:
            detect_component = []
        for _component in detect_component:
            if (
                _component.type_id == component.component_type
                or _component.type is None
            ):
                try:
                    if await self.can_run(component):
                        if await _component.can_run(component):
                            await _component.callback(component)
                        else:
                            raise CheckFailure(
                                "The check functions for component failed."
                            )
                    else:
                        raise CheckFailure("The global check once functions failed.")
                except Exception as error:
                    if isinstance(error, commands.CheckFailure):
                        _state.dispatch("component_permission_error", component, error)
                    _state.dispatch("component_error", component, error)
                else:
                    _state.dispatch("component_complete", component)
                    component._handled = True
        return

    def _inspect_component(self, interaction: discord.Interaction) -> Any:
        """Look at a component interaction while it is still being dispatched.

        Not a coroutine: the callback of a ``discord.ui.View`` may unregister the
        View before :meth:`_receive_component` runs, so whatever depends on
        discord.py's view store has to be read here. An exception raised here would
        reach the gateway connection.

        Returns
        -------
        Any
            Passed on to :meth:`_receive_component` as ``inspected``.
        """
        return None

    async def _receive_component(
        self, ctx: ComponentsContext, inspected: Any = None
    ) -> None:
        """Everything that happens for a component the client received.

        ``inspected`` is the result of :meth:`_inspect_component`, or ``None`` if the
        interaction was not received through ``dispatch()``.
        """
        state: ConnectionState = self._connection
        await self.process_components(ctx)
        # The checks of pending wait_for() calls run inside dispatch().
        state.dispatch("components", ctx)
        if not getattr(ctx, "_handled", False):
            state.dispatch("components_cancelled", ctx)

    async def _receive_modal(self, ctx: ModalContext) -> None:
        """Everything that happens for a modal the client received."""
        self._connection.dispatch("modal", ctx)
