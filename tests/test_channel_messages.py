"""Channel messages: specification section 18."""

import copy
import inspect

import discord
import pytest

import discord.ext.interaction as interaction
from discord.ext.interaction.base import _COMPONENT_TYPES
from discord.ext.interaction.message import Message, _component_payload
from tests.helpers import DM_CHANNEL_ID, MESSAGE_ID, make_message, run
from tests.test_message_sending import button, message, record, transferable
from tests.test_message_wrapping import BUTTONS, parse


@pytest.mark.parametrize(
    "one, other",
    [
        (interaction.MessageTransferable.send, Message.send),
        (interaction.MessageEditable.edit, Message.edit),
    ],
)
def test_same_signature(one, other):
    # MISSING is not equal to itself, so the signatures are compared as text.
    assert str(inspect.signature(one)) == str(inspect.signature(other))


@pytest.mark.parametrize("kind", ["message", "reference", "partial"])
def test_reference_kinds(client, kind):
    target = message(client)
    reference = {
        "message": target,
        "reference": discord.MessageReference(
            message_id=MESSAGE_ID, channel_id=DM_CHANNEL_ID
        ),
        "partial": discord.PartialMessage(channel=target.channel, id=MESSAGE_ID),
    }[kind]
    calls = record(client)

    run(client, transferable(client).send("hi", reference=reference))

    sent = calls[0][2]["json"]["message_reference"]
    assert sent["message_id"] == MESSAGE_ID
    assert sent["channel_id"] == DM_CHANNEL_ID


def test_reference_of_another_type(client):
    with pytest.raises(TypeError):
        run(client, transferable(client).send("hi", reference=MESSAGE_ID))


@pytest.mark.parametrize("mention", [True, False])
def test_mention_author_keeps_other_allowed_mentions(client, mention):
    client._connection.allowed_mentions = discord.AllowedMentions(everyone=False)
    calls = record(client)
    target = message(client)

    run(client, target.send("hi", reference=target, mention_author=mention))

    assert calls[0][2]["json"]["allowed_mentions"] == {
        "parse": ["users", "roles"],
        "replied_user": mention,
    }


def test_b42_sticker_objects_and_ids(client):
    calls = record(client)

    run(client, transferable(client).send(stickers=(discord.Object(1), 2, 3)))

    assert calls[0][2]["json"]["sticker_ids"] == [1, 2, 3]


@pytest.mark.parametrize("action", ["send", "edit"])
def test_more_than_three_stickers(client, action):
    calls = record(client)

    with pytest.raises(ValueError):
        run(client, getattr(message(client), action)(stickers=[1, 2, 3, 4]))

    assert calls == []


@pytest.mark.parametrize("editable", [False, True])
def test_edit_sends_only_passed_fields(client, editable):
    calls = record(client, components=[BUTTONS])
    target = message(client)
    if editable:
        target = interaction.MessageEditable(target.channel, target.id)

    result = run(client, target.edit())

    assert calls[0][2]["json"] == {}
    assert isinstance(result.components[0], interaction.ActionRow)


def test_b43_edit_keeps_existing_attachment(client):
    calls = record(client)
    kept = discord.Attachment(
        state=client._connection,
        data={
            "id": "5",
            "filename": "a.txt",
            "size": 1,
            "url": "https://example.invalid/a.txt",
            "proxy_url": "https://example.invalid/a.txt",
        },
    )

    run(client, message(client).edit(attachments=[kept]))

    assert str(calls[0][2]["json"]["attachments"][0]["id"]) == "5"


def test_reply_without_content_sends_none(client):
    calls = record(client)

    run(client, message(client).reply(components=[button()]))

    assert "content" not in calls[0][2]["json"]


class Unknown(interaction.Components):
    """A component type that discord.py does not know."""

    def __init__(self, payload):
        super().__init__(components_type=None)
        self.payload = payload

    def to_dict(self):
        return self.payload

    @classmethod
    def from_dict(cls, payload):
        return cls(payload)


@pytest.fixture
def unknown(monkeypatch):
    monkeypatch.setitem(_COMPONENT_TYPES, 250, Unknown)
    return {"type": 250}


def forwarded(components):
    snapshot = make_message(components=components)
    for key in ("id", "channel_id", "author"):
        del snapshot[key]
    return make_message(
        message_reference={"type": 1, "message_id": "1", "channel_id": "2"},
        message_snapshots=[{"message": snapshot}],
        flags=1 << 14,
    )


def assert_ours(components, raw):
    assert [type(x) for x in components] == [interaction.ActionRow, Unknown][: len(raw)]


def test_forwarded_snapshot_from_raw_data(client, unknown):
    raw = forwarded([BUTTONS, unknown])
    source = parse(client, raw)
    original = source.message_snapshots

    wrapped = Message.from_message(source, raw)
    direct = Message(
        state=client._connection, channel=source.channel, data=copy.deepcopy(raw)
    )

    for value in (wrapped, direct):
        snapshot = value.message_snapshots[0]
        assert isinstance(snapshot, discord.MessageSnapshot)
        assert snapshot.content == "content"
        assert_ours(snapshot.components, [BUTTONS, unknown])
    assert source.message_snapshots is original
    assert all(isinstance(x, discord.ActionRow) for x in original[0].components)


def test_forwarded_snapshot_without_raw_data(client):
    wrapped = Message.from_message(parse(client, forwarded([BUTTONS])))

    assert_ours(wrapped.message_snapshots[0].components, [BUTTONS])


