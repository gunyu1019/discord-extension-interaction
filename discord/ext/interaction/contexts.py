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

import functools
import re
from collections.abc import Iterator, Mapping
from types import MappingProxyType
from typing import Any

import discord
from discord.app_commands import AppCommandChannel, AppCommandThread, Namespace
from discord.enums import try_enum
from discord.state import ConnectionState

from ._context_response import (
    AutocompleteResponseMixin,
    ComponentResponseMixin,
    ModalResponseMixin,
    ResponseMixin,
)
from .base import Components, component_from_payload
from .enums import ApplicationContextType, ApplicationIntegrationType
from .interactive_component import BaseSelection
from .layout_component import TextDisplay
from .message import Message
from .modal_component import FileUpload, Label
from .utils import get_enum

__all__ = [
    "Envelope",
    "InteractionContext",
    "ApplicationContext",
    "UserCommandContext",
    "MessageCommandContext",
    "SubcommandContext",
    "ComponentsContext",
    "AutocompleteContext",
    "ModalSubmitContext",
]

# Followup messages of an interaction that only a user installation authorized.
_FOLLOWUP_LIMIT = 5


def _freeze(value: Any) -> Any:
    """A read-only copy of a value that came from JSON."""
    if isinstance(value, Mapping):
        return Envelope(value)
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(x) for x in value)
    return value


class Envelope:
    """A read-only copy of a JSON object sent by Discord.

    Keys are accessible as attributes (``envelope.member.nick``) or as items
    (``envelope["member"]["nick"]``). A missing key returns ``None`` as an attribute and
    raises a :class:`KeyError` as an item. ``in``, ``len`` and iteration operate on the
    keys. The class has no public methods, so that they do not conflict with keys.

    Objects are represented as :class:`Envelope` and arrays as :class:`tuple`. Other
    values are unchanged, for example IDs are :class:`str`. ``token`` is not included in
    ``repr``.
    """

    __slots__ = ("_data",)

    def __init__(self, data: Mapping[str, Any]):
        frozen = {key: _freeze(value) for key, value in data.items()}
        object.__setattr__(self, "_data", MappingProxyType(frozen))

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        return self._data.get(name)

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError("An Envelope is read-only.")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("An Envelope is read-only.")

    def __getitem__(self, key: str) -> Any:
        return self._data[key]

    def __contains__(self, key: object) -> bool:
        return key in self._data

    def __iter__(self) -> Iterator[str]:
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    # Nothing can change, so a copy is not needed.
    def __copy__(self) -> "Envelope":
        return self

    def __deepcopy__(self, memo: dict) -> "Envelope":
        return self

    def __repr__(self) -> str:
        items = ", ".join(
            f"{key!r}: {'<hidden>' if key == 'token' else repr(value)}"
            for key, value in self._data.items()
        )
        return f"Envelope({{{items}}})"


