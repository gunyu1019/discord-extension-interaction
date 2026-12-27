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
import collections
import dataclasses
import logging
from collections.abc import Iterable
from typing import Any

import discord
from discord.http import Route

from ._command_validation import (
    check_command,
    check_command_count,
    check_command_counts,
)
from .application_command import ApplicationCommand, command_types, from_payload
from .enums import ApplicationCommandType, SyncOperation, SyncStatus
from .errors import CommandLimitError, CommandNotFound, CommandRegistrationError
from .sync import (
    CommandKey,
    SyncCommand,
    SyncPlan,
    SyncPlanItem,
    SyncResult,
    SyncResultItem,
    _command_key,
    _scope_id,
)

__all__ = []


log = logging.getLogger(__name__)
# What an edit resets when the command does not set it. Discord keeps the old value of
# every field that is left out of an edit. The documentation gives no value that resets
# ``contexts`` and ``integration_types``.
_EDIT_DEFAULTS = {
    "name_localizations": None,
    "description_localizations": None,
    "default_member_permissions": None,
    "nsfw": False,
}
# The fields of a fetched command that can be sent back in a bulk overwrite.
_WRITABLE_FIELDS = (
    "id",
    "name",
    "name_localizations",
    "description",
    "description_localizations",
    "default_member_permissions",
    "integration_types",
    "contexts",
    "type",
    "nsfw",
    "handler",
)
_UNKNOWN_COMMAND = 10063  # Discord's error code


