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

Who sees a command. The settings are registered at Discord, which then hides the
command from everyone else; this package does not check them when it runs.

The decorators can be written above or below ``@interaction.command``,
``@interaction.user`` and ``@interaction.message``, also in a cog. They only work on
top-level commands. Each setting can be given once, either by a decorator or by the
argument of the same field, otherwise :exc:`TypeError` is raised.
"""

from collections.abc import Callable
from typing import TypeVar

import discord

from .application_command import (
    _convert_contexts,
    _convert_integration_types,
    _convert_nsfw,
)
from .decorator_command import _set_command_permission
from .enums import ApplicationContextType, ApplicationIntegrationType

__all__ = ["nsfw", "has_permission", "context", "guild_only", "install"]

T = TypeVar("T")


def _decorator(field: str, value) -> Callable[[T], T]:
    def decorator(target: T) -> T:
        return _set_command_permission(target, field, value)

    return decorator


def nsfw(value: bool = True) -> Callable[[T], T]:
    """Mark the command as age-restricted (``nsfw``)."""
    return _decorator("nsfw", _convert_nsfw(value))


def has_permission(**permissions: bool) -> Callable[[T], T]:
    """Display the command only to members with all specified permissions.

    Specifies ``default_member_permissions``. This is only a default: administrators of
    a guild can allow or deny the command for roles, users and channels under
    "Integrations" in the server settings. It has no effect outside of a guild and is
    therefore usually combined with :func:`guild_only`.

    Parameters
    ----------
    permissions: bool
        The names of the permissions in :class:`discord.Permissions`, such as
        ``manage_messages=True``. Permissions with the value ``False`` are not required.

    Raises
    ------
    TypeError
        The name of a permission is invalid.
    ValueError
        No permission is ``True``. Discord interprets this as a restriction to
        administrators, which must be specified as
        ``has_permission(administrator=True)``.
    """
    unknown = [x for x in permissions if x not in discord.Permissions.VALID_FLAGS]
    if unknown:
        raise TypeError(f"Unknown permission name: {', '.join(map(repr, unknown))}")
    value = discord.Permissions(**permissions).value
    if not value:
        raise ValueError("has_permission() needs at least one permission set to True.")
    return _decorator("default_member_permissions", str(value))


def context(
    *, guild: bool = True, dm: bool = True, private: bool = True
) -> Callable[[T], T]:
    """Restrict the places in which the command can be used (``contexts``). Only for
    global commands.

    Parameters
    ----------
    guild: bool
        Channels of guilds.
    dm: bool
        Direct messages with the bot.
    private: bool
        Direct messages with other users and group DMs. Applies only to applications
        that support user installation.

    Raises
    ------
    ValueError
        All arguments are ``False``.
    """
    chosen = [
        value
        for value, enabled in (
            (ApplicationContextType.GUILD, guild),
            (ApplicationContextType.BOT_DM, dm),
            (ApplicationContextType.PRIVATE_CHANNEL, private),
        )
        if enabled
    ]
    return _decorator("contexts", _convert_contexts(chosen))


def guild_only() -> Callable[[T], T]:
    """Restrict the command to guilds.

    Equivalent to ``context(guild=True, dm=False, private=False)``. Also available for
    guild commands.
    """
    return context(guild=True, dm=False, private=False)


def install(*, guild: bool = True, user: bool = True) -> Callable[[T], T]:
    """Specify the installation types for which the command is available
    (``integration_types``).

    Only for global commands. The installation type must also be enabled in the
    Developer Portal.

    Parameters
    ----------
    guild: bool
        Installed to a guild.
    user: bool
        Installed to the account of a user.

    Raises
    ------
    ValueError
        Both arguments are ``False``.
    """
    chosen = [
        value
        for value, enabled in (
            (ApplicationIntegrationType.GUILD_INSTALL, guild),
            (ApplicationIntegrationType.USER_INSTALL, user),
        )
        if enabled
    ]
    return _decorator("integration_types", _convert_integration_types(chosen))
