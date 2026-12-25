"""Guild commands, GuildScope and the scope of cogs."""

import asyncio
import gc

import discord
import pytest

import discord.ext.interaction as interaction
from discord.ext import commands
from discord.ext.interaction import SyncCommand, SyncStatus
from discord.ext.interaction.client import ClientBase

from tests.fake_commands import command, install, payload
from tests.helpers import (
    APPLICATION_ID,
    GUILD_ID,
    add_guild,
    feed,
    make_autocomplete_interaction,
    make_bot_user,
    make_guild,
    make_http_error,
    make_interaction,
    make_user,
    raise_event_errors,
    run,
    settle,
)

A, B = GUILD_ID, GUILD_ID + 1


async def ready(client):
    client._ready.set()
    client.dispatch("ready")
    await settle()
    raise_event_errors(client)


def invoke(name, guild_id=None, type=1, used_in=A, **data):
    """A command that is registered in ``guild_id`` and used in ``used_in``."""
    data = {"id": "1", "name": name, "type": type, **data}
    if guild_id is not None:
        data["guild_id"] = str(guild_id)
    return make_interaction(2, data, guild=make_guild(id=str(used_in)))


async def use(client, name, guild_id=None, **kwargs):
    await feed(client, "INTERACTION_CREATE", invoke(name, guild_id, **kwargs))


def recorder(name, calls, label=None, **kwargs):
    @interaction.command(name=name, **kwargs)
    async def callback(ctx):
        calls.append(label or name)

    return callback


def names(items):
    return [x.name for x in items]


def summary(result):
    return [(x.item.key.name, x.status.value) for x in result.items]


def sync_errors(client):
    received = []

    @client.listener()
    async def on_command_sync_error(command, error):
        received.append((command.name, error))

    return received


# The examples of the specification
def test_example_static(client):
    fake = install(client)
    calls = []

    async def main():
        await ready(client)

        @interaction.command()
        async def ping(ctx: interaction.ApplicationContext):
            calls.append(ctx.command_guild_id)

        client.add_interaction_guild_command(ping, GUILD_ID)
        await settle()
        assert fake.names(GUILD_ID) == ["ping"]
        await use(client, "ping", GUILD_ID)

        client.remove_interaction_guild_command(ping, GUILD_ID)
        await use(client, "ping", GUILD_ID)
        await settle()

    run(client, main())
    assert calls == [GUILD_ID]
    assert fake.names(GUILD_ID) == []
    assert fake.names() == []


def test_example_dynamic(client):
    fake = install(client)
    calls = []

    group_scope = interaction.GuildScope()

    @interaction.command(scope=group_scope)
    async def ping(ctx: interaction.ApplicationContext):
        calls.append("ping")
        return

    @interaction.command(scope=group_scope)
    async def report(ctx: interaction.ApplicationContext):
        calls.append("report")
        return

    client.add_interaction_command(ping)
    client.add_interaction_command(report)

    async def enable_premium(guild: discord.Guild):
        result = await group_scope.add_guild(guild)
        for failed in result.failures:
            pytest.fail(f"{failed.item.key.name} {failed.error}")

    async def disable_premium(guild: discord.Guild):
        await group_scope.remove_guild(guild)

    async def main():
        guild = add_guild(client)
        await ready(client)
        assert fake.calls == []

        await enable_premium(guild)
        await enable_premium(discord.Object(B))
        for guild_id in (A, B):
            assert fake.names(guild_id) == ["ping", "report"]
            await use(client, "ping", guild_id)
            await use(client, "report", guild_id)
        assert calls == ["ping", "report"] * 2
        assert group_scope.guilds == (A, B)
        assert group_scope.commands == (ping, report)

        # A command that is added to the scope later
        client.add_interaction_command(command("stats", scope=group_scope))
        await settle()
        assert fake.names(A) == fake.names(B) == ["ping", "report", "stats"]

        await disable_premium(guild)
        assert fake.names(A) == []
        assert fake.names(B) == ["ping", "report", "stats"]
        calls.clear()
        await use(client, "ping", A)
        await use(client, "ping", B)
        assert calls == ["ping"]

    run(client, main())
    assert fake.names() == []


