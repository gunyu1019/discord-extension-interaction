"""Translated names, descriptions and functions of commands."""

import discord
import pytest
from discord.ext import interaction

from ..mock_discord import command, option


def make_greet() -> interaction.Command:
    @interaction.command(description="Greet")
    @interaction.option(
        name="name",
        description="Your name",
        name_localizations={discord.Locale.korean: "이름"},
    )
    async def greet(ctx, name: str):
        await ctx.send(f"Hello, {name}")

    return greet


def test_definition(client):
    greet = make_greet()

    @greet.localization(discord.Locale.korean, name="인사", description="인사합니다")
    async def greet_korean(ctx, name: str):
        pass

    client.add_interaction_command(greet)
    data = greet.to_register_dict()
    assert data["name_localizations"] == {"ko": "인사"}
    assert data["description_localizations"] == {"ko": "인사합니다"}
    assert data["options"][0]["name_localizations"] == {"ko": "이름"}


@pytest.mark.parametrize(
    "locale, content",
    [("en-US", "Hello, Kim"), ("ko", "안녕하세요, Kim"), ("ja", "Hello, Kim")],
)
async def test_function_of_the_language_runs(client, mock_discord, locale, content):
    greet = make_greet()

    @greet.localization(discord.Locale.korean, name="인사")
    async def greet_korean(ctx, name: str):
        await ctx.send(f"안녕하세요, {name}")

    @greet.localization(discord.Locale.japanese, name="挨拶")
    async def greet_japanese(ctx):
        pass  # An empty body calls greet().

    client.add_interaction_command(greet)
    async with mock_discord.run(client):
        response = await mock_discord.interact(
            command("greet", option("name", "Kim"), locale=locale)
        )
    assert response["data"]["content"] == content


@pytest.mark.parametrize(
    "locale, name",
    [("xx", "name"), ("fr", "Majuscule"), ("fr", "deux mots"), ("fr", "a" * 33)],
)
def test_invalid_localization(locale, name):
    with pytest.raises(ValueError):

        @make_greet().localization(locale, name=name)
        async def translated(ctx):
            pass


def test_function_with_an_unknown_parameter(client):
    greet = make_greet()
    with pytest.raises(TypeError):

        @greet.localization("fr", name="saluer")
        async def translated(ctx, nom: str):
            await ctx.send(nom)

        client.add_interaction_command(greet)
