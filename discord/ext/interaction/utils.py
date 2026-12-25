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

import functools
import json
import sys
import warnings
from collections.abc import Callable
from typing import Any

__all__ = []


def _warn_renamed(old_name: str, new_name: str) -> None:
    # 1 is this function, 2 the alias, 3 the code that used the old name.
    warnings.warn(
        f"{old_name} is deprecated and will be removed in 2.0, "
        f"use {new_name} instead.",
        DeprecationWarning,
        stacklevel=3,
    )


def deprecated_method(new_name: str, old_name: str) -> Callable:
    """Create the old name of a renamed method, to be assigned in a class body.

    The method is looked up on the instance, so an override of it is used.

    Parameters
    ----------
    new_name: str
        The name of the method that is called.
    old_name: str
        The deprecated name.
    """

    def alias(self, *args, **kwargs):
        _warn_renamed(old_name, new_name)
        return getattr(self, new_name)(*args, **kwargs)

    alias.__name__ = alias.__qualname__ = old_name
    alias.__doc__ = f"Deprecated alias of :meth:`{new_name}`."
    return alias


def deprecated_function(func: Callable, old_name: str) -> Callable:
    """Create the old name of a renamed function, such as a decorator.

    Parameters
    ----------
    func: Callable
        The function under its new name. It must not be a coroutine function.
    old_name: str
        The deprecated name.
    """

    @functools.wraps(func)
    def alias(*args, **kwargs):
        _warn_renamed(old_name, func.__name__)
        return func(*args, **kwargs)

    alias.__name__ = alias.__qualname__ = old_name
    return alias


def deprecated_class_getattr(
    module_name: str, aliases: dict[str, str]
) -> Callable[[str], Any]:
    """Create a module ``__getattr__`` for the old names of renamed classes.

    The old name gives the new class itself, so ``isinstance``, subclassing and
    annotations keep working. The module must not define the old names.

    Parameters
    ----------
    module_name: str
        ``__name__`` of the module or package.
    aliases: dict[str, str]
        The new name, which the module defines, for each old name.
    """

    def __getattr__(name: str) -> Any:
        if name not in aliases:
            raise AttributeError(f"module {module_name!r} has no attribute {name!r}")
        _warn_renamed(name, aliases[name])
        return getattr(sys.modules[module_name], aliases[name])

    return __getattr__


def get_enum(cls, val):
    enum_val = [i for i in cls if i.value == val]
    if len(enum_val) == 0:
        return val
    return enum_val[0]


def to_json(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def remove_registration(registered: list, item: Any) -> None:
    """Remove the last occurrence of the object ``item`` itself, if there is one.

    ``list.remove()`` would also take an object that only compares equal.
    """
    for index in reversed(range(len(registered))):
        if registered[index] is item:
            del registered[index]
            return
