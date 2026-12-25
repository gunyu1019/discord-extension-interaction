"""The requests and state of the responding methods of the contexts."""

import asyncio
import datetime
import io
import json
import types

import discord
import pytest
from discord.webhook.async_ import AsyncWebhookAdapter

import discord.ext.interaction as interaction
from discord.ext.interaction.errors import AlreadyDeferred
from tests.helpers import (
    APPLICATION_ID,
    CHANNEL_ID,
    GUILD_ID,
    INTERACTION_ID,
    TIMESTAMP,
    USER_ID,
    add_guild,
    make_bot_user,
    make_guild,
    make_interaction,
    make_message,
    run,
    settle,
)

Type = discord.InteractionType
ResponseType = discord.InteractionResponseType

BASE = "https://discord.com/api/v10"
TOKEN = "interaction-token"
CALLBACK = f"/interactions/{INTERACTION_ID}/{TOKEN}/callback"
FOLLOWUP = f"/webhooks/{APPLICATION_ID}/{TOKEN}"
ORIGINAL = f"{FOLLOWUP}/messages/%40original"

THREAD_ID = 200000000000000009
ORIGINAL_ID = 300000000000000010
FOLLOWUP_ID = 300000000000000011

PLACES = ["dm", "cached guild", "uncached guild", "thread", "uncached thread"]
PATHS = ["initial", "deferred", "followup"]


def make_thread():
    return {
        "id": str(THREAD_ID),
        "type": 11,
        "guild_id": str(GUILD_ID),
        "parent_id": str(CHANNEL_ID),
        "owner_id": str(USER_ID),
        "name": "thread",
        "member_count": 1,
        "message_count": 1,
        "rate_limit_per_user": 0,
        "last_message_id": None,
        "permissions": "0",
        "thread_metadata": {
            "archived": False,
            "auto_archive_duration": 60,
            "archive_timestamp": TIMESTAMP,
            "locked": False,
        },
    }


def http_error(cls=discord.HTTPException, status=400):
    response = types.SimpleNamespace(status=status, reason="error")
    return cls(response, {"code": 0, "message": "error"})


class Recorder:
    """Stands in for ``client.http.request`` and answers like Discord."""

    def __init__(self, channel_id):
        self.channel_id = channel_id
        self.calls = []
        # HTTP method -> exception to raise for it.
        self.errors = {}

    def message(self, message_id):
        # Webhook responses carry neither guild_id nor member.
        return make_message(
            id=str(message_id),
            channel_id=str(self.channel_id),
            author=make_bot_user(),
            application_id=str(APPLICATION_ID),
        )

    async def __call__(self, route, **kwargs):
        method, path = route.method, route.url.removeprefix(BASE)
        index = len(self.calls)
        self.calls.append((method, path, kwargs))
        if method in self.errors:
            raise self.errors[method]
        # Lets other tasks run, as a real request does.
        await asyncio.sleep(0)
        if path == CALLBACK:
            if "params" not in kwargs:
                return None
            response_type = self.payload(index)["type"]
            return {
                "interaction": {"id": str(INTERACTION_ID), "type": 2},
                "resource": {
                    "type": response_type,
                    "message": self.message(ORIGINAL_ID),
                },
            }
        if method == "DELETE":
            return None
        if method == "POST":
            return self.message(FOLLOWUP_ID)
        message_id = path.rsplit("/", 1)[1]
        return self.message(ORIGINAL_ID if message_id == "%40original" else message_id)

    @property
    def requests(self):
        return [(method, path) for method, path, _ in self.calls]

    def payload(self, index=-1):
        """The JSON sent by a call, whether or not it was multipart."""
        kwargs = self.calls[index][2]
        if "json" in kwargs:
            return kwargs["json"]
        assert kwargs["form"][0]["name"] == "payload_json"
        return json.loads(kwargs["form"][0]["value"])


def make_context(client, cls=interaction.ApplicationContext, place="dm"):
    """A context built from an interaction payload, and the recorder of its requests."""
    guild = channel = None
    if place != "dm":
        guild = make_guild()
        if "thread" in place:
            channel = make_thread()
            if place == "thread":
                guild["threads"] = [channel]
        if place in ("cached guild", "thread", "uncached thread"):
            add_guild(client, guild)

    extra = {}
    if issubclass(cls, interaction.ComponentsContext):
        interaction_type = Type.component
        data = {"custom_id": "button", "component_type": 2}
        extra["message"] = make_message(guild)
    elif issubclass(cls, interaction.AutocompleteContext):
        interaction_type = Type.autocomplete
        data = {"id": "1", "name": "cmd", "type": 1, "options": []}
    else:
        interaction_type = Type.application_command
        data = {"id": "1", "name": "cmd", "type": 1, "options": []}

    payload = make_interaction(
        interaction_type, data, guild=guild, channel=channel, **extra
    )
    ctx = cls(discord.Interaction(data=payload, state=client._connection), client)
    recorder = Recorder(ctx.channel_id)
    client.http.request = recorder
    return ctx, recorder


