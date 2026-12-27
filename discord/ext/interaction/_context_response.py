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
import copy
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

import discord
from discord.utils import MISSING

from ._component_validation import validate_modal
from .base import Components, components_to_payload
from .command_option import CommandOptionChoice
from .errors import AlreadyDeferred, CommandLimitError
from .http import (
    InteractionData,
    InteractionHTTPClient,
    MultipartParameters,
    handler_message_parameter,
)
from .interactive_component import Button, Selection
from .layout_component import ActionRow
from .message import Message

__all__ = []

_DEFERRED_RESPONSES = (
    discord.InteractionResponseType.deferred_channel_message,
    discord.InteractionResponseType.deferred_message_update,
)
# After these, "@original" is the message of the component.
_MESSAGE_UPDATES = (
    discord.InteractionResponseType.message_update,
    discord.InteractionResponseType.deferred_message_update,
)


class _ResponseState:
    """What is known about the responses to one interaction.

    The context of a subcommand shares it with the context of its command.
    """

    def __init__(self) -> None:
        self.deferred = False
        self.responded = False
        # Whether a deferred reply is ephemeral. ``None`` if it is not known, as when
        # it was deferred through ``interaction.response``.
        self.deferred_hidden: bool | None = None
        # Held while a request decides which response this interaction gets, so that
        # concurrent calls can not both send an initial one.
        self.lock = asyncio.Lock()
        self.followups_sent = 0
        # IDs of the messages that were sent with, or changed to, Components V2.
        self.v2_messages: set[str] = set()
        # What Discord returned for the initial response, as sent and as parsed.
        self.callback: tuple[discord.InteractionResponseType, dict] | None = None
        self.callback_response: discord.InteractionCallbackResponse | None = None


class _StateAttribute:
    """An attribute of a context that is kept in its :class:`_ResponseState`."""

    def __init__(self, name: str) -> None:
        self.name = name

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        return getattr(instance._response_state, self.name)

    def __set__(self, instance, value) -> None:
        setattr(instance._response_state, self.name, value)


