import asyncio
import logging

import discord
import pytest

import discord.ext.interaction as interaction
from discord.ext.interaction import ApplicationCommandType, SyncOperation, SyncStatus
from discord.ext.interaction.application_command import (
    ContextMenu,
    SlashCommand,
    UserCommand,
)

from tests.fake_commands import command, install, payload
from tests.helpers import (
    APPLICATION_ID,
    GUILD_ID,
    add_guild,
    make_http_error,
    raise_event_errors,
    run,
    settle,
)

ENTRY_POINT = ApplicationCommandType.PRIMARY_ENTRY_POINT
OTHER_GUILD_ID = GUILD_ID + 1


def listen_errors(client):
    received = []

    async def on_command_sync_error(command, error):
        received.append((command, error))

    client.add_listener(on_command_sync_error)
    return received


def go_ready(client, times=1):
    """Dispatch ``on_ready`` as the gateway does, ``times`` times."""

    async def main():
        client._ready.set()
        for _ in range(times):
            client.dispatch("ready")
            await settle()
        raise_event_errors(client)

    run(client, main())


# Bugs
def test_b33_one_failure_does_not_stop_the_others(client, caplog):
    fake = install(
        client, payload(1, "old_a"), payload(2, "old_b"), payload(3, "old_c")
    )
    client.global_sync_command = True
    received = listen_errors(client)
    local = [command(x) for x in ("a", "b", "c")]
    for x in local:
        client.add_interaction_command(x)
    fake.errors["create", "a"] = make_http_error(400, message="a is invalid")
    fake.errors["delete", "1"] = make_http_error(500, message="no delete")

    with caplog.at_level(logging.ERROR):
        go_ready(client)

    assert fake.names() == ["b", "c", "old_a"]
    assert [(x.name, str(e)) for x, e in received] == [
        (name, str(fake.errors[key]))
        for name, key in (("old_a", ("delete", "1")), ("a", ("create", "a")))
    ]
    assert received[1][0] is local[0]
    for name in ("old_a", "a"):
        assert f'"{name}"' in caplog.text


def test_b34_reconnect_does_not_repeat_the_synchronization(client):
    fake = install(client, payload(1, "old"), payload(2, "stuck"))
    client.global_sync_command = True
    client.add_interaction_command(command("new"))
    client.add_interaction_command(command("bad"))
    fake.errors["create", "bad"] = make_http_error()
    fake.errors["delete", "2"] = make_http_error()
    received = listen_errors(client)

    go_ready(client)
    before = list(fake.calls)
    assert len(received) == 2

    fake.errors.clear()
    go_ready(client, times=2)
    assert fake.calls == before


def test_b35_entry_point_is_fetched_and_kept(client):
    entry = payload(1, "Launch", type=4, description="Start", handler=2)
    fake = install(client, entry, payload(2, "old"))
    client.global_sync_command = True

    async def main():
        fetched = await client.fetch_command(1, True, ENTRY_POINT)
        assert (fetched.name, fetched.type) == ("Launch", ENTRY_POINT)
        assert fake.count("get") == []
        everything = await client.fetch_commands()
        assert "Launch" in everything[3]

    run(client, main())
    go_ready(client)
    assert fake.commands == {"1": entry}


def test_edit_sends_every_field(client):
    """discord.py's edit methods drop all but the name, description and options."""
    fake = install(client, payload(1, "cmd"), payload(2, "open"))
    fake.commands["2"]["default_member_permissions"] = "8"
    client.global_sync_command = True
    client.add_interaction_command(command("cmd", default_member_permissions="32"))
    client.add_interaction_command(command("open"))

    go_ready(client)

    assert fake.commands["1"]["default_member_permissions"] == "32"
    assert fake.commands["2"]["default_member_permissions"] is None


# On ready
def test_command_sync_works_without_global_sync(client):
    fake = install(client, payload(1, "old"), payload(2, "other"))
    old, new = command("old"), command("new")
    client.add_interaction_command(old, sync_command=False)
    client.delete_interaction(old, sync_command=True)
    client.add_interaction_command(new, sync_command=True)
    client.add_interaction_command(command("local"))

    go_ready(client)

    assert fake.writes == [("delete", "1"), ("create", "new")]
    assert new.id == 1001


def test_excluded_command_is_neither_synced_nor_deleted(client):
    fake = install(client, payload(1, "cmd"))
    client.global_sync_command = True
    client.add_interaction_command(command("cmd", "changed"), sync_command=False)

    go_ready(client)

    assert fake.writes == []


