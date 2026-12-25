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
import secrets
from typing import Any
from collections.abc import Sequence

import discord
from discord.state import ConnectionState
from discord.utils import MISSING, get_slots

from .base import Components, from_payload
from .errors import InvalidArgument, AlreadyDeferred
from .http import handler_message_parameter
from .interactive_component import Button, Selection
from .layout_component import ActionRow

__all__ = ["Message", "MessageTransferable", "MessageEditable"]


def _convert_emoji(emoji: discord.PartialEmoji) -> dict[str, Any]:
    # This package keeps emoji in the payload shape, where the id is a string.
    data = {"name": emoji.name or None}
    if emoji.id is not None:
        data["id"] = str(emoji.id)
    if emoji.animated:
        data["animated"] = True
    return data


def _media_payload(media: discord.UnfurledMediaItem) -> dict[str, Any]:
    # discord.py serializes only the URL, but what was received should be readable.
    fields = {
        "proxy_url": media.proxy_url,
        "height": media.height,
        "width": media.width,
        "placeholder": media.placeholder,
        "content_type": media.content_type,
        "flags": media.flags.value or None,
        "attachment_id": media.attachment_id,
    }
    return {"url": media.url, **{k: v for k, v in fields.items() if v is not None}}


def _component_payload(component: discord.Component) -> dict[str, Any]:
    """The JSON of a component parsed by discord.py, as far as it is still known."""
    if isinstance(
        component, (discord.ActionRow, discord.SectionComponent, discord.Container)
    ):
        # Built here, so that the children are completed as well.
        payload = {
            "type": component.type.value,
            "components": [_component_payload(x) for x in component.children],
        }
        if component.id is not None:
            payload["id"] = component.id
        if isinstance(component, discord.SectionComponent):
            # None if discord.py does not know its type.
            if component.accessory is not None:
                payload["accessory"] = _component_payload(component.accessory)
        elif isinstance(component, discord.Container):
            payload["spoiler"] = component.spoiler
            if component.accent_colour is not None:
                payload["accent_color"] = component.accent_colour.value
        return payload

    payload = component.to_dict()
    if isinstance(component, discord.Button) and component.emoji is not None:
        payload["emoji"] = _convert_emoji(component.emoji)
    elif isinstance(component, discord.SelectMenu):
        for data, option in zip(payload.get("options", []), component.options):
            if option.emoji is not None:
                data["emoji"] = _convert_emoji(option.emoji)
        # Discord sends IDs as strings; discord.py's to_dict() gives integers.
        for data in payload.get("default_values", []):
            data["id"] = str(data["id"])
        # discord.py always adds this field, which only modals use.
        payload.pop("required", None)
    elif isinstance(component, discord.ThumbnailComponent):
        payload["media"] = _media_payload(component.media)
    elif isinstance(component, discord.MediaGalleryComponent):
        for data, item in zip(payload["items"], component.items):
            data["media"] = _media_payload(item.media)
    elif isinstance(component, discord.FileComponent):
        payload["file"] = _media_payload(component.media)
        payload["name"] = component.name
        payload["size"] = component.size
    return payload


def _convert_components(components: Sequence[discord.Component]) -> list[Components]:
    # Types that discord.py does not know are missing here.
    return from_payload([_component_payload(x) for x in components])


class _MessageSnapshot(discord.MessageSnapshot):
    """A forwarded message whose components are this package's objects."""

    __slots__ = ("_source",)

    @classmethod
    def _wrap(
        cls, source: discord.MessageSnapshot, data: dict[str, Any] | None
    ) -> "_MessageSnapshot":
        self = cls.__new__(cls)
        for slot in get_slots(type(source)):
            if hasattr(source, slot):
                setattr(self, slot, getattr(source, slot))
        self._source = source
        if data is None:
            self.components = _convert_components(source.components)
        else:
            self.components = from_payload(data.get("components", []))
        return self

    @property
    def cached_message(self) -> discord.Message | None:
        # discord.py finds it by comparing components with its cached messages.
        return self._source.cached_message


def _wrap_snapshots(
    snapshots: Sequence[discord.MessageSnapshot], data: dict[str, Any] | None
) -> list[discord.MessageSnapshot]:
    raw = [] if data is None else data.get("message_snapshots") or []
    return [
        _MessageSnapshot._wrap(x, raw[i]["message"] if i < len(raw) else None)
        for i, x in enumerate(snapshots)
    ]


