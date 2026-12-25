"""Buttons, select menus, detect_component and wait_for_component.

Run with ``DISCORD_TOKEN`` set to the token of a test bot.
"""

import asyncio
import os
import re

import discord
from discord.ext import interaction

intents = discord.Intents.default()
client = interaction.Client(global_sync_command=True, intents=intents)


@interaction.command(description="Show a panel")
async def panel(ctx: interaction.ApplicationContext):
    await ctx.send(
        "Choose below.",
        components=[
            interaction.ActionRow(
                [
                    interaction.Button(
                        style=discord.ButtonStyle.primary,
                        label="Confirm",
                        custom_id="confirm",
                    ),
                    interaction.Button(
                        style=discord.ButtonStyle.secondary,
                        label="Vote",
                        custom_id="vote:1",
                    ),
                ]
            ),
            # Select menus may be passed without an ActionRow.
            interaction.UserSelection("panel_users", max_values=3),
        ],
    )
    try:
        result = await client.wait_for_component(
            "confirm", check=lambda c: c.author == ctx.author, timeout=60
        )
    except asyncio.TimeoutError:
        return
    await result.send("Confirmed.", hidden=True)


@interaction.detect_component()
async def panel_users(ctx: interaction.ComponentsContext):
    names = ", ".join(str(user) for user in ctx.resolved_values)
    await ctx.send(f"Selected: {names}", hidden=True)


@interaction.detect_component(custom_id=re.compile(r"vote:(?P<poll>\d+)"))
async def vote(ctx: interaction.ComponentsContext):
    await ctx.send(f"Voted in poll {ctx.custom_id_match['poll']}.", hidden=True)


@client.listener()
async def on_components_cancelled(ctx: interaction.ComponentsContext):
    await ctx.send("This button is no longer handled.", hidden=True)


client.add_interaction_command(panel)
client.add_detect_component(panel_users)
client.add_detect_component(vote)

client.run(os.environ["DISCORD_TOKEN"])
