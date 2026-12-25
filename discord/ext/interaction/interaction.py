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

import logging
from typing import Any

import discord
from discord.app_commands import AppCommandChannel, AppCommandThread, Namespace
from discord.state import ConnectionState

from ._response import (
    AutocompleteResponseMixin,
    ComponentResponseMixin,
    ModalResponseMixin,
    ResponseMixin,
)
from .components import TextInput, from_payload
from .enums import Locale
from .message import Message

__all__ = [
    "InteractionContext",
    "ApplicationContext",
    "SubcommandContext",
    "ComponentsContext",
    "AutocompleteContext",
    "ModalContext",
]

log = logging.getLogger()


class InteractionContext(ResponseMixin):
    """Represents an interaction context from Discord

    Attributes
    ----------
    client: discord.Client
        The client that is handling this interaction.
    interaction: discord.Interaction
        The original interaction built by discord.py.
    id: int
        The interaction's ID.
    version: int
        The interaction's version.
    type: discord.InteractionType
        The interaction's type
    token: str
        The interaction's token for response.
    application: int
        The interaction's application id
    guild_id: Optional[int]
        The ID of the guild the interaction was sent from.
    channel_id: Optional[int]
        The ID of the channel the interaction was sent from.
    author: Union[discord.Member, discord.User]
        The user or member that sent the interaction.
    created_at: datetime.datetime
        When the interaction was created.
    locale: Locale
        Selected language of the invoking user
    guild_locale: Optional[Locale]
        Selected language of the invoking guild
    deferred: bool
        When ``defer`` called, deferred becomes ``True``
    responded: bool
        Whether the Interaction responded through send, defer, update and defer_update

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
        self.id: int = interaction.id
        self.version: int = interaction.version
        self.type: discord.InteractionType = interaction.type
        self.token: str = interaction.token
        self.application: int = interaction.application_id

        self._state: ConnectionState = getattr(client, "_connection")

        self.guild_id: int | None = interaction.guild_id
        self.channel_id: int | None = interaction.channel_id

        self.author: discord.Member | discord.User = interaction.user
        self.created_at = interaction.created_at
        self.locale: Locale = interaction.locale
        self.guild_locale: Locale | None = interaction.guild_locale

        self._init_response()

    @property
    def guild(self) -> discord.Guild | None:
        """The guild the interaction was sent from.

        If the bot is not a member of the guild, e.g. when the app is installed to a user,
        this is a partial guild that only has the data sent with the interaction.
        """
        return self.interaction.guild

    @property
    def channel(
        self,
    ) -> discord.abc.GuildChannel | discord.Thread | discord.abc.PrivateChannel | None:
        """The channel the interaction was sent from."""
        return self.interaction.channel

    @property
    def me(self) -> discord.Member | discord.ClientUser:
        """The bot as a member of the guild, or the bot's user outside a guild.

        In a guild the bot is not a member of, the member has no roles.
        """
        if self.guild is None:
            return self.client.user
        return self.guild.me

    @property
    def voice_client(self) -> discord.VoiceClient | None:
        if self.guild is None:
            return None
        return self.guild.voice_client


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


class BaseApplicationContext(ModalPossible):
    def __init__(
        self,
        interaction: discord.Interaction,
        client,
        payload: dict[str, Any] | None = None,
    ):
        super().__init__(interaction, client, payload)
        self.target_id = interaction.data.get("target_id")
        self._resolved = interaction.data.get("resolved", {})

    def _set_options(self, options: list[dict]) -> None:
        self.options = {}
        self.option_focused: list[str] = []

        values = []
        for option in options:
            if option.get("focused", False):
                self.option_focused.append(option["name"])

            if option["type"] == 1:
                self.options["subcommand"] = SubcommandContext(
                    self.interaction, option, self.client, self._payload
                )
            elif option["type"] == 2:
                self.options["subcommand_group"] = SubcommandContext(
                    self.interaction, option, self.client, self._payload
                )
            else:
                values.append(option)

        # dict(namespace) fails because Namespace returns None for any attribute, even "keys".
        for name, value in Namespace(self.interaction, self._resolved, values):
            self.options[name] = _prefer_cached_channel(value)

        for option in values:
            # Namespace leaves a number that is still being typed as a string.
            if option["type"] == 10 and option.get("focused", False):
                try:
                    self.options[option["name"]] = float(option["value"])
                except (TypeError, ValueError):
                    pass

    def target(self, target_type, target_id: int = None):
        """Get an object that Discord sent along with this interaction.

        Parameters
        ----------
        target_type: str
            One of ``message``, ``members``, ``users``, ``roles`` or ``channels``.
        target_id: Optional[int]
            The ID of the object. Defaults to the target of the context menu command.

        Returns
        -------
            The object, or ``None`` if the interaction does not have it.
        """
        if target_id is None:
            target_id = self.target_id
        if target_id is None or target_type not in _TARGETS:
            return None

        # Namespace only gives resolved objects by option name, so look it up as an option.
        option_type, keys = _TARGETS[target_type]
        value = Namespace(
            self.interaction,
            {key: self._resolved.get(key, {}) for key in keys},
            [{"name": "target", "type": option_type, "value": str(target_id)}],
        ).target

        if isinstance(value, discord.Object):
            return None
        if target_type == "members" and not isinstance(value, discord.Member):
            return None
        if target_type == "message":
            return Message.from_message(value)
        return _prefer_cached_channel(value)


class SubcommandContext(BaseApplicationContext):
    """Represents a Discord interaction subcommand response.

    Attributes
    ----------
    name: str
        The name of the interaction.
    options: dict[str, Any]
        All response options
    option_focused: list[str]
        The names of the options the user is typing in. Only filled for autocomplete.
    """

    def __init__(
        self,
        interaction: discord.Interaction,
        option: dict,
        client,
        payload: dict[str, Any] | None = None,
    ):
        super().__init__(interaction, client, payload)
        self.name = option.get("name")
        self._set_options(option.get("options", []))


class ApplicationContext(BaseApplicationContext):
    """Represents a Discord interaction response.

    Attributes
    ----------
    name: str
        The name of the interaction.
    options: dict[str, Any]
        All response options
    option_focused: list[str]
        The names of the options the user is typing in. Only filled for autocomplete.
        For a subcommand, use the attribute of the :class:`SubcommandContext`.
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
        if self.application_type == 1:
            options = [str(self.options[i]) for i in self.options.keys()]
            return f"/{self.name} {' '.join(options)}"
        else:
            return f"/{self.name}"

    @property
    def is_context(self) -> bool:
        return self.function is not None


