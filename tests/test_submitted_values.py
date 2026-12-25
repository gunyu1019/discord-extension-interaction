"""Selected values of select menus and submitted values of modals (spec 11, 13-2)."""

import copy

import discord
import pytest
from discord.app_commands import AppCommandChannel, AppCommandThread

from discord.ext import interaction
from discord.ext.interaction.interaction import create_context

from tests.helpers import (
    APPLICATION_ID,
    ATTACHMENT_ID,
    CHANNEL_ID,
    FOREIGN_CHANNEL_ID,
    FOREIGN_GUILD_ID,
    INTERACTION_ID,
    MESSAGE_ID,
    ROLE_ID,
    THREAD_ID,
    USER_ID,
    add_guild,
    feed,
    make_attachment,
    make_bot_user,
    make_component_interaction,
    make_guild,
    make_member,
    make_message,
    make_modal_interaction,
    make_text_channel,
    make_thread,
    make_user,
    make_user_installed_interaction,
    record_http,
    run,
)

# A user who is not a member of the guild.
STRANGER_ID = 100000000000000077
MISSING_ID = 999999999999999999

TOKEN = "interaction-token"
CALLBACK = f"/interactions/{INTERACTION_ID}/{TOKEN}/callback"
FOLLOWUP = f"/webhooks/{APPLICATION_ID}/{TOKEN}"
ORIGINAL = f"{FOLLOWUP}/messages/%40original"


def build(client, payload, with_payload=True):
    """The context of an interaction, as the client builds it."""
    value = discord.Interaction(data=copy.deepcopy(payload), state=client._connection)
    return create_context(value, client, payload if with_payload else None)


def resolved_member(**overrides):
    data = make_member(permissions="0", **overrides)
    del data["user"], data["deaf"], data["mute"]
    return data


def resolved_channel(**overrides):
    data = {
        "id": str(CHANNEL_ID),
        "type": 0,
        "name": "general",
        "permissions": "0",
        "parent_id": None,
    }
    data.update(overrides)
    return data


def resolved_thread(**overrides):
    data = make_thread(permissions="0")
    data.update(overrides)
    return data


# A member (the default user), a user who is not one, and a role.
def people():
    return {
        "users": {
            str(USER_ID): make_user(),
            str(STRANGER_ID): make_user(id=str(STRANGER_ID), username="stranger"),
        },
        "members": {str(USER_ID): resolved_member(nick="nick")},
        "roles": {str(ROLE_ID): make_role_data()},
    }


def make_role_data():
    return make_guild()["roles"][1]


def select(client, component_type, values, resolved=None, guild=None, **overrides):
    """The context of a select menu that was used."""
    payload = make_component_interaction(
        "select", component_type, values=values, guild=guild, **overrides
    )
    if resolved is not None:
        payload["data"]["resolved"] = copy.deepcopy(resolved)
    return build(client, payload)


@pytest.fixture
def guild(client):
    payload = make_guild()
    add_guild(client, payload)
    return payload


# Select menus
@pytest.mark.parametrize("component_type", [3, 5, 6, 7, 8])
def test_values_of_every_select_menu(client, component_type):
    values = [str(USER_ID), str(STRANGER_ID)]

    ctx = select(client, component_type, values, message=make_message())

    assert ctx.values == values


def test_button_has_no_values(client):
    ctx = build(client, make_component_interaction())

    assert ctx.values == []
    assert ctx.resolved_values == []


def test_string_selection_resolves_to_strings(client):
    ctx = select(client, 3, ["b", "a"])

    assert ctx.resolved_values == ["b", "a"]


def test_users_in_the_order_of_the_selection(client, guild):
    values = [str(STRANGER_ID), str(USER_ID)]

    ctx = select(client, 5, values, people(), guild=guild)
    stranger, member = ctx.resolved_values

    assert type(stranger) is discord.User
    assert (stranger.id, stranger.name) == (STRANGER_ID, "stranger")
    assert type(member) is discord.Member
    assert (member.id, member.nick, member.guild) == (USER_ID, "nick", ctx.guild)


def test_roles(client, guild):
    ctx = select(client, 6, [str(ROLE_ID)], people(), guild=guild)
    (role,) = ctx.resolved_values

    assert isinstance(role, discord.Role)
    assert (role.id, role.guild) == (ROLE_ID, ctx.guild)


