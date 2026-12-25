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
from collections.abc import Sequence

import discord
from discord.utils import MISSING

from .commands import CommandOptionChoice
from .components import (
    ActionRow,
    Button,
    Components,
    Selection,
    components_to_payload,
)
from .errors import AlreadyDeferred
from .http import InteractionData, InteractionHTTPClient, handler_message_parameter
from .message import Message

__all__ = []

_DEFERRED_RESPONSES = (
    discord.InteractionResponseType.deferred_channel_message,
    discord.InteractionResponseType.deferred_message_update,
)


class ResponseMixin:
    """Responses that every context can send, and the state of the response."""

    def _init_response(self) -> None:
        self.deferred = False
        self.responded = False

        self.data = InteractionData(
            token=self.token, id=self.id, application_id=self.application
        )
        if hasattr(self.client, "interaction_http"):
            self.http = self.client.interaction_http
        else:
            self.http = InteractionHTTPClient(http=self.client.http)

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


class ModalResponseMixin:
    """Responding with a modal."""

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
                "components": components_to_payload(components),
            },
        }
        resp = await self.http.post_initial_response(data=self.data, payload=payload)
        self._set_initial_response(discord.InteractionResponseType.modal)
        return resp


class ComponentResponseMixin:
    """Updating the message a component belongs to."""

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


class AutocompleteResponseMixin:
    """Responding with the choices of an option."""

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