def make_components_context(client, place="dm"):
    return make_context(client, interaction.ComponentsContext, place)


def make_file():
    return discord.File(io.BytesIO(b"new"), filename="new.txt")


def make_poll():
    poll = discord.Poll(question="Which?", duration=datetime.timedelta(hours=2))
    poll.add_answer(text="This")
    return poll


def state(ctx):
    response = ctx.interaction.response
    assert response.is_done() == (response.type is not None)
    return ctx.deferred, ctx.responded, response.type


UNANSWERED = (False, False, None)


def assert_message(ctx, message, message_id):
    assert isinstance(message, interaction.Message)
    assert message.id == message_id
    assert message.channel is ctx.channel


async def prepare(ctx, path, hidden=False):
    """Bring a context to the state in which ``send`` takes ``path``."""
    if path == "deferred":
        await ctx.defer(hidden=hidden)
    elif path == "followup":
        await ctx.send("first")


# send
@pytest.mark.parametrize("place", PLACES)
def test_send_initial(client, place):
    ctx, recorder = make_context(client, place=place)

    message = run(client, ctx.send("content"))

    assert recorder.requests == [("POST", CALLBACK)]
    assert recorder.calls[0][2]["params"] == {"with_response": "1"}
    assert recorder.payload()["type"] == 4
    assert recorder.payload()["data"] == {
        "tts": False,
        "content": "content",
    }
    assert_message(ctx, message, ORIGINAL_ID)
    assert state(ctx) == (False, True, ResponseType.channel_message)


@pytest.mark.parametrize("place", PLACES)
@pytest.mark.parametrize("hidden", [False, True])
def test_send_after_defer(client, place, hidden):
    ctx, recorder = make_context(client, place=place)

    async def main():
        await ctx.defer(hidden=hidden)
        assert state(ctx) == (True, False, ResponseType.deferred_channel_message)
        return await ctx.send("content")

    message = run(client, main())

    assert recorder.requests == [("POST", CALLBACK), ("PATCH", ORIGINAL)]
    expected = {"type": 5, "data": {"flags": 64}} if hidden else {"type": 5}
    assert recorder.payload(0) == expected
    assert recorder.payload() == {"tts": False, "content": "content"}
    assert_message(ctx, message, ORIGINAL_ID)
    assert state(ctx) == (False, True, ResponseType.deferred_channel_message)


@pytest.mark.parametrize("place", PLACES)
def test_send_followup(client, place):
    ctx, recorder = make_context(client, place=place)

    async def main():
        await ctx.send("first")
        return await ctx.send("second", hidden=True)

    message = run(client, main())

    assert recorder.requests == [("POST", CALLBACK), ("POST", FOLLOWUP)]
    assert recorder.payload() == {
        "tts": False,
        "content": "second",
        "flags": 64,
    }
    assert_message(ctx, message, FOLLOWUP_ID)
    assert state(ctx) == (False, True, ResponseType.channel_message)


def test_send_hidden(client):
    ctx, recorder = make_context(client)

    run(client, ctx.send("content", hidden=True))

    assert recorder.payload()["data"]["flags"] == 64


@pytest.mark.parametrize("path", PATHS)
def test_b04_send_with_files(client, path):
    ctx, recorder = make_context(client)

    async def main():
        await prepare(ctx, path, hidden=True)
        del recorder.calls[:]
        return await ctx.send(
            "content",
            file=make_file(),
            hidden=True,
            silent=True,
            poll=make_poll(),
        )

    message = run(client, main())

    expected = {
        "initial": ("POST", CALLBACK),
        "deferred": ("PATCH", ORIGINAL),
        "followup": ("POST", FOLLOWUP),
    }[path]
    assert recorder.requests == [expected]
    payload = recorder.payload()
    if path == "initial":
        assert recorder.calls[0][2]["params"] == {"with_response": "1"}
        assert payload.keys() == {"type", "data"}
        assert payload["type"] == 4
        payload = payload["data"]
        assert state(ctx)[2] is ResponseType.channel_message
    assert payload["content"] == "content"
    assert payload["attachments"] == [{"id": 0, "filename": "new.txt"}]
    assert payload["poll"] == make_poll()._to_dict()
    assert payload["flags"] == 64 | 4096
    form = recorder.calls[-1][2]["form"]
    assert [(x["name"], x["filename"]) for x in form[1:]] == [("files[0]", "new.txt")]
    assert_message(ctx, message, FOLLOWUP_ID if path == "followup" else ORIGINAL_ID)
    assert ctx.responded and not ctx.deferred


def track_closing(file):
    """The files whose ``close()`` was called."""
    closed = []
    close = file.fp.close
    file._closer = lambda: closed.append(file) or close()
    file._owner = True
    return closed


FILE_CALLS = {
    "send": lambda ctx, file: ctx.send(file=file),
    "update": lambda ctx, file: ctx.update(file=file),
    "edit": lambda ctx, file: ctx.edit(attachments=[file]),
}


