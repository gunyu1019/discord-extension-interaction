import asyncio

import discord
import pytest
from discord.ext.commands import errors

import discord.ext.interaction as interaction
from discord.ext.interaction import checks
from tests.helpers import (
    BOT_ID,
    CHANNEL_ID,
    GUILD_ID,
    ROLE_ID,
    USER_ID,
    add_guild,
    make_bot_user,
    make_guild,
    make_interaction,
    make_member,
    make_role,
    make_text_channel,
)

BOT_ROLE_ID = 200000000000000005
THREAD_ID = 200000000000000006

SEND = discord.Permissions(send_messages=True).value
MANAGE = discord.Permissions(manage_messages=True).value


def make_context(client, guild=None, channel=None, permissions=0, **overrides):
    payload = make_interaction(
        discord.InteractionType.application_command,
        {"id": "1", "name": "test", "type": 1},
        guild=guild,
        channel=channel,
        **overrides,
    )
    if guild is not None:
        payload["member"]["permissions"] = str(permissions)
        payload["member"]["roles"] = guild["members"][1]["roles"]
    return interaction.ApplicationContext(
        discord.Interaction(data=payload, state=client._connection), client
    )


def role_guild(client, **overrides):
    """A cached guild where the user and the bot each have one role."""
    payload = make_guild(
        owner_id="1",
        roles=[
            make_role(id=str(GUILD_ID), name="@everyone", position=0),
            make_role(permissions=str(MANAGE)),
            make_role(id=str(BOT_ROLE_ID), name="botrole", permissions=str(SEND)),
        ],
        members=[
            make_member(make_bot_user(), roles=[str(BOT_ROLE_ID)]),
            make_member(roles=[str(ROLE_ID)]),
        ],
        **overrides,
    )
    add_guild(client, payload)
    return payload


def run_check(decorator, ctx):
    return asyncio.run(decorator.predicate(ctx))


def make_thread():
    return {
        "id": str(THREAD_ID),
        "type": 11,
        "guild_id": str(GUILD_ID),
        "parent_id": str(CHANNEL_ID),
        "owner_id": str(USER_ID),
        "name": "thread",
        "message_count": 0,
        "member_count": 1,
        "rate_limit_per_user": 0,
        "thread_metadata": {
            "archived": False,
            "auto_archive_duration": 60,
            "archive_timestamp": "2026-01-01T00:00:00+00:00",
            "locked": False,
        },
    }


@pytest.fixture(params=["guild", "uncached", "thread", "dm"])
def permission_context(request, client):
    """Builds a context whose interaction carries the given permission bits."""

    def factory(user=0, bot=0):
        guild = channel = None
        if request.param == "guild":
            guild = role_guild(client)
        elif request.param == "uncached":
            guild = make_guild()
        elif request.param == "thread":
            guild = role_guild(client)
            channel = make_thread()
        return make_context(
            client, guild, channel, permissions=user, app_permissions=str(bot)
        )

    factory.kind = request.param
    return factory


def test_has_permissions(permission_context):
    check = checks.has_permissions(manage_messages=True)
    if permission_context.kind == "dm":
        # Discord sends no member permissions outside a guild.
        with pytest.raises(errors.MissingPermissions):
            run_check(check, permission_context())
        return
    assert run_check(check, permission_context(user=MANAGE)) is True
    with pytest.raises(errors.MissingPermissions) as info:
        run_check(check, permission_context(user=SEND, bot=MANAGE))
    assert info.value.missing_permissions == ["manage_messages"]


def test_bot_has_permissions(permission_context):
    check = checks.bot_has_permissions(manage_messages=True)
    assert run_check(check, permission_context(bot=MANAGE)) is True
    with pytest.raises(errors.BotMissingPermissions) as info:
        run_check(check, permission_context(user=MANAGE, bot=SEND))
    assert info.value.missing_permissions == ["manage_messages"]


