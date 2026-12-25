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

import discord
from discord.ext import commands
from discord.state import ConnectionState

from ._types import CoroutineFunction, UserCheck
from .core import SubCommand, SubCommandGroup
from .enums import ApplicationCommandType
from .errors import CheckFailure
from .interaction import (
    ApplicationContext,
    AutocompleteContext,
    ComponentsContext,
    create_context,
)
from .message import Message
from .utils import async_all

__all__ = []


class DispatchMixin:
    """Handles the gateway events this package needs and runs the commands."""

    def _init_dispatch(self) -> None:
        self._checks: list[UserCheck] = []

        # Name-mangled and kept out of ``extra_events`` so that user code can not
        # replace or remove them by accident.
        self.__handlers: dict[str, CoroutineFunction] = {
            "ready": self.__handle_ready,
            "interaction": self.__handle_interaction,
            "message": self.__handle_message,
        }

    def _get_event_handler(self, event_name: str) -> CoroutineFunction | None:
        """The internal handler to schedule for an event that is being dispatched."""
        return self.__handlers.get(event_name)

    # Gateway events
    async def __handle_ready(self):
        await self._sync_command_task()

    async def __handle_interaction(self, interaction: discord.Interaction):
        ctx = create_context(interaction, self)
        if interaction.type is discord.InteractionType.application_command:
            await self._receive_command(ctx)
        elif interaction.type is discord.InteractionType.component:
            await self._receive_component(ctx)
        elif interaction.type is discord.InteractionType.autocomplete:
            await self._receive_autocomplete(ctx)
        elif interaction.type is discord.InteractionType.modal_submit:
            await self._receive_modal(ctx)

    async def __handle_message(self, message: discord.Message):
        # This runs for every message, so skip the conversion when nothing uses it.
        if (
            hasattr(self, "on_interaction_message")
            or self.extra_events.get("on_interaction_message")
            or self._listeners.get("interaction_message")  # Pending wait_for() calls
        ):
            self._connection.dispatch(
                "interaction_message", Message.from_message(message)
            )

    # Received interactions
    async def _receive_command(self, ctx: ApplicationContext) -> None:
        """Everything that happens for a command the client received."""
        # Activity entry point commands (type 4) can not be registered here.
        if ctx.application_type > len(self._interactions):
            return
        if len(self._interactions[ctx.application_type - 1]) != 0:
            self._connection.dispatch("interaction_command", ctx)

    async def _receive_autocomplete(self, ctx: AutocompleteContext) -> None:
        """Everything that happens for an autocomplete request the client received."""
        self._connection.dispatch("autocomplete", ctx)

    # Application Context
    async def process_interaction(self, ctx: ApplicationContext):
        _state: ConnectionState = self._connection
        command = self._interactions[ctx.application_type - 1].get(ctx.name)
        if command is None:
            return

        _state.dispatch("command", ctx)

        try:
            func = ctx.function = command
            if command.cog is not None:
                ctx.parents = command.cog

            if await self.can_run(ctx):
                _option = {}
                if ctx.application_type == ApplicationCommandType.CHAT_INPUT.value:
                    _option = ctx.options
                    is_subcommand = getattr(command, "is_subcommand", False)
                    if is_subcommand:
                        options = command.options
                        selected = ctx.options
                        if "subcommand_group" in ctx.options:
                            sub_command_group = ctx.options["subcommand_group"]
                            selected = sub_command_group.options
                            for opt in command.options:
                                if (
                                    isinstance(opt, SubCommandGroup)
                                    and sub_command_group.name == opt.name
                                ):
                                    options = opt.options
                                    break
                        sub_command = selected["subcommand"]
                        for opt in options:
                            if opt.name == sub_command.name and isinstance(
                                opt, SubCommand
                            ):
                                ctx.function = func = opt
                                ctx.parents = None
                                if opt.cog is not None:
                                    ctx.parents = opt.cog
                                _option = sub_command.options
                                break
                if await func.can_run(ctx):
                    if ctx.application_type == ApplicationCommandType.CHAT_INPUT.value:
                        for f_opt in copy.copy(_option).keys():
                            for opt in func.options:
                                if opt.name == f_opt and opt.parameter_name != f_opt:
                                    _option[opt.parameter_name] = _option.pop(f_opt)
                                elif opt.name == f_opt:
                                    break
                        await func.callback(ctx, **_option)
                    else:
                        await func.callback(ctx)
                else:
                    raise CheckFailure("The check functions for command failed.")
            else:
                raise CheckFailure("The global check once functions failed.")
        except Exception as error:
            if isinstance(error, commands.CheckFailure):
                _state.dispatch("command_permission_error", ctx, error)
            _state.dispatch("interaction_command_error", ctx, error)
            raise error
        else:
            _state.dispatch("command_complete", ctx)
        return

    async def on_interaction_command(self, ctx: ApplicationContext):
        await self.process_interaction(ctx)
        return

    async def can_run(self, ctx: ApplicationContext | ComponentsContext) -> bool:
        data = self._checks
        if len(data) == 0:
            return True

        return await async_all(f(ctx) for f in data)  # type: ignore