def test_example_cog(client):
    fake = install(client)
    calls = []

    class PremiumCommands:
        scope = interaction.GuildScope()

        def __init__(self, _client):
            self.client = _client

        @interaction.command(name="premium", description="Premium only")
        async def premium(self, ctx: interaction.ApplicationContext):
            calls.append(self)
            return

    client.add_interaction_cog(PremiumCommands(client))

    async def enable(guild: discord.Guild):
        await client.cog["PremiumCommands"].scope.add_guild(guild)

    async def disable(guild: discord.Guild):
        await client.cog["PremiumCommands"].scope.remove_guild(guild)

    async def main():
        guild = add_guild(client)
        await ready(client)
        await enable(guild)
        assert fake.names(A) == ["premium"]
        await use(client, "premium", A)
        await disable(guild)
        assert fake.names(A) == []
        await use(client, "premium", A)

    run(client, main())
    assert calls == [client.cog["PremiumCommands"]]
    assert fake.names() == []


def test_sync_command_of_the_decorator_is_used(client):
    fake = install(client)

    @interaction.command(name="hello", description="Greet", sync_command=True)
    async def hello(ctx: interaction.ApplicationContext):
        await ctx.send("Hello")
        return

    client.add_interaction_command(hello)
    client.add_interaction_command(command("quiet"))
    client.add_interaction_command(
        command("argument wins", sync_command=True), sync_command=False
    )

    run(client, ready(client))
    assert fake.names() == ["hello"]


# GuildScope
def test_guilds_given_to_the_scope_are_registered_once_when_ready(client):
    fake = install(client, guilds={A: [payload(1, "foreign"), payload(2, "edited")]})
    scope = interaction.GuildScope([A, discord.Object(B), A])
    client.add_interaction_command(command("edited", "New.", scope=scope))
    client.add_interaction_command(command("cmd", scope=scope))

    async def main():
        assert fake.calls == []
        await ready(client)
        await ready(client)

    run(client, main())
    assert scope.guilds == (A, B)
    assert fake.names(A) == ["cmd", "edited", "foreign"]
    assert fake.names(B) == ["cmd", "edited"]
    assert sorted(fake.writes) == [
        ("create", "cmd"),
        ("create", "cmd"),
        ("create", "edited"),
        ("edit", "2"),
    ]
    assert [x[:2] for x in fake.calls if x[0] == "list"] == [("list", A), ("list", B)]


def test_scoped_commands_ignore_the_global_setting(client):
    """Global synchronization neither registers them nor deletes them in a guild."""
    fake = install(client, payload(1, "cmd"), guilds={A: [payload(2, "other")]})
    client.global_sync_command = True
    scope = interaction.GuildScope([A])
    client.add_interaction_command(command("cmd", scope=scope))
    client.add_interaction_command(command("manual", scope=scope), sync_command=False)

    async def main():
        await ready(client)
        assert fake.names() == []
        assert fake.names(A) == ["cmd", "other"]
        # add_guild() is explicit and fills in what is missing.
        return await scope.add_guild(A)

    result = run(client, main())
    assert summary(result) == [("cmd", "unchanged"), ("manual", "applied")]
    assert result.guild_id == A


def test_failures_are_reported_and_not_retried(client):
    fake = install(client)
    errors = sync_errors(client)
    error = fake.errors["create", "bad"] = make_http_error(400)
    scope = interaction.GuildScope()
    for name in ("bad", "good"):
        client.add_interaction_command(command(name, scope=scope))

    async def main():
        result = await scope.add_guild(A)
        await settle()
        assert summary(result) == [("bad", "failed"), ("good", "applied")]
        assert [(x.item.key.name, x.error) for x in result.failures] == [("bad", error)]
        assert errors == [("bad", error)]
        await ready(client)
        assert len(fake.count("create", A)) == 2

        del fake.errors["create", "bad"]
        assert summary(await scope.add_guild(A)) == [
            ("bad", "applied"),
            ("good", "unchanged"),
        ]

        # The same for a deletion.
        fake.errors["delete"] = error
        assert len((await scope.remove_guild(A)).failures) == 2
        assert scope.guilds == ()
        fake.errors.clear()
        assert not (await scope.remove_guild(A)).failures

    run(client, main())
    assert fake.names(A) == []