class SyncMixin:
    """Manages the commands registered at Discord and keeps them in sync.

    A *scope* is a guild ID, or ``None`` for the global commands.
    """

    def _init_sync(self, global_sync_command: bool) -> None:
        self.global_sync_command = global_sync_command

        self._application_id_value = None
        # The registered commands of each scope that was fetched. The index in the list
        # is the command type - 1, the key in the dictionary is the name.
        self._fetch_interactions: dict[
            int | None, list[dict[str, ApplicationCommand]]
        ] = {}

        self._sync_policies: dict[int | None, SyncCommand] = {}

        # A lock can only be used in one event loop, so it is kept with its loop.
        self._sync_lock: tuple[asyncio.AbstractEventLoop, asyncio.Lock] | None = None
        self._global_sync_done: bool = False

        # Commands added or removed before the client is ready.
        self._sync_before_ready_register: list[command_types] = []
        self._sync_before_ready_popping: list[command_types] = []
        # The same for guilds. ``True`` if the command was added, ``False`` if removed.
        self._guild_sync_queue: dict[CommandKey, tuple[ApplicationCommand, bool]] = {}

    # Application ID (from store data)
    async def _application_id(self):
        if self._application_id_value is None:
            application_info: discord.AppInfo = await self.application_info()
            self._application_id_value = application_info.id
        return self._application_id_value

    # Requests
    async def _request_commands(
        self,
        method: str,
        guild_id: int | None,
        command_id: int | str | None = None,
        **kwargs,
    ) -> Any:
        """Send a request to the command endpoints of a scope.

        The methods of :class:`discord.http.HTTPClient` are not enough: they drop most
        fields of an edit and cannot ask for the localizations of a list.
        """
        path = "/applications/{application_id}"
        parameters: dict[str, Any] = {"application_id": await self._application_id()}
        if guild_id is not None:
            path += "/guilds/{guild_id}"
            parameters["guild_id"] = guild_id
        path += "/commands"
        if command_id is not None:
            path += "/{command_id}"
            parameters["command_id"] = command_id
        return await self.http.request(Route(method, path, **parameters), **kwargs)

    async def _request_command_list(self, guild_id: int | None) -> list[dict]:
        return await self._request_commands(
            "GET", guild_id, params={"with_localizations": "true"}
        )

    def _command_payload(
        self, command: ApplicationCommand, guild_id: int | None
    ) -> dict[str, Any]:
        """The JSON that registers a command in a scope.

        Raises :exc:`CommandLimitError` if Discord would refuse it. Commands are only
        checked here, so one that is never sent can break the limits.
        """
        if guild_id is None:
            data = command.to_register_dict()
        else:
            data = command.to_guild_register_dict()
        check_command(data)
        return data

    async def _create_remote(
        self, command: ApplicationCommand, guild_id: int | None
    ) -> dict:
        data = await self._request_commands(
            "POST", guild_id, json=self._command_payload(command, guild_id)
        )
        self._store_command(data, guild_id)
        self._remember_id(command, data["id"], guild_id)
        return data

    async def _edit_remote(
        self,
        command: ApplicationCommand,
        command_id: int | str,
        guild_id: int | None,
    ) -> dict:
        payload = {**_EDIT_DEFAULTS, **self._command_payload(command, guild_id)}
        payload.pop("type", None)  # Not a field of an edit.
        data = await self._request_commands("PATCH", guild_id, command_id, json=payload)
        self._store_command(data, guild_id)
        self._remember_id(command, data["id"], guild_id)
        return data

    async def _delete_remote(
        self,
        command: ApplicationCommand,
        command_id: int | str,
        guild_id: int | None,
    ) -> None:
        await self._request_commands("DELETE", guild_id, command_id)
        self._discard_command(command_id, guild_id)
        if str(command.id) == str(command_id):
            command.id = 0

    def _remember_id(
        self, command: ApplicationCommand, command_id: int | str, guild_id: int | None
    ) -> None:
        # A command can be in many guilds, so only its global ID is kept on it.
        if guild_id is None:
            command.id = int(command_id)
            command.application_id = int(self._application_id_value)

    # Cache
    @staticmethod
    def _index_commands(
        commands: Iterable[ApplicationCommand],
    ) -> list[dict[str, ApplicationCommand]]:
        result = [{} for _ in ApplicationCommandType]
        for command in commands:
            result[command.type - 1][command.name] = command
        return result

    def _store_scope(
        self, data: list[dict], guild_id: int | None
    ) -> list[dict[str, ApplicationCommand]]:
        """Replace the cache of a scope with a list received from Discord."""
        result = self._index_commands(
            # A type that is newer than this package can not be represented. Leaving it
            # out also keeps the synchronization from deleting it.
            from_payload(x)
            for x in data
            if x["type"] in list(ApplicationCommandType)
        )
        # The bot may have left the guild since the request was sent.
        if guild_id is None or not self._has_left_guild(guild_id):
            self._fetch_interactions[guild_id] = result
        return result

    def _store_command(self, data: dict, guild_id: int | None) -> None:
        """Put a command received from Discord into the cache, if the cache is loaded."""
        cached = self._fetch_interactions.get(guild_id)
        if cached is None or data["type"] not in list(ApplicationCommandType):
            return
        command = from_payload(data)
        # The command may have been renamed, so the old entry has another name.
        self._discard_command(command.id, guild_id)
        cached[command.type - 1][command.name] = command

    def _discard_command(self, command_id: int | str, guild_id: int | None) -> None:
        for commands in self._fetch_interactions.get(guild_id, []):
            for name, command in list(commands.items()):
                if str(command.id) == str(command_id):
                    del commands[name]

    async def _fetch_scope(
        self, guild_id: int | None
    ) -> list[dict[str, ApplicationCommand]]:
        return self._store_scope(await self._request_command_list(guild_id), guild_id)

    async def _fetch_command_cached(
        self, guild_id: int | None = None
    ) -> list[dict[str, ApplicationCommand]]:
        cached = self._fetch_interactions.get(guild_id)
        return await self._fetch_scope(guild_id) if cached is None else cached

    @staticmethod
    def _match_remote(
        command: ApplicationCommand, fetched: list[dict[str, ApplicationCommand]]
    ) -> ApplicationCommand | None:
        """The registered command that ``command`` corresponds to."""
        candidates = fetched[command.type - 1]
        if command.type == ApplicationCommandType.PRIMARY_ENTRY_POINT:
            # An application has only one, whatever its name is.
            return next(iter(candidates.values()), None)
        return candidates.get(command.name)

    # Command
    async def register_command(
        self,
        command: ApplicationCommand,
        *,
        scope: discord.abc.Snowflake | int | None = None,
    ):
        """Register a command on Discord.

        The command is not registered on the client. The client executes only commands
        registered with :meth:`add_interaction_command` and
        :meth:`add_interaction_guild_command`.

        Parameters
        ----------
        command: ApplicationCommand
            The command to register.
        scope: discord.Guild | int | None
            The guild in which to register the command. If omitted, the command is
            registered globally.

        Returns
        -------
        dict
            The data of the command returned by Discord.

        Raises
        ------
        CommandRegistrationError
            A command with this type and name is already registered in the scope.
        CommandLimitError
            The command exceeds a limit of Discord.
        """
        guild_id = _scope_id(scope)
        fetched = await self._fetch_command_cached(guild_id)
        if self._match_remote(command, fetched) is not None:
            raise CommandRegistrationError(command.name)
        return await self._create_remote(command, guild_id)

    async def _find_command(
        self,
        command: ApplicationCommand,
        command_id: int | None,
        guild_id: int | None,
    ) -> int | str:
        """The ID of a command in a scope."""
        if command_id:
            return command_id
        # The ID of the object is only valid for the application and the scope that it
        # comes from. The same object can be registered in another client or guild.
        if command.id and str(command.application_id or "") in (
            "",
            str(await self._application_id()),
        ):
            if str(command.guild_id or "") == str(guild_id or ""):
                return command.id
            if guild_id is None:
                # Never fall back to a global command that has the same name.
                raise CommandNotFound(
                    f'Command "{command.name}" belongs to guild {command.guild_id}. '
                    f"Use scope={command.guild_id}."
                )
        fetched = await self._fetch_command_cached(guild_id)
        remote = self._match_remote(command, fetched)
        if remote is None:
            raise CommandNotFound(f'Command "{command.name}" is not found')
        return remote.id

    async def edit_command(
        self,
        command: ApplicationCommand,
        command_id: int | None = None,
        *,
        scope: discord.abc.Snowflake | int | None = None,
    ):
        """Edit a command registered on Discord.

        Parameters
        ----------
        command : ApplicationCommand
            The command with the new content.
        command_id : Optional[int]
            The ID of the registered command. If omitted, the command is searched by its
            name.
        scope: discord.Guild | int | None
            The guild in which the command is registered. If omitted, the command is
            global.

        Returns
        -------
        dict
            The data of the command returned by Discord.

        Raises
        ------
        CommandNotFound
            The command is not registered in the scope.
        CommandLimitError
            The command exceeds a limit of Discord.
        """
        guild_id = _scope_id(scope)
        command_id = await self._find_command(command, command_id, guild_id)
        return await self._edit_remote(command, command_id, guild_id)

    async def delete_command(
        self,
        command: ApplicationCommand,
        command_id: int | None = None,
        *,
        scope: discord.abc.Snowflake | int | None = None,
    ):
        """Delete a command registered on Discord.

        The command is not removed from the client. To remove it from the client, use
        :meth:`delete_interaction`.

        Parameters
        ----------
        command : ApplicationCommand
            The command to delete.
        command_id : Optional[int]
            The ID of the registered command. If omitted, the command is searched by its
            name.
        scope: discord.Guild | int | None
            The guild in which the command is registered. If omitted, the command is
            global.

        Raises
        ------
        CommandNotFound
            The command is not registered in the scope.
        """
        guild_id = _scope_id(scope)
        command_id = await self._find_command(command, command_id, guild_id)
        await self._delete_remote(command, command_id, guild_id)

    async def fetch_commands(self) -> list[dict[str, command_types]]:
        """Fetch all global commands registered on Discord.

        Returns
        -------
        list[dict[str, ApplicationCommand]]
            A list with a dictionary of names and commands for each command type: slash
            commands, user commands, message commands, and the entry point command of an
            Activity.
        """
        return await self._fetch_scope(None)

    async def fetch_guild_commands(
        self, guild_id: discord.abc.Snowflake | int
    ) -> list[dict[str, command_types]]:
        """Fetch all commands registered in a guild. Global commands are not included.

        Parameters
        ----------
        guild_id: discord.Guild | int
            The target guild.

        Returns
        -------
        list[dict[str, ApplicationCommand]]
            Same as in :meth:`fetch_commands`.
        """
        guild_id = _scope_id(guild_id)
        if guild_id is None:
            raise TypeError("guild_id must be a guild ID or a discord.Guild, not None")
        return await self._fetch_scope(guild_id)

    async def fetch_command(
        self,
        command_id: int,
        use_cached: bool = False,
        command_type: ApplicationCommandType | None = None,
        *,
        scope: discord.abc.Snowflake | int | None = None,
    ) -> command_types:
        """Fetch a registered command by its ID.

        Parameters
        ----------
        command_id : int
            The ID of the command.
        use_cached : bool
            Whether to search the previously fetched commands first. If no commands have
            been fetched, they are fetched. A command that is not found is requested
            separately.
        command_type : Optional[ApplicationCommandType]
            The type of command to search for in the fetched commands. If omitted, all
            types are searched.
        scope: discord.Guild | int | None
            The guild in which the command is registered. If omitted, the command is
            global.

        Returns
        -------
        ApplicationCommand
            The command registered on Discord.
        """
        guild_id = _scope_id(scope)
        if use_cached:
            cached = await self._fetch_command_cached(guild_id)
            if command_type is not None:
                cached = [cached[ApplicationCommandType(command_type) - 1]]
            for commands in cached:
                for command in commands.values():
                    if str(command.id) == str(command_id):
                        return command
        data = await self._request_commands("GET", guild_id, command_id)
        self._store_command(data, guild_id)
        return from_payload(data)

    async def overwrite_commands(
        self,
        commands: Iterable[ApplicationCommand],
        *,
        scope: discord.abc.Snowflake | int | None = None,
    ) -> list[dict[str, command_types]]:
        """Replace all commands of a scope. An empty list deletes all commands.

        Discord does not allow deleting the entry point command of an Activity with this
        method. It is kept unless ``commands`` contains another entry point command. To
        delete it, use :meth:`delete_command`.

        Parameters
        ----------
        commands: Iterable[ApplicationCommand]
            The new commands.
        scope: discord.Guild | int | None
            The guild whose commands are replaced. If omitted, the global commands are
            replaced.

        Returns
        -------
        list[dict[str, ApplicationCommand]]
            The registered commands, in the format of :meth:`fetch_commands`.
        """
        guild_id = _scope_id(scope)
        commands = list(commands)
        entry_point = ApplicationCommandType.PRIMARY_ENTRY_POINT
        async with self._get_sync_lock():
            payload = [self._command_payload(x, guild_id) for x in commands]
            if guild_id is None and all(x.type != entry_point for x in commands):
                payload += [
                    {key: x[key] for key in _WRITABLE_FIELDS if x.get(key) is not None}
                    for x in await self._request_command_list(None)
                    if x["type"] == entry_point
                ]
            check_command_counts(payload, guild_id)
            data = await self._request_commands("PUT", guild_id, json=payload)
            result = self._store_scope(data, guild_id)

        if guild_id is None:
            for command in self._local_commands(None) + commands:
                remote = self._match_remote(command, result)
                self._remember_id(command, remote.id if remote else 0, None)
        return result

    # Policy
    def set_sync_command(
        self, policy: SyncCommand, scope: discord.abc.Snowflake | int | None = None
    ) -> None:
        """Set the policy that specifies the allowed operations of the synchronization.

        When the client is ready, all commands of the scope are synchronized according
        to the policy, which takes precedence over ``global_sync_command`` and
        ``sync_command``. The policy also applies when commands are added or removed
        later, and is the default of :meth:`apply_sync_commands`.

        Parameters
        ----------
        policy: SyncCommand
            The allowed operations.
        scope: discord.Guild | int | None
            The guild to which the policy applies. If omitted, it applies to the global
            commands.
        """
        if not isinstance(policy, SyncCommand):
            raise TypeError(f"policy must be a SyncCommand, not {policy!r}")
        self._sync_policies[_scope_id(scope)] = policy

    def get_sync_command(
        self, scope: discord.abc.Snowflake | int | None = None
    ) -> SyncCommand | None:
        """The policy set with :meth:`set_sync_command`, or ``None``."""
        return self._sync_policies.get(_scope_id(scope))

    def remove_sync_command(
        self, scope: discord.abc.Snowflake | int | None = None
    ) -> None:
        """Remove the policy set with :meth:`set_sync_command`."""
        self._sync_policies.pop(_scope_id(scope), None)

    # Synchronization
    async def plan_sync_commands(
        self, scope: discord.abc.Snowflake | int | None = None
    ) -> SyncPlan:
        """Compare the commands of a scope with Discord without changing them.

        Policies are not applied. The result contains all differences.

        Parameters
        ----------
        scope: discord.Guild | int | None
            The guild to compare. If omitted, the global commands are compared.

        Returns
        -------
        SyncPlan
            The operations that the synchronization would perform.
        """
        guild_id = _scope_id(scope)
        async with self._get_sync_lock():
            fetched = await self._fetch_scope(guild_id)
            return self._make_plan(
                guild_id, fetched, self._local_commands(guild_id), delete_missing=True
            )

    async def apply_sync_commands(
        self,
        scope: discord.abc.Snowflake | int | None = None,
        policy: SyncCommand | None = None,
    ) -> SyncResult:
        """Synchronize the commands of a scope with Discord immediately.

        The client must be logged in, but does not need to be ready. All commands
        registered on the client are synchronized, regardless of ``sync_command``. The
        entry point command of an Activity is not deleted.

        Failures do not raise an exception, and the remaining commands are processed.
        Failed commands are included in :attr:`SyncResult.failures`, logged, and
        dispatched as ``on_command_sync_error(command, error)``. If the registered
        commands cannot be fetched, nothing is changed and :attr:`SyncResult.error` is
        set.

        Parameters
        ----------
        scope: discord.Guild | int | None
            The guild to synchronize. If omitted, the global commands are synchronized.
        policy: SyncCommand | None
            The allowed operations. Defaults to the policy set with
            :meth:`set_sync_command`. Without a policy, all operations are allowed.

        Returns
        -------
        SyncResult
            The result for each command.
        """
        guild_id = _scope_id(scope)
        if policy is None:
            policy = self._sync_policies.get(guild_id)
        elif not isinstance(policy, SyncCommand):
            raise TypeError(f"policy must be a SyncCommand, not {policy!r}")
        return await self._synchronize_commands(
            self._local_commands(guild_id),
            guild_id=guild_id,
            delete_missing=True,
            policy=policy,
        )

    def _local_commands(self, guild_id: int | None) -> list[ApplicationCommand]:
        """The commands in the code that belong to a scope."""
        if guild_id is not None:
            return self._get_guild_commands(guild_id)
        return [x for commands in self._interactions for x in commands.values()]

    def _is_registered(self, command: ApplicationCommand) -> bool:
        """Whether this global command object is currently added to the client."""
        return any(x is command for x in self._local_commands(None))

    def _is_sync_wanted(self, item: SyncPlanItem) -> bool:
        """Whether an item still applies.

        Commands can be added and removed while requests are in flight.
        """
        guild_id = item.key.guild_id
        if guild_id is not None:
            local = self._find_guild_command(guild_id, item.key.type, item.key.name)
            if item.operation is SyncOperation.delete:
                return local is None and not self._has_left_guild(guild_id)
            return item.local is None or local is item.local
        if item.operation is SyncOperation.delete:
            return all(
                _command_key(x, None) != item.key for x in self._local_commands(None)
            )
        return item.local is None or self._is_registered(item.local)

    def _get_sync_lock(self) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        if self._sync_lock is None or self._sync_lock[0] is not loop:
            self._sync_lock = (loop, asyncio.Lock())
        return self._sync_lock[1]

    def _make_plan(
        self,
        guild_id: int | None,
        fetched: list[dict[str, ApplicationCommand]],
        commands: Iterable[ApplicationCommand],
        delete: Iterable[ApplicationCommand] = (),
        delete_missing: bool = False,
        policy: SyncCommand | None = None,
    ) -> SyncPlan:
        """Compare local commands with the registered ones, see _synchronize_commands()."""
        wanted = {_command_key(x, guild_id): x for x in commands}
        obsolete = {
            key: x for x in delete if (key := _command_key(x, guild_id)) not in wanted
        }

        changes, handled = [], set()
        for key, command in wanted.items():
            remote = self._match_remote(command, fetched)
            operation = SyncOperation.create
            if remote is not None:
                operation = SyncOperation.edit
                handled.add(_command_key(remote, guild_id))
            error = None
            try:
                # Both may raise, for example because of an invalid type of an option.
                try:
                    self._command_payload(command, guild_id)
                except CommandLimitError:
                    # What Discord already has is not sent again.
                    if remote is None or command != remote:
                        raise
                if remote is not None and command == remote:
                    operation = SyncOperation.unchanged
            except Exception as e:
                error = e
            changes.append(SyncPlanItem(operation, key, command, remote, error))

        registered = {
            _command_key(x, guild_id): x for group in fetched for x in group.values()
        }
        # Deletions come first, because the number of commands is limited.
        deletions, kept = [], []
        for key in {**obsolete, **(registered if delete_missing else {})}:
            if key in handled:
                continue
            item = SyncPlanItem(
                SyncOperation.delete, key, obsolete.get(key), registered.get(key)
            )
            if (
                item.remote is None
                # Discord creates the entry point itself when Activities are enabled.
                or key.type == ApplicationCommandType.PRIMARY_ENTRY_POINT
            ):
                kept.append(
                    dataclasses.replace(item, operation=SyncOperation.unchanged)
                )
            else:
                deletions.append(item)

        # What stays at Discord and what is created before must leave room.
        counts = collections.Counter(key.type for key in registered)
        if policy is None or policy.delete:
            counts.subtract(item.key.type for item in deletions)
        for index, item in enumerate(changes):
            if item.operation is not SyncOperation.create or item.error is not None:
                continue
            count = counts[item.key.type] + 1
            try:
                check_command_count(item.key.type, count, item.key.name, guild_id)
            except CommandLimitError as e:
                changes[index] = dataclasses.replace(item, error=e)
            else:
                counts[item.key.type] = count
        return SyncPlan(guild_id, (*deletions, *changes, *kept))

    async def _synchronize_commands(
        self,
        commands: Iterable[ApplicationCommand] = (),
        *,
        guild_id: int | None = None,
        delete: Iterable[ApplicationCommand] = (),
        delete_missing: bool = False,
        policy: SyncCommand | None = None,
        use_cached: bool = False,
    ) -> SyncResult:
        """Synchronize the given commands in one scope.

        Every synchronization ends up here. Calls run one at a time; the caller must not
        hold the lock. The client has to be logged in, but not ready. Nothing but the
        cancellation of the task is raised: failures are logged, dispatched as
        ``command_sync_error`` and returned.

        Parameters
        ----------
        commands: Iterable[ApplicationCommand]
            Commands to create, or to edit if they differ.
        guild_id: int | None
            The scope.
        delete: Iterable[ApplicationCommand]
            Commands to delete, identified by type and name. One that is also in
            ``commands`` is not deleted, one that is not registered counts as unchanged.
        delete_missing: bool
            Also delete all other commands of the scope. If this is ``False``, they are
            not touched and not part of the result.
        policy: SyncCommand | None
            The allowed changes, ``None`` for all.
        use_cached: bool
            Compare with the cached commands instead of fetching them, if there are any.
        """
        commands, delete = list(commands), list(delete)
        policy = policy or SyncCommand()
        async with self._get_sync_lock():
            try:
                if use_cached:
                    fetched = await self._fetch_command_cached(guild_id)
                else:
                    fetched = await self._fetch_scope(guild_id)
            except Exception as e:
                where = "global" if guild_id is None else f"guild {guild_id}"
                log.error(
                    "Failed to fetch the %s commands, nothing is synchronized: %s",
                    where,
                    e,
                    exc_info=e,
                )
                return self._fail_all(guild_id, commands, delete, e)

            plan = self._make_plan(
                guild_id, fetched, commands, delete, delete_missing, policy
            )
            return SyncResult(
                guild_id, tuple([await self._apply_item(x, policy) for x in plan.items])
            )

    def _fail_all(
        self,
        guild_id: int | None,
        commands: list[ApplicationCommand],
        delete: list[ApplicationCommand],
        error: Exception,
    ) -> SyncResult:
        items = {
            _command_key(x, guild_id): (operation, x)
            for operation, group in (
                (SyncOperation.delete, delete),
                (SyncOperation.create, commands),
            )
            for x in group
        }
        for _, command in items.values():
            self.dispatch("command_sync_error", command, error)
        return SyncResult(
            guild_id,
            tuple(
                SyncResultItem(
                    SyncPlanItem(operation, key, command), SyncStatus.failed, error
                )
                for key, (operation, command) in items.items()
            ),
            error,
        )

    async def _apply_item(
        self, item: SyncPlanItem, policy: SyncCommand
    ) -> SyncResultItem:
        guild_id, local, remote = item.key.guild_id, item.local, item.remote
        if local is not None and remote is not None:
            self._remember_id(local, remote.id, guild_id)
        if item.operation is SyncOperation.unchanged and item.error is None:
            return SyncResultItem(item, SyncStatus.unchanged)
        if not policy.allows(item.operation) or not self._is_sync_wanted(item):
            return SyncResultItem(item, SyncStatus.skipped)

        try:
            if item.error is not None:
                raise item.error
            if item.operation is SyncOperation.create:
                await self._create_remote(local, guild_id)
            elif item.operation is SyncOperation.edit:
                await self._edit_remote(local, remote.id, guild_id)
            else:
                try:
                    await self._delete_remote(local or remote, remote.id, guild_id)
                except discord.NotFound as e:
                    if e.code != _UNKNOWN_COMMAND:
                        raise
                    self._discard_command(remote.id, guild_id)  # Already deleted.
        except Exception as e:
            log.error(
                'Failed to %s command "%s": %s',
                item.operation.value,
                item.key.name,
                e,
                exc_info=e,
            )
            # The cache may be the reason. Without it the next call fetches the list.
            self._fetch_interactions.pop(guild_id, None)
            self.dispatch("command_sync_error", local or remote, e)
            return SyncResultItem(item, SyncStatus.failed, e)
        return SyncResultItem(item, SyncStatus.applied)

    async def _sync_command_scheduled(self, command: command_types, registered: bool):
        """Sync a command added or removed while the client is ready."""
        if registered != self._is_registered(command):
            return
        await self._synchronize_commands(
            [command] if registered else [],
            delete=[] if registered else [command],
            policy=self._sync_policies.get(None),
            use_cached=True,
        )

    def _request_command_sync(self, command: command_types, registered: bool) -> None:
        """Sync a command that was just added to or removed from the client.

        This happens right away, or once the client is ready.
        """
        if self.is_ready():
            self._schedule_event(
                self._sync_command_scheduled,
                "sync_command",
                command=command,
                registered=registered,
            )
        elif registered:
            self._sync_before_ready_register.append(command)
        else:
            self._sync_before_ready_popping.append(command)

    async def _sync_command_task(self):
        """Synchronize once, when the client is ready for the first time.

        ``on_ready`` is dispatched again after a reconnect. Nothing is repeated then, not
        even what has failed.
        """
        # No await before the queues are empty: an overlapping call finds nothing to do.
        first, self._global_sync_done = not self._global_sync_done, True
        # A command may have been removed or added again since it was queued.
        added = [x for x in self._sync_before_ready_register if self._is_registered(x)]
        removed = [
            x for x in self._sync_before_ready_popping if not self._is_registered(x)
        ]
        guilds: dict[int, list[tuple[ApplicationCommand, bool]]] = {}
        for key, change in self._guild_sync_queue.items():
            guilds.setdefault(key.guild_id, []).append(change)
        self._guild_sync_queue.clear()
        self._sync_before_ready_register.clear()
        self._sync_before_ready_popping.clear()

        policy = self._sync_policies.get(None)
        if first and policy is not None:
            await self.apply_sync_commands()
        elif added or removed or (first and self.global_sync_command):
            await self._synchronize_commands(
                added,
                delete=removed,
                delete_missing=first and self.global_sync_command,
                policy=policy,
            )
        if first:
            for guild_id in [x for x in self._sync_policies if x is not None]:
                guilds.pop(guild_id, None)
                await self.apply_sync_commands(guild_id)
        for guild_id, changes in guilds.items():
            await self._sync_guild_commands(guild_id, changes)

    # Guild commands
    def _request_guild_sync(
        self, guild_id: int, command: ApplicationCommand, registered: bool
    ) -> None:
        """:meth:`_request_command_sync` for a command that was added to or removed from
        one guild."""
        if self.is_ready():
            self._schedule_event(
                self._sync_guild_commands,
                "sync_command",
                guild_id,
                [(command, registered)],
                use_cached=True,
            )
        else:
            self._guild_sync_queue[_command_key(command, guild_id)] = (
                command,
                registered,
            )

    async def _sync_guild_commands(
        self,
        guild_id: int,
        changes: list[tuple[ApplicationCommand, bool]],
        use_cached: bool = False,
    ) -> None:
        """Sync commands that were added or removed, unless that was undone since."""
        commands, delete = [], []
        for command, registered in changes:
            local = self._find_guild_command(guild_id, command.type, command.name)
            if registered and local is command:
                commands.append(command)
            elif (
                not registered and local is None and not self._has_left_guild(guild_id)
            ):
                delete.append(command)
        if commands or delete:
            await self._synchronize_commands(
                commands,
                guild_id=guild_id,
                delete=delete,
                policy=self._sync_policies.get(guild_id),
                use_cached=use_cached,
            )

    async def _sync_guild_scope(
        self, guild_id: int, commands: Iterable[ApplicationCommand], registered: bool
    ) -> SyncResult:
        """Sync the commands of a scope that a guild was added to or removed from."""
        for command in commands:
            key = _command_key(command, guild_id)
            if self._guild_sync_queue.get(key, (None,))[0] is command:
                del self._guild_sync_queue[key]  # Not once more when ready.
        return await self._synchronize_commands(
            commands if registered else (),
            guild_id=guild_id,
            delete=() if registered else commands,
            policy=self._sync_policies.get(guild_id),
        )