def test_failed_fetch_is_reported_for_every_command(client, caplog):
    fake = install(client)
    client.global_sync_command = True
    received = listen_errors(client)
    local = [command("a"), command("b")]
    for x in local:
        client.add_interaction_command(x)
    fake.errors["list"] = error = make_http_error(503)

    go_ready(client, times=2)

    assert received == [(local[0], error), (local[1], error)]
    assert "Failed to fetch the global commands" in caplog.text
    assert fake.count("list") == [None]


def test_global_sync_does_not_touch_guild_commands(client):
    fake = install(client, guilds={GUILD_ID: [payload(1, "guild")]})
    client.global_sync_command = True

    go_ready(client)

    assert fake.names(GUILD_ID) == ["guild"]
    assert fake.calls == [("list", None, None)]


def test_policy_takes_precedence_on_ready(client):
    fake = install(
        client,
        payload(1, "old"),
        payload(2, "cmd"),
        guilds={GUILD_ID: [payload(3, "guild")]},
    )
    client.global_sync_command = True
    client.add_interaction_command(command("cmd", "changed"), sync_command=False)
    client.add_interaction_command(command("new"))
    client.set_sync_command(interaction.SyncCommand(edit=True, delete=False))
    client.set_sync_command(interaction.SyncCommand(), scope=GUILD_ID)

    go_ready(client, times=2)

    assert fake.names() == ["cmd", "new", "old"]
    assert fake.commands["2"]["description"] == "changed"
    assert fake.names(GUILD_ID) == []
    assert fake.count("list") == [None]


def test_policy_also_limits_runtime_changes(client):
    fake = install(client, payload(1, "cmd"))
    client.global_sync_command = True
    old = command("cmd")
    client.add_interaction_command(old)
    client.set_sync_command(interaction.SyncCommand(delete=False))

    async def main():
        client._ready.set()
        client.delete_interaction(old)
        client.add_interaction_command(command("new"))
        await settle()

    run(client, main())
    assert fake.names() == ["cmd", "new"]


def test_runtime_failure_is_reported_and_not_retried(client):
    fake = install(client)
    client.global_sync_command = True
    received = listen_errors(client)
    fake.errors["create", "bad"] = make_http_error()
    bad = command("bad")

    async def main():
        client._ready.set()
        client.add_interaction_command(bad)
        client.add_interaction_command(command("good"))
        await settle()

    run(client, main())
    assert [x for x, _ in received] == [bad]
    assert client.event_errors == []
    assert fake.writes == [("create", "bad"), ("create", "good")]


# Policy
def test_policy_is_kept_per_scope(client):
    policy = interaction.SyncCommand(delete=False)
    client.set_sync_command(policy, add_guild(client))

    assert client.get_sync_command() is None
    assert client.get_sync_command(GUILD_ID) is policy
    client.remove_sync_command(GUILD_ID)
    client.remove_sync_command(GUILD_ID)
    assert client.get_sync_command(GUILD_ID) is None


@pytest.mark.parametrize("policy", [True, None])
def test_policy_must_be_a_sync_command(client, policy):
    with pytest.raises(TypeError):
        client.set_sync_command(policy)


@pytest.mark.parametrize("scope", ["1", True, 1.5])
def test_invalid_scope(client, scope):
    with pytest.raises(TypeError):
        client.get_sync_command(scope)
    with pytest.raises(TypeError):
        run(client, client.fetch_guild_commands(scope))


# Plan and apply. The client is logged in here, but never ready.
def summary(plan):
    return [(x.operation.value, x.key.name) for x in plan.items]


def test_plan_changes_nothing(client):
    fake = install(
        client,
        payload(1, "same"),
        payload(2, "changed"),
        payload(3, "old"),
        payload(4, "Launch", type=4),
    )
    for name in ("same", "changed", "new"):
        client.add_interaction_command(
            command(name, "New." if name == "changed" else "No description.")
        )
    client.set_sync_command(interaction.SyncCommand(delete=False))

    plan = run(client, client.plan_sync_commands())

    assert summary(plan) == [
        ("delete", "old"),
        ("unchanged", "same"),
        ("edit", "changed"),
        ("create", "new"),
        ("unchanged", "Launch"),
    ]
    old, _, changed, new, _ = plan.items
    assert old.local is None and old.remote.name == "old"
    assert changed.remote.description == "No description."
    assert changed.local.description == "New."
    assert new.remote is None
    assert new.key == interaction.CommandKey("new", ApplicationCommandType.CHAT_INPUT)
    assert fake.writes == []


