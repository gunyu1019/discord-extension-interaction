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

import discord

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

    CHAT_INPUT = 1
    USER = 2
    MESSAGE = 3
    PRIMARY_ENTRY_POINT = 4


class ApplicationContextType(IntEnum):
    """Where an application command can be used."""

    GUILD = 0
    BOT_DM = 1
    PRIVATE_CHANNEL = 2


class ApplicationIntegrationType(IntEnum):
    """How an application is installed."""

    GUILD_INSTALL = 0
    USER_INSTALL = 1


class ActivityHandler(IntEnum):
    """Who handles an entry point command."""

    APP_HANDLER = 1
    DISCORD_LAUNCH_ACTIVITY = 2


class CommandPermissionType(IntEnum):
    """What an application command permission applies to."""

    ROLE = 1
    USER = 2
    CHANNEL = 3


class MenuActionItemStyle(IntEnum):
    """The style of an overflow menu item."""

    default = 1
    danger = 2
    link = 3


class ThumbnailSize(IntEnum):
    """The display size of a thumbnail."""

    large_responsive = 0
    large = 1
    medium_responsive = 2
    medium = 3
    small = 4


class SyncOperation(Enum):
    """What synchronization has to do with a command."""

    create = "create"
    edit = "edit"
    delete = "delete"
    unchanged = "unchanged"


class SyncStatus(Enum):
    """What happened to a command during synchronization."""

    applied = "applied"
    skipped = "skipped"
    unchanged = "unchanged"
    failed = "failed"


Locale = discord.Locale
