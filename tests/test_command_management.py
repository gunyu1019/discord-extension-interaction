import asyncio

import discord
import pytest
from discord.ext import commands

from discord.ext.interaction import checks
from discord.ext.interaction.client import ClientBase
from discord.ext.interaction.commands import SlashCommand
from discord.ext.interaction.core import Command
from discord.ext.interaction.enums import ApplicationCommandType

from tests.helpers import (
    APPLICATION_ID,
    USER_ID,
    make_user,
    raise_event_errors,
    run,
    settle,
)


def payload(command_id, name, type=1, description="No description."):
    return {
        "id": str(command_id),
        "application_id": str(APPLICATION_ID),
        "name": name,
        "type": type,
        "description": description,
        "version": "1",
    }


class FakeHTTP:
    """Keeps the remote command list and records every request."""

    def __init__(self, *commands):
        self.commands = {x["id"]: x for x in commands}
        self.calls = []
        self.failures = {}
        self.next_id = 1000

    async def _call(self, method, argument=None):
        self.calls.append((method, argument))
        await asyncio.sleep(0)
        if self.failures.get(method, 0) > 0:
            self.failures[method] -= 1
            raise RuntimeError(method)

    def count(self, method):
        return [argument for name, argument in self.calls if name == method]

    async def get_global_commands(self, application_id):
        await self._call("list")
        return list(self.commands.values())

    async def get_global_command(self, application_id, command_id):
        await self._call("get", command_id)
        return self.commands[str(command_id)]

    async def upsert_global_command(self, application_id, payload):
        await self._call("upsert", payload["name"])
        self.next_id += 1
        data = dict(payload, id=str(self.next_id), application_id=str(application_id))
        self.commands[data["id"]] = data
        return data

    async def edit_global_command(self, application_id, command_id, payload):
        await self._call("edit", str(command_id))
        data = dict(self.commands[str(command_id)], **payload)
        self.commands[str(command_id)] = data
        return data

    async def delete_global_command(self, application_id, command_id):
        await self._call("delete", str(command_id))
        del self.commands[str(command_id)]


def install(client, *commands):
    fake = FakeHTTP(*commands)
    for method in (
        "get_global_commands",
        "get_global_command",
        "upsert_global_command",
        "edit_global_command",
        "delete_global_command",
    ):
        setattr(client.http, method, getattr(fake, method))
    client._application_id_value = APPLICATION_ID
    return fake


def command(name, description="No description."):
    async def callback(ctx):
        pass

    return Command(callback, name=name, description=description)


async def ready(client):
    client._ready.set()


def sync(client, times=1, concurrent=False):
    async def main():
        await ready(client)
        if concurrent:
            await asyncio.gather(*(client._sync_command_task() for _ in range(times)))
        else:
            for _ in range(times):
                await client._sync_command_task()

    run(client, main())


def cached_names(client):
    return [sorted(x) for x in client._fetch_interactions]


@pytest.mark.parametrize("concurrent", [False, True])
def test_global_sync_deletes_once(client, concurrent):
    fake = install(client, payload(1, "keep"), payload(2, "drop"))
    client.global_sync_command = True
    client.add_interaction(command("keep"), sync_command=False)

    sync(client, times=2, concurrent=concurrent)

    assert fake.count("delete") == ["2"]
    assert cached_names(client) == [["keep"], [], []]


def test_global_sync_retries_after_failure(client):
    fake = install(client, payload(1, "a"), payload(2, "b"))
    client.global_sync_command = True
    fake.failures["delete"] = 1

    with pytest.raises(RuntimeError):
        sync(client)
    sync(client, times=2)

    assert fake.commands == {}
    assert fake.count("delete") == ["1", "1", "2"]


def test_entry_point_command_is_left_alone(client):
    fake = install(client, payload(1, "launch", type=4), payload(2, "drop"))
    client.global_sync_command = True

    sync(client)

    assert fake.count("delete") == ["2"]
    assert list(fake.commands) == ["1"]
    assert cached_names(client) == [[], [], []]


def test_pending_registration_survives_failure(client):
    fake = install(client, payload(1, "drop"))
    client.global_sync_command = True
    client.add_interaction(command("first"), sync_command=True)
    client.add_interaction(command("second"), sync_command=True)
    fake.failures["upsert"] = 1

    with pytest.raises(RuntimeError):
        sync(client)
    # The other command and the global deletion are not held back.
    assert fake.count("upsert") == ["first", "second"]
    assert fake.count("delete") == ["1"]

    sync(client, times=2)
    assert fake.count("upsert") == ["first", "second", "first"]
    assert sorted(x["name"] for x in fake.commands.values()) == ["first", "second"]


