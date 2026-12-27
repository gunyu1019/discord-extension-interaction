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
    """A read-only copy of a JSON object that Discord sent.

    A key is read as an attribute or an item: ``envelope.member.nick`` or
    ``envelope["member"]["nick"]``. A missing key is ``None`` as an attribute and
    raises :class:`KeyError` as an item. ``in``, ``len`` and iteration work on the
    keys. There are no methods, so that no key is hidden by one.

    Objects are :class:`Envelope` and arrays are :class:`tuple`. Other values are as
    Discord sent them, e.g. IDs are :class:`str`. ``token`` is left out of ``repr``.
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
    """What every context has: who used something where, and the ways to respond.

    A function never receives an object of this class itself, but one of the classes
    below it.

    Attributes
    ----------
    client: discord.Client
        The client that received the interaction.
    interaction: discord.Interaction
        The interaction as an object of discord.py.
    id: int
        The ID of the interaction.
    version: int
        The version of the interaction, always ``1``.
    type: discord.InteractionType
        The type of the interaction.
    token: str
        The token that responses are sent with. It is valid for 15 minutes.
    application: int
        The ID of the application.
    guild_id: Optional[int]
        The ID of the guild the interaction was sent from. ``None`` outside a guild.
    channel_id: Optional[int]
        The ID of the channel the interaction was sent from. ``None`` only if Discord
        sent no channel.
    author: Union[discord.Member, discord.User]
        Who sent the interaction. A :class:`discord.Member` in a guild that is in the
        client's cache, otherwise a :class:`discord.User`, also in a guild the bot
        is not a member of.
    created_at: datetime.datetime
        When the interaction was created.
    locale: discord.Locale
        The language of the user.
    guild_locale: Optional[discord.Locale]
        The preferred language of the guild. ``None`` outside a guild.
    deferred: bool
        Whether a deferred response is waiting to be completed.
    responded: bool
        Whether the interaction has been responded to. ``False`` while a response is only
        deferred.

    Notes
    -----
    A response sent through ``interaction.response`` is reflected in ``deferred`` and
    ``responded`` once a response method of this context is called.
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
        """The guild the interaction was sent from.

        ``None`` outside a guild, and also in a guild that is not in the client's
        cache, e.g. when the app is installed to a user. :attr:`guild_id` is set in
        the latter case.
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
        """The channel the interaction was sent from.

        A :class:`discord.PartialMessageable` if discord.py can not tell what the
        channel is. ``None`` only if Discord sent no channel.
        """
        return self._channel

    @property
    def me(self) -> discord.Member | discord.ClientUser:
        """The bot as a member of the guild.

        The bot's user if :attr:`guild` is ``None``.
        """
        if self.guild is None:
            return self.client.user
        return self.guild.me

    @property
    def voice_client(self) -> discord.VoiceClient | None:
        """The voice connection of the bot in the guild.

        ``None`` if there is none, or if :attr:`guild` is ``None``.
        """
        if self.guild is None:
            return None
        return self.guild.voice_client

    @property
    def permissions(self) -> discord.Permissions:
        """The permissions of the user in the channel, as Discord sent them.

        No permission outside a guild.
        """
        return self.interaction.permissions

    @property
    def app_permissions(self) -> discord.Permissions | None:
        """The permissions of the app in the channel, as Discord sent them.

        ``None`` if Discord sent none.
        """
        if self._payload is not None and "app_permissions" not in self._payload:
            return None
        return self.interaction.app_permissions

    @property
    def context(self) -> ApplicationContextType | int | None:
        """Where the interaction was triggered.

        An :class:`int` for a place this package does not know, and ``None`` if
        Discord did not tell.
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

        The ID of the guild or user for each installation type. The guild install
        has the ID ``0`` in a DM with the bot. A type this package does not know is
        an :class:`int`.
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
        """The largest file in bytes that a response can upload."""
        return self.interaction.filesize_limit

    @property
    def envelope(self) -> Envelope:
        """The interaction as Discord sent it, read-only.

        Empty if the context was not built from a payload, e.g. when a
        ``discord.Interaction`` is wrapped by hand, so every attribute is ``None``.
        It includes the ``token``.
        """
        if self._envelope is None:
            self._envelope = Envelope(self._payload or {})
        return self._envelope

    @property
    def command_guild_id(self) -> int | None:
        """The ID of the guild the command is registered to.

        ``None`` for a global command, and if there is no command, as for a component.
        Unlike :attr:`guild_id`, it is not where the command was used.
        """
        value = (self.interaction.data or {}).get("guild_id")
        return None if value is None else int(value)

    @property
    def followup_remaining(self) -> int | None:
        """How many more followup messages this interaction can send.

        Discord allows five if only a user installation authorized the interaction.
        ``None`` if there is no limit. Followups sent through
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
        """Get an object that Discord sent along with this interaction.

        Parameters
        ----------
        type: str
            One of ``message``, ``members``, ``users``, ``roles`` or ``channels``.
        target_id: Optional[int]
            The ID of the object. Defaults to the target of the context menu command.

        Returns
        -------
        Any
            The object, or ``None`` if the interaction does not have it.
            ``members`` is always ``None`` if :attr:`~InteractionContext.guild` is
            ``None``.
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
    """A subcommand or a group that was used, as a part of its command.

    It is in the ``options`` of the :class:`ApplicationContext` under the key
    ``subcommand`` or ``subcommand_group``. The function of a subcommand receives the
    :class:`ApplicationContext`, so you rarely need this class. It can respond like
    :class:`ApplicationContext`, but there is only one initial response for both.

    Attributes
    ----------
    name: str
        The name of the subcommand or group.
    options: dict[str, Any]
        The options the user filled in. See :class:`ApplicationContext` for the types.
    option_focused: list[str]
        The names of the options the user is typing in. Only filled for autocomplete.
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
    """The use of a command. The function of a slash command receives it as ``ctx``.

    Attributes
    ----------
    name: str
        The name of the command. For a subcommand, that of its command.
    application_type: int
        The type of the command, a value of :class:`ApplicationCommandType`.
    command_id: str
        The ID of the command.
    target_id: Optional[str]
        The ID of the user or message that a user or message command was used on.
    function: Optional[Union[Command, SubCommand, MemberCommand, ContextMenuCommand]]
        The command of the client that runs. ``None`` if the client does not have it.
    parents: Optional[object]
        The cog of the command, if it belongs to one.
    options: dict[str, Any]
        The options the user filled in, by the name Discord knows them by.

        * A user is a :class:`discord.Member`, or a :class:`discord.User` if the
          user is not in the guild or :attr:`~InteractionContext.guild` is ``None``.
        * A role is a :class:`discord.Role`. If :attr:`~InteractionContext.guild` is
          ``None``, the ``guild`` of the role is a partial one.
        * A mentionable is one of the above.
        * A channel or thread is the cached one, otherwise a
          :class:`discord.app_commands.AppCommandChannel` or
          :class:`discord.app_commands.AppCommandThread`.
        * An attachment is a :class:`discord.Attachment`.

        During autocomplete, the option the user is typing in is the ``str`` as
        Discord sent it, whatever its type, and required options may be missing.
        An object that Discord did not send along is a :class:`discord.Object`.
    option_focused: list[str]
        The names of the options the user is typing in, also those of a
        subcommand. Only filled for autocomplete.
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
        """The command as text, e.g. ``/tag show rules``.

        It consists of the names of the command and its subcommand, and the values of the
        options.
        """
        if self.application_type == 1:
            return f"/{self.name} {' '.join(_content_parts(self.options))}"
        else:
            return f"/{self.name}"

    @property
    def is_context(self) -> bool:
        """Whether the client has the command, so that a function runs for it."""
        return self.function is not None


