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
    """An argument for a single item and an argument for multiple items were used
    together.

    For example, ``channel_type`` and ``channel_types`` of :func:`option`.
    """

    def __init__(self):
        super(InvalidArgument, self).__init__(
            "Single item and multiple item cannot be used for same function."
        )


class ExtensionError(discord.DiscordException):
    """The base class of the exceptions for extensions.

    Attributes
    ----------
    name: str
        The name of the extension.
    """

    def __init__(self, message: str, *, name: str):
        # Bots send errors to channels: a name must not mention everyone there.
        message = message.replace("@everyone", "@\u200beveryone")
        super().__init__(message.replace("@here", "@\u200bhere"))
        self.name: str = name


class ExtensionFailed(ExtensionError):
    """The module of the extension or its ``setup`` raised an exception.

    Attributes
    ----------
    name: str
        The name of the extension.
    original: Exception
        The original exception. Also available as ``__cause__``.
    """

    def __init__(self, name: str, original: Exception):
        super().__init__(
            f"Extension {name!r} raised an error: "
            f"{type(original).__name__}: {original}",
            name=name,
        )
        self.original: Exception = original


class NoEntryPointError(ExtensionError):
    """The extension does not define ``setup``."""

    def __init__(self, name: str):
        super().__init__(f"Extension {name!r} has no 'setup' function.", name=name)


class ExtensionNotFound(ExtensionError):
    """The module of an extension does not exist."""

    def __init__(self, name: str):
        super().__init__(f"Extension {name!r} could not be loaded or found.", name=name)


class ExtensionAlreadyLoaded(ExtensionError):
    """The extension is already loaded."""

    def __init__(self, name: str):
        super().__init__(f"Extension {name!r} is already loaded.", name=name)


class ExtensionNotLoaded(ExtensionError):
    """An extension that is not loaded was unloaded or reloaded."""

    def __init__(self, name: str):
        super().__init__(f"Extension {name!r} has not been loaded.", name=name)


class AlreadyDeferred(Exception):
    """The response was deferred more than once."""


class CheckFailure(discord.DiscordException):
    """A command or component was rejected by :meth:`Client.can_run`.

    Raised if ``can_run`` returns ``False``. To pass a cause to the error handler, raise
    this exception or a subclass in ``can_run``.
    """


class CommandRegistrationError(discord.ClientException):
    """The name of the command is already in use.

    Attributes
    ----------
    name: str
        The name of the command.
    """

    def __init__(self, name: str):
        super().__init__(f"The command {name} is already an existing command.")
        self.name: str = name


class CommandNotFound(discord.DiscordException):
    """A command is not registered on the client."""


class ComponentError(discord.DiscordException, ValueError):
    """The base class of the exceptions for invalid components.

    Also inherits from :exc:`ValueError`.

    Attributes
    ----------
    message: str
        The description of the error.
    path: str | None
        The position of the component, such as ``components[0].components[2]``.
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
    """A component is not allowed at its position."""


class ComponentLimitError(ComponentError):
    """The number of components or the length of a value exceeds the limit."""


class ComponentFieldError(ComponentError):
    """A value is invalid or cannot be used together with another value."""


class DuplicateComponentError(ComponentError):
    """A ``custom_id`` or ``id`` is used more than once."""


class MissingAttachmentError(ComponentError):
    """No attached file matches an ``attachment://`` reference."""


class CommandLimitError(discord.DiscordException, ValueError):
    """An application command exceeds a limit of Discord.

    Also inherits from :exc:`ValueError`.
    """