@pytest.mark.parametrize("components", [[], [BUTTONS]])
def test_snapshot_cached_message(client, components):
    raw = forwarded(components)
    # A snapshot is matched by creation time, which a message takes from its ID.
    created = discord.utils.parse_time(make_message()["timestamp"])
    snowflake = str(discord.utils.time_snowflake(created))
    cached = parse(client, make_message(id=snowflake, components=components))
    client._connection._messages.append(cached)

    wrapped = Message.from_message(parse(client, raw), raw)

    # discord.py compares components by identity, so it only finds bare messages.
    expected = None if components else cached
    assert wrapped.message_snapshots[0].cached_message is expected


def test_referenced_message_from_raw_data(client, unknown):
    resolved = make_message(id="1", components=[BUTTONS, unknown])
    raw = make_message(
        type=19,
        message_reference={"message_id": "1", "channel_id": resolved["channel_id"]},
        referenced_message=resolved,
    )

    wrapped = Message.from_message(parse(client, raw), raw)

    assert_ours(wrapped.reference.resolved.components, [BUTTONS, unknown])


def media(name):
    return {
        "url": f"https://example.invalid/{name}",
        "proxy_url": f"https://example.invalid/proxy/{name}",
        "height": 10,
        "width": 20,
        "content_type": "image/png",
        "placeholder": "hash",
        "flags": 1,
        "attachment_id": "7",
    }


TEXT = {"type": 10, "id": 11, "content": "text"}
# discord.py keeps no thumbnail size, so only the default one survives without raw data.
THUMBNAIL = {
    "type": 11,
    "id": 12,
    "media": media("thumb"),
    "description": "alt",
    "spoiler": True,
    "size": int(interaction.ThumbnailSize.large_responsive),
}
BUTTON = BUTTONS["components"][0]
LAYOUT = [
    TEXT,
    {"type": 9, "id": 13, "components": [TEXT], "accessory": THUMBNAIL},
    {"type": 9, "components": [TEXT], "accessory": BUTTON},
    {
        "type": 12,
        "id": 14,
        "items": [{"media": media("one"), "description": "d", "spoiler": False}],
    },
    {
        "type": 13,
        "id": 15,
        "file": media("a.txt"),
        "spoiler": False,
        "name": "a.txt",
        "size": 3,
    },
    {"type": 14, "id": 16, "divider": False, "spacing": 2},
    {
        "type": 17,
        "id": 17,
        "accent_color": 0,
        "spoiler": True,
        "components": [
            TEXT,
            BUTTONS,
            {"type": 9, "components": [TEXT], "accessory": BUTTON},
        ],
    },
]


def attributes(value):
    """Every attribute of this package's objects, including the read-only ones.

    Except for the JSON they were built from, which discord.py completes.
    """
    if isinstance(value, list):
        return [attributes(x) for x in value]
    in_package = type(value).__module__.startswith("discord.ext.interaction.")
    if in_package and hasattr(value, "to_dict"):
        data = {k: attributes(v) for k, v in vars(value).items() if k != "_received"}
        return type(value).__name__, data
    return value


def test_layout_components_without_raw_data(client):
    raw = make_message(components=copy.deepcopy(LAYOUT), flags=1 << 15)
    source = parse(client, raw)
    direct = Message(state=client._connection, channel=source.channel, data=raw)

    wrapped = Message.from_message(source)

    assert len(wrapped.components) == len(LAYOUT)
    assert "id" in attributes(wrapped.components)[0][1]
    assert attributes(wrapped.components) == attributes(direct.components)


def test_section_with_an_accessory_discord_py_dropped(client):
    section = {"type": 9, "components": [TEXT], "accessory": {"type": 250}}
    source = parse(client, make_message(components=[section], flags=1 << 15))

    wrapped = Message.from_message(source)

    assert wrapped.components[0].accessory is None
    assert wrapped.components[0].components[0].content == "text"


PREMIUM = {"type": 2, "id": 22, "style": 6, "sku_id": "900", "disabled": False}


def select(kind, **fields):
    data = {
        "type": kind,
        "id": 30 + kind,
        "custom_id": f"select{kind}",
        "min_values": 1,
        "max_values": 2,
        "disabled": True,
        **fields,
    }
    return {"type": 1, "id": 40 + kind, "components": [data]}


SELECTS = [
    select(5, default_values=[{"id": "1", "type": "user"}]),
    select(6, default_values=[{"id": "2", "type": "role"}]),
    select(7, default_values=[{"id": "3", "type": "user"}]),
    select(8, default_values=[{"id": "4", "type": "channel"}], channel_types=[0, 2]),
]
ROWS = [{"type": 1, "id": 21, "components": [PREMIUM]}, *SELECTS]


def test_fallback_payload_keeps_ids_sku_and_select_fields(client):
    source = parse(client, make_message(components=copy.deepcopy(ROWS)))

    payloads = [_component_payload(x) for x in source.components]

    assert payloads == ROWS


def test_selects_and_premium_button_match_raw_parsing(client):
    raw = make_message(components=copy.deepcopy(ROWS))
    source = parse(client, raw)
    direct = Message(state=client._connection, channel=source.channel, data=raw)

    wrapped = Message.from_message(source)

    assert attributes(wrapped.components) == attributes(direct.components)
