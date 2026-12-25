import asyncio

import discord
import pytest
from discord.ext import commands as ext_commands

import discord.ext.interaction as interaction
from discord.ext.interaction import ActivityCommand, ActivityHandler
from discord.ext.interaction.commands import from_payload
from discord.ext.interaction.interaction import create_context

from tests.fake_commands import install, payload
from tests.helpers import (
    add_guild,
    feed,
    make_autocomplete_interaction,
    make_component_interaction,
    make_interaction,
    make_modal_interaction,
    record_http,
    run,
    settle,
)

ENTRY = discord.InteractionType.application_command
CALLBACK = {
    "interaction": {
        "id": "300000000000000002",
        "type": 2,
        "activity_instance_id": "instance",
    },
    "resource": {"type": 12, "activity_instance": {"id": "instance"}},
}


def activity(**kwargs):
    kwargs.setdefault("description", "Open the Activity")
    return ActivityCommand(kwargs.pop("name", "launch"), **kwargs)


async def noop(ctx):
    pass


def invoke(client, name="launch"):
    data = {"id": "1", "name": name, "type": 4}

    async def main():
        await feed(client, "INTERACTION_CREATE", make_interaction(ENTRY, data))

    run(client, main())


def listen(client, *names):
    events = []
    for name in names:

        async def listener(*args, _name=name):
            events.append((_name, args))

        client.add_listener(listener, f"on_{name}")
    return events


# The command itself
def test_payload():
    command = activity(
        default_member_permissions=8,
        nsfw=True,
        contexts=[0],
        integration_types=[1],
        name_localizations={discord.Locale.korean: "실행"},
        description_localizations={"ko": "열기"},
    )

    assert command.to_register_dict() == {
        "name": "launch",
        "type": 4,
        "description": "Open the Activity",
        "handler": 1,
        "default_member_permissions": "8",
        "nsfw": True,
        "contexts": [0],
        "integration_types": [1],
        "name_localizations": {"ko": "실행"},
        "description_localizations": {"ko": "열기"},
    }


def test_from_payload_and_equality():
    local = activity(name_localizations={"ko": "실행"})
    data = payload(
        5,
        "launch",
        type=4,
        description="Open the Activity",
        handler=1,
        name_localizations={"ko": "실행"},
    )
    remote = from_payload(data)

    assert isinstance(remote, ActivityCommand)
    assert (remote.id, remote.handler) == ("5", ActivityHandler.APP_HANDLER)
    assert local == remote and remote == local
    for change in (
        {"handler": 2},
        {"name_localizations": {"ko": "다른"}},
        {"description_localizations": {"ko": "열기"}},
    ):
        assert from_payload({**data, **change}) != local


def test_cannot_be_a_guild_command():
    with pytest.raises(TypeError):
        activity().to_guild_register_dict()


# Registration
def test_add_get_delete(client):
    command = activity()
    client.add_activity_command(command, noop)

    assert client.get_interaction() == [command]
    client.delete_interaction(command)
    assert client.get_interaction() == []
    client.add_activity_command(command, noop)
    assert client.get_interaction() == [command]


@pytest.mark.parametrize(
    "handler, callback",
    [
        (ActivityHandler.APP_HANDLER, None),
        (ActivityHandler.APP_HANDLER, lambda ctx: None),
        (ActivityHandler.DISCORD_LAUNCH_ACTIVITY, noop),
    ],
)
def test_callback_has_to_fit_the_handler(client, handler, callback):
    with pytest.raises(TypeError):
        client.add_activity_command(activity(handler=handler), callback)
    assert client.get_interaction() == []


def test_discord_handled_command_needs_no_callback(client):
    client.add_activity_command(
        activity(handler=ActivityHandler.DISCORD_LAUNCH_ACTIVITY)
    )
    assert len(client.get_interaction()) == 1


def test_only_one_per_client(client):
    client.add_activity_command(activity(), noop)
    for name in ("launch", "other"):
        with pytest.raises(interaction.CommandRegistrationError):
            client.add_activity_command(activity(name=name), noop)


def test_the_two_add_methods_do_not_mix(client):
    with pytest.raises(TypeError):
        client.add_interaction_command(activity())
    with pytest.raises(TypeError):
        client.add_activity_command(interaction.UserCommand(name="Who"), noop)


def test_extension_unload_removes_it(client):
    with client._recording() as record:
        client.add_activity_command(activity(), noop)
    for undo in record:
        undo()

    assert client.get_interaction() == []


def test_permission_decorators_of_the_callback(client):
    @interaction.permission.nsfw()
    @interaction.permission.guild_only()
    async def launch(ctx):
        pass

    command = activity()
    client.add_activity_command(command, launch)
    client.delete_interaction(command)
    client.add_activity_command(command, launch)

    data = command.to_register_dict()
    assert (data["nsfw"], data["contexts"]) == (True, [0])


def test_permission_set_twice(client):
    @interaction.permission.nsfw()
    async def launch(ctx):
        pass

    with pytest.raises(TypeError):
        client.add_activity_command(activity(nsfw=False), launch)
    assert client.get_interaction() == []


