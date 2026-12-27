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

# What a synchronization may do, plans and reports. _client_sync carries it out.

import dataclasses
from collections.abc import Sequence

import discord

from .application_command import ApplicationCommand
from .enums import ApplicationCommandType, SyncOperation, SyncStatus

__all__ = [
    "CommandKey",
    "SyncCommand",
    "SyncPlanItem",
    "SyncPlan",
    "SyncResultItem",
    "SyncResult",
]


@dataclasses.dataclass(frozen=True)
class CommandKey:
    """The attributes that identify a command on Discord, other than its ID.

    Attributes
    ----------
    name: str
        The name of the command.
    type: ApplicationCommandType
        The type of the command.
    guild_id: int | None
        The ID of the guild in which the command is registered. ``None`` for a global
        command.
    """

    name: str
    type: ApplicationCommandType
    guild_id: int | None = None


@dataclasses.dataclass(frozen=True)
class SyncCommand:
    """The policy that specifies the allowed operations of the synchronization.

    Attributes
    ----------
    create: bool
        Whether to register commands that are not registered on Discord.
    edit: bool
        Whether to edit commands that differ from the code.
    delete: bool
        Whether to delete commands that are not defined in the code.
    """

    create: bool = True
    edit: bool = True
    delete: bool = True

    def allows(self, operation: SyncOperation) -> bool:
        """Check whether the policy allows an operation."""
        return operation is SyncOperation.unchanged or getattr(self, operation.value)


@dataclasses.dataclass(frozen=True, eq=False)
class SyncPlanItem:
    """The operation required to synchronize a command.

    Attributes
    ----------
    operation: SyncOperation
        The required operation.
    key: CommandKey
        The name, type and guild of the command.
    local: ApplicationCommand | None
        The command defined in the code, or ``None``.
    remote: ApplicationCommand | None
        The command registered on Discord, or ``None``.
    error: Exception | None
        The reason why the command cannot be sent. Applying the item fails with this
        exception.
    """

    operation: SyncOperation
    key: CommandKey
    local: ApplicationCommand | None = None
    remote: ApplicationCommand | None = None
    error: Exception | None = None


@dataclasses.dataclass(frozen=True, eq=False)
class SyncPlan:
    """The differences between the code and Discord for a scope.

    Attributes
    ----------
    guild_id: int | None
        The ID of the compared guild. ``None`` for the global commands.
    items: Sequence[SyncPlanItem]
        An item for each command, in the order of execution.
    """

    guild_id: int | None
    items: Sequence[SyncPlanItem]


@dataclasses.dataclass(frozen=True, eq=False)
class SyncResultItem:
    """The result of a command.

    Attributes
    ----------
    item: SyncPlanItem
        The planned operation.
    status: SyncStatus
        The status. ``skipped`` means that the operation is not allowed by the policy,
        or that the command was added or removed again in the meantime.
    error: Exception | None
        The cause if the status is ``failed``.
    """

    item: SyncPlanItem
    status: SyncStatus
    error: Exception | None = None


@dataclasses.dataclass(frozen=True, eq=False)
class SyncResult:
    """The result of a synchronization.

    Attributes
    ----------
    guild_id: int | None
        The ID of the synchronized guild. ``None`` for the global commands.
    items: Sequence[SyncResultItem]
        An item for each command.
    error: Exception | None
        Set if the commands registered on Discord could not be fetched. In this case
        nothing is changed, and all commands defined in the code are included in
        :attr:`failures` with this exception. The operation is ``create``, as the state
        on Discord is unknown.
    """

    guild_id: int | None
    items: Sequence[SyncResultItem]
    error: Exception | None = None

    @property
    def failures(self) -> list[SyncResultItem]:
        """The commands that failed."""
        return [x for x in self.items if x.status is SyncStatus.failed]


def _scope_id(scope: discord.abc.Snowflake | int | None) -> int | None:
    """The guild ID of a ``scope`` argument, ``None`` for the global scope."""
    if scope is None:
        return None
    scope = getattr(scope, "id", scope)
    if isinstance(scope, bool) or not isinstance(scope, int):
        raise TypeError(f"scope must be a guild ID or a discord.Guild, not {scope!r}")
    return scope


def _command_key(command: ApplicationCommand, guild_id: int | None) -> CommandKey:
    return CommandKey(command.name, command.type, guild_id)
