"""The Python code blocks of the documents and the handlers of the examples run."""

import asyncio
import copy
import importlib.util
import pathlib
import re
import sys
import warnings

import discord
import pytest

from discord.ext import interaction
from discord.ext.interaction.interaction import create_context
from tests import fake_commands, helpers

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCUMENTS = ("README.md", "CHANGELOG.md", "MIGRATION.md")
FENCE = re.compile(r"^```(\w*)\n(.*?)^```", re.M | re.S)


def blocks():
    for name in DOCUMENTS:
        text = (ROOT / name).read_text(encoding="utf-8")
        for index, match in enumerate(FENCE.finditer(text)):
            yield pytest.param(match[1], match[2], id=f"{name}-{index}")


@pytest.mark.parametrize("language, code", blocks())
def test_code_block(language, code, client, monkeypatch):
    if language != "python":
        # Shell blocks only install the package.
        assert language in ("bash", "commandline")
        for line in code.splitlines():
            line = line.removeprefix("$ ")
            assert not line or re.match(
                r"#|cd |git clone |(python3|py -3) -m pip", line
            )
        return

    started = []
    monkeypatch.setattr(
        interaction.Client, "run", lambda self, *args: started.append(self)
    )
    namespace = {"__name__": "documentation"}
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        exec(compile(code, "documentation", "exec"), namespace)
    assert not [w for w in record if issubclass(w.category, DeprecationWarning)]

    # Call the command functions, so that their bodies are checked too.
    owner = started[0] if started else client
    owner._connection.user = client._connection.user
    for value in list(namespace.values()):
        if isinstance(value, interaction.ApplicationCommand):
            sent = run_command(owner, value.func)
            assert sent, f"{value.name} sent nothing"


def run_command(client, func) -> list:
    """Run a slash command without options in a guild; return what it sent."""
    guild = helpers.make_guild()
    client._connection._add_guild_from_data(guild)
    payload = helpers.make_interaction(
        2,
        {"id": "1", "name": "cmd", "type": 1},
        guild=guild,
        app_permissions=str(discord.Permissions.all().value),
    )

    def respond(call):
        message = helpers.make_message(guild)
        if not call.path.endswith("/callback"):
            return message
        return {
            "interaction": {"id": str(helpers.INTERACTION_ID), "type": 2},
            "resource": {"type": 4, "message": message},
        }

    recorder = helpers.record_http(client, default=respond)

    async def main():
        received = discord.Interaction(
            data=copy.deepcopy(payload), state=client._connection
        )
        await func(create_context(received, client, copy.deepcopy(payload)))

    asyncio.run(main())
    return recorder.calls


@pytest.mark.parametrize("name", ["extensions", "synchronization"])
def test_example_hooks(name, monkeypatch, client):
    """The setup hooks and the extension of the examples run."""
    started = []
    monkeypatch.setattr(
        interaction.Client, "run", lambda self, *args: started.append(self)
    )
    monkeypatch.setenv("DISCORD_TOKEN", "token")
    monkeypatch.syspath_prepend(str(ROOT / "examples"))
    path = ROOT / "examples" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"documented_{name}", path)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
        bot = started[0]
        bot._connection.application_id = helpers.APPLICATION_ID
        fake_commands.install(bot)

        async def main():
            for hook in bot._multiple_setup_hook:
                await hook()

        asyncio.run(main())
        if name == "extensions":
            bot.reload_extension("cogs.general")
            bot.unload_extension("cogs.general")
            assert "General" not in bot.cog
    finally:
        for module_name in [n for n in sys.modules if n.split(".")[0] == "cogs"]:
            del sys.modules[module_name]


def test_documents_link_the_migration_guide():
    assert "(MIGRATION.md)" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def test_readme_links_work_on_pypi():
    # It is the description on PyPI too, where relative links lead nowhere.
    links = re.findall(
        r"\]\(([^)]*)\)", (ROOT / "README.md").read_text(encoding="utf-8")
    )
    assert all(x.startswith("https://") for x in links)

    files = [x.split("/main/", 1)[1] for x in links if "/main/" in x]
    assert {"MIGRATION.md", "CHANGELOG.md", "examples"} < set(files)
    assert all((ROOT / x).exists() for x in files)


def test_version():
    assert interaction.__version__ == "1.0.0"
    assert interaction.version_info.to_string() == interaction.__version__
