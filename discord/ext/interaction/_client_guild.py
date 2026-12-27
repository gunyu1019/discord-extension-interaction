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

# Which command of a client belongs to which guild.

import dataclasses
import weakref

import discord

from .application_command import ApplicationCommand
from .decorator_command import decorator_command_types
from .enums import ApplicationCommandType
from .errors import CommandNotFound, CommandRegistrationError
from .guild_scope import GuildScope, _guild_id
from .utils import remove_registration

__all__ = []


@dataclasses.dataclass(frozen=True, eq=False)
class _ScopedCommand:
    """A command that was added to the client with a GuildScope."""

    command: decorator_command_types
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
        self, command: decorator_command_types, scope: GuildScope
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
    def _check_guild_command(command: decorator_command_types) -> None:
        # Only the permissions: the hints of the options may not be resolvable yet.
        ApplicationCommand(
            command.name,
            contexts=command.contexts,
            integration_types=command.integration_types,
        ).to_guild_register_dict()

    def _add_scoped_command(
        self, command: decorator_command_types, scope: GuildScope, sync_command: bool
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
        self, command: decorator_command_types, sync_command: bool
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
        command: decorator_command_types,
        guild: discord.abc.Snowflake | int,
    ) -> None:
        """Register a command in a specific guild.

        The command is registered on Discord immediately or when the client is ready. If
        this fails, ``on_command_sync_error(command, error)`` is dispatched. A client
        that receives interactions only over HTTP does not become ready, so
        ``apply_sync_commands(scope=guild)`` must be called.

        The command is removed when the bot leaves the guild. If guilds are added or
        removed while the bot is running, use a :class:`GuildScope`.

        Parameters
        ----------
        command: Union[Command, MemberCommand, ContextMenuCommand]
            The command to register. It can be registered in multiple guilds and as a
            global command.
        guild: discord.Guild | int
            The target guild.

        Raises
        ------
        CommandRegistrationError
            A command with the same type and name is already registered in the guild.
        TypeError
            The command has a :class:`GuildScope`, supports only global registration, or
            has permissions that are not supported for guild commands.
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
        command: decorator_command_types,
        guild: discord.abc.Snowflake | int,
    ) -> None:
        """Remove a command from a guild in which it was registered with
        :meth:`add_interaction_guild_command`.

        The command is disabled immediately. It is deleted from Discord immediately or
        when the client is ready.

        Parameters
        ----------
        command: Union[Command, MemberCommand, ContextMenuCommand]
            The command to remove, identified by its type and name.
        guild: discord.Guild | int
            The target guild.

        Raises
        ------
        CommandNotFound
            The command is not registered in the guild, or the bot has left the guild.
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
        self, command: decorator_command_types, sync_command: bool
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