@pytest.mark.parametrize(
    "check, error",
    [
        (checks.has_role(ROLE_ID), None),
        (checks.has_role("role"), None),
        (checks.has_role(BOT_ROLE_ID), errors.MissingRole),
        (checks.has_role("botrole"), errors.MissingRole),
        (checks.has_any_role("nothing", ROLE_ID), None),
        (checks.has_any_role(1, "role"), None),
        (checks.has_any_role(BOT_ROLE_ID, "botrole"), errors.MissingAnyRole),
        (checks.bot_has_role(BOT_ROLE_ID), None),
        (checks.bot_has_role("botrole"), None),
        (checks.bot_has_role(ROLE_ID), errors.BotMissingRole),
        (checks.bot_has_role("role"), errors.BotMissingRole),
        (checks.bot_has_any_role("nothing", BOT_ROLE_ID), None),
        (checks.bot_has_any_role(1, "botrole"), None),
        (checks.bot_has_any_role(ROLE_ID, "role"), errors.BotMissingAnyRole),
        (checks.has_guild_permissions(manage_messages=True), None),
        (checks.has_guild_permissions(send_messages=True), errors.MissingPermissions),
        (checks.bot_has_guild_permissions(send_messages=True), None),
        (
            checks.bot_has_guild_permissions(manage_messages=True),
            errors.BotMissingPermissions,
        ),
    ],
)
def test_cached_guild_checks(client, check, error):
    ctx = make_context(client, role_guild(client))
    assert ctx.me.id == BOT_ID
    if error is None:
        assert run_check(check, ctx) is True
    else:
        with pytest.raises(error):
            run_check(check, ctx)


@pytest.mark.parametrize(
    "check",
    [
        checks.has_role(ROLE_ID),
        checks.has_any_role(ROLE_ID),
        checks.bot_has_role(ROLE_ID),
        checks.bot_has_any_role(ROLE_ID),
        checks.has_guild_permissions(send_messages=True),
        checks.bot_has_guild_permissions(send_messages=True),
        checks.guild_only(),
    ],
)
def test_guild_checks_reject_dm(client, check):
    with pytest.raises(errors.NoPrivateMessage):
        run_check(check, make_context(client))


def test_guild_only_and_dm_only(client):
    guild_ctx = make_context(client, role_guild(client))
    dm_ctx = make_context(client)
    assert run_check(checks.guild_only(), guild_ctx) is True
    assert run_check(checks.dm_only(), dm_ctx) is True
    with pytest.raises(errors.PrivateMessageOnly):
        run_check(checks.dm_only(), guild_ctx)


def test_guild_only_and_dm_only_in_an_uncached_guild(client):
    ctx = make_context(client, make_guild())
    assert ctx.guild is None
    assert run_check(checks.guild_only(), ctx) is True
    with pytest.raises(errors.PrivateMessageOnly):
        run_check(checks.dm_only(), ctx)


def nsfw_channel(kind, nsfw):
    if kind == "text":
        return make_text_channel(nsfw=nsfw)
    types = {"voice": 2, "stage": 13, "forum": 15}
    return make_text_channel(
        type=types[kind], nsfw=nsfw, bitrate=64000, user_limit=0, available_tags=[]
    )


@pytest.mark.parametrize("cached", [True, False])
@pytest.mark.parametrize("kind", ["text", "voice", "stage", "forum", "thread"])
@pytest.mark.parametrize("nsfw", [True, False])
def test_is_nsfw(client, cached, kind, nsfw):
    if kind == "thread":
        channel = make_thread()
        parent = make_text_channel(nsfw=nsfw)
    else:
        channel = parent = nsfw_channel(kind, nsfw)
    guild = make_guild(channels=[parent])
    if cached:
        add_guild(client, guild)
    ctx = make_context(client, guild, channel)

    # The parent of a thread is unknown when the guild is not cached.
    if nsfw and (cached or kind != "thread"):
        assert run_check(checks.is_nsfw(), ctx) is True
    else:
        with pytest.raises(errors.NSFWChannelRequired):
            run_check(checks.is_nsfw(), ctx)


def test_is_nsfw_passes_in_dm(client):
    assert run_check(checks.is_nsfw(), make_context(client)) is True


def test_is_nsfw_unknown_channel_type(client):
    guild = make_guild()
    ctx = make_context(client, guild, make_text_channel(type=250))
    with pytest.raises(errors.NSFWChannelRequired):
        run_check(checks.is_nsfw(), ctx)


def test_check_any(client):
    ctx = make_context(client, role_guild(client))
    passing = checks.has_role(ROLE_ID)
    failing = checks.dm_only()
    assert run_check(checks.check_any(failing, passing), ctx) is True
    with pytest.raises(errors.CheckAnyFailure) as info:
        run_check(checks.check_any(failing, checks.has_role("nothing")), ctx)
    assert [type(e) for e in info.value.errors] == [
        errors.PrivateMessageOnly,
        errors.MissingRole,
    ]
