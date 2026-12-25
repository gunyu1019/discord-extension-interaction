import pathlib
import sys

import discord
import pytest

import discord.ext.interaction as interaction
from tests.helpers import make_bot_user

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Worktrees share one venv; testing another checkout's code would pass silently.
_imported = pathlib.Path(interaction.__file__).resolve()
if ROOT / "discord" / "ext" / "interaction" != _imported.parent:
    raise RuntimeError(
        f"discord.ext.interaction was imported from {_imported}, not from {ROOT}. "
        f"sys.path: {sys.path}"
    )


@pytest.fixture
def client() -> interaction.Client:
    """A real client that never touches the network.

    ``client.event_errors`` collects exceptions raised by event listeners.
    """
    client = interaction.Client(intents=discord.Intents.default())
    client.event_errors = []

    async def on_error(event_method, *args, **kwargs):
        client.event_errors.append(sys.exc_info()[1])

    async def request(route, **kwargs):
        raise AssertionError(f"Unexpected HTTP request: {route.method} {route.url}")

    client.on_error = on_error
    client.http.request = request
    client._connection.user = discord.ClientUser(
        state=client._connection, data=make_bot_user()
    )
    return client