class UserCommandContext(ApplicationContext):
    """The use of a user command, made by :func:`user`."""

    @functools.cached_property
    def target(self) -> discord.Member | discord.User | None:
        """The user the command was used on.

        A :class:`discord.Member` if the user is in the guild and
        :attr:`~InteractionContext.guild` is not ``None``, otherwise a
        :class:`discord.User`.
        """
        member = self.resolve_target("members")
        return self.resolve_target("users") if member is None else member

    @property
    def user(self) -> discord.Member | discord.User | None:
        """The same object as :attr:`target`.

        The user who used the command is :attr:`~InteractionContext.author`.
        """
        return self.target


class MessageCommandContext(ApplicationContext):
    """The use of a message command, made by :func:`message`."""

    @functools.cached_property
    def target(self) -> Message | None:
        """The message the command was used on."""
        return self.resolve_target("message")

    @property
    def message(self) -> Message | None:
        """The same object as :attr:`target`."""
        return self.target


class ComponentsContext(ComponentResponseMixin, ModalPossible):
    """The use of a button or select menu of a message.

    Attributes
    ----------
    custom_id: str
        The ``custom_id`` of the component.
    component_type: int
        The number of the component type, ``TYPE`` of the component classes.
    values: list[str]
        What the user selected in a select menu, as Discord sent it: the strings of
        a :class:`.Selection`, the IDs for the other select menus. Empty for any
        other component. See :attr:`resolved_values` for the objects.
    message: Message
        The message the component belongs to.
    custom_id_match: Optional[re.Match]
        The match, if the handler or waiter was found by a pattern.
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
        """What the user selected, as objects and in the order of :attr:`values`.

        * :class:`.Selection`: the strings of :attr:`values`.
        * :class:`.UserSelection`: a :class:`discord.Member`, or a
          :class:`discord.User` if the user is not in the guild or
          :attr:`~InteractionContext.guild` is ``None``.
        * :class:`.RoleSelection`: a :class:`discord.Role`. If
          :attr:`~InteractionContext.guild` is ``None``, the ``guild`` of the role is a
          partial one.
        * :class:`.MentionableSelection`: one of the two above.
        * :class:`.ChannelSelection`: the cached channel or thread, otherwise a
          :class:`discord.app_commands.AppCommandChannel` or
          :class:`discord.app_commands.AppCommandThread`.

        An object that Discord did not send along is a :class:`discord.Object`,
        which only has the ID. Empty for other components.
        """
        return _resolve_values(
            self.interaction, self._resolved, self.component_type, self.values
        )

    @property
    def component_id(self) -> int | None:
        """The numeric ``id`` of the component that was used."""
        return self.interaction.data.get("id")


class AutocompleteContext(AutocompleteResponseMixin, ApplicationContext):
    """A request for choices while the user types in an option.

    :attr:`~ApplicationContext.option_focused` has the name of that option, and
    :attr:`~ApplicationContext.options` what was entered so far. It can only be answered
    with :meth:`autocomplete`, or by returning the choices from the handler.
    """


class ModalSubmitContext(ComponentResponseMixin, InteractionContext):
    """The submission of a modal.

    A submission can not be answered with another modal.

    If a component of a message opened the modal, :meth:`~ComponentsContext.update` and
    :meth:`~ComponentsContext.defer_update` change that message, as for a
    :class:`ComponentsContext`.
    Otherwise both raise :class:`RuntimeError`.

    Attributes
    ----------
    custom_id: str
        The ``custom_id`` of the modal.
    components: list[Components]
        The inputs of the modal with what the user entered, without the
        :class:`.Label` or :class:`.ActionRow` around them. Text inputs,
        :class:`.RadioGroup`, :class:`.Checkbox` and :class:`.ColorPicker` have
        ``value``; select menus, :class:`.CheckboxGroup` and :class:`.FileUpload`
        have ``values``.
    message: Optional[Message]
        The message of the component that opened the modal. ``None`` if a command
        opened it.
    custom_id_match: Optional[re.Match]
        The match, if the handler or waiter was found by a pattern.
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
        """The input with the ``custom_id``, or ``None`` if the modal had none."""
        return next(
            (x for x in self.components if getattr(x, "custom_id", None) == custom_id),
            None,
        )

    def get_resolved_values(self, custom_id: str) -> list | None:
        """What the user chose in a select menu or file upload, as objects.

        The objects are those of :attr:`ComponentsContext.resolved_values`, in the
        order of the selection; a file is a :class:`discord.Attachment`. An object
        that Discord did not send along is a :class:`discord.Object`.

        Returns
        -------
        Optional[list]
            Empty if the user chose nothing. ``None`` if the modal had no select
            menu or file upload with this custom ID.
        """
        component = self.get_component(custom_id)
        if not isinstance(component, (BaseSelection, FileUpload)):
            return None
        return _resolve_values(
            self.interaction, self._resolved, component.TYPE, component.values
        )

    @functools.cached_property
    def file_uploads(self) -> dict[str, list[discord.Attachment]]:
        """The uploaded files of each :class:`.FileUpload`, by its custom ID.

        The list is empty for an upload that was left empty. A file that Discord
        did not send along is a :class:`discord.Object`.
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