def test_add_guild_the_bot_left_while_offline(client):
    install(client).errors["list"] = error = make_http_error(403)
    errors = sync_errors(client)
    scope = interaction.GuildScope()
    client.add_interaction_command(command("cmd", scope=scope))

    async def main():
        result = await scope.add_guild(A)
        await settle()
        return result

    result = run(client, main())
    assert result.error is error and len(result.failures) == 1
    assert errors == [("cmd", error)]


def test_remove_guild_stops_the_command_before_discord_answers(client):
    fake = install(client)
    calls = []
    scope = interaction.GuildScope()
    client.add_interaction_command(recorder("cmd", calls, scope=scope))

    async def main():
        await scope.add_guild(A)
        fake.delays["list"] = 0.05
        task = asyncio.create_task(scope.remove_guild(A))
        await asyncio.sleep(0)
        await use(client, "cmd", A)
        assert calls == [] and not task.done()
        assert fake.names(A) == ["cmd"]
        await task
        assert fake.names(A) == []

    run(client, main())


@pytest.mark.parametrize("added_last", [True, False])
def test_concurrent_calls_for_one_guild(client, added_last):
    fake = install(client)
    fake.delays.update(list=0.005, create=0.005, delete=0.005)
    scope = interaction.GuildScope()
    for name in ("a", "b"):
        client.add_interaction_command(command(name, scope=scope))

    async def main():
        if added_last:
            await scope.add_guild(A)
        calls = [scope.add_guild(A), scope.remove_guild(A)]
        if added_last:
            calls.reverse()
        first, second = map(asyncio.ensure_future, calls)
        # The second begins while the first is waiting for Discord.
        await asyncio.gather(first, second)
        assert not first.result().failures and not second.result().failures

    run(client, main())
    assert fake.names(A) == (["a", "b"] if added_last else [])
    assert scope.guilds == ((A,) if added_last else ())


def test_two_add_guild_at_once_create_once(client):
    fake = install(client)
    fake.delays["create"] = 0.005
    scope = interaction.GuildScope()
    client.add_interaction_command(command("cmd", scope=scope))

    async def main():
        await asyncio.gather(scope.add_guild(A), scope.add_guild(A))

    run(client, main())
    assert fake.writes == [("create", "cmd")]


def test_scope_without_a_command_remembers_the_guild(client):
    fake = install(client)
    scope = interaction.GuildScope()

    async def main():
        result = await scope.add_guild(A)
        assert (result.guild_id, list(result.items)) == (A, [])
        assert (await scope.remove_guild(B)).items == ()
        assert fake.calls == []
        assert (scope.guilds, scope.commands) == ((A,), ())
        await ready(client)
        client.add_interaction_command(command("cmd", scope=scope))
        await settle()

    run(client, main())
    assert fake.names(A) == ["cmd"]


def test_scope_belongs_to_one_client(client):
    other = interaction.Client(intents=discord.Intents.default())
    scope = interaction.GuildScope()
    first, second = command("first", scope=scope), command("second", scope=scope)
    client.add_interaction_command(first)

    with pytest.raises(RuntimeError, match="another client"):
        other.add_interaction_command(second)
    assert other.get_interaction() == []
    assert scope.commands == (first,)

    client.delete_interaction(first, sync_command=False)
    other.add_interaction_command(second)
    assert scope.commands == (second,)


def test_login_is_required(client):
    scope = interaction.GuildScope()
    client.add_interaction_command(command("cmd", scope=scope))
    client._connection.user = None

    async def main():
        with pytest.raises(RuntimeError, match="logged in"):
            await scope.add_guild(A)

    run(client, main())
    assert scope.guilds == ()


@pytest.mark.parametrize("value", [None, "1", True, 1.5])
def test_invalid_guild(client, value):
    scope = interaction.GuildScope()
    with pytest.raises(TypeError):
        interaction.GuildScope([value])
    with pytest.raises(TypeError):
        run(client, scope.add_guild(value))
    with pytest.raises(TypeError):
        client.add_interaction_guild_command(command("cmd"), value)
    assert scope.guilds == () and client.get_interaction() == []


def test_guilds_and_commands_are_read_only():
    scope = interaction.GuildScope([A])
    for name in ("guilds", "commands"):
        assert isinstance(getattr(scope, name), tuple)
        with pytest.raises(AttributeError):
            setattr(scope, name, ())


