"""Sending, editing and replying through this package's ``Message``."""

import asyncio
import datetime
import io
import json

import discord
import pytest

import discord.ext.interaction as interaction
from discord.ext.interaction.message import Message, MessageCommand
from tests.helpers import DM_CHANNEL_ID, MESSAGE_ID, make_message, run, settle

MESSAGES = f"/channels/{DM_CHANNEL_ID}/messages"
ONE = f"{MESSAGES}/{MESSAGE_ID}"


def record(client, fail_delete: bool = False, **response) -> list:
    calls = []

    async def request(route, **kwargs):
        calls.append((route.method, route.url.removeprefix(route.BASE), kwargs))
        if route.method == "DELETE":
            if fail_delete:
                raise discord.HTTPException(FakeResponse(), "gone")
            return None
        return make_message(**response)

    client.http.request = request
    return calls


class FakeResponse:
    status = 404
    reason = "Not Found"


def message(client, cls=Message):
    state = client._connection
    channel = discord.PartialMessageable(state=state, id=DM_CHANNEL_ID)
    return cls(state=state, channel=channel, data=make_message())


def button():
    return interaction.ActionRow(
        [interaction.Button(style=1, label="a", custom_id="a")]
    )


def poll():
    value = discord.Poll("question", datetime.timedelta(hours=1))
    value.add_answer(text="answer")
    return value


def transferable(client):
    target = message(client)
    return interaction.MessageTransferable(client._connection, target.channel)


@pytest.fixture(params=["transferable", "message", "command"])
def sender(client, request):
    if request.param == "transferable":
        return transferable(client)
    return message(client, Message if request.param == "message" else MessageCommand)


def test_send_defaults_add_only_a_nonce(client, sender):
    calls = record(client)

    result = run(client, sender.send("hi"))

    method, url, kwargs = calls[0]
    body = dict(kwargs["json"])
    nonce = body.pop("nonce")
    assert (method, url) == ("POST", MESSAGES)
    assert int(nonce) >= 0 and body.pop("enforce_nonce") is True
    if type(sender) is MessageCommand:
        # Its ``components`` defaults to None, which is sent as an empty list.
        assert body.pop("components") == []
    assert body == {"tts": False, "content": "hi"}
    assert type(result) is Message


def test_generated_nonces_differ(client):
    calls = record(client)
    target = transferable(client)

    async def twice():
        await target.send("a")
        await target.send("a")

    run(client, twice())

    assert calls[0][2]["json"]["nonce"] != calls[1][2]["json"]["nonce"]


def test_existing_arguments(client, sender):
    calls = record(client)
    embed = discord.Embed(title="t")

    run(
        client,
        sender.send(
            "hi",
            tts=True,
            embed=embed,
            allowed_mentions=discord.AllowedMentions.none(),
            components=[button()],
            reference=message(client),
            mention_author=False,
            stickers=[5],
            suppress_embeds=True,
            nonce=7,
        ),
    )

    assert calls[0][2]["json"] == {
        "tts": True,
        "content": "hi",
        "embeds": [embed.to_dict()],
        "components": [button().to_all_dict()],
        "message_reference": {"message_id": MESSAGE_ID, "channel_id": DM_CHANNEL_ID},
        "sticker_ids": [5],
        "flags": 1 << 2,
        "allowed_mentions": {"parse": [], "replied_user": False},
        "nonce": "7",
        "enforce_nonce": True,
    }


@pytest.mark.parametrize(
    "kwargs, flags",
    [({"silent": True}, 1 << 12), ({"silent": True, "suppress_embeds": True}, 4100)],
)
def test_silent(client, sender, kwargs, flags):
    calls = record(client)

    run(client, sender.send("hi", **kwargs))

    assert calls[0][2]["json"]["flags"] == flags


def test_send_poll(client, sender):
    value = poll()
    calls = record(client, poll=value._to_dict())

    result = run(client, sender.send(poll=value))

    assert calls[0][2]["json"]["poll"] == poll()._to_dict()
    assert value.message is result


@pytest.mark.parametrize("key", ["file", "files"])
def test_send_files(client, sender, key):
    calls = record(client)
    file = discord.File(io.BytesIO(b"data"), filename="a.txt")

    run(
        client, sender.send("hi", nonce="n", **{key: file if key == "file" else [file]})
    )

    kwargs = calls[0][2]
    payload = json.loads(kwargs["form"][0]["value"])
    assert payload["content"] == "hi" and payload["nonce"] == "n"
    assert payload["attachments"] == [{"id": 0, "filename": "a.txt"}]
    assert kwargs["form"][1]["name"] == "files[0]"
    assert list(kwargs["files"]) == [file]


@pytest.mark.parametrize("fail", [False, True])
@pytest.mark.parametrize("action", ["send", "edit"])
def test_delete_after(client, action, fail):
    calls = record(client, fail_delete=fail)
    target = message(client)
    errors = []

    async def scenario():
        asyncio.get_running_loop().set_exception_handler(
            lambda loop, context: errors.append(context)
        )
        result = await getattr(target, action)("hi", delete_after=0.01)
        assert len(calls) == 1
        await settle()
        return result

    result = run(client, scenario())

    assert type(result) is Message
    assert calls[1][:2] == ("DELETE", ONE)
    assert errors == []


@pytest.mark.parametrize("editable", [False, True])
def test_edit_returns_message(client, editable):
    calls = record(client, content="new")
    target = message(client)
    if editable:
        target = interaction.MessageEditable(target.channel, target.id)

    result = run(client, target.edit("new", components=[button()]))

    method, url, kwargs = calls[0]
    assert (method, url) == ("PATCH", ONE)
    assert kwargs["json"]["content"] == "new"
    assert kwargs["json"]["components"] == [button().to_all_dict()]
    assert type(result) is Message and result.content == "new"


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        ({"content": "new"}, {"parse": []}),
        ({"embed": None}, None),
        ({"allowed_mentions": discord.AllowedMentions.none()}, {"parse": []}),
    ],
)
def test_edit_allowed_mentions(client, kwargs, expected):
    client._connection.allowed_mentions = discord.AllowedMentions.none()
    calls = record(client)

    run(client, message(client).edit(**kwargs))

    assert calls[0][2]["json"].get("allowed_mentions") == expected


def test_edit_attachment(client):
    calls = record(client)
    file = discord.File(io.BytesIO(b"data"), filename="a.txt")

    run(client, message(client).edit(attachment=file))

    payload = json.loads(calls[0][2]["form"][0]["value"])
    assert payload["attachments"] == [{"id": 0, "filename": "a.txt"}]


@pytest.mark.parametrize("cls", [Message, MessageCommand])
def test_reply_with_components(client, cls):
    calls = record(client)

    result = run(client, message(client, cls).reply("hi", components=[button()]))

    body = calls[0][2]["json"]
    assert body["components"] == [button().to_all_dict()]
    assert body["message_reference"]["message_id"] == MESSAGE_ID
    assert type(result) is Message


def test_reply_with_view(client):
    calls = record(client)

    async def scenario():
        view = discord.ui.View(timeout=None)
        view.add_item(discord.ui.Button(label="v", custom_id="v"))
        await message(client).reply("hi", view=view)

    run(client, scenario())

    body = calls[0][2]["json"]
    assert body["components"][0]["components"][0]["custom_id"] == "v"
    assert body["message_reference"]["message_id"] == MESSAGE_ID


def test_reply_with_components_and_view(client):
    async def scenario():
        await message(client).reply(
            components=[button()], view=discord.ui.View(timeout=None)
        )

    with pytest.raises(TypeError):
        run(client, scenario())