def _check_stickers(stickers):
    if stickers is MISSING or stickers is None:
        return stickers
    stickers = list(stickers)
    if len(stickers) > 3:
        raise ValueError("stickers has a maximum of 3 elements.")
    return stickers


class Message(discord.Message):
    """Represents a message from Discord for ``discord-extension-interaction``
    This depends on :class:`discord.Message`.

    Attributes
    ----------
    components: list[Component]
        A list of components in the message. Referenced messages and forwarded
        snapshots (``message_snapshots``) hold them too.
    """

    def __init__(
        self,
        *,
        state: ConnectionState,
        channel: discord.TextChannel | discord.DMChannel | discord.GroupChannel,
        data: dict[str, Any]
    ):
        if "message_reference" in data and "channel_id" not in data.get(
            "message_reference", {}
        ):
            data["message_reference"]["channel_id"] = channel.id
        super().__init__(state=state, channel=channel, data=data)
        self.components = from_payload(data.get("components", []))
        self.message_snapshots = _wrap_snapshots(self.message_snapshots, data)

    @classmethod
    def from_message(
        cls, message: discord.Message, data: dict[str, Any] | None = None
    ) -> "Message":
        """Wraps a message that discord.py has already parsed.

        ``message`` is not modified. The result is a snapshot: it is not put in
        discord.py's message cache, so later gateway updates do not reach it.

        Parameters
        ----------
        message: :class:`discord.Message`
            The message to wrap, e.g. one received by ``on_message``.
        data: Optional[dict[str, Any]]
            The payload that ``message`` was parsed from, if it is known. The
            components are read from it, as discord.py drops the types it does not
            know. It is not modified.

        Returns
        -------
        Message
            ``message`` itself if it is already an instance of this class.
        """
        if isinstance(message, cls):
            return message

        # __init__ is not run again: parsing has side effects on discord.py's cache.
        self = cls.__new__(cls)
        for slot in get_slots(type(message)):
            if hasattr(message, slot):
                setattr(self, slot, getattr(message, slot))

        if data is None:
            self.components = _convert_components(getattr(message, "components", []))
        else:
            self.components = from_payload(data.get("components", []))
        self.message_snapshots = _wrap_snapshots(
            getattr(message, "message_snapshots", []), data
        )

        reference = self.reference
        if reference is not None and isinstance(reference.resolved, discord.Message):
            # The source stays in discord.py's cache, so its reference is not touched.
            self.reference = copy.copy(reference)
            self.reference.resolved = cls.from_message(
                reference.resolved,
                None if data is None else data.get("referenced_message"),
            )
        return self

    async def send(
        self,
        content: str | None = MISSING,
        *,
        tts: bool = False,
        embed: discord.Embed = MISSING,
        embeds: Sequence[discord.Embed] = MISSING,
        file: discord.File = MISSING,
        files: list[discord.File] = MISSING,
        allowed_mentions: discord.AllowedMentions = MISSING,
        components: list[ActionRow | Button | Selection] = MISSING,
        reference: (
            discord.Message | discord.MessageReference | discord.PartialMessage
        ) = None,
        mention_author: bool = None,
        stickers: list[discord.Sticker | int] = MISSING,
        suppress_embeds: bool = False,
        poll: discord.Poll = MISSING,
        silent: bool = False,
        nonce: str | int = None,
        delete_after: float = None
    ) -> "Message":
        channel = MessageTransferable(state=self._state, channel=self.channel)
        return await channel.send(
            content=content,
            tts=tts,
            embed=embed,
            embeds=embeds,
            file=file,
            files=files,
            allowed_mentions=allowed_mentions,
            components=components,
            reference=reference,
            mention_author=mention_author,
            stickers=stickers,
            suppress_embeds=suppress_embeds,
            poll=poll,
            silent=silent,
            nonce=nonce,
            delete_after=delete_after,
        )

    async def edit(
        self,
        content: str | None = MISSING,
        *,
        embed: discord.Embed = MISSING,
        embeds: list[discord.Embed] = MISSING,
        attachment: discord.Attachment | discord.File = MISSING,
        attachments: Sequence[discord.Attachment | discord.File] = MISSING,
        allowed_mentions: discord.AllowedMentions = MISSING,
        components: list[ActionRow | Button | Selection] = MISSING,
        stickers: list[discord.Sticker] = MISSING,
        delete_after: float = None
    ) -> "Message":
        message = MessageEditable(self.channel, self.id)
        message._message = self
        return await message.edit(
            content=content,
            embed=embed,
            embeds=embeds,
            attachment=attachment,
            attachments=attachments,
            allowed_mentions=allowed_mentions,
            components=components,
            stickers=stickers,
            delete_after=delete_after,
        )

    async def reply(self, content: str | None = None, **kwargs) -> discord.Message:
        """Replies to this message.

        With ``components``, the reply is sent with :meth:`send` and accepts its
        arguments. Otherwise this is :meth:`discord.Message.reply`, which
        accepts ``view``.

        Raises
        ------
        TypeError
            Both ``components`` and ``view`` were passed.
        """
        if "components" not in kwargs:
            return await super().reply(content, **kwargs)
        if kwargs.pop("view", None) is not None:
            raise TypeError("Cannot mix components and view keyword arguments.")
        if content is None:
            content = MISSING
        return await self.send(content, reference=self, **kwargs)


