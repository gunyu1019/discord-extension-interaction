"""Previewing and limiting command synchronization.

Run with ``DISCORD_TOKEN`` set to the token of a test bot.
"""

import os

import discord
from discord.ext import interaction

intents = discord.Intents.default()
client = interaction.Client(intents=intents)


@interaction.command(description="Greet")
async def hello(ctx: interaction.ApplicationContext):
    await ctx.send("Hello")


@client.multiple_setup_hook()
async def preview():
    plan = await client.plan_sync_commands()  # Changes nothing.
    for item in plan.items:
        print(item.operation.value, item.key.name)


@client.listener()
async def on_command_sync_error(command, error: Exception):
    print(f"{command.name} failed: {error}")


client.add_interaction_command(hello)
# Create and edit global commands once ready, but never delete any.
client.set_sync_command(interaction.SyncCommand(delete=False))

client.run(os.environ["DISCORD_TOKEN"])
