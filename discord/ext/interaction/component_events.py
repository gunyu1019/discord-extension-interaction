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

# The decorators ``detect_component`` and ``detect_modal``, and the handlers they make.

import inspect
import re
from typing import Any

from .base import Components
from .contexts import ComponentsContext, InteractionContext
from .decorator_command import BaseCore

__all__ = [
    "DetectComponent",
    "detect_component",
    "DetectModal",
    "detect_modal",
]


CustomId = str | re.Pattern[str]


def _is_custom_id(value: Any) -> bool:
    return isinstance(value, str) or (
        isinstance(value, re.Pattern) and isinstance(value.pattern, str)
    )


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
    """A handler for components with a specific ``custom_id``.

    Created by :func:`detect_component` and registered with
    :meth:`Client.add_detect_component` or as part of a cog.

    Attributes
    ----------
    custom_id: Union[str, re.Pattern]
        The ``custom_id`` to handle.
    type: Optional[Type[Components]]
        The component class to handle. ``None`` for all classes.
    """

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
    """A decorator that defines a handler for components with the specified
    ``custom_id``.

    The returned :class:`DetectComponent` must be registered with
    :meth:`Client.add_detect_component`.

    After the handler, ``on_component_complete`` or ``on_component_error`` is
    dispatched. Exceptions are also passed to :meth:`discord.Client.on_error`.

    Parameters
    ----------
    cls
        The class of the created object. Changing it is usually not required.
    custom_id: Optional[Union[str, re.Pattern]]
        The ``custom_id`` to handle. Defaults to the name of the function. A pattern
        must match the entire ``custom_id``, and the match object is available as
        ``ctx.custom_id_match``.
    component_type: Optional[Type[Components]]
        The component class to handle, such as :class:`Button`. If omitted, all classes
        are handled.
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
    """A handler for modals with a specific ``custom_id``.

    Created by :func:`detect_modal` and registered with :meth:`Client.add_detect_modal`
    or as part of a cog.

    Attributes
    ----------
    custom_id: Union[str, re.Pattern]
        The ``custom_id`` to handle.
    """


def detect_modal(custom_id: CustomId = None, *, cls: type[DetectModal] = None):
    """A decorator that defines a handler for modals with the specified ``custom_id``.

    The returned :class:`DetectModal` must be registered with
    :meth:`Client.add_detect_modal`. For handled modals, ``on_modal`` is not dispatched,
    and ``client.wait_for("modal")`` does not receive them. After the handler,
    ``on_modal_complete`` or ``on_modal_error`` is dispatched. Exceptions are also
    passed to :meth:`discord.Client.on_error`. :meth:`Client.can_run` is not applied.

    Parameters
    ----------
    custom_id: Optional[Union[str, re.Pattern]]
        The ``custom_id`` of the modal. Defaults to the name of the function. A pattern
        must match the entire ``custom_id``, and the match object is available as
        ``ctx.custom_id_match``.
    cls
        The class of the created object. Changing it is usually not required.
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