class InteractionContext(ResponseMixin):
    """The common attributes and response methods of all contexts.

    Functions receive an object of one of the subclasses, not of this class.

    Attributes
    ----------
    client: discord.Client
        The client that received the interaction.
    interaction: discord.Interaction
        The interaction object of discord.py.
    id: int
        The ID of the interaction.
    version: int
        The version of the interaction, always ``1``.
    type: discord.InteractionType
        The type of the interaction.
    token: str
        The token used to send responses. Valid for 15 minutes.
    application: int
        The ID of the application.
    guild_id: Optional[int]
        The ID of the guild in which the interaction was created. ``None`` outside of a
        guild.
    channel_id: Optional[int]
        The ID of the channel in which the interaction was created. ``None`` only if
        Discord did not provide a channel.
    author: Union[discord.Member, discord.User]
        The user who created the interaction. A :class:`discord.Member` if the guild is
        in the cache of the client, otherwise a :class:`discord.User`, including guilds
        of which the bot is not a member.
    created_at: datetime.datetime
        The time at which the interaction was created.
    locale: discord.Locale
        The language of the user.
    guild_locale: Optional[discord.Locale]
        The preferred language of the guild. ``None`` outside of a guild.
    deferred: bool
        Whether the response is deferred and not yet completed.
    responded: bool
        Whether a response was sent. ``False`` while the response is only deferred.

    Notes
    -----
    Responses sent through ``interaction.response`` are reflected in ``deferred`` and
    ``responded`` when a response method of the context is called.
    """

    def __init__(
        self,
        interaction: discord.Interaction,
        client,
        payload: dict[str, Any] | None = None,
    ):
        self.client = client
        self.interaction = interaction
        # The interaction as Discord sent it. ``None`` if it was not received through
        # the gateway, e.g. when a ``discord.Interaction`` is wrapped by hand.
        self._payload = payload
        self._envelope: Envelope | None = None
        self.id: int = interaction.id
        self.version: int = interaction.version
        self.type: discord.InteractionType = interaction.type
        self.token: str = interaction.token
        self.application: int = interaction.application_id

        self._state: ConnectionState = getattr(client, "_connection")

        self.guild_id: int | None = interaction.guild_id
        # Looked up once, so that ``guild`` and ``author`` always agree.
        self._guild: discord.Guild | None = (
            None if self.guild_id is None else self._state._get_guild(self.guild_id)
        )

        self._channel = interaction.channel or self._partial_channel(payload)
        self.channel_id: int | None = (
            None if self._channel is None else self._channel.id
        )

        user = interaction.user
        if self._guild is None and isinstance(user, discord.Member):
            # discord.py builds a member of a partial guild from the payload.
            user = user._user
        self.author: discord.Member | discord.User = user
        self.created_at = interaction.created_at
        self.locale: discord.Locale = interaction.locale
        self.guild_locale: discord.Locale | None = interaction.guild_locale

        self._init_response()

    def _partial_channel(
        self, payload: dict[str, Any] | None
    ) -> discord.PartialMessageable | None:
        """A stand-in for a channel that discord.py could not build.

        ``None`` if the payload has no channel ID or there is no payload.
        """
        if payload is None:
            return None
        data = payload.get("channel") or {}
        channel_id = data.get("id") or payload.get("channel_id")
        if channel_id is None:
            return None
        channel_type = data.get("type")
        if channel_type is not None:
            channel_type = try_enum(discord.ChannelType, channel_type)
        return self.client.get_partial_messageable(
            int(channel_id), guild_id=self.guild_id, type=channel_type
        )

    @property
    def guild(self) -> discord.Guild | None:
        """The guild in which the interaction was created.

        ``None`` outside of a guild, or if the guild is not in the cache of the client,
        for example if the app is installed only by the user. In the latter case,
        :attr:`guild_id` is available.
        """
        return self._guild

    @property
    def channel(
        self,
    ) -> (
        discord.abc.GuildChannel
        | discord.Thread
        | discord.abc.PrivateChannel
        | discord.PartialMessageable
        | None
    ):
        """The channel in which the interaction was created.

        A :class:`discord.PartialMessageable` if discord.py cannot determine the type of
        the channel. ``None`` only if Discord did not provide a channel.
        """
        return self._channel

    @property
    def me(self) -> discord.Member | discord.ClientUser:
        """The bot as a member of the guild.

        If :attr:`guild` is ``None``, this is the user object of the bot.
        """
        if self.guild is None:
            return self.client.user
        return self.guild.me

    @property
    def voice_client(self) -> discord.VoiceClient | None:
        """The voice connection of the bot in the guild.

        ``None`` if there is no connection or :attr:`guild` is ``None``.
        """
        if self.guild is None:
            return None
        return self.guild.voice_client

    @property
    def permissions(self) -> discord.Permissions:
        """The permissions of the user in the channel, as provided by Discord.

        Empty outside of a guild.
        """
        return self.interaction.permissions

    @property
    def app_permissions(self) -> discord.Permissions | None:
        """The permissions of the bot in the channel, as provided by Discord.

        ``None`` if Discord did not provide the permissions.
        """
        if self._payload is not None and "app_permissions" not in self._payload:
            return None
        return self.interaction.app_permissions

    @property
    def context(self) -> ApplicationContextType | int | None:
        """The type of the place in which the interaction was created.

        An :class:`int` if the type is not supported by this package, or ``None`` if
        Discord did not provide it.
        """
        if self._payload is not None:
            value = self._payload.get("context")
        else:
            # discord.py only keeps a flag for each place it knows.
            value = next(iter(self.interaction.context.to_array()), None)
        return None if value is None else get_enum(ApplicationContextType, value)

    @property
    def authorizing_integration_owners(
        self,
    ) -> dict[ApplicationIntegrationType | int, int]:
        """The installations that authorized the interaction.

        The ID of the guild or user for each installation type. In a DM with the bot,
        the ID of the guild installation is ``0``. Installation types that are not
        supported by this package are represented as :class:`int`.
        """
        # discord.py keeps this but has no public way to read it.
        owners = getattr(self.interaction, "_integration_owners", {})
        return {
            get_enum(ApplicationIntegrationType, key): value
            for key, value in owners.items()
        }

    @property
    def entitlements(self) -> list[discord.Entitlement]:
        """The subscriptions and purchases of the user and the guild."""
        return list(self.interaction.entitlements)

    @property
    def attachment_size_limit(self) -> int:
        """The maximum size in bytes of a file uploaded in a response."""
        return self.interaction.filesize_limit

    @property
    def envelope(self) -> Envelope:
        """The raw data of the interaction as sent by Discord (read-only).

        If the context was not created from a payload, for example if a
        ``discord.Interaction`` was wrapped manually, the envelope is empty and all
        attributes are ``None``. It contains the ``token``.
        """
        if self._envelope is None:
            self._envelope = Envelope(self._payload or {})
        return self._envelope

    @property
    def command_guild_id(self) -> int | None:
        """The ID of the guild in which the command is registered.

        ``None`` for global commands and for interactions without a command, such as
        components. In contrast to :attr:`guild_id`, this is not the guild in which the
        command was used.
        """
        value = (self.interaction.data or {}).get("guild_id")
        return None if value is None else int(value)

    @property
    def followup_remaining(self) -> int | None:
        """The number of follow-ups that can still be sent.

        Up to 5 follow-ups can be sent if the interaction was authorized only by a user
        installation. ``None`` if there is no limit. Follow-ups sent through
        ``interaction.followup`` are not counted.
        """
        owners = set(self.authorizing_integration_owners)
        if owners != {ApplicationIntegrationType.USER_INSTALL}:
            return None
        return max(_FOLLOWUP_LIMIT - self._response_state.followups_sent, 0)


