"""The entry point command of an Activity (enable Activities first).

Run with ``DISCORD_TOKEN`` set to the token of a test bot.
"""

import os

import discord
from discord.ext import interaction

intents = discord.Intents.default()
client = interaction.Client(global_sync_command=True, intents=intents)


launch_command = interaction.ActivityCommand(
    "launch", "Open the Activity", handler=interaction.ActivityHandler.APP_HANDLER
)


async def launch(ctx: interaction.ApplicationContext):
    await ctx.launch_activity()


client.add_activity_command(launch_command, launch, sync_command=True)

client.run(os.environ["DISCORD_TOKEN"])
