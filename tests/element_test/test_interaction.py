"""Commands that arrive as interactions, and the ways to respond to them."""

import io
import json
import time

import discord
import nacl.signing
import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from discord.ext import interaction
from discord.ext.interaction.aiohttp_interactions import AiohttpInteractionAdapter

from ..mock_discord import MESSAGE_ID, USER_ID, command, message, option, user

FOLLOWUPS = "/webhooks/1/token"
ORIGINAL = f"{FOLLOWUPS}/messages/@original"


async def test_every_kind_of_command_runs(client, mock_discord):
    @interaction.command(description="Add numbers")
    async def add(ctx, a: int, b: int = 10):
        await ctx.send(str(a + b))

    @interaction.command(description="Tags")
    async def tag(ctx):
        pass

    @tag.subcommand(description="Show")
    async def show(ctx, name: str):
        await ctx.send(f"show {name}")

    @tag.subcommand_group(description="Alias")
    async def alias(ctx):
        pass

    @alias.subcommand(name="add", description="Add")
    async def alias_add(ctx, name: str):
        await ctx.send(f"alias {name}")

    @interaction.user(name="Greet")
    async def greet(ctx):
        await ctx.send(f"Hello, {ctx.target.name}")

    @interaction.message(name="Save")
    async def save(ctx):
        await ctx.send(f"Saved {ctx.target.content}")

    for x in (add, tag, greet, save):
        client.add_interaction_command(x)

    name = option("name", "x")
    greeted = {
        "target_id": str(USER_ID),
        "resolved": {"users": {str(USER_ID): user()}},
    }
    saved = {
        "target_id": str(MESSAGE_ID),
        "resolved": {"messages": {str(MESSAGE_ID): message("text")}},
    }
    async with mock_discord.run(client):
        for payload, content in (
            (command("add", option("a", 1, type=4)), "11"),
            (command("add", option("b", 2, type=4), option("a", 1, type=4)), "3"),
            (command("tag", option("show", [name], type=1)), "show x"),
            (
                command(
                    "tag", option("alias", [option("add", [name], type=1)], type=2)
                ),
                "alias x",
            ),
            (command("Greet", type=2, data=greeted), "Hello, tester"),
            (command("Save", type=3, data=saved), "Saved text"),
        ):
            response = await mock_discord.interact(payload)
            assert (response["type"], response["data"]["content"]) == (4, content)


async def test_deferred_response_and_followups(client, mock_discord):
    @interaction.command(description="Create a report")
    async def report(ctx):
        await ctx.defer()
        await ctx.send("Report", file=discord.File(io.BytesIO(b"report"), "a.txt"))
        followup = await ctx.send("Only you see this", hidden=True)
        await ctx.edit(followup.id, content="Edited")
        await ctx.delete(followup.id)

    client.add_interaction_command(report)
    async with mock_discord.run(client):
        assert (await mock_discord.interact(command("report")))["type"] == 5
        original = await mock_discord.wait_for("PATCH", ORIGINAL)
        followup = await mock_discord.wait_for("POST", FOLLOWUPS)
        edited = await mock_discord.wait_for("PATCH", rf"{FOLLOWUPS}/messages/\d+")
        deleted = await mock_discord.wait_for("DELETE", edited.path)
    assert original.json["content"] == "Report"
    assert original.files == {"a.txt": b"report"}
    assert (followup.json["content"], followup.json["flags"]) == (
        "Only you see this",
        64,
    )
    assert edited.json["content"] == "Edited"
    assert mock_discord.requests[-1] == deleted


async def test_error_of_a_command(client, mock_discord):
    @interaction.command(description="Fails")
    async def fail(ctx):
        raise ValueError("Broken")

    @client.listener()
    async def on_interaction_command_error(ctx, error):
        await ctx.send(f"Error: {error}")

    client.add_interaction_command(fail)
    async with mock_discord.run(client):
        response = await mock_discord.interact(command("fail"))
    assert response["data"]["content"] == "Error: Broken"


async def test_responding_twice_in_the_initial_way(client, mock_discord):
    @interaction.command(description="Defers twice")
    async def defer(ctx):
        await ctx.defer()
        with pytest.raises(interaction.AlreadyDeferred):
            await ctx.defer()
        await ctx.send("Done")

    client.add_interaction_command(defer)
    async with mock_discord.run(client):
        await mock_discord.interact(command("defer"))
        await mock_discord.wait_for("PATCH", ORIGINAL)


async def test_interactions_over_http(client, mock_discord):
    """Discord posts the interactions to a web server instead of the gateway."""

    @interaction.command(description="Ping")
    async def ping(ctx):
        await ctx.send("Pong")

    client.add_interaction_command(ping)
    key = nacl.signing.SigningKey.generate()
    app = web.Application()
    adapter = AiohttpInteractionAdapter(client, public_key=bytes(key.verify_key))
    adapter.register(app, "/")

    async def post(payload: dict, signer=key) -> tuple[int, str]:
        body, timestamp = json.dumps(payload).encode(), str(int(time.time()))
        signature = signer.sign(timestamp.encode() + body).signature.hex()
        headers = {
            "X-Signature-Ed25519": signature,
            "X-Signature-Timestamp": timestamp,
        }
        async with discord_side.post("/", data=body, headers=headers) as response:
            return response.status, await response.text()

    async with mock_discord.run(client), TestClient(TestServer(app)) as discord_side:
        status, text = await post({"type": 1, "id": "1", "application_id": "1"})
        assert (status, json.loads(text)) == (200, {"type": 1})

        payload = command("ping")
        status, _ = await post(payload)
        path = f"/interactions/{payload['id']}/token/callback"
        response = await mock_discord.wait_for("POST", path)
        assert status == 202
        assert response.json["data"]["content"] == "Pong"

        status, _ = await post(command("ping"), nacl.signing.SigningKey.generate())
        assert status == 401
