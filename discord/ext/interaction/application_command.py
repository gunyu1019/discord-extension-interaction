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

# Application commands as Discord stores them. The commands that the decorators make
# derive from these classes, see decorator_command.

from collections.abc import Callable, Iterable, Mapping

import discord

from ._localization import (
    _add_localizations,
    _check_description,
    _check_free_name,
    _check_name,
    _convert_localizations,
    _same_translations,
)
from .command_option import (
    ApplicationSubcommand,
    ApplicationSubcommandGroup,
    CommandOption,
    _options_to_send,
)
from .enums import (
    ActivityHandler,
    ApplicationCommandType,
    ApplicationContextType,
    ApplicationIntegrationType,
)
from .utils import get_enum

__all__ = [
    "ApplicationCommand",
    "SlashCommand",
    "UserCommand",
    "ContextMenu",
    "ActivityCommand",
]


def _convert_nsfw(value: bool | None) -> bool | None:
    if value is not None and not isinstance(value, bool):
        raise TypeError(f"nsfw must be a bool, not {value!r}")
    return value


def _convert_permissions(value: discord.Permissions | int | str | None) -> str | None:
    """The bit set of permissions as the string Discord uses."""
    if value is None:
        return None
    if isinstance(value, discord.Permissions):
        value = value.value
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise TypeError(
            "default_member_permissions must be discord.Permissions, int or str, "
            f"not {value!r}"
        )
    number = int(value)
    if number < 0:
        raise ValueError(f"default_member_permissions cannot be negative: {number}")
    return str(number)


def _convert_values(values, enum_type: type, field: str) -> list | None:
    if values is None:
        return None
    result = sorted({enum_type(x) for x in values})
    if not result:
        raise ValueError(
            f"{field} cannot be empty: the command could not be used anywhere."
        )
    return result


def _convert_contexts(values) -> list[ApplicationContextType] | None:
    return _convert_values(values, ApplicationContextType, "contexts")


def _convert_integration_types(values) -> list[ApplicationIntegrationType] | None:
    return _convert_values(values, ApplicationIntegrationType, "integration_types")


