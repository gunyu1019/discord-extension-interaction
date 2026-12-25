"""Chat input, user and message commands.

Run with ``DISCORD_TOKEN`` set to the token of a test bot.
"""

import datetime
import os

import discord
from discord.ext import interaction

intents = discord.Intents.default()
client = interaction.Client(global_sync_command=True, intents=intents)


@interaction.command(name="ping", description="Receive ping")
async def ping(ctx: interaction.ApplicationContext):
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    await ctx.send(f"Pong, received time: {now - ctx.created_at}")


@interaction.user(name="Greet")
async def greet(ctx: interaction.UserCommandContext):
    await ctx.send(f"{ctx.author} says hello to {ctx.target}.")


@interaction.message(name="Save Message")
async def save_message(ctx: interaction.MessageCommandContext):
    await ctx.send(f"Saved: {ctx.target.jump_url}", hidden=True)


client.add_interaction_command(ping)
client.add_interaction_command(greet)
client.add_interaction_command(save_message)

client.run(os.environ["DISCORD_TOKEN"])
