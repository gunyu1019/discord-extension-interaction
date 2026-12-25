"""Unloading and reloading extensions, removing Cogs."""

import asyncio
import importlib.util
import logging
import os
import sys

import discord
import pytest

import discord.ext.interaction as interaction
from tests.fake_commands import command, install, payload
from tests.helpers import (
    GUILD_ID,
    feed,
    make_component_interaction,
    make_guild,
    make_interaction,
    run,
)
from tests.test_extensions import EMPTY, EVERYTHING, package, registered  # noqa: F401
from tests.test_guild_scope import ready, sync_errors, use
from tests.helpers import settle

A, B, C = GUILD_ID, GUILD_ID + 1, GUILD_ID + 2


def write(name, source, filename="a.py"):
    """Change a file in the folder of a package."""
    folder = os.path.dirname(importlib.util.find_spec(name).origin)
    with open(os.path.join(folder, filename), "w", encoding="utf-8") as file:
        file.write("from discord.ext import interaction\n" + source)


def make(package, source, **files):
    files = {f"{key}.py": value for key, value in files.items()}
    return package({"__init__.py": "", "a.py": source, **files})


def source(*commands, cog="", setup="", teardown="", **fields):
    """An extension with plain commands (name -> description) and more lines."""
    lines = []
    for name in commands:
        arguments = "".join(f", {k}={v}" for k, v in fields.items())
        description = "No description."
        if not isinstance(name, str):
            name, description = name
        lines += [
            f"@interaction.command(name={name!r}, description={description!r}"
            f"{arguments})",
            f"async def {name}(ctx): client.calls.append({description!r})",
        ]
    lines += ["client = None", "def setup(bot, **kwargs):", "    global client"]
    lines += ["    client = bot"]
    for name in commands:
        name = name if isinstance(name, str) else name[0]
        lines.append(f"    bot.add_interaction_command({name})")
    lines += [f"    {x}" for x in setup.splitlines()]
    if teardown:
        lines += ["def teardown(bot):", f"    {teardown}"]
    return "\n".join([*cog.splitlines(), *lines, ""])


def premium(*commands, scope="interaction.GuildScope()", name="Premium"):
    """An extension with a cog that has a GuildScope."""
    lines = [f"class {name}:", f"    scope = {scope}"]
    for x, description in commands:
        lines += [
            f"    @interaction.command(name={x!r}, description={description!r})",
            f"    async def {x}(self, ctx): client.calls.append({description!r})",
        ]
    return source(cog="\n".join(lines), setup=f"bot.add_interaction_cog({name}())")


def state(client):
    return (
        *registered(client),
        {x: client.cog[x].scope.guilds for x in client.cog if _guilded(client, x)},
        {
            key: command_.description
            for key, (command_, _) in client._get_command_state().items()
        },
        sorted(client._modal_router.handlers),
    )


def _guilded(client, name):
    return isinstance(client.cog[name].scope, interaction.GuildScope)


@pytest.fixture
def synced(client):
    """A client that synchronizes all commands."""
    client.global_sync_command = True
    client.calls = []
    return client


# unload_extension
def test_unload_removes_everything(client, package):
    code = EVERYTHING + """
    @interaction.detect_modal(custom_id="modal")
    async def modal(ctx):
        pass

    def setup(client):
        client.add_detect_modal(modal)
        client.add_interaction_guild_command(plain_command, 1)
        register(client)
        client.add_activity_command(interaction.ActivityCommand("launch", "x", handler=2))
    """
    name = make(package, code)
    before = state(client)

    client.load_extension(f"{name}.a")
    assert state(client) != before
    client.unload_extension(f"{name}.a")

    assert registered(client) == EMPTY
    assert state(client) == before
    assert not client._multiple_setup_hook
    assert f"{name}.a" not in sys.modules


def test_unload_order_and_teardown(client, package):
    code = """
        class Log(list):
            pass

        def setup(client, log):
            client._record_registration(lambda: log.append("first"))
            client._record_registration(lambda: log.append("second"))
            client.log = log

        def teardown(client):
            client.log.append("teardown")
        """
    name, log = make(package, code), []
    client.load_extension(f"{name}.a", log=log)

    client.unload_extension(f"{name}.a")

    assert log == ["second", "first", "teardown"]


