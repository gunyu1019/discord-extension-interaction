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

import asyncio
import logging
from collections.abc import Sequence

import discord
from discord.app_commands import AppCommandChannel, AppCommandThread, Namespace
from discord.state import ConnectionState
from discord.utils import MISSING

from .commands import CommandOptionChoice
from .components import (
    ActionRow,
    Button,
    Selection,
    Components,
    from_payload,
    TextInput,
)
from .enums import Locale
from .errors import AlreadyDeferred
from .http import InteractionHTTPClient, InteractionData, handler_message_parameter
from .message import Message

log = logging.getLogger()

_DEFERRED_RESPONSES = (
    discord.InteractionResponseType.deferred_channel_message,
    discord.InteractionResponseType.deferred_message_update,
)


class InteractionContext:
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

    def __init__(self, interaction: discord.Interaction, client):
        self.client = client
        self.interaction = interaction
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

        self.deferred = False
        self.responded = False

        self.data = InteractionData(
            token=self.token, id=self.id, application_id=self.application
        )
        if hasattr(self.client, "interaction_http"):
            self.http = self.client.interaction_http
        else:
            self.http = InteractionHTTPClient(http=self.client.http)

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

    @staticmethod
    def _get_payload(
        content=None,
        tts: bool = False,
        embed=None,
        hidden: bool = False,
        allowed_mentions=None,
        components=None,
    ) -> dict:
        payload = {}
        if content:
            payload["content"] = content
        if tts:
            payload["tts"] = tts
        if embed:
            payload["embeds"] = embed
        if allowed_mentions:
            payload["allowed_mentions"] = allowed_mentions
        if hidden:
            payload["flags"] = 1 << 6
        if components is not None:
            payload["components"] = components
        return payload

    def _adopt_response(self) -> None:
        """Take over the state of a response sent through ``interaction.response``."""
        response_type = self.interaction.response.type
        if response_type is None or self.deferred or self.responded:
            return
        self.deferred = response_type in _DEFERRED_RESPONSES
        self.responded = not self.deferred

    def _set_initial_response(
        self, response_type: discord.InteractionResponseType
    ) -> None:
        """Record an initial response that Discord has accepted."""
        self.deferred = response_type in _DEFERRED_RESPONSES
        self.responded = not self.deferred
        # discord.py has no public way to record a response sent without it, and
        # unrecorded, ``interaction.response`` would try to respond a second time.
        self.interaction.response._response_type = response_type

    def _set_original_completed(self) -> None:
        # The original response exists, so a deferred one is no longer waiting.
        self.deferred = False
        self.responded = True

    def _to_message(self, data: dict) -> Message:
        return Message(state=self._state, channel=self.channel, data=data)

    def _delete_after(
        self, delay: float | None, message_id, *, channel_id: int | None = None
    ) -> None:
        """Delete a message in the background after ``delay`` seconds.

        ``channel_id`` is for a message the interaction's webhook can not reach.
        """
        if delay is None:
            return

        async def delete():
            await asyncio.sleep(delay)
            try:
                if channel_id is None:
                    # The channel endpoint can not delete ephemeral messages.
                    await self.http.delete_followup(
                        message_id=message_id, data=self.data
                    )
                else:
                    await self.client.http.delete_message(channel_id, message_id)
            except discord.HTTPException:
                pass

        asyncio.create_task(delete())

    @property
    def voice_client(self) -> discord.VoiceClient | None:
        if self.guild is None:
            return None
        return self.guild.voice_client

    async def defer(self, hidden: bool = False):
        """Defers the interaction response.
        If it takes a long time to respond, use defer to let the user wait.

        Parameters
        ----------
        hidden: bool
            Indicates whether to hide delayed messages.
        """
        self._adopt_response()
        if self.deferred:
            raise AlreadyDeferred

        base = {"type": 5}
        if hidden:
            base["data"] = {"flags": 64}

        await self.http.post_initial_response(payload=base, data=self.data)
        self._set_initial_response(
            discord.InteractionResponseType.deferred_channel_message
        )
        return

    async def send(
        self,
        content: str | None = MISSING,
        *,
        tts: bool = False,
        embed: discord.Embed = MISSING,
        embeds: list[discord.Embed] = MISSING,
        file: discord.File = MISSING,
        files: list[discord.File] = MISSING,
        hidden: bool = False,
        allowed_mentions: discord.AllowedMentions = None,
        suppress_embeds: bool = False,
        components: list[ActionRow | Button | Selection] = None,
        poll: discord.Poll = MISSING,
        silent: bool = False,
        delete_after: float = None,
    ):
        """Responds to this interaction by sending a message.

        Parameters
        ----------
        content: Optional[str]
            The content of the message to send
        tts: bool
            Indicates if the message should be sent using text-to-speech.
        embed: Optional[discord.Embed]
            The rich embed for the content to send. This cannot be mixed with ``embeds`` parameter.
        embeds: Optional[list[discord.Embed]]
            A list of embeds to send with the content. Maximum of 10. This cannot be mixed with the ``embed`` parameter.
        file: Optional[discord.File]
            The file to upload.
        files: Optional[list[discord.File]]
            A list of files to upload. Must be a maximum of 10.
        hidden: bool
            Indicates whether to hide delayed messages.
        allowed_mentions: discord.AllowedMentions
            Controls the mentions being processed in this message.
        suppress_embeds: bool
            Whether to suppress embeds for the message. This sends the message without any embeds if set to True.
        components: list[Components]
            The component to send with the message
        poll: discord.Poll
            The poll to send with the message.
        silent: bool
            Whether to suppress push and desktop notifications for the message.
            Discord ignores it when this edits a deferred response,
            as an edit never notifies anyone.
        delete_after: Optional[float]
            If provided, the number of seconds to wait in the background before
            deleting the message. A failure to delete it is ignored.

        Returns
        -------
        Message
            The message that was sent.
        """
        self._adopt_response()
        if suppress_embeds or hidden or silent:
            flags = discord.MessageFlags(
                ephemeral=hidden,
                suppress_embeds=(
                    suppress_embeds if suppress_embeds and not self.responded else False
                ),
                suppress_notifications=silent,
            )
        else:
            flags = MISSING

        params = handler_message_parameter(
            content=content,
            tts=tts,
            embed=embed,
            embeds=embeds,
            file=file,
            files=files,
            previous_allowed_mentions=self._state.allowed_mentions,
            allowed_mentions=allowed_mentions,
            components=components,
            flags=flags,
            poll=poll,
        )

        message_id = "@original"
        if not self.responded:
            if (files is not MISSING or file is not MISSING) and not self.deferred:
                await self.defer(hidden=hidden)

            if self.deferred:
                resp = await self.http.edit_initial_response(
                    payload=params.payload,
                    form=params.multipart,
                    files=params.files,
                    data=self.data,
                )
                self._set_original_completed()
            else:
                callback = await self.http.post_initial_response(
                    payload={"type": 4, "data": params.payload},
                    data=self.data,
                    with_response=True,
                )
                self._set_initial_response(
                    discord.InteractionResponseType.channel_message
                )
                resp = callback["resource"]["message"]
        else:
            resp = await self.http.post_followup(
                payload=params.payload,
                form=params.multipart,
                files=params.files,
                data=self.data,
            )
            message_id = resp["id"]
        self._delete_after(delete_after, message_id)
        return self._to_message(resp)

    async def edit(
        self,
        message_id="@original",
        content: str | None = MISSING,
        *,
        embed: discord.Embed = MISSING,
        embeds: list[discord.Embed] = MISSING,
        attachments: Sequence[discord.Attachment | discord.File] = MISSING,
        allowed_mentions: discord.AllowedMentions = MISSING,
        components: list[ActionRow | Button | Selection] = MISSING,
        poll: discord.Poll = MISSING,
        delete_after: float = None,
    ):
        """Responds to this interaction by editing the original message or followed message.

        Parameters
        ----------
        message_id: str
            The id of message to edit.
            It can replace followed message and respond message.
            Default message id is ``@original``
        content: Optional[str]
            The content of the message to edit.
            The current content is kept if not passed, and ``None`` removes it.
        embed: Optional[discord.Embed]
            The rich embed for the content to edit. This cannot be mixed with ``embeds`` parameter.
        embeds: Optional[list[discord.Embed]]
            A list of embeds to edit with the content. Maximum of 10. This cannot be mixed with the ``embed`` parameter.
        attachments: Optional[list[discord.File]]
            A list of attachments to keep in the message as well as new files to upload.
            If ``[]`` is passed then all attachments are removed.
        allowed_mentions: discord.AllowedMentions
            Controls the mentions being processed in this message.
        components: list[Components]
            The component to edit with the message
        poll: discord.Poll
            The poll to create. Discord only accepts it when this edits the original
            response of a deferred interaction.
        delete_after: Optional[float]
            If provided, the number of seconds to wait in the background before
            deleting the message. A failure to delete it is ignored.

        Returns
        -------
        Message
            The edited message.
        """
        params = handler_message_parameter(
            content=content,
            embed=embed,
            embeds=embeds,
            previous_allowed_mentions=self._state.allowed_mentions,
            attachments=attachments,
            allowed_mentions=allowed_mentions,
            components=components,
            poll=poll,
        )

        if message_id == "@original":
            resp = await self.http.edit_initial_response(
                payload=params.payload,
                form=params.multipart,
                files=params.files,
                data=self.data,
            )
            self._set_original_completed()
        else:
            resp = await self.http.edit_followup(
                message_id=message_id,
                payload=params.payload,
                form=params.multipart,
                files=params.files,
                data=self.data,
            )
        self._delete_after(delete_after, message_id)
        return self._to_message(resp)

    async def delete(self, message_id="@original"):
        if message_id == "@original":
            await self.http.delete_initial_response(data=self.data)
            self._set_original_completed()
        else:
            await self.http.delete_followup(message_id=message_id, data=self.data)
        return


