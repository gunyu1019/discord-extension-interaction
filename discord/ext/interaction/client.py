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

import asyncio
import contextlib
import copy
import dataclasses
import inspect
import types
import weakref
from typing import Any, Callable, Collection, Mapping

import discord.http
from discord.ext import commands

from ._component_events import ComponentEventMixin, DetectComponent, DetectModal
from ._dispatch import DispatchMixin
from ._extension import ExtensionMixin, remove_registration
from ._sync import CommandKey, SyncMixin, _command_key
from ._types import CoroutineFunction, T
from .application_command import ActivityCommand, command_types
from .decorator_command import (
    _FOREIGN_PROTECTIONS,
    BaseCommand,
    BaseCore,
    SubCommand,
    SubCommandGroup,
    _foreign_protection_error,
    _set_twice_error,
    decorator_command_types,
)
from .enums import ActivityHandler, ApplicationCommandType
from .errors import CommandNotFound, CommandRegistrationError
from .guild_scope import GlobalScope, GuildCommandMixin, GuildScope, _check_scope
from .http import InteractionHTTPClient
from .utils import deprecated_method

__all__ = ["Client", "AutoShardedClient"]


def _copy_cog_item(item: BaseCore, copies: dict[int, BaseCore]) -> BaseCore:
    """Copy a command or component of a Cog, with its subcommands.

    It is a class attribute, so every instance of the Cog shares it, while
    registering binds it to one instance.

    Parameters
    ----------
    item: BaseCore
        The command, subcommand, subcommand group or component to copy.
    copies: dict[int, BaseCore]
        ``id()`` of each original to its copy. It is filled in.
    """
    if id(item) in copies:
        return copies[id(item)]
    clone = copies[id(item)] = copy.copy(item)

    options = getattr(item, "options", None)
    if options is not None:
        clone.options = [
            (
                _copy_cog_item(x, copies)
                if isinstance(x, (SubCommand, SubCommandGroup))
                else x
            )
            for x in options
        ]
        for child in clone.options:
            if not isinstance(child, (SubCommand, SubCommandGroup)):
                continue
            child.parents = clone
            if isinstance(clone, BaseCommand):
                # Including the subcommands of its groups.
                for grouped in (child, *getattr(child, "options", [])):
                    if isinstance(grouped, SubCommand):
                        grouped.top_parents = clone
    if hasattr(item, "base_options"):
        if item.base_options is options:
            clone.base_options = clone.options
        else:
            clone.base_options = list(item.base_options)
    return clone


def _member_names(obj: Any) -> list[str]:
    """The names of the attributes of ``obj``, in the order they are written.

    Those of base classes come first, and an overridden name takes the place of the
    override. The names which only the instance has come last.
    """
    names: dict[str, None] = {}
    for cls in reversed(type(obj).__mro__):
        for name in vars(cls):
            names.pop(name, None)
            names[name] = None
    # A name that is known keeps its place: registering a cog sets its copies on it.
    names.update(dict.fromkeys(getattr(obj, "__dict__", ())))
    return list(names)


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


