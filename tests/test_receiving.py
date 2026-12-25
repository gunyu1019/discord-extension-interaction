"""Events that the client dispatches for what discord.py receives."""

import asyncio
import sys

import discord
import pytest
from discord.ext import commands

import discord.ext.interaction as interaction
from discord.ext.interaction.client import ClientBase
from discord.ext.interaction.message import Message
from tests.helpers import (
    MESSAGE_ID,
    feed,
    make_bot_user,
    make_interaction,
    make_message,
    run,
    settle,
)

Type = discord.InteractionType

SLASH = {"id": "1", "name": "ping", "type": 1}
BUTTON = {"custom_id": "button", "component_type": 2}
MODAL = {
    "custom_id": "modal",
    "components": [
        {
            "type": 1,
            "components": [{"type": 4, "custom_id": "text", "value": "value"}],
        }
    ],
}


def receive(client, type, data, **kwargs):
    payload = make_interaction(type, data, **kwargs)
    run(client, feed(client, "INTERACTION_CREATE", payload))


def prepare(client):
    """Make a client that was not built by the fixture usable with ``feed``."""
    client.event_errors = []

    async def on_error(event_method, *args, **kwargs):
        client.event_errors.append(sys.exc_info()[1])

    client.on_error = on_error
    client._connection.user = discord.ClientUser(
        state=client._connection, data=make_bot_user()
    )
    return client


def record_events(client):
    """Record the names of all events dispatched from now on."""
    events = []
    dispatch = client._connection.dispatch

    def recorder(name, *args, **kwargs):
        events.append(name)
        return dispatch(name, *args, **kwargs)

    client._connection.dispatch = recorder
    return events


def add_ping(client, calls):
    @interaction.command(name="ping")
    async def ping(ctx):
        calls.append(ctx)

    client.add_interaction_command(ping, sync_command=False)


# Commands
def test_command_runs_once(client):
    calls = []
    add_ping(client, calls)
    events = record_events(client)
    receive(client, Type.application_command, SLASH)

    assert [type(x) for x in calls] == [interaction.ApplicationContext]
    assert calls[0].is_context
    assert events == [
        "interaction",
        "interaction_command",
        "command_complete",
    ]


def test_command_event_needs_a_command_of_the_type(client):
    add_ping(client, [])
    events = record_events(client)
    receive(client, Type.application_command, {**SLASH, "type": 2, "target_id": "1"})

    assert events == ["interaction"]


def test_entry_point_command_is_ignored(client):
    add_ping(client, [])
    events = record_events(client)
    receive(client, Type.application_command, {**SLASH, "type": 4})

    assert events == ["interaction"]


@pytest.mark.parametrize("kind", [1, 99])
def test_other_interaction_types_are_ignored(client, kind):
    events = record_events(client)
    receive(client, kind, {})

    assert events == ["interaction"]


@pytest.mark.parametrize("decorator, kind", [("user", 2), ("message", 3)])
def test_context_menu_command(client, decorator, kind):
    calls = []

    @getattr(interaction, decorator)(name="menu")
    async def menu(ctx):
        calls.append(ctx.target_id)

    client.add_interaction_command(menu, sync_command=False)
    data = {"id": "1", "name": "menu", "type": kind, "target_id": "5"}
    receive(client, Type.application_command, data)

    assert calls == ["5"]


def test_renamed_option(client):
    calls = []

    @interaction.command(name="ping")
    @interaction.option(name="shown-name")
    async def ping(ctx, parameter: str):
        calls.append(parameter)

    client.add_interaction_command(ping, sync_command=False)
    options = [{"type": 3, "name": "shown-name", "value": "text"}]
    receive(client, Type.application_command, {**SLASH, "options": options})

    assert calls == ["text"]


def test_subcommand_and_subcommand_group(client):
    calls = []

    @interaction.command(name="top")
    async def top(ctx):
        calls.append("top")

    @top.subcommand(name="sub")
    async def sub(ctx, value: int):
        calls.append(("sub", value))

    @top.subcommand_group(name="group")
    async def group(ctx):
        calls.append("group")

    # Same name as the direct subcommand: the group must select its own.
    @group.subcommand(name="sub")
    async def group_sub(ctx, value: int):
        calls.append(("group sub", value))

    client.add_interaction_command(top, sync_command=False)
    selected = {
        "type": 1,
        "name": "sub",
        "options": [{"type": 4, "name": "value", "value": 1}],
    }
    data = {"id": "1", "name": "top", "type": 1}
    receive(client, Type.application_command, {**data, "options": [selected]})
    grouped = {"type": 2, "name": "group", "options": [selected]}
    receive(client, Type.application_command, {**data, "options": [grouped]})

    assert calls == [("sub", 1), ("group sub", 1)]