class ModalPossible(InteractionContext):
    async def modal(self, custom_id: str, title: str, components: list[Components]):
        """Respond to this interaction by sending a modal.

        Parameters
        ----------
        custom_id: str
            The ID of modal that gets received during an interaction.
        title: str
            The title of the modal.
        components: list[Components]
            A list of component included in the modal.
            Only input-text and action row are used.
        """
        payload = {
            "type": 9,
            "data": {
                "custom_id": custom_id,
                "title": title,
                "components": [
                    i.to_all_dict() if isinstance(i, ActionRow) else i.to_dict()
                    for i in components
                ],
            },
        }
        resp = await self.http.post_initial_response(data=self.data, payload=payload)
        self._set_initial_response(discord.InteractionResponseType.modal)
        return resp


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
    def __init__(self, interaction: discord.Interaction, client):
        super().__init__(interaction, client)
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
                    self.interaction, option, self.client
                )
            elif option["type"] == 2:
                self.options["subcommand_group"] = SubcommandContext(
                    self.interaction, option, self.client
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

    def __init__(self, interaction: discord.Interaction, option: dict, client):
        super().__init__(interaction, client)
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

    def __init__(self, interaction: discord.Interaction, client):
        super().__init__(interaction, client)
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


class ComponentsContext(ModalPossible):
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

    def __init__(self, interaction: discord.Interaction, client):
        super().__init__(interaction, client)
        data = interaction.data

        self.custom_id = data.get("custom_id")
        self.component_type = data.get("component_type")
        if self.component_type == 3:
            self.values: list[str] = data.get("values")
        else:
            self.values: list[str] = []

        self.message = Message.from_message(interaction.message)

    async def defer_update(self, hidden: bool = False):
        """Defers the interaction response to updates.
        If it takes a long time to update, use defer_update to let the user wait.

        Parameters
        ----------
        hidden: bool
            Indicates whether to hide delayed messages.
        """
        self._adopt_response()
        if self.deferred:
            raise AlreadyDeferred

        base = {"type": 6}
        if hidden:
            base["data"] = {"flags": 64}

        await self.http.post_initial_response(payload=base, data=self.data)
        self._set_initial_response(
            discord.InteractionResponseType.deferred_message_update
        )
        return

    async def update(
        self,
        content: str | None = MISSING,
        *,
        tts: bool = False,
        embed: discord.Embed = MISSING,
        embeds: list[discord.Embed] = MISSING,
        file: discord.File = MISSING,
        files: list[discord.File] = MISSING,
        hidden: bool = False,
        allowed_mentions: discord.AllowedMentions = None,
        suppress_embeds: bool = False,
        components: list[ActionRow | Button | Selection] = None,
        delete_after: float = None,
    ):
        """Responds to this interaction by update a message.

        Parameters
        ----------
        content: Optional[str]
            The content of the message to update
        tts: bool
            Indicates if the message should be sent using text-to-speech.
        embed: Optional[discord.Embed]
            The rich embed for the content to update. This cannot be mixed with ``embeds`` parameter.
        embeds: Optional[list[discord.Embed]]
            A list of embeds to update with the content.
            Maximum of 10. This cannot be mixed with the ``embed`` parameter.
        file: Optional[discord.File]
            The file to upload.
        files: Optional[list[discord.File]]
            A list of files to upload. Must be a maximum of 10.
        hidden: bool
            Indicates whether to hide delayed messages.
        allowed_mentions: discord.AllowedMentions
            Controls the mentions being processed in this message.
        suppress_embeds: bool
            Whether to suppress embeds for the message. This updates the message without any embeds if set to True.
        components: list[Components]
            The component to update with the message
        delete_after: Optional[float]
            If provided, the number of seconds to wait in the background before
            deleting the message. A failure to delete it is ignored.

        Notes
        -----
        After :meth:`defer`, the component's message is edited through its channel,
        which fails if it is ephemeral or the bot can not access the channel.
        The deferred response stays pending until :meth:`send` or :meth:`edit`.
        """
        self._adopt_response()
        if suppress_embeds or hidden:
            flags = discord.MessageFlags(
                ephemeral=hidden,
                suppress_embeds=(
                    suppress_embeds if suppress_embeds and not self.responded else False
                ),
            )
        else:
            flags = MISSING

        params = handler_message_parameter(
            content=content,
            tts=tts,
            embed=embed,
            embeds=embeds,
            file=file,
            files=files,
            previous_allowed_mentions=self._state.allowed_mentions,
            allowed_mentions=allowed_mentions,
            components=components,
            flags=flags,
        )

        message_id = "@original"
        channel_id = None
        if not self.responded:
            if (files is not MISSING or file is not MISSING) and not self.deferred:
                await self.defer_update()

            if (
                self.interaction.response.type
                is discord.InteractionResponseType.deferred_channel_message
            ):
                # "@original" is now the pending reply, so the component's message
                # is only reachable through its channel.
                channel_id, message_id = self.channel_id, self.message.id
                await self.client.http.edit_message(
                    channel_id, message_id, params=params
                )
            elif self.deferred:
                # Unlike the channel endpoint, this also reaches ephemeral messages
                # and guilds the bot is not in.
                await self.http.edit_initial_response(
                    payload=params.payload,
                    form=params.multipart,
                    files=params.files,
                    data=self.data,
                )
                self._set_original_completed()
            else:
                await self.http.post_initial_response(
                    payload={"type": 7, "data": params.payload}, data=self.data
                )
                self._set_initial_response(
                    discord.InteractionResponseType.message_update
                )
        else:
            resp = await self.http.post_followup(
                payload=params.payload,
                form=params.multipart,
                files=params.files,
                data=self.data,
            )
            message_id = resp["id"]
        self._delete_after(delete_after, message_id, channel_id=channel_id)


class AutocompleteContext(ApplicationContext):
    """A responded context consisting of an auto complete."""

    async def autocomplete(self, choices: list[CommandOptionChoice]):
        """Respond to this interaction by sending an option.

        Parameters
        ----------
        choices: list[CommandOptionChoice]
            choice items that users can choose from in application command option
        """
        payload = {
            "type": 8,
            "data": {"choices": [choice.to_dict() for choice in choices]},
        }
        resp = await self.http.post_initial_response(data=self.data, payload=payload)
        self._set_initial_response(discord.InteractionResponseType.autocomplete_result)
        return resp


class ModalContext(InteractionContext):
    """A responded context consisting of a modal.

    Attributes
    ----------
    custom_id: str
        The ID of modal.
    components: list[TextInput]
        All components that were in the modal
    """

    def __init__(self, interaction: discord.Interaction, client):
        super().__init__(interaction, client)
        data = interaction.data
        components = from_payload(data.get("components", []))
        if isinstance(components, list):
            _components = []
            for x in components:
                _components += x.components
        else:
            _components = components
        self.custom_id = data.get("custom_id")
        self.components: list[TextInput] = _components
