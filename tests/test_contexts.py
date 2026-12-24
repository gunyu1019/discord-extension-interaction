"""The contexts built from the interactions that discord.py receives."""

import datetime

import discord
import pytest

import discord.ext.interaction as interaction
from discord.ext.interaction import checks, enums
from tests.helpers import (
    APPLICATION_ID,
    BOT_ID,
    CHANNEL_ID,
    DM_CHANNEL_ID,
    GUILD_ID,
    INTERACTION_ID,
    MESSAGE_ID,
    ROLE_ID,
    TIMESTAMP,
    USER_ID,
    add_guild,
    feed,
    make_guild,
    make_interaction,
    make_member,
    make_message,
    make_role,
    make_text_channel,
    make_user,
    run,
)

Type = discord.InteractionType

OTHER_ID = 100000000000000009
THREAD_ID = 200000000000000009
ATTACHMENT_ID = 400000000000000001


def make_thread(**overrides):
    data = {
        "id": str(THREAD_ID),
        "type": 11,
        "guild_id": str(GUILD_ID),
        "parent_id": str(CHANNEL_ID),
        "owner_id": str(USER_ID),
        "name": "thread",
        "member_count": 1,
        "message_count": 1,
        "rate_limit_per_user": 0,
        "last_message_id": None,
        "permissions": "0",
        "thread_metadata": {
            "archived": False,
            "auto_archive_duration": 60,
            "archive_timestamp": TIMESTAMP,
            "locked": False,
        },
    }
    data.update(overrides)
    return data


def make_resolved(**overrides):
    member = make_member()
    del member["user"]
    data = {
        "users": {str(USER_ID): make_user(), str(OTHER_ID): make_user(id=OTHER_ID)},
        # OTHER_ID is not a member, e.g. a user who left the guild.
        "members": {str(USER_ID): member},
        "roles": {str(ROLE_ID): make_role()},
        "channels": {
            str(CHANNEL_ID): make_text_channel(permissions="0"),
            str(THREAD_ID): make_thread(),
        },
        "attachments": {
            str(ATTACHMENT_ID): {
                "id": str(ATTACHMENT_ID),
                "filename": "file.txt",
                "size": 3,
                "url": "https://example.invalid/file.txt",
                "proxy_url": "https://example.invalid/proxy/file.txt",
            }
        },
    }
    data.update(overrides)
    return data


def option(type, name, value, **extra):
    return {"type": type, "name": name, "value": value, **extra}


def slash(*options, resolved=None, **extra):
    data = {"id": "1", "name": "cmd", "type": 1, "options": list(options), **extra}
    if resolved is not None:
        data["resolved"] = resolved
    return data


def place_guild(client, place):
    if place == "dm":
        return None
    guild = make_guild()
    if place == "cached guild":
        add_guild(client, guild)
    return guild


def receive(client, event, type, data, guild=None, **kwargs):
    """Feed one interaction and return the context that ``event`` was called with."""
    received = []

    async def listener(ctx):
        received.append(ctx)

    client.add_listener(listener, "on_" + event)
    if event == "interaction_command" and not any(client._interactions):
        # The event is only dispatched when a command of the type is registered.
        for decorator in (interaction.command, interaction.user, interaction.context):

            @decorator(name="placeholder")
            async def placeholder(ctx):
                pass

            client.add_interaction(placeholder, sync_command=False)
    payload = make_interaction(type, data, guild=guild, **kwargs)
    run(client, feed(client, "INTERACTION_CREATE", payload))
    client.remove_listener(listener, "on_" + event)
    assert len(received) == 1
    return received[0]


def receive_command(client, data, guild=None, **kwargs):
    return receive(
        client, "interaction_command", Type.application_command, data, guild, **kwargs
    )


