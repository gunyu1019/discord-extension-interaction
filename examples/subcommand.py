"""Subcommands and subcommand groups.

Run with ``DISCORD_TOKEN`` set to the token of a test bot.
"""

import os

import discord
from discord.ext import interaction

intents = discord.Intents.default()
client = interaction.Client(global_sync_command=True, intents=intents)


@interaction.command(description="Manage tags")
async def tag(ctx: interaction.ApplicationContext):
    pass  # A command with subcommands cannot be run itself.


@tag.subcommand(description="Show a tag")
async def show(ctx: interaction.ApplicationContext, name: str):
    await ctx.send(f"Tag: {name}")


@tag.subcommand_group(description="Manage aliases")
async def alias(ctx: interaction.ApplicationContext):
    pass


@alias.subcommand(description="Add an alias")
async def add(ctx: interaction.ApplicationContext, name: str, new_name: str):
    await ctx.send(f"{new_name} -> {name}")


client.add_interaction_command(tag)

client.run(os.environ["DISCORD_TOKEN"])