def test_plan_raises_if_the_list_cannot_be_fetched(client):
    install(client).errors["list"] = make_http_error(500)
    with pytest.raises(discord.HTTPException):
        run(client, client.plan_sync_commands())


def test_apply_before_ready(client):
    fake = install(client, payload(1, "old"), payload(2, "cmd"))
    cmd, bad = command("cmd"), command("bad")
    client.add_interaction_command(cmd)
    client.add_interaction_command(bad)
    fake.errors["create"] = error = make_http_error()

    result = run(
        client, client.apply_sync_commands(policy=interaction.SyncCommand(delete=False))
    )

    assert [(x.item.key.name, x.status) for x in result.items] == [
        ("old", SyncStatus.skipped),
        ("cmd", SyncStatus.unchanged),
        ("bad", SyncStatus.failed),
    ]
    [failed] = result.failures
    assert (failed.item.key.name, failed.error) == ("bad", error)
    assert result.error is None
    assert (cmd.id, bad.id) == (2, 0)


def test_apply_in_setup_hook_does_not_wait_for_ready(client):
    fake = install(client)
    client.add_interaction_command(command("cmd"))

    @client.multiple_setup_hook()
    async def hook():
        await client.apply_sync_commands()

    run(client, asyncio.wait_for(client.setup_hook(), 1))
    assert fake.names() == ["cmd"]


def test_apply_reports_a_failed_fetch(client):
    install(client).errors["list"] = error = make_http_error(500)
    client.add_interaction_command(command("cmd"))

    result = run(client, client.apply_sync_commands())

    assert result.error is error
    assert [(x.item.key.name, x.error) for x in result.failures] == [("cmd", error)]


def test_command_that_cannot_be_sent_does_not_stop_the_others(client):
    fake = install(client, payload(2, "bad"))

    async def callback(ctx, option: dict = None):
        pass

    client.add_interaction_command(interaction.command(name="bad")(callback))
    client.add_interaction_command(command("good"))

    async def main():
        plan = await client.plan_sync_commands()
        assert isinstance(plan.items[0].error, TypeError)
        return await client.apply_sync_commands()

    result = run(client, main())
    [failed] = result.failures
    assert failed.item.operation is SyncOperation.edit
    assert isinstance(failed.error, TypeError)
    assert fake.names() == ["bad", "good"]


def test_equal_commands_are_not_sent(client):
    fake = install(client, payload(1, "User", type=2, description=""))
    client.add_interaction_command(interaction.user(name="User")(command("x").func))

    result = run(client, client.apply_sync_commands())

    assert [x.status for x in result.items] == [SyncStatus.unchanged]
    assert fake.writes == []


def test_already_deleted_command_is_no_failure(client):
    fake = install(client, payload(1, "old"))
    fake.errors["delete"] = make_http_error(404, code=10063, cls=discord.NotFound)

    result = run(client, client.apply_sync_commands())
    assert [x.status for x in result.items] == [SyncStatus.applied]

    fake.errors["delete"] = make_http_error(404, code=10004, cls=discord.NotFound)
    assert run(client, client.apply_sync_commands()).failures


def test_concurrent_calls_serialize_in_every_loop(client):
    fake = install(client)
    client.add_interaction_command(command("cmd"))

    async def main():
        return await asyncio.gather(*(client.apply_sync_commands() for _ in range(3)))

    for expected in (["applied", "unchanged", "unchanged"], ["unchanged"] * 3):
        results = run(client, main())
        assert [x.items[0].status.value for x in results] == expected
    assert fake.writes == [("create", "cmd")]


# The coroutine behind GuildScope and reload_extension
def test_given_commands_leave_the_rest_of_the_guild_alone(client):
    fake = install(
        client,
        payload(9, "same"),
        guilds={
            GUILD_ID: [
                payload(1, "same"),
                payload(2, "changed"),
                payload(3, "drop"),
                payload(4, "foreign"),
            ]
        },
    )
    same, new = command("same"), command("new")
    given = [same, command("changed", "New."), new]
    for x in given:
        client.add_interaction_guild_command(x, GUILD_ID)

    result = run(
        client,
        client._synchronize_commands(
            given,
            guild_id=GUILD_ID,
            delete=[command("drop"), command("gone"), command("same")],
        ),
    )

    assert summary_of_result(result) == [
        ("drop", "applied"),
        ("same", "unchanged"),
        ("changed", "applied"),
        ("new", "applied"),
        ("gone", "unchanged"),
    ]
    assert {x.item.key.guild_id for x in result.items} == {GUILD_ID}
    assert fake.names(GUILD_ID) == ["changed", "foreign", "new", "same"]
    assert fake.names() == ["same"]
    assert all(guild == GUILD_ID for _, guild, _ in fake.calls)
    # IDs of guild commands belong to the cache.
    assert (same.id, new.id) == (0, 0)
    assert client._fetch_interactions[GUILD_ID][0]["new"].id == "1001"