class ModalPossible(ModalResponseMixin, InteractionContext):
    pass


# Option type and resolved data to look up for each target type.
_TARGETS: dict[str, tuple[int, tuple[str, ...]]] = {
    "message": (9, ("messages",)),
    "members": (6, ("users", "members")),
    # Without the members discord.py does not merge the user into a Member.
    "users": (6, ("users",)),
    "roles": (8, ("roles",)),
    "channels": (7, ("channels",)),
}


def _prefer_cached_channel(value):
    if isinstance(value, (AppCommandChannel, AppCommandThread)):
        return value.resolve() or value
    return value


def _resolved_data(data: dict, guild: discord.Guild | None) -> dict:
    """``data.resolved`` as far as discord.py can make objects out of it."""
    resolved = data.get("resolved", {})
    if guild is None:
        # discord.py would make members of a partial guild out of them.
        resolved = {k: v for k, v in resolved.items() if k != "members"}
    return resolved


# The option type that stands for the same objects, by component type.
_VALUE_OPTION_TYPES: dict[int, int] = {
    5: 6,  # user select
    6: 8,  # role select
    7: 9,  # mentionable select
    8: 7,  # channel select
    19: 11,  # file upload
}


def _resolve_values(
    interaction: discord.Interaction,
    resolved: dict,
    component_type: int,
    values: list[str],
) -> list:
    """The objects a user chose in a component, in the order of ``values``.

    The values of other components, e.g. string selects, are returned as they are.
    """
    option_type = _VALUE_OPTION_TYPES.get(component_type)
    if option_type is None:
        return list(values)
    # Namespace only gives resolved objects by option name, so look them up as options.
    options = [
        {"name": str(index), "type": option_type, "value": value}
        for index, value in enumerate(values)
    ]
    namespace = Namespace(interaction, resolved, options)
    return [_prefer_cached_channel(value) for _, value in namespace]