# Other interactions
def test_component_callback_runs_before_the_event(client):
    order = []

    @interaction.detect_component(custom_id="button")
    async def callback(ctx):
        await asyncio.sleep(0.01)
        order.append("callback")

    async def on_components(ctx):
        order.append("event")

    client.add_detect_component(callback)
    client.add_listener(on_components)
    receive(client, Type.component, BUTTON, message=make_message())

    assert order == ["callback", "event"]


def test_wait_for_component(client):
    async def main():
        waiting = asyncio.ensure_future(client.wait_for_component("button", timeout=1))
        await asyncio.sleep(0)
        payload = make_interaction(Type.component, BUTTON, message=make_message())
        await feed(client, "INTERACTION_CREATE", payload)
        return await waiting

    assert run(client, main()).custom_id == "button"


@pytest.mark.parametrize(
    "kind, data, event",
    [
        (Type.autocomplete, SLASH, "autocomplete"),
        (Type.modal_submit, MODAL, "modal"),
    ],
)
def test_autocomplete_and_modal_events(client, kind, data, event):
    events = record_events(client)
    receive(client, kind, data)

    assert events == ["interaction", event]


# Users' own listeners
def test_user_events_do_not_replace_ours(client):
    commands, seen = [], []
    add_ping(client, commands)

    @client.event
    async def on_interaction(value):
        seen.append(type(value))

    @client.event
    async def on_message(value):
        seen.append(type(value))

    @client.listener()
    async def on_interaction_message(value):
        seen.append(type(value))

    receive(client, Type.application_command, SLASH)
    run(client, feed(client, "MESSAGE_CREATE", make_message()))

    assert len(commands) == 1
    assert seen == [discord.Interaction, discord.Message, Message]


def test_changing_extra_events_does_not_stop_ours(client):
    calls, received = [], []
    add_ping(client, calls)
    client.extra_events.pop("on_message", None)
    client.extra_events.clear()

    @client.listener()
    async def on_interaction_message(message):
        received.append(message.id)

    receive(client, Type.application_command, SLASH)
    run(client, feed(client, "MESSAGE_CREATE", make_message()))

    assert len(calls) == 1
    assert received == [MESSAGE_ID]


def test_subclass_can_use_any_handler_name():
    calls = []

    class Subclass(interaction.Client):
        async def _handle_interaction(self, value):
            raise AssertionError

        async def _handle_message(self, value):
            raise AssertionError

        _handle_ready = _handle_ready_sync = _handle_interaction
        __handle_interaction = __handle_message = __handle_ready = _handle_interaction

    client = prepare(Subclass(intents=discord.Intents.default()))
    add_ping(client, calls)
    receive(client, Type.application_command, SLASH)
    run(client, feed(client, "MESSAGE_CREATE", make_message()))

    assert len(calls) == 1


# discord.ext.commands
class MixedBot(ClientBase, commands.Bot):
    pass


class MixedAutoShardedBot(ClientBase, commands.AutoShardedBot):
    pass


class ReversedBot(commands.Bot, interaction.Client):
    pass


@pytest.mark.parametrize("cls", [MixedBot, MixedAutoShardedBot, ReversedBot])
def test_commands_bot_runs_everything_once(cls):
    calls = []

    class TestBot(cls):
        async def _sync_command_task(self):
            calls.append("sync")

    bot = prepare(
        TestBot(
            command_prefix="!", intents=discord.Intents.default(), help_command=None
        )
    )

    @interaction.command(name="ping")
    async def ping(ctx):
        calls.append("command")

    @interaction.detect_component(custom_id="button")
    async def callback(ctx):
        calls.append("component")

    @bot.listener()
    async def on_message(message):
        calls.append("listener")

    @bot.listener()
    async def on_interaction_message(message):
        calls.append("interaction_message")

    bot.add_interaction_command(ping, sync_command=False)
    bot.add_detect_component(callback)

    receive(bot, Type.application_command, SLASH)
    receive(bot, Type.component, BUTTON, message=make_message())
    run(bot, feed(bot, "MESSAGE_CREATE", make_message()))
    dispatch_ready(bot)

    assert sorted(calls) == [
        "command",
        "component",
        "interaction_message",
        "listener",
        "sync",
    ]


class ClientFirstBot(interaction.Client, commands.Bot):
    pass


def make_client(cls):
    options = {"intents": discord.Intents.default()}
    if issubclass(cls, commands.Bot):
        options.update(command_prefix="!", help_command=None)
    return prepare(cls(**options))


@pytest.mark.parametrize("cls", [interaction.Client, ClientFirstBot, ReversedBot])
def test_command_listener_sees_the_command(cls):
    ran, seen, theirs = [], [], []
    client = make_client(cls)
    add_ping(client, ran)

    @client.listener()
    async def on_interaction_command(ctx):
        seen.append((ctx.is_context, ctx.function))

    @client.listener()
    async def on_command(ctx):
        theirs.append(ctx)

    receive(client, Type.application_command, SLASH)

    assert len(ran) == 1
    assert seen == [(True, ran[0].function)]
    assert theirs == client.event_errors == []