# Without on_ready
def fake_login(client):
    fake = install(client)
    client._application_id_value = None
    client._connection.user = None
    command_request = client.http.request

    async def request(route, **kwargs):
        path = route.url.removeprefix(route.BASE)
        if path == "/users/@me":
            return make_bot_user()
        if path == "/oauth2/applications/@me":
            return {
                "id": str(APPLICATION_ID),
                "name": "app",
                "description": "",
                "icon": None,
                "summary": "",
                "bot_public": True,
                "bot_require_code_grant": False,
                "verify_key": "00" * 32,
                "flags": 0,
                "owner": make_user(),
            }
        return await command_request(route, **kwargs)

    client.http.request = request
    return fake


@pytest.mark.parametrize("in_setup_hook", [True, False])
def test_works_after_login_without_ready(client, in_setup_hook):
    fake = fake_login(client)
    calls, results = [], []
    scope = interaction.GuildScope()
    static = recorder("static", calls)
    client.add_interaction_command(recorder("cmd", calls, scope=scope))
    client.add_interaction_guild_command(static, B)

    async def change():
        results.append(await scope.add_guild(A))
        results.append(await scope.add_guild(B))
        results.append(await scope.remove_guild(A))
        results.append(await client.apply_sync_commands(scope=B))

    if in_setup_hook:
        client.add_setup_hook(change)

    async def main():
        await asyncio.wait_for(client.login("token"), 2)
        if not in_setup_hook:
            await asyncio.wait_for(change(), 2)
        assert not client.is_ready()
        await use(client, "cmd", A)
        await use(client, "cmd", B)
        await use(client, "static", B)

    run(client, main())
    assert not any(x.failures for x in results)
    assert fake.names(A) == []
    assert fake.names(B) == ["cmd", "static"]
    assert calls == ["cmd", "static"]


def test_add_guild_in_setup_hook_is_not_repeated_when_ready(client):
    fake = install(client)
    scope = interaction.GuildScope([A, B])
    client.add_interaction_command(command("cmd", scope=scope))

    async def main():
        await scope.add_guild(A)
        fake.calls.clear()
        client.add_interaction_command(command("later", scope=scope))
        await ready(client)

    run(client, main())
    assert fake.count("create", A) == ["later"]
    assert fake.count("create", B) == ["cmd", "later"]


# Static commands
def test_static_commands_before_ready(client):
    fake = install(client, guilds={A: [payload(1, "old"), payload(2, "other")]})
    old, undone = command("old"), command("undone")
    client.add_interaction_guild_command(command("new"), A)
    client.add_interaction_guild_command(old, A)
    client.remove_interaction_guild_command(old, A)
    client.add_interaction_guild_command(undone, B)
    client.remove_interaction_guild_command(undone, B)
    client.add_interaction_guild_command(undone, B)

    run(client, ready(client))
    assert fake.names(A) == ["new", "other"]
    assert fake.names(B) == ["undone"]


def test_static_command_failure_is_reported(client):
    error = install(client).errors["create"] = make_http_error(400)
    errors = sync_errors(client)
    client.add_interaction_guild_command(command("cmd"), A)

    run(client, ready(client))
    assert errors == [("cmd", error)]


def test_remove_static_command_that_was_not_added(client):
    ping = command("ping")
    with pytest.raises(interaction.CommandNotFound):
        client.remove_interaction_guild_command(ping, A)
    client.add_interaction_guild_command(ping, A)
    with pytest.raises(interaction.CommandNotFound):
        client.remove_interaction_guild_command(ping, B)


def test_static_command_can_not_have_a_scope(client):
    scoped = command("cmd", scope=interaction.GuildScope())
    with pytest.raises(TypeError, match="GuildScope"):
        client.add_interaction_guild_command(scoped, A)
    play = interaction.ActivityCommand("play", "Start")
    with pytest.raises(TypeError, match="global"):
        client.add_interaction_guild_command(play, A)
    assert client.get_interaction() == []


def test_delete_interaction_removes_guild_commands(client):
    fake = install(client)
    scope = interaction.GuildScope([A, B])
    scoped, static = command("scoped", scope=scope), command("static")

    async def main():
        client.add_interaction_command(scoped)
        client.add_interaction_guild_command(static, A)
        client.add_interaction_guild_command(static, B)
        await ready(client)
        assert client.get_interaction() == [scoped, static]
        assert fake.names(A) == fake.names(B) == ["scoped", "static"]
        for x in client.get_interaction():
            client.delete_interaction(x)
        await settle()

    run(client, main())
    assert client.get_interaction() == []
    assert fake.names(A) == fake.names(B) == []
    assert scope.guilds == (A, B)
    with pytest.raises(interaction.CommandNotFound):
        client.delete_interaction(scoped)