# Common attributes
@pytest.mark.parametrize("place", ["cached guild", "uncached guild", "dm"])
def test_common_attributes(client, place):
    guild = place_guild(client, place)
    ctx = receive_command(client, slash(), guild)

    assert isinstance(ctx, interaction.ApplicationContext)
    assert isinstance(ctx.interaction, discord.Interaction)
    assert ctx.client is client
    assert ctx.id == INTERACTION_ID
    assert ctx.version == 1
    assert ctx.type is Type.application_command
    assert ctx.token == "interaction-token"
    assert ctx.application == APPLICATION_ID
    assert ctx.created_at == discord.utils.snowflake_time(INTERACTION_ID)
    assert isinstance(ctx.created_at, datetime.datetime)
    assert ctx.locale is enums.Locale.american_english
    assert ctx.author.id == USER_ID
    assert ctx.voice_client is None
    assert (ctx.deferred, ctx.responded) == (False, False)
    assert ctx.data.id == INTERACTION_ID
    assert ctx.data.application_id == APPLICATION_ID
    assert ctx.data.token == "interaction-token"
    assert ctx.http is client.interaction_http

    assert (ctx.application_type, ctx.name, ctx.command_id) == (1, "cmd", "1")
    assert ctx.is_context is False
    assert ctx.content == "/cmd "

    if guild is None:
        assert ctx.guild is None and ctx.guild_id is None
        assert ctx.guild_locale is None
        assert ctx.channel_id == DM_CHANNEL_ID
        assert isinstance(ctx.channel, discord.DMChannel)
        assert isinstance(ctx.author, discord.User)
        assert ctx.me is client.user
    else:
        assert ctx.guild.id == ctx.guild_id == GUILD_ID
        assert ctx.guild_locale is discord.Locale.american_english
        assert ctx.channel.id == ctx.channel_id == CHANNEL_ID
        assert isinstance(ctx.channel, discord.TextChannel)
        assert isinstance(ctx.author, discord.Member)
        assert isinstance(ctx.me, discord.Member) and ctx.me.id == BOT_ID
    if place == "cached guild":
        assert ctx.guild is client.get_guild(GUILD_ID)
        assert ctx.channel is ctx.guild.get_channel(CHANNEL_ID)
        assert ctx.me is ctx.guild.me


@pytest.mark.parametrize("cached", [True, False])
def test_thread(client, cached):
    guild = make_guild(threads=[make_thread()] if cached else [])
    add_guild(client, guild)
    ctx = receive_command(client, slash(), guild, channel=make_thread())

    assert isinstance(ctx.channel, discord.Thread)
    assert ctx.channel.id == ctx.channel_id == THREAD_ID
    assert ctx.channel.parent_id == CHANNEL_ID
    if cached:
        assert ctx.channel is ctx.guild.get_thread(THREAD_ID)


@pytest.mark.parametrize("place", ["cached guild", "uncached guild"])
def test_bot_checks_use_me(client, place):
    ctx = receive_command(client, slash(), place_guild(client, place))

    with pytest.raises(checks.BotMissingRole):
        run(client, checks.bot_has_role(ROLE_ID).predicate(ctx))
    with pytest.raises(checks.BotMissingPermissions):
        run(client, checks.bot_has_guild_permissions(ban_members=True).predicate(ctx))


def test_locale_keeps_unknown_value(client):
    ctx = receive_command(client, slash(), locale="xx-YY")

    assert ctx.locale.value == "xx-YY"


@pytest.mark.parametrize("place", ["cached guild", "uncached guild", "dm"])
def test_send_works_with_the_received_context(client, place):
    guild = place_guild(client, place)
    ctx = receive_command(client, slash(), guild)
    requests = []

    async def request(route, **kwargs):
        requests.append((route.method, route.url))
        return {
            "interaction": {"id": str(INTERACTION_ID), "type": 2},
            "resource": {"type": 4, "message": make_message(guild)},
        }

    client.http.request = request
    message = run(client, ctx.send("content"))

    url = f"/interactions/{INTERACTION_ID}/interaction-token/callback"
    assert requests[0][0] == "POST" and requests[0][1].endswith(url)
    assert isinstance(message, interaction.Message)
    assert message.channel is ctx.channel


