"""Edits of a message that a context itself has sent or turned into Components V2."""

import re

import pytest

import discord.ext.interaction as interaction
from tests.helpers import (
    MESSAGE_ID,
    feed,
    make_component_interaction,
    make_interaction,
    make_message,
    record_http,
    run,
)

V2 = 1 << 15
FOLLOWUP_ID = 300000000000000011


def answer(call):
    """The message with the flags it was sent with, as Discord returns it."""
    body = call.payload or {}
    callback = call.path.endswith("/callback")
    match = re.search(r"/messages/(\d+)$", call.path)
    message = make_message(
        id=match[1] if match else str(MESSAGE_ID + 5 if callback else FOLLOWUP_ID),
        flags=(
            (body.get("data") or {}).get("flags", 0)
            if callback
            else body.get("flags", 0)
        ),
    )
    if callback:
        if body["type"] in (6, 7):
            message["id"] = str(MESSAGE_ID)
        return {
            "interaction": {"id": "1", "type": 2},
            "resource": {"type": body["type"], "message": message},
        }
    return message


def handle(client, function, component=False):
    """Run ``function(ctx)`` for a command or a button, and return the requests."""
    http = record_http(client, answer)
    errors = []

    async def handler(ctx):
        try:
            await function(ctx)
        except BaseException as error:  # pytest.fail() raises no Exception.
            errors.append(error)

    if component:
        client.add_detect_component(
            interaction.detect_component(custom_id="button")(handler)
        )
        payload = make_component_interaction()
    else:
        client.add_interaction_command(interaction.command(name="cmd")(handler))
        payload = make_interaction(2, {"id": "1", "name": "cmd", "type": 1})
    run(client, feed(client, "INTERACTION_CREATE", payload))
    if errors:
        raise errors[0]
    return http.calls


def text():
    return [interaction.TextDisplay("text")]


@pytest.mark.parametrize("deferred", [False, True])
def test_edit_of_own_v2_response_rejects_content(client, deferred):
    async def function(ctx):
        if deferred:
            await ctx.defer()
        await ctx.send(components=text())
        with pytest.raises(interaction.ComponentFieldError):
            await ctx.edit(content="content")

    calls = handle(client, function)

    assert len(calls) == 1 + deferred


def test_edit_of_own_v2_followup_rejects_content(client):
    async def function(ctx):
        await ctx.send("first")
        followup = await ctx.send(components=text())
        with pytest.raises(interaction.ComponentFieldError):
            await ctx.edit(followup.id, content="content")
        await ctx.edit(content="the first message is not V2")

    calls = handle(client, function)

    assert [x.method for x in calls] == ["POST", "POST", "PATCH"]
    assert calls[2].path.endswith("/messages/%40original")


@pytest.mark.parametrize("deferred", [False, True])
@pytest.mark.parametrize("method", ["update", "edit"])
def test_message_updated_to_v2_rejects_content(client, method, deferred):
    async def function(ctx):
        if deferred:
            await ctx.defer_update()
        await ctx.update(content=None, components=text())
        with pytest.raises(interaction.ComponentFieldError):
            await getattr(ctx, method)(content="content")

    calls = handle(client, function, component=True)

    assert len(calls) == 1 + deferred


def test_update_to_v2_after_a_reply_is_remembered(client):
    async def function(ctx):
        await ctx.send("reply")
        await ctx.update(content=None, components=text())
        with pytest.raises(interaction.ComponentFieldError):
            await ctx.update(content="content")
        await ctx.edit(content="the reply is not V2")

    calls = handle(client, function, component=True)

    assert [x.payload.get("flags", 0) for x in calls[1:]] == [V2, 0]
