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

import discord
from discord.http import Route
from discord.utils import MISSING
from typing import Any, NamedTuple
from collections.abc import Sequence


from ._component_validation import Target, validate_components
from .interactive_component import Button, Selection
from .layout_component import ActionRow, message_components_to_payload
from .utils import to_json

__all__ = []


class MultipartParameters(NamedTuple):
    payload: dict[str, Any] | None
    multipart: list[dict[str, Any]] | None
    files: Sequence[discord.File] | None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        if self.files:
            for file in self.files:
                file.close()


def _validate(
    components: list[Any],
    *,
    edited_message: discord.Message | None,
    is_v2: bool,
    flags: discord.MessageFlags,
    fields: dict[str, Any],
    attachments: Sequence[discord.Attachment | discord.File],
) -> bool:
    """Validate a message, and return whether to set the ``IS_COMPONENTS_V2`` flag."""
    is_edit = edited_message is not MISSING
    is_v2 = is_v2 or (flags is not MISSING and flags.components_v2)
    # A message without the flag may have been converted since it was received, but
    # the flag can not be removed.
    if is_edit and edited_message is not None and edited_message.flags.components_v2:
        is_v2 = True

    if attachments is not MISSING:
        names = [getattr(x, "filename", None) for x in attachments or ()]
        if None in names:
            names = None
    else:
        # An edit without attachments keeps those of the message.
        names = None if is_edit else []

    needs_flag = validate_components(
        [] if components is MISSING else components,
        Target.edit if is_edit else Target.message,
        is_v2=is_v2,
        fields={k: v for k, v in fields.items() if v is not MISSING},
        attachments=names,
    )
    return needs_flag and components is not MISSING


def handler_message_parameter(
    content: str | None = MISSING,
    *,
    tts: bool = MISSING,
    embed: discord.Embed = MISSING,
    embeds: Sequence[discord.Embed] | None = MISSING,
    nonce: int | str | None = None,
    flags: discord.MessageFlags = MISSING,
    file: discord.File = MISSING,
    files: Sequence[discord.File] = MISSING,
    allowed_mentions: discord.AllowedMentions = MISSING,
    attachments: Sequence[discord.Attachment | discord.File] = MISSING,
    components: list[ActionRow | Button | Selection] = MISSING,
    reference: discord.MessageReference | discord.PartialMessage = MISSING,
    previous_allowed_mentions: discord.AllowedMentions | None = None,
    mention_author: bool = None,
    stickers: list[discord.Sticker | discord.StickerItem | int] = MISSING,
    poll: discord.Poll = MISSING,
    response_type: discord.InteractionResponseType = MISSING,
    edited_message: discord.Message | None = MISSING,
    is_v2: bool = False,
) -> MultipartParameters:
    """Build the body of a request that sends or edits a message.

    Only what was passed is included, except for the default allowed mentions and the
    ``IS_COMPONENTS_V2`` flag, which is added if the components need it.

    Parameters
    ----------
    edited_message: discord.Message | None
        The message that is edited, or ``None`` if only its ID is known. By default
        the body is for a new message.
    is_v2: bool
        Whether the edited message is known to use Components V2, although
        ``edited_message`` does not say so.
    response_type: discord.InteractionResponseType
        Makes the body an initial interaction response of this type, with the
        message as its data. By default the body is the message itself.

    Raises
    ------
    ComponentError
        Discord would reject the components, or a field can not be used with them.
        Nothing has been opened, closed or changed yet.
    """
    if files is not MISSING and file is not MISSING:
        raise TypeError("Cannot mix file and files keyword arguments.")
    if embeds is not MISSING and embed is not MISSING:
        raise TypeError("Cannot mix embed and embeds keyword arguments.")

    if file is not MISSING:
        files = [file]

    if components is not MISSING:
        components = [] if components is None else list(components)
    needs_v2_flag = _validate(
        components,
        edited_message=edited_message,
        is_v2=is_v2,
        flags=flags,
        fields={
            "content": content,
            "embed": embed,
            "embeds": embeds,
            "poll": poll,
            "stickers": stickers,
        },
        attachments=files if attachments is MISSING else attachments,
    )
    if needs_v2_flag:
        value = discord.MessageFlags.components_v2.flag
        # A new object: the flags of the caller are not changed.
        flags = discord.MessageFlags._from_value(
            value if flags is MISSING else flags.value | value
        )
        if edited_message is MISSING:
            # A new message has nothing to clear, and may not have the fields at all.
            content = embed = embeds = poll = stickers = MISSING

    payload = {}
    if tts is not MISSING:
        payload["tts"] = tts

    if embeds is not MISSING:
        if embeds is None:
            embeds = []
        if len(embeds) > 10:
            raise ValueError("embeds has a maximum of 10 elements.")
        payload["embeds"] = [e.to_dict() for e in embeds]

    if embed is not MISSING:
        if embed is None:
            payload["embeds"] = []
        else:
            payload["embeds"] = [embed.to_dict()]

    if content is not MISSING:
        if content is not None:
            payload["content"] = str(content)
        else:
            payload["content"] = None

    if components is not MISSING:
        payload["components"] = message_components_to_payload(components)

    if nonce is not None:
        payload["nonce"] = str(nonce)
        payload["enforce_nonce"] = True

    if reference is not MISSING:
        payload["message_reference"] = reference

    if stickers is not MISSING:
        if stickers is not None:
            payload["sticker_ids"] = [
                getattr(sticker, "id", sticker) for sticker in stickers
            ]
        else:
            payload["sticker_ids"] = []

    if flags is not MISSING:
        payload["flags"] = flags.value

    if allowed_mentions:
        if previous_allowed_mentions is not None:
            payload["allowed_mentions"] = previous_allowed_mentions.merge(
                allowed_mentions
            ).to_dict()
        else:
            payload["allowed_mentions"] = allowed_mentions.to_dict()
    elif previous_allowed_mentions is not None:
        payload["allowed_mentions"] = previous_allowed_mentions.to_dict()

    if mention_author is not None:
        if "allowed_mentions" not in payload:
            payload["allowed_mentions"] = discord.AllowedMentions().to_dict()
        payload["allowed_mentions"]["replied_user"] = mention_author

    if attachments is MISSING:
        attachments = files
    else:
        files = [a for a in attachments if isinstance(a, discord.File)]

    if attachments is not MISSING:
        file_index = 0
        attachments_payload = []
        for attachment in attachments:
            if isinstance(attachment, discord.File):
                attachments_payload.append(attachment.to_dict(file_index))
                file_index += 1
            else:
                attachments_payload.append(attachment.to_dict())

        payload["attachments"] = attachments_payload

    if poll is not MISSING and poll is not None:
        payload["poll"] = poll._to_dict()

    if response_type is not MISSING:
        payload = {"type": response_type.value, "data": payload}

    multipart = []
    if files:
        multipart.append({"name": "payload_json", "value": to_json(payload)})
        payload = None
        for index, file in enumerate(files):
            multipart.append(
                {
                    "name": f"files[{index}]",
                    "value": file.fp,
                    "filename": file.filename,
                    "content_type": "application/octet-stream",
                }
            )

    return MultipartParameters(payload=payload, multipart=multipart, files=files)