def test_delete_interaction_without_sync(client):
    fake = install(client)
    scope = interaction.GuildScope([A])
    scoped = command("scoped", scope=scope)

    async def main():
        client.add_interaction_command(scoped)
        client.add_interaction_command(command("scoped"), sync_command=False)
        await ready(client)
        client.delete_interaction(scoped, sync_command=False)
        await settle()

    run(client, main())
    assert fake.names(A) == ["scoped"]
    # The global command with this name is another one.
    assert [x.scope for x in client.get_interaction()] == [None]
    with pytest.raises(interaction.CommandNotFound):
        client.delete_interaction(scoped)


# Lookup
def test_same_name_globally_and_in_a_guild(client):
    install(client)
    calls = []
    client.add_interaction_command(recorder("cmd", calls, "global"))
    client.add_interaction_guild_command(recorder("cmd", calls, "guild"), A)

    async def main():
        # Both are used in guild A.
        await use(client, "cmd")
        await use(client, "cmd", A)
        # Not registered there, so the global one does not take its place.
        await use(client, "cmd", B, used_in=B)
        await use(client, "cmd", used_in=B)

    run(client, main())
    assert calls == ["global", "guild", "global"]


def test_types_are_separate(client):
    install(client)
    calls = []
    scope = interaction.GuildScope([A])

    @interaction.user(name="cmd", scope=scope)
    async def user_command(ctx):
        calls.append("user")

    @interaction.message(name="cmd", scope=scope)
    async def message_command(ctx):
        calls.append("message")

    client.add_interaction_command(user_command)
    client.add_interaction_command(message_command)
    client.add_interaction_command(recorder("cmd", calls, "slash", scope=scope))
    user = make_user()

    async def main():
        await use(client, "cmd", A)
        await use(
            client,
            "cmd",
            A,
            type=2,
            target_id=user["id"],
            resolved={"users": {user["id"]: user}},
        )

    run(client, main())
    assert calls == ["slash", "user"]


@pytest.mark.parametrize("removed", [False, True])
def test_autocomplete(client, removed):
    install(client)
    events, handled = [], []
    scope = interaction.GuildScope([A])

    @interaction.command(name="cmd", scope=scope)
    @interaction.option(name="query", autocomplete=True)
    async def cmd(ctx, query: str):
        pass

    @cmd.autocomplete(option_name="query")
    async def choices(ctx):
        handled.append(ctx)

    @client.listener()
    async def on_autocomplete(ctx):
        events.append(ctx)

    client.add_interaction_command(cmd)
    data = {
        "id": "1",
        "name": "cmd",
        "type": 1,
        "guild_id": str(A),
        "options": [{"name": "query", "type": 3, "value": "", "focused": True}],
    }

    async def main():
        if removed:
            await scope.remove_guild(A)
        received = make_interaction(4, data, guild=make_guild())
        await feed(client, "INTERACTION_CREATE", received)

    run(client, main())
    assert events == []
    assert len(handled) == (0 if removed else 1)


def test_unknown_global_autocomplete_is_still_dispatched(client):
    events = []

    @client.listener()
    async def on_autocomplete(ctx):
        events.append(ctx)

    run(client, feed(client, "INTERACTION_CREATE", make_autocomplete_interaction()))
    assert len(events) == 1


# Names
def test_names_collide_when_a_guild_is_added(client):
    fake = install(client)
    first, second = interaction.GuildScope([A]), interaction.GuildScope([B])
    client.add_interaction_command(command("cmd", scope=first))
    client.add_interaction_command(command("free", scope=second))
    client.add_interaction_command(command("cmd", scope=second))
    client.add_interaction_guild_command(command("cmd"), B + 1)

    async def main():
        for scope, guild_id in ((second, A), (first, B + 1)):
            before = scope.guilds
            with pytest.raises(interaction.CommandRegistrationError):
                await scope.add_guild(guild_id)
            assert scope.guilds == before

    run(client, main())
    assert fake.calls == []


