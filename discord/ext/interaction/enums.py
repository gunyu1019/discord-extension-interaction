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

from enum import Enum, IntEnum

__all__ = [
    "ApplicationCommandType",
    "ApplicationContextType",
    "ApplicationIntegrationType",
    "ActivityHandler",
    "CommandPermissionType",
    "MenuActionItemStyle",
    "ThumbnailSize",
    "SyncOperation",
    "SyncStatus",
]


class ApplicationCommandType(IntEnum):
    """The type of an application command."""

    #: A slash command.
    CHAT_INPUT = 1
    #: A user command, displayed in the context menu of a user.
    USER = 2
    #: A message command, displayed in the context menu of a message.
    MESSAGE = 3
    #: The entry point command of an Activity.
    PRIMARY_ENTRY_POINT = 4


class ApplicationContextType(IntEnum):
    """The places in which an application command can be used."""

    #: Guilds.
    GUILD = 0
    #: Direct messages with the bot.
    BOT_DM = 1
    #: Direct messages with other users and group DMs.
    PRIVATE_CHANNEL = 2


class ApplicationIntegrationType(IntEnum):
    """The installation types of an application."""

    #: Installed to a guild.
    GUILD_INSTALL = 0
    #: Installed to the account of a user.
    USER_INSTALL = 1


class ActivityHandler(IntEnum):
    """The handler types of an entry point command."""

    #: The bot handles the command.
    APP_HANDLER = 1
    #: Discord launches the Activity. No event is sent to the bot.
    DISCORD_LAUNCH_ACTIVITY = 2


class CommandPermissionType(IntEnum):
    """The target types of a command permission."""

    #: A role.
    ROLE = 1
    #: A user.
    USER = 2
    #: A channel.
    CHANNEL = 3


class MenuActionItemStyle(IntEnum):
    """The style of an overflow menu item."""

    #: A regular action.
    default = 1
    #: An irreversible action.
    danger = 2
    #: Opens a URL.
    link = 3


class ThumbnailSize(IntEnum):
    """The display size of a thumbnail."""

    #: Large. Reduced if the available space is limited.
    large_responsive = 0
    #: Large.
    large = 1
    #: Medium. Reduced if the available space is limited.
    medium_responsive = 2
    #: Medium.
    medium = 3
    #: Small.
    small = 4


class SyncOperation(Enum):
    """The operation required to synchronize a command."""

    #: The command is not registered on Discord.
    create = "create"
    #: The command differs from the command registered on Discord.
    edit = "edit"
    #: The command is not defined in the code.
    delete = "delete"
    #: The command is identical to the command registered on Discord.
    unchanged = "unchanged"


class SyncStatus(Enum):
    """The result of synchronizing a command."""

    #: The operation was completed.
    applied = "applied"
    #: The operation is not allowed by the policy or is no longer required.
    skipped = "skipped"
    #: No change was required.
    unchanged = "unchanged"
    #: The operation failed.
    failed = "failed"
