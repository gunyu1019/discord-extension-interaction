"""Checks that the shared fixtures satisfy discord.py itself."""

import asyncio

import discord
import pytest

from tests.helpers import (
    BOT_ID,
    CHANNEL_ID,
    DM_CHANNEL_ID,
    USER_ID,
    add_guild,
    feed,
    make_guild,
    make_interaction,
    make_message,
    run,
)

SLASH = (
    discord.InteractionType.application_command,
    {"id": "1", "name": "ping", "type": 1},
)
BUTTON = (
    discord.InteractionType.component,
    {"custom_id": "button", "component_type": 2},
)
MODAL = (
    discord.InteractionType.modal_submit,
    {
        "custom_id": "modal",
        "components": [
            {
                "type": 1,
                "components": [{"type": 4, "custom_id": "text", "value": "value"}],
            }
        ],
    },
)


@pytest.mark.parametrize("kind, data", [SLASH, BUTTON, MODAL])
@pytest.mark.parametrize("place", ["cached guild", "uncached guild", "dm"])
def test_interaction_builds(client, place, kind, data):
    guild = None if place == "dm" else make_guild()
    if place == "cached guild":
        add_guild(client, guild)

    extra = {}
    if kind is discord.InteractionType.component:
        extra["message"] = make_message(guild)
    result = discord.Interaction(
        data=make_interaction(kind, data, guild=guild, **extra),
        state=client._connection,
    )

    assert result.type is kind
    assert result.user.id == USER_ID
    assert result.channel.id == (DM_CHANNEL_ID if guild is None else CHANNEL_ID)
    if guild is None:
        assert result.guild is None
    else:
        assert isinstance(result.user, discord.Member)
        assert result.guild.me.id == BOT_ID
    if place == "cached guild":
        assert result.channel is result.guild.get_channel(CHANNEL_ID)
    if extra:
        assert result.message.author.id == USER_ID


def test_add_guild(client):
    guild = add_guild(client)

    assert client.get_guild(guild.id) is guild
    assert guild.me.id == BOT_ID
    assert guild.get_channel(CHANNEL_ID) is not None
    assert len(guild.roles) == 2


def test_feed_fires_listener(client):
    received = []

    async def listener(value):
        await asyncio.sleep(0.01)
        received.append(value)

    client.add_listener(listener, "on_interaction")
    run(client, feed(client, "INTERACTION_CREATE", make_interaction(2, SLASH[1])))

    assert [type(x) for x in received] == [discord.Interaction]


def test_feed_message_and_reuse_client(client):
    guild = make_guild()
    add_guild(client, guild)
    received = []

    async def on_message(message):
        received.append(message)

    client.add_listener(on_message)
    for _ in range(2):
        run(client, feed(client, "MESSAGE_CREATE", make_message(guild)))

    assert [x.channel.id for x in received] == [CHANNEL_ID, CHANNEL_ID]


def test_feed_raises_listener_errors(client):
    async def on_message(message):
        raise LookupError("boom")

    client.add_listener(on_message)
    with pytest.raises(LookupError):
        run(client, feed(client, "MESSAGE_CREATE", make_message()))


def test_network_is_blocked(client):
    with pytest.raises(AssertionError, match="Unexpected HTTP request"):
        run(client, client.fetch_user(USER_ID))