class ApplicationCommand:
    """An application command registered on Discord.

    :meth:`Client.fetch_commands` returns objects of the following subclasses. The
    commands created by the decorators also inherit from them.

    If ``default_member_permissions``, ``nsfw``, ``contexts`` or ``integration_types``
    is ``None``, the value is not sent and the default of Discord applies. For the
    effect of these fields, see :mod:`~discord.ext.interaction.permission`.

    Attributes
    ----------
    id: int
        The ID of the command. ``0`` if unknown.
    name: str
        The name of the command.
    description: Optional[str]
        The description of the command.
    version: int
        The version of the command. Updated by Discord when the command is changed.
    type: ApplicationCommandType
        The type of the command.
    application_id: int
        The ID of the application. ``0`` if unknown.
    guild_id: Optional[int]
        The ID of the guild in which the command is registered. ``None`` for a global
        command.
    default_member_permissions: Optional[str]
        The permissions required to view the command, as a bit set. With ``"0"``, the
        command is available only to administrators. Can be specified as
        :class:`discord.Permissions`, ``int`` or ``str``.
    nsfw: Optional[bool]
        Whether the command is age-restricted.
    contexts: Optional[list[ApplicationContextType]]
        The places in which the command can be used. Only for global commands.
    integration_types: Optional[list[ApplicationIntegrationType]]
        The installation types for which the command is available. Only for global
        commands.
    name_localizations: Optional[dict[str, str]]
        The translations of the name. The keys are :class:`discord.Locale` objects or
        strings such as ``"ko"``.
    description_localizations: Optional[dict[str, str]]
        The translations of the description. Not available for user and message
        commands.
    """

    # Whether the object was built from data of Discord, see __eq__().
    _received = False

    def __init__(
        self,
        name: str,
        description: str = None,
        guild_id: int | None = None,
        command_type: ApplicationCommandType = ApplicationCommandType.CHAT_INPUT,
        default_member_permissions: discord.Permissions | int | str | None = None,
        *,
        nsfw: bool | None = None,
        contexts: Iterable[ApplicationContextType | int] | None = None,
        integration_types: Iterable[ApplicationIntegrationType | int] | None = None,
        name_localizations: Mapping[discord.Locale | str, str] | None = None,
        description_localizations: Mapping[discord.Locale | str, str] | None = None,
    ):
        self.id: int = 0  # default: None
        self.name: str = name
        self.type: ApplicationCommandType = command_type
        self.application_id: int = 0  # default: None
        self.guild_id: int | None = guild_id
        self.description: str | None = description
        self.default_member_permissions: str | None = _convert_permissions(
            default_member_permissions
        )
        self.nsfw: bool | None = _convert_nsfw(nsfw)
        self.contexts: list[ApplicationContextType] | None = _convert_contexts(contexts)
        self.integration_types: list[ApplicationIntegrationType] | None = (
            _convert_integration_types(integration_types)
        )
        self.name_localizations: dict[str, str] | None = _convert_localizations(
            name_localizations,
            (
                _check_name
                if command_type == ApplicationCommandType.CHAT_INPUT
                else _check_free_name
            ),
        )
        self.description_localizations: dict[str, str] | None = _convert_localizations(
            description_localizations, _check_description
        )
        self.version: int = 1  # default: None

    @classmethod
    def from_payload(cls, data: dict):
        new_cls = cls(name=data["name"], guild_id=data.get("guild_id"))
        new_cls._received = True

        # Taken as Discord sends them, without the checks of the constructor.
        for key in (
            "id",
            "application_id",
            "version",
            "description",
            "default_member_permissions",
            "nsfw",
            "name_localizations",
            "description_localizations",
        ):
            value = data.get(key)
            setattr(new_cls, key, value)
        for key, enum_type in (
            ("contexts", ApplicationContextType),
            ("integration_types", ApplicationIntegrationType),
        ):
            values = data.get(key)
            if values is not None:
                values = [get_enum(enum_type, x) for x in values]
            setattr(new_cls, key, values)
        command_type = data["type"]
        new_cls.type = get_enum(ApplicationCommandType, command_type)
        return new_cls

    def to_register_dict(self) -> dict:
        data = {
            "name": self.name,
            "type": self.type.value,
        }
        if self.type not in (
            ApplicationCommandType.USER,
            ApplicationCommandType.MESSAGE,
        ):
            data["description"] = self.description
        if self.default_member_permissions is not None:
            data["default_member_permissions"] = self.default_member_permissions
        if self.nsfw is not None:
            data["nsfw"] = self.nsfw
        # Sent even if they name everything: without them, an edit would keep a limit
        # that was registered before.
        if self.contexts is not None:
            data["contexts"] = [int(x) for x in self.contexts]
        if self.integration_types is not None:
            data["integration_types"] = [int(x) for x in self.integration_types]
        _add_localizations(data, self)
        return data

    def to_guild_register_dict(self) -> dict:
        """The JSON that registers the command in a guild.

        A guild command has no ``contexts`` and ``integration_types``, so they are not
        sent. Those of a command received from Discord are dropped without a check.

        Raises
        ------
        TypeError
            ``integration_types`` is set, or ``contexts`` names a place outside of
            guilds. ``permission.guild_only()`` is allowed.
        """
        if not self._received:
            if self.integration_types is not None:
                raise TypeError(
                    f"Command {self.name!r} is a guild command, which cannot have "
                    "integration_types (permission.install)."
                )
            if any(x != ApplicationContextType.GUILD for x in self.contexts or ()):
                raise TypeError(
                    f"Command {self.name!r} is a guild command, which cannot be used "
                    "in direct messages (contexts, permission.context)."
                )
        data = self.to_register_dict()
        data.pop("contexts", None)
        data.pop("integration_types", None)
        return data

    @property
    def is_guild(self) -> bool:
        """Whether the command is registered in a guild."""
        return self.guild_id is not None

    def __eq__(self, other):
        if not isinstance(other, ApplicationCommand):
            return NotImplemented
        # Discord sends an empty description for a command without one.
        return (
            self.name == other.name
            and self.type == other.type
            and (self.description or "") == (other.description or "")
            and self.default_member_permissions == other.default_member_permissions
            and bool(self.nsfw) == bool(other.nsfw)
            and _same_translations(self, other)
            and self._same_availability(other)
        )

    def _same_availability(self, other: "ApplicationCommand") -> bool:
        """Whether ``contexts`` and ``integration_types`` agree."""
        if self.guild_id is not None or other.guild_id is not None:
            return True  # Guild commands have neither.
        for key in ("contexts", "integration_types"):
            first, second = getattr(self, key), getattr(other, key)
            # Discord fills in a default for a field that the code does not set, and
            # an edit cannot reset it, so only what the code sets is compared.
            if self._received != other._received:
                if (second if self._received else first) is None:
                    continue
            if (None if first is None else set(first)) != (
                None if second is None else set(second)
            ):
                return False
        return True