def test_pending_removal_survives_failure(client):
    fake = install(client, payload(1, "old"))
    old = command("old")
    client.add_interaction(old, sync_command=False)
    client.delete_interaction(old, sync_command=True)
    fake.failures["delete"] = 1

    with pytest.raises(RuntimeError):
        sync(client)
    sync(client, times=2)

    assert fake.count("delete") == ["1", "1"]
    assert fake.commands == {}


def test_failed_registration_is_dropped_once_removed(client):
    fake = install(client)
    new = command("new")
    client.add_interaction(new, sync_command=True)
    fake.failures["upsert"] = 1

    with pytest.raises(RuntimeError):
        sync(client)
    client.delete_interaction(new, sync_command=False)
    sync(client)

    assert fake.count("upsert") == ["new"]


def test_register_edit_delete_update_the_cache(client):
    fake = install(client)

    async def main():
        await client.fetch_commands()
        new = SlashCommand(name="new", description="one")
        data = await client.register_command(new)
        assert data["id"] == "1001"
        assert client._fetch_interactions[0]["new"].description == "one"

        new.description = "two"
        data = await client.edit_command(new)
        assert data["description"] == "two"
        assert client._fetch_interactions[0]["new"].description == "two"

        new.name = "renamed"
        await client.edit_command(new, command_id=1001)
        assert cached_names(client) == [["renamed"], [], []]

        assert await client.delete_command(new) is None
        assert cached_names(client) == [[], [], []]
        await client.register_command(new)

    run(client, main())
    assert fake.count("list") == [None]


def test_fetch_command_uses_cache_by_id(client):
    fake = install(client, payload(1, "chat"), payload(2, "who", type=2))

    async def main():
        assert (await client.fetch_command(1, use_cached=True)).name == "chat"
        assert (await client.fetch_command(2, use_cached=True)).name == "who"
        assert fake.count("get") == []

        fake.commands["3"] = payload(3, "msg", type=3)
        assert (await client.fetch_command(3, use_cached=True)).name == "msg"
        assert (await client.fetch_command(3, use_cached=True)).name == "msg"
        assert fake.count("get") == [3]
        assert cached_names(client) == [["chat"], ["who"], ["msg"]]

        await client.fetch_command(2, True, ApplicationCommandType.USER)
        assert fake.count("get") == [3]

    run(client, main())


def test_remove_setup_hook(client):
    async def hook():
        pass

    async def other():
        pass

    client.add_setup_hook(hook)
    client.remove_setup_hook(other)
    client.remove_setup_hook(hook)
    assert client._multiple_setup_hook == []


def app_info(team_members=None):
    data = {
        "id": str(APPLICATION_ID),
        "name": "app",
        "icon": None,
        "description": "",
        "summary": "",
        "verify_key": "",
        "bot_public": True,
        "bot_require_code_grant": False,
        "owner": make_user(),
    }
    if team_members is not None:
        data["team"] = {
            "id": "1",
            "name": "team",
            "icon": None,
            "owner_user_id": str(USER_ID),
            "members": [
                {
                    "membership_state": 2,
                    "role": role,
                    "user": make_user(id=str(user_id)),
                }
                for user_id, role in team_members
            ],
        }
    return data


def install_app_info(client, data):
    calls = []

    async def application_info():
        calls.append(None)
        return data

    client.http.application_info = application_info
    return calls


def users(*ids):
    return [discord.Object(id=x) for x in ids]


def test_is_owner_single_owner(client):
    calls = install_app_info(client, app_info())

    async def main():
        return [await client.is_owner(x) for x in users(USER_ID, 1, USER_ID)]

    assert run(client, main()) == [True, False, True]
    assert len(calls) == 1


@pytest.mark.parametrize(
    "members, expected",
    [
        (
            [(11, "admin"), (12, "developer"), (13, "read_only")],
            [True, True, False, False],
        ),
    ],
)
def test_is_owner_team(client, members, expected):
    calls = install_app_info(client, app_info(members))

    async def main():
        return [await client.is_owner(x) for x in users(11, 12, 13, USER_ID)]

    assert run(client, main()) == expected
    assert len(calls) == 1


