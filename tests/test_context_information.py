"""Targets, information and the response additions of the contexts."""

import copy
import subprocess
import sys
import warnings

import discord
import pytest

import discord.ext.interaction as interaction
from discord.ext.interaction import enums
from discord.ext.interaction.interaction import create_context
from tests.conftest import ROOT
from tests.helpers import (
    APPLICATION_ID,
    CHANNEL_ID,
    FOREIGN_GUILD_ID,
    GUILD_ID,
    INTERACTION_ID,
    MESSAGE_ID,
    USER_ID,
    add_guild,
    feed,
    make_bot_user,
    make_component_interaction,
    make_guild,
    make_interaction,
    make_member,
    make_message,
    make_modal_interaction,
    make_user,
    make_user_installed_interaction,
    record_http,
    run,
)

TOKEN = "interaction-token"
CALLBACK = f"/interactions/{INTERACTION_ID}/{TOKEN}/callback"
FOLLOWUP = f"/webhooks/{APPLICATION_ID}/{TOKEN}"
ORIGINAL = f"{FOLLOWUP}/messages/%40original"
ORIGINAL_ID = 300000000000000010


def build(client, payload, with_payload=True):
    """The context of an interaction, as the client builds it."""
    value = discord.Interaction(data=copy.deepcopy(payload), state=client._connection)
    return create_context(value, client, payload if with_payload else None)


def command(data=None, guild=None, **overrides):
    if data is None:
        data = {"id": "1", "name": "cmd", "type": 1}
    return make_interaction(2, data, guild=guild, **overrides)


def installed(**overrides):
    return make_user_installed_interaction(**overrides)


def answer(client, ctx_channel_id):
    """Answer the requests of a context like Discord does."""

    def reply(call):
        if call.method == "DELETE":
            return None
        message = make_message(
            id=str(ORIGINAL_ID),
            channel_id=str(ctx_channel_id),
            author=make_bot_user(),
        )
        if call.path != CALLBACK:
            return message
        response_type = call.payload["type"]
        data = {
            "interaction": {
                "id": str(INTERACTION_ID),
                "type": 2,
                "response_message_id": str(ORIGINAL_ID),
                "response_message_loading": response_type == 5,
                "response_message_ephemeral": False,
            }
        }
        if response_type in (4, 7):
            data["resource"] = {"type": response_type, "message": message}
        return data

    return record_http(client, reply)


def context_with_http(client, payload):
    ctx = build(client, payload)
    return ctx, answer(client, ctx.channel_id)


# User and message commands
def user_command(target_id=USER_ID, member=True, guild=None, **overrides):
    resolved = {"users": {str(target_id): make_user(id=str(target_id))}}
    if member:
        data = make_member()
        del data["user"]
        resolved["members"] = {str(target_id): data}
    return command(
        {
            "id": "1",
            "name": "menu",
            "type": 2,
            "target_id": str(target_id),
            "resolved": resolved,
        },
        guild,
        **overrides,
    )


def message_command(message, guild=None):
    return command(
        {
            "id": "1",
            "name": "menu",
            "type": 3,
            "target_id": message["id"],
            "resolved": {"messages": {message["id"]: message}},
        },
        guild,
    )


def receive_menu(client, decorator, payload):
    """Run a registered context menu command and return the context it got."""
    received = []

    @decorator(name="menu")
    async def menu(ctx):
        received.append(ctx)

    client.add_interaction_command(menu, sync_command=False)
    run(client, feed(client, "INTERACTION_CREATE", payload))
    assert len(received) == 1
    return received[0]


@pytest.mark.parametrize(
    "cached, member, expected",
    [
        (True, True, discord.Member),
        # The user has left the guild.
        (True, False, discord.User),
        (False, True, discord.User),
    ],
    ids=["member", "not a member", "uncached guild"],
)
def test_user_command_context(client, cached, member, expected):
    guild = make_guild()
    if cached:
        add_guild(client, guild)

    ctx = receive_menu(
        client, interaction.user, user_command(guild=guild, member=member)
    )

    assert type(ctx) is interaction.UserCommandContext
    assert isinstance(ctx, interaction.ApplicationContext)
    assert type(ctx.target) is expected
    assert ctx.target.id == USER_ID
    assert ctx.user is ctx.target
    assert not hasattr(ctx, "message")