@pytest.mark.parametrize("fails", [False, True])
@pytest.mark.parametrize(
    "name, first",
    [
        ("send", None),
        ("send", "defer"),
        ("send", "send"),
        ("update", None),
        ("update", "defer_update"),
        ("update", "send"),
        ("edit", "send"),
    ],
)
def test_b04_files_are_closed(client, name, first, fails):
    ctx, recorder = make_components_context(client)
    file = make_file()
    closed = track_closing(file)

    async def main():
        if first is not None:
            await getattr(ctx, first)()
        if fails:
            recorder.errors.update(POST=http_error(), PATCH=http_error())
        assert closed == []
        if fails:
            with pytest.raises(discord.HTTPException):
                await FILE_CALLS[name](ctx, file)
        else:
            await FILE_CALLS[name](ctx, file)

    run(client, main())

    assert closed == [file]


# The visibility of a deferred response can not change any more.
def test_b02_hidden_send_after_public_defer(client):
    ctx, recorder = make_context(client)

    async def main():
        await ctx.defer()
        with pytest.raises(RuntimeError, match="hidden"):
            await ctx.send("secret", hidden=True)
        assert len(recorder.calls) == 1
        assert state(ctx) == (True, False, ResponseType.deferred_channel_message)
        await ctx.send("public")
        await ctx.send("secret", hidden=True)

    run(client, main())

    assert recorder.requests == [
        ("POST", CALLBACK),
        ("PATCH", ORIGINAL),
        ("POST", FOLLOWUP),
    ]
    assert recorder.payload()["flags"] == 64


@pytest.mark.parametrize("hidden", [False, True])
def test_b02_send_after_hidden_defer(client, hidden):
    ctx, recorder = make_context(client)

    async def main():
        await ctx.defer(hidden=True)
        await ctx.send("content", hidden=hidden)

    run(client, main())

    assert recorder.requests == [("POST", CALLBACK), ("PATCH", ORIGINAL)]


@pytest.mark.parametrize("ephemeral", [False, True])
def test_b02_hidden_send_after_interaction_response_defer(client, webhook, ephemeral):
    # discord.py does not record whether the response is ephemeral, and a refused
    # message is better than a secret in public.
    ctx, recorder = make_context(client)

    async def main():
        await ctx.interaction.response.defer(ephemeral=ephemeral)
        with pytest.raises(RuntimeError, match="hidden"):
            await ctx.send("secret", hidden=True)

    run(client, main())

    assert recorder.calls == []


@pytest.mark.parametrize("hidden", [False, True])
def test_send_after_defer_update_is_a_new_message(client, hidden):
    ctx, recorder = make_components_context(client)

    async def main():
        await ctx.defer_update()
        message = await ctx.send("reply", hidden=hidden)
        assert state(ctx) == (False, True, ResponseType.deferred_message_update)
        await ctx.update("updated")
        await ctx.edit(content="edited")
        return message

    message = run(client, main())

    assert_message(ctx, message, FOLLOWUP_ID)
    assert recorder.requests == [
        ("POST", CALLBACK),
        ("POST", FOLLOWUP),
        ("PATCH", ORIGINAL),
        ("PATCH", ORIGINAL),
    ]
    assert recorder.payload(1).get("flags") == (64 if hidden else None)


@pytest.mark.parametrize("path", PATHS)
def test_b12_send_suppress_embeds(client, path):
    ctx, recorder = make_context(client)

    async def main():
        await prepare(ctx, path)
        await ctx.send("https://example.com", suppress_embeds=True)

    run(client, main())

    payload = recorder.payload()
    if path == "initial":
        payload = payload["data"]
    assert payload["flags"] == discord.MessageFlags(suppress_embeds=True).value


@pytest.mark.parametrize("path", PATHS)
def test_send_poll_and_silent(client, path):
    ctx, recorder = make_context(client)

    async def main():
        await prepare(ctx, path)
        await ctx.send(poll=make_poll(), silent=True)

    run(client, main())

    payload = recorder.payload()
    if path == "initial":
        payload = payload["data"]
    assert payload["poll"] == make_poll()._to_dict()
    assert payload["flags"] == discord.MessageFlags(suppress_notifications=True).value
    assert "content" not in payload


@pytest.mark.parametrize("path", PATHS)
def test_send_delete_after(client, path):
    ctx, recorder = make_context(client)

    async def main():
        await prepare(ctx, path)
        await ctx.send("content", delete_after=0.01)
        assert "DELETE" not in [method for method, _ in recorder.requests]
        await settle()

    run(client, main())

    message_path = f"{FOLLOWUP}/messages/{FOLLOWUP_ID}"
    assert recorder.requests[-1] == (
        "DELETE",
        message_path if path == "followup" else ORIGINAL,
    )
    assert state(ctx)[:2] == (False, True)


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize(
    "default, given, expected",
    [
        (None, None, None),
        (discord.AllowedMentions.none(), None, {"parse": []}),
        (
            discord.AllowedMentions.none(),
            discord.AllowedMentions(users=True),
            {"parse": ["users"]},
        ),
    ],
)
def test_send_allowed_mentions(client, path, default, given, expected):
    client._connection.allowed_mentions = default
    ctx, recorder = make_context(client)

    async def main():
        await prepare(ctx, path)
        await ctx.send("@everyone", allowed_mentions=given)

    run(client, main())

    payload = recorder.payload()
    if path == "initial":
        payload = payload["data"]
    assert payload.get("allowed_mentions") == expected


