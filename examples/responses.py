"""Deferring, follow-up messages, editing and polls.

Run with ``DISCORD_TOKEN`` set to the token of a test bot.
"""

import datetime
import io
import os

import discord
from discord.ext import interaction

intents = discord.Intents.default()
client = interaction.Client(global_sync_command=True, intents=intents)


@interaction.command(description="Create a report")
async def report(ctx: interaction.ApplicationContext):
    await ctx.defer()  # For work that takes longer than 3 seconds.
    await ctx.send("The report.", file=discord.File(io.BytesIO(b"report"), "a.txt"))
    followup = await ctx.send("Only you see this.", hidden=True)
    await ctx.edit(followup.id, content="Edited.")
    await ctx.delete(followup.id)


@interaction.command(description="Start a poll")
async def lunch(ctx: interaction.ApplicationContext):
    poll = discord.Poll(question="Lunch?", duration=datetime.timedelta(hours=24))
    poll.add_answer(text="Rice")
    poll.add_answer(text="Noodles")
    await ctx.send(poll=poll, silent=True)


client.add_interaction_command(report)
client.add_interaction_command(lunch)

client.run(os.environ["DISCORD_TOKEN"])
