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

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

import discord

from .errors import CommandRegistrationError
from .sync import SyncResult, _scope_id

if TYPE_CHECKING:
    from .client import ClientBase
    from .decorator_command import decorator_command_types

__all__ = [
    "GlobalScope",
    "GuildScope",
]


def _guild_id(guild: discord.abc.Snowflake | int) -> int:
    if guild is None:
        raise TypeError("guild must be a guild ID or a discord.Guild, not None")
    return _scope_id(guild)


def _check_scope(scope: Any) -> None:
    """Raise if ``scope`` is not something a command or cog can be declared with."""
    if not isinstance(scope, (GuildScope, GlobalScope)):
        raise TypeError(
            f"scope must be a GuildScope() or GlobalScope() instance, not {scope!r}"
        )


class GlobalScope:
    """The scope of commands that can be used in all guilds.

    It is the ``scope`` of a cog that declares none. ``scope=GlobalScope()`` makes a
    single command of a cog with a :class:`GuildScope` global.
    """

    def __repr__(self) -> str:
        return "GlobalScope()"


class GuildScope:
    """Connects a set of guilds with a set of commands.

    Every command declared with ``scope=`` this object, or in a cog whose ``scope`` is
    this object, is registered in each of the guilds. The commands belong to the scope
    once they are added to a client.

    The guilds are not saved: add them again after a restart. The bot leaving a guild
    removes it from the scope, which needs the ``guilds`` intent and a gateway
    connection. It is not added again when the bot is invited back.

    A scope is used by one client at a time.

    Parameters
    ----------
    guilds: Iterable[discord.Guild | int]
        The guilds the commands are registered in once the client is ready. A client
        that only receives interactions over HTTP is never ready; use
        :meth:`add_guild` there.
    """

    def __init__(self, guilds: Iterable[discord.abc.Snowflake | int] = ()):
        # A dictionary keeps the order.
        self._guilds: dict[int, None] = {_guild_id(x): None for x in guilds}
        self._client: "ClientBase | None" = None

    def __repr__(self) -> str:
        return f"GuildScope({list(self._guilds)})"

    @property
    def guilds(self) -> tuple[int, ...]:
        """The IDs of the guilds."""
        return tuple(self._guilds)

    @property
    def commands(self) -> "tuple[decorator_command_types, ...]":
        """The commands of this scope that are added to the client."""
        if self._client is None:
            return ()
        return tuple(
            x.command for x in self._client._scoped_commands if x.scope is self
        )

    async def add_guild(self, guild: discord.abc.Snowflake | int) -> SyncResult:
        """Add a guild and register all commands of the scope in it.

        Commands that are already registered are edited if they differ. Call it again
        to register what is missing after a failure; nothing is retried on its own.

        The client has to be logged in, but not ready. If no command of the scope was
        added to a client yet, the guild is only remembered.

        Parameters
        ----------
        guild: discord.Guild | int
            The guild to add.

        Returns
        -------
        SyncResult
            What happened to each command. A failure is not raised: it is in
            :attr:`SyncResult.failures` and dispatches ``on_command_sync_error``.

        Raises
        ------
        CommandRegistrationError
            The guild already has a command of this client with the same type and name.
            The guild is not added.
        RuntimeError
            The client is not logged in.
        """
        guild_id = _guild_id(guild)
        self._check_login()
        self._put_guild(guild_id)
        return await self._synchronize(guild_id, registered=True)

    async def remove_guild(self, guild: discord.abc.Snowflake | int) -> SyncResult:
        """Remove a guild and delete all commands of the scope in it.

        The commands can not be used any more as soon as this runs, before Discord is
        asked to delete them. Other commands of the guild are not changed.

        The commands are deleted even if the guild is not in the scope, so call it again
        after a failure. No request is sent for a guild the bot is known to have left.

        Parameters
        ----------
        guild: discord.Guild | int
            The guild to remove.

        Returns
        -------
        SyncResult
            The same as for :meth:`add_guild`.

        Raises
        ------
        RuntimeError
            The client is not logged in.
        """
        guild_id = _guild_id(guild)
        self._check_login()
        self._guilds.pop(guild_id, None)
        return await self._synchronize(guild_id, registered=False)

    def _check_login(self) -> None:
        if self._client is not None and self._client.user is None:
            raise RuntimeError(
                "The client has to be logged in to change the guilds of a GuildScope. "
                "Guilds that are known earlier can be given to GuildScope([...])."
            )

    def _put_guild(self, guild_id: int) -> None:
        """Add a guild without registering anything at Discord.

        Raises CommandRegistrationError and changes nothing if a name is taken there.
        """
        if guild_id in self._guilds:
            return
        for command in self.commands:
            if self._client._find_guild_command(guild_id, command.type, command.name):
                raise CommandRegistrationError(command.name)
        self._guilds[guild_id] = None

    async def _synchronize(self, guild_id: int, registered: bool) -> SyncResult:
        commands = self.commands
        if not commands or (not registered and self._client._has_left_guild(guild_id)):
            return SyncResult(guild_id, ())
        return await self._client._sync_guild_scope(guild_id, commands, registered)

    def _check_client(self, client: "ClientBase") -> None:
        """Raise if another client is using the scope."""
        current = self._client
        if (
            current is not None
            and current is not client
            and not current.is_closed()
            and current._uses_scope(self)
        ):
            raise RuntimeError(f"{self!r} is already used by another client.")

    def _attach(self, client: "ClientBase") -> None:
        self._check_client(client)
        self._client = client
        client._guild_scopes.add(self)
