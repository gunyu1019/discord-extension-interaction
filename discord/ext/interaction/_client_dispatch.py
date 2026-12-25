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

import copy
import functools
import logging
from collections.abc import Callable, Iterable, Mapping
from typing import Any

import discord
from discord.ext import commands
from discord.state import ConnectionState

from ._types import CoroutineFunction
from .command_option import CommandOptionChoice
from .contexts import (
    ApplicationContext,
    AutocompleteContext,
    ComponentsContext,
    create_context,
)
from .decorator_command import (
    SubCommand,
    SubCommandGroup,
    _Autocompletable,
    decorator_command_types,
    get_call_arguments,
    get_localized_callback,
)
from .enums import ApplicationCommandType
from .message import Message

__all__ = []

log = logging.getLogger(__name__)

# Gateway event -> the event discord.py dispatches while it parses the payload.
_CAPTURED_EVENTS = {
    "INTERACTION_CREATE": "interaction",
    "MESSAGE_CREATE": "message",
}


def _to_choices(result: Any) -> list[CommandOptionChoice]:
    """The choices an autocomplete handler returned."""
    # A string or a dict is iterable, but is not meant as its characters or keys.
    if isinstance(result, (str, bytes, Mapping)) or not isinstance(result, Iterable):
        raise TypeError(
            f"An autocomplete handler must return a list of choices, not {result!r}."
        )
    choices = []
    for item in result:
        if isinstance(item, (str, int, float)) and not isinstance(item, bool):
            name = item if isinstance(item, str) else str(item)
            item = CommandOptionChoice(name, item)
        elif not isinstance(item, CommandOptionChoice):
            raise TypeError(
                f"A choice must be a CommandOptionChoice, str, int or float, "
                f"not {item!r}."
            )
        choices.append(item)
    return choices


