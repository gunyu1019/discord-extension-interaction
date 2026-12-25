"""Sending and editing ordinary messages with the components of this package."""

import io

import discord
import pytest
from discord.ext import interaction

from ..mock_discord import CHANNEL_ID, GUILD_ID, MESSAGE_ID, message

MESSAGES = f"/channels/{CHANNEL_ID}/messages"


async def test_answer_to_a_message(client, mock_discord):
    """Everything of ``send``, in response to a message from the gateway."""

    @client.listener()
    async def on_message(received):
        transferable = interaction.MessageTransferable(
            client._connection, received.channel
        )
        sent = await transferable.send(
            "Hello",
            embed=discord.Embed(title="Title"),
            file=discord.File(io.BytesIO(b"content"), "a.txt"),
            components=[interaction.Button(style=1, label="A", custom_id="a")],
            reference=received,
            silent=True,
        )
        await sent.edit(content="Edited", components=[])

    async with mock_discord.run(client):
        payload = message("Hi", guild_id=str(GUILD_ID))
        await mock_discord.send("MESSAGE_CREATE", payload)
        sent = await mock_discord.wait_for("POST", MESSAGES)
        edited = await mock_discord.wait_for("PATCH", rf"{MESSAGES}/\d+")

    assert sent.json["content"] == "Hello"
    assert sent.json["embeds"][0]["title"] == "Title"
    assert sent.json["components"][0]["components"][0]["custom_id"] == "a"
    assert sent.json["message_reference"]["message_id"] == MESSAGE_ID
    assert sent.json["flags"] == 4096
    assert sent.files == {"a.txt": b"content"}
    assert edited.json == {"content": "Edited", "components": []}


async def test_edit_and_reply(client, mock_discord):
    async with mock_discord.run(client):
        channel = client.get_channel(CHANNEL_ID)
        edited = await interaction.MessageEditable(channel, MESSAGE_ID).edit("New")
        await edited.reply("Reply")
    edit, reply = [x for x in mock_discord.requests if MESSAGES in x.path]
    assert (edit.method, edit.path) == ("PATCH", f"{MESSAGES}/{MESSAGE_ID}")
    assert edit.json["content"] == edited.content == "New"
    assert reply.json["message_reference"]["message_id"] == edited.id


@pytest.mark.parametrize(
    "error, arguments",
    [
        (TypeError, {"reference": "not a message"}),
        (ValueError, {"stickers": [1, 2, 3, 4]}),
        (ValueError, {"embeds": [discord.Embed()] * 11}),
    ],
    ids=["reference", "stickers", "embeds"],
)
async def test_invalid_message(client, error, arguments):
    channel = discord.Object(CHANNEL_ID)
    transferable = interaction.MessageTransferable(client._connection, channel)
    with pytest.raises(error):
        await transferable.send("Hello", **arguments)