def test_delete_after_does_not_delay_the_call(client):
    ctx, recorder = make_context(client)

    async def main():
        await asyncio.wait_for(ctx.send("content", delete_after=60), 1)

    run(client, main())

    assert recorder.requests == [("POST", CALLBACK)]


def test_delete_after_ignores_http_errors(client):
    ctx, recorder = make_context(client)
    recorder.errors["DELETE"] = http_error(discord.NotFound, 404)

    async def main():
        await ctx.send("content", delete_after=0)
        (task,) = asyncio.all_tasks() - {asyncio.current_task()}
        await task

    run(client, main())

    assert recorder.requests[-1] == ("DELETE", ORIGINAL)


# edit
@pytest.mark.parametrize("message_id", ["@original", FOLLOWUP_ID])
@pytest.mark.parametrize(
    "args, expected",
    [((), {}), ((None,), {"content": None}), (("new",), {"content": "new"})],
)
def test_edit_content(client, message_id, args, expected):
    ctx, recorder = make_context(client)

    async def main():
        await ctx.send("first")
        return await ctx.edit(message_id, *args, embed=discord.Embed(title="title"))

    message = run(client, main())

    edited = (
        ORIGINAL if message_id == "@original" else f"{FOLLOWUP}/messages/{message_id}"
    )
    assert recorder.requests[-1] == ("PATCH", edited)
    payload = recorder.payload()
    assert {k: v for k, v in payload.items() if k == "content"} == expected
    assert payload["embeds"] == [{"flags": 0, "title": "title", "type": "rich"}]
    assert "components" not in payload
    assert_message(
        ctx, message, ORIGINAL_ID if message_id == "@original" else message_id
    )


def test_b07_edit_only_sends_what_was_passed(client):
    ctx, recorder = make_context(client)

    async def main():
        await ctx.send("first")
        await ctx.edit(components=[])

    run(client, main())

    assert recorder.payload() == {"components": []}


@pytest.mark.parametrize("place", PLACES)
def test_edit_deferred_response(client, place):
    ctx, recorder = make_context(client, place=place)

    async def main():
        await ctx.defer()
        message = await ctx.edit(poll=make_poll(), attachments=[make_file()])
        assert state(ctx) == (False, True, ResponseType.deferred_channel_message)
        await ctx.send("next")
        return message

    message = run(client, main())

    assert recorder.requests == [
        ("POST", CALLBACK),
        ("PATCH", ORIGINAL),
        ("POST", FOLLOWUP),
    ]
    assert recorder.payload(1)["poll"] == make_poll()._to_dict()
    assert_message(ctx, message, ORIGINAL_ID)


def test_edit_followup_keeps_deferred(client):
    ctx, _ = make_context(client)

    async def main():
        await ctx.defer()
        await ctx.edit(FOLLOWUP_ID, "content")

    run(client, main())

    assert state(ctx) == (True, False, ResponseType.deferred_channel_message)


@pytest.mark.parametrize(
    "default, given, expected",
    [
        (discord.AllowedMentions.none(), {}, discord.AllowedMentions.none()),
        (
            discord.AllowedMentions.none(),
            {"allowed_mentions": discord.AllowedMentions(users=True)},
            discord.AllowedMentions.none().merge(discord.AllowedMentions(users=True)),
        ),
        (None, {}, None),
    ],
)
def test_edit_and_update_allowed_mentions(client, default, given, expected):
    client._connection.allowed_mentions = default
    expected = None if expected is None else expected.to_dict()

    async def main(ctx, method):
        await getattr(ctx, method)(**given)

    ctx, recorder = make_context(client)
    run(client, main(ctx, "edit"))
    assert recorder.payload().get("allowed_mentions") == expected

    ctx, recorder = make_components_context(client)
    run(client, main(ctx, "update"))
    assert recorder.payload()["data"].get("allowed_mentions") == expected


@pytest.mark.parametrize("message_id", ["@original", FOLLOWUP_ID])
def test_edit_delete_after(client, message_id):
    ctx, recorder = make_context(client)

    async def main():
        await ctx.send("first")
        await ctx.edit(message_id, delete_after=0.01)
        assert recorder.requests[-1][0] == "PATCH"
        await settle()

    run(client, main())

    path = (
        ORIGINAL if message_id == "@original" else f"{FOLLOWUP}/messages/{message_id}"
    )
    assert recorder.requests[-1] == ("DELETE", path)


# delete
@pytest.mark.parametrize("place", PLACES)
def test_delete(client, place):
    ctx, recorder = make_context(client, place=place)

    async def main():
        await ctx.send("first")
        await ctx.delete()
        await ctx.delete(FOLLOWUP_ID)

    run(client, main())

    assert recorder.requests[1:] == [
        ("DELETE", ORIGINAL),
        ("DELETE", f"{FOLLOWUP}/messages/{FOLLOWUP_ID}"),
    ]


