"""Listeners and the gateway events they receive."""

import asyncio

import pytest
from discord.ext import interaction

from ..mock_discord import GUILD_ID, message


def test_add_and_remove(client):
    async def on_message(message):
        pass

    client.add_listener(on_message)
    client.add_listener(on_message, "on_other")
    assert client.extra_events == {"on_message": [on_message], "on_other": [on_message]}
    client.remove_listener(on_message)
    client.remove_listener(on_message, "on_other")
    assert not client.extra_events


def test_listener_has_to_be_a_coroutine_function(client):
    def on_message(message):
        pass

    with pytest.raises(TypeError):
        client.add_listener(on_message)
    with pytest.raises(TypeError):
        interaction.listener()(on_message)


async def test_events_of_the_gateway(client, mock_discord):
    received = asyncio.Queue()

    @client.listener()
    async def on_message(message):
        await received.put(("first", type(message).__module__, message.content))

    @client.listener("on_message")
    async def second(message):
        await received.put(("second", message.guild.id, message.content))

    @client.listener()
    async def on_interaction_message(message):
        is_ours = isinstance(message, interaction.Message)
        await received.put(("converted", is_ours, message.content))

    async with mock_discord.run(client):
        payload = message("Hi", guild_id=str(GUILD_ID))
        await mock_discord.send("MESSAGE_CREATE", payload)
        events = {await received.get() for _ in range(3)}
    assert events == {
        ("first", "discord.message", "Hi"),
        ("second", GUILD_ID, "Hi"),
        ("converted", True, "Hi"),
    }


async def test_ready_and_setup_hook(client, mock_discord):
    order = []
    ready = asyncio.Event()

    @client.multiple_setup_hook()
    async def prepare():
        order.append("setup_hook")

    @client.listener()
    async def on_ready():
        order.append("ready")
        ready.set()

    async with mock_discord.run(client):
        await ready.wait()
    assert order == ["setup_hook", "ready"]
