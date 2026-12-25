"""Autocomplete with a handler of the command or the global event.

Run with ``DISCORD_TOKEN`` set to the token of a test bot.
"""

import os

import discord
from discord.ext import interaction

intents = discord.Intents.default()
client = interaction.Client(global_sync_command=True, intents=intents)


@interaction.command(description="AutoComplete Test Command")
@interaction.option(name="fruit", description="A fruit", autocomplete=True)
@interaction.option(name="color", description="A color", autocomplete=True)
async def autocomplete(ctx: interaction.ApplicationContext, fruit: str, color: str):
    await ctx.send(f"You picked {fruit} and {color}!")


@autocomplete.autocomplete(option_name="fruit")
async def autocomplete_fruit(ctx: interaction.AutocompleteContext):
    # A returned list is sent for you. ctx.autocomplete() works too.
    return [
        interaction.CommandOptionChoice(name=name, value=name)
        for name in ("apple", "banana", "cherry")
        if name.startswith(ctx.options.get("fruit", ""))
    ]


@client.listener()
async def on_autocomplete(ctx: interaction.AutocompleteContext):
    # Only for focused options without a handler of their own.
    await ctx.autocomplete(
        choices=[interaction.CommandOptionChoice(name="Red", value="red")]
    )


client.add_interaction_command(autocomplete)

client.run(os.environ["DISCORD_TOKEN"])