def test_mentionables(client, guild):
    values = [str(ROLE_ID), str(USER_ID), str(STRANGER_ID)]

    ctx = select(client, 7, values, people(), guild=guild)

    assert [(type(x), x.id) for x in ctx.resolved_values] == [
        (discord.Role, ROLE_ID),
        (discord.Member, USER_ID),
        (discord.User, STRANGER_ID),
    ]


def test_cached_channels_and_threads(client):
    payload = make_guild(threads=[make_thread()])
    cached = add_guild(client, payload)
    resolved = {
        "channels": {
            str(THREAD_ID): resolved_thread(),
            str(CHANNEL_ID): resolved_channel(),
        }
    }

    values = [str(THREAD_ID), str(CHANNEL_ID)]
    ctx = select(client, 8, values, resolved, guild=payload)

    assert ctx.resolved_values == [
        cached.get_thread(THREAD_ID),
        cached.get_channel(CHANNEL_ID),
    ]
    assert [type(x) for x in ctx.resolved_values] == [
        discord.Thread,
        discord.TextChannel,
    ]


def test_channels_and_threads_that_are_not_cached(client, guild):
    resolved = {
        "channels": {
            "1": resolved_channel(id="1", name="new"),
            "2": resolved_thread(id="2"),
        }
    }

    ctx = select(client, 8, ["2", "1"], resolved, guild=guild)
    thread, channel = ctx.resolved_values

    assert (type(thread), thread.id) == (AppCommandThread, 2)
    assert (type(channel), channel.id, channel.name) == (AppCommandChannel, 1, "new")


@pytest.mark.parametrize("component_type", [5, 6, 7, 8])
def test_object_that_discord_did_not_send(client, guild, component_type):
    ctx = select(client, component_type, [str(MISSING_ID)], guild=guild)
    (value,) = ctx.resolved_values

    assert type(value) is discord.Object
    assert value.id == MISSING_ID


def test_resolved_values_without_cached_guild(client):
    payload = make_user_installed_interaction(
        discord.InteractionType.component,
        {
            "custom_id": "select",
            "component_type": 7,
            "values": [str(USER_ID), str(ROLE_ID)],
            "resolved": people(),
        },
        message=make_message(),
    )

    ctx = build(client, payload)
    user, role = ctx.resolved_values

    assert type(user) is discord.User
    assert isinstance(role, discord.Role)
    # The raw data is still complete.
    assert ctx.envelope.data.resolved.members[str(USER_ID)].nick == "nick"


# Modal submissions
TEXT = {"type": 4, "custom_id": "text", "value": "fine"}
UPLOAD = {"type": 19, "custom_id": "files", "values": [str(ATTACHMENT_ID)]}


def modal(client, inputs=None, **kwargs):
    return build(client, make_modal_interaction(inputs, **kwargs))


def from_button(client, guild=None, **overrides):
    """A submission of a modal that was opened from a message's component."""
    overrides.setdefault("message", make_message(guild))
    return build(client, make_modal_interaction(guild=guild, **overrides))


def answer(client, ctx):
    """Answer the requests of a context like Discord does."""

    def reply(call):
        message = make_message(channel_id=str(ctx.channel_id), author=make_bot_user())
        if call.path == CALLBACK:
            return {
                "interaction": {"id": str(INTERACTION_ID), "type": 5},
                "resource": {"type": call.payload["type"], "message": message},
            }
        return message

    return record_http(client, default=reply)


def test_components_of_labels(client):
    inputs = [
        TEXT,
        {"type": 3, "custom_id": "select", "values": ["a"]},
        {"type": 21, "custom_id": "radio", "value": "good"},
        {"type": 22, "custom_id": "group", "values": ["x", "y"]},
        {"type": 23, "custom_id": "box", "value": True},
        UPLOAD,
        {"type": 28, "custom_id": "color", "value": 0},
    ]

    ctx = modal(client, inputs)

    assert [x.custom_id for x in ctx.components] == [x["custom_id"] for x in inputs]
    assert ctx.get_component("text").value == "fine"
    assert ctx.get_component("select").values == ["a"]
    assert ctx.get_component("radio").value == "good"
    assert ctx.get_component("group").values == ["x", "y"]
    assert ctx.get_component("box").value is True
    assert ctx.get_component("files").values == [str(ATTACHMENT_ID)]
    assert ctx.get_component("color").value == discord.Color(0)


