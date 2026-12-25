"""Permission settings of commands, and the permissions that Discord sends."""

import aiohttp
import discord
import pytest
from discord.ext import interaction

from ..mock_discord import (
    APPLICATION_ID,
    GUILD_ID,
    ROLE_ID,
    command,
    component,
    member,
)


async def ban(ctx):
    pass


def register(*decorators) -> dict:
    """What is sent to Discord for a command with these decorators."""
    created = interaction.command(description="Ban")(ban)
    for decorator in decorators:
        created = decorator(created)
    return created.to_register_dict()


def test_definition():
    data = register(
        interaction.permission.guild_only(),
        interaction.permission.has_permission(ban_members=True),
        interaction.permission.install(user=False),
        interaction.permission.nsfw(),
    )
    ban_members = str(discord.Permissions(ban_members=True).value)
    assert data["default_member_permissions"] == ban_members
    assert data["contexts"] == [0]
    assert data["integration_types"] == [0]
    assert data["nsfw"] is True


@pytest.mark.parametrize(
    "error, name, arguments",
    [
        (TypeError, "has_permission", {"unknown": True}),
        (ValueError, "has_permission", {"ban_members": False}),
        (ValueError, "context", {"guild": False, "dm": False, "private": False}),
        (ValueError, "install", {"guild": False, "user": False}),
    ],
    ids=["unknown", "none", "no context", "no installation"],
)
def test_invalid_definition(error, name, arguments):
    with pytest.raises(error):
        getattr(interaction.permission, name)(**arguments)


def test_setting_given_twice():
    with pytest.raises(TypeError):
        register(interaction.permission.nsfw(), interaction.permission.nsfw(False))


async def test_permissions_of_the_user_and_the_bot(client, mock_discord):
    @interaction.command(description="Ban")
    async def ban(ctx):
        assert ctx.app_permissions.ban_members
        await ctx.send("Yes" if ctx.permissions.ban_members else "No", hidden=True)

    client.add_interaction_command(ban)
    allowed = discord.Permissions(ban_members=True)
    async with mock_discord.run(client):
        for permissions, content in (
            (allowed, "Yes"),
            (discord.Permissions.none(), "No"),
        ):
            payload = command(
                "ban", member=member(permissions), app_permissions=str(allowed.value)
            )
            response = await mock_discord.interact(payload)
            assert response["data"]["content"] == content


async def test_can_run_blocks_commands_and_buttons(mock_discord):
    class Client(interaction.Client):
        async def can_run(self, ctx) -> bool:
            return False

    client = Client(guild_ready_timeout=0)
    ran = []

    @interaction.command(description="Blocked")
    async def blocked(ctx):
        ran.append("command")

    @interaction.detect_component(custom_id="button")
    async def button(ctx):
        ran.append("button")

    @client.listener("on_interaction_command_error")
    @client.listener("on_component_permission_error")
    async def refuse(ctx, error):
        await ctx.send(type(error).__name__)

    client.add_interaction_command(blocked)
    client.add_detect_component(button)
    async with mock_discord.run(client):
        for payload in (command("blocked"), component("button")):
            response = await mock_discord.interact(payload)
            assert response["data"]["content"] == "CheckFailure"
    assert not ran


async def test_command_permissions_api(mock_discord):
    """The settings of a guild are changed with the OAuth2 token of a user."""
    role = interaction.CommandPermission(
        ROLE_ID, interaction.CommandPermissionType.ROLE, True
    )
    target = (APPLICATION_ID, GUILD_ID, 5)
    async with mock_discord.serve(), aiohttp.ClientSession() as session:
        api = interaction.CommandPermissionsAPI(session, "oauth")
        result = await api.edit_command_permissions(*target, [role])
        with pytest.raises(discord.Forbidden):
            api = interaction.CommandPermissionsAPI(session, "expired")
            await api.edit_command_permissions(*target, [role])
    assert result.permissions == [role]
    request = mock_discord.requests[0]
    assert (request.method, request.path) == (
        "PUT",
        f"/applications/{APPLICATION_ID}/guilds/{GUILD_ID}/commands/5/permissions",
    )
    assert request.json == {
        "permissions": [{"id": str(ROLE_ID), "type": 1, "permission": True}]
    }


def test_command_permissions_api_refuses_a_bot_token():
    with pytest.raises(ValueError):
        interaction.CommandPermissionsAPI(None, "Bot token")
