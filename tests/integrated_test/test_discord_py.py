"""discord.py and this package in one client: neither of them disturbs the other."""

import asyncio
import logging

import discord
from discord import app_commands
from discord.ext import interaction

from ..mock_discord import autocomplete, command, component, message, modal, option


async def no_delay(shard_id, *, initial=False):
    """Replaces ``before_identify_hook``, which waits for 5 seconds."""


async def test_command_tree(client, mock_discord, caplog):
    tree = app_commands.CommandTree(client)

    @tree.command(description="A command of discord.py")
    async def native(received: discord.Interaction, text: str):
        await received.response.send_message(f"discord.py {text}")

    @native.autocomplete("text")
    async def complete(received: discord.Interaction, current: str):
        return [app_commands.Choice(name=current, value=current)]

    @interaction.command(description="A command of this package")
    async def ours(ctx):
        await ctx.send("interaction")

    client.add_interaction_command(ours)
    async with mock_discord.run(client):
        response = await mock_discord.interact(command("native", option("text", "a")))
        assert response["data"]["content"] == "discord.py a"
        response = await mock_discord.interact(
            autocomplete("native", option("text", "b", focused=True))
        )
        assert response["data"]["choices"] == [{"name": "b", "value": "b"}]
        response = await mock_discord.interact(command("ours"))
        assert response["data"]["content"] == "interaction"
    # The tree reports a command that it does not know as an error.
    assert not [x for x in caplog.records if x.levelno >= logging.ERROR]


async def test_views(client, mock_discord):
    sent = asyncio.Queue()
    cancelled = []

    class Panel(discord.ui.View):
        @discord.ui.button(label="View", custom_id="view")
        async def press(self, received: discord.Interaction, button):
            await received.response.send_message("View")

    class Vote(discord.ui.DynamicItem[discord.ui.Button], template=r"vote:\d+"):
        @classmethod
        async def from_custom_id(cls, received, item, match):
            return cls(item)

        async def callback(self, received: discord.Interaction):
            await received.response.send_message("DynamicItem")

    @interaction.command(description="Send a View")
    async def panel(ctx):
        response = ctx.interaction.response
        await sent.put(await response.send_message("Panel", view=Panel()))

    @interaction.detect_component(custom_id="ours")
    async def ours(ctx):
        await ctx.send("detect_component")

    @client.listener()
    async def on_components_cancelled(ctx):
        cancelled.append(ctx.custom_id)
        await ctx.send("cancelled")

    client.add_interaction_command(panel)
    client.add_detect_component(ours)
    client.add_dynamic_items(Vote)
    async with mock_discord.run(client):
        await mock_discord.interact(command("panel"))
        message_id = (await sent.get()).message_id
        for custom_id, receiver in (
            ("view", "View"),
            ("vote:1", "DynamicItem"),
            ("ours", "detect_component"),
            ("other", "cancelled"),
        ):
            button = {"type": 2, "style": 1, "label": "Button", "custom_id": custom_id}
            rows = [{"type": 1, "components": [button]}]
            click = component(custom_id)
            click["message"] = message("Panel", message_id, components=rows)
            response = await mock_discord.interact(click)
            assert response["data"]["content"] == receiver
    assert cancelled == ["other"]


async def test_modals(client, mock_discord):
    """``on_modal`` only gets what nobody else handles."""
    unhandled = []

    class Survey(discord.ui.Modal, title="Survey"):
        name = discord.ui.TextInput(label="Name", custom_id="name")

        async def on_submit(self, received: discord.Interaction):
            await received.response.send_message(f"discord.py {self.name}")

    @interaction.command(description="Open a modal")
    async def survey(ctx):
        await ctx.interaction.response.send_modal(Survey(custom_id="native"))

    @interaction.detect_modal(custom_id="ours")
    async def ours(ctx):
        await ctx.send("detect_modal")

    @client.listener()
    async def on_modal(ctx):
        unhandled.append(ctx.custom_id)
        await ctx.send("on_modal")

    client.add_interaction_command(survey)
    client.add_detect_modal(ours)
    name = {"type": 4, "id": 2, "custom_id": "name", "value": "tester"}
    async with mock_discord.run(client):
        response = await mock_discord.interact(command("survey"))
        assert response["data"]["custom_id"] == "native"
        for custom_id, receiver in (
            ("native", "discord.py tester"),
            ("ours", "detect_modal"),
            ("other", "on_modal"),
        ):
            response = await mock_discord.interact(modal(custom_id, name))
            assert response["data"]["content"] == receiver
    assert unhandled == ["other"]


async def test_synchronization_with_a_command_tree(client, mock_discord):
    """The commands of the tree are kept if it is synchronized first."""
    tree = app_commands.CommandTree(client)

    @tree.command(description="A command of discord.py")
    async def native(received: discord.Interaction):
        pass

    @interaction.command(description="A command of this package", sync_command=True)
    async def ours(ctx):
        pass

    client.add_setup_hook(tree.sync)
    client.add_interaction_command(ours)
    async with mock_discord.run(client):
        await mock_discord.wait_for("POST", "/applications/1/commands")
    assert [x["name"] for x in mock_discord.commands[None]] == ["native", "ours"]


async def test_new_session(client, mock_discord):
    """Another READY does not synchronize again, and commands still run."""
    ready = asyncio.Queue()

    @interaction.command(description="Ping", sync_command=True)
    async def ping(ctx):
        await ctx.send("Pong")

    @client.listener()
    async def on_ready():
        await ready.put(None)

    client.before_identify_hook = no_delay
    client.add_interaction_command(ping)
    async with mock_discord.run(client):
        await ready.get()
        await mock_discord.wait_for("POST", "/applications/1/commands")
        await mock_discord.invalidate_session()
        await ready.get()
        response = await mock_discord.interact(command("ping"))
    assert response["data"]["content"] == "Pong"
    requests = [x.method for x in mock_discord.requests if x.path.endswith("/commands")]
    assert requests == ["GET", "POST"]


async def test_shards(mock_discord):
    """The client synchronizes once, not once for each shard."""
    client = interaction.AutoShardedClient(shard_count=2, guild_ready_timeout=0)

    @interaction.command(description="Ping", sync_command=True)
    async def ping(ctx):
        await ctx.send("Pong")

    client.before_identify_hook = no_delay
    client.add_interaction_command(ping)
    async with mock_discord.run(client):
        assert set(client.shards) == {0, 1}
        await mock_discord.wait_for("POST", "/applications/1/commands")
        response = await mock_discord.interact(command("ping"))
    assert response["data"]["content"] == "Pong"
    requests = [x.method for x in mock_discord.requests if x.path.endswith("/commands")]
    assert requests == ["GET", "POST"]