def _component_message(
    context: InteractionContext, payload: dict[str, Any] | None
) -> Message:
    """The message of the component that was used."""
    message = Message.from_message(
        context.interaction.message,
        None if payload is None else payload.get("message"),
    )
    # discord.py gives it the channel of the interaction, which it may not have.
    if message.channel is None:
        message.channel = context.channel
    return message


def _submitted_inputs(components: list[dict]) -> list[Components]:
    """The inputs of a submitted modal, without what holds them."""
    inputs = []
    for data in components:
        # Discord sends a text display back with only its type and ID, which is
        # not enough to build one.
        if data.get("type") == TextDisplay.TYPE:
            continue
        holder = component_from_payload(data)
        if not isinstance(holder, Label):
            # An action row, or a type this package does not know.
            inputs.extend(getattr(holder, "components", []))
        elif holder.component is not None:
            inputs.append(holder.component)
    return inputs


class BaseApplicationContext(ModalPossible):
    def __init__(
        self,
        interaction: discord.Interaction,
        client,
        payload: dict[str, Any] | None = None,
    ):
        super().__init__(interaction, client, payload)
        self.target_id = interaction.data.get("target_id")
        self._resolved = _resolved_data(interaction.data, self.guild)

    def _set_options(self, options: list[dict]) -> None:
        self.options = {}
        self.option_focused: list[str] = []

        values = []
        for option in options:
            if option.get("focused", False):
                self.option_focused.append(option["name"])

            if option["type"] in (1, 2):
                key = "subcommand" if option["type"] == 1 else "subcommand_group"
                subcommand = SubcommandContext(
                    self.interaction,
                    option,
                    self.client,
                    self._payload,
                    parent=self,
                )
                self.options[key] = subcommand
                self.option_focused.extend(subcommand.option_focused)
            else:
                values.append(option)

        # dict(namespace) fails because Namespace returns None for any attribute, even "keys".
        for name, value in Namespace(self.interaction, self._resolved, values):
            self.options[name] = _prefer_cached_channel(value)

        for option in values:
            # What the user is typing may not be a number yet, and Namespace turns
            # an empty number into NaN.
            if option.get("focused", False):
                self.options[option["name"]] = str(option.get("value", ""))

    def resolve_target(self, type: str, target_id: int = None):
        """Get an object that Discord provided with the interaction.

        Parameters
        ----------
        type: str
            One of ``message``, ``members``, ``users``, ``roles`` or ``channels``.
        target_id: Optional[int]
            The ID of the object. Defaults to the target of the user or message command.

        Returns
        -------
        Any
            The object, or ``None`` if the interaction does not contain it. ``members``
            is always ``None`` if :attr:`~InteractionContext.guild` is ``None``.
        """
        if target_id is None:
            target_id = self.target_id
        if target_id is None or type not in _TARGETS:
            return None

        # Namespace only gives resolved objects by option name, so look it up as an option.
        option_type, keys = _TARGETS[type]
        value = Namespace(
            self.interaction,
            {key: self._resolved.get(key, {}) for key in keys},
            [{"name": "target", "type": option_type, "value": str(target_id)}],
        ).target

        if isinstance(value, discord.Object):
            return None
        if type == "members" and not isinstance(value, discord.Member):
            return None
        if type == "message":
            return Message.from_message(value, self._resolved_message(target_id))
        return _prefer_cached_channel(value)

    def _resolved_message(self, message_id) -> dict[str, Any] | None:
        """The raw message, which has the components that discord.py drops."""
        if self._payload is None:
            return None
        resolved = self._payload["data"].get("resolved", {})
        return resolved.get("messages", {}).get(str(message_id))


