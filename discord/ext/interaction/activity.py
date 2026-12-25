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

from collections.abc import Callable, Iterable, Mapping

import discord

from .commands import ApplicationCommand, _convert_localizations, _same_localizations
from .enums import (
    ActivityHandler,
    ApplicationCommandType,
    ApplicationContextType,
    ApplicationIntegrationType,
)
from .utils import get_enum

__all__ = ["ActivityCommand"]


class ActivityCommand(ApplicationCommand):
    """The entry point command of an Activity (``PRIMARY_ENTRY_POINT``).

    Register it with :meth:`Client.add_activity_command`. An application has only one,
    and it is always global. When Activities are enabled, Discord creates one itself;
    synchronization edits that one, even if the name differs, and never deletes it.

    Parameters
    ----------
    name: str
        The name of the command.
    description: str
        The description of the command.
    handler: ActivityHandler
        Who handles the command. With ``APP_HANDLER`` it is the callback that is given
        to :meth:`Client.add_activity_command`; with ``DISCORD_LAUNCH_ACTIVITY``
        Discord launches the Activity and the bot receives nothing.
    default_member_permissions: discord.Permissions | int | str | None
        See :class:`ApplicationCommand`, also for ``nsfw``, ``contexts`` and
        ``integration_types``.
    name_localizations: Mapping[discord.Locale | str, str] | None
        The name in other languages.
    description_localizations: Mapping[discord.Locale | str, str] | None
        The description in other languages.
    """

    def __init__(
        self,
        name: str,
        description: str,
        handler: ActivityHandler | int = ActivityHandler.APP_HANDLER,
        *,
        default_member_permissions: discord.Permissions | int | str | None = None,
        nsfw: bool | None = None,
        contexts: Iterable[ApplicationContextType | int] | None = None,
        integration_types: Iterable[ApplicationIntegrationType | int] | None = None,
        name_localizations: Mapping[discord.Locale | str, str] | None = None,
        description_localizations: Mapping[discord.Locale | str, str] | None = None,
    ):
        super().__init__(
            name=name,
            description=description,
            command_type=ApplicationCommandType.PRIMARY_ENTRY_POINT,
            default_member_permissions=default_member_permissions,
            nsfw=nsfw,
            contexts=contexts,
            integration_types=integration_types,
        )
        self.handler: ActivityHandler = ActivityHandler(handler)
        self.name_localizations = _convert_localizations(name_localizations)
        self.description_localizations = _convert_localizations(
            description_localizations
        )
        # ``func`` is set by add_activity_command(). ``cog`` is read to run it.
        self.func: Callable | None = None
        self.cog = None

    async def callback(self, ctx) -> None:
        """Run the function the command was added with."""
        if self.func is None:
            raise RuntimeError(
                f"The entry point command {self.name!r} has no callback, but Discord "
                "sent it to the bot. Synchronize it to update its handler."
            )
        await self.func(ctx)

    @classmethod
    def from_payload(cls, data: dict):
        received = ApplicationCommand.from_payload(data)
        new_cls = cls(received.name, received.description)
        new_cls.__dict__.update(received.__dict__)
        handler = data.get("handler")
        new_cls.handler = (
            None if handler is None else get_enum(ActivityHandler, handler)
        )
        new_cls.name_localizations = data.get("name_localizations")
        new_cls.description_localizations = data.get("description_localizations")
        return new_cls

    def to_register_dict(self) -> dict:
        data = super().to_register_dict()
        if self.handler is not None:
            data["handler"] = int(self.handler)
        if self.name_localizations:
            data["name_localizations"] = self.name_localizations
        if self.description_localizations:
            data["description_localizations"] = self.description_localizations
        return data

    def to_guild_register_dict(self) -> dict:
        """An entry point command can not be registered in a guild.

        Raises
        ------
        TypeError
            Always.
        """
        raise TypeError(
            f"Command {self.name!r} is the entry point of an Activity, which can only "
            "be a global command."
        )

    def __eq__(self, other):
        if not isinstance(other, ActivityCommand):
            return super().__eq__(other)
        return (
            super().__eq__(other)
            and self.handler == other.handler
            and _same_localizations(self.name_localizations, other.name_localizations)
            and _same_localizations(
                self.description_localizations, other.description_localizations
            )
        )