def test_names_collide_when_a_command_is_added(client):
    first, second = interaction.GuildScope([A]), interaction.GuildScope([B, A])
    kept = command("cmd", scope=first)
    client.add_interaction_command(kept)

    class Cog:
        scope = second

        @interaction.command(name="another")
        async def another(self, ctx):
            pass

        @interaction.command(name="cmd")
        async def cmd(self, ctx):
            pass

    for add in (
        lambda: client.add_interaction_command(command("cmd", scope=first)),
        lambda: client.add_interaction_command(command("cmd", scope=second)),
        lambda: client.add_interaction_guild_command(command("cmd"), A),
        lambda: client.add_interaction_cog(Cog()),
    ):
        with pytest.raises(interaction.CommandRegistrationError):
            add()
        assert client.get_interaction() == [kept]
        assert second.commands == ()
    assert dict(client.cog) == {}

    client.add_interaction_command(command("cmd"), sync_command=False)
    client.add_interaction_guild_command(command("cmd"), B)


# Permissions
@pytest.mark.parametrize(
    "fields",
    [
        {"contexts": [interaction.ApplicationContextType.BOT_DM]},
        {"integration_types": [0]},
    ],
)
def test_global_only_permissions(client, fields):
    scope = interaction.GuildScope([A])
    with pytest.raises(TypeError):
        client.add_interaction_command(command("cmd", scope=scope, **fields))
    with pytest.raises(TypeError):
        client.add_interaction_guild_command(command("cmd", **fields), A)
    assert client.get_interaction() == []


def test_guild_only_is_allowed_and_not_sent(client):
    fake = install(client)
    scope = interaction.GuildScope()

    @interaction.command(name="cmd", scope=scope)
    @interaction.permission.guild_only()
    @interaction.permission.has_permission(manage_guild=True)
    async def cmd(ctx):
        pass

    client.add_interaction_command(cmd)
    run(client, scope.add_guild(A))
    [body] = [x for x in fake.bodies if x]
    assert "contexts" not in body and "integration_types" not in body
    assert body["default_member_permissions"] == "32"


# apply_sync_commands
def test_apply_keeps_the_commands_of_the_client(client):
    fake = install(client, guilds={A: [payload(1, "foreign"), payload(2, "static")]})
    first, second = interaction.GuildScope([A]), interaction.GuildScope([A, B])
    client.add_interaction_command(command("first", scope=first))
    client.add_interaction_command(command("second", scope=second), sync_command=False)
    client.add_interaction_guild_command(command("static"), A)
    client.add_interaction_command(command("global"))

    async def main():
        plan = await client.plan_sync_commands(scope=A)
        assert {x.key.name: x.operation.value for x in plan.items} == {
            "foreign": "delete",
            "first": "create",
            "second": "create",
            "static": "unchanged",
        }
        for _ in range(2):
            await client.apply_sync_commands(scope=A)
            assert fake.names(A) == ["first", "second", "static"]

    run(client, main())
    assert fake.names(B) == []


def test_policy_of_a_guild(client):
    fake = install(client, guilds={A: [payload(1, "foreign")]})
    client.set_sync_command(SyncCommand(delete=False), scope=A)
    calls = []
    scope = interaction.GuildScope([A])
    client.add_interaction_command(recorder("cmd", calls, scope=scope))

    async def main():
        await ready(client)
        assert fake.names(A) == ["cmd", "foreign"]
        result = await scope.remove_guild(A)
        assert [x.status for x in result.items] == [SyncStatus.skipped]
        await use(client, "cmd", A)

    run(client, main())
    assert calls == []
    assert fake.writes == [("create", "cmd")]


