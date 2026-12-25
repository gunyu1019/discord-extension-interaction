import asyncio
import datetime
import io
import json
import types

import discord
import pytest

from discord.ext.interaction.http import (
    InteractionData,
    InteractionHTTPClient,
    handler_message_parameter,
)

BASE = "https://discord.com/api/v10"

FIRST = InteractionData(id=11, application_id="1", token="first-token")
SECOND = InteractionData(id=22, application_id="1", token="second-token")

PAYLOAD = {"content": "hello"}
FORM = [{"name": "payload_json", "value": "{}"}]
FILES = [object()]

# (method, arguments besides data, HTTP method, path, request keyword arguments)
CASES = [
    (
        "post_initial_response",
        {"payload": PAYLOAD},
        "POST",
        "/interactions/{id}/{token}/callback",
        {"json": PAYLOAD},
    ),
    (
        "post_initial_response",
        {"payload": PAYLOAD, "with_response": True},
        "POST",
        "/interactions/{id}/{token}/callback",
        {"json": PAYLOAD, "params": {"with_response": "1"}},
    ),
    (
        "post_initial_response",
        {"form": FORM, "files": FILES, "with_response": True},
        "POST",
        "/interactions/{id}/{token}/callback",
        {"form": FORM, "files": FILES, "params": {"with_response": "1"}},
    ),
    (
        "get_initial_response",
        {},
        "GET",
        "/webhooks/1/{token}/messages/@original",
        {},
    ),
    (
        "edit_initial_response",
        {"payload": PAYLOAD},
        "PATCH",
        "/webhooks/1/{token}/messages/%40original",
        {"json": PAYLOAD},
    ),
    (
        "edit_initial_response",
        {"form": FORM, "files": FILES},
        "PATCH",
        "/webhooks/1/{token}/messages/%40original",
        {"form": FORM, "files": FILES},
    ),
    (
        "delete_initial_response",
        {},
        "DELETE",
        "/webhooks/1/{token}/messages/%40original",
        {},
    ),
    (
        "post_followup",
        {"payload": PAYLOAD},
        "POST",
        "/webhooks/1/{token}",
        {"json": PAYLOAD},
    ),
    (
        "post_followup",
        {"form": FORM, "files": FILES},
        "POST",
        "/webhooks/1/{token}",
        {"form": FORM, "files": FILES},
    ),
    (
        "edit_followup",
        {"message_id": 5, "payload": PAYLOAD},
        "PATCH",
        "/webhooks/1/{token}/messages/5",
        {"json": PAYLOAD},
    ),
    (
        "edit_followup",
        {"message_id": 5, "form": FORM, "files": FILES},
        "PATCH",
        "/webhooks/1/{token}/messages/5",
        {"form": FORM, "files": FILES},
    ),
    (
        "delete_followup",
        {"message_id": 5},
        "DELETE",
        "/webhooks/1/{token}/messages/5",
        {},
    ),
]


@pytest.mark.parametrize("name, arguments, method, path, expected", CASES)
def test_request(client, name, arguments, method, path, expected):
    calls = []

    async def request(route, **kwargs):
        calls.append((route, kwargs))
        return {}

    client.http.request = request
    http = InteractionHTTPClient(client.http)

    async def call():
        for data in (FIRST, SECOND):
            await getattr(http, name)(data=data, **arguments)

    asyncio.run(call())

    for data, (route, kwargs) in zip((FIRST, SECOND), calls, strict=True):
        assert route.method == method
        assert route.url == BASE + path.format(id=data.id, token=data.token)
        assert kwargs.keys() == expected.keys()
        for key, value in expected.items():
            if key == "params":
                assert kwargs[key] == value
            else:
                assert kwargs[key] is value
    assert PAYLOAD == {"content": "hello"}
    assert calls[0][0].major_parameters != calls[1][0].major_parameters


def make_attachment() -> discord.Attachment:
    return discord.Attachment(
        state=types.SimpleNamespace(http=None),
        data={
            "id": "900",
            "filename": "old.png",
            "size": 3,
            "url": "https://cdn.example/old.png",
            "proxy_url": "https://proxy.example/old.png",
        },
    )


def make_file(name: str = "new.txt") -> discord.File:
    return discord.File(io.BytesIO(b"new"), filename=name)


def make_poll() -> discord.Poll:
    poll = discord.Poll(question="Which?", duration=datetime.timedelta(hours=2))
    poll.add_answer(text="This")
    return poll


def test_poll():
    poll = make_poll()
    assert handler_message_parameter(poll=poll).payload["poll"] == poll._to_dict()
    assert "poll" not in handler_message_parameter(poll=None).payload
    assert "poll" not in handler_message_parameter().payload


def test_poll_with_files_is_in_payload_json():
    poll = make_poll()
    with handler_message_parameter(poll=poll, file=make_file()) as params:
        assert params.payload is None
        assert params.multipart[0]["name"] == "payload_json"
        assert json.loads(params.multipart[0]["value"])["poll"] == poll._to_dict()


def test_nonce():
    payload = handler_message_parameter(nonce=123).payload
    assert payload["nonce"] == "123"
    assert payload["enforce_nonce"] is True

    payload = handler_message_parameter().payload
    assert "nonce" not in payload
    assert "enforce_nonce" not in payload


def test_keeping_attachments_while_adding_files():
    kept = make_attachment()
    first, second = make_file("first.txt"), make_file("second.txt")

    with handler_message_parameter(attachments=[first, kept, second]) as params:
        assert params.files == [first, second]
        payload = json.loads(params.multipart[0]["value"])
        assert payload["attachments"] == [
            first.to_dict(0),
            kept.to_dict(),
            second.to_dict(1),
        ]
        assert [(p["name"], p["filename"]) for p in params.multipart[1:]] == [
            ("files[0]", "first.txt"),
            ("files[1]", "second.txt"),
        ]


def test_keeping_attachments_only():
    kept = make_attachment()
    params = handler_message_parameter(attachments=[kept])
    assert params.payload["attachments"] == [kept.to_dict()]
    assert not params.multipart


@pytest.mark.parametrize(
    "cls", [discord.StickerItem, discord.GuildSticker, discord.StandardSticker]
)
def test_sticker_objects_and_ids(cls):
    sticker = cls.__new__(cls)
    sticker.id = 700
    payload = handler_message_parameter(stickers=[sticker, 701]).payload
    assert payload["sticker_ids"] == [700, 701]


def test_no_stickers():
    assert handler_message_parameter(stickers=None).payload["sticker_ids"] == []


def test_only_what_was_passed_is_included():
    assert handler_message_parameter().payload == {}
    assert handler_message_parameter(tts=False).payload == {"tts": False}
    assert handler_message_parameter(embeds=None).payload == {"embeds": []}


def test_response_type_wraps_the_message():
    response_type = discord.InteractionResponseType.message_update

    params = handler_message_parameter("content", response_type=response_type)
    assert params.payload == {"type": 7, "data": {"content": "content"}}

    file = make_file()
    params = handler_message_parameter(
        "content", file=file, response_type=response_type
    )
    assert params.payload is None
    assert json.loads(params.multipart[0]["value"]) == {
        "type": 7,
        "data": {"content": "content", "attachments": [file.to_dict(0)]},
    }
    assert [part["name"] for part in params.multipart] == ["payload_json", "files[0]"]