def test_failing_teardown_still_unloads(client, package, caplog):
    name = make(package, source("ping", teardown="1 / 0"))
    client.load_extension(f"{name}.a")

    client.unload_extension(f"{name}.a")

    assert registered(client) == EMPTY
    assert f"{name}.a" not in sys.modules
    assert "teardown" in caplog.text and "ZeroDivisionError" in caplog.text
    client.load_extension(f"{name}.a")
    assert registered(client)[0] == ["ping"]


@pytest.mark.parametrize("method", ["unload_extension", "reload_extension"])
def test_unknown_extension(client, package, method):
    name = make(package, source("ping"))
    for args in ((f"{name}.a", None), (".a", None), (".a", name), ("missing", None)):
        with pytest.raises(interaction.ExtensionNotLoaded):
            getattr(client, method)(args[0], package=args[1])

    client.load_extension(".a", package=name)
    getattr(client, method)(".a", package=name)
    if method == "unload_extension":
        with pytest.raises(interaction.ExtensionNotLoaded):
            client.unload_extension(f"{name}.a")


@pytest.mark.parametrize("method", ["unload_extension", "reload_extension"])
def test_extension_that_unloads_itself(client, package, method):
    setup = f"bot.{method}(__name__)"
    name = make(package, source("ping", setup=setup))
    with pytest.raises(interaction.ExtensionFailed) as info:
        client.load_extension(f"{name}.a")
    assert isinstance(info.value.__cause__, interaction.ExtensionNotLoaded)
    assert registered(client) == EMPTY


def test_registrations_after_setup_stay(client, package):
    name = make(package, source("ping"))
    client.load_extension(f"{name}.a")
    client.add_interaction_command(command("later"))

    client.reload_extension(f"{name}.a")
    client.unload_extension(f"{name}.a")

    assert registered(client)[0] == ["later"]


def test_unload_deletes_at_discord(synced, package):
    fake = install(synced, payload(1, "other"))
    code = source(
        "ping",
        cog="scope = interaction.GuildScope([%d, %d])\n" % (A, B)
        + "@interaction.command(scope=scope)\nasync def scoped(ctx): pass\n"
        + "@interaction.command()\nasync def static(ctx): pass",
        setup="bot.add_interaction_command(scoped)\n"
        f"bot.add_interaction_guild_command(static, {A})",
    )
    name = make(package, code)
    synced.add_interaction_command(command("other"))

    async def main():
        await ready(synced)
        synced.load_extension(f"{name}.a")
        await settle()
        assert fake.names() == ["other", "ping"]
        assert (fake.names(A), fake.names(B)) == (["scoped", "static"], ["scoped"])
        synced.unload_extension(f"{name}.a")
        await settle()

    run(synced, main())
    assert fake.names() == ["other"]
    assert (fake.names(A), fake.names(B)) == ([], [])


def test_unload_can_keep_the_commands_at_discord(synced, package):
    fake = install(synced)
    name = make(package, source("ping"), b=premium(("vip", "V")))

    async def main():
        await ready(synced)
        synced.load_extensions(name)
        await synced.cog["Premium"].scope.add_guild(A)
        await settle()
        fake.calls.clear()
        synced.unload_extension(f"{name}.a", sync_command=False)
        synced.unload_extension(f"{name}.b", sync_command=False)
        await settle()

    run(synced, main())
    assert fake.calls == []
    assert (fake.names(), fake.names(A)) == (["ping"], ["vip"])
    assert synced.get_interaction() == []


@pytest.mark.parametrize("sync, deleted", [(None, []), (True, [("delete", "1")])])
def test_unload_follows_the_sync_setting(client, package, sync, deleted):
    fake = install(client, payload(1, "ping"))
    name = make(package, source("ping"))

    async def main():
        await ready(client)
        client.load_extension(f"{name}.a")
        client.unload_extension(f"{name}.a", sync_command=sync)
        await settle()

    run(client, main())
    assert fake.writes == deleted


