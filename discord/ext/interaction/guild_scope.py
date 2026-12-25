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

import dataclasses
import weakref
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

import discord

from ._extension import remove_registration
from ._sync import SyncResult, _scope_id
from .application_command import ApplicationCommand
from .enums import ApplicationCommandType
from .errors import CommandNotFound, CommandRegistrationError

if TYPE_CHECKING:
    from .client import ClientBase
    from .core import decorator_command_types

__all__ = ["GuildScope", "GlobalScope"]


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


@dataclasses.dataclass(frozen=True, eq=False)
class _ScopedCommand:
    """A command that was added to the client with a GuildScope."""

    command: "decorator_command_types"
    scope: GuildScope


class GuildCommandMixin:
    """Knows which command of the client belongs to which guild."""

    def _init_guild_commands(self) -> None:
        self._scoped_commands: list[_ScopedCommand] = []
        # Guild ID -> (type, name) -> command, from add_interaction_guild_command().
        self._static_guild_commands: dict[
            int, dict[tuple[ApplicationCommandType, str], ApplicationCommand]
        ] = {}
        # Every scope that was used, also when its commands are removed again.
        self._guild_scopes: weakref.WeakSet[GuildScope] = weakref.WeakSet()
        self._left_guilds: set[int] = set()

    # Lookup
    def _find_guild_command(
        self, guild_id: int, command_type: int, name: str
    ) -> ApplicationCommand | None:
        """The command that this client has in a guild. Global commands do not count."""
        command = self._static_guild_commands.get(guild_id, {}).get(
            (command_type, name)
        )
        if command is not None:
            return command
        for x in self._scoped_commands:
            if (
                x.command.name == name
                and x.command.type == command_type
                and guild_id in x.scope._guilds
            ):
                return x.command
        return None

    def _get_guild_commands(self, guild_id: int) -> list[ApplicationCommand]:
        """All commands that this client has in a guild."""
        return [
            *self._static_guild_commands.get(guild_id, {}).values(),
            *(x.command for x in self._scoped_commands if guild_id in x.scope._guilds),
        ]

    def _get_command_guilds(self) -> list[int]:
        """The IDs of all guilds in which this client has commands."""
        guilds = dict.fromkeys(self._static_guild_commands)
        for x in self._scoped_commands:
            guilds.update(x.scope._guilds)
        return list(guilds)

    def _get_all_guild_commands(self) -> list[ApplicationCommand]:
        """Each command that was added for guilds, whether or not it is in one now."""
        commands = [x.command for x in self._scoped_commands]
        for registered in self._static_guild_commands.values():
            commands += registered.values()
        return list({id(x): x for x in commands}.values())

    def _uses_scope(self, scope: GuildScope) -> bool:
        return any(x.scope is scope for x in self._scoped_commands) or any(
            getattr(x, "scope", None) is scope for x in self.cog.values()
        )

    def _has_left_guild(self, guild_id: int) -> bool:
        return guild_id in self._left_guilds and self.get_guild(guild_id) is None

    # Commands with a GuildScope
    def _check_scoped_command(
        self, command: "decorator_command_types", scope: GuildScope
    ) -> None:
        """Raise if the command can not be added with this scope."""
        scope._check_client(self)
        self._check_guild_command(command)
        if any(
            x.scope is scope
            and (x.command.type, x.command.name) == (command.type, command.name)
            for x in self._scoped_commands
        ) or any(
            self._find_guild_command(x, command.type, command.name)
            for x in scope._guilds
        ):
            raise CommandRegistrationError(command.name)

    @staticmethod
    def _check_guild_command(command: "decorator_command_types") -> None:
        # Only the permissions: the hints of the options may not be resolvable yet.
        ApplicationCommand(
            command.name,
            contexts=command.contexts,
            integration_types=command.integration_types,
        ).to_guild_register_dict()

    def _add_scoped_command(
        self, command: "decorator_command_types", scope: GuildScope, sync_command: bool
    ) -> None:
        scope._attach(self)
        entry = _ScopedCommand(command, scope)
        self._scoped_commands.append(entry)
        # The guilds stay in the scope, in case the command is added again.
        self._record_registration(
            lambda: remove_registration(self._scoped_commands, entry)
        )
        if sync_command:
            for guild_id in scope.guilds:
                self._request_guild_sync(guild_id, command, registered=True)

    def _delete_scoped_command(
        self, command: "decorator_command_types", sync_command: bool
    ) -> bool:
        """Remove a command that has a GuildScope. ``False`` if there is no such."""
        scope = getattr(command, "scope", None)
        entry = next(
            (x for x in self._scoped_commands if x.command is command), None
        ) or next(
            (
                x
                for x in self._scoped_commands
                if x.scope is scope
                and (x.command.type, x.command.name) == (command.type, command.name)
            ),
            None,
        )
        if entry is None:
            return False
        self._scoped_commands.remove(entry)
        if sync_command:
            for guild_id in entry.scope.guilds:
                self._request_guild_sync(guild_id, entry.command, registered=False)
        return True

    # Commands without a GuildScope
    def add_interaction_guild_command(
        self,
        command: "decorator_command_types",
        guild: discord.abc.Snowflake | int,
    ) -> None:
        """Add a command to one guild.

        It is registered at Discord right away, or once the client is ready. A failure
        dispatches ``on_command_sync_error(command, error)``. A client that only
        receives interactions over HTTP is never ready: call
        ``apply_sync_commands(scope=guild)`` there.

        The command is removed again when the bot leaves the guild. Use a
        :class:`GuildScope` for guilds that change while the bot is running.

        Parameters
        ----------
        command: Union[Command, MemberCommand, ContextMenuCommand]
            The command. It can be added to several guilds, and also be global.
        guild: discord.Guild | int
            The guild.

        Raises
        ------
        CommandRegistrationError
            The guild already has a command of this client with the same type and name.
        TypeError
            The command has a :class:`GuildScope`, can only be a global command, or has
            permissions that a guild command can not have.
        """
        guild_id = _guild_id(guild)
        if command.type == ApplicationCommandType.PRIMARY_ENTRY_POINT:
            raise TypeError("The entry point command of an Activity is always global.")
        if isinstance(command.scope, GuildScope):
            raise TypeError(
                f"Command {command.name!r} has a GuildScope. Use its add_guild()."
            )
        self._check_guild_command(command)
        if self._find_guild_command(guild_id, command.type, command.name):
            raise CommandRegistrationError(command.name)
        if command.type == ApplicationCommandType.CHAT_INPUT:
            command.set_signature_option()

        key = (command.type, command.name)
        self._static_guild_commands.setdefault(guild_id, {})[key] = command

        def undo():
            if self._static_guild_commands.get(guild_id, {}).get(key) is command:
                self._discard_static_command(guild_id, key)

        self._record_registration(undo)
        self._request_guild_sync(guild_id, command, registered=True)

    def remove_interaction_guild_command(
        self,
        command: "decorator_command_types",
        guild: discord.abc.Snowflake | int,
    ) -> None:
        """Remove a command from a guild it was added to with
        :meth:`add_interaction_guild_command`.

        It can not be used any more at once. It is deleted at Discord right away, or
        once the client is ready.

        Parameters
        ----------
        command: Union[Command, MemberCommand, ContextMenuCommand]
            The command, identified by its type and name.
        guild: discord.Guild | int
            The guild.

        Raises
        ------
        CommandNotFound
            It was not added to the guild, or the bot has left the guild.
        """
        guild_id = _guild_id(guild)
        key = (command.type, command.name)
        if key not in self._static_guild_commands.get(guild_id, {}):
            raise CommandNotFound(
                f'Command "{command.name}" is not found in guild {guild_id}'
            )
        removed = self._discard_static_command(guild_id, key)
        self._request_guild_sync(guild_id, removed, registered=False)

    def _discard_static_command(
        self, guild_id: int, key: tuple[ApplicationCommandType, str]
    ) -> ApplicationCommand:
        registered = self._static_guild_commands[guild_id]
        command = registered.pop(key)
        if not registered:
            del self._static_guild_commands[guild_id]
        return command

    def _delete_static_command(
        self, command: "decorator_command_types", sync_command: bool
    ) -> bool:
        """Remove a command object from every guild. ``False`` if it is in none."""
        key = (command.type, command.name)
        guilds = [
            guild_id
            for guild_id, registered in self._static_guild_commands.items()
            if registered.get(key) is command
        ]
        for guild_id in guilds:
            self._discard_static_command(guild_id, key)
            if sync_command:
                self._request_guild_sync(guild_id, command, registered=False)
        return bool(guilds)

    # The bot left a guild
    def _forget_guild(self, guild_id: int) -> None:
        """Drop everything about a guild without sending a request."""
        for scope in list(self._guild_scopes):
            if scope._client is self:
                scope._guilds.pop(guild_id, None)
        self._static_guild_commands.pop(guild_id, None)
        self._left_guilds.add(guild_id)
        self._fetch_interactions.pop(guild_id, None)
        for key in [x for x in self._guild_sync_queue if x.guild_id == guild_id]:
            del self._guild_sync_queue[key]
