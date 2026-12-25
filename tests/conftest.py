import importlib.abc
import importlib.machinery
import pathlib
import sys

import discord
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
PACKAGE = "discord.ext.interaction"


class _CheckoutFinder(importlib.abc.MetaPathFinder):
    """Loads this package from ``ROOT``, whatever else is installed.

    Path order is not enough: an editable install may bring its own finder, and
    ``discord.__path__`` does not contain ``ROOT`` if ``discord`` was imported
    before ``ROOT`` was added to ``sys.path``.
    """

    def find_spec(self, fullname, path=None, target=None):
        if fullname != PACKAGE and not fullname.startswith(PACKAGE + "."):
            return None
        directory = ROOT.joinpath(*fullname.split(".")[:-1])
        return importlib.machinery.PathFinder.find_spec(fullname, [str(directory)])


sys.meta_path.insert(0, _CheckoutFinder())

import discord.ext.interaction as interaction  # noqa: E402
from tests.helpers import make_bot_user  # noqa: E402

# Worktrees share one venv; testing another checkout's code would pass silently.
# The finder cannot help if the package was imported before this file ran.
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