def test_submitted_text_display_is_not_an_input(client):
    # Discord sends a text display back with only its type and ID.
    payload = make_modal_interaction([TEXT])
    payload["data"]["components"].insert(0, {"type": 10, "id": 9})

    ctx = build(client, payload)

    assert [x.custom_id for x in ctx.components] == ["text"]


def test_components_of_labels_and_action_rows(client):
    payload = make_modal_interaction([TEXT])
    row = {"type": 1, "id": 8, "components": [{**TEXT, "custom_id": "old"}]}
    payload["data"]["components"].append(row)

    ctx = build(client, payload)

    assert [x.custom_id for x in ctx.components] == ["text", "old"]
    assert ctx.get_component("old").value == "fine"


def test_get_component_that_does_not_exist(client):
    assert modal(client, [TEXT]).get_component("other") is None


def test_get_resolved_values_of_select_menus(client, guild):
    inputs = [
        {"type": 3, "custom_id": "string", "values": ["b", "a"]},
        {
            "type": 5,
            "custom_id": "users",
            "values": [str(STRANGER_ID), str(USER_ID), str(MISSING_ID)],
        },
        {"type": 6, "custom_id": "roles", "values": [str(ROLE_ID)]},
        {"type": 7, "custom_id": "mentions", "values": []},
        {"type": 8, "custom_id": "channels", "values": [str(CHANNEL_ID)]},
    ]
    resolved = {**people(), "channels": {str(CHANNEL_ID): resolved_channel()}}

    ctx = modal(client, inputs, resolved=resolved, guild=guild)

    assert ctx.get_resolved_values("string") == ["b", "a"]
    assert [type(x) for x in ctx.get_resolved_values("users")] == [
        discord.User,
        discord.Member,
        discord.Object,
    ]
    assert [x.id for x in ctx.get_resolved_values("roles")] == [ROLE_ID]
    assert ctx.get_resolved_values("mentions") == []
    assert ctx.get_resolved_values("channels") == [ctx.guild.get_channel(CHANNEL_ID)]


@pytest.mark.parametrize("custom_id", ["text", "other"])
def test_get_resolved_values_without_objects(client, custom_id):
    assert modal(client, [TEXT]).get_resolved_values(custom_id) is None


def test_get_resolved_values_of_uncached_guild(client):
    values = [str(USER_ID)]
    data = make_modal_interaction(
        [{"type": 5, "custom_id": "users", "values": values}], resolved=people()
    )["data"]
    ctx = build(
        client,
        make_user_installed_interaction(discord.InteractionType.modal_submit, data),
    )

    assert [type(x) for x in ctx.get_resolved_values("users")] == [discord.User]


def test_file_uploads(client):
    second = str(ATTACHMENT_ID + 1)
    inputs = [
        TEXT,
        {"type": 19, "custom_id": "files", "values": [second, str(ATTACHMENT_ID)]},
        {"type": 19, "custom_id": "empty", "values": []},
    ]
    resolved = {
        "attachments": {
            str(ATTACHMENT_ID): make_attachment(),
            second: make_attachment(id=second, filename="second.png"),
        }
    }

    ctx = modal(client, inputs, resolved=resolved)

    assert list(ctx.file_uploads) == ["files", "empty"]
    files = ctx.file_uploads["files"]
    assert all(type(x) is discord.Attachment for x in files)
    assert [x.filename for x in files] == ["second.png", "file.txt"]
    assert ctx.file_uploads["empty"] == []
    assert ctx.get_resolved_values("files") == files


def test_file_that_discord_did_not_send(client):
    ctx = modal(client, [UPLOAD])

    assert ctx.file_uploads == {"files": [discord.Object(ATTACHMENT_ID)]}


def test_modal_cannot_open_a_modal(client):
    assert not hasattr(modal(client), "modal")


def test_modal_has_no_component_id(client):
    assert not hasattr(modal(client), "component_id")


