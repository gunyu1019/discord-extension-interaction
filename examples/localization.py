"""Localized names, descriptions and functions.

Run with ``DISCORD_TOKEN`` set to the token of a test bot.
"""

import os

import discord
from discord.ext import interaction

intents = discord.Intents.default()
client = interaction.Client(global_sync_command=True, intents=intents)


@interaction.command(description="Greet")
@interaction.option(
    name="name",
    description="Your name",
    name_localizations={discord.Locale.korean: "이름"},
    description_localizations={discord.Locale.korean: "이름을 입력하세요"},
)
async def greet(ctx: interaction.ApplicationContext, name: str):
    await ctx.send(f"Hello, {name}")


@greet.localization(discord.Locale.korean, name="인사", description="인사합니다")
async def greet_korean(ctx: interaction.ApplicationContext, name: str):
    await ctx.send(f"안녕하세요, {name}님")


@greet.localization(discord.Locale.japanese, name="挨拶", description="挨拶します")
async def greet_japanese(ctx: interaction.ApplicationContext):
    pass  # An empty body calls greet().


client.add_interaction_command(greet)

client.run(os.environ["DISCORD_TOKEN"])
