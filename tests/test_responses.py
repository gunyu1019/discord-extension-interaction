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
        self.calls.append((method, path, kwargs))
        if method in self.errors:
            raise self.errors[method]
        if path == CALLBACK:
            if "params" not in kwargs:
                return None
            response_type = kwargs["json"]["type"]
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


def text_fields(data):
    # send() and update() also send "components", which these tests are not about.
    return {key: value for key, value in data.items() if key != "components"}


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


async def prepare(ctx, path):
    """Bring a context to the state in which ``send`` takes ``path``."""
    if path == "deferred":
        await ctx.defer()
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
    assert text_fields(recorder.payload()["data"]) == {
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
    assert text_fields(recorder.payload()) == {"tts": False, "content": "content"}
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
    assert text_fields(recorder.payload()) == {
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
def test_send_with_files(client, path):
    ctx, recorder = make_context(client)

    async def main():
        await prepare(ctx, path)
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
        "initial": [("POST", CALLBACK), ("PATCH", ORIGINAL)],
        "deferred": [("PATCH", ORIGINAL)],
        "followup": [("POST", FOLLOWUP)],
    }[path]
    assert recorder.requests == expected
    if path == "initial":
        assert recorder.payload(0) == {"type": 5, "data": {"flags": 64}}
    payload = recorder.payload()
    assert payload["content"] == "content"
    assert payload["attachments"] == [{"id": 0, "filename": "new.txt"}]
    assert payload["poll"] == make_poll()._to_dict()
    assert payload["flags"] == 64 | 4096
    form = recorder.calls[-1][2]["form"]
    assert [(x["name"], x["filename"]) for x in form[1:]] == [("files[0]", "new.txt")]
    assert_message(ctx, message, FOLLOWUP_ID if path == "followup" else ORIGINAL_ID)
    assert ctx.responded and not ctx.deferred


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


def test_update_without_components_removes_them(client):
    # Intended, unlike edit(): the buttons go away unless they are passed again.
    ctx, recorder = make_components_context(client)

    run(client, ctx.update("content"))

    assert recorder.payload()["data"]["components"] == []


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


@pytest.mark.parametrize("deferred", [False, True])
def test_update_with_files(client, deferred):
    ctx, recorder = make_components_context(client)

    async def main():
        if deferred:
            await ctx.defer_update()
        await ctx.update(file=make_file())

    run(client, main())

    assert recorder.requests == [("POST", CALLBACK), ("PATCH", ORIGINAL)]
    assert recorder.payload(0) == {"type": 6}
    assert recorder.payload()["attachments"] == [{"id": 0, "filename": "new.txt"}]
    assert state(ctx) == (False, True, ResponseType.deferred_message_update)


@pytest.mark.parametrize("path", PATHS)
def test_update_delete_after(client, path):
    ctx, recorder = make_components_context(client)

    async def main():
        if path == "deferred":
            await ctx.defer_update()
        elif path == "followup":
            await ctx.update("first")
        await ctx.update("content", delete_after=0.01)
        assert "DELETE" not in [method for method, _ in recorder.requests]
        await settle()

    run(client, main())

    message_path = f"{FOLLOWUP}/messages/{FOLLOWUP_ID}"
    assert recorder.requests[-1] == (
        "DELETE",
        message_path if path == "followup" else ORIGINAL,
    )


# update() after defer(): "@original" is the reply, not the component's message.
def component_message_path(ctx):
    return f"/channels/{ctx.channel_id}/messages/{ctx.message.id}"


PENDING_REPLY = (True, False, ResponseType.deferred_channel_message)


@pytest.mark.parametrize("place", PLACES)
def test_defer_update_message_then_send(client, place):
    ctx, recorder = make_components_context(client, place)

    async def main():
        await ctx.defer()
        await ctx.update(content="updated", components=[])
        assert state(ctx) == PENDING_REPLY
        return await ctx.send("done")

    message = run(client, main())

    assert recorder.requests == [
        ("POST", CALLBACK),
        ("PATCH", component_message_path(ctx)),
        ("PATCH", ORIGINAL),
    ]
    assert recorder.payload(0) == {"type": 5}
    assert recorder.payload(1) == {"tts": False, "content": "updated", "components": []}
    assert recorder.payload()["content"] == "done"
    assert_message(ctx, message, ORIGINAL_ID)
    assert state(ctx) == (False, True, ResponseType.deferred_channel_message)


def test_defer_update_message_twice(client):
    ctx, recorder = make_components_context(client)

    async def main():
        await ctx.defer(hidden=True)
        await ctx.update("working")
        await ctx.update("done")

    run(client, main())

    path = component_message_path(ctx)
    assert recorder.requests == [("POST", CALLBACK), ("PATCH", path), ("PATCH", path)]
    assert recorder.payload()["content"] == "done"
    assert state(ctx) == PENDING_REPLY


def test_defer_update_message_with_files_then_send(client):
    ctx, recorder = make_components_context(client)

    async def main():
        await ctx.defer()
        await ctx.update(file=make_file())
        assert state(ctx) == PENDING_REPLY
        await ctx.send("done")

    run(client, main())

    assert recorder.requests == [
        ("POST", CALLBACK),
        ("PATCH", component_message_path(ctx)),
        ("PATCH", ORIGINAL),
    ]
    assert recorder.payload(1)["attachments"] == [{"id": 0, "filename": "new.txt"}]
    form = recorder.calls[1][2]["form"]
    assert [x["name"] for x in form] == ["payload_json", "files[0]"]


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


@pytest.mark.parametrize("call", ["edit", "delete"])
def test_pending_reply_after_updating_the_message(client, call):
    ctx, recorder = make_components_context(client)

    async def main():
        await ctx.defer()
        await ctx.update("updated")
        await getattr(ctx, call)()

    run(client, main())

    method = {"edit": "PATCH", "delete": "DELETE"}[call]
    assert recorder.requests[-1] == (method, ORIGINAL)
    assert state(ctx) == (False, True, ResponseType.deferred_channel_message)


def test_update_message_after_interaction_response_thinking(client, webhook):
    ctx, recorder = make_components_context(client)

    async def main():
        await ctx.interaction.response.defer(thinking=True)
        await ctx.update("updated")

    run(client, main())

    assert recorder.requests == [("PATCH", component_message_path(ctx))]
    assert state(ctx) == PENDING_REPLY


def test_defer_update_message_delete_after(client):
    ctx, recorder = make_components_context(client)

    async def main():
        await ctx.defer()
        await ctx.update("updated", delete_after=0.01)
        assert "DELETE" not in [method for method, _ in recorder.requests]
        await settle()

    run(client, main())

    assert recorder.requests[-1] == ("DELETE", component_message_path(ctx))
    assert state(ctx) == PENDING_REPLY


def test_defer_update_message_without_access(client):
    ctx, recorder = make_components_context(client)

    async def main():
        await ctx.defer(hidden=True)
        recorder.errors["PATCH"] = http_error(discord.Forbidden, 403)
        with pytest.raises(discord.Forbidden):
            await ctx.update("updated", delete_after=0)
        await settle()
        assert state(ctx) == PENDING_REPLY
        recorder.errors.clear()
        await ctx.send("failed")

    run(client, main())

    assert recorder.requests[-1] == ("PATCH", ORIGINAL)
    assert "DELETE" not in [method for method, _ in recorder.requests]


def test_update_after_responded_is_a_followup(client):
    ctx, recorder = make_components_context(client)

    async def main():
        await ctx.send("first")
        await ctx.update("second")

    run(client, main())

    assert recorder.requests[-1] == ("POST", FOLLOWUP)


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
        (interaction.ApplicationContext, lambda ctx: ctx.modal("id", "title", [])),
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
        ("PATCH", lambda ctx: ctx.update("content", delete_after=0)),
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
        lambda ctx: ctx.modal("id", "title", []),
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


def test_update_after_interaction_response_edit(client, webhook):
    ctx, recorder = make_components_context(client)

    async def main():
        await ctx.interaction.response.edit_message(content="first")
        await ctx.update("second")

    run(client, main())

    assert recorder.requests == [("POST", FOLLOWUP)]