def test_send_after_deleting_the_deferred_response(client):
    ctx, recorder = make_context(client)

    async def main():
        await ctx.defer()
        await ctx.delete()
        await ctx.send("content")

    run(client, main())

    assert recorder.requests[-1] == ("POST", FOLLOWUP)


# update
@pytest.mark.parametrize("place", PLACES)
def test_update_direct(client, place):
    ctx, recorder = make_components_context(client, place)

    run(client, ctx.update("content"))

    assert recorder.requests == [("POST", CALLBACK)]
    assert recorder.payload()["type"] == 7
    assert recorder.payload()["data"]["content"] == "content"
    assert state(ctx) == (False, True, ResponseType.message_update)


# How update() was preceded, and the type of the initial response that leaves.
BEFORE_UPDATE = [None, "defer_update", "update", "send"]


async def update_after(ctx, first, *args, **kwargs):
    if first is not None:
        await getattr(ctx, first)()
    await ctx.update(*args, **kwargs)


def message_payload(recorder):
    payload = recorder.payload()
    return payload["data"] if recorder.requests[-1] == ("POST", CALLBACK) else payload


@pytest.mark.parametrize("first", BEFORE_UPDATE)
def test_b06_update_only_sends_what_was_passed(client, first):
    ctx, recorder = make_components_context(client)

    run(client, update_after(ctx, first, "content"))
    assert message_payload(recorder) == {"content": "content"}

    ctx, recorder = make_components_context(client)
    run(client, update_after(ctx, first, components=[]))
    assert message_payload(recorder) == {"components": []}


@pytest.mark.parametrize("first", BEFORE_UPDATE)
@pytest.mark.parametrize(
    "kwargs, expected",
    [
        ({"content": None}, {"content": None}),
        ({"embed": None}, {"embeds": []}),
        ({"embeds": None}, {"embeds": []}),
        ({"embeds": []}, {"embeds": []}),
        ({"components": None}, {"components": []}),
        ({"files": []}, {"attachments": []}),
        ({"suppress_embeds": True}, {"flags": 4}),
        ({"suppress_embeds": False}, {"flags": 0}),
        # An edit can not change it, and flags would bring suppressed embeds back.
        ({"hidden": True}, {}),
    ],
)
def test_b06_update_clears_explicitly(client, first, kwargs, expected):
    ctx, recorder = make_components_context(client)

    run(client, update_after(ctx, first, **kwargs))

    assert message_payload(recorder) == expected


@pytest.mark.parametrize("place", PLACES)
def test_update_after_defer_update(client, place):
    ctx, recorder = make_components_context(client, place)

    async def main():
        await ctx.defer_update()
        assert state(ctx) == (True, False, ResponseType.deferred_message_update)
        await ctx.update("content")

    run(client, main())

    # The channel endpoint would fail for ephemeral messages and unjoined guilds.
    assert recorder.requests == [("POST", CALLBACK), ("PATCH", ORIGINAL)]
    assert recorder.payload(0) == {"type": 6}
    assert recorder.payload()["content"] == "content"
    assert state(ctx) == (False, True, ResponseType.deferred_message_update)


def test_b04_update_with_files(client):
    ctx, recorder = make_components_context(client)

    run(client, ctx.update("content", file=make_file()))

    assert recorder.requests == [("POST", CALLBACK)]
    assert recorder.payload() == {
        "type": 7,
        "data": {
            "content": "content",
            "attachments": [{"id": 0, "filename": "new.txt"}],
        },
    }
    form = recorder.calls[0][2]["form"]
    assert [(x["name"], x["filename"]) for x in form[1:]] == [("files[0]", "new.txt")]
    assert state(ctx) == (False, True, ResponseType.message_update)


def test_b10_defer_update_then_update_with_files(client):
    ctx, recorder = make_components_context(client)

    run(client, update_after(ctx, "defer_update", file=make_file()))

    assert recorder.requests == [("POST", CALLBACK), ("PATCH", ORIGINAL)]
    assert recorder.payload(0) == {"type": 6}
    assert recorder.payload() == {"attachments": [{"id": 0, "filename": "new.txt"}]}
    assert state(ctx) == (False, True, ResponseType.deferred_message_update)


def component_message_path(ctx):
    return f"{FOLLOWUP}/messages/{ctx.message.id}"


@pytest.mark.parametrize("first", BEFORE_UPDATE)
def test_update_delete_after(client, first):
    ctx, recorder = make_components_context(client)

    async def main():
        await update_after(ctx, first, "content", delete_after=0.01)
        assert "DELETE" not in [method for method, _ in recorder.requests]
        await settle()

    run(client, main())

    path = component_message_path(ctx) if first == "send" else ORIGINAL
    assert recorder.requests[-1] == ("DELETE", path)


