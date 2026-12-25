"""Error events of commands and components, and calling subcommands of a cog."""

import discord
import pytest
from discord.ext import commands

import discord.ext.interaction as interaction
from tests.helpers import (
    add_guild,
    feed,
    make_guild,
    make_interaction,
    make_message,
    run,
)

Type = discord.InteractionType


@pytest.fixture
def errors(client):
    """The error events with their exceptions, in dispatch order."""
    errors = []
    dispatch = client._connection.dispatch

    def recorder(name, *args, **kwargs):
        if name.endswith("_error"):
            errors.append((name, args[1]))
        return dispatch(name, *args, **kwargs)

    client._connection.dispatch = recorder
    return errors


async def receive(client, type, data, **kwargs):
    guild = make_guild(owner_id="1")
    add_guild(client, guild)
    payload = make_interaction(type, data, guild=guild, **kwargs)
    await feed(client, "INTERACTION_CREATE", payload)


@pytest.mark.parametrize(
    "raised", [commands.CheckFailure(), ValueError(), commands.CommandError()]
)
def test_command_error_events(client, errors, raised):
    called = []

    @interaction.command(name="ping")
    async def ping(ctx):
        called.append(ctx)
        raise raised

    client.add_interaction_command(ping, sync_command=False)
    data = {"id": "1", "name": "ping", "type": 1}
    # process_interaction() raises the error again after the event.
    with pytest.raises(type(raised)):
        run(client, receive(client, Type.application_command, data))

    assert errors == [("interaction_command_error", raised)]
    assert len(called) == 1


@pytest.mark.parametrize(
    "raised", [commands.CheckFailure(), ValueError(), commands.CommandError()]
)
def test_component_error_events(client, errors, raised):
    cancelled = []

    @interaction.detect_component(custom_id="button")
    async def button(ctx):
        raise raised

    @client.listener()
    async def on_components_cancelled(ctx):
        cancelled.append(ctx)

    client.add_detect_component(button)
    data = {"custom_id": "button", "component_type": 2}
    # The error reaches on_error after the event.
    with pytest.raises(type(raised)) as info:
        run(client, receive(client, Type.component, data, message=make_message()))

    assert info.value is raised
    assert errors == [("component_error", raised)]
    assert cancelled == []


@pytest.mark.parametrize("kind", ["command", "component"])
def test_global_check_failure(client, errors, kind):
    async def reject(ctx):
        return False

    client.can_run = reject

    async def callback(ctx):
        raise AssertionError("The check rejected this")

    if kind == "command":
        client.add_interaction_command(
            interaction.command(name="ping")(callback), sync_command=False
        )
        data = {"id": "1", "name": "ping", "type": 1}
        with pytest.raises(commands.CheckFailure):
            run(client, receive(client, Type.application_command, data))
        expected = ["interaction_command_error"]
    else:
        client.add_detect_component(
            interaction.detect_component(custom_id="button")(callback)
        )
        data = {"custom_id": "button", "component_type": 2}
        run(client, receive(client, Type.component, data, message=make_message()))
        expected = ["component_permission_error"]

    assert [name for name, _ in errors] == expected


# Cogs
class Cog:
    def __init__(self):
        self.calls = []

    @interaction.command(name="top")
    async def top(self, ctx):
        pass

    @top.subcommand(name="sub")
    async def sub(self, ctx, value: int):
        self.calls.append(("sub", ctx, value))

    @top.subcommand_group(name="group")
    async def group(self, ctx):
        pass

    @group.subcommand(name="first")
    async def first(self, ctx, value: int):
        self.calls.append(("first", ctx, value))

    @group.subcommand(name="second")
    async def second(self, ctx, value: int):
        self.calls.append(("second", ctx, value))


@pytest.mark.parametrize("name", ["sub", "first", "second"])
def test_subcommand_in_a_cog(client, name):
    cog = Cog()
    client.add_interaction_cog(cog)
    option = {
        "type": 1,
        "name": name,
        "options": [{"type": 4, "name": "value", "value": 1}],
    }
    if name != "sub":
        option = {"type": 2, "name": "group", "options": [option]}
    data = {"id": "1", "name": "top", "type": 1, "options": [option]}
    run(client, receive(client, Type.application_command, data))

    [(called, ctx, value)] = cog.calls
    assert (called, value) == (name, 1)
    assert ctx.parents is cog
    assert ctx.function is getattr(cog, name)