class DispatchMixin:
    """Handles the gateway events this package needs and runs the commands."""

    def _init_dispatch(self) -> None:
        # Name-mangled and kept out of ``extra_events`` so that user code can not
        # replace or remove them by accident.
        self.__handlers: dict[str, CoroutineFunction] = {
            "ready": self.__handle_ready,
            "interaction": self.__handle_interaction,
            "message": self.__handle_message,
        }

        # Event name and payload of the gateway event that is being parsed.
        self._payload_in_parsing: tuple[str, dict[str, Any]] | None = None
        parsers = self._connection.parsers
        for gateway_event, event_name in _CAPTURED_EVENTS.items():
            if gateway_event in parsers:
                parsers[gateway_event] = self._capture_payload(
                    event_name, parsers[gateway_event]
                )

    # Raw payloads
    def _capture_payload(
        self, event_name: str, parser: Callable[[dict], None]
    ) -> Callable[[dict], None]:
        """Wrap a gateway parser of discord.py to remember the payload it parses.

        discord.py keeps no raw payload and drops component types it does not know.
        The parser dispatches its event before it returns, so the payload belongs to
        that event; see :meth:`_take_payload`.
        """

        def parse(data: dict) -> None:
            payload = data
            if event_name == "interaction":
                # discord.py and its Namespace add to and remove from the payload.
                # Messages are too frequent to copy; only their components are read.
                payload = copy.deepcopy(data)
            previous = self._payload_in_parsing
            self._payload_in_parsing = (event_name, payload)
            state = self._connection
            tree = getattr(state, "_command_tree", None)
            leave_out = event_name == "interaction" and self._is_unknown_to(
                tree, payload
            )
            if leave_out:
                state._command_tree = None
            try:
                parser(data)
            finally:
                self._payload_in_parsing = previous
                if leave_out:
                    state._command_tree = tree

        return parse

    def _is_unknown_to(
        self, tree: discord.app_commands.CommandTree | None, payload: dict[str, Any]
    ) -> bool:
        """Whether an interaction is for a command of this client that the tree lacks.

        A ``commands.Bot`` has a :class:`~discord.app_commands.CommandTree`, which would
        report every such command as an error, and whose ``on_error`` may respond to it.
        """
        if tree is None or payload.get("type") not in (2, 4):
            return False
        data = payload.get("data") or {}
        name, type_number = data.get("name"), data.get("type", 1)
        guild_id = data.get("guild_id")
        if guild_id is not None:
            command = self._find_guild_command(int(guild_id), type_number, name)
        elif type_number == ApplicationCommandType.PRIMARY_ENTRY_POINT:
            command = next(iter(self._interactions[type_number - 1].values()), None)
        elif type_number <= len(self._interactions):
            command = self._interactions[type_number - 1].get(name)
        else:
            command = None
        if command is None:
            return False
        if type_number == ApplicationCommandType.PRIMARY_ENTRY_POINT:
            return True  # A tree has no such commands.
        guilds = [None] if guild_id is None else [discord.Object(guild_id), None]
        return not any(
            tree.get_command(
                name, guild=guild, type=discord.AppCommandType(type_number)
            )
            for guild in guilds
        )

    def _take_payload(self, event_name: str, args: tuple) -> dict[str, Any] | None:
        """The raw payload of an event that is being dispatched.

        ``None`` if the event does not come from a gateway parser.
        """
        if self._payload_in_parsing is None or not args:
            return None
        parsed_name, payload = self._payload_in_parsing
        # Code that runs during the parsing may dispatch other events of that name.
        if parsed_name != event_name or str(getattr(args[0], "id", None)) != str(
            payload.get("id")
        ):
            return None
        self._payload_in_parsing = None
        return payload

    def _get_event_handler(
        self, event_name: str, args: tuple
    ) -> CoroutineFunction | None:
        """The internal handler to schedule for an event that is being dispatched.

        ``dispatch()`` calls this before anything else reacts to the event. What is
        only known at that moment is bound to the handler here rather than passed as
        an argument of the event, since ``on_error`` receives those.
        """
        handler = self.__handlers.get(event_name)
        if event_name == "guild_remove" and args:
            # Not in a handler, which would run after commands that are received now.
            # An outage dispatches ``guild_unavailable`` instead.
            self._forget_guild(args[0].id)
        if event_name == "interaction":
            inspected = None
            interaction_type = getattr(args[0], "type", None) if args else None
            if interaction_type is discord.InteractionType.component:
                inspected = self._inspect_component(args[0])
            elif interaction_type is discord.InteractionType.modal_submit:
                inspected = self._inspect_modal(args[0])
            return functools.partial(
                handler,
                payload=self._take_payload(event_name, args),
                inspected=inspected,
            )
        if event_name == "message":
            return functools.partial(
                handler, payload=self._take_payload(event_name, args)
            )
        return handler

    # Gateway events
    async def __handle_ready(self):
        await self._sync_command_task()

    async def __handle_interaction(
        self,
        interaction: discord.Interaction,
        *,
        payload: dict[str, Any] | None = None,
        inspected: Any = None,
    ):
        ctx = create_context(interaction, self, payload)
        if interaction.type is discord.InteractionType.application_command:
            await self._receive_command(ctx)
        elif interaction.type is discord.InteractionType.component:
            await self._receive_component(ctx, inspected)
        elif interaction.type is discord.InteractionType.autocomplete:
            await self._receive_autocomplete(ctx)
        elif interaction.type is discord.InteractionType.modal_submit:
            await self._receive_modal(ctx, inspected)

    async def __handle_message(
        self, message: discord.Message, *, payload: dict[str, Any] | None = None
    ):
        # This runs for every message, so skip the conversion when nothing uses it.
        if (
            hasattr(self, "on_interaction_message")
            or self.extra_events.get("on_interaction_message")
            or self._listeners.get("interaction_message")  # Pending wait_for() calls
        ):
            self._connection.dispatch(
                "interaction_message", Message.from_message(message, payload)
            )

    # Received interactions
    async def _receive_command(self, ctx: ApplicationContext) -> None:
        """Everything that happens for a command the client received."""
        # A command type that is newer than this package.
        if ctx.application_type > len(self._interactions):
            return
        if self._interactions[ctx.application_type - 1] or any(
            x.type == ctx.application_type for x in self._get_all_guild_commands()
        ):
            self._connection.dispatch("interaction_command", ctx)

    async def _receive_autocomplete(self, ctx: AutocompleteContext) -> None:
        """Everything that happens for an autocomplete request the client received.

        The handler of the focused option runs if there is one, otherwise
        ``on_autocomplete`` is dispatched. A command of a guild that this client does not
        have there (any more) is ignored.
        """
        found = self._find_invoked_command(ctx)
        if found is None and ctx.command_guild_id is not None:
            return
        if found is not None and isinstance(found[0], _Autocompletable):
            command = found[0]
            for focused in ctx.option_focused:
                handler = command._get_autocomplete_handler(focused)
                if handler is None:
                    continue
                ctx.function = command
                if command.cog is not None:
                    ctx.parents = command.cog
                await self._run_autocomplete_handler(handler, ctx)
                return
        self._connection.dispatch("autocomplete", ctx)

    async def _run_autocomplete_handler(
        self, handler: CoroutineFunction, ctx: AutocompleteContext
    ) -> None:
        """Run a handler, respond with what it returns and report its errors."""
        try:
            result = await handler(ctx)
            # ``is_done()`` also covers a response sent through ``interaction``.
            if result is None or ctx.interaction.response.is_done():
                return
            await ctx.autocomplete(_to_choices(result))
        except Exception as error:
            if not (
                hasattr(self, "on_autocomplete_error")
                or self.extra_events.get("on_autocomplete_error")
            ):
                log.error(
                    "Ignoring exception while handling the autocomplete of %r",
                    ctx.name,
                    exc_info=error,
                )
            self._connection.dispatch("autocomplete_error", ctx, error)

    # Application Context
    def _find_invoked_command(
        self, ctx: ApplicationContext
    ) -> tuple[decorator_command_types | SubCommand, dict[str, Any]] | None:
        """The command or subcommand an interaction is for, with its option values.

        ``None`` if this client does not have it. Also works for an
        :class:`AutocompleteContext`.
        """
        registered = self._interactions[ctx.application_type - 1]
        if ctx.command_guild_id is not None:
            # Where it is registered, not where it is used: a global command can have
            # the same name.
            command = self._find_guild_command(
                ctx.command_guild_id, ctx.application_type, ctx.name
            )
        elif ctx.application_type == ApplicationCommandType.PRIMARY_ENTRY_POINT:
            # An application has only one, whatever its name is.
            command = next(iter(registered.values()), None)
        else:
            command = registered.get(ctx.name)
        if command is None:
            return None
        if ctx.application_type != ApplicationCommandType.CHAT_INPUT.value:
            return command, {}
        values = ctx.options
        if not command.is_subcommand:
            return command, values

        for key, command_type in (
            ("subcommand_group", SubCommandGroup),
            ("subcommand", SubCommand),
        ):
            selected = values.get(key)
            if selected is None:
                if command_type is SubCommandGroup:
                    continue
                return None
            for child in command.options:
                if isinstance(child, command_type) and child.name == selected.name:
                    command, values = child, selected.options
                    break
            else:
                return None
        return command, values

    async def process_interaction(self, ctx: ApplicationContext):
        _state: ConnectionState = self._connection
        found = self._find_invoked_command(ctx)
        if found is None:
            return
        func, values = found

        try:
            ctx.function = func
            if func.cog is not None:
                ctx.parents = func.cog

            if not await self.can_run(ctx):
                raise commands.CheckFailure("The global check functions failed.")
            callback = get_localized_callback(func, ctx.locale)
            if ctx.application_type == ApplicationCommandType.CHAT_INPUT.value:
                await callback(ctx, **get_call_arguments(func, values))
            else:
                await callback(ctx)
        except Exception as error:
            _state.dispatch("interaction_command_error", ctx, error)
            raise error
        else:
            _state.dispatch("command_complete", ctx)
        return

    async def on_interaction_command(self, ctx: ApplicationContext):
        """Dispatched for every application command that is received.

        That includes a command this client does not have, for which
        ``ctx.is_context`` is ``False``. Nothing is dispatched while the client has no
        command of the received type at all.

        To observe the event, add a listener with ``@client.listener()``. This method
        is what runs the command: if you override it or replace it with
        ``@client.event``, call :meth:`process_interaction` there.
        """
        await self.process_interaction(ctx)
        return

    async def can_run(self, ctx: ApplicationContext | ComponentsContext) -> bool:
        """The condition for every command and component. Override it to add one.

        ``False``, or a raised :exc:`discord.ext.commands.CheckFailure`, stops the
        handler. The default allows everything.
        """
        return True
