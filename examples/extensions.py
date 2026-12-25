"""Extensions: load, reload and unload while the bot runs.

Run with ``DISCORD_TOKEN`` set to the token of a test bot.
"""

import os

import discord
from discord.ext import interaction

intents = discord.Intents.default()
client = interaction.Client(global_sync_command=True, intents=intents)


@client.multiple_setup_hook()
async def prepare():
    print("ready to connect")


@interaction.command(description="Reload or unload the general extension")
async def extension(ctx: interaction.ApplicationContext, unload: bool = False):
    if not await client.is_owner(ctx.author):
        await ctx.send("Owner only.", hidden=True)
        return
    if unload:
        client.unload_extension("cogs.general")
    else:
        client.reload_extension("cogs.general")
    await ctx.send("Done.", hidden=True)


client.load_extension("cogs.general")  # or client.load_extensions("cogs")
client.add_interaction_command(extension)

client.run(os.environ["DISCORD_TOKEN"])