# Options
def test_every_option_type(client):
    guild = make_guild()
    cached = add_guild(client, guild)
    ctx = receive_command(
        client,
        slash(
            option(3, "string", "text"),
            option(4, "integer", 3),
            option(5, "boolean", False),
            option(6, "user", str(USER_ID)),
            option(7, "channel", str(CHANNEL_ID)),
            option(8, "role", str(ROLE_ID)),
            option(9, "mention_user", str(USER_ID)),
            option(9, "mention_role", str(ROLE_ID)),
            option(10, "number", 2),
            option(11, "attachment", str(ATTACHMENT_ID)),
            resolved=make_resolved(),
        ),
        guild,
    )
    options = ctx.options

    assert list(options) == [
        "string",
        "integer",
        "boolean",
        "user",
        "channel",
        "role",
        "mention_user",
        "mention_role",
        "number",
        "attachment",
    ]
    assert options["string"] == "text"
    assert options["integer"] == 3
    assert options["boolean"] is False
    assert isinstance(options["user"], discord.Member)
    assert options["user"].id == USER_ID
    assert options["channel"] is cached.get_channel(CHANNEL_ID)
    assert isinstance(options["role"], discord.Role)
    assert options["role"].id == ROLE_ID
    assert isinstance(options["mention_user"], discord.Member)
    assert isinstance(options["mention_role"], discord.Role)
    assert options["number"] == 2.0 and isinstance(options["number"], float)
    assert isinstance(options["attachment"], discord.Attachment)
    assert options["attachment"].filename == "file.txt"
    assert ctx.option_focused == []
    assert ctx.content.startswith("/cmd text 3 False ")


def test_options_without_cache(client):
    ctx = receive_command(
        client,
        slash(
            option(6, "member", str(USER_ID)),
            option(6, "user", str(OTHER_ID)),
            option(7, "channel", str(CHANNEL_ID)),
            option(7, "thread", str(THREAD_ID)),
            option(8, "role", str(ROLE_ID)),
            resolved=make_resolved(),
        ),
        make_guild(),
    )

    assert isinstance(ctx.options["member"], discord.Member)
    assert isinstance(ctx.options["user"], discord.User)
    assert isinstance(ctx.options["channel"], discord.app_commands.AppCommandChannel)
    assert ctx.options["channel"].id == CHANNEL_ID
    assert isinstance(ctx.options["thread"], discord.app_commands.AppCommandThread)
    assert ctx.options["role"].id == ROLE_ID


def test_cached_thread_option(client):
    guild = make_guild(threads=[make_thread()])
    cached = add_guild(client, guild)
    ctx = receive_command(
        client,
        slash(option(7, "thread", str(THREAD_ID)), resolved=make_resolved()),
        guild,
    )

    assert ctx.options["thread"] is cached.get_thread(THREAD_ID)


def test_options_in_dm(client):
    resolved = {"users": {str(USER_ID): make_user()}}
    ctx = receive_command(
        client, slash(option(6, "user", str(USER_ID)), resolved=resolved)
    )

    assert isinstance(ctx.options["user"], discord.User)


def test_subcommand_options(client):
    data = slash(
        {"type": 1, "name": "sub", "options": [option(4, "count", 1)]},
    )
    ctx = receive_command(client, data)
    sub = ctx.options["subcommand"]

    assert list(ctx.options) == ["subcommand"]
    assert isinstance(sub, interaction.SubcommandContext)
    assert (sub.name, sub.options) == ("sub", {"count": 1})
    assert sub.interaction is ctx.interaction


def test_subcommand_group_options(client):
    data = slash(
        {
            "type": 2,
            "name": "group",
            "options": [
                {
                    "type": 1,
                    "name": "sub",
                    "options": [option(6, "who", str(USER_ID))],
                }
            ],
        },
        resolved=make_resolved(),
    )
    ctx = receive_command(client, data, make_guild())
    group = ctx.options["subcommand_group"]
    sub = group.options["subcommand"]

    assert (group.name, sub.name) == ("group", "sub")
    assert isinstance(sub.options["who"], discord.Member)


# target()
@pytest.mark.parametrize("place", ["cached guild", "uncached guild"])
def test_user_command_target(client, place):
    data = {
        "id": "1",
        "name": "menu",
        "type": 2,
        "target_id": str(USER_ID),
        "resolved": make_resolved(),
    }
    ctx = receive_command(client, data, place_guild(client, place))

    assert ctx.application_type == 2
    assert int(ctx.target_id) == USER_ID
    assert type(ctx.target("users")) is discord.User
    assert ctx.target("users").id == USER_ID
    member = ctx.target("members")
    assert isinstance(member, discord.Member)
    assert member.id == USER_ID and member.guild.id == GUILD_ID

    assert ctx.target("users", OTHER_ID).id == OTHER_ID
    assert ctx.target("members", OTHER_ID) is None
    role = ctx.target("roles", ROLE_ID)
    assert isinstance(role, discord.Role) and role.id == ROLE_ID
    channel = ctx.target("channels", CHANNEL_ID)
    assert channel.id == CHANNEL_ID
    if place == "cached guild":
        assert channel is ctx.guild.get_channel(CHANNEL_ID)
    assert ctx.content == "/menu"