@pytest.mark.parametrize("cls", [interaction.Client, ClientFirstBot, ReversedBot])
def test_command_listener_sees_an_unknown_command(cls):
    ran, seen = [], []
    client = make_client(cls)
    add_ping(client, ran)

    @client.listener()
    async def on_interaction_command(ctx):
        seen.append(ctx.is_context)

    events = record_events(client)
    receive(client, Type.application_command, {**SLASH, "name": "nobody"})

    assert seen == [False]
    assert "command_complete" not in events
    assert ran == []


@pytest.mark.parametrize("kind", [Type.application_command, Type.autocomplete])
@pytest.mark.parametrize("cls", [MixedBot, MixedAutoShardedBot, ReversedBot])
def test_command_tree_does_not_get_our_commands(cls, kind):
    failed, ran = [], []

    class Tree(discord.app_commands.CommandTree):
        async def on_error(self, value, error):
            failed.append(error.name)

    bot = prepare(
        cls(
            command_prefix="!",
            intents=discord.Intents.default(),
            help_command=None,
            tree_cls=Tree,
        )
    )
    add_ping(bot, ran)

    @bot.tree.command(name="theirs")
    async def theirs(value: discord.Interaction):
        ran.append("theirs")

    receive(bot, kind, SLASH)
    assert failed == []

    receive(bot, kind, {**SLASH, "name": "nobody"})
    assert failed == ["nobody"]

    if kind is Type.application_command:
        receive(bot, kind, {**SLASH, "name": "theirs"})
        assert len(ran) == 2 and ran[1] == "theirs"
    assert bot._connection._command_tree is bot.tree


def test_command_tree_keeps_a_command_of_the_same_name():
    ran = []
    bot = prepare(
        MixedBot(
            command_prefix="!", intents=discord.Intents.default(), help_command=None
        )
    )
    add_ping(bot, ran)

    @bot.tree.command(name="ping")
    async def ping(value: discord.Interaction):
        ran.append("tree")

    receive(bot, Type.application_command, SLASH)

    assert len(ran) == 2 and "tree" in ran


# Messages
@pytest.fixture
def built(monkeypatch):
    """The messages that were converted."""
    built = []
    original = Message.from_message.__func__

    def from_message(cls, message, data=None):
        built.append(message.id)
        return original(cls, message, data)

    monkeypatch.setattr(Message, "from_message", classmethod(from_message))
    return built


def test_message_is_not_built_without_a_listener(client, built):
    events = record_events(client)
    run(client, feed(client, "MESSAGE_CREATE", make_message()))

    assert built == []
    assert events == ["message"]


def test_message_is_not_built_after_the_listener_is_removed(client, built):
    async def on_interaction_message(message):
        pass

    client.add_listener(on_interaction_message)
    client.remove_listener(on_interaction_message, "on_interaction_message")
    run(client, feed(client, "MESSAGE_CREATE", make_message()))

    assert built == []


@pytest.mark.parametrize("how", ["event", "listen"])
def test_message_event(client, built, how):
    received = []

    async def on_interaction_message(message):
        received.append(message)

    if how == "event":
        client.event(on_interaction_message)
    else:
        client.add_listener(on_interaction_message)
    run(client, feed(client, "MESSAGE_CREATE", make_message()))

    assert [type(x) for x in received] == [Message]
    assert received[0].id == MESSAGE_ID
    assert built == [MESSAGE_ID]


def test_message_wait_for(client):
    async def main():
        waiting = asyncio.ensure_future(
            client.wait_for("interaction_message", timeout=1)
        )
        await asyncio.sleep(0)
        await feed(client, "MESSAGE_CREATE", make_message())
        return await waiting

    assert isinstance(run(client, main()), Message)


# Ready
def dispatch_ready(client):
    async def main():
        client.dispatch("ready")
        await settle()

    run(client, main())


@pytest.mark.parametrize("override", ["none", "event", "subclass"])
def test_ready_syncs_once(override):
    calls = []

    class Client(interaction.Client):
        async def _sync_command_task(self):
            calls.append("sync")

    class Overriding(Client):
        async def on_ready(self):
            calls.append("user")

    client = (Overriding if override == "subclass" else Client)()
    if override == "event":

        @client.event
        async def on_ready():
            calls.append("user")

    dispatch_ready(client)

    expected = ["sync"] if override == "none" else ["sync", "user"]
    assert sorted(calls) == expected


# Raw gateway events
@pytest.mark.parametrize("enabled", [True, False])
def test_debug_events_follow_the_option(enabled):
    options = {"enable_debug_events": True} if enabled else {}
    client = interaction.Client(**options)

    assert client._enable_debug_events is enabled
    assert not hasattr(client, "on_socket_raw_receive")


def test_auto_sharded_client():
    client = prepare(interaction.AutoShardedClient(intents=discord.Intents.default()))
    calls = []
    add_ping(client, calls)
    receive(client, Type.application_command, SLASH)

    assert len(calls) == 1
