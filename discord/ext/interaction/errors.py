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

from typing import Any

import discord

__all__ = [
    "InvalidArgument",
    "AlreadyDeferred",
    "ComponentError",
    "ComponentPlacementError",
    "ComponentLimitError",
    "ComponentFieldError",
    "DuplicateComponentError",
    "MissingAttachmentError",
    "CheckFailure",
    "CommandLimitError",
    "CommandRegistrationError",
    "CommandNotFound",
    "ExtensionError",
    "ExtensionFailed",
    "ExtensionNotLoaded",
    "ExtensionNotFound",
    "ExtensionAlreadyLoaded",
    "NoEntryPointError",
]


class InvalidArgument(discord.DiscordException):
    """
    Occurs when the Argument value is incorrect.
    Typically, a single item and a variety of items are in the same declaration.
    """

    def __init__(self):
        super(InvalidArgument, self).__init__(
            "Single item and multiple item cannot be used for same function."
        )


class ExtensionError(discord.DiscordException):
    """The base exception for errors of extensions.

    Parameters
    ----------
    message: str
        What is wrong.
    name: str
        The name of the extension.
    """

    def __init__(self, message: str, *, name: str):
        # Bots send errors to channels: a name must not mention everyone there.
        message = message.replace("@everyone", "@\u200beveryone")
        super().__init__(message.replace("@here", "@\u200bhere"))
        self.name: str = name


class ExtensionFailed(ExtensionError):
    """The module of an extension, or its ``setup`` function, raised an error.

    Parameters
    ----------
    name: str
        The name of the extension.
    original: Exception
        The error that was raised. It is also the ``__cause__``.
    """

    def __init__(self, name: str, original: Exception):
        super().__init__(
            f"Extension {name!r} raised an error: "
            f"{type(original).__name__}: {original}",
            name=name,
        )
        self.original: Exception = original


class NoEntryPointError(ExtensionError):
    """An extension has no ``setup`` function."""

    def __init__(self, name: str):
        super().__init__(f"Extension {name!r} has no 'setup' function.", name=name)


class ExtensionNotFound(ExtensionError):
    """The module of an extension does not exist."""

    def __init__(self, name: str):
        super().__init__(f"Extension {name!r} could not be loaded or found.", name=name)


class ExtensionAlreadyLoaded(ExtensionError):
    """An extension is already loaded."""

    def __init__(self, name: str):
        super().__init__(f"Extension {name!r} is already loaded.", name=name)


class ExtensionNotLoaded(ExtensionError):
    """An extension is not loaded."""

    def __init__(self, name: str):
        super().__init__(f"Extension {name!r} has not been loaded.", name=name)


class AlreadyDeferred(Exception):
    """Occurs when a defer is called while a defer is already called."""

    pass


class CheckFailure(discord.DiscordException):
    """:meth:`Client.can_run` rejected a command or component.

    It is raised when ``can_run`` returns ``False``. ``can_run`` can also raise it, or a
    subclass, to tell the error handler the reason.
    """


class CommandRegistrationError(discord.ClientException):
    """A command can't be added, because another command has the same name.

    Parameters
    ----------
    name: str
        The name of the command.
    """

    def __init__(self, name: str):
        super().__init__(f"The command {name} is already an existing command.")
        self.name: str = name


class CommandNotFound(discord.DiscordException):
    """The client has no such command."""


class ComponentError(discord.DiscordException, ValueError):
    """The base exception for components that Discord would reject.

    It is also a :exc:`ValueError`.

    Parameters
    ----------
    message: str
        What is wrong.
    path: str | None
        Where the component is, for example ``components[0].components[2]``.
    component: Any
        The component that caused the error.
    """

    def __init__(self, message: str, *, path: str | None = None, component: Any = None):
        super().__init__(message)
        self.message: str = message
        self.path: str | None = path
        self.component: Any = component

    def __str__(self) -> str:
        if self.path is None:
            return self.message
        return f"{self.path}: {self.message}"


class ComponentPlacementError(ComponentError):
    """A component is in a place where it is not allowed."""


class ComponentLimitError(ComponentError):
    """There are too many components, or a value is too long."""


class ComponentFieldError(ComponentError):
    """A value is invalid, or cannot be used together with another one."""


class DuplicateComponentError(ComponentError):
    """A ``custom_id`` or ``id`` is used more than once."""


class MissingAttachmentError(ComponentError):
    """No file matches an ``attachment://`` reference."""


class CommandLimitError(discord.DiscordException, ValueError):
    """An application command exceeds a limit of Discord.

    It is also a :exc:`ValueError`.
    """
