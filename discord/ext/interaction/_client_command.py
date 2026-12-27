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

# The commands of a client. Sending the changes to Discord is up to _client_sync.

import dataclasses
import inspect
import weakref

from ._types import CoroutineFunction
from .application_command import ActivityCommand, command_types
from .decorator_command import (
    _FOREIGN_PROTECTIONS,
    SubCommand,
    SubCommandGroup,
    _foreign_protection_error,
    _set_twice_error,
    decorator_command_types,
)
from .enums import ActivityHandler, ApplicationCommandType
from .errors import CommandNotFound, CommandRegistrationError
from .guild_scope import GuildScope
from .sync import CommandKey, _command_key
from .utils import deprecated_method

__all__ = []


@dataclasses.dataclass(eq=False)
class _ScopeUse:
    """What a GuildScope is used for, to find the one that replaces it in a reload."""

    # The name of a cog, or the type and name of a command.
    key: str | tuple[ApplicationCommandType, str]
    scope: GuildScope
    # The guilds before the reload.
    guilds: tuple[int, ...]


@dataclasses.dataclass(eq=False)
class _ReplacedScopes:
    """The scopes an extension used before its reload."""

    uses: list[_ScopeUse]
    # Scopes that something else is using too.
    kept: set[GuildScope]

    def restore(self) -> None:
        for use in self.uses:
            use.scope._guilds = dict.fromkeys(use.guilds)