class SubcommandContext(BaseApplicationContext):
    """The subcommand or subcommand group of a used command.

    Contained in the ``options`` of the :class:`ApplicationContext` with the key
    ``subcommand`` or ``subcommand_group``. The function of a subcommand receives the
    :class:`ApplicationContext`, so using this class directly is usually not required.
    It provides the same response methods as the :class:`ApplicationContext`, and both
    share the first response.

    Attributes
    ----------
    name: str
        The name of the subcommand or group.
    options: dict[str, Any]
        The entered options. For the types, see :class:`ApplicationContext`.
    option_focused: list[str]
        The names of the options being entered. Only available for autocomplete.
    """

    def __init__(
        self,
        interaction: discord.Interaction,
        option: dict,
        client,
        payload: dict[str, Any] | None = None,
        *,
        parent: BaseApplicationContext | None = None,
    ):
        super().__init__(interaction, client, payload)
        if parent is not None:
            # One interaction, one response, whichever of its contexts sends it.
            self._response_state = parent._response_state
        self.name = option.get("name")
        self._set_options(option.get("options", []))


def _content_parts(options: dict[str, Any]) -> Iterator[str]:
    """The words of a command after its name, as :attr:`content` shows them."""
    for value in options.values():
        if isinstance(value, SubcommandContext):
            yield value.name
            yield from _content_parts(value.options)
        else:
            yield str(value)


class ApplicationContext(BaseApplicationContext):
    """The context of a slash command. Passed to the function as ``ctx``.

    Attributes
    ----------
    name: str
        The name of the command. For a subcommand, the name of the top-level command.
    application_type: int
        The type of the command (:class:`ApplicationCommandType`).
    command_id: str
        The ID of the command.
    target_id: Optional[str]
        The ID of the user or message on which a user or message command was used.
    function: Optional[Union[Command, SubCommand, MemberCommand, ContextMenuCommand]]
        The command registered on the client, or ``None`` if the client does not have
        the command.
    parents: Optional[object]
        The cog of the command, or ``None``.
    options: dict[str, Any]
        The entered options, by the name displayed on Discord.

        * Users are :class:`discord.Member` objects, or :class:`discord.User` objects if
          the user is not in the guild or :attr:`~InteractionContext.guild` is ``None``.
        * Roles are :class:`discord.Role` objects. If :attr:`~InteractionContext.guild`
          is ``None``, the ``guild`` of the role contains only partial data.
        * Mentionables are one of the types above.
        * Channels and threads are the cached objects. If they are not cached,
          :class:`discord.app_commands.AppCommandChannel` or
          :class:`discord.app_commands.AppCommandThread` is used.
        * Attachments are :class:`discord.Attachment` objects.

        During autocomplete, the option being entered is always a ``str``, and required
        options can be missing. Objects for which Discord did not provide data are
        :class:`discord.Object` objects.
    option_focused: list[str]
        The names of the options being entered, including those of a subcommand. Only
        available for autocomplete.
    """

    def __init__(
        self,
        interaction: discord.Interaction,
        client,
        payload: dict[str, Any] | None = None,
    ):
        super().__init__(interaction, client, payload)
        data = interaction.data

        self.function = None
        self.parents = None

        self.application_type = data.get("type")
        self.name = data.get("name")
        self.command_id = data.get("id")
        if self.application_type == 1:
            self._set_options(data.get("options", []))

    @property
    def content(self):
        """The command as a string, such as ``/tag show rules``.

        It consists of the names of the command and the subcommand, and the values of
        the options.
        """
        if self.application_type == 1:
            return f"/{self.name} {' '.join(_content_parts(self.options))}"
        else:
            return f"/{self.name}"

    @property
    def is_context(self) -> bool:
        """Whether the command is registered on the client."""
        return self.function is not None