def test_user_command_context_in_dm(client):
    ctx = build(client, user_command(member=False))

    assert type(ctx.target) is discord.User
    assert ctx.user is ctx.target


@pytest.mark.parametrize("cached", [True, False])
def test_message_command_context(client, cached):
    guild = make_guild()
    if cached:
        add_guild(client, guild)

    ctx = receive_menu(
        client, interaction.message, message_command(make_message(guild), guild)
    )

    assert type(ctx) is interaction.MessageCommandContext
    assert isinstance(ctx, interaction.ApplicationContext)
    assert isinstance(ctx.target, interaction.Message)
    assert ctx.target.id == MESSAGE_ID
    assert ctx.message is ctx.target
    assert not hasattr(ctx, "user")


@pytest.mark.parametrize("data_type", [2, 3])
def test_menu_without_resolved_data(client, data_type):
    data = {"id": "1", "name": "menu", "type": data_type, "target_id": "5"}

    ctx = build(client, command(data))

    assert ctx.target is None


def test_chat_command_has_no_target(client):
    ctx = build(client, command())

    assert type(ctx) is interaction.ApplicationContext
    assert not hasattr(ctx, "target")


def test_message_target_keeps_components_discord_py_drops(client):
    collapsible = interaction.Collapsible(
        [
            interaction.CollapsibleItem(
                [interaction.TextDisplay("hidden text")], label="More"
            )
        ]
    ).to_dict()
    message = make_message(components=[collapsible], flags=1 << 15)

    ctx = build(client, message_command(message))

    for target in (ctx.target, ctx.message, ctx.resolve_target("message")):
        assert [type(x) for x in target.components] == [interaction.Collapsible]
        assert target.components[0].items[0].label == "More"
    # Without the payload only what discord.py parsed is left.
    plain = build(client, message_command(message), with_payload=False)
    assert plain.target.id == MESSAGE_ID
    assert plain.target.components == []


# Information
def test_information(client):
    guild = make_guild()
    add_guild(client, guild)
    entitlement = {
        "id": "500",
        "sku_id": "501",
        "application_id": str(APPLICATION_ID),
        "user_id": str(USER_ID),
        "type": 8,
        "deleted": False,
    }
    payload = command(
        {"id": "1", "name": "cmd", "type": 1, "guild_id": str(GUILD_ID)},
        guild,
        app_permissions=str(discord.Permissions(embed_links=True).value),
        member=make_member(
            permissions=str(discord.Permissions(manage_messages=True).value)
        ),
        authorizing_integration_owners={"0": str(GUILD_ID), "1": str(USER_ID)},
        entitlements=[entitlement],
        attachment_size_limit=1234,
    )

    ctx = build(client, payload)

    assert ctx.permissions == discord.Permissions(manage_messages=True)
    assert ctx.app_permissions == discord.Permissions(embed_links=True)
    assert ctx.context is interaction.ApplicationContextType.GUILD
    assert ctx.authorizing_integration_owners == {
        interaction.ApplicationIntegrationType.GUILD_INSTALL: GUILD_ID,
        interaction.ApplicationIntegrationType.USER_INSTALL: USER_ID,
    }
    assert [(x.id, x.sku_id) for x in ctx.entitlements] == [(500, 501)]
    assert ctx.attachment_size_limit == 1234
    assert ctx.command_guild_id == GUILD_ID
    assert ctx.followup_remaining is None
    assert ctx.callback_response is None


def test_information_in_a_dm(client):
    ctx = build(client, command())

    assert ctx.permissions == discord.Permissions.none()
    assert ctx.app_permissions == discord.Permissions.none()
    assert ctx.context is interaction.ApplicationContextType.BOT_DM
    assert ctx.command_guild_id is None
    assert ctx.entitlements == []
    assert ctx.envelope.member is None


