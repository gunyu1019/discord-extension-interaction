"""Who sees a command, and where.

Run with ``DISCORD_TOKEN`` set to the token of a test bot.
"""

import os

import discord
from discord.ext import interaction

intents = discord.Intents.default()
client = interaction.Client(global_sync_command=True, intents=intents)


@interaction.command(description="Ban a member")
@interaction.permission.guild_only()
@interaction.permission.has_permission(ban_members=True)
async def ban(ctx: interaction.ApplicationContext, member: discord.Member):
    if not ctx.app_permissions.ban_members:
        await ctx.send("I may not ban members here.", hidden=True)
        return
    await member.ban()
    await ctx.send(f"Banned {member}.", hidden=True)


@interaction.command(description="Personal note", name="note")
@interaction.permission.install(guild=False)  # installed by a user only
@interaction.permission.context()  # guilds, the bot's DM and private channels
async def note(ctx: interaction.ApplicationContext, text: str):
    await ctx.send(text, hidden=True)


@interaction.command(description="Age-restricted command")
@interaction.permission.nsfw()
@interaction.permission.context(private=False)
async def adult(ctx: interaction.ApplicationContext):
    await ctx.send("Age-restricted.")


@interaction.detect_component(custom_id="delete_message")
async def delete_message(ctx: interaction.ComponentsContext):
    # Components have no permissions on Discord: check them yourself.
    if not ctx.permissions.manage_messages:
        await ctx.send("You need Manage Messages.", hidden=True)
        return
    await ctx.update(content="Deleted.", components=[])


client.add_interaction_command(ban)
client.add_interaction_command(note)
client.add_interaction_command(adult)
client.add_detect_component(delete_message)

client.run(os.environ["DISCORD_TOKEN"])
