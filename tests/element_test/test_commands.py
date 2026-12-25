"""Defining slash commands, subcommands and context menu commands."""

import pytest
from discord.ext import interaction


@interaction.command(description="Manage tags")
async def tag(ctx):
    pass


@tag.subcommand(description="Show a tag")
async def show(ctx, name: str):
    pass


@tag.subcommand_group(description="Manage aliases")
async def alias(ctx):
    pass


@alias.subcommand(description="Add an alias")
async def add(ctx, name: str):
    pass


@interaction.command(name="ping", description="Receive ping")
async def slash(ctx):
    pass


@interaction.user(name="Greet")
async def user_command(ctx):
    pass


@interaction.message(name="Save Message")
async def message_command(ctx):
    pass


NAME_OPTION = {"type": 3, "name": "name", "required": True}


def includes(actual, expected) -> bool:
    """Whether ``actual`` has everything in ``expected``; it may have more fields."""
    if isinstance(expected, dict):
        return all(
            key in actual and includes(actual[key], value)
            for key, value in expected.items()
        )
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(map(includes, actual, expected))
    return actual == expected


@pytest.mark.parametrize(
    "command, expected",
    [
        (slash, {"type": 1, "name": "ping", "description": "Receive ping"}),
        (user_command, {"type": 2, "name": "Greet"}),
        (message_command, {"type": 3, "name": "Save Message"}),
        (
            tag,
            {
                "type": 1,
                "name": "tag",
                "options": [
                    {"type": 1, "name": "show", "options": [NAME_OPTION]},
                    {
                        "type": 2,
                        "name": "alias",
                        "options": [
                            {"type": 1, "name": "add", "options": [NAME_OPTION]}
                        ],
                    },
                ],
            },
        ),
    ],
    ids=["slash", "user", "message", "subcommand and group"],
)
async def test_definition_is_registered(client, mock_discord, command, expected):
    client.add_interaction_command(command, sync_command=True)
    async with mock_discord.run(client):
        await mock_discord.wait_for("POST", "/applications/1/commands")
    (registered,) = mock_discord.commands[None]
    assert includes(registered, expected)


async def nothing(ctx):
    pass


async def with_26_options(ctx, **options):
    pass


@pytest.mark.parametrize(
    "command",
    [
        interaction.command(name="Ping", description="Uppercase")(nothing),
        interaction.command(name="two words", description="Space")(nothing),
        interaction.command(name="a" * 33, description="Long name")(nothing),
        interaction.command(name="ping", description="a" * 101)(nothing),
        interaction.user(name="a" * 33)(nothing),
        interaction.message(name="a" * 33)(nothing),
    ],
    ids=lambda x: f"{x.type.name} {x.name[:10]} {len(x.name)}",
)
async def test_limits_of_discord(client, mock_discord, command):
    async with mock_discord.run(client):
        with pytest.raises(interaction.CommandLimitError):
            await client.register_command(command)
    assert not mock_discord.commands[None]


def test_name_is_taken(client):
    client.add_interaction_command(slash)
    with pytest.raises(interaction.CommandRegistrationError):
        client.add_interaction_command(slash)