def test_missing_information(client):
    payload = command()
    for key in (
        "app_permissions",
        "context",
        "authorizing_integration_owners",
        "entitlements",
        "locale",
    ):
        del payload[key]

    ctx = build(client, payload)

    assert ctx.app_permissions is None
    assert ctx.permissions == discord.Permissions.none()
    assert ctx.context is None
    assert ctx.authorizing_integration_owners == {}
    assert ctx.entitlements == []
    assert ctx.followup_remaining is None
    assert ctx.locale is discord.Locale.american_english


@pytest.mark.parametrize("with_payload", [True, False])
def test_known_context(client, with_payload):
    ctx = build(client, command(context=2), with_payload)

    assert ctx.context is interaction.ApplicationContextType.PRIVATE_CHANNEL


def test_unknown_context_and_owner_types(client):
    payload = command(context=9, authorizing_integration_owners={"7": "123"})

    ctx = receive_autocomplete(client, payload)

    assert ctx.context == 9
    assert ctx.authorizing_integration_owners == {7: 123}
    assert ctx.followup_remaining is None


def receive_autocomplete(client, payload):
    """Feed an autocomplete request and return its context."""
    received = []

    async def on_autocomplete(ctx):
        received.append(ctx)

    client.add_listener(on_autocomplete)
    payload = {**payload, "type": 4}
    run(client, feed(client, "INTERACTION_CREATE", payload))
    assert len(received) == 1
    return received[0]


def test_unknown_locale(client):
    guild = make_guild()

    ctx = build(client, command(guild=guild, locale="xx", guild_locale="yy"))

    assert isinstance(ctx.locale, discord.Locale)
    assert (ctx.locale.value, ctx.guild_locale.value) == ("xx", "yy")


def test_package_has_no_locale():
    assert not hasattr(enums, "Locale")
    assert not hasattr(interaction, "Locale")


def test_guild_command_of_another_guild(client):
    data = {"id": "1", "name": "cmd", "type": 1, "guild_id": str(GUILD_ID)}

    ctx = build(client, make_user_installed_interaction(data=data))

    assert ctx.guild_id == FOREIGN_GUILD_ID
    assert ctx.command_guild_id == GUILD_ID


def test_component_id(client):
    ctx = build(client, make_component_interaction())

    assert ctx.component_id == 1
    assert ctx.command_guild_id is None
    assert ctx.custom_id_match is None
    assert not hasattr(build(client, command()), "component_id")


def test_component_and_modal_have_no_custom_id_match_of_their_own(client):
    assert build(client, make_modal_interaction()).custom_id_match is None
    assert build(client, make_component_interaction()).custom_id_match is None


# envelope
def test_envelope(client):
    guild = make_guild()
    data = {"custom_id": "s", "component_type": 3, "values": ["a", "b"]}
    payload = make_interaction(3, data, guild=guild, message=make_message(guild))

    envelope = build(client, payload).envelope

    assert envelope.member.user.id == str(USER_ID)
    assert envelope["member"]["user"]["username"] == "user"
    assert envelope.data.values == ("a", "b")
    assert envelope.token == envelope["token"] == TOKEN
    assert "member" in envelope and "nope" not in envelope
    assert set(envelope) == set(payload) and len(envelope) == len(payload)
    assert envelope.nope is None
    with pytest.raises(KeyError):
        envelope["nope"]


def test_envelope_has_no_key_hidden_by_a_method(client):
    ctx = build(client, make_component_interaction())

    # A button has no values: not a method of the view.
    assert ctx.envelope.data.values is None
    assert ctx.envelope.data.items is None
    assert ctx.envelope.data.get is None


