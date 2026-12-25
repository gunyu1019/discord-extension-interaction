"""``Message.from_message`` against parsing the raw payload."""

import copy

import discord
import pytest

import discord.ext.interaction as interaction
from discord.ext.interaction.message import Message
from tests.helpers import MESSAGE_ID, add_guild, make_guild, make_message, make_user

CUSTOM = {"id": "400000000000000001", "name": "blob"}
ANIMATED = {"id": "400000000000000002", "name": "party", "animated": True}
UNICODE = {"name": "\N{THUMBS UP SIGN}"}

BUTTONS = {
    "type": 1,
    "id": 1,
    "components": [
        {
            "type": 2,
            "id": 2,
            "style": 1,
            "label": "custom",
            "custom_id": "a",
            "emoji": CUSTOM,
        },
        {"type": 2, "style": 2, "custom_id": "b", "emoji": UNICODE},
        {"type": 2, "style": 3, "custom_id": "c", "emoji": ANIMATED},
        {"type": 2, "style": 5, "label": "link", "url": "https://example.com"},
        {"type": 2, "style": 4, "label": "off", "custom_id": "d", "disabled": True},
    ],
}
SELECT = {
    "type": 1,
    "components": [
        {
            "type": 3,
            "custom_id": "select",
            "placeholder": "pick",
            "min_values": 0,
            "max_values": 2,
            "options": [
                {
                    "label": "one",
                    "value": "1",
                    "description": "first",
                    "default": True,
                    "emoji": CUSTOM,
                },
                {"label": "two", "value": "2", "emoji": UNICODE},
                {"label": "three", "value": "3"},
            ],
        }
    ],
}


def parse(client, raw: dict) -> discord.Message:
    guild = client.get_guild(int(raw["guild_id"])) if "guild_id" in raw else None
    if guild is not None:
        channel = guild.get_channel(int(raw["channel_id"]))
    else:
        channel = discord.PartialMessageable(
            state=client._connection, id=int(raw["channel_id"])
        )
    return discord.Message(
        state=client._connection, channel=channel, data=copy.deepcopy(raw)
    )


def build_both(client, raw: dict) -> tuple[Message, Message]:
    source = parse(client, raw)
    direct = Message(
        state=client._connection, channel=source.channel, data=copy.deepcopy(raw)
    )
    return direct, Message.from_message(source)


def dump(value):
    """Turns components into plain data, so every attribute takes part in ``==``.

    Except for the JSON they were built from, which discord.py completes.
    """
    if isinstance(value, (interaction.Components, interaction.SelectOption)):
        attributes = {k: v for k, v in vars(value).items() if k != "_received"}
        return type(value).__name__, {k: dump(v) for k, v in attributes.items()}
    if isinstance(value, list):
        return [dump(x) for x in value]
    return value


def test_components_match_raw_parsing(client):
    direct, wrapped = build_both(client, make_message(components=[BUTTONS, SELECT]))

    assert dump(wrapped.components) == dump(direct.components)
    assert wrapped.components[0].components[0].emoji["id"] == CUSTOM["id"]
    assert wrapped.components[0].components[3].emoji is None


def test_disabled_select_is_kept(client):
    select = copy.deepcopy(SELECT)
    select["components"][0]["disabled"] = True

    wrapped = Message.from_message(parse(client, make_message(components=[select])))

    assert wrapped.components[0].components[0].disabled is True


def test_components_of_every_kind_are_wrapped(client):
    # discord.py fills in the limits, the raw data leaves them out if they are 1.
    limits = {"min_values": 1, "max_values": 1}
    selects = [
        {"type": 1, "components": [{"type": kind, "custom_id": str(kind), **limits}]}
        for kind in (5, 6, 7, 8)
    ]
    text = {"type": 10, "content": "text"}
    section = {
        "type": 9,
        "components": [text],
        "accessory": {"type": 2, "style": 1, "custom_id": "accessory"},
    }
    raw = make_message(
        components=[
            text,
            section,
            {"type": 14},
            {"type": 17, "components": [BUTTONS]},
            *selects,
            BUTTONS,
        ],
        flags=1 << 15,
    )

    direct, wrapped = build_both(client, raw)

    assert dump(wrapped.components) == dump(direct.components)
    layout = [type(x).__name__ for x in wrapped.components[:4]]
    assert layout == ["TextDisplay", "Section", "Separator", "Container"]


def test_reply_is_wrapped_without_touching_source(client):
    resolved = make_message(id=str(MESSAGE_ID - 1), components=[BUTTONS])
    raw = make_message(
        type=19,
        message_reference={
            "message_id": resolved["id"],
            "channel_id": resolved["channel_id"],
        },
        referenced_message=resolved,
    )
    source = parse(client, raw)
    reference = source.reference
    original = reference.resolved

    wrapped = Message.from_message(source)

    assert source.reference is reference
    assert reference.resolved is original
    assert type(original) is discord.Message
    assert wrapped.reference is not reference
    assert wrapped.reference.message_id == reference.message_id
    assert wrapped.reference.jump_url == reference.jump_url
    assert isinstance(wrapped.reference.resolved, Message)
    assert isinstance(wrapped.reference.resolved.components[0], interaction.ActionRow)


@pytest.mark.parametrize("referenced", [{}, {"referenced_message": None}])
def test_unresolved_and_deleted_references_stay(client, referenced):
    raw = make_message(
        type=19,
        message_reference={"message_id": "1", "channel_id": "2"},
        **referenced,
    )
    source = parse(client, raw)

    wrapped = Message.from_message(source)

    assert wrapped.reference.resolved is source.reference.resolved


def test_attributes_carry_over_and_source_is_unmodified(client):
    guild = make_guild()
    add_guild(client, guild)
    attachment = {
        "id": "5",
        "filename": "a.txt",
        "size": 1,
        "url": "https://example.com/a.txt",
        "proxy_url": "https://example.com/a.txt",
    }
    source = parse(
        client, make_message(guild, attachments=[attachment], components=[BUTTONS])
    )
    components = source.components
    before = [x.to_dict() for x in components]

    wrapped = Message.from_message(source)

    assert isinstance(wrapped, discord.Message)
    assert wrapped == source
    for name in (
        "id",
        "author",
        "guild",
        "channel",
        "content",
        "attachments",
        "jump_url",
        "created_at",
        "type",
        "flags",
    ):
        assert getattr(wrapped, name) == getattr(source, name), name
    assert source.components is components
    assert [x.to_dict() for x in source.components] == before
    assert all(isinstance(x, discord.ActionRow) for x in source.components)


def test_wrapped_message_is_returned_unchanged(client):
    wrapped = Message.from_message(parse(client, make_message()))

    assert Message.from_message(wrapped) is wrapped


def test_missing_components_attribute(client):
    source = parse(client, make_message(author=make_user()))
    del source.components

    assert Message.from_message(source).components == []