@pytest.mark.parametrize("place", PLACES)
def test_b01_update_after_update_edits_the_message(client, place):
    ctx, recorder = make_components_context(client, place)

    run(client, update_after(ctx, "update", "second"))

    assert recorder.requests == [("POST", CALLBACK), ("PATCH", ORIGINAL)]
    assert recorder.payload() == {"content": "second"}
    assert state(ctx) == (False, True, ResponseType.message_update)


@pytest.mark.parametrize("kwargs", [{}, {"file": True}])
@pytest.mark.parametrize("first", ["send", "defer and send", "defer and edit", "modal"])
def test_b01_update_after_a_reply_edits_the_component_message(client, first, kwargs):
    # "@original" is the reply here, or does not exist.
    ctx, recorder = make_components_context(client)
    if kwargs:
        kwargs = {"file": make_file()}

    async def main():
        if first == "modal":
            await ctx.modal("id", "title", [interaction.TextDisplay("a")])
        else:
            for name in first.split(" and "):
                await getattr(ctx, name)()
        del recorder.calls[:]
        before = state(ctx)
        await ctx.update("second", **kwargs)
        assert state(ctx) == before

    run(client, main())

    assert recorder.requests == [("PATCH", component_message_path(ctx))]
    assert recorder.payload()["content"] == "second"
    assert ("attachments" in recorder.payload()) == bool(kwargs)


def test_defer_update_update_then_send(client):
    ctx, recorder = make_components_context(client)

    async def main():
        await ctx.defer_update()
        await ctx.update("updated")
        await ctx.send("done")

    run(client, main())

    assert recorder.requests == [
        ("POST", CALLBACK),
        ("PATCH", ORIGINAL),
        ("POST", FOLLOWUP),
    ]
    assert state(ctx) == (False, True, ResponseType.deferred_message_update)


# update() after defer(): "@original" is the pending reply.
PENDING_REPLY = (True, False, ResponseType.deferred_channel_message)


@pytest.mark.parametrize("kwargs", [{}, {"file": make_file()}, {"delete_after": 0}])
def test_b05_update_after_defer(client, kwargs):
    ctx, recorder = make_components_context(client)

    async def main():
        await ctx.defer()
        with pytest.raises(RuntimeError, match="defer_update"):
            await ctx.update("updated", **kwargs)
        await settle()
        assert len(recorder.calls) == 1
        assert state(ctx) == PENDING_REPLY
        await ctx.send("done")

    run(client, main())

    assert recorder.requests == [("POST", CALLBACK), ("PATCH", ORIGINAL)]


def test_b05_update_after_interaction_response_thinking(client, webhook):
    ctx, recorder = make_components_context(client)

    async def main():
        await ctx.interaction.response.defer(thinking=True)
        with pytest.raises(RuntimeError, match="defer_update"):
            await ctx.update("updated")

    run(client, main())

    assert recorder.requests == []
    assert state(ctx) == PENDING_REPLY


@pytest.mark.parametrize("first", ["defer", "defer_update"])
@pytest.mark.parametrize("second", ["defer", "defer_update"])
def test_already_deferred(client, first, second):
    ctx, recorder = make_components_context(client)

    async def main():
        await getattr(ctx, first)()
        with pytest.raises(AlreadyDeferred):
            await getattr(ctx, second)()

    run(client, main())

    assert len(recorder.calls) == 1


INITIAL_ONLY = {
    "defer": lambda ctx: ctx.defer(),
    "defer_update": lambda ctx: ctx.defer_update(),
    "modal": lambda ctx: ctx.modal("id", "title", [interaction.TextDisplay("a")]),
}


@pytest.mark.parametrize("name", INITIAL_ONLY)
@pytest.mark.parametrize("first", ["send", "update", "modal", "defer and send"])
def test_b08_initial_response_after_responding(client, first, name):
    ctx, recorder = make_components_context(client)

    async def main():
        if first == "modal":
            await ctx.modal("id", "title", [interaction.TextDisplay("a")])
        else:
            for method in first.split(" and "):
                await getattr(ctx, method)()
        before = state(ctx), len(recorder.calls)
        with pytest.raises(RuntimeError):
            await INITIAL_ONLY[name](ctx)
        assert (state(ctx), len(recorder.calls)) == before

    run(client, main())


@pytest.mark.parametrize("first", ["defer", "defer_update"])
def test_b08_modal_after_deferring(client, first):
    ctx, recorder = make_components_context(client)

    async def main():
        await getattr(ctx, first)()
        with pytest.raises(RuntimeError):
            await ctx.modal("id", "title", [interaction.TextDisplay("a")])
        assert state(ctx)[:2] == (True, False)

    run(client, main())

    assert len(recorder.calls) == 1


def test_b08_autocomplete_twice(client):
    ctx, recorder = make_context(client, interaction.AutocompleteContext)

    async def main():
        await ctx.autocomplete([])
        with pytest.raises(RuntimeError):
            await ctx.autocomplete([])

    run(client, main())

    assert len(recorder.calls) == 1


@pytest.mark.parametrize("name", INITIAL_ONLY)
def test_b08_after_interaction_response_message(client, webhook, name):
    ctx, recorder = make_components_context(client)

    async def main():
        await ctx.interaction.response.send_message("first")
        with pytest.raises(RuntimeError):
            await INITIAL_ONLY[name](ctx)

    run(client, main())

    assert recorder.calls == []