def test_envelope_is_read_only(client):
    guild = make_guild()
    ctx = build(client, command(guild=guild))
    envelope = ctx.envelope

    with pytest.raises(AttributeError):
        envelope.token = "other"
    with pytest.raises(AttributeError):
        del envelope.member
    with pytest.raises(TypeError):
        envelope["token"] = "other"
    with pytest.raises(AttributeError):
        envelope.member.nick = "nick"
    with pytest.raises(TypeError):
        envelope.member["nick"] = "nick"
    with pytest.raises(AttributeError):
        envelope.member.roles.append("1")
    with pytest.raises(TypeError):
        envelope._data["token"] = "other"
    assert copy.deepcopy(envelope) is envelope
    assert ctx.envelope is envelope


def test_envelope_is_a_copy(client):
    payload = command()
    ctx = build(client, payload)
    envelope = ctx.envelope

    payload["user"]["username"] = "changed"
    ctx.interaction.data["name"] = "changed"

    assert envelope.user.username == "user"
    assert envelope.data.name == "cmd"


def test_envelope_of_a_received_interaction_is_as_sent(client):
    # discord.py adds to the resolved data while it parses the options.
    payload = user_command(guild=make_guild())
    original = copy.deepcopy(payload)

    ctx = receive_menu(client, interaction.user, payload)
    assert ctx.target is not None

    member = ctx.envelope.data.resolved.members[str(USER_ID)]
    assert set(member) == set(original["data"]["resolved"]["members"][str(USER_ID)])


def test_envelope_repr_hides_the_token(client):
    ctx = build(client, command())

    text = repr(ctx.envelope)

    assert TOKEN not in text and TOKEN not in str(ctx.envelope)
    assert "'token': <hidden>" in text


def test_envelope_without_payload(client):
    ctx = build(client, command(), with_payload=False)

    assert len(ctx.envelope) == 0
    assert ctx.envelope.member is None


# callback_response
@pytest.mark.parametrize(
    "payload, respond, expected",
    [
        (command(), lambda ctx: ctx.send("content"), 4),
        (command(), lambda ctx: ctx.defer(), 5),
        (
            command(),
            lambda ctx: ctx.modal("id", "title", [interaction.TextDisplay("a")]),
            9,
        ),
        (make_component_interaction(), lambda ctx: ctx.defer_update(), 6),
        (make_component_interaction(), lambda ctx: ctx.update("content"), 7),
        (
            {**command(), "type": 4},
            lambda ctx: ctx.autocomplete([]),
            8,
        ),
    ],
    ids=["send", "defer", "modal", "defer_update", "update", "autocomplete"],
)
def test_callback_response(client, payload, respond, expected):
    ctx, recorder = context_with_http(client, payload)
    assert ctx.callback_response is None

    run(client, respond(ctx))

    assert recorder.requests == [("POST", CALLBACK)]
    assert recorder.calls[0].params == {"with_response": "1"}
    response = ctx.callback_response
    assert isinstance(response, discord.InteractionCallbackResponse)
    assert response.type.value == expected
    assert response.id == INTERACTION_ID
    assert response.message_id == ORIGINAL_ID
    assert response.is_thinking() == (expected == 5)
    if expected in (4, 7):
        assert response.resource.id == ORIGINAL_ID
    else:
        assert response.resource is None
    assert ctx.callback_response is response


def test_callback_response_is_of_the_initial_response(client):
    ctx, _ = context_with_http(client, command())

    async def main():
        await ctx.defer()
        await ctx.send("done")
        await ctx.send("followup")

    run(client, main())

    assert ctx.callback_response.type.value == 5


def test_empty_callback_response(client):
    ctx = build(client, command())
    record_http(client)

    run(client, ctx.defer())

    assert ctx.deferred
    assert ctx.callback_response is None


# fetch
@pytest.mark.parametrize(
    "args, path",
    [((), f"{FOLLOWUP}/messages/@original"), ((123,), f"{FOLLOWUP}/messages/123")],
    ids=["original", "followup"],
)
def test_fetch(client, args, path):
    ctx, recorder = context_with_http(client, command())

    async def main():
        await ctx.defer()
        return await ctx.fetch(*args)

    message = run(client, main())

    assert recorder.requests[-1] == ("GET", path)
    assert isinstance(message, interaction.Message)
    assert message.channel is ctx.channel
    # Looking at the reply does not complete it.
    assert (ctx.deferred, ctx.responded) == (True, False)


