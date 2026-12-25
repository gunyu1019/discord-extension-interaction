"""Defining and registering cogs."""

import discord
import pytest
from discord.ext import interaction

from ..mock_discord import command, component


class General:
    greeting = "Hello"

    @interaction.command(description="Say hello")
    async def hello(self, ctx):
        await ctx.send(self.greeting)

    @interaction.command(description="Group")
    async def group(self, ctx):
        pass

    @group.subcommand(description="Say bye")
    async def bye(self, ctx):
        await ctx.send(f"{self.greeting} and bye")

    @interaction.detect_component(custom_id="button")
    async def button(self, ctx):
        await ctx.send(f"{self.greeting} from the button")

    @interaction.listener()
    async def on_ready(self):
        pass


async def test_everything_in_a_cog_runs_with_self(client, mock_discord):
    client.add_interaction_cog(General())
    assert "on_ready" in client.extra_events
    async with mock_discord.run(client):
        for payload, content in (
            (command("hello"), "Hello"),
            (command("group", {"name": "bye", "type": 1}), "Hello and bye"),
            (component("button"), "Hello from the button"),
        ):
            response = await mock_discord.interact(payload)
            assert response["data"]["content"] == content


def test_remove_cog(client):
    client.add_interaction_cog(General())
    client.remove_interaction_cog("General")
    assert not client.cog and not client.get_detect_component()
    assert "on_ready" not in client.extra_events
    client.add_interaction_cog(General())  # The names are free again.


def test_invalid_cog(client):
    class WrongScope(General):
        scope = "guild"

    with pytest.raises(TypeError):
        client.add_interaction_cog(General)
    with pytest.raises(TypeError):
        client.add_interaction_cog(WrongScope())
    client.add_interaction_cog(General())
    with pytest.raises(discord.ClientException):
        client.add_interaction_cog(General())


def test_failing_cog_leaves_nothing_behind(client):
    class Other:
        @interaction.command(description="Free name")
        async def a_free_name(self, ctx):
            pass

        @interaction.command(description="Taken name")
        async def hello(self, ctx):
            pass

    client.add_interaction_cog(General())
    with pytest.raises(interaction.CommandRegistrationError):
        client.add_interaction_cog(Other())
    assert list(client.cog) == ["General"]
    assert "a_free_name" not in [x.name for x in client.get_interaction()]
