"""Command options from type hints, decorators and Annotated.

Run with ``DISCORD_TOKEN`` set to the token of a test bot.
"""

import os
import typing

import discord
from discord.ext import interaction

intents = discord.Intents.default()
client = interaction.Client(global_sync_command=True, intents=intents)


@interaction.command(name="weather", description="Show the weather")
@interaction.option(
    name="city",
    description="City name",
    choices=[
        interaction.CommandOptionChoice(name="Seoul", value="seoul"),
        interaction.CommandOptionChoice(name="Busan", value="busan"),
    ],
)
@interaction.option(name="days", description="Days", min_value=1, max_value=7)
async def weather(
    ctx: interaction.ApplicationContext,
    place: str,
    days: int = 1,
    channel: discord.TextChannel = None,
):
    await ctx.send(f"{place}: {days} day(s)")


@interaction.command(description="Roll dice")
async def dice(
    ctx: interaction.ApplicationContext,
    sides: typing.Annotated[
        int, interaction.CommandOption(description="Sides", min_value=2)
    ] = 6,
    mention: typing.Optional[interaction.Mentionable] = None,
):
    await ctx.send(f"d{sides} {mention or ''}")


client.add_interaction_command(weather)
client.add_interaction_command(dice)

client.run(os.environ["DISCORD_TOKEN"])
