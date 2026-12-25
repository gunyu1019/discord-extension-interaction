"""The 1.0 spellings of renamed methods, their 0.6.2 aliases and the examples."""

import importlib.util
import pathlib
import subprocess
import sys
import warnings

import pytest
from aiohttp import web

from discord.ext import interaction

ROOT = pathlib.Path(__file__).resolve().parent.parent
EXAMPLES = sorted((ROOT / "examples").glob("*.py"))


def deprecations(record) -> list:
    return [w for w in record if issubclass(w.category, DeprecationWarning)]


async def on_handler(ctx):
    return None


async def ping(ctx):
    return None


def make_command():
    return interaction.command(name="ping", description="Receive ping")(ping)


def test_new_names_are_methods(client):
    assert callable(client.add_interaction_command)
    assert callable(client.listener)


def test_add_interaction_command_registers_without_warning(client):
    command = make_command()

    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        client.add_interaction_command(command, sync_command=False)

    assert deprecations(record) == []
    assert command in client.get_interaction()


def test_add_interaction_alias_warns_at_the_caller(client):
    command = make_command()

    with pytest.warns(
        DeprecationWarning, match="add_interaction is deprecated"
    ) as caught:
        client.add_interaction(command, sync_command=False)

    found = deprecations(caught)
    assert len(found) == 1
    assert found[0].filename == __file__
    assert "use add_interaction_command instead" in str(found[0].message)
    assert command in client.get_interaction()


def test_listen_alias_warns_at_the_caller_and_registers(client):
    async def on_custom_event(ctx):
        return None

    with pytest.warns(DeprecationWarning, match="listen is deprecated") as caught:
        decorator = client.listen("custom_event")
    decorator(on_custom_event)

    found = deprecations(caught)
    assert len(found) == 1
    assert found[0].filename == __file__
    assert "use listener instead" in str(found[0].message)
    assert on_custom_event in client.extra_events["custom_event"]


def test_listener_registers_without_warning(client):
    async def on_custom_event(ctx):
        return None

    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        client.listener("custom_event")(on_custom_event)

    assert deprecations(record) == []
    assert on_custom_event in client.extra_events["custom_event"]


def test_listener_without_name_uses_function_name(client):
    async def on_ready_again(ctx):
        return None

    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        client.listener()(on_ready_again)

    assert deprecations(record) == []
    assert on_ready_again in client.extra_events["on_ready_again"]


def test_cog_registration_does_not_warn(client):
    class Cog:
        @interaction.command(name="cog_ping", description="Ping from a cog")
        async def ping(self, ctx):
            return None

        @interaction.listener()
        async def on_ready(self):
            return None

    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        client.add_interaction_cog(Cog())

    assert deprecations(record) == []
    assert [c.name for c in client.get_interaction()] == ["cog_ping"]


def test_alias_still_works_with_a_subclass_overriding_the_new_name(client):
    calls = []

    class Child(interaction.Client):
        def add_interaction_command(self, command, sync_command=None, _parent=None):
            calls.append(command)

    child = Child(intents=client.intents)
    with pytest.warns(DeprecationWarning):
        child.add_interaction(make_command(), sync_command=False)

    assert len(calls) == 1


def test_context_alias_is_reachable_from_the_package(recwarn):
    assert callable(interaction.context)
    assert callable(interaction.message)
    assert not deprecations(recwarn)


def test_modal_context_alias_is_reachable_from_the_package():
    with pytest.warns(DeprecationWarning, match="ModalContext is deprecated"):
        assert interaction.ModalContext is interaction.ModalSubmitContext


def test_package_import_does_not_warn():
    # A fresh interpreter: the test session has imported the package already.
    code = (
        "import warnings\n"
        "with warnings.catch_warnings(record=True) as record:\n"
        "    warnings.simplefilter('always')\n"
        "    import tests.conftest\n"
        "    from discord.ext.interaction import *\n"
        "    import discord.ext.interaction\n"
        "print([str(w.message) for w in record if 'will be removed in 2.0' in str(w.message)])\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]"


@pytest.mark.parametrize("path", EXAMPLES, ids=[p.name for p in EXAMPLES])
def test_example_imports_with_stubbed_run(path, monkeypatch):
    runs = []
    monkeypatch.setattr(
        interaction.Client, "run", lambda self, *args, **kwargs: runs.append(args)
    )
    monkeypatch.setattr(web, "run_app", lambda app, **kwargs: runs.append((app,)))
    monkeypatch.setenv("DISCORD_TOKEN", "token")
    monkeypatch.setenv("DISCORD_PUBLIC_KEY", "00" * 32)
    monkeypatch.setenv("STAFF_GUILD_ID", "1")
    monkeypatch.syspath_prepend(str(ROOT / "examples"))
    if path.name == "http_receiver.py":
        pytest.importorskip("nacl")
    spec = importlib.util.spec_from_file_location(f"example_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)

    try:
        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("always")
            spec.loader.exec_module(module)
    finally:
        for name in [n for n in sys.modules if n.split(".")[0] == "cogs"]:
            del sys.modules[name]

    assert deprecations(record) == []
    assert len(runs) == 1
    if path.name != "http_receiver.py":
        assert runs == [("token",)]
    assert isinstance(module.client, interaction.Client)