# Concurrent calls on one context
def gather(*calls):
    return asyncio.gather(*calls, return_exceptions=True)


def test_concurrent_sends(client):
    ctx, recorder = make_context(client)

    async def main():
        return await gather(ctx.send("a"), ctx.send("b"), ctx.send("c"))

    messages = run(client, main())

    assert recorder.requests == [("POST", CALLBACK)] + [("POST", FOLLOWUP)] * 2
    assert [m.id for m in messages] == [ORIGINAL_ID, FOLLOWUP_ID, FOLLOWUP_ID]


def test_concurrent_sends_after_defer(client):
    # Both editing the pending reply would lose one of the messages.
    ctx, recorder = make_context(client)

    async def main():
        await ctx.defer()
        await gather(ctx.send("a"), ctx.send("b"))

    run(client, main())

    assert recorder.requests[1:] == [("PATCH", ORIGINAL), ("POST", FOLLOWUP)]


def test_concurrent_edit_and_send_after_defer(client):
    ctx, recorder = make_context(client)

    async def main():
        await ctx.defer()
        await gather(ctx.edit(content="a"), ctx.send("b"))

    run(client, main())

    assert recorder.requests[1:] == [("PATCH", ORIGINAL), ("POST", FOLLOWUP)]


def test_concurrent_send_after_a_failed_one(client):
    ctx, recorder = make_context(client)
    errors = [http_error()]
    respond = recorder.__call__

    async def fail_once(route, **kwargs):
        recorder.errors = {"POST": errors.pop()} if errors else {}
        return await respond(route, **kwargs)

    client.http.request = fail_once

    async def main():
        return await gather(ctx.send("a"), ctx.send("b"))

    failed, message = run(client, main())

    assert isinstance(failed, discord.HTTPException)
    assert_message(ctx, message, ORIGINAL_ID)
    assert recorder.requests == [("POST", CALLBACK)] * 2


@pytest.mark.parametrize(
    "calls, error",
    [
        (["defer", "defer"], AlreadyDeferred),
        (["defer_update", "defer"], AlreadyDeferred),
        (["modal", "modal"], RuntimeError),
        (["defer", "modal"], RuntimeError),
        (["modal", "defer"], RuntimeError),
    ],
)
def test_concurrent_initial_responses(client, calls, error):
    ctx, recorder = make_components_context(client)

    async def main():
        return await gather(*(INITIAL_ONLY[name](ctx) for name in calls))

    first, second = run(client, main())

    assert not isinstance(first, BaseException)
    assert isinstance(second, error)
    assert recorder.requests == [("POST", CALLBACK)]


def test_a_slow_followup_does_not_block_the_next(client):
    ctx, recorder = make_context(client)
    respond = recorder.__call__
    release = []

    async def request(route, **kwargs):
        if len(recorder.calls) == 1:
            release.append(asyncio.Event())
            recorder.calls.append(("POST", FOLLOWUP, kwargs))
            await release[0].wait()
            return recorder.message(FOLLOWUP_ID)
        return await respond(route, **kwargs)

    client.http.request = request

    async def main():
        await ctx.send("first")
        slow = asyncio.create_task(ctx.send("slow"))
        while not release:
            await asyncio.sleep(0)
        await asyncio.wait_for(ctx.send("fast"), 1)
        assert not slow.done()
        release[0].set()
        await slow

    run(client, main())

    assert len(recorder.calls) == 3


# modal and autocomplete
@pytest.mark.parametrize(
    "cls", [interaction.ApplicationContext, interaction.ComponentsContext]
)
def test_modal(client, cls):
    ctx, recorder = make_context(client, cls, "uncached guild")
    text_input = interaction.TextInput(custom_id="text", style=1, label="label")

    run(
        client,
        ctx.modal("modal", "title", [interaction.ActionRow([text_input])]),
    )

    assert recorder.requests == [("POST", CALLBACK)]
    assert recorder.payload() == {
        "type": 9,
        "data": {
            "custom_id": "modal",
            "title": "title",
            "components": [{"type": 1, "components": [text_input.to_dict()]}],
        },
    }
    assert state(ctx) == (False, True, ResponseType.modal)


def test_autocomplete(client):
    ctx, recorder = make_context(client, interaction.AutocompleteContext, "thread")

    run(client, ctx.autocomplete([interaction.CommandOptionChoice("name", "value")]))

    assert recorder.requests == [("POST", CALLBACK)]
    assert recorder.payload() == {
        "type": 8,
        "data": {"choices": [{"name": "name", "value": "value"}]},
    }
    assert state(ctx) == (False, True, ResponseType.autocomplete_result)