class UserCommandContext(ApplicationContext):
    """The context of a user command, defined with :func:`user`."""

    @functools.cached_property
    def target(self) -> discord.Member | discord.User | None:
        """The user on which the command was used.

        A :class:`discord.Member` if the user is in the guild and
        :attr:`~InteractionContext.guild` is not ``None``, otherwise a
        :class:`discord.User`.
        """
        member = self.resolve_target("members")
        return self.resolve_target("users") if member is None else member

    @property
    def user(self) -> discord.Member | discord.User | None:
        """Same as :attr:`target`.

        For the user who used the command, see :attr:`~InteractionContext.author`.
        """
        return self.target


class MessageCommandContext(ApplicationContext):
    """The context of a message command, defined with :func:`message`."""

    @functools.cached_property
    def target(self) -> Message | None:
        """The message on which the command was used."""
        return self.resolve_target("message")

    @property
    def message(self) -> Message | None:
        """Same as :attr:`target`."""
        return self.target


class ComponentsContext(ComponentResponseMixin, ModalPossible):
    """The context of a component of a message.

    Attributes
    ----------
    custom_id: str
        The ``custom_id`` of the component.
    component_type: int
        The number of the component type. Same as ``TYPE`` of the component class.
    values: list[str]
        The selected values of a select menu, as provided by Discord: strings for a
        :class:`.Selection`, IDs for the other select menus. Empty for other components.
        For the objects, see :attr:`resolved_values`.
    message: Message
        The message that contains the component.
    custom_id_match: Optional[re.Match]
        The match object, if the component was handled with a pattern.
    """

    def __init__(
        self,
        interaction: discord.Interaction,
        client,
        payload: dict[str, Any] | None = None,
    ):
        super().__init__(interaction, client, payload)
        data = interaction.data

        self.custom_id = data.get("custom_id")
        self.custom_id_match: re.Match | None = None
        self.component_type = data.get("component_type")
        self.values: list[str] = list(data.get("values", []))
        self._resolved = _resolved_data(data, self.guild)
        self.message = _component_message(self, payload)

    @functools.cached_property
    def resolved_values(self) -> list:
        """The selected items as objects, in the order of :attr:`values`.

        * :class:`.Selection`: the strings of :attr:`values`.
        * :class:`.UserSelection`: a :class:`discord.Member`, or a
          :class:`discord.User` if the user is not in the guild or
          :attr:`~InteractionContext.guild` is ``None``.
        * :class:`.RoleSelection`: a :class:`discord.Role`. If
          :attr:`~InteractionContext.guild` is ``None``, the ``guild`` of the role
          contains only partial data.
        * :class:`.MentionableSelection`: one of the types above.
        * :class:`.ChannelSelection`: the cached channel or thread. If it is not cached,
          a :class:`discord.app_commands.AppCommandChannel` or
          :class:`discord.app_commands.AppCommandThread`.

        Objects for which Discord did not provide data are :class:`discord.Object`
        objects with only an ID. Empty for other components.
        """
        return _resolve_values(
            self.interaction, self._resolved, self.component_type, self.values
        )

    @property
    def component_id(self) -> int | None:
        """The numeric ``id`` of the used component."""
        return self.interaction.data.get("id")


class AutocompleteContext(AutocompleteResponseMixin, ApplicationContext):
    """The context of an autocomplete request, which is sent while the user is entering
    an option.

    :attr:`~ApplicationContext.option_focused` contains the name of the option being
    entered, and :attr:`~ApplicationContext.options` the current input. It can only be
    responded to with :meth:`autocomplete` or by returning the choices in the handler.
    """