class SlashCommand(ApplicationCommand):
    """A slash command registered on Discord.

    Attributes
    ----------
    options: list[Union[CommandOption, ApplicationSubcommand, ApplicationSubcommandGroup]]
        The options of the command, or its subcommands and groups.
    """

    def __init__(
        self,
        options: list[
            CommandOption | ApplicationSubcommandGroup | ApplicationSubcommand
        ] = None,
        **kwargs,
    ):
        if options is None:
            options = []
        super().__init__(**kwargs)
        self.type = ApplicationCommandType.CHAT_INPUT
        self.options: list[
            CommandOption | ApplicationSubcommand | ApplicationSubcommandGroup
        ] = options

    def __eq__(self, other):
        if self is other:
            return True
        if not isinstance(other, SlashCommand):
            return NotImplemented
        return super().__eq__(other) and (
            _options_to_send(self.options) == _options_to_send(other.options)
        )

    @classmethod
    def from_payload(cls, data: dict):
        new_cls = super().from_payload(data)
        new_cls.options = [
            CommandOption.from_payload(opt) for opt in data.get("options", [])
        ]
        return new_cls

    def to_register_dict(self) -> dict:
        data = super().to_register_dict()
        data["options"] = [opt.to_dict() for opt in _options_to_send(self.options)]
        return data


class UserCommand(ApplicationCommand):
    """A user command registered on Discord. User commands do not have a description."""

    def __init__(self, **kwargs):
        if "description" in kwargs or "description_localizations" in kwargs:
            raise TypeError("User and message commands have no description.")
        kwargs["command_type"] = ApplicationCommandType.USER
        super().__init__(**kwargs)


class ContextMenu(ApplicationCommand):
    """A message command registered on Discord. Message commands do not have a
    description.
    """

    def __init__(self, **kwargs):
        if "description" in kwargs or "description_localizations" in kwargs:
            raise TypeError("User and message commands have no description.")
        kwargs["command_type"] = ApplicationCommandType.MESSAGE
        super().__init__(**kwargs)


class ActivityCommand(ApplicationCommand):
    """The entry point command of an Activity (``PRIMARY_ENTRY_POINT``).

    Registered with :meth:`Client.add_activity_command`. Each application has only one
    entry point command, which is always global. When Activities are enabled, Discord
    creates one automatically. The synchronization edits this command even if its name
    differs, and does not delete it.

    Parameters
    ----------
    name: str
        The name of the command.
    description: str
        The description of the command.
    handler: ActivityHandler
        Specifies how the command is handled. With ``APP_HANDLER``, the callback passed
        to :meth:`Client.add_activity_command` is called. With
        ``DISCORD_LAUNCH_ACTIVITY``, Discord launches the Activity and no event is sent
        to the bot.
    default_member_permissions: discord.Permissions | int | str | None
        See :class:`ApplicationCommand`. This also applies to ``nsfw``, ``contexts`` and
        ``integration_types``.
    name_localizations: Mapping[discord.Locale | str, str] | None
        The translations of the name.
    description_localizations: Mapping[discord.Locale | str, str] | None
        The translations of the description.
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
            name_localizations=name_localizations,
            description_localizations=description_localizations,
        )
        self.handler: ActivityHandler = ActivityHandler(handler)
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
        return new_cls

    def to_register_dict(self) -> dict:
        data = super().to_register_dict()
        if self.handler is not None:
            data["handler"] = int(self.handler)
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
        return super().__eq__(other) and self.handler == other.handler


command_types = SlashCommand | UserCommand | ContextMenu


def from_payload(data: dict) -> command_types:
    if data["type"] == ApplicationCommandType.CHAT_INPUT:
        _result = SlashCommand.from_payload(data)
    elif data["type"] == ApplicationCommandType.USER:
        _result = UserCommand.from_payload(data)
    elif data["type"] == ApplicationCommandType.MESSAGE:
        _result = ContextMenu.from_payload(data)
    elif data["type"] == ApplicationCommandType.PRIMARY_ENTRY_POINT:
        _result = ActivityCommand.from_payload(data)
    else:
        _result = ApplicationCommand.from_payload(data)
    return _result