def test_discord_py_check_on_the_callback_is_refused(client):
    @ext_commands.is_owner()
    async def launch(ctx):
        pass

    with pytest.raises(TypeError):
        client.add_activity_command(activity(), launch)


# Received interactions
def test_runs_the_callback_with_events(client):
    calls = []

    async def launch(ctx):
        calls.append(ctx)

    client.add_activity_command(activity(), launch)
    events = listen(client, "interaction_command", "command", "command_complete")
    invoke(client)

    (ctx,) = calls
    assert type(ctx) is interaction.ApplicationContext
    assert (ctx.name, ctx.application_type) == ("launch", 4)
    assert [x for x, _ in events] == [
        "interaction_command",
        "command",
        "command_complete",
    ]


def test_callback_error_is_dispatched(client):
    error = ValueError("boom")

    async def launch(ctx):
        raise error

    async def on_error(event, *args, **kwargs):
        pass

    client.on_error = on_error
    client.add_activity_command(activity(), launch)
    events = listen(client, "interaction_command_error")
    invoke(client)

    assert events[0][1][1] is error


def test_can_run_applies(client):
    calls = []

    async def launch(ctx):
        calls.append(ctx)

    async def can_run(ctx):
        return False

    async def on_error(event, *args, **kwargs):
        pass

    client.can_run, client.on_error = can_run, on_error
    client.add_activity_command(activity(), launch)
    events = listen(client, "interaction_command_error")
    invoke(client)

    assert calls == []
    assert isinstance(events[0][1][1], ext_commands.CheckFailure)


def test_runs_under_the_name_discord_has(client):
    calls = []

    async def launch(ctx):
        calls.append(ctx)

    client.add_activity_command(activity(), launch)
    invoke(client, "Launch")

    assert len(calls) == 1


# ctx.launch_activity()
@pytest.mark.parametrize(
    "data",
    [
        make_interaction(ENTRY, {"id": "1", "name": "launch", "type": 4}),
        make_component_interaction(),
        make_modal_interaction(),
    ],
    ids=["command", "component", "modal"],
)
def test_launch_activity(client, data):
    recorder = record_http(client, default=CALLBACK)
    ctx = create_context(
        discord.Interaction(data=data, state=client._connection), client, data
    )

    async def main():
        response = await ctx.launch_activity()
        assert response.activity_id == "instance"
        assert (ctx.responded, ctx.deferred) == (True, False)
        with pytest.raises(RuntimeError):
            await ctx.launch_activity()

    run(client, main())
    (call,) = recorder.calls
    assert call.path.endswith("/callback")
    assert call.payload == {"type": 12}
    assert call.params == {"with_response": "1"}


def test_launch_activity_after_defer(client):
    recorder = record_http(client)
    data = make_component_interaction()
    ctx = create_context(
        discord.Interaction(data=data, state=client._connection), client, data
    )

    async def main():
        await ctx.defer()
        with pytest.raises(RuntimeError):
            await ctx.launch_activity()

    run(client, main())
    assert len(recorder.calls) == 1


def test_autocomplete_can_not_launch(client):
    recorder = record_http(client)
    data = make_autocomplete_interaction()
    ctx = create_context(
        discord.Interaction(data=data, state=client._connection), client, data
    )

    with pytest.raises(RuntimeError):
        run(client, ctx.launch_activity())
    assert recorder.calls == []


# Synchronization
def sync(client):
    async def main():
        await client._sync_command_task()
        await settle()

    run(client, main())


def default_entry():
    return payload(1, "Launch", type=4, description="Launch", handler=2)


def test_global_sync_edits_the_entry_point_of_discord(client):
    fake = install(client, default_entry())
    client.add_activity_command(activity(), noop, sync_command=True)
    client.global_sync_command = True

    sync(client)

    assert fake.writes == [("edit", "1")]
    edit = fake.bodies[-1]
    assert (edit["name"], edit["handler"]) == ("launch", 1)
    assert "type" not in edit
    assert fake.names() == ["launch"]


def test_equal_entry_point_is_not_edited(client):
    entry = payload(1, "launch", type=4, description="Open the Activity", handler=1)
    fake = install(client, entry)
    client.add_activity_command(activity(), noop, sync_command=True)

    sync(client)

    assert fake.writes == []


def test_entry_point_is_created_when_missing(client):
    fake = install(client)
    client.add_activity_command(activity(), noop, sync_command=True)

    sync(client)

    assert [x[0] for x in fake.writes] == ["create"]
    assert fake.bodies[-1]["handler"] == 1


def test_delete_interaction_keeps_the_entry_point_at_discord(client):
    fake = install(client, default_entry())
    command = activity()

    async def main():
        client.is_ready = lambda: True
        client.add_activity_command(command, noop, sync_command=True)
        await settle()
        client.delete_interaction(command, sync_command=True)
        await settle()

    run(client, main())
    assert [x[0] for x in fake.writes] == ["edit"]
    assert fake.names() == ["launch"]