# The bot leaves a guild
def test_guild_remove_cleans_without_a_request(client):
    fake = install(client)
    calls, seen = [], []
    first, second = interaction.GuildScope([A, B]), interaction.GuildScope([A])
    client.add_interaction_command(recorder("first", calls, scope=first))
    client.add_interaction_command(recorder("second", calls, scope=second))
    client.add_interaction_guild_command(recorder("static", calls), A)

    async def on_guild_remove(guild):
        seen.append((guild.id, first.guilds))

    client.on_guild_remove = on_guild_remove
    client.add_listener(on_guild_remove)

    async def main():
        add_guild(client)
        await ready(client)
        fake.calls.clear()
        client._connection.parsers["GUILD_DELETE"]({"id": str(A)})
        # Received before any task could run.
        for name in ("first", "second", "static"):
            await use(client, name, A)
        await use(client, "first", B, used_in=B)
        await settle()
        assert fake.calls == []
        assert A not in client._fetch_interactions
        assert (await second.remove_guild(A)).items == ()
        assert fake.calls == []

    run(client, main())
    raise_event_errors(client)
    assert calls == ["first"]
    assert seen == [(A, (B,))] * 2
    assert (first.guilds, second.guilds) == ((B,), ())
    assert client._get_command_guilds() == [B]


def test_guild_remove_before_ready_drops_what_is_queued(client):
    fake = install(client)
    client.add_interaction_command(command("cmd", scope=interaction.GuildScope([A])))

    async def main():
        add_guild(client)
        client._connection.parsers["GUILD_DELETE"]({"id": str(A)})
        await ready(client)

    run(client, main())
    assert fake.calls == []


def test_guild_remove_during_a_synchronization(client):
    fake = install(client)
    fake.delays["create"] = 0.01
    scope = interaction.GuildScope()
    for name in ("a", "b"):
        client.add_interaction_command(command(name, scope=scope))

    async def main():
        add_guild(client)
        task = asyncio.create_task(scope.add_guild(A))
        while not fake.count("create", A):
            await asyncio.sleep(0)
        client._connection.parsers["GUILD_DELETE"]({"id": str(A)})
        return await task

    assert summary(run(client, main())) == [("a", "applied"), ("b", "skipped")]


def test_invited_again(client):
    fake = install(client)
    scope = interaction.GuildScope([A])
    client.add_interaction_command(command("cmd", scope=scope))

    async def main():
        guild = add_guild(client)
        await ready(client)
        client._connection.parsers["GUILD_DELETE"]({"id": str(A)})
        fake.scopes.pop(A)
        add_guild(client)
        await settle()
        assert scope.guilds == () and fake.names(A) == []
        await scope.add_guild(guild)
        assert fake.names(A) == ["cmd"]
        await scope.remove_guild(guild)

    run(client, main())
    assert fake.names(A) == []


def test_outage_keeps_the_guild(client):
    install(client)
    calls = []
    scope = interaction.GuildScope([A])
    client.add_interaction_command(recorder("cmd", calls, scope=scope))

    async def main():
        add_guild(client)
        client._connection.parsers["GUILD_DELETE"]({"id": str(A), "unavailable": True})
        await settle()
        await use(client, "cmd", A)

    run(client, main())
    assert scope.guilds == (A,) and calls == ["cmd"]


# Cogs
def make_cog(name="cmd", **attributes):
    async def callback(self, ctx):
        pass

    return type(
        "Cog", (), {name: interaction.command(name=name)(callback), **attributes}
    )


def test_cog_without_a_scope_is_global(client):
    cog = make_cog()()
    client.add_interaction_cog(cog)

    assert client.cog["Cog"] is cog
    assert isinstance(cog.scope, interaction.GlobalScope)
    assert not hasattr(cog.scope, "add_guild")
    assert not hasattr(type(cog), "scope")
    assert client._local_commands(None) == [cog.cmd]


def test_cog_with_slots(client):
    cog = make_cog(__slots__=())()
    client.add_interaction_cog(cog)
    assert isinstance(client.cog["Cog"].scope, interaction.GlobalScope)


def test_scope_of_a_command_wins_over_the_cog(client):
    cog_scope, own_scope = interaction.GuildScope(), interaction.GuildScope()

    class Cog:
        scope = cog_scope

        @interaction.command(name="inherited")
        async def inherited(self, ctx):
            pass

        @interaction.command(name="own", scope=own_scope)
        async def own(self, ctx):
            pass

        @interaction.command(name="everywhere", scope=interaction.GlobalScope())
        async def everywhere(self, ctx):
            pass

    client.add_interaction_cog(Cog())
    assert names(cog_scope.commands) == ["inherited"]
    assert names(own_scope.commands) == ["own"]
    assert names(client._local_commands(None)) == ["everywhere"]
    assert Cog.inherited.scope is None


