"""Clicks on components: who detects them, waits for them, or that nobody does."""

import asyncio
import re

import pytest
from discord.ext import interaction

from ..mock_discord import USER_ID, component, user


def test_definition(client):
    @interaction.detect_component()
    async def confirm(ctx):
        pass

    client.add_detect_component(confirm)
    assert client.get_detect_component() == {"confirm": [confirm]}
    client.remove_detect_component("confirm")
    assert not client.get_detect_component()


def test_invalid_definition():
    async def handler(ctx):
        pass

    with pytest.raises(TypeError):
        interaction.detect_component()(lambda ctx: None)
    with pytest.raises(TypeError):
        interaction.detect_component(custom_id=1)(handler)
    with pytest.raises(TypeError):
        interaction.detect_component(component_type=str)(handler)


async def test_the_matching_handler_runs(client, mock_discord):
    @interaction.detect_component(custom_id="confirm")
    async def confirm(ctx):
        await ctx.update(content="Confirmed", components=[])

    @interaction.detect_component(custom_id=re.compile(r"vote:(?P<poll>\d+)"))
    async def vote(ctx):
        await ctx.send(f"Poll {ctx.custom_id_match['poll']}")

    @interaction.detect_component(component_type=interaction.UserSelection)
    async def users(ctx):
        await ctx.send(", ".join(x.name for x in ctx.resolved_values))

    @client.listener()
    async def on_components_cancelled(ctx):
        await ctx.send("Nobody handles this")

    for handler in (confirm, vote, users):
        client.add_detect_component(handler)

    selected = {
        "values": [str(USER_ID)],
        "resolved": {"users": {str(USER_ID): user()}},
    }
    async with mock_discord.run(client):
        for payload, type, content in (
            (component("confirm"), 7, "Confirmed"),
            (component("vote:12"), 4, "Poll 12"),
            (component("users", 5, data=selected), 4, "tester"),
            (component("users"), 4, "Nobody handles this"),  # A button
            (component("vote:x"), 4, "Nobody handles this"),
        ):
            response = await mock_discord.interact(payload)
            assert (response["type"], response["data"]["content"]) == (type, content)


async def test_who_gets_a_click(client, mock_discord):
    """Only one of them, and ``on_components_cancelled`` if nobody takes it."""
    cancelled = []

    @interaction.detect_component(custom_id="confirm")
    async def confirm(ctx):
        await ctx.send("detect_component")

    @client.listener()
    async def on_components_cancelled(ctx):
        cancelled.append(ctx.custom_id)
        await ctx.send("cancelled")

    async def answer(waiting, name: str):
        ctx = await waiting
        await ctx.send(name)

    client.add_detect_component(confirm)
    async with mock_discord.run(client):
        # The specific waiter is asked first, although it started later.
        everything = client.wait_for_global_component(
            check=lambda ctx: ctx.custom_id != "rejected", timeout=3
        )
        specific = client.wait_for_component("confirm", timeout=3)
        waiting = asyncio.gather(
            answer(everything, "wait_for_global_component"),
            answer(specific, "wait_for_component"),
        )
        for custom_id, receiver in (
            ("rejected", "cancelled"),
            ("confirm", "wait_for_component"),
            ("confirm", "wait_for_global_component"),
            ("confirm", "detect_component"),
            ("other", "cancelled"),
        ):
            response = await mock_discord.interact(component(custom_id))
            assert response["data"]["content"] == receiver
        await waiting
    assert cancelled == ["rejected", "other"]
    # Nobody has responded to a click a second time.
    assert len([x for x in mock_discord.requests if x.method == "POST"]) == 5


async def test_click_after_the_timeout(client, mock_discord):
    @client.listener()
    async def on_components_cancelled(ctx):
        await ctx.send("cancelled")

    async with mock_discord.run(client):
        for waiting in (
            client.wait_for_component("confirm", timeout=0.01),
            client.wait_for_global_component(timeout=0.01),
        ):
            with pytest.raises(asyncio.TimeoutError):
                await waiting
        response = await mock_discord.interact(component("confirm"))
    assert response["data"]["content"] == "cancelled"