def test_is_owner_team_without_owners(client):
    install_app_info(client, app_info([(13, "read_only")]))

    async def main():
        return [await client.is_owner(x) for x in users(13, USER_ID)]

    assert run(client, main()) == [False, False]


def test_is_owner_combined_with_commands_bot():
    class Bot(ClientBase, commands.Bot):
        pass

    bot = Bot(command_prefix="!", intents=discord.Intents.default())
    calls = install_app_info(bot, app_info())

    async def main():
        return [await bot.is_owner(x) for x in users(USER_ID, 1)]

    assert run(bot, main()) == [True, False]
    assert len(calls) == 1


def slow_delete(client, fake):
    """Keep DELETE in flight long enough for every other task to run."""

    async def delete_global_command(application_id, command_id):
        await asyncio.sleep(0.02)
        await fake.delete_global_command(application_id, command_id)

    client.http.delete_global_command = delete_global_command


def remote(fake):
    return {x["name"]: x["description"] for x in fake.commands.values()}


def while_ready(client, action):
    """Run ``action`` on a ready client with a loaded cache, then finish its syncs."""

    async def main():
        await ready(client)
        await client.fetch_commands()
        action()
        await settle()
        raise_event_errors(client)

    run(client, main())


@pytest.mark.parametrize("description", ["No description.", "changed"])
def test_reload_keeps_command_on_discord(client, description):
    fake = install(client, payload(1, "cmd"))
    slow_delete(client, fake)
    old = command("cmd")
    client.add_interaction(old, sync_command=False)
    client.global_sync_command = True

    def reload():
        client.delete_interaction(old)
        client.add_interaction(command("cmd", description))

    while_ready(client, reload)

    assert remote(fake) == {"cmd": description}
    assert fake.count("delete") == []


def test_runtime_removal_deletes_command(client):
    fake = install(client, payload(1, "cmd"))
    slow_delete(client, fake)
    old = command("cmd")
    client.add_interaction(old, sync_command=False)

    while_ready(client, lambda: client.delete_interaction(old, sync_command=True))

    assert remote(fake) == {}


def test_runtime_addition_registers_command(client):
    fake = install(client)

    while_ready(
        client, lambda: client.add_interaction(command("cmd"), sync_command=True)
    )

    assert remote(fake) == {"cmd": "No description."}


def test_addition_removed_at_once_is_absent(client):
    fake = install(client)
    client.global_sync_command = True
    new = command("cmd")

    def action():
        client.add_interaction(new)
        client.delete_interaction(new)

    while_ready(client, action)

    assert remote(fake) == {}


@pytest.mark.parametrize("existing", [True, False])
def test_delete_add_delete_is_absent(client, existing):
    fake = install(client, *([payload(1, "cmd")] if existing else []))
    slow_delete(client, fake)
    old = command("cmd")
    client.add_interaction(old, sync_command=False)
    client.global_sync_command = True

    def action():
        client.delete_interaction(old)
        new = command("cmd", "changed")
        client.add_interaction(new)
        client.delete_interaction(new)

    while_ready(client, action)

    assert remote(fake) == {}


def test_addition_during_delete_is_registered(client):
    fake = install(client, payload(1, "cmd"))
    slow_delete(client, fake)
    old = command("cmd")
    client.add_interaction(old, sync_command=False)
    client.global_sync_command = True

    async def main():
        await ready(client)
        client.delete_interaction(old)
        await asyncio.sleep(0.005)
        client.add_interaction(command("cmd", "changed"))
        await settle()
        raise_event_errors(client)

    run(client, main())

    assert remote(fake) == {"cmd": "changed"}


def test_command_added_during_global_deletion_is_kept(client):
    fake = install(client, payload(1, "a"), payload(2, "b"))
    slow_delete(client, fake)
    client.global_sync_command = True

    async def main():
        await ready(client)
        task = asyncio.ensure_future(client._sync_command_task())
        await asyncio.sleep(0.005)
        client.add_interaction(command("b"))
        await task
        await settle()
        raise_event_errors(client)

    run(client, main())

    assert list(remote(fake)) == ["b"]
    assert fake.count("delete") == ["1"]


def test_is_owner_check(client):
    install_app_info(client, app_info())

    class Context:
        def __init__(self):
            self.client = client
            self.author = users(USER_ID)[0]

    async def target(ctx):
        pass

    predicate = checks.is_owner().predicate
    assert run(client, predicate(Context())) is True
