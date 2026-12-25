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
import logging

import discord

from .commands import ApplicationCommand, command_types, from_payload
from .enums import ApplicationCommandType
from .errors import CommandNotFound, CommandRegistrationError

__all__ = []

log = logging.getLogger()


class SyncMixin:
    """Manages the commands registered at Discord and keeps them in sync."""

    def _init_sync(self, global_sync_command: bool) -> None:
        self.global_sync_command = global_sync_command

        self._application_id_value = None
        self._fetch_interactions: list[dict[str, ApplicationCommand]] | None = None

        # Created on first use so that it belongs to the running event loop.
        self._sync_lock: asyncio.Lock | None = None
        self._global_sync_done: bool = False

        # Commands added or removed before the client is ready.
        self._sync_before_ready_register: list[command_types] = []
        self._sync_before_ready_popping: list[command_types] = []

    # Application ID (from store data)
    async def _application_id(self):
        if self._application_id_value is None:
            application_info: discord.AppInfo = await self.application_info()
            self._application_id_value = application_info.id
        return self._application_id_value

    # Command
    async def register_command(self, command: ApplicationCommand):
        """
        Register application commands with Discord Bot.

        Parameters
        ----------
        command: ApplicationCommand
            Application Command to register with discord bot.
        """
        command_ids = await self._fetch_command_cached()
        if command.name in command_ids[command.type.value - 1]:
            raise CommandRegistrationError(command.name)

        data = await self.http.upsert_global_command(
            await self._application_id(), payload=command.to_register_dict()
        )
        self._store_command(data)
        return data

    async def _find_command(
        self, command: ApplicationCommand, command_id: int
    ) -> int | None:
        command_id = command_id or command.id
        if not command_id:
            command_ids = await self._fetch_command_cached()
            if command.name not in command_ids[command.type.value - 1]:
                raise CommandNotFound(f'Command "{command.name}" is not found')

            command_id = command_ids[command.type.value - 1][command.name].id
        return command_id

    async def edit_command(
        self, command: ApplicationCommand, command_id: int | None = None
    ):
        """Edit application commands with Discord Bot.

        Parameters
        ----------
        command : ApplicationCommand
            Application Command to edit with discord bot.
        command_id : Optional[int]
            Edit application command's id
        """
        command_id = await self._find_command(command, command_id)
        data = await self.http.edit_global_command(
            await self._application_id(),
            command_id=command_id,
            payload=command.to_register_dict(),
        )
        self._store_command(data)
        return data

    async def delete_command(self, command: ApplicationCommand, command_id: int = None):
        """Delete application commands with Discord Bot.

        Parameters
        ----------
        command : ApplicationCommand
            Application Command to delete with discord bot.
        command_id : Optional[int]
            Delete application command's id
        """
        command_id = await self._find_command(command, command_id)
        data = await self.http.delete_global_command(
            await self._application_id(), command_id=command_id
        )
        self._discard_command(command_id)
        return data

    def _store_command(self, data: dict):
        """Put a command received from Discord into the cache, if the cache is loaded."""
        if self._fetch_interactions is None or data["type"] not in (1, 2, 3):
            return
        command = from_payload(data)
        # The command may have been renamed, so the old entry has another name.
        self._discard_command(command.id)
        self._fetch_interactions[command.type.value - 1][command.name] = command

    def _discard_command(self, command_id: int | str):
        for commands in self._fetch_interactions or []:
            for name, command in list(commands.items()):
                if str(command.id) == str(command_id):
                    del commands[name]

    async def fetch_commands(self) -> list[dict[str, command_types]]:
        """Fetch and update all application commands registered in discord to discord bot."""
        data = await self.http.get_global_commands(await self._application_id())
        result = [{}, {}, {}]  # list order: [
        #     ApplicationCommandType.CHAT_INPUT,
        #     ApplicationCommandType.USER,
        #     ApplicationCommandType.MESSAGE
        # ]
        for x in data:
            # Other types, such as the Activity entry point (4), are not supported.
            # Leaving them out of the cache also keeps global sync from deleting them.
            if x["type"] not in (1, 2, 3):
                continue
            _x = from_payload(x)
            result[_x.type.value - 1][_x.name] = _x
        self._fetch_interactions = result
        return result

    async def fetch_command(
        self,
        command_id: int,
        use_cached: bool = False,
        command_type: ApplicationCommandType = None,
    ) -> command_types:
        """Fetches and updates the application commands specified in the discord to the client.

        Parameters
        ----------
        command_id : int
            ID of application command to load
        use_cached : Optional[bool]
            Look for it in preloaded application command list.
            If application command list is not found in preloaded list, it is automatically updated.
        command_type : Optional[ApplicationCommandType]
            Application Command Type to look for in the cache. All types if not given.

        Returns
        -------
            Retrieves application command data registered in discord.
        """
        if use_cached:
            cached = await self._fetch_command_cached()
            if command_type is not None:
                cached = [cached[command_type.value - 1]]
            for commands in cached:
                for command in commands.values():
                    if str(command.id) == str(command_id):
                        return command
        data = await self.http.get_global_command(
            application_id=await self._application_id(), command_id=command_id
        )
        self._store_command(data)
        return from_payload(data)

    async def _fetch_command_cached(self) -> list[dict[str, ApplicationCommand]]:
        if self._fetch_interactions is None:
            await self.fetch_commands()
        return self._fetch_interactions

    async def _sync_command(self, command: command_types):
        await self.wait_until_ready()
        fetch_data = await self._fetch_command_cached()
        if command.name in fetch_data[command.type.value - 1].keys():
            command_id = fetch_data[command.type.value - 1][command.name].id
            if command.name in self._interactions[command.type.value - 1]:
                self._interactions[command.type.value - 1][command.name].id = command_id
            if fetch_data[command.type.value - 1][command.name] != command:
                await self.edit_command(command=command)
        else:
            await self.register_command(command)
        return

    async def _sync_command_popping(self, command: command_types):
        await self.wait_until_ready()
        fetch_data = await self._fetch_command_cached()
        if command.name in fetch_data[command.type.value - 1].keys():
            command_id = fetch_data[command.type.value - 1][command.name].id
            await self.delete_command(command, command_id=command_id)
        return

    def _is_sync_wanted(self, command: command_types, registered: bool) -> bool:
        """Whether a sync requested when the command was added or removed still applies."""
        current = self._interactions[command.type.value - 1].get(command.name)
        return current is command if registered else current is None

    def _get_sync_lock(self) -> asyncio.Lock:
        if self._sync_lock is None:
            self._sync_lock = asyncio.Lock()
        return self._sync_lock

    async def _sync_command_scheduled(self, command: command_types, registered: bool):
        """Sync a command added or removed while the client is ready."""
        # Requests run one at a time: a second one must not read the cache
        # while the first is still changing the command on Discord.
        async with self._get_sync_lock():
            if not self._is_sync_wanted(command, registered):
                return
            if registered:
                await self._sync_command(command=command)
            else:
                await self._sync_command_popping(command=command)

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
        # on_ready is dispatched again after a reconnect and may overlap with itself.
        async with self._get_sync_lock():
            error = None
            if len(self._sync_before_ready_register) != 0:
                log.info(
                    f"Register registered commands before bot is ready. List: "
                    f"{', '.join([x.name for x in self._sync_before_ready_register])}"
                )
            for queue, sync, registered in (
                (self._sync_before_ready_register, self._sync_command, True),
                (
                    self._sync_before_ready_popping,
                    self._sync_command_popping,
                    False,
                ),
            ):
                for command in list(queue):
                    # A command kept for a retry may have been removed or added again
                    # in the meantime, which makes the request obsolete.
                    if self._is_sync_wanted(command, registered):
                        try:
                            await sync(command=command)
                        except Exception as e:
                            log.warning(f'Failed to sync command "{command.name}": {e}')
                            error = error or e
                            continue
                    # Not list.remove(): commands with equal fields compare equal.
                    del queue[next(i for i, x in enumerate(queue) if x is command)]

            if self.global_sync_command and not self._global_sync_done:
                log.info(
                    "global_sync_command is activated. Delete unregistered commands on client."
                )
                # Fetched again so that a retry does not delete what is already gone.
                fetched = await self.fetch_commands()
                unregistered = [
                    command
                    for index in range(3)
                    for name, command in fetched[index].items()
                    if name not in self._interactions[index]
                ]
                for command in unregistered:
                    # It may have been added while an earlier delete was in flight.
                    if command.name in self._interactions[command.type.value - 1]:
                        continue
                    await self.delete_command(command, command_id=command.id)
                self._global_sync_done = True

            if error is not None:
                raise error