class InteractionData(NamedTuple):
    id: int
    application_id: str
    token: str


class InteractionHTTPClient:
    def __init__(self, http: discord.http.HTTPClient):
        self.http = http

    async def _request(
        self,
        route: Route,
        payload: dict[str, Any] | None,
        form: list[dict[str, Any]] | None,
        files: Sequence[discord.File] | None,
        **kwargs: Any,
    ):
        if form:
            return await self.http.request(route, form=form, files=files, **kwargs)
        return await self.http.request(route, json=payload, **kwargs)

    # Interaction Response
    async def post_initial_response(
        self,
        data: InteractionData,
        payload: dict[str, Any] = None,
        form: list[dict[str, Any]] = None,
        files: Sequence[discord.File] | None = MISSING,
        *,
        with_response: bool = False,
    ):
        """Send the initial response of an interaction.

        Parameters
        ----------
        data: InteractionData
            The interaction to respond to.
        payload: dict[str, Any]
            The interaction response payload, sent unchanged.
        form: list[dict[str, Any]]
            The multipart form to send instead of ``payload`` when there are files.
            Its ``payload_json`` is the interaction response payload.
        files: Sequence[discord.File]
            The files in ``form``.
        with_response: bool
            If true, Discord returns the interaction callback response.
        """
        # discord.py buckets rate limits only by these exact parameter names.
        r = Route(
            "POST",
            "/interactions/{webhook_id}/{webhook_token}/callback",
            webhook_id=data.id,
            webhook_token=data.token,
        )
        kwargs = {"params": {"with_response": "1"}} if with_response else {}
        return await self._request(r, payload, form, files, **kwargs)

    async def get_initial_response(self, data: InteractionData):
        r = Route(
            "GET",
            "/webhooks/{webhook_id}/{webhook_token}/messages/@original",
            webhook_id=data.application_id,
            webhook_token=data.token,
        )
        return await self.http.request(r)

    async def edit_initial_response(
        self,
        data: InteractionData,
        payload: dict[str, Any] = None,
        form: list[dict[str, Any]] = None,
        files: Sequence[discord.File] | None = MISSING,
    ):
        return await self.edit_followup(
            message_id="@original", payload=payload, form=form, files=files, data=data
        )

    async def delete_initial_response(self, data: InteractionData):
        await self.delete_followup(message_id="@original", data=data)

    # Interaction Response (Followup)
    async def post_followup(
        self,
        data: InteractionData,
        payload: dict[str, Any] = None,
        form: list[dict[str, Any]] = None,
        files: Sequence[discord.File] | None = MISSING,
    ):
        r = Route(
            "POST",
            "/webhooks/{webhook_id}/{webhook_token}",
            webhook_id=data.application_id,
            webhook_token=data.token,
        )
        return await self._request(r, payload, form, files)

    async def get_followup(self, data: InteractionData, message_id):
        r = Route(
            "GET",
            "/webhooks/{webhook_id}/{webhook_token}/messages/{message_id}",
            webhook_id=data.application_id,
            webhook_token=data.token,
            message_id=message_id,
        )
        return await self.http.request(r)

    async def edit_followup(
        self,
        data: InteractionData,
        message_id,
        payload: dict[str, Any] = None,
        form: list[dict[str, Any]] = None,
        files: Sequence[discord.File] | None = MISSING,
    ):
        r = Route(
            "PATCH",
            "/webhooks/{webhook_id}/{webhook_token}/messages/{message_id}",
            webhook_id=data.application_id,
            webhook_token=data.token,
            message_id=message_id,
        )
        return await self._request(r, payload, form, files)

    async def delete_followup(self, data: InteractionData, message_id):
        r = Route(
            "DELETE",
            "/webhooks/{webhook_id}/{webhook_token}/messages/{message_id}",
            webhook_id=data.application_id,
            webhook_token=data.token,
            message_id=message_id,
        )
        await self.http.request(r)