def test_unload_undoes_a_command_added_with_sync_command(client, package):
    fake = install(client)
    code = source(cog="@interaction.command()\nasync def ping(ctx): pass")
    code += "    bot.add_interaction_command(ping, sync_command=True)\n"
    name = make(package, code)

    async def main():
        await ready(client)
        client.load_extension(f"{name}.a")
        await settle()
        assert fake.names() == ["ping"]
        client.unload_extension(f"{name}.a")
        await settle()

    run(client, main())
    assert fake.names() == []


def test_unload_before_ready(synced, package):
    fake = install(synced, payload(1, "ping"), guilds={A: [payload(2, "vip")]})
    scope = f"interaction.GuildScope([{A}])"
    name = make(package, source("ping"), b=premium(("vip", "V"), scope=scope))
    synced.global_sync_command = False
    synced.load_extensions(name)
    synced.unload_extension(f"{name}.a", sync_command=True)
    synced.unload_extension(f"{name}.b")

    run(synced, ready(synced))

    assert sorted(fake.writes) == [("delete", "1"), ("delete", "2")]


def test_running_callbacks_and_waiters_survive(client, package):
    name = make(
        package,
        """
        class Cog:
            @interaction.command()
            async def slow(self, ctx):
                pressed = await ctx.client.wait_for_component("button")
                ctx.client.calls.append(pressed.custom_id)

        def setup(client):
            client.add_interaction_cog(Cog())
        """,
    )
    client.calls = []

    async def main():
        client.load_extension(f"{name}.a")
        event = make_interaction(2, {"id": "1", "name": "slow", "type": 1})
        task = asyncio.ensure_future(feed(client, "INTERACTION_CREATE", event))
        await asyncio.sleep(0.05)
        client.reload_extension(f"{name}.a")
        client.unload_extension(f"{name}.a")
        await feed(
            client,
            "INTERACTION_CREATE",
            make_component_interaction(custom_id="button"),
        )
        await task

    run(client, main())
    assert client.calls == ["button"]


# reload_extension
def test_reload_runs_the_new_code(synced, package):
    install(synced)
    name = make(package, source(("ping", "old"), ("gone", "gone")))

    async def main():
        await ready(synced)
        synced.load_extension(f"{name}.a")
        write(name, source(("ping", "new"), ("added", "added")))
        synced.reload_extension(f"{name}.a")
        await settle()
        for x in ("ping", "added", "gone"):
            await use(synced, x)

    run(synced, main())
    assert synced.calls == ["new", "added"]
    assert registered(synced)[0] == ["added", "ping"]


def test_reload_sends_only_the_differences(synced, package):
    fake = install(synced)
    name = make(package, source("same", ("changed", "old"), "gone"))
    synced.add_interaction_command(command("other"))

    async def main():
        await ready(synced)
        synced.load_extension(f"{name}.a")
        await settle()
        ids = {x["name"]: x["id"] for x in fake.commands.values()}
        fake.calls.clear()
        write(name, source("same", ("changed", "new"), "added"))
        synced.reload_extension(f"{name}.a")
        await settle()
        assert sorted(fake.writes) == [
            ("create", "added"),
            ("delete", ids["gone"]),
            ("edit", ids["changed"]),
        ]
        fake.calls.clear()
        synced.reload_extension(f"{name}.a")
        await settle()
        assert fake.writes == []

    run(synced, main())
    assert fake.names() == ["added", "changed", "other", "same"]


def test_reload_does_not_sync_unsynchronized_commands(client, package):
    client.calls = []
    fake = install(client, payload(1, "ping"))
    name = make(package, source("ping", "gone"))

    async def main():
        await ready(client)
        client.load_extension(f"{name}.a")
        write(name, source(("ping", "new")))
        client.reload_extension(f"{name}.a")
        await settle()

    run(client, main())
    assert fake.calls == []


def test_reload_uses_the_original_arguments(client, package):
    code = "seen = []\ndef setup(client, log, **kwargs): log.append(kwargs)\n"
    name, log = make(package, code), []
    client.load_extension(f"{name}.a", log=log, value=1)
    write(name, "def setup(client, log, value): log.append(value)\n")
    client.reload_extension(f"{name}.a")
    client.reload_extension(f"{name}.a")
    assert log == [{"value": 1}, 1, 1]