class ModalSubmitContext(ComponentResponseMixin, InteractionContext):
    """The context of a submitted modal.

    A modal cannot be opened in response to a modal.

    If the modal was opened by a component, :meth:`~ComponentsContext.update` and
    :meth:`~ComponentsContext.defer_update` edit the message that contains the
    component, as in a :class:`ComponentsContext`. Otherwise a :class:`RuntimeError` is
    raised.

    Attributes
    ----------
    custom_id: str
        The ``custom_id`` of the modal.
    components: list[Components]
        The inputs of the modal with the submitted values, without the surrounding
        :class:`.Label` or :class:`.ActionRow`. The value is available as ``value`` for
        text inputs, :class:`.RadioGroup`, :class:`.Checkbox` and :class:`.ColorPicker`,
        and as ``values`` for select menus, :class:`.CheckboxGroup` and
        :class:`.FileUpload`.
    message: Optional[Message]
        The message that contains the component which opened the modal. ``None`` if the
        modal was opened by a command.
    custom_id_match: Optional[re.Match]
        The match object, if the component was handled with a pattern.
    """

    def __init__(
        self,
        interaction: discord.Interaction,
        client,
        payload: dict[str, Any] | None = None,
    ):
        super().__init__(interaction, client, payload)
        data = interaction.data
        self.custom_id = data.get("custom_id")
        self.custom_id_match: re.Match | None = None
        self.components: list[Components] = _submitted_inputs(
            data.get("components", [])
        )
        self._resolved = _resolved_data(data, self.guild)
        self.message: Message | None = (
            None if interaction.message is None else _component_message(self, payload)
        )

    def get_component(self, custom_id: str) -> Components | None:
        """The input with the ``custom_id``, or ``None`` if the modal does not contain
        it.
        """
        return next(
            (x for x in self.components if getattr(x, "custom_id", None) == custom_id),
            None,
        )

    def get_resolved_values(self, custom_id: str) -> list | None:
        """Get the selected items of a select menu or the files of a file upload as
        objects.

        The types are the same as in :attr:`ComponentsContext.resolved_values`, in the
        order of the selection. Files are :class:`discord.Attachment` objects. Objects
        for which Discord did not provide data are :class:`discord.Object` objects.

        Returns
        -------
        Optional[list]
            Empty if nothing was selected. ``None`` if the modal does not contain a
            select menu or file upload with this ``custom_id``.
        """
        component = self.get_component(custom_id)
        if not isinstance(component, (BaseSelection, FileUpload)):
            return None
        return _resolve_values(
            self.interaction, self._resolved, component.TYPE, component.values
        )

    @functools.cached_property
    def file_uploads(self) -> dict[str, list[discord.Attachment]]:
        """The uploaded files of each :class:`.FileUpload`, by ``custom_id``.

        Empty if no file was uploaded. Files for which Discord did not provide data are
        :class:`discord.Object` objects.
        """
        return {
            x.custom_id: self.get_resolved_values(x.custom_id)
            for x in self.components
            if isinstance(x, FileUpload)
        }


_CONTEXT_TYPES: dict[discord.InteractionType, type[InteractionContext]] = {
    discord.InteractionType.application_command: ApplicationContext,
    discord.InteractionType.component: ComponentsContext,
    discord.InteractionType.autocomplete: AutocompleteContext,
    discord.InteractionType.modal_submit: ModalSubmitContext,
}
# By ``data.type``. Other application commands get an ``ApplicationContext``.
_COMMAND_CONTEXT_TYPES: dict[int, type[ApplicationContext]] = {
    2: UserCommandContext,
    3: MessageCommandContext,
}


def create_context(
    interaction: discord.Interaction, client, payload: dict[str, Any] | None = None
) -> InteractionContext | None:
    """Build the context for a received interaction.

    Parameters
    ----------
    interaction: discord.Interaction
        The interaction that was received.
    client: discord.Client
        The client that received it.
    payload: Optional[dict[str, Any]]
        The ``d`` field of the gateway event, or the body of the HTTP request, as
        Discord sent it. The context keeps a reference to it.

    Returns
    -------
    Optional[InteractionContext]
        ``None`` if there is no context for the type of the interaction, e.g. a ping.
    """
    context_type = _CONTEXT_TYPES.get(interaction.type)
    if context_type is None:
        return None
    if context_type is ApplicationContext:
        command_type = interaction.data.get("type")
        context_type = _COMMAND_CONTEXT_TYPES.get(command_type, ApplicationContext)
    return context_type(interaction, client, payload)