class ClientBase(
    DispatchMixin, ComponentEventMixin, SyncMixin, GuildCommandMixin, ExtensionMixin
):
    _connection: discord.state.ConnectionState
    loop: asyncio.AbstractEventLoop
    http: discord.http.HTTPClient

    # Bot owner(s) checked by is_owner(). Fetched from the application info when unset.
    owner_id: int | None = None
    owner_ids: Collection[int] | None = None

    def __init__(
        self,
        global_sync_command: bool = False,
        intents: discord.Intents = discord.Intents.default(),
        **options,
    ):
        super().__init__(intents=intents, **options)
        self._cogs: dict[str, Any] = {}
        # Cog name -> undo functions of what the cog registered.
        self._cog_registrations: dict[str, list[Callable[[], None]]] = {}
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

        self._multiple_setup_hook: list[CoroutineFunction] = list()

        self.extra_events: dict[str, list[CoroutineFunction]] = dict()

        self.interaction_http = InteractionHTTPClient(self.http)

        # Each mixin sets up its own state here instead of in an __init__, because
        # it may need what the __init__ of discord.py has created.
        self._init_sync(global_sync_command)
        self._init_guild_commands()
        self._init_component_events()
        self._init_extensions()
        self._init_dispatch()

    def dispatch(self, event_name: str, /, *args: Any, **kwargs: Any) -> None:
        # Before super(), where the checks of wait_for() run user code.
        handler = self._get_event_handler(event_name, args)
        # super() will resolve to Client
        super().dispatch(event_name, *args, **kwargs)  # type: ignore
        ev = "on_" + event_name
        if handler is not None:
            self._schedule_event(handler, ev, *args, **kwargs)  # type: ignore

        # The bots of discord.ext.commands dispatch ``extra_events`` themselves.
        if isinstance(self, (commands.Bot, commands.AutoShardedBot)):
            return
        for event in self.extra_events.get(ev, []):
            self._schedule_event(event, ev, *args, **kwargs)  # type: ignore

    async def setup_hook(self):
        await super(ClientBase, self).setup_hook()
        for func in self._multiple_setup_hook:
            await func()
        return

    # Listener
    def add_listener(self, func: CoroutineFunction, name: str = None):
        """Add a listener for discord bot event call.

        Parameters
        ----------
        func
            Coroutine function to call when an event is called in Discord Bot
        name
        """
        name = name or func.__name__

        if not inspect.iscoroutinefunction(func):
            raise TypeError("Listeners must be coroutines")

        if name in self.extra_events:
            self.extra_events[name].append(func)
        else:
            self.extra_events[name] = [func]

        self._record_listener(func, name)

    def _record_listener(self, func: CoroutineFunction, name: str) -> None:
        """Record how to undo adding ``func`` to ``extra_events[name]``."""

        def undo():
            registered = self.extra_events.get(name, [])
            remove_registration(registered, func)
            if not registered:
                self.extra_events.pop(name, None)

        self._record_registration(undo)

    def remove_listener(self, func: CoroutineFunction, name: str = None):
        """Delete a listener for discord bot event call.

        Parameters
        ----------
        func
            Coroutine function to delete from bot listeners
        name : Optional[str]
            Name of the listener for the invoked event.
            The name of ``func`` if not given.
        """
        name = name or func.__name__

        registered = self.extra_events.get(name, [])
        # By equality: a bound method is a new object every time it is accessed.
        if func in registered:
            registered.remove(func)
            if not registered:
                del self.extra_events[name]

    def listener(self, name: str = None):
        """A decorator that add a listener to discord bot.

        A subclass that overrides the 0.6.2 name ``listen`` is not called by it;
        override ``listener`` instead.

        Parameters
        ----------
        name : Optional[str]
            Name of the listener for the invoked event.
        """

        def decorator(func: CoroutineFunction) -> CoroutineFunction:
            # discord.py's add_listener(), which is used if commands.Bot is the first
            # base class, does not take ``None`` as "no name".
            self.add_listener(func, name or func.__name__)
            return func

        return decorator

    # 0.6.2 name, kept for 1.x.
    listen = deprecated_method("listener", "listen")

    # Multiple setup_hook
    def add_setup_hook(self, func: CoroutineFunction):
        """Add a setup_hook

        Unlike the setup_hook in class:discord.Client,
        when discord bot ready to setup, it calls all the registered corutine functions at the same time.

        Parameters
        ----------
        func
            Coroutine function to call when setting up the loop
        """
        self._multiple_setup_hook.append(func)
        self._record_registration(
            lambda: remove_registration(self._multiple_setup_hook, func)
        )
        return

    def remove_setup_hook(self, func: CoroutineFunction):
        """Delete a setup_hook function from multi_setup_hook.

        Parameters
        ----------
        func
            Coroutine function to call when setting up the loop
        """
        try:
            self._multiple_setup_hook.remove(func)
        except ValueError:
            pass
        return

    def multiple_setup_hook(self):
        """A decorator that add a setup_hook to discord bot."""

        def decorator(func: CoroutineFunction) -> CoroutineFunction:
            self.add_setup_hook(func)
            return func

        return decorator

    async def is_owner(self, user: discord.abc.User) -> bool:
        """Checks if a user or member is the owner of this bot.

        If neither :attr:`owner_id` nor :attr:`owner_ids` is set, the owner is fetched from
        the application info and remembered. For a team owned application,
        the team members with the admin or developer role are the owners.

        Parameters
        ----------
        user : discord.abc.User
            The user to check for.

        Returns
        -------
        bool
            Whether the user is the owner.
        """
        if self.owner_id:
            return user.id == self.owner_id
        # commands.Bot starts with an empty set, which also means "not fetched yet".
        if not self.owner_ids:
            app: discord.AppInfo = await self.application_info()
            if not app.team:
                self.owner_id = app.owner.id
                return user.id == self.owner_id
            self.owner_ids = frozenset(
                member.id
                for member in app.team.members
                if member.role
                in (discord.TeamMemberRole.admin, discord.TeamMemberRole.developer)
            )
        return user.id in self.owner_ids

    def add_interaction_command(
        self, command: decorator_command_types, sync_command: bool = None, _parent=None
    ):
        """Add interaction command to discord bot

        A subclass that overrides the 0.6.2 name ``add_interaction`` is not called by it;
        override ``add_interaction_command`` instead.

        If sync_command is True,
        it will be synchronized with Discord and
        registered to a command in the Discord application if one does not exist.

        A command whose ``scope`` is a :class:`GuildScope` is added to that scope and
        registered in its guilds, now and whenever a guild is added.

        Parameters
        ----------
        command : Union[Command, MemberCommand, ContextMenuCommand]
            Application commands to register
        sync_command : Optional[bool]
            It synchronizes with Discord.
            If it's not in the Discord application command list,
            it will automatically add the command to the register_command function.

            If it is None, the ``sync_command`` the command was declared with is used.
            If that is None too, it will follow the ``global_sync_command`` attribute of
            the client, except that a command with a :class:`GuildScope` is synchronized.
        _parent
            These parameters is used for cog.

        Warnings
        --------
            If a command synchronization request is made before the Discord Bot is ready,
            it will wait and synchronize the command when it is ready.

        Raises
        ------
        CommandRegistrationError
            The name is already taken, for a command with a :class:`GuildScope` in the
            scope or in one of its guilds. The same name globally and in a guild is
            allowed.
        TypeError
            A command with a :class:`GuildScope` has permissions that a guild command
            can not have.
        """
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
        """Add the entry point command of an Activity.

        A client can have only one. It is removed with :meth:`delete_interaction`,
        which never deletes it at Discord.

        Parameters
        ----------
        command: ActivityCommand
            The command to register.
        callback
            The coroutine function that receives the :class:`ApplicationContext`.
            Required with ``ActivityHandler.APP_HANDLER``, not allowed with
            ``ActivityHandler.DISCORD_LAUNCH_ACTIVITY``. The decorators of
            :mod:`~discord.ext.interaction.permission` can be used on it.
        sync_command: Optional[bool]
            The same as for :meth:`add_interaction_command`.

        Raises
        ------
        TypeError
            The callback does not fit the handler of the command.
        CommandRegistrationError
            The client already has an entry point command.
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

    # 0.6.2 name, kept for 1.x.
    add_interaction = deprecated_method("add_interaction_command", "add_interaction")

    def get_interaction(self):
        """Get all interaction command included Application Command, User Command,
        Context Menu Command and the entry point command of an Activity.

        The commands of guilds are included, each of them once.
        """
        result = []
        for x in self._interactions:
            result += x.values()
        known = {id(x) for x in result}
        result += [x for x in self._get_all_guild_commands() if id(x) not in known]
        return result

    def delete_interaction(self, command: command_types, sync_command: bool = None):
        """Remove interaction command from discord bot

        If sync_command is True
        it will be synchronized with Discord and
        Delete the command if it exists in Discord.

        A command that was added for guilds is removed from all of them. A command that
        is both global and in guilds is only removed as a global command.

        Parameters
        ----------
        command : Union[Command, MemberCommand, ContextMenuCommand]
            Application commands to delete
        sync_command : Optional[bool]
            It synchronizes with Discord.
            If it's not in the Discord application command list,
            it will automatically add the command to the delete_command function.

            If it is None, the ``sync_command`` the command was declared with is used.
            If that is None too, it will follow the ``global_sync_command`` attribute of
            the client, except that a command with a :class:`GuildScope` is synchronized.

        Warnings
        --------
            If a command synchronization request is made before the Discord Bot is ready,
            it will wait and synchronize the command when it is ready.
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

    @property
    def cog(self) -> Mapping[str, Any]:
        """The registered cogs by name, read-only.

        The values are the instances given to :meth:`add_interaction_cog`. Each has a
        ``scope``: the :class:`GuildScope` it declares, otherwise a :class:`GlobalScope`.
        The cogs of :class:`discord.ext.commands.Bot` are not included.
        """
        return types.MappingProxyType(self._cogs)

    def add_interaction_cog(self, interaction_cog: T, name: str | None = None):
        """Add a "cog" to the bot.

        A cog is an instance of a class that has its own event listeners,
        detect_components, detect_modals and commands.

        The commands and components of the class are copied for the instance, and
        the attributes of the instance are set to the copies which are registered.

        They are registered in the order they are written, those of base classes first.
        If the patterns of several handlers match a ``custom_id``, the first one wins.

        If the cog has a :class:`GuildScope` in its attribute ``scope``, its commands
        belong to that scope, except those declared with a ``scope`` of their own.
        Without the attribute they are global, and ``scope`` of the instance is set to a
        :class:`GlobalScope`. Assigning another scope later has no effect.

        Parameters
        ----------
        interaction_cog : object
            The cog to register to the bot.
        name : str | None
            The key in :attr:`cog`. The name of the class if not given.

        Raises
        ------
        TypeError
            A class was passed instead of an instance, or ``scope`` is not a scope.
        discord.ClientException
            There is already a cog with this name.
        CommandRegistrationError
            A command name is already taken. Nothing of the cog stays registered.
        """
        if isinstance(interaction_cog, type):
            raise TypeError(
                f"add_interaction_cog() needs an instance, not the class "
                f"{interaction_cog.__name__!r}."
            )

        if name is None:
            name = type(interaction_cog).__name__
        elif not isinstance(name, str):
            raise TypeError(f"name must be a str, not {name!r}")
        if name in self._cogs:
            raise discord.ClientException(
                f"There is already a cog named {name!r}. Use "
                "add_interaction_cog(cog, name=...) to give it another name."
            )
        scope = getattr(interaction_cog, "scope", None)
        if scope is not None:
            _check_scope(scope)

        # The add_listener() of discord.py does not record what it adds.
        mro = type(self).__mro__
        bot_base = commands.bot.BotBase
        records_listeners = not (
            bot_base in mro and mro.index(bot_base) < mro.index(ClientBase)
        )

        copies: dict[int, BaseCore] = {}
        attributes: list[tuple[str, BaseCore]] = []
        with self._recording() as record:
            if isinstance(scope, GuildScope):
                scope._attach(self)
                self._declared_guilds.setdefault(scope, scope.guilds)
            self._add_cog(name, interaction_cog, record)
            if scope is None:
                scope = self._set_global_scope(interaction_cog)
            # The items of the cog record themselves below.
            for name in _member_names(interaction_cog):
                try:
                    # getattr() would run the properties of the cog.
                    member = inspect.getattr_static(interaction_cog, name)
                except AttributeError:
                    continue

                if isinstance(member, (BaseCommand, SubCommand, SubCommandGroup)):
                    attributes.append((name, member))
                    if isinstance(member, BaseCommand):
                        command = _copy_cog_item(member, copies)
                        if command.scope is None:
                            command.scope = scope
                        self.add_interaction_command(
                            command, command.sync_command, interaction_cog
                        )
                elif isinstance(member, DetectComponent):
                    attributes.append((name, member))
                    self.add_detect_component(
                        _copy_cog_item(member, copies), interaction_cog
                    )
                elif isinstance(member, DetectModal):
                    attributes.append((name, member))
                    self.add_detect_modal(
                        _copy_cog_item(member, copies), interaction_cog
                    )
                else:
                    func = member
                    if isinstance(
                        member, (staticmethod, classmethod, types.MethodType)
                    ):
                        func = member.__func__
                    if inspect.isfunction(func) and getattr(
                        func, "__cog_listener__", False
                    ):
                        listener = getattr(interaction_cog, name)
                        for event in func.__cog_listener_names__:
                            self.add_listener(listener, name=event)
                            if not records_listeners:
                                self._record_listener(listener, event)

        # An extension that is being loaded has to be able to undo the cog too.
        for undo in record:
            self._record_registration(undo)

        for name, member in attributes:
            if id(member) in copies:
                # A cog with __slots__ keeps the originals.
                with contextlib.suppress(AttributeError):
                    setattr(interaction_cog, name, copies[id(member)])

    def remove_interaction_cog(
        self, name: str, *, sync_command: bool | None = None
    ) -> None:
        """Remove a cog with its commands, components, modals and listeners.

        Functions that are running and :meth:`wait_for_component` are not stopped.

        Parameters
        ----------
        name : str
            The name of the cog in :attr:`cog`: the name of its class, unless another one
            was given to :meth:`add_interaction_cog`.
        sync_command : bool | None
            Whether to delete its commands at Discord, right away or once the client is
            ready. The same as for :meth:`unload_extension`.

        Raises
        ------
        discord.ClientException
            There is no cog with this name.
        """
        if name not in self._cogs:
            raise discord.ClientException(f"There is no cog named {name!r}.")
        before = self._get_command_state()
        self._undo_registrations(self._cog_registrations[name])
        self._request_changed_commands(before, sync_command)

    def _add_cog(
        self, name: str, interaction_cog: Any, record: list[Callable[[], None]]
    ) -> None:
        self._cogs[name] = interaction_cog
        self._cog_registrations[name] = record

        def undo():
            if self._cogs.get(name) is interaction_cog:
                del self._cogs[name]
                del self._cog_registrations[name]

        self._record_registration(undo)

    def _set_global_scope(self, interaction_cog: Any) -> GlobalScope:
        """Give a cog that declares no scope the attribute ``scope``."""
        scope = GlobalScope()
        try:
            interaction_cog.scope = scope
        except AttributeError:
            # With __slots__. For the class it means the same.
            with contextlib.suppress(AttributeError, TypeError):
                type(interaction_cog).scope = scope
            return scope

        def undo():
            if getattr(interaction_cog, "scope", None) is scope:
                del interaction_cog.scope

        self._record_registration(undo)
        return scope


class Client(ClientBase, discord.Client):
    pass


class AutoShardedClient(ClientBase, discord.AutoShardedClient):
    pass