def test_reload_calls_the_old_teardown(client, package):
    code = "def setup(client, log): log.append('setup {0}'); client.log = log\n"
    code += "def teardown(client): client.log.append('teardown {0}')\n"
    name, log = make(package, code.format(1)), []
    client.load_extension(f"{name}.a", log=log)
    write(name, code.format(2))
    client.reload_extension(f"{name}.a")
    assert log == ["setup 1", "teardown 1", "setup 2"]


def test_reload_before_login(synced, package):
    fake = install(synced, payload(1, "ping"), payload(2, "gone"))
    name = make(package, source("ping", "gone"))
    synced.load_extension(f"{name}.a")
    write(name, source(("ping", "new")))

    synced.reload_extension(f"{name}.a")
    assert fake.calls == []
    run(synced, ready(synced))

    assert sorted(fake.writes) == [("delete", "2"), ("edit", "1")]


@pytest.mark.parametrize("submodule", [False, True])
def test_reload_twice_in_a_second(client, package, submodule, monkeypatch):
    monkeypatch.setattr(sys, "dont_write_bytecode", False)
    # Neither the size nor the time in seconds tells the versions apart.
    code = "value = {}\ndef setup(client, log): log.append(value)\n"
    if submodule:
        files = {"__init__.py": "", "a/b.py": code.format(0)}
        files["a/__init__.py"] = "from .b import setup\n"
        filename = os.path.join("a", "b.py")
    else:
        files, filename = {"__init__.py": "", "a.py": code.format(0)}, "a.py"
    name, log = package(files), []
    path = os.path.join(
        os.path.dirname(importlib.util.find_spec(name).origin), filename
    )
    os.utime(path, (10**9, 10**9))
    client.load_extension(f"{name}.a", log=log)

    for x in (1, 2):
        write(name, code.format(x), filename)
        os.utime(path, (10**9, 10**9))
        client.reload_extension(f"{name}.a")
    client.unload_extension(f"{name}.a")
    write(name, code.format(3), filename)
    os.utime(path, (10**9, 10**9))
    client.load_extension(f"{name}.a", log=log)

    assert log == [0, 1, 2, 3]


def test_reload_finds_a_new_submodule(client, package):
    name = package({"__init__.py": "", "a/__init__.py": "def setup(c): pass\n"})
    client.load_extension(f"{name}.a")
    write(name, "value = 1\n", os.path.join("a", "new.py"))
    write(
        name,
        "from .new import value\ndef setup(c): c.value = value\n",
        os.path.join("a", "__init__.py"),
    )
    client.reload_extension(f"{name}.a")
    assert client.value == 1


def test_reload_leaves_other_modules_alone(client, package):
    name = make(package, "from . import shared\ndef setup(c): pass\n", shared="x = 1\n")
    client.load_extension(f"{name}.a")
    shared = sys.modules[f"{name}.shared"]
    client.reload_extension(f"{name}.a")
    assert sys.modules[f"{name}.shared"] is shared


def test_reload_of_an_extension_from_a_directory(client, package):
    name = package({"a.py": "def setup(c): c.value = 1\n"}, on_path=False)
    client.load_extensions(name, str(package.directory))
    path = package.directory / name / "a.py"
    path.write_text("def setup(c): c.value = 2\n", encoding="utf-8")
    client.reload_extension(f"{name}.a")
    assert client.value == 2


# Failing reloads
OLD = source(
    ("ping", "old"),
    cog="class Old:\n"
    "    scope = interaction.GuildScope()\n"
    "    @interaction.command(name='vip')\n"
    "    async def vip(self, ctx): client.calls.append('vip')\n"
    "    @interaction.detect_component(custom_id='button')\n"
    "    async def button(self, ctx): pass\n"
    "    @interaction.listener()\n"
    "    async def on_message(self, message): pass",
    setup="bot.add_interaction_cog(Old())",
)