# Updating the message of the component that opened the modal
@pytest.mark.parametrize("with_payload", [True, False])
def test_message_of_a_modal(client, guild, with_payload):
    payload = make_modal_interaction(guild=guild, message=make_message(guild))

    ctx = build(client, payload, with_payload)

    assert isinstance(ctx.message, interaction.Message)
    assert ctx.message.id == MESSAGE_ID
    assert ctx.message.channel is ctx.channel


def test_update_from_a_modal(client):
    ctx = from_button(client)
    http = answer(client, ctx)

    run(client, ctx.update(content="done"))

    assert http.requests == [("POST", CALLBACK)]
    assert http.calls[0].payload == {"type": 7, "data": {"content": "done"}}
    assert ctx.responded


def test_update_after_defer_update_from_a_modal(client):
    ctx = from_button(client)
    http = answer(client, ctx)

    async def main():
        await ctx.defer_update()
        await ctx.update(content="done")

    run(client, main())

    assert http.requests == [("POST", CALLBACK), ("PATCH", ORIGINAL)]
    assert http.calls[0].payload == {"type": 6}


def test_update_after_send_from_a_modal(client):
    ctx = from_button(client)
    http = answer(client, ctx)

    async def main():
        await ctx.send("reply")
        await ctx.update(content="done")

    run(client, main())

    assert http.requests[1] == ("PATCH", f"{FOLLOWUP}/messages/{MESSAGE_ID}")


def test_update_after_defer_from_a_modal(client):
    ctx = from_button(client)
    http = answer(client, ctx)

    async def main():
        await ctx.defer()
        with pytest.raises(RuntimeError, match="defer_update"):
            await ctx.update(content="done")

    run(client, main())

    assert http.requests == [("POST", CALLBACK)]


@pytest.mark.parametrize(
    "respond",
    [lambda ctx: ctx.update(content="done"), lambda ctx: ctx.defer_update()],
    ids=["update", "defer_update"],
)
def test_no_message_to_update(client, respond):
    ctx = modal(client)
    http = record_http(client)

    assert ctx.message is None
    with pytest.raises(RuntimeError, match="component"):
        run(client, respond(ctx))

    assert http.requests == []
    assert not ctx.responded and not ctx.deferred


def test_no_message_to_update_after_send(client):
    ctx = modal(client)
    http = answer(client, ctx)

    async def main():
        await ctx.send("reply")
        with pytest.raises(RuntimeError, match="component"):
            await ctx.update(content="done")

    run(client, main())

    assert http.requests == [("POST", CALLBACK)]


# The example of section 13-2-1, from the gateway to the response
def test_handler_of_the_specification(client):
    answers = []

    @interaction.detect_modal(custom_id="survey")
    async def survey_submit(ctx: interaction.ModalSubmitContext):
        opinion = ctx.get_component("opinion").value
        score = ctx.get_component("score").value
        color = ctx.get_component("color").value
        files = ctx.file_uploads["files"]
        answers.append((opinion, score, color, len(files)))
        await ctx.send(f"{opinion} / {score} / {color} / {len(files)}", hidden=True)

    client.add_detect_modal(survey_submit)
    inputs = [
        {"type": 4, "custom_id": "opinion", "value": "fine"},
        {"type": 21, "custom_id": "score", "value": "good"},
        {"type": 19, "custom_id": "files", "values": []},
        {"type": 28, "custom_id": "color", "value": None},
    ]
    payload = make_modal_interaction(
        inputs,
        custom_id="survey",
        guild=make_guild(id=str(FOREIGN_GUILD_ID)),
        channel=make_text_channel(
            id=str(FOREIGN_CHANNEL_ID),
            guild_id=str(FOREIGN_GUILD_ID),
            permissions="0",
        ),
    )
    payload["data"]["components"].insert(0, {"type": 10, "id": 99})
    http = record_http(
        client,
        default={
            "interaction": {"id": str(INTERACTION_ID), "type": 5},
            "resource": {
                "type": 4,
                "message": make_message(channel_id=str(FOREIGN_CHANNEL_ID)),
            },
        },
    )

    run(client, feed(client, "INTERACTION_CREATE", payload))

    assert answers == [("fine", "good", None, 0)]
    assert http.requests == [("POST", CALLBACK)]
