"""Sending this package's messages to a channel.

Run with ``DISCORD_TOKEN`` set to the token of a test bot.
"""

import os

import discord
from discord.ext import interaction

intents = discord.Intents.default()
client = interaction.Client(global_sync_command=True, intents=intents)


@client.listener()
async def on_message(original_message: discord.Message):
    message = interaction.MessageTransferable(
        state=getattr(original_message, "_state"), channel=original_message.channel
    )
    await message.send("Hello Message?")
    return


client.run(os.environ["DISCORD_TOKEN"])
