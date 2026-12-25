import asyncio
import inspect
import pathlib

import discord.ext
import pytest

# Test this checkout, not a copy of the package that is installed in site-packages.
EXTENSIONS = pathlib.Path(__file__).resolve().parent.parent / "discord" / "ext"
discord.ext.__path__ = [str(EXTENSIONS), *discord.ext.__path__]

from discord.ext import interaction  # noqa: E402

from .mock_discord import MockDiscord  # noqa: E402

TIMEOUT = 5  # Seconds that one test may take.


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem):
    """Run ``async def`` tests, each in an event loop of its own."""
    test = pyfuncitem.obj
    if not inspect.iscoroutinefunction(test):
        return None
    arguments = {x: pyfuncitem.funcargs[x] for x in inspect.signature(test).parameters}
    asyncio.run(asyncio.wait_for(test(**arguments), TIMEOUT))
    return True


@pytest.fixture
def client() -> interaction.Client:
    # MockDiscord sends its guild with READY, so there is no guild to wait for.
    return interaction.Client(guild_ready_timeout=0)


@pytest.fixture
def mock_discord() -> MockDiscord:
    return MockDiscord()
