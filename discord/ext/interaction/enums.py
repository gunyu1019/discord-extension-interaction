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
    #: A command in the context menu of users.
    USER = 2
    #: A command in the context menu of messages.
    MESSAGE = 3
    #: The entry point command of an Activity.
    PRIMARY_ENTRY_POINT = 4


class ApplicationContextType(IntEnum):
    """Where an application command can be used."""

    #: In guilds.
    GUILD = 0
    #: In direct messages with the bot.
    BOT_DM = 1
    #: In direct messages with others and in group direct messages.
    PRIVATE_CHANNEL = 2


class ApplicationIntegrationType(IntEnum):
    """How an application is installed."""

    #: The application was added to a guild.
    GUILD_INSTALL = 0
    #: A user added the application to their account.
    USER_INSTALL = 1


class ActivityHandler(IntEnum):
    """Who handles an entry point command."""

    #: The bot handles the command.
    APP_HANDLER = 1
    #: Discord launches the Activity; the bot receives nothing.
    DISCORD_LAUNCH_ACTIVITY = 2


class CommandPermissionType(IntEnum):
    """What an application command permission applies to."""

    #: A role.
    ROLE = 1
    #: A user.
    USER = 2
    #: A channel.
    CHANNEL = 3


class MenuActionItemStyle(IntEnum):
    """The style of an overflow menu item."""

    #: An ordinary action.
    default = 1
    #: For actions that cannot be undone.
    danger = 2
    #: Opens a URL.
    link = 3


class ThumbnailSize(IntEnum):
    """The display size of a thumbnail."""

    #: Large, but smaller if the message has little room.
    large_responsive = 0
    #: Large.
    large = 1
    #: Medium, but smaller if the message has little room.
    medium_responsive = 2
    #: Medium.
    medium = 3
    #: Small.
    small = 4


class SyncOperation(Enum):
    """What synchronization has to do with a command."""

    #: Discord does not have the command yet.
    create = "create"
    #: The command at Discord is different.
    edit = "edit"
    #: The command is not in the code any more.
    delete = "delete"
    #: The code and Discord agree.
    unchanged = "unchanged"


class SyncStatus(Enum):
    """What happened to a command during synchronization."""

    #: The change was made.
    applied = "applied"
    #: The policy forbids the change, or it is not needed any more.
    skipped = "skipped"
    #: There was nothing to do.
    unchanged = "unchanged"
    #: The change failed.
    failed = "failed"