def test_cog_names(client):
    first, second = make_cog("first")(), make_cog("second")()
    client.add_interaction_cog(first)
    with pytest.raises(discord.ClientException, match="'Cog'"):
        client.add_interaction_cog(second)
    with pytest.raises(TypeError):
        client.add_interaction_cog(second, name=1)
    assert names(client.get_interaction()) == ["first"]
    assert not hasattr(second, "scope")

    client.add_interaction_cog(second, name="premium")
    assert dict(client.cog) == {"Cog": first, "premium": second}
    with pytest.raises(TypeError):
        client.cog["x"] = first


@pytest.mark.parametrize("scope", [interaction.GuildScope, "premium", A])
def test_invalid_scope(client, scope):
    with pytest.raises(TypeError, match="scope"):
        client.add_interaction_cog(make_cog(scope=scope)())
    with pytest.raises(TypeError, match="scope"):
        interaction.command(name="cmd", scope=scope)(command("x").func)
    assert dict(client.cog) == {}


def test_subcommands_have_no_scope():
    top, scope = command("top"), interaction.GuildScope()
    group = top.subcommand_group(name="group")(command("x").func)
    for decorator in (top.subcommand, top.subcommand_group, group.subcommand):
        with pytest.raises(TypeError, match="scope"):
            decorator(name="sub", scope=scope)


def test_client_with_commands_bot():
    class Bot(ClientBase, commands.Bot):
        pass

    bot = Bot(command_prefix="!", intents=discord.Intents.default())
    fake = install(bot)
    bot._connection.user = discord.ClientUser(
        state=bot._connection, data=make_bot_user()
    )
    bot.add_interaction_cog(make_cog(scope=interaction.GuildScope([A]))())
    assert list(bot.cog) == ["Cog"] and dict(bot.cogs) == {}

    async def main():
        add_guild(bot)
        bot._ready.set()
        bot.dispatch("ready")
        await settle()
        assert fake.names(A) == ["cmd"]
        bot._connection.parsers["GUILD_DELETE"]({"id": str(A)})

    run(bot, main())
    assert bot.cog["Cog"].scope.guilds == ()


# Undoing, for extensions
def test_undo_keeps_the_guilds_and_sends_nothing(client):
    scope = interaction.GuildScope([A])
    cog = make_cog(scope=scope)()

    def register():
        client.add_interaction_cog(cog)
        client.add_interaction_command(command("scoped", scope=scope))
        client.add_interaction_guild_command(command("static"), B)

    async def main():
        await ready(client)
        with client._recording() as record:
            register()
        assert client._get_command_guilds() == [B, A]
        client._undo_registrations(record)
        assert client.get_interaction() == [] and dict(client.cog) == {}
        assert client._get_command_guilds() == []
        await settle()  # The scheduled syncs find nothing to do.
        assert scope.guilds == (A,)
        install(client)
        register()
        assert names(client._local_commands(A)) == ["cmd", "scoped"]

    run(client, main())
    raise_event_errors(client)


def test_guilds_of_an_unused_scope_are_cleaned_too(client):
    scope, dropped = interaction.GuildScope([A]), interaction.GuildScope()
    for x in (scope, dropped):
        scoped = command("cmd", scope=x)
        client.add_interaction_command(scoped)
        client.delete_interaction(scoped, sync_command=False)
    del dropped, x, scoped
    gc.collect()
    client._forget_guild(A)

    assert scope.guilds == ()
    assert list(client._guild_scopes) == [scope]


def test_localized_command_of_a_scoped_cog(client):
    calls = []

    class Premium:
        scope = interaction.GuildScope()

        @interaction.command(description="Premium only")
        async def premium(self, ctx):
            calls.append(("original", self))

        @premium.localization(discord.Locale.korean, name="프리미엄")
        async def premium_korean(self, ctx):
            calls.append(("korean", self))

    install(client)
    cog = Premium()
    client.add_interaction_cog(cog)

    async def scenario():
        result = await cog.scope.add_guild(A)
        assert summary(result) == [("premium", "applied")]
        for locale in ("ko", "ja"):
            event = invoke("premium", A)
            event["locale"] = locale
            await feed(client, "INTERACTION_CREATE", event)
        await cog.scope.remove_guild(A)
        await use(client, "premium", A)

    run(client, scenario())

    assert calls == [("korean", cog), ("original", cog)]