class ComponentsContext(ComponentResponseMixin, ModalPossible):
    """A responded context consisting of a modal.

    Attributes
    ----------
    custom_id: str
        The ID of component.
    component_type: int
        The component type of component.
    values: list[str]
        If the component type is select menu, it will contain the items selected by the user.
    message: Message
        The original message of component.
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
        self.component_type = data.get("component_type")
        if self.component_type == 3:
            self.values: list[str] = data.get("values")
        else:
            self.values: list[str] = []

        self.message = Message.from_message(
            interaction.message, None if payload is None else payload.get("message")
        )


class AutocompleteContext(AutocompleteResponseMixin, ApplicationContext):
    """A responded context consisting of an auto complete."""


class ModalContext(InteractionContext):
    """A responded context consisting of a modal.

    Attributes
    ----------
    custom_id: str
        The ID of modal.
    components: list[TextInput]
        All components that were in the modal
    """

    def __init__(
        self,
        interaction: discord.Interaction,
        client,
        payload: dict[str, Any] | None = None,
    ):
        super().__init__(interaction, client, payload)
        data = interaction.data
        components = from_payload(data.get("components", []))
        if isinstance(components, list):
            _components = []
            for x in components:
                _components += getattr(x, "components", [])
        else:
            _components = components
        self.custom_id = data.get("custom_id")
        self.components: list[TextInput] = _components


_CONTEXT_TYPES: dict[discord.InteractionType, type[InteractionContext]] = {
    discord.InteractionType.application_command: ApplicationContext,
    discord.InteractionType.component: ComponentsContext,
    discord.InteractionType.autocomplete: AutocompleteContext,
    discord.InteractionType.modal_submit: ModalContext,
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
    return context_type(interaction, client, payload)
