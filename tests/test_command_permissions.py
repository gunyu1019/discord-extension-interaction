import asyncio
import json
import logging

import discord
import pytest

import discord.ext.interaction as interaction

TOKEN = "secret-access-token"
APP, GUILD, COMMAND, ROLE = 100, 200, 300, 400
BASE = "https://discord.com/api/v10"


class FakeResponse:
    reason = "Reason"

    def __init__(self, status, body, headers=None):
        self.status = status
        self.headers = headers or {}
        self._body = body if isinstance(body, str) else json.dumps(body)
        # aiohttp exposes the sent headers here.
        self.request_info = None

    async def text(self):
        return self._body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class FakeSession:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []
        self.closed = False

    def request(self, method, url, **kwargs):
        self.requests.append((method, url, kwargs))
        response = self.responses.pop(0)
        response.request_info = kwargs["headers"]
        return response

    async def close(self):
        self.closed = True


def returned(*permissions, id=COMMAND):
    return {
        "id": str(id),
        "application_id": str(APP),
        "guild_id": str(GUILD),
        "permissions": list(permissions),
    }


ALLOW_ROLE = {"id": str(ROLE), "type": 1, "permission": True}


def role(id=ROLE, permission=True):
    return interaction.CommandPermission(
        id, interaction.CommandPermissionType.ROLE, permission
    )


@pytest.fixture
def sleeps(monkeypatch):
    waited = []

    async def sleep(seconds):
        waited.append(seconds)

    monkeypatch.setattr(asyncio, "sleep", sleep)
    return waited


def run(session, method, *args):
    api = interaction.CommandPermissionsAPI(session, TOKEN)
    return asyncio.run(getattr(api, method)(*args))


def test_edit_sends_bearer_put_and_returns_permissions():
    session = FakeSession(FakeResponse(200, returned(ALLOW_ROLE)))
    result = run(
        session,
        "edit_command_permissions",
        str(APP),
        discord.Object(GUILD),
        COMMAND,
        [role()],
    )

    ((method, url, kwargs),) = session.requests
    assert method == "PUT"
    assert url == f"{BASE}/applications/100/guilds/200/commands/300/permissions"
    assert kwargs["headers"]["Authorization"] == f"Bearer {TOKEN}"
    assert kwargs["json"] == {"permissions": [ALLOW_ROLE]}
    assert kwargs["raise_for_status"] is False
    assert (result.id, result.application_id, result.guild_id) == (COMMAND, APP, GUILD)
    assert result.permissions == [role()]
    assert session.closed is False


def test_fetch_one_and_whole_guild():
    session = FakeSession(
        FakeResponse(200, returned(ALLOW_ROLE)),
        FakeResponse(200, [returned(ALLOW_ROLE), returned(id=APP)]),
    )
    api = interaction.CommandPermissionsAPI(session, TOKEN)

    async def main():
        return (
            await api.fetch_command_permissions(APP, GUILD, COMMAND),
            await api.fetch_guild_command_permissions(APP, GUILD),
        )

    one, many = asyncio.run(main())

    assert [(m, u) for m, u, _ in session.requests] == [
        ("GET", f"{BASE}/applications/100/guilds/200/commands/300/permissions"),
        ("GET", f"{BASE}/applications/100/guilds/200/commands/permissions"),
    ]
    assert all("json" not in kwargs for *_, kwargs in session.requests)
    assert one.permissions == [role()]
    assert [(item.id, len(item.permissions)) for item in many] == [(300, 1), (100, 0)]
    assert session.closed is False


def test_constants_of_the_documentation():
    everyone = interaction.CommandPermission.everyone(discord.Object(GUILD), False)
    channels = interaction.CommandPermission.all_channels(str(GUILD), True)

    assert everyone.to_dict() == {"id": "200", "type": 1, "permission": False}
    assert channels.to_dict() == {"id": "199", "type": 3, "permission": True}