@pytest.mark.parametrize("place", ["cached guild", "uncached guild", "dm"])
def test_message_command_target(client, place):
    guild = place_guild(client, place)
    button = {"type": 2, "style": 1, "label": "label", "custom_id": "button"}
    message = make_message(
        guild, components=[{"type": 1, "id": 1, "components": [{"id": 2, **button}]}]
    )
    data = {
        "id": "1",
        "name": "menu",
        "type": 3,
        "target_id": str(MESSAGE_ID),
        "resolved": {"messages": {str(MESSAGE_ID): message}},
    }
    ctx = receive_command(client, data, guild)
    target = ctx.target("message")

    assert isinstance(target, interaction.Message)
    assert target.id == MESSAGE_ID
    assert target.content == "content"
    assert target.channel.id == ctx.channel_id
    assert isinstance(target.components[0], interaction.ActionRow)
    assert target.components[0].components[0].custom_id == "button"


@pytest.mark.parametrize(
    "target_type", ["message", "members", "users", "roles", "channels", "unknown"]
)
def test_target_not_found(client, target_type):
    ctx = receive_command(client, slash(resolved=make_resolved()), make_guild())

    assert ctx.target(target_type) is None
    assert ctx.target(target_type, 1) is None


# Components
def test_button(client):
    guild = make_guild()
    add_guild(client, guild)
    ctx = receive(
        client,
        "components",
        Type.component,
        {"custom_id": "button", "component_type": 2},
        guild,
        message=make_message(guild),
    )

    assert isinstance(ctx, interaction.ComponentsContext)
    assert ctx.type is Type.component
    assert (ctx.custom_id, ctx.component_type, ctx.values) == ("button", 2, [])
    assert isinstance(ctx.message, interaction.Message)
    assert ctx.message.id == MESSAGE_ID
    assert ctx.message.channel is ctx.channel


@pytest.mark.parametrize("component_type, values", [(3, ["a", "b"]), (5, [])])
def test_select(client, component_type, values):
    ctx = receive(
        client,
        "components",
        Type.component,
        {
            "custom_id": "select",
            "component_type": component_type,
            "values": ["a", "b"],
        },
        message=make_message(),
    )

    assert ctx.component_type == component_type
    assert ctx.values == values


# Autocomplete
def test_autocomplete(client):
    ctx = receive(
        client,
        "autocomplete",
        Type.autocomplete,
        slash(
            option(3, "done", "text"),
            option(10, "typing", "", focused=True),
            option(6, "user", str(USER_ID)),
        ),
    )

    assert isinstance(ctx, interaction.AutocompleteContext)
    assert ctx.type is Type.autocomplete
    assert ctx.name == "cmd"
    assert ctx.option_focused == ["typing"]
    assert ctx.options["done"] == "text"
    # Discord sends no resolved data for autocomplete.
    assert ctx.options["user"] == discord.Object(USER_ID)


@pytest.mark.parametrize(
    "typed, expected", [("1.5", 1.5), ("2", 2.0), (0.5, 0.5), ("1.5x", "1.5x")]
)
def test_autocomplete_focused_number(client, typed, expected):
    data = slash(option(10, "typing", typed, focused=True))
    ctx = receive(client, "autocomplete", Type.autocomplete, data)

    assert ctx.options["typing"] == expected
    assert type(ctx.options["typing"]) is type(expected)


def test_autocomplete_in_subcommand(client):
    ctx = receive(
        client,
        "autocomplete",
        Type.autocomplete,
        slash(
            {
                "type": 1,
                "name": "sub",
                "options": [option(3, "typing", "te", focused=True)],
            }
        ),
    )
    sub = ctx.options["subcommand"]

    assert sub.option_focused == ["typing"]
    assert sub.options == {"typing": "te"}


# Modal
def test_modal(client):
    ctx = receive(
        client,
        "modal",
        Type.modal_submit,
        {
            "custom_id": "modal",
            "components": [
                {
                    "type": 1,
                    "components": [{"type": 4, "custom_id": "text", "value": "value"}],
                }
            ],
        },
    )

    assert isinstance(ctx, interaction.ModalContext)
    assert ctx.type is Type.modal_submit
    assert ctx.custom_id == "modal"
    assert [(x.custom_id, x.value) for x in ctx.components] == [("text", "value")]