@pytest.mark.parametrize(
    "new, error, cause",
    [
        ("def setup(:\n", interaction.ExtensionFailed, SyntaxError),
        ("1 / 0\ndef setup(c): pass\n", interaction.ExtensionFailed, ZeroDivisionError),
        ("value = 1\n", interaction.NoEntryPointError, type(None)),
        (
            source(("ping", "new"), "other", setup="1 / 0"),
            interaction.ExtensionFailed,
            ZeroDivisionError,
        ),
        (
            source("taken"),
            interaction.ExtensionFailed,
            interaction.CommandRegistrationError,
        ),
        (None, interaction.ExtensionNotFound, type(None)),
    ],
)
@pytest.mark.parametrize("is_ready", [True, False])
def test_failed_reload_changes_nothing(synced, package, new, error, cause, is_ready):
    fake = install(synced)
    name = make(package, OLD)
    synced.add_interaction_command(command("taken"))

    async def main():
        if is_ready:
            await ready(synced)
        synced.load_extension(f"{name}.a")
        await synced.cog["Old"].scope.add_guild(A)
        await settle()
        module = sys.modules[f"{name}.a"]
        before = state(synced)
        fake.calls.clear()

        if new is None:
            os.remove(module.__file__)
        else:
            write(name, new)
        with pytest.raises(error) as info:
            synced.reload_extension(f"{name}.a")
        await settle()

        assert isinstance(info.value.__cause__, cause)
        assert fake.calls == []
        assert state(synced) == before
        assert synced.cog["Old"].scope.guilds == (A,)
        assert sys.modules[f"{name}.a"] is module
        if not is_ready:
            await ready(synced)
        await use(synced, "ping")
        await use(synced, "vip", A)
        assert synced.calls == ["old", "vip"]

        write(name, source(("ping", "new")))
        synced.reload_extension(f"{name}.a")
        await settle()
        assert state(synced)[0] == ["ping", "taken"]

    run(synced, main())
    assert fake.names() == ["ping", "taken"]
    assert fake.names(A) == []


def test_old_setup_fails_during_the_rollback(synced, package, caplog):
    fake = install(synced)
    code = source("ping", setup="bot.count += 1\nif bot.count > 1: raise KeyError('x')")
    name = make(package, code)
    synced.count = 0
    synced.add_interaction_command(command("other"))

    async def main():
        await ready(synced)
        synced.load_extension(f"{name}.a")
        await settle()
        fake.calls.clear()
        write(name, source("new", setup="1 / 0"))
        with caplog.at_level(logging.ERROR):
            with pytest.raises(interaction.ExtensionFailed) as info:
                synced.reload_extension(f"{name}.a")
        await settle()
        assert isinstance(info.value.__cause__, ZeroDivisionError)
        assert "not loaded any more" in caplog.text and "KeyError" in caplog.text
        assert fake.calls == []

        assert registered(synced)[0] == ["other"]
        assert f"{name}.a" not in sys.modules
        with pytest.raises(interaction.ExtensionNotLoaded):
            synced.reload_extension(f"{name}.a")
        write(name, source("ping"))
        synced.load_extension(f"{name}.a")
        await settle()
        assert fake.writes == []

    run(synced, main())
    assert registered(synced)[0] == ["other", "ping"]


# Guild lists
@pytest.mark.parametrize("scope", ["cog", "command", "instance"])
def test_reload_keeps_the_guilds(synced, package, scope):
    def version(description, *more):
        if scope == "cog":
            return premium(("vip", description), *more)
        if scope == "instance":
            code = premium(("vip", description), *more, scope="None")
            init = "    def __init__(self): self.scope = interaction.GuildScope()\n"
            return code.replace("    scope = None\n", init)
        return source(("vip", description), *more, scope="scope").replace(
            "@inter", "scope = interaction.GuildScope()\n@inter", 1
        )

    fake = install(synced)
    name = make(package, version("old"))

    def scopes():
        return {x.scope for x in synced._scoped_commands}

    async def main():
        await ready(synced)
        synced.load_extension(f"{name}.a")
        [old] = scopes()
        await old.add_guild(A)
        await old.add_guild(B)
        ids = {x: list(fake.scopes[x]) for x in (A, B)}
        fake.calls.clear()

        synced.reload_extension(f"{name}.a")
        await settle()
        assert fake.writes == []
        write(name, version("new", ("extra", "extra")))
        synced.reload_extension(f"{name}.a")
        await settle()

        [new] = scopes()
        assert new is not old and new.guilds == (A, B)
        for x in (A, B):
            assert fake.names(x) == ["extra", "vip"]
            assert fake.count("edit", x) == ids[x]
            assert fake.count("create", x) == ["extra"]
        await use(synced, "vip", A)
        await new.remove_guild(A)
        write(name, "def setup(:")
        with pytest.raises(interaction.ExtensionFailed):
            synced.reload_extension(f"{name}.a")
        write(name, version("new") + "    1 / 0\n")
        with pytest.raises(interaction.ExtensionFailed):
            synced.reload_extension(f"{name}.a")
        [restored] = scopes()
        assert restored.guilds == (B,)

    run(synced, main())
    assert synced.calls == ["new"]
    assert fake.names() == []