class MessageCommand(Message):
    """The message command represents the context.

    Notes
    -----
    MessageCommand was officially disabled in v0.1.
    There are cases where this is used via an override.
    However, it is usually not available.
    """

    def __init__(
        self,
        *,
        state: ConnectionState,
        channel: discord.TextChannel | discord.DMChannel | discord.GroupChannel,
        data: dict[str, Any]
    ):
        super().__init__(state=state, channel=channel, data=data)
        options = self.content.split()

        if len(options) >= 1:
            self.name = options[0]
        else:
            self.name = None

        if len(options) >= 2:
            self.options = self.content.split()[1:]
        else:
            self.options = []

        self.deferred = False
        self.deferred_task: asyncio.Task | None = None

    @staticmethod
    def _typing_done_callback(fut: asyncio.Future) -> None:
        # just retrieve any exception and call it a day
        try:
            fut.exception()
        except (asyncio.CancelledError, Exception):
            pass

    async def _do_deferred(self) -> None:
        for count in range(0, 300, 10):
            await super().channel.typing()
            if not self.deferred:
                break
            await asyncio.sleep(10)

    async def defer(self, _: bool = None) -> None:
        if self.deferred:
            raise AlreadyDeferred()
        self.deferred = True
        self.deferred_task = self._state.loop.create_task(self._do_deferred())
        self.deferred_task.add_done_callback(self._typing_done_callback)
        return

    async def send(
        self,
        content=None,
        *,
        tts: bool = False,
        embed: discord.Embed = None,
        embeds: list[discord.Embed] = None,
        file: discord.File = None,
        files: list[discord.File] = None,
        allowed_mentions: discord.AllowedMentions = None,
        components: list[ActionRow | Button | Selection] = None,
        reference: (
            discord.Message | discord.MessageReference | discord.PartialMessage
        ) = None,
        mention_author: bool = None,
        stickers: list[discord.Sticker | int] = MISSING,
        suppress_embeds: bool = False,
        poll: discord.Poll = MISSING,
        silent: bool = False,
        nonce: str | int = None,
        delete_after: float = None
    ) -> Message | None:
        self.deferred = False
        if self.deferred_task is not None:
            if not self.deferred_task.cancelled():
                self.deferred_task.cancel()
        # handler_message_parameter only treats MISSING as "not passed".
        embed = MISSING if embed is None else embed
        embeds = MISSING if embeds is None else embeds
        file = MISSING if file is None else file
        files = MISSING if files is None else files
        return await super().send(
            content=content,
            tts=tts,
            embed=embed,
            embeds=embeds,
            file=file,
            files=files,
            allowed_mentions=allowed_mentions,
            components=components,
            reference=reference,
            mention_author=mention_author,
            stickers=stickers,
            suppress_embeds=suppress_embeds,
            poll=poll,
            silent=silent,
            nonce=nonce,
            delete_after=delete_after,
        )