class ResponseMixin:
    """Responses that every context can send, and the state of the response."""

    deferred = _StateAttribute("deferred")
    responded = _StateAttribute("responded")
    _deferred_hidden = _StateAttribute("deferred_hidden")
    _response_lock = _StateAttribute("lock")

    def _init_response(self) -> None:
        self._response_state = _ResponseState()

        self.data = InteractionData(
            token=self.token, id=self.id, application_id=self.application
        )
        if hasattr(self.client, "interaction_http"):
            self.http = self.client.interaction_http
        else:
            self.http = InteractionHTTPClient(http=self.client.http)

    @property
    def _initial_response_type(self) -> discord.InteractionResponseType | None:
        """The type of the initial response, however it was sent.

        It decides which message ``@original`` is: the component's message after
        ``message_update`` and ``deferred_message_update``, the reply otherwise.
        """
        return self.interaction.response.type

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

    def _set_deferred_completed(self) -> None:
        """Record that a deferred response is no longer waiting, if there is one."""
        if self.deferred:
            self.deferred = False
            self.responded = True

    def _check_unanswered(self) -> None:
        """Raise if an initial response was sent. Hold ``_response_lock`` to call it."""
        self._adopt_response()
        if self.deferred:
            raise RuntimeError("This interaction has already been deferred.")
        if self.responded:
            raise RuntimeError("This interaction has already been responded to.")

    async def _send_initial_response(
        self,
        response_type: discord.InteractionResponseType,
        data: dict[str, Any] | None = None,
        *,
        params: MultipartParameters | None = None,
        with_response: bool = True,
    ) -> dict[str, Any] | None:
        """Send the initial response and record it once Discord has accepted it.

        Hold ``_response_lock`` and make sure that there is no response yet to call it.

        Parameters
        ----------
        response_type: discord.InteractionResponseType
            The type of the response.
        data: Optional[dict[str, Any]]
            The data of the response.
        params: Optional[MultipartParameters]
            The whole response, built with the same ``response_type``. Replaces ``data``.
        with_response: bool
            Whether to request the interaction callback response, which
            :attr:`callback_response` is made of.

        Returns
        -------
        Optional[dict[str, Any]]
            The interaction callback response, if it was requested.
        """
        if params is None:
            payload = {"type": response_type.value}
            if data is not None:
                payload["data"] = data
            params = MultipartParameters(payload=payload, multipart=None, files=None)
        resp = await self.http.post_initial_response(
            payload=params.payload,
            form=params.multipart,
            files=params.files,
            data=self.data,
            with_response=with_response,
        )
        self._set_initial_response(response_type)
        if isinstance(resp, dict):
            # The message in it is parsed again later, which changes the dicts.
            self._response_state.callback = (response_type, copy.deepcopy(resp))
        return resp

    @property
    def callback_response(self) -> discord.InteractionCallbackResponse | None:
        """The information returned by Discord for the first response.

        ``None`` if the first response was not sent with this context. Responses sent
        through ``interaction.response`` are not included, as its methods return the
        information directly.
        """
        state = self._response_state
        if state.callback_response is None and state.callback is not None:
            response_type, data = state.callback
            state.callback_response = discord.InteractionCallbackResponse(
                data=data,
                parent=self.interaction,
                state=self._state,
                type=response_type,
            )
        return state.callback_response

    async def _request_original(self, request: Callable[[], Awaitable[Any]]) -> Any:
        """Run a request on ``@original``, which completes a deferred response."""
        async with self._response_lock:
            self._adopt_response()
            if not self.responded:
                resp = await request()
                self._set_deferred_completed()
                return resp
        return await request()

    async def _defer(
        self, response_type: discord.InteractionResponseType, hidden: bool
    ) -> None:
        async with self._response_lock:
            self._adopt_response()
            if self.deferred:
                raise AlreadyDeferred("This interaction has already been deferred.")
            self._check_unanswered()
            await self._send_initial_response(
                response_type, {"flags": 64} if hidden else None
            )
            self._deferred_hidden = hidden

    def _to_message(self, data: dict, message_id: int | str) -> Message:
        self._remember_v2(data, message_id)
        return Message(state=self._state, channel=self.channel, data=data)

    def _message_key(self, message_id: int | str) -> str:
        """Tell the messages of this interaction apart, whatever they are called."""
        if message_id == "@original" and self._initial_response_type in (
            _MESSAGE_UPDATES
        ):
            message_id = self.message.id
        return str(message_id)

    def _remember_v2(self, data: dict | None, message_id: int | str) -> None:
        """Remember if a message that Discord returned uses Components V2."""
        flags = discord.MessageFlags._from_value((data or {}).get("flags") or 0)
        if flags.components_v2:
            self._response_state.v2_messages.add(self._message_key(message_id))

    def _is_v2_message(self, message_id: int | str) -> bool:
        """Whether a message is known to use Components V2, which is permanent."""
        key = self._message_key(message_id)
        if key in self._response_state.v2_messages:
            return True
        message = getattr(self, "message", None)
        return (
            message is not None
            and key == str(message.id)
            and message.flags.components_v2
        )

    def _delete_after(self, delay: float | None, message_id) -> None:
        """Delete a message in the background after ``delay`` seconds."""
        if delay is None:
            return

        async def delete():
            await asyncio.sleep(delay)
            try:
                # The channel endpoint can not delete ephemeral messages.
                await self.http.delete_followup(message_id=message_id, data=self.data)
            except discord.HTTPException:
                pass

        asyncio.create_task(delete())

    async def defer(self, hidden: bool = False):
        """Defer the response if it takes longer than 3 seconds.

        Discord displays that the bot is thinking until a response is sent with
        :meth:`send` or :meth:`edit`.

        Parameters
        ----------
        hidden: bool
            Whether the response is displayed only to the user. Cannot be changed
            afterwards.

        Raises
        ------
        AlreadyDeferred
            The response is already deferred.
        RuntimeError
            The interaction has already been responded to.
        """
        await self._defer(
            discord.InteractionResponseType.deferred_channel_message, hidden
        )

    async def launch_activity(self) -> discord.InteractionCallbackResponse | None:
        """Respond by launching the Activity of the application.

        Only available as the first response to a command, a component or a modal.

        Returns
        -------
        Optional[discord.InteractionCallbackResponse]
            The information returned by Discord, including the ID of the Activity
            instance.

        Raises
        ------
        RuntimeError
            The interaction has already been responded to or deferred, or it is an
            autocomplete request.
        """
        async with self._response_lock:
            self._check_unanswered()
            await self._send_initial_response(
                discord.InteractionResponseType.launch_activity, with_response=True
            )
        return self.callback_response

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
        components: list[ActionRow | Button | Selection] = MISSING,
        poll: discord.Poll = MISSING,
        silent: bool = False,
        delete_after: float = None,
    ):
        """Respond with a message.

        Sends the first response, completes a response deferred with :meth:`defer`, or
        sends a follow-up if the interaction has already been responded to. After
        :meth:`defer_update <ComponentsContext.defer_update>`, a follow-up is sent, as
        the first response is the message that contains the component.

        Parameters
        ----------
        content: Optional[str]
            The content of the message.
        tts: bool
            Whether the message is read out with text-to-speech.
        embed: Optional[discord.Embed]
            The embed of the message. Cannot be used together with ``embeds``.
        embeds: Optional[list[discord.Embed]]
            The embeds of the message. Max. 10. Cannot be used together with ``embed``.
        file: Optional[discord.File]
            The file to upload. Cannot be used together with ``files``.
        files: Optional[list[discord.File]]
            The files to upload. Max. 10. Cannot be used together with ``file``.
        hidden: bool
            Whether the message is displayed only to the user. For a deferred response,
            the value passed to :meth:`defer` applies.
        allowed_mentions: discord.AllowedMentions
            The mentions that trigger a notification.
        suppress_embeds: bool
            Whether to hide all embeds, including link previews.
        components: list[Components]
            The components of the message. Buttons and select menus without an
            :class:`ActionRow` are placed in separate rows.
        poll: discord.Poll
            The poll to send with the message.
        silent: bool
            Whether to send the message without push and desktop notifications. Discord
            ignores the argument for a deferred response, as editing a message does not
            trigger a notification.
        delete_after: Optional[float]
            The number of seconds after which the message is deleted in the background.
            Errors during the deletion are ignored.

        Returns
        -------
        Message
            The sent message.

        Raises
        ------
        RuntimeError
            ``hidden`` was specified, but the response was deferred without ``hidden``.
        ComponentError
            The components are invalid. No request was sent.
        TypeError
            ``embed`` and ``embeds``, or ``file`` and ``files``, were used together.
        """
        if suppress_embeds or hidden or silent:
            flags = discord.MessageFlags(
                ephemeral=hidden,
                suppress_embeds=suppress_embeds,
                suppress_notifications=silent,
            )
        else:
            flags = MISSING

        def parameters(
            response_type: discord.InteractionResponseType = MISSING,
        ) -> MultipartParameters:
            return handler_message_parameter(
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
                response_type=response_type,
            )

        message_id = "@original"
        resp = None
        async with self._response_lock:
            self._adopt_response()
            if self.deferred:
                if (
                    self._initial_response_type
                    is discord.InteractionResponseType.deferred_channel_message
                ):
                    if hidden and not self._deferred_hidden:
                        raise RuntimeError(
                            "A deferred response can not be hidden afterwards. "
                            "Use ctx.defer(hidden=True)."
                        )
                    with parameters() as params:
                        resp = await self.http.edit_initial_response(
                            payload=params.payload,
                            form=params.multipart,
                            files=params.files,
                            data=self.data,
                        )
                    self._set_deferred_completed()
            elif not self.responded:
                response_type = discord.InteractionResponseType.channel_message
                with parameters(response_type) as params:
                    callback = await self._send_initial_response(
                        response_type, params=params
                    )
                resp = callback["resource"]["message"]

        if resp is None:
            with parameters() as params:
                resp = await self.http.post_followup(
                    payload=params.payload,
                    form=params.multipart,
                    files=params.files,
                    data=self.data,
                )
            self._response_state.followups_sent += 1
            self._set_deferred_completed()
            message_id = resp["id"]
        self._delete_after(delete_after, message_id)
        return self._to_message(resp, message_id)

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
        """Edit the first response or a follow-up.

        Only the specified arguments are changed. Editing the first response after
        :meth:`defer` completes the response.

        Parameters
        ----------
        message_id: Union[int, str]
            The ID of a follow-up. If omitted, the first response is used.
        content: Optional[str]
            The new content. ``None`` removes the content.
        embed: Optional[discord.Embed]
            The new embed. Cannot be used together with ``embeds``.
        embeds: Optional[list[discord.Embed]]
            The new embeds. Max. 10. Cannot be used together with ``embed``.
        attachments: Optional[list[Union[discord.Attachment, discord.File]]]
            The attachments to keep and the new files to upload. ``[]`` removes all
            attachments.
        allowed_mentions: discord.AllowedMentions
            The mentions that trigger a notification.
        components: list[Components]
            The new components. ``[]`` removes all components.
        poll: discord.Poll
            The poll to create. Discord supports this only when editing the first
            response of a deferred interaction.
        delete_after: Optional[float]
            The number of seconds after which the message is deleted in the background.
            Errors during the deletion are ignored.

        Returns
        -------
        Message
            The edited message.
        """
        with handler_message_parameter(
            content=content,
            embed=embed,
            embeds=embeds,
            previous_allowed_mentions=self._state.allowed_mentions,
            attachments=attachments,
            allowed_mentions=allowed_mentions,
            components=components,
            poll=poll,
            edited_message=None,
            is_v2=self._is_v2_message(message_id),
        ) as params:

            async def request():
                return await self.http.edit_followup(
                    message_id=message_id,
                    payload=params.payload,
                    form=params.multipart,
                    files=params.files,
                    data=self.data,
                )

            if message_id == "@original":
                resp = await self._request_original(request)
            else:
                resp = await request()
        self._delete_after(delete_after, message_id)
        return self._to_message(resp, message_id)

    async def fetch(self, message_id="@original") -> Message:
        """Fetch the first response or a follow-up.

        Parameters
        ----------
        message_id: Union[int, str]
            The ID of a follow-up. If omitted, the first response is used. After
            :meth:`defer_update <ComponentsContext.defer_update>` or :meth:`update
            <ComponentsContext.update>`, this is the message that contains the
            component.

        Returns
        -------
        Message
            The current message.
        """
        if message_id == "@original":
            resp = await self.http.get_initial_response(data=self.data)
        else:
            resp = await self.http.get_followup(message_id=message_id, data=self.data)
        return self._to_message(resp, message_id)

    async def delete(self, message_id="@original"):
        """Delete the first response or a follow-up.

        Parameters
        ----------
        message_id: Union[int, str]
            The ID of a follow-up. If omitted, the first response is used.
        """
        if message_id == "@original":
            await self._request_original(
                lambda: self.http.delete_initial_response(data=self.data)
            )
        else:
            await self.http.delete_followup(message_id=message_id, data=self.data)