def test_reload_does_not_bring_back_a_removed_guild(synced, package):
    fake = install(synced)
    name = make(
        package, premium(("vip", "V"), scope=f"interaction.GuildScope([{A}, {B}])")
    )

    async def main():
        await ready(synced)
        synced.load_extension(f"{name}.a")
        await settle()
        await synced.cog["Premium"].scope.remove_guild(A)
        scope = f"interaction.GuildScope([{A}, {B}, {C}])"
        write(name, premium(("vip", "V"), scope=scope))
        for _ in range(2):
            synced.reload_extension(f"{name}.a")
            await settle()
            assert set(synced.cog["Premium"].scope.guilds) == {B, C}

    run(synced, main())
    assert [fake.names(x) for x in (A, B, C)] == [[], ["vip"], ["vip"]]


def test_renamed_cog_is_found_by_its_commands(synced, package):
    install(synced)
    name = make(package, premium(("vip", "V")))

    async def main():
        await ready(synced)
        synced.load_extension(f"{name}.a")
        await synced.cog["Premium"].scope.add_guild(A)
        write(name, premium(("vip", "V"), name="Renamed"))
        synced.reload_extension(f"{name}.a")

    run(synced, main())
    assert synced.cog["Renamed"].scope.guilds == (A,)


def test_name_taken_in_an_inherited_guild(synced, package):
    fake = install(synced)
    name = make(package, premium(("vip", "V")))

    async def main():
        await ready(synced)
        synced.load_extension(f"{name}.a")
        await synced.cog["Premium"].scope.add_guild(A)
        synced.add_interaction_guild_command(command("taken"), A)
        await settle()
        before = state(synced)
        fake.calls.clear()
        write(name, premium(("vip", "V"), ("taken", "T")))
        with pytest.raises(interaction.ExtensionFailed) as info:
            synced.reload_extension(f"{name}.a")
        await settle()
        assert isinstance(info.value.__cause__, interaction.CommandRegistrationError)
        assert state(synced) == before
        assert fake.calls == []

    run(synced, main())


def test_command_becomes_global(synced, package):
    fake = install(synced)
    name = make(package, premium(("vip", "V")))

    async def main():
        await ready(synced)
        synced.load_extension(f"{name}.a")
        await synced.cog["Premium"].scope.add_guild(A)
        write(name, premium(("vip", "V"), scope="interaction.GlobalScope()"))
        synced.reload_extension(f"{name}.a")
        await settle()

    run(synced, main())
    assert (fake.names(), fake.names(A)) == (["vip"], [])


# Several extensions
def test_extensions_do_not_affect_each_other(synced, package):
    fake = install(synced)
    first = premium(("vip", "one"), name="One")
    name = make(package, first, b=premium(("vip", "two"), name="Two"))

    async def main():
        await ready(synced)
        synced.load_extensions(name)
        await synced.cog["One"].scope.add_guild(A)
        await synced.cog["Two"].scope.add_guild(B)
        two, module = synced.cog["Two"], sys.modules[f"{name}.b"]
        fake.calls.clear()

        write(name, premium(("vip", "changed"), name="One"))
        synced.reload_extension(f"{name}.a")
        await settle()
        assert synced.cog["One"].scope.guilds == (A,)
        assert synced.cog["Two"] is two and two.scope.guilds == (B,)
        assert sys.modules[f"{name}.b"] is module
        assert {x[1] for x in fake.calls} <= {A}
        await use(synced, "vip", A)
        await use(synced, "vip", B, used_in=B)
        synced.unload_extension(f"{name}.a")
        await settle()
        await use(synced, "vip", B, used_in=B)

    run(synced, main())
    assert synced.calls == ["changed", "two", "two"]
    assert (fake.names(A), fake.names(B)) == ([], ["vip"])