@pytest.mark.parametrize(
    "args, error",
    [
        (("abc", 1, True), ValueError),
        ((None, 1, True), TypeError),
        ((True, 1, True), TypeError),
        ((ROLE, 4, True), ValueError),
        ((ROLE, 1, 1), TypeError),
    ],
)
def test_invalid_permission_is_rejected(args, error):
    with pytest.raises(error):
        interaction.CommandPermission(*args)


@pytest.mark.parametrize(
    "permissions, error",
    [
        ([role(i) for i in range(101)], ValueError),
        ([role(), role(permission=False)], ValueError),
        ([ALLOW_ROLE], TypeError),
    ],
)
def test_invalid_edit_sends_nothing(permissions, error):
    session = FakeSession()
    with pytest.raises(error):
        run(session, "edit_command_permissions", APP, GUILD, COMMAND, permissions)
    assert session.requests == []


def test_hundred_entries_and_empty_list_are_sent():
    for permissions in ([role(i) for i in range(100)], []):
        session = FakeSession(FakeResponse(200, returned()))
        run(session, "edit_command_permissions", APP, GUILD, COMMAND, permissions)
        assert len(session.requests[0][2]["json"]["permissions"]) == len(permissions)


def test_same_id_for_different_target_types_is_not_a_duplicate():
    session = FakeSession(FakeResponse(200, returned()))
    permissions = [role(), interaction.CommandPermission(ROLE, 2, True)]
    run(session, "edit_command_permissions", APP, GUILD, COMMAND, permissions)
    assert len(session.requests) == 1


@pytest.mark.parametrize("token", [f"Bot {TOKEN}", f"bot {TOKEN}"])
def test_bot_token_is_rejected_with_the_reason(token):
    with pytest.raises(ValueError, match="bot token") as info:
        interaction.CommandPermissionsAPI(FakeSession(), token)
    assert TOKEN not in str(info.value)


@pytest.mark.parametrize("token", ["", f"Bearer {TOKEN}", f"{TOKEN}\n"])
def test_malformed_token_is_rejected_without_quoting_it(token):
    with pytest.raises(ValueError) as info:
        interaction.CommandPermissionsAPI(FakeSession(), token)
    assert TOKEN not in str(info.value)


def test_repr_does_not_contain_the_token():
    assert TOKEN not in repr(interaction.CommandPermissionsAPI(FakeSession(), TOKEN))


@pytest.mark.parametrize(
    "status, error",
    [
        (401, discord.HTTPException),
        (403, discord.Forbidden),
        (404, discord.NotFound),
        (502, discord.DiscordServerError),
    ],
)
def test_errors_are_discord_exceptions_without_the_token(status, error, sleeps):
    body = {"code": 50013, "message": "Missing Permissions"}
    session = FakeSession(FakeResponse(status, body))
    with pytest.raises(error) as info:
        run(session, "fetch_command_permissions", APP, GUILD, COMMAND)

    assert (info.value.status, info.value.code) == (status, 50013)
    assert TOKEN not in str(info.value)
    assert not hasattr(info.value.response, "request_info")
    assert len(session.requests) == 1 and sleeps == []


def test_rate_limit_waits_retry_after_and_sends_again(sleeps, caplog):
    session = FakeSession(
        FakeResponse(429, {"retry_after": 1.5, "message": "limited"}),
        FakeResponse(429, "<html>", {"Retry-After": "3"}),
        FakeResponse(200, returned()),
    )
    with caplog.at_level(logging.DEBUG):
        run(session, "edit_command_permissions", APP, GUILD, COMMAND, [role()])

    assert sleeps == [1.5, 3.0]
    assert len(session.requests) == 3
    assert session.requests[0] == session.requests[2]
    assert "rate limited" in caplog.text and TOKEN not in caplog.text


def test_rate_limit_attempts_are_bounded(sleeps):
    session = FakeSession(
        *[FakeResponse(429, {"retry_after": 2, "message": "limited"})] * 5
    )
    with pytest.raises(discord.HTTPException) as info:
        run(session, "fetch_guild_command_permissions", APP, GUILD)

    assert info.value.status == 429
    assert len(session.requests) == 5
    assert sleeps == [2.0] * 4
    assert session.closed is False
