"""Autocomplete requests that arrive over the gateway."""

import pytest
from discord.ext import interaction

from ..mock_discord import autocomplete, option

FRUITS = ("apple", "apricot", "banana")


@pytest.fixture
def pick(client) -> interaction.Command:
    @interaction.command(description="Pick a fruit")
    @interaction.option(name="fruit", description="Fruit", autocomplete=True)
    @interaction.option(name="color", description="Color", autocomplete=True)
    async def pick(ctx, fruit: str, color: str = None):
        pass

    client.add_interaction_command(pick)
    return pick


def typed(name: str, value: str) -> dict:
    return autocomplete("pick", option(name, value, focused=True))


async def test_choices_of_the_handler(client, mock_discord, pick):
    @pick.autocomplete(option_name="fruit")
    async def complete(ctx):
        return [x for x in FRUITS if x.startswith(ctx.options["fruit"])]

    async with mock_discord.run(client):
        response = await mock_discord.interact(typed("fruit", "ap"))
    assert response["type"] == 8
    choices = [(x["name"], x["value"]) for x in response["data"]["choices"]]
    assert choices == [("apple", "apple"), ("apricot", "apricot")]


async def test_event_for_an_option_without_a_handler(client, mock_discord, pick):
    @pick.autocomplete(option_name="fruit")
    async def complete(ctx):
        raise AssertionError("This is the handler of another option.")

    @client.listener()
    async def on_autocomplete(ctx):
        await ctx.autocomplete([interaction.CommandOptionChoice("Red", "red")])

    async with mock_discord.run(client):
        response = await mock_discord.interact(typed("color", "r"))
    assert [x["value"] for x in response["data"]["choices"]] == ["red"]


async def test_subcommand(client, mock_discord):
    @interaction.command(description="Fruits")
    async def fruit(ctx):
        pass

    @fruit.subcommand(description="Eat")
    @interaction.option(name="name", description="Name", autocomplete=True)
    async def eat(ctx, name: str):
        pass

    @eat.autocomplete(option_name="name")
    async def complete(ctx):
        return FRUITS

    client.add_interaction_command(fruit)
    async with mock_discord.run(client):
        focused = option("name", "", focused=True)
        response = await mock_discord.interact(
            autocomplete("fruit", option("eat", [focused], type=1))
        )
    assert len(response["data"]["choices"]) == 3


async def test_handler_of_an_unknown_option(pick):
    with pytest.raises(TypeError):

        @pick.autocomplete(option_name="unknown")
        async def complete(ctx):
            pass
