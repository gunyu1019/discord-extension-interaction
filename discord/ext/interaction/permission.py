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
    """Make the command age-restricted (``nsfw``)."""
    return _decorator("nsfw", _convert_nsfw(value))


def has_permission(**permissions: bool) -> Callable[[T], T]:
    """Show the command to members who have all of these permissions.

    This is ``default_member_permissions``. It is only a default: an administrator of
    a guild can allow or deny the command for roles, users and channels in the
    "Integrations" settings. It has no meaning outside a guild, so it is usually used
    with :func:`guild_only`.

    Parameters
    ----------
    permissions: bool
        The names of :class:`discord.Permissions`, such as ``manage_messages=True``.
        A permission given as ``False`` is not required.

    Raises
    ------
    TypeError
        There is no permission of that name.
    ValueError
        No permission is ``True``. Discord would understand that as "only
        administrators"; write ``has_permission(administrator=True)`` for that.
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
    """Limit where the command can be used (``contexts``). Global commands only.

    Parameters
    ----------
    guild: bool
        The channels of guilds.
    dm: bool
        The direct messages with the bot.
    private: bool
        Direct messages with others and group direct messages. It only has an effect
        for an application that is installed to users.

    Raises
    ------
    ValueError
        All of them are ``False``.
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
    """The command can only be used in guilds.

    The same as ``context(guild=True, dm=False, private=False)``. A guild command may
    have it too.
    """
    return context(guild=True, dm=False, private=False)


def install(*, guild: bool = True, user: bool = True) -> Callable[[T], T]:
    """Choose the installations that have the command (``integration_types``).

    Global commands only. The installation type has to be enabled in the Developer
    Portal too.

    Parameters
    ----------
    guild: bool
        The application was added to a guild.
    user: bool
        A user added the application to their account.

    Raises
    ------
    ValueError
        Both are ``False``.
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