def test_shared_scope_does_not_inherit(synced, package):
    """The guilds of a replaced scope are not given to commands of others."""
    install(synced)
    shared = "scope = interaction.GuildScope()\n"
    other = source("other", scope="scope").replace("@", "from .shared import scope\n@")
    name = make(package, premium(("vip", "V")), b=other)
    write(name, shared, "shared.py")

    async def main():
        await ready(synced)
        for x in "ab":
            synced.load_extension(f"{name}.{x}")
        await synced.cog["Premium"].scope.add_guild(A)
        write(
            name, "from .shared import scope as s\n" + premium(("vip", "V"), scope="s")
        )
        synced.reload_extension(f"{name}.a")

    run(synced, main())
    assert synced.cog["Premium"].scope.guilds == ()


@pytest.mark.parametrize("how", ["load_extension", "load_extensions"])
def test_nested_extensions(synced, package, how):
    outer = {
        "load_extension": "bot.load_extension('{0}.sub.b')",
        "load_extensions": "bot.load_extensions('{0}.sub')",
    }[how]
    name = package({"__init__.py": "", "sub/__init__.py": ""})
    inner = os.path.join("sub", "b.py")
    write(name, source(("inner", "old"), teardown="bot.calls.append('down')"), inner)
    write(name, source("outer", setup=outer.format(name)))
    install(synced)

    async def main():
        await ready(synced)
        synced.load_extension(f"{name}.a")
        assert registered(synced)[0] == ["inner", "outer"]

        # A failure of the inner file: the version in memory is restored.
        write(name, "1 / 0\n", inner)
        write(name, source("new", setup=outer.format(name)))
        with pytest.raises(interaction.ExtensionFailed):
            synced.reload_extension(f"{name}.a")
        assert registered(synced)[0] == ["inner", "outer"]
        await use(synced, "inner")
        assert synced.calls == ["down", "old"]

        # The inner one reloaded alone still belongs to the outer one.
        write(name, source(("inner", "new")), inner)
        synced.reload_extension(f"{name}.sub.b")
        await use(synced, "inner")
        assert synced.calls[-1] == "new"
        synced.reload_extension(f"{name}.a")
        assert registered(synced)[0] == ["inner", "new"]
        synced.unload_extension(f"{name}.a")

    run(synced, main())
    assert registered(synced) == EMPTY
    assert f"{name}.sub.b" not in sys.modules


# remove_interaction_cog
def test_remove_cog(synced):
    class Cog:
        @interaction.command()
        async def everywhere(self, ctx):
            pass

        @interaction.command(scope=interaction.GuildScope([A]))
        async def scoped(self, ctx):
            pass

        @interaction.detect_component(custom_id="button")
        async def button(self, ctx):
            pass

        @interaction.detect_modal(custom_id="modal")
        async def modal(self, ctx):
            pass

        @interaction.listener()
        async def on_message(self, message):
            pass

    fake = install(synced)
    synced.add_interaction_command(command("other"))
    before = state(synced)
    cog = Cog()

    async def main():
        await ready(synced)
        for sync_command in (None, False):
            synced.add_interaction_cog(cog, name="x")
            await settle()
            assert (fake.names(), fake.names(A)) == (
                ["everywhere", "other"],
                ["scoped"],
            )
            synced.remove_interaction_cog("x", sync_command=sync_command)
            assert state(synced) == before
            await settle()
            if sync_command is None:
                assert (fake.names(), fake.names(A)) == (["other"], [])

    run(synced, main())
    assert (fake.names(), fake.names(A)) == (["everywhere", "other"], ["scoped"])
    with pytest.raises(discord.ClientException):
        synced.remove_interaction_cog("x")


def test_removed_cog_of_an_extension(synced, package):
    name = make(package, premium(("vip", "V")))
    synced.load_extension(f"{name}.a")
    synced.remove_interaction_cog("Premium")
    assert registered(synced) == EMPTY

    class Premium:
        pass

    synced.add_interaction_cog(Premium())
    synced.unload_extension(f"{name}.a")
    assert list(synced.cog) == ["Premium"]
