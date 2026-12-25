"""The contexts built from the interactions that discord.py receives."""

import datetime

import discord
import pytest

import discord.ext.interaction as interaction
from discord.ext.interaction.interaction import create_context
from tests.helpers import (
    APPLICATION_ID,
    BOT_ID,
    CHANNEL_ID,
    DM_CHANNEL_ID,
    FOREIGN_CHANNEL_ID,
    FOREIGN_GUILD_ID,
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
    make_user_installed_interaction,
    record_http,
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
    payload = make_interaction(type, data, guild=guild, **kwargs)
    return receive_payload(client, event, payload)


def receive_payload(client, event, payload):
    received = []

    async def listener(ctx):
        received.append(ctx)

    client.add_listener(listener, "on_" + event)
    if event == "interaction_command" and not any(client._interactions):
        # The event is only dispatched when a command of the type is registered.
        for decorator in (interaction.command, interaction.user, interaction.message):

            @decorator(name="placeholder")
            async def placeholder(ctx):
                pass

            client.add_interaction_command(placeholder, sync_command=False)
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
    assert ctx.locale is discord.Locale.american_english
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
    else:
        assert ctx.guild_id == GUILD_ID
        assert ctx.guild_locale is discord.Locale.american_english
        assert ctx.channel.id == ctx.channel_id == CHANNEL_ID
        assert isinstance(ctx.channel, discord.TextChannel)
    if place != "cached guild":
        assert ctx.guild is None
        assert type(ctx.author) is discord.User
        assert ctx.me is client.user
    else:
        assert isinstance(ctx.author, discord.Member)
        assert isinstance(ctx.me, discord.Member) and ctx.me.id == BOT_ID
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


def test_content_names_the_subcommand(client):
    option = {"type": 4, "name": "count", "value": 3}
    subcommand = {"type": 1, "name": "add", "options": [option]}
    data = {"id": "1", "name": "cmd", "type": 1}

    def content(*options):
        payload = make_interaction(2, {**data, "options": list(options)})
        value = discord.Interaction(data=payload, state=client._connection)
        return interaction.ApplicationContext(value, client).content

    assert content(subcommand) == "/cmd add 3"
    group = {"type": 2, "name": "group", "options": [subcommand]}
    assert content(group) == "/cmd group add 3"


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

    assert type(ctx.options["member"]) is discord.User
    assert type(ctx.options["user"]) is discord.User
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
    ctx = receive_command(client, data, place_guild(client, "cached guild"))
    group = ctx.options["subcommand_group"]
    sub = group.options["subcommand"]

    assert (group.name, sub.name) == ("group", "sub")
    assert isinstance(sub.options["who"], discord.Member)


# resolve_target()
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
    assert type(ctx.resolve_target("users")) is discord.User
    assert ctx.resolve_target("users").id == USER_ID
    member = ctx.resolve_target("members")
    if place == "cached guild":
        assert isinstance(member, discord.Member)
        assert member.id == USER_ID and member.guild.id == GUILD_ID
    else:
        assert member is None

    assert ctx.resolve_target("users", OTHER_ID).id == OTHER_ID
    assert ctx.resolve_target("members", OTHER_ID) is None
    role = ctx.resolve_target("roles", ROLE_ID)
    assert isinstance(role, discord.Role) and role.id == ROLE_ID
    channel = ctx.resolve_target("channels", CHANNEL_ID)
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
    target = ctx.resolve_target("message")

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

    assert ctx.resolve_target(target_type) is None
    assert ctx.resolve_target(target_type, 1) is None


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


@pytest.mark.parametrize("component_type", [3, 5])
def test_select(client, component_type):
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
    assert ctx.values == ["a", "b"]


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


@pytest.mark.parametrize("option_type", [3, 4, 10])
@pytest.mark.parametrize("typed", ["", "0", "-", "-1", "1.5", "2", "1.5x"])
def test_b31_focused_value_stays_a_string(client, option_type, typed):
    data = slash(option(option_type, "typing", typed, focused=True))
    ctx = receive(client, "autocomplete", Type.autocomplete, data)

    assert ctx.options["typing"] == typed
    assert type(ctx.options["typing"]) is str


@pytest.mark.parametrize("option_type, sent, expected", [(10, 0.5, "0.5"), (4, 3, "3")])
def test_b31_focused_number_sent_as_number(client, option_type, sent, expected):
    data = slash(option(option_type, "typing", sent, focused=True))
    ctx = receive(client, "autocomplete", Type.autocomplete, data)

    assert ctx.options["typing"] == expected


def nest(depth, *options):
    """``options`` directly, in a subcommand, or in a subcommand of a group."""
    options = list(options)
    for type, name in [(1, "sub"), (2, "group")][:depth]:
        options = [{"type": type, "name": name, "options": options}]
    return options


def innermost(ctx, depth):
    for key in ["subcommand_group", "subcommand"][2 - depth :]:
        ctx = ctx.options[key]
    return ctx


@pytest.mark.parametrize("depth", [0, 1, 2])
def test_b31_only_the_focused_value_is_a_string(client, depth):
    options = nest(
        depth,
        option(4, "integer", 0),
        option(10, "number", -2),
        option(5, "boolean", False),
        option(10, "typing", "", focused=True),
    )
    ctx = receive(client, "autocomplete", Type.autocomplete, slash(*options))

    values = innermost(ctx, depth).options
    # "required", which the user has not filled in yet, is simply missing.
    assert values == {"integer": 0, "number": -2.0, "boolean": False, "typing": ""}
    assert [type(x) for x in values.values()] == [int, float, bool, str]


@pytest.mark.parametrize("depth", [0, 1, 2])
def test_b32_option_focused_is_filled_on_every_level(client, depth):
    options = nest(
        depth, option(3, "done", "text"), option(3, "typing", "te", focused=True)
    )
    ctx = receive(client, "autocomplete", Type.autocomplete, slash(*options))

    assert ctx.option_focused == ["typing"]
    assert innermost(ctx, depth).option_focused == ["typing"]
    if depth == 2:
        assert ctx.options["subcommand_group"].option_focused == ["typing"]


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

    assert isinstance(ctx, interaction.ModalSubmitContext)
    assert ctx.type is Type.modal_submit
    assert ctx.custom_id == "modal"
    assert [(x.custom_id, x.value) for x in ctx.components] == [("text", "value")]


# Guilds that are not in the cache (B-13)
def receive_installed(client, type=Type.application_command, data=None, **overrides):
    """An interaction of a user-installed app in a guild the bot is not in."""
    event = {
        Type.application_command: "interaction_command",
        Type.component: "components",
        Type.autocomplete: "autocomplete",
        Type.modal_submit: "modal",
    }[type]
    payload = make_user_installed_interaction(type, data, **overrides)
    return receive_payload(client, event, payload)


def assert_uncached_guild(client, ctx):
    assert ctx.guild is None
    assert ctx.guild_id == FOREIGN_GUILD_ID
    assert type(ctx.author) is discord.User
    assert (ctx.author.id, ctx.author.name) == (USER_ID, "user")
    assert ctx.me is client.user
    assert ctx.voice_client is None
    assert ctx.channel.id == ctx.channel_id == FOREIGN_CHANNEL_ID


@pytest.mark.parametrize(
    "type, data, extra",
    [
        (Type.application_command, None, {}),
        (Type.component, {"custom_id": "b", "component_type": 2}, {"message": True}),
        (Type.autocomplete, slash(option(3, "typing", "", focused=True)), {}),
        (Type.modal_submit, {"custom_id": "modal", "components": []}, {}),
    ],
    ids=["command", "component", "autocomplete", "modal"],
)
def test_b13_uncached_guild(client, type, data, extra):
    if extra:
        extra = {"message": make_message(make_guild(id=str(FOREIGN_GUILD_ID)))}
    ctx = receive_installed(client, type, data, **extra)

    assert_uncached_guild(client, ctx)


def test_b13_uncached_guild_without_payload(client):
    data = make_user_installed_interaction(
        data=slash(option(6, "who", str(USER_ID)), resolved=make_resolved())
    )
    received = discord.Interaction(data=data, state=client._connection)

    ctx = create_context(received, client)

    assert_uncached_guild(client, ctx)
    assert type(ctx.options["who"]) is discord.User


def test_cached_guild_without_payload(client):
    guild = make_guild()
    cached = add_guild(client, guild)
    data = make_interaction(Type.application_command, slash(), guild=guild)
    received = discord.Interaction(data=data, state=client._connection)

    ctx = create_context(received, client)

    assert ctx.guild is cached
    assert ctx.channel is cached.get_channel(CHANNEL_ID)
    assert ctx.author is received.user and isinstance(ctx.author, discord.Member)


def test_b13_author_and_guild_do_not_change_with_the_cache(client):
    ctx = receive_command(client, slash(), make_guild())

    add_guild(client)

    assert ctx.guild is None
    assert type(ctx.author) is discord.User


@pytest.mark.parametrize("depth", [0, 1, 2])
def test_b13_resolved_options_of_an_uncached_guild(client, depth):
    options = nest(
        depth,
        option(6, "member", str(USER_ID)),
        option(8, "role", str(ROLE_ID)),
        option(9, "mention_user", str(USER_ID)),
        option(9, "mention_role", str(ROLE_ID)),
        option(11, "attachment", str(ATTACHMENT_ID)),
    )
    ctx = receive_installed(client, data=slash(*options, resolved=make_resolved()))

    values = innermost(ctx, depth).options
    assert type(values["member"]) is discord.User
    assert type(values["mention_user"]) is discord.User
    assert values["member"].id == values["mention_user"].id == USER_ID
    for name in ("role", "mention_role"):
        assert isinstance(values[name], discord.Role)
        assert (values[name].id, values[name].name) == (ROLE_ID, "role")
    assert values["attachment"].filename == "file.txt"


def test_b13_command_receives_a_user(client):
    received = []

    @interaction.command(name="cmd")
    async def command(ctx, who: discord.Member):
        received.append((ctx.guild, ctx.author, who))

    client.add_interaction_command(command, sync_command=False)
    data = slash(option(6, "who", str(USER_ID)), resolved=make_resolved())
    payload = make_user_installed_interaction(data=data)

    run(client, feed(client, "INTERACTION_CREATE", payload))

    ((guild, author, who),) = received
    assert guild is None
    assert type(author) is discord.User and type(who) is discord.User


# Channels (B-14)
def test_b14_uncached_thread_is_a_thread(client):
    thread = make_thread(guild_id=str(FOREIGN_GUILD_ID))
    payload = make_interaction(
        Type.application_command,
        slash(),
        guild=make_guild(id=str(FOREIGN_GUILD_ID)),
        channel=thread,
    )

    ctx = receive_payload(client, "interaction_command", payload)

    assert isinstance(ctx.channel, discord.Thread)
    assert ctx.channel.id == ctx.channel_id == THREAD_ID


@pytest.mark.parametrize("place", ["cached guild", "uncached guild", "dm"])
@pytest.mark.parametrize(
    "channel, channel_type",
    [
        ({"id": str(FOREIGN_CHANNEL_ID)}, None),
        ({"id": str(FOREIGN_CHANNEL_ID), "type": 99}, 99),
        (None, None),
    ],
    ids=["no type", "unknown type", "no channel object"],
)
def test_b14_channel_discord_py_can_not_build(client, place, channel, channel_type):
    guild = place_guild(client, place)
    payload = make_interaction(Type.application_command, slash(), guild=guild)
    payload["channel_id"] = str(FOREIGN_CHANNEL_ID)
    if channel is None:
        del payload["channel"]
    else:
        payload["channel"] = channel

    ctx = receive_payload(client, "interaction_command", payload)

    assert isinstance(ctx.channel, discord.PartialMessageable)
    assert ctx.channel.id == ctx.channel_id == FOREIGN_CHANNEL_ID
    assert ctx.channel.guild_id == (None if guild is None else GUILD_ID)
    assert getattr(ctx.channel.type, "value", None) == channel_type

    recorder = record_http(
        client,
        {
            "interaction": {"id": str(INTERACTION_ID), "type": 2},
            "resource": {"type": 4, "message": make_message(guild)},
        },
    )
    message = run(client, ctx.send("content"))

    assert len(recorder.calls) == 1
    assert message.channel is ctx.channel


def test_b14_message_of_a_component_has_the_channel(client):
    guild = make_guild()
    payload = make_interaction(
        Type.component,
        {"custom_id": "button", "component_type": 2},
        guild=guild,
        channel={"id": str(CHANNEL_ID)},
        message=make_message(guild),
    )

    ctx = receive_payload(client, "components", payload)

    assert isinstance(ctx.channel, discord.PartialMessageable)
    assert ctx.message.channel is ctx.channel
    assert ctx.interaction.message.channel is None


def test_no_channel_id(client):
    payload = make_interaction(Type.application_command, slash(), guild=make_guild())
    del payload["channel"], payload["channel_id"]

    ctx = receive_payload(client, "interaction_command", payload)

    assert ctx.channel is None and ctx.channel_id is None


# Option values
def test_b28_attachment_option_in_a_subcommand_group(client):
    options = nest(2, option(11, "attachment", str(ATTACHMENT_ID)))
    ctx = receive_command(
        client, slash(*options, resolved=make_resolved()), make_guild()
    )

    attachment = innermost(ctx, 2).options["attachment"]
    assert isinstance(attachment, discord.Attachment)
    assert attachment.id == ATTACHMENT_ID


@pytest.mark.parametrize(
    "value, expected", [(USER_ID, discord.Member), (ROLE_ID, discord.Role)]
)
def test_b29_mentionable_option(client, value, expected):
    ctx = receive_command(
        client,
        slash(option(9, "target", str(value)), resolved=make_resolved()),
        place_guild(client, "cached guild"),
    )

    assert isinstance(ctx.options["target"], expected)


def test_b30_role_option_of_an_uncached_guild(client):
    data = slash(option(8, "role", str(ROLE_ID)), resolved=make_resolved())
    ctx = receive_installed(client, data=data)

    assert isinstance(ctx.options["role"], discord.Role)
    assert ctx.options["role"].id == ROLE_ID


def test_zero_negative_and_false_values(client):
    ctx = receive_command(
        client,
        slash(
            option(4, "zero", 0),
            option(4, "negative", -5),
            option(10, "number_zero", 0),
            option(10, "number_negative", -1.5),
            option(5, "no", False),
            option(3, "empty", ""),
        ),
    )

    assert ctx.options == {
        "zero": 0,
        "negative": -5,
        "number_zero": 0.0,
        "number_negative": -1.5,
        "no": False,
        "empty": "",
    }
    assert type(ctx.options["number_zero"]) is float
    assert ctx.options["no"] is False


def test_options_named_like_namespace_attributes(client):
    names = [
        "keys",
        "items",
        "target",
        "__class__",
        "__dict__",
        "__init__",
        "_get_resolved_items",
        "_update_with_defaults",
    ]
    ctx = receive_command(client, slash(*(option(3, x, x) for x in names)))

    assert ctx.options == {x: x for x in names}


@pytest.mark.parametrize("cached", [True, False])
def test_thread_and_category_channel_options(client, cached):
    category_id = OTHER_ID
    category = make_text_channel(id=str(category_id), type=4, name="category")
    guild = make_guild(threads=[make_thread()])
    guild["channels"].append(category)
    cache = add_guild(client, guild) if cached else None
    resolved = {
        "channels": {
            str(category_id): {**category, "permissions": "0"},
            str(THREAD_ID): make_thread(),
        }
    }
    data = slash(
        option(7, "category", str(category_id)),
        option(7, "thread", str(THREAD_ID)),
        resolved=resolved,
    )

    ctx = receive_command(client, data, guild)

    if cached:
        assert ctx.options["category"] is cache.get_channel(category_id)
        assert ctx.options["thread"] is cache.get_thread(THREAD_ID)
    else:
        assert ctx.options["category"].type is discord.ChannelType.category
        assert ctx.options["thread"].type is discord.ChannelType.public_thread