# followup_remaining
def test_followup_remaining_counts_followups(client):
    ctx, recorder = context_with_http(client, installed())
    seen = [ctx.followup_remaining]

    async def main():
        # The initial response, an edit and a delete are no followup messages.
        await ctx.send("first")
        seen.append(ctx.followup_remaining)
        await ctx.edit(content="edited")
        await ctx.delete()
        for _ in range(6):
            await ctx.send("followup")
            seen.append(ctx.followup_remaining)

    run(client, main())

    # Discord is left to refuse what is over the limit.
    assert seen == [5, 5, 4, 3, 2, 1, 0, 0]
    assert recorder.requests.count(("POST", FOLLOWUP)) == 6


def test_followup_remaining_after_defer(client):
    ctx, _ = context_with_http(client, installed())

    async def main():
        await ctx.defer()
        await ctx.send("completes the reply")
        assert ctx.followup_remaining == 5
        await ctx.send("followup")

    run(client, main())

    assert ctx.followup_remaining == 4


def test_refused_followup_is_not_counted(client):
    ctx, recorder = context_with_http(client, installed())

    async def main():
        await ctx.send("first")
        recorder.fail()
        with pytest.raises(discord.HTTPException):
            await ctx.send("followup")

    run(client, main())

    assert ctx.followup_remaining == 5


@pytest.mark.parametrize(
    "owners",
    [{"0": str(GUILD_ID)}, {"0": str(GUILD_ID), "1": str(USER_ID)}, {}],
    ids=["guild install", "both", "none"],
)
def test_followup_without_limit(client, owners):
    ctx = build(client, command(authorizing_integration_owners=owners))

    assert ctx.followup_remaining is None


# Subcommands
def subcommand_payload(group=False):
    option = {"type": 1, "name": "sub", "options": []}
    if group:
        option = {"type": 2, "name": "group", "options": [option]}
    return installed(data={"id": "1", "name": "cmd", "type": 1, "options": [option]})


@pytest.mark.parametrize("group", [False, True], ids=["subcommand", "group"])
def test_subcommand_shares_the_response_state(client, group):
    ctx, recorder = context_with_http(client, subcommand_payload(group))
    child = ctx.options["subcommand_group" if group else "subcommand"]
    if group:
        child = child.options["subcommand"]

    async def main():
        await child.send("first")
        assert ctx.responded
        # A followup, not a second initial response.
        await ctx.send("second")

    run(client, main())

    assert recorder.requests == [("POST", CALLBACK), ("POST", FOLLOWUP)]
    assert child.followup_remaining == ctx.followup_remaining == 4
    assert child.callback_response is ctx.callback_response is not None


# ModalSubmitContext
def test_modal_context_alias(client):
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        old = interaction.ModalContext

    assert old is interaction.ModalSubmitContext
    assert type(build(client, make_modal_interaction())) is old
    assert [(x.category, x.filename) for x in record] == [
        (DeprecationWarning, __file__)
    ]
    assert "use ModalSubmitContext instead" in str(record[0].message)


def test_importing_the_package_does_not_warn_about_the_alias():
    code = (
        "import warnings; warnings.simplefilter('always')\n"
        "with warnings.catch_warnings(record=True) as record:\n"
        "    warnings.simplefilter('always')\n"
        "    import tests.conftest\n"
        "print([str(x.message) for x in record if 'ModalContext' in str(x.message)])"
    )
    result = subprocess.run(
        [sys.executable, "-B", "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )

    assert result.stdout.strip() == "[]"


def test_channel_id_of_the_target_message(client):
    guild = make_guild()
    ctx = build(client, message_command(make_message(guild), guild))

    assert ctx.target.channel.id == ctx.channel_id == CHANNEL_ID
