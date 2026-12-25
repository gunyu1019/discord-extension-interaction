"""Synchronizing the registered commands at Discord with those in the code."""

import pytest
from discord.ext import interaction

COMMANDS = "/applications/1/commands"


def registered(id: str, name: str) -> dict:
    """A command as Discord has it."""
    return {
        "id": id,
        "application_id": "1",
        "version": "1",
        "type": 1,
        "name": name,
        "description": "Ping",
    }


async def synchronize(client, mock_discord, description: str = "Ping") -> list[tuple]:
    """Connect a client that has the command ``ping``; return what it changed."""

    @interaction.command(name="ping", description=description)
    async def ping(ctx):
        pass

    client.add_interaction_command(ping, sync_command=True)
    async with mock_discord.run(client):
        await mock_discord.wait_for("GET", COMMANDS)
        # Only one synchronization runs at a time, so the first one is finished then.
        await client.plan_sync_commands()
    return [
        (x.method, x.path)
        for x in mock_discord.requests
        if x.path.startswith(COMMANDS) and x.method != "GET"
    ]


@pytest.mark.parametrize(
    "description, changes",
    [("Ping", []), ("New text", [("PATCH", f"{COMMANDS}/5")])],
    ids=["same", "different"],
)
async def test_only_differences_are_sent(client, mock_discord, description, changes):
    mock_discord.commands[None] = [registered("5", "ping"), registered("6", "other")]
    assert await synchronize(client, mock_discord, description) == changes
    ping, other = mock_discord.commands[None]
    assert ping["description"] == description
    # Without global_sync_command, commands that are not in the code are kept.
    assert other == registered("6", "other")


async def test_global_sync_deletes_unknown_commands(client, mock_discord):
    client.global_sync_command = True
    mock_discord.commands[None] = [registered("5", "ping"), registered("6", "other")]
    assert await synchronize(client, mock_discord) == [("DELETE", f"{COMMANDS}/6")]