class ModalResponseMixin:
    """Responding with a modal."""

    async def modal(self, custom_id: str, title: str, components: list[Components]):
        """Respond by opening a modal.

        Only available as the first response, and therefore not after
        :meth:`~InteractionContext.defer`. The submission is received by a
        :func:`detect_modal` handler or :meth:`Client.wait_for_modal`.

        Parameters
        ----------
        custom_id: str
            The ID that identifies the modal. Max. 100 characters.
        title: str
            The title of the modal. Max. 45 characters.
        components: list[Components]
            1 to 5 components. Each input must be placed in a :class:`Label`. Texts are
            specified with :class:`TextDisplay`.

        Raises
        ------
        RuntimeError
            The interaction has already been deferred or responded to.
        ComponentError
            The modal is invalid. No request was sent.
        """
        data = {
            "custom_id": custom_id,
            "title": title,
            "components": components_to_payload(
                validate_modal(custom_id, title, components)
            ),
        }
        async with self._response_lock:
            self._check_unanswered()
            return await self._send_initial_response(
                discord.InteractionResponseType.modal, data
            )


class ComponentResponseMixin:
    """Updating the message a component belongs to."""

    def _check_message(self) -> None:
        """Raise if there is no such message, as for a modal a command opened."""
        if self.message is None:
            raise RuntimeError(
                "There is no message to update: "
                "this modal was not opened from a component."
            )

    async def defer_update(self, hidden: bool = False):
        """Defer the response if updating the message takes longer than 3 seconds.

        The message is not changed until :meth:`update` is called, and no loading state
        is displayed to the user.

        Parameters
        ----------
        hidden: bool
            Has no effect, as the visibility of the message cannot be changed.

        Raises
        ------
        AlreadyDeferred
            The response is already deferred.
        RuntimeError
            The interaction has already been responded to, or it is a modal that was not
            opened by a component.
        """
        self._check_message()
        await self._defer(
            discord.InteractionResponseType.deferred_message_update, hidden
        )

    async def _edit_component_message(self, params: MultipartParameters) -> int | str:
        """Edit the component's message after the initial response.

        This is the only place that decides how the message is reached. The returned
        ID works for the other webhook requests of this interaction as well.
        """
        if self._initial_response_type in _MESSAGE_UPDATES:
            message_id = "@original"
        else:
            # "@original" is the reply, or does not exist after a modal.
            message_id = self.message.id
        resp = await self.http.edit_followup(
            message_id=message_id,
            payload=params.payload,
            form=params.multipart,
            files=params.files,
            data=self.data,
        )
        self._remember_v2(resp, message_id)
        return message_id

    async def update(
        self,
        content: str | None = MISSING,
        *,
        tts: bool = MISSING,
        embed: discord.Embed | None = MISSING,
        embeds: list[discord.Embed] | None = MISSING,
        file: discord.File = MISSING,
        files: list[discord.File] = MISSING,
        hidden: bool = False,
        allowed_mentions: discord.AllowedMentions = None,
        suppress_embeds: bool = MISSING,
        components: list[ActionRow | Button | Selection] | None = MISSING,
        delete_after: float = None,
    ):
        """Edit the message that contains the component, regardless of previous
        responses.

        Only the specified arguments are changed. To remove an element, pass
        ``content=None``, ``embed=None`` or ``components=[]``.

        Parameters
        ----------
        content: Optional[str]
            The new content.
        tts: bool
            Whether the message is read out with text-to-speech.
        embed: Optional[discord.Embed]
            The new embed. Cannot be used together with ``embeds``.
        embeds: Optional[list[discord.Embed]]
            The new embeds. Max. 10. Cannot be used together with ``embed``.
        file: Optional[discord.File]
            The file to upload. Replaces the attachments of the message.
        files: Optional[list[discord.File]]
            The files to upload. Max. 10. Replaces the attachments of the message.
        hidden: bool
            Has no effect, as the visibility of a message cannot be changed.
        allowed_mentions: discord.AllowedMentions
            The mentions that trigger a notification.
        suppress_embeds: bool
            Whether to hide all embeds of the message. ``False`` displays them again.
        components: Optional[list[Components]]
            The new components.
        delete_after: Optional[float]
            The number of seconds after which the message is deleted in the background.
            Errors during the deletion are ignored.

        Raises
        ------
        RuntimeError
            The response was deferred with :meth:`~InteractionContext.defer`, which
            requires a new message. To update the message later, use
            :meth:`defer_update`. Also raised for a modal that was not opened by a
            component.
        ComponentError
            The components are invalid. No request was sent.
        """
        self._check_message()
        if suppress_embeds is not MISSING:
            flags = discord.MessageFlags(suppress_embeds=suppress_embeds)
        else:
            flags = MISSING

        def parameters(
            response_type: discord.InteractionResponseType = MISSING,
        ) -> MultipartParameters:
            return handler_message_parameter(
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
                response_type=response_type,
                edited_message=self.message,
                is_v2=self._is_v2_message(self.message.id),
            )

        async with self._response_lock:
            self._adopt_response()
            answered = self.deferred or self.responded
            if not answered:
                response_type = discord.InteractionResponseType.message_update
                with parameters(response_type) as params:
                    resp = await self._send_initial_response(
                        response_type, params=params
                    )
                message_id = "@original"
                resource = (resp or {}).get("resource") or {}
                self._remember_v2(resource.get("message"), message_id)
            elif self.deferred and self._initial_response_type not in _MESSAGE_UPDATES:
                raise RuntimeError(
                    "The message can not be updated while a reply is deferred. "
                    "Use ctx.defer_update() instead of ctx.defer()."
                )

        if answered:
            with parameters() as params:
                message_id = await self._edit_component_message(params)
            self._set_deferred_completed()
        self._delete_after(delete_after, message_id)


class AutocompleteResponseMixin:
    """Responding with the choices of an option."""

    async def launch_activity(self):
        """Not available: only :meth:`autocomplete` answers an autocomplete request.

        Raises
        ------
        RuntimeError
            Always.
        """
        raise RuntimeError("An autocomplete request can not launch an Activity.")

    async def autocomplete(self, choices: list[CommandOptionChoice]):
        """Respond with a list of choices.

        Parameters
        ----------
        choices: list[CommandOptionChoice]
            The choices. Max. 25. ``[]`` displays an empty list.

        Raises
        ------
        RuntimeError
            The interaction has already been responded to.
        CommandLimitError
            The number of choices exceeds 25. No response is sent.
        """
        data = {"choices": [choice.to_dict() for choice in choices]}
        if len(data["choices"]) > 25:
            raise CommandLimitError(
                f"Discord shows at most 25 choices, not {len(data['choices'])}."
            )
        async with self._response_lock:
            self._check_unanswered()
            return await self._send_initial_response(
                discord.InteractionResponseType.autocomplete_result, data
            )