class CommandMixin:
    """Adds and removes commands, and finds out which of them changed."""

    def _init_commands(self) -> None:
        # id() of a command -> whether it was synchronized when it was added. The weak
        # reference removes the entry, commands can not be keys because of __eq__.
        self._sync_choices: dict[int, tuple[weakref.ref, bool]] = {}
        # The guilds each scope had when it was first used, that is, in the code.
        self._declared_guilds: weakref.WeakKeyDictionary[
            GuildScope, tuple[int, ...]
        ] = weakref.WeakKeyDictionary()
        # One for each ApplicationCommandType, in the order of their values.
        self._interactions: list[
            dict[str, decorator_command_types | ActivityCommand]
        ] = [dict() for _ in ApplicationCommandType]

    def add_interaction_command(
        self, command: decorator_command_types, sync_command: bool = None, _parent=None
    ):
        """Register a command on the client.

        If the command is synchronized, it is also registered or edited on Discord,
        either immediately or when the client is ready. If this fails,
        ``on_command_sync_error(command, error)`` is dispatched.

        A command whose ``scope`` is a :class:`GuildScope` is added to the scope and
        registered in its guilds, including guilds that are added later.

        Parameters
        ----------
        command : Union[Command, MemberCommand, ContextMenuCommand]
            The command to register.
        sync_command : Optional[bool]
            Whether to synchronize the command.

            If ``None``, the ``sync_command`` specified in the declaration of the
            command is used, followed by :attr:`global_sync_command`. A command with a
            :class:`GuildScope` is synchronized by default.

        Raises
        ------
        CommandRegistrationError
            The name is already in use. For a command with a :class:`GuildScope`, this
            applies to the scope and its guilds. A global command and a guild command
            can have the same name.
        TypeError
            The command has a :class:`GuildScope` and permissions that are not supported
            for guild commands, or it is an :class:`ActivityCommand`.
        """
        # ``_parent`` is the cog that the command belongs to.
        if command.type == ApplicationCommandType.PRIMARY_ENTRY_POINT:
            raise TypeError(
                "Add the entry point command of an Activity with add_activity_command()."
            )

        scope = command.scope if isinstance(command.scope, GuildScope) else None
        sync_command = self._resolve_sync_command(
            command, sync_command, scope is not None or self.global_sync_command
        )

        if scope is not None:
            self._check_scoped_command(command, scope)
        elif command.name in self._interactions[command.type.value - 1]:
            raise CommandRegistrationError(command.name)

        if _parent is not None:
            command.cog = _parent

            # Add cog to subcommand in command's option.
            if getattr(command, "is_subcommand", False):
                for index, sub_command in enumerate(command.options):
                    if not isinstance(sub_command, (SubCommand, SubCommandGroup)):
                        continue
                    command.options[index].cog = command.cog
                    if isinstance(sub_command, SubCommandGroup):
                        for grouped_command in sub_command.options:
                            grouped_command.cog = command.cog

        if command.type == ApplicationCommandType.CHAT_INPUT:
            command.set_signature_option()
        if scope is not None:
            self._declared_guilds.setdefault(scope, scope.guilds)
            self._remember_sync_choice(command, sync_command)
            self._add_scoped_command(command, scope, sync_command)
        else:
            self._add_to_registry(command, sync_command)

    @staticmethod
    def _resolve_sync_command(
        command: command_types, sync_command: bool | None, default: bool
    ) -> bool:
        """Whether to synchronize: the argument, the declaration, then the default."""
        if sync_command is None:
            sync_command = getattr(command, "sync_command", None)
        return default if sync_command is None else sync_command

    def _add_to_registry(
        self, command: decorator_command_types | ActivityCommand, sync_command: bool
    ) -> None:
        self._remember_sync_choice(command, sync_command)
        registered, name = self._interactions[command.type.value - 1], command.name
        registered[name] = command

        def undo():
            # A sync that is still queued is dropped by _is_sync_wanted().
            if registered.get(name) is command:
                del registered[name]

        self._record_registration(undo)

        if sync_command:
            self._request_command_sync(command, registered=True)

    def _remember_sync_choice(
        self, command: decorator_command_types | ActivityCommand, sync_command: bool
    ) -> None:
        key, choices = id(command), self._sync_choices
        reference = weakref.ref(command, lambda _: choices.pop(key, None))
        choices[key] = (reference, sync_command)

    # Changes of many commands at once
    def _get_command_state(
        self,
    ) -> dict[CommandKey, tuple[decorator_command_types, bool]]:
        """Every command in every scope, and whether it is synchronized."""

        def is_synchronized(command):
            return self._sync_choices.get(id(command), (None, True))[1]

        state = {
            _command_key(x, None): (x, is_synchronized(x))
            for x in self._local_commands(None)
        }
        for x in self._scoped_commands:
            for guild_id in x.scope.guilds:
                state[_command_key(x.command, guild_id)] = (
                    x.command,
                    is_synchronized(x.command),
                )
        for guild_id, registered in self._static_guild_commands.items():
            for command in registered.values():
                state[_command_key(command, guild_id)] = (command, True)
        return state

    def _request_changed_commands(
        self,
        before: dict[CommandKey, tuple[decorator_command_types, bool]],
        sync_command: bool | None = None,
    ) -> None:
        """Sync what has changed since :meth:`_get_command_state` returned ``before``.

        This happens right away, or once the client is ready. Commands that are equal to
        the registered ones cause no request then.

        Parameters
        ----------
        before
            The earlier state.
        sync_command: bool | None
            Overrides for all commands whether they are synchronized.
        """
        if self._command_syncs_held:
            return
        after = self._get_command_state()
        changes: dict[int | None, list[tuple[decorator_command_types, bool]]] = {}
        for state, other, registered in ((before, after, False), (after, before, True)):
            for key, (command, synchronized) in state.items():
                if registered:
                    unchanged = other.get(key, (None,))[0] is command
                else:
                    unchanged = key in other
                if unchanged or not (
                    synchronized if sync_command is None else sync_command
                ):
                    continue
                changes.setdefault(key.guild_id, []).append((command, registered))

        for guild_id, commands_ in changes.items():
            if self.is_ready():
                self._schedule_event(
                    self._sync_changed_commands, "sync_command", guild_id, commands_
                )
                continue
            for command, registered in commands_:
                if guild_id is None:
                    self._request_command_sync(command, registered)
                else:
                    self._request_guild_sync(guild_id, command, registered)

    async def _sync_changed_commands(
        self, guild_id: int | None, changes: list[tuple[decorator_command_types, bool]]
    ) -> None:
        if guild_id is not None:
            await self._sync_guild_commands(guild_id, changes, use_cached=True)
            return
        # Something may have been removed or added again since.
        added = [
            x for x, registered in changes if registered and self._is_registered(x)
        ]
        removed = [
            x
            for x, registered in changes
            if not registered and not self._is_registered(x)
        ]
        if added or removed:
            await self._synchronize_commands(
                added,
                delete=removed,
                policy=self._sync_policies.get(None),
                use_cached=True,
            )

    def _request_command_sync(self, command: command_types, registered: bool) -> None:
        if not self._command_syncs_held:
            super()._request_command_sync(command, registered)

    def _request_guild_sync(
        self, guild_id: int, command: command_types, registered: bool
    ) -> None:
        if not self._command_syncs_held:
            super()._request_guild_sync(guild_id, command, registered)

    # The guilds of scopes that are replaced in a reload
    def _get_scope_uses(self) -> list[_ScopeUse]:
        cogs = {name: getattr(x, "scope", None) for name, x in self._cogs.items()}
        uses = [(k, x) for k, x in cogs.items() if isinstance(x, GuildScope)]
        uses += [
            ((x.command.type, x.command.name), x.scope) for x in self._scoped_commands
        ]
        return [_ScopeUse(key, scope, scope.guilds) for key, scope in uses]

    def _get_replaced_scopes(self, before: list[_ScopeUse]) -> _ReplacedScopes:
        """What was in use before and is not any more."""
        remaining = {(x.key, x.scope) for x in self._get_scope_uses()}
        return _ReplacedScopes(
            [x for x in before if (x.key, x.scope) not in remaining],
            {scope for _, scope in remaining},
        )

    def _inherit_guilds(self, replaced: _ReplacedScopes) -> None:
        """Give the new scopes the guilds of the ones they replace.

        A guild in the code of the new scope is added too, unless the replaced scope had
        it in its code as well and it was removed while the bot was running.

        Raises CommandRegistrationError if a command name is taken in such a guild.
        """
        new: dict[GuildScope, set] = {}
        for use in self._get_scope_uses():
            if use.scope not in replaced.kept:
                new.setdefault(use.scope, set()).add(use.key)
        for scope, keys in new.items():
            sources = [x for x in replaced.uses if x.key in keys]
            # A cog is recognized by its name, whatever its commands are.
            sources = [x for x in sources if isinstance(x.key, str)] or sources
            if any(x.scope is scope for x in sources):
                continue
            for source in sources:
                declared = self._declared_guilds.get(source.scope, ())
                for guild_id in set(declared) - set(source.guilds):
                    scope._guilds.pop(guild_id, None)
            for source in sources:
                for guild_id in source.guilds:
                    scope._put_guild(guild_id)

    def add_activity_command(
        self,
        command: ActivityCommand,
        callback: CoroutineFunction = None,
        sync_command: bool = None,
    ):
        """Register the entry point command of an Activity.

        Only one entry point command can be registered. It is removed with
        :meth:`delete_interaction`, which does not delete it from Discord.

        Parameters
        ----------
        command: ActivityCommand
            The command to register.
        callback
            The coroutine function that receives the :class:`ApplicationContext`.
            Required for ``ActivityHandler.APP_HANDLER`` and not allowed for
            ``ActivityHandler.DISCORD_LAUNCH_ACTIVITY``. Supports the decorators of
            :mod:`~discord.ext.interaction.permission`.
        sync_command: Optional[bool]
            Same as in :meth:`add_interaction_command`.

        Raises
        ------
        TypeError
            The callback does not match the ``handler`` of the command.
        CommandRegistrationError
            An entry point command is already registered on the client.
        """
        if not isinstance(command, ActivityCommand):
            raise TypeError(f"command must be an ActivityCommand, not {command!r}")
        if command.handler == ActivityHandler.DISCORD_LAUNCH_ACTIVITY:
            if callback is not None:
                raise TypeError(
                    "Discord handles a DISCORD_LAUNCH_ACTIVITY command itself, so it "
                    "can not have a callback."
                )
        elif not inspect.iscoroutinefunction(callback):
            raise TypeError(
                "An APP_HANDLER command needs a coroutine function as its callback."
            )
        if self._interactions[command.type.value - 1]:
            raise CommandRegistrationError(command.name)
        if any(hasattr(callback, x) for x in _FOREIGN_PROTECTIONS):
            raise _foreign_protection_error(callback)

        permissions = getattr(callback, "__command_permissions__", {})
        for field, value in permissions.items():
            # An earlier registration of this command leaves the same value.
            if getattr(command, field) not in (None, value):
                raise _set_twice_error(callback, field)
        for field, value in permissions.items():
            setattr(command, field, value)
        command.func = callback

        if sync_command is None:
            sync_command = self.global_sync_command
        self._add_to_registry(command, sync_command)

    # 0.6.2 name, kept for 1.x. A subclass that overrides it is not called by
    # add_interaction_command().
    add_interaction = deprecated_method("add_interaction_command", "add_interaction")

    def get_interaction(self):
        """Get all commands registered on the client.

        Returns
        -------
        list[Union[Command, MemberCommand, ContextMenuCommand, ActivityCommand]]
            The commands, including guild commands. Each command is included once.
        """
        result = []
        for x in self._interactions:
            result += x.values()
        known = {id(x) for x in result}
        result += [x for x in self._get_all_guild_commands() if id(x) not in known]
        return result

    def delete_interaction(self, command: command_types, sync_command: bool = None):
        """Remove a command from the client. The client no longer executes it.

        If the command is synchronized, it is also deleted from Discord, either
        immediately or when the client is ready.

        A guild command is removed from all of its guilds. If the command is registered
        both globally and in guilds, only the global command is removed.

        Parameters
        ----------
        command : Union[Command, MemberCommand, ContextMenuCommand]
            The command to remove.
        sync_command : Optional[bool]
            Whether to delete the command from Discord as well.

            If ``None``, the ``sync_command`` specified in the declaration of the
            command is used, followed by :attr:`global_sync_command`. Guild commands are
            deleted by default.

        Raises
        ------
        CommandNotFound
            The command is not registered on the client.
        """
        registered = self._interactions[command.type.value - 1]
        if registered.get(command.name) is not command:
            wanted = self._resolve_sync_command(command, sync_command, True)
            if self._delete_scoped_command(
                command, wanted
            ) or self._delete_static_command(command, wanted):
                return
        has_scope = isinstance(getattr(command, "scope", None), GuildScope)
        if has_scope or command.name not in registered:
            raise CommandNotFound(f'Command "{command.name}" is not found')

        registered.pop(command.name)

        if self._resolve_sync_command(command, sync_command, self.global_sync_command):
            self._request_command_sync(command, registered=False)