class MessageTransferable:
    """Use :class:`discord.Message` in ``discord-extension-interaction`` to send a message.
    Usage is the same as ``send()`` in :class:`discord.Message`.
    It can use the :class:`Components` in ``discord-extension-interaction``.

    Examples
    ---------
    @client.event
    async def on_message(message):
        state = getattr(client, "_connection")  # For private attributes
        message_send = interaction.MessageTransferable(state, message.channel)
        await message_send.send("Hello World")
    """

    def __init__(self, state: ConnectionState, channel):
        self._state = state
        self.channel = channel

    async def send(
        self,
        content: str | None = MISSING,
        *,
        tts: bool = False,
        embed: discord.Embed = MISSING,
        embeds: Sequence[discord.Embed] = MISSING,
        file: discord.File = MISSING,
        files: list[discord.File] = MISSING,
        allowed_mentions: discord.AllowedMentions = MISSING,
        components: list[ActionRow | Button | Selection] = MISSING,
        reference: (
            discord.Message | discord.MessageReference | discord.PartialMessage
        ) = None,
        mention_author: bool = None,
        stickers: list[discord.Sticker | int] = MISSING,
        suppress_embeds: bool = False,
        poll: discord.Poll = MISSING,
        silent: bool = False,
        nonce: str | int = None,
        delete_after: float = None
    ) -> "Message":
        """Sends a message to the channel.

        The arguments are those of :meth:`discord.abc.Messageable.send`, with
        ``components`` of this package instead of ``view``.

        Raises
        ------
        TypeError
            ``reference`` is not a message or a message reference.
        ValueError
            More than 3 stickers or 10 embeds were passed.
        """
        stickers = _check_stickers(stickers)
        if reference is not None:
            try:
                reference_dict = reference.to_message_reference_dict()
            except AttributeError:
                raise TypeError(
                    "reference parameter must be Message, MessageReference, or PartialMessage"
                ) from None
        else:
            reference_dict = MISSING

        if suppress_embeds or silent:
            flags = discord.MessageFlags(
                suppress_embeds=suppress_embeds, suppress_notifications=silent
            )
        else:
            flags = MISSING

        # With a nonce Discord rejects duplicates, so a retry cannot post twice.
        if nonce is None:
            nonce = secrets.randbits(64)

        with handler_message_parameter(
            content=content,
            tts=tts,
            embed=embed,
            embeds=embeds,
            previous_allowed_mentions=self._state.allowed_mentions,
            file=file,
            files=files,
            allowed_mentions=allowed_mentions,
            flags=flags,
            components=components,
            reference=reference_dict,
            mention_author=mention_author,
            stickers=stickers,
            nonce=nonce,
            poll=poll,
        ) as params:
            resp = await self._state.http.send_message(
                params=params, channel_id=self.channel.id
            )

        ret = Message(state=self._state, channel=self.channel, data=resp)
        if poll is not MISSING and poll is not None:
            poll._update(ret)
        if delete_after is not None:
            await ret.delete(delay=delete_after)
        return ret


class MessageSendable(MessageTransferable):
    """It will be deprecated."""

    pass


class MessageEditable:
    """Use :class:`discord.Message` in ``discord-extension-interaction`` to edit a message.
    Usage is the same as ``edit()`` in :class:`discord.Message`.
    It can use the :class:`Components` in ``discord-extension-interaction``.

    Examples
    ---------
    @client.event
    async def on_message(message):
        state = getattr(client, "_connection")  # For private attributes
        message_send = interaction.MessageEditable(message.channel, message.id)
        await message_send.edit("Hello World")
    """

    def __init__(self, channel, message_id: int):
        self.id = message_id
        self.channel = channel
        self._state = getattr(channel, "_state")
        # Set by Message.edit, as the flags of the message matter for components.
        self._message: Message | None = None

    async def edit(
        self,
        content: str | None = MISSING,
        *,
        embed: discord.Embed = MISSING,
        embeds: list[discord.Embed] = MISSING,
        attachment: discord.Attachment | discord.File = MISSING,
        attachments: Sequence[discord.Attachment | discord.File] = MISSING,
        allowed_mentions: discord.AllowedMentions = MISSING,
        components: list[ActionRow | Button | Selection] = MISSING,
        stickers: list[discord.Sticker] = MISSING,
        delete_after: float = None
    ) -> "Message":
        """Edits the message. Only the passed fields are changed.

        Returns
        -------
        Message
            The edited message.

        Raises
        ------
        ValueError
            More than 3 stickers or 10 embeds were passed.
        """
        stickers = _check_stickers(stickers)
        if attachment is not MISSING:
            if attachment is not MISSING and attachments is not MISSING:
                raise InvalidArgument()
            attachments = [attachment]
        # As in discord.py, the client's default only applies if content changes.
        previous_allowed_mentions = (
            None if content is MISSING else self._state.allowed_mentions
        )
        with handler_message_parameter(
            content=content,
            embed=embed,
            embeds=embeds,
            previous_allowed_mentions=previous_allowed_mentions,
            attachments=attachments,
            allowed_mentions=allowed_mentions,
            components=components,
            stickers=stickers,
            edited_message=self._message,
        ) as params:
            resp = await self._state.http.edit_message(
                channel_id=self.channel.id, message_id=self.id, params=params
            )

        ret = Message(state=self._state, channel=self.channel, data=resp)
        if delete_after is not None:
            await ret.delete(delay=delete_after)
        return ret