def summary_of_result(result):
    return [(x.item.key.name, x.status.value) for x in result.items]


def test_guild_the_bot_has_left(client):
    install(client).errors["list"] = error = make_http_error(403)
    received = listen_errors(client)
    new, old = command("new"), command("old")

    async def main():
        result = await client._synchronize_commands(
            [new], guild_id=GUILD_ID, delete=[old]
        )
        await settle()
        return result

    result = run(client, main())
    assert summary_of_result(result) == [("old", "failed"), ("new", "failed")]
    assert received == [(old, error), (new, error)]


def test_entry_point_with_another_name_is_edited(client):
    fake = install(client, payload(1, "Launch", type=4, description="Start"))
    play = interaction.ApplicationCommand("play", "Start", command_type=ENTRY_POINT)
    client._is_registered = lambda value: True

    async def main():
        first = await client._synchronize_commands([play])
        second = await client._synchronize_commands(delete=[play])
        return first, second

    first, second = run(client, main())
    assert summary_of_result(first) == [("play", "applied")]
    assert summary_of_result(second) == [("play", "unchanged")]
    assert fake.writes == [("edit", "1")]
    assert fake.names() == ["play"]


# Direct management
def test_scoped_management(client):
    fake = install(client, payload(1, "cmd"))
    guild = add_guild(client)
    cmd = SlashCommand(name="cmd", description="one")

    async def main():
        await client.register_command(cmd, scope=guild)
        with pytest.raises(interaction.CommandRegistrationError):
            await client.register_command(cmd, scope=GUILD_ID)
        cmd.description = "two"
        await client.edit_command(cmd, scope=GUILD_ID)
        fetched = await client.fetch_command(1001, scope=guild)
        assert (fetched.description, fetched.guild_id) == ("two", str(GUILD_ID))
        assert "cmd" in (await client.fetch_guild_commands(guild))[0]
        with pytest.raises(interaction.CommandNotFound):
            await client.delete_command(cmd, scope=OTHER_GUILD_ID)
        # Without the scope this must not hit the global command of that name.
        with pytest.raises(interaction.CommandNotFound, match=str(GUILD_ID)):
            await client.delete_command(fetched)
        await client.delete_command(fetched, scope=guild)

    run(client, main())
    assert fake.names(GUILD_ID) == []
    assert fake.names() == ["cmd"]


def test_b36_id_of_another_application_is_not_used(client):
    fake = install(client, payload(1, "cmd"))
    cmd = command("cmd")
    cmd.id, cmd.application_id = 77, APPLICATION_ID + 1

    run(client, client.edit_command(cmd))
    assert fake.count("edit") == ["1"]
    assert cmd.id == 1


def test_overwrite_commands(client):
    fake = install(client, payload(1, "a"), payload(2, "b"))
    a, b = command("a"), command("b")
    client.add_interaction_command(b)
    b.id = 2
    items = [a, UserCommand(name="Who"), ContextMenu(name="What")]

    async def main():
        result = await client.overwrite_commands(items)
        assert [list(x) for x in result] == [["a"], ["Who"], ["What"], []]
        assert (await client.fetch_command(1, use_cached=True)).name == "a"

    run(client, main())
    assert fake.names() == ["What", "Who", "a"]
    assert [x.id for x in items] == [1, 1001, 1002]
    assert b.id == 0


def test_overwrite_with_nothing_deletes_all(client):
    entry = payload(3, "Launch", type=4, handler=2, name_localizations={"ko": "시작"})
    fake = install(client, payload(1, "a"), entry, guilds={GUILD_ID: [payload(2, "b")]})

    run(client, client.overwrite_commands([], scope=GUILD_ID))
    assert (fake.names(), fake.names(GUILD_ID)) == (["Launch", "a"], [])

    run(client, client.overwrite_commands([]))
    # Discord rejects a bulk overwrite without the entry point command.
    assert fake.commands == {"3": entry}


def test_names_are_exported():
    for name in ("CommandKey", "SyncCommand", "SyncPlan", "SyncPlanItem"):
        assert hasattr(interaction, name)
    assert hasattr(interaction, "SyncResult") and hasattr(interaction, "SyncResultItem")
