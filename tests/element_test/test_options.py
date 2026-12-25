"""Defining the options of a command."""

import typing

import discord
import pytest
from discord.ext import interaction


def options_of(function, *options) -> list[dict]:
    """The options that are sent to Discord for a function."""
    for option in options:
        function = option(function)
    command = interaction.command(name="test", description="Test")(function)
    interaction.Client().add_interaction_command(command)
    return command.to_register_dict()["options"]


@pytest.mark.parametrize(
    "hint, type_id",
    [
        (str, 3),
        (int, 4),
        (bool, 5),
        (discord.User, 6),
        (discord.Member, 6),
        (discord.TextChannel, 7),
        (discord.Role, 8),
        (interaction.Mentionable, 9),
        (float, 10),
        (discord.Attachment, 11),
    ],
)
def test_type_hint(hint, type_id):
    async def function(ctx, value: hint):
        pass

    (option,) = options_of(function)
    assert (option["type"], option["name"]) == (type_id, "value")
    assert option["required"] is True


def test_optional_options():
    async def function(ctx, a: typing.Optional[str], b: int = 1):
        pass

    assert [x.get("required", False) for x in options_of(function)] == [False, False]


def test_option_decorator():
    async def function(ctx, place: str, days: int = 1):
        pass

    city, days = options_of(
        function,
        interaction.option(name="days", description="Days", min_value=1, max_value=7),
        interaction.option(
            name="city",
            description="City name",
            choices=[interaction.CommandOptionChoice(name="Seoul", value="seoul")],
        ),
    )
    assert (city["name"], city["description"]) == ("city", "City name")
    assert [(x["name"], x["value"]) for x in city["choices"]] == [("Seoul", "seoul")]
    assert (days["min_value"], days["max_value"]) == (1, 7)


def test_literal_annotated_and_channel_hints():
    async def function(
        ctx,
        size: typing.Literal["S", "L"],
        name: typing.Annotated[str, interaction.CommandOption(max_length=5)],
        channel: discord.VoiceChannel,
    ):
        pass

    size, name, channel = options_of(function)
    assert [x["value"] for x in size["choices"]] == ["S", "L"]
    assert name["max_length"] == 5
    assert channel["channel_types"] == [discord.ChannelType.voice.value]


CHOICE = interaction.CommandOptionChoice(name="A", value="a")


@pytest.mark.parametrize(
    "hint, options",
    [
        (dict, [{}]),
        (str, [{"min_value": 1}]),
        (int, [{"max_length": 5}]),
        (bool, [{"choices": [CHOICE]}]),
        (str, [{"choices": [CHOICE], "autocomplete": True}]),
        (str, [{"name": "a"}, {"name": "b"}]),
    ],
    ids=[
        "type",
        "value range of str",
        "length of int",
        "choices of bool",
        "choices and autocomplete",
        "more options than parameters",
    ],
)
def test_invalid_option(hint, options):
    async def function(ctx, value: hint):
        pass

    with pytest.raises(TypeError):
        options_of(function, *(interaction.option(**x) for x in options))


@pytest.mark.parametrize(
    "arguments",
    [{"min_length": -1}, {"max_length": 6001}, {"file_types": ["pdf"]}],
    ids=str,
)
def test_invalid_argument(arguments):
    with pytest.raises(ValueError):
        interaction.option(**arguments)