# failures
@pytest.mark.parametrize(
    "cls, call",
    [
        (interaction.ApplicationContext, lambda ctx: ctx.defer()),
        (interaction.ApplicationContext, lambda ctx: ctx.send("content")),
        (
            interaction.ApplicationContext,
            lambda ctx: ctx.modal("id", "title", [interaction.TextDisplay("a")]),
        ),
        (interaction.AutocompleteContext, lambda ctx: ctx.autocomplete([])),
        (interaction.ComponentsContext, lambda ctx: ctx.defer_update()),
        (interaction.ComponentsContext, lambda ctx: ctx.update("content")),
    ],
)
def test_failed_initial_response_can_be_retried(client, cls, call):
    ctx, recorder = make_context(client, cls)
    recorder.errors["POST"] = http_error()

    async def main():
        with pytest.raises(discord.HTTPException):
            await call(ctx)
        assert state(ctx) == UNANSWERED
        recorder.errors.clear()
        await call(ctx)

    run(client, main())

    assert recorder.requests == [("POST", CALLBACK)] * 2
    assert state(ctx) != UNANSWERED


@pytest.mark.parametrize(
    "method, call",
    [
        ("PATCH", lambda ctx: ctx.send("content", delete_after=0)),
        ("PATCH", lambda ctx: ctx.edit("@original", "content", delete_after=0)),
        ("DELETE", lambda ctx: ctx.delete()),
    ],
)
def test_failed_request_keeps_deferred(client, method, call):
    ctx, recorder = make_components_context(client)
    recorder.errors[method] = http_error()

    async def main():
        await ctx.defer()
        with pytest.raises(discord.HTTPException):
            await call(ctx)
        await settle()

    run(client, main())

    assert state(ctx) == (True, False, ResponseType.deferred_channel_message)
    assert len(recorder.calls) == 2


@pytest.mark.parametrize("name", ["send", "update"])
def test_failed_request_keeps_deferred_update(client, name):
    ctx, recorder = make_components_context(client)

    async def main():
        await ctx.defer_update()
        recorder.errors.update(POST=http_error(), PATCH=http_error())
        with pytest.raises(discord.HTTPException):
            await getattr(ctx, name)("content", delete_after=0)
        await settle()

    run(client, main())

    assert state(ctx) == (True, False, ResponseType.deferred_message_update)
    assert len(recorder.calls) == 2


def test_failed_followup_keeps_state(client):
    ctx, recorder = make_context(client)

    async def main():
        await ctx.send("first")
        recorder.errors["POST"] = http_error()
        with pytest.raises(discord.HTTPException):
            await ctx.send("second", delete_after=0)
        await settle()

    run(client, main())

    assert state(ctx) == (False, True, ResponseType.channel_message)
    assert len(recorder.calls) == 2


# Agreement with discord.py's InteractionResponse
@pytest.fixture
def webhook(monkeypatch):
    """Accept the requests discord.py sends for ``interaction.response``."""
    calls = []

    async def request(self, route, session, **kwargs):
        calls.append(route)
        return {"interaction": {"id": str(INTERACTION_ID), "type": 2}}

    monkeypatch.setattr(AsyncWebhookAdapter, "request", request)
    return calls


@pytest.mark.parametrize(
    "call",
    [
        lambda ctx: ctx.defer(),
        lambda ctx: ctx.send("content"),
        lambda ctx: ctx.modal("id", "title", [interaction.TextDisplay("a")]),
    ],
)
def test_interaction_response_sees_our_response(client, webhook, call):
    ctx, _ = make_context(client)

    async def main():
        await call(ctx)
        with pytest.raises(discord.InteractionResponded):
            await ctx.interaction.response.send_message("again")

    run(client, main())

    assert webhook == []


def test_send_after_interaction_response_defer(client, webhook):
    ctx, recorder = make_context(client)

    async def main():
        await ctx.interaction.response.defer()
        with pytest.raises(AlreadyDeferred):
            await ctx.defer()
        assert state(ctx) == (True, False, ResponseType.deferred_channel_message)
        await ctx.send("content")

    run(client, main())

    assert recorder.requests == [("PATCH", ORIGINAL)]
    assert ctx.responded and not ctx.deferred


@pytest.mark.parametrize("kwargs", [{}, {"file": make_file()}])
def test_send_after_interaction_response_message(client, webhook, kwargs):
    ctx, recorder = make_context(client)

    async def main():
        await ctx.interaction.response.send_message("first")
        await ctx.send("second", **kwargs)

    run(client, main())

    assert recorder.requests == [("POST", FOLLOWUP)]
    assert state(ctx) == (False, True, ResponseType.channel_message)


def test_update_after_interaction_response_defer(client, webhook):
    ctx, recorder = make_components_context(client)

    async def main():
        await ctx.interaction.response.defer()
        with pytest.raises(AlreadyDeferred):
            await ctx.defer_update()
        await ctx.update(file=make_file())

    run(client, main())

    assert recorder.requests == [("PATCH", ORIGINAL)]
    assert state(ctx) == (False, True, ResponseType.deferred_message_update)


def test_b01_update_after_interaction_response_edit(client, webhook):
    ctx, recorder = make_components_context(client)

    async def main():
        await ctx.interaction.response.edit_message(content="first")
        await ctx.update("second")

    run(client, main())

    assert recorder.requests == [("PATCH", ORIGINAL)]
