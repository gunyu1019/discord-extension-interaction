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
from collections.abc import Callable, Sequence

import discord
from discord.state import ConnectionState
from discord.utils import MISSING, get_slots

from .components import (
    ActionRow,
    Button,
    Components,
    Selection,
    SelectOption,
    from_payload,
)
from .errors import InvalidArgument, AlreadyDeferred
from .http import handler_message_parameter

__all__ = ["Message", "MessageTransferable", "MessageEditable"]


def _convert_emoji(emoji: discord.PartialEmoji) -> dict[str, Any]:
    # This package keeps emoji in the payload shape, where the id is a string.
    data = {"name": emoji.name or None}
    if emoji.id is not None:
        data["id"] = str(emoji.id)
    if emoji.animated:
        data["animated"] = True
    return data


def _convert_action_row(component: discord.ActionRow) -> ActionRow:
    return ActionRow(components=_convert_components(component.children))


def _convert_button(component: discord.Button) -> Button:
    return Button(
        style=component.style.value,
        label=component.label,
        emoji=None if component.emoji is None else _convert_emoji(component.emoji),
        custom_id=component.custom_id,
        url=component.url,
        disabled=component.disabled,
    )


def _convert_select_option(option: discord.SelectOption) -> SelectOption:
    return SelectOption(
        label=option.label,
        value=option.value,
        description=option.description,
        emoji=None if option.emoji is None else _convert_emoji(option.emoji),
        default=option.default,
    )


def _convert_selection(component: discord.SelectMenu) -> Selection:
    return Selection(
        custom_id=component.custom_id,
        options=[_convert_select_option(x) for x in component.options],
        disabled=component.disabled,
        placeholder=component.placeholder,
        min_values=component.min_values,
        max_values=component.max_values,
    )


# Component types without a converter are dropped, as ``from_payload`` does.
_COMPONENT_CONVERTERS: dict[discord.ComponentType, Callable[[Any], Components]] = {
    discord.ComponentType.action_row: _convert_action_row,
    discord.ComponentType.button: _convert_button,
    discord.ComponentType.string_select: _convert_selection,
}


def _convert_components(components: Sequence[discord.Component]) -> list[Components]:
    return [
        _COMPONENT_CONVERTERS[x.type](x)
        for x in components
        if x.type in _COMPONENT_CONVERTERS
    ]


class Message(discord.Message):
    """Represents a message from Discord for ``discord-extension-interaction``
    This depends on :class:`discord.Message`.

    Attributes
    ----------
    components: list[Component]
        A list of components in the message.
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
        embeds: list[discord.Embed] = MISSING,
        file: discord.File | None = MISSING,
        files: list[discord.File] | None = MISSING,
        allowed_mentions: discord.AllowedMentions = MISSING,
        components: list[ActionRow, Button, Selection] | None = MISSING,
        reference: (
            discord.Message | discord.MessageReference | discord.PartialMessage
        ) = None,
        mention_author: bool = None,
        stickers: list[discord.Sticker, int] | None = MISSING,
        suppress_embeds: bool = False,
        poll: discord.Poll = MISSING,
        silent: bool = False,
        nonce: str | int = None,
        delete_after: float = None
    ):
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
        reference: Message | discord.MessageReference | discord.PartialMessage = None,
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
        message_send = interaction.MessageSendable(state, message.channel)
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
        reference: Message | discord.MessageReference | discord.PartialMessage = None,
        mention_author: bool = None,
        stickers: list[discord.Sticker | int] = MISSING,
        suppress_embeds: bool = False,
        poll: discord.Poll = MISSING,
        silent: bool = False,
        nonce: str | int = None,
        delete_after: float = None
    ):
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
        ) as params:
            resp = await self._state.http.edit_message(
                channel_id=self.channel.id, message_id=self.id, params=params
            )

        ret = Message(state=self._state, channel=self.channel, data=resp)
        if delete_after is not None:
            await ret.delete(delay=delete_after)
        return ret
