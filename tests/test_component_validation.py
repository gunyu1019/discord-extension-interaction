import copy
import datetime
import io
import re

import discord
import pytest

from discord.ext import interaction
from discord.ext.interaction.components import components_to_payload, from_payload
from discord.ext.interaction.http import handler_message_parameter
from discord.ext.interaction.interaction import create_context
from discord.ext.interaction.message import Message
from tests.helpers import (
    DM_CHANNEL_ID,
    MESSAGE_ID,
    make_component_interaction,
    make_interaction,
    make_message,
    make_modal_interaction,
    record_http,
    run,
)

V2 = 1 << 15
URL = "https://example.invalid/"
FUTURE = {"type": 99, "id": 7, "custom_id": "new", "nested": [{"type": 2}]}

Row = interaction.ActionRow
Text = interaction.TextDisplay
Item = interaction.CollapsibleItem
Group = interaction.OverflowMenuGroup

Placement = interaction.ComponentPlacementError
Limit = interaction.ComponentLimitError
Field = interaction.ComponentFieldError
Duplicate = interaction.DuplicateComponentError
Missing = interaction.MissingAttachmentError


def button(custom_id="a", **kwargs):
    kwargs.setdefault("label", "label")
    return interaction.Button(style=1, custom_id=custom_id, **kwargs)


def buttons(count):
    return [button(str(i)) for i in range(count)]


def options(count, **kwargs):
    fields = {"label": "label", **kwargs}
    return [interaction.SelectOption(value=str(i), **fields) for i in range(count)]


def select(custom_id="s", count=1, **kwargs):
    return interaction.Selection(custom_id, options(count), **kwargs)


def action(label="label", **kwargs):
    if "url" not in kwargs:
        kwargs.setdefault("custom_id", "action")
    return interaction.MenuActionItem(label, **kwargs)


def menu(*items, **kwargs):
    return interaction.OverflowMenu([Group(list(items) or [action()], **kwargs)])


def collapsible(*components, **kwargs):
    fields = {"label": "label", **kwargs}
    return interaction.Collapsible([Item(list(components) or [Text("a")], **fields)])


def section(*components, accessory=None):
    return interaction.Section(
        list(components) or [Text("a")], accessory=accessory or button()
    )


def gallery(count=1, **kwargs):
    item = interaction.MediaGalleryItem(URL, **kwargs)
    return interaction.MediaGallery([item] * count)


def text_file(name="a.txt", **kwargs):
    return discord.File(io.BytesIO(b"a"), name, **kwargs)


def label(component, **kwargs):
    return interaction.Label(component, **{"label": "label", **kwargs})


def radio(count=2, **kwargs):
    choices = [
        interaction.RadioGroupOption(str(i), **{"label": "a", **kwargs})
        for i in range(count)
    ]
    return interaction.RadioGroup("r", choices)


def checkboxes(count=1, **kwargs):
    choices = [interaction.CheckboxGroupOption(str(i), "a") for i in range(count)]
    return interaction.CheckboxGroup("c", choices, **kwargs)


def changed(component, **attributes):
    for name, value in attributes.items():
        setattr(component, name, value)
    return component


def build(components, **kwargs) -> dict:
    return handler_message_parameter(components=components, **kwargs).payload


def resolve(components, path):
    """The object at the path of an error, read as a user would write it."""
    return eval(path, {}, {"components": components})


def slash_context(client):
    return context(client, make_interaction(2, {"id": "1", "name": "cmd", "type": 1}))


def click_context(client, **message):
    payload = make_component_interaction(message=make_message(**message))
    return context(client, payload)


def context(client, payload):
    source = discord.Interaction(data=copy.deepcopy(payload), state=client._connection)
    return create_context(source, client, payload)


def message(client, **fields):
    channel = discord.PartialMessageable(state=client._connection, id=DM_CHANNEL_ID)
    return Message(
        state=client._connection, channel=channel, data=make_message(**fields)
    )


# Messages that are accepted. Values at a limit are allowed.
VALID = {
    "loose": lambda: [button(), select()],
    "five rows": lambda: buttons(5),
    "full row": lambda: [Row(buttons(5))],
    "row with a menu": lambda: [Row([*buttons(4), menu()])],
    "link": lambda: [interaction.Button(style=5, url="u" * 512)],
    "premium": lambda: [interaction.Button(sku_id=1)],
    "label": lambda: [button("a" * 100, label="a" * 80)],
    "select": lambda: [
        select("a" * 100, 25, placeholder="a" * 150, min_values=0, max_values=25)
    ],
    "option": lambda: [
        interaction.Selection(
            "a",
            [interaction.SelectOption("a" * 100, "b" * 100, "c" * 100)],
        )
    ],
    "option dicts": lambda: [
        interaction.Selection("a", [{"label": "a", "value": "b"}])
    ],
    "defaults": lambda: [interaction.UserSelection("a", default=[1, 2], max_values=2)],
    "disabled": lambda: [select(disabled=True)],
    "required is ignored": lambda: [select(required=True, min_values=0)],
    "section": lambda: [section(Text("a"), Text("b"), Text("c"))],
    "section thumbnail": lambda: [
        section(accessory=interaction.Thumbnail(URL, "a" * 1024, size=4))
    ],
    "section menu": lambda: [section(accessory=menu())],
    "text": lambda: [Text("a" * 2000), interaction.Container([Text("a" * 2000)])],
    "gallery": lambda: [gallery(10, description="a" * 1024)],
    "container": lambda: [
        interaction.Container(
            [
                Row([button()]),
                section(accessory=button("b")),
                Text("a"),
                gallery(),
                interaction.Separator(spacing=2),
                collapsible(),
            ],
            accent_color=0xFFFFFF,
        )
    ],
    "collapsible": lambda: [
        interaction.Collapsible(
            [Item([Text("a")], "a" * 100, "a" * 100) for _ in range(10)]
        )
    ],
    "collapsible children": lambda: [
        collapsible(Row([select()]), section(), gallery(), interaction.Separator())
    ],
    "overflow menu": lambda: [
        interaction.OverflowMenu(
            [Group([action(custom_id=str(i))], "a" * 80) for i in range(8)]
        )
    ],
    "menu items": lambda: [
        menu(
            action("a" * 80, description="a" * 100, style=2),
            action(url="u" * 512),
        )
    ],
    "ids": lambda: [Text("a", id=0), Text("b", id=0), Text("c", id=2**31 - 1)],
    "40 components": lambda: [Text("a") for _ in range(40)],
    "empty": lambda: [],
}


@pytest.mark.parametrize("name", VALID)
def test_valid_messages(name):
    components = VALID[name]()

    first = build(components)

    # The objects are not changed, so the same list can be sent again.
    assert build(components) == first
    assert len(first["components"]) == len(components)


# (components, error, path after "components[1]"); ".c0" is ".components[0]".
INVALID_MESSAGES = {
    # Placement
    "text input": (lambda: [Row([interaction.TextInput("a", 1)])], Placement, ".c0"),
    "loose text input": (lambda: [interaction.TextInput("a", 1)], Placement, ""),
    "label": (lambda: [label(select())], Placement, ""),
    "modal input": (lambda: [Row([interaction.Checkbox("a")])], Placement, ".c0"),
    "thumbnail": (lambda: [interaction.Thumbnail(URL)], Placement, ""),
    "menu item": (lambda: [action()], Placement, ""),
    "part": (lambda: [Item([Text("a")], "a")], Placement, ""),
    "not a component": (lambda: ["a"], Placement, ""),
    "class": (lambda: [interaction.Separator], Placement, ""),
    "row in a row": (lambda: [Row([Row([button()])])], Placement, ".c0"),
    "mixed row": (lambda: [Row([button(), button("b"), select()])], Placement, ".c2"),
    "mixed row with a menu": (lambda: [Row([select(), menu()])], Placement, ".c1"),
    "button in a section": (lambda: [section(button())], Placement, ".c0"),
    "accessory": (lambda: [section(accessory=select())], Placement, ".accessory"),
    "container in a container": (
        lambda: [interaction.Container([Text("a"), interaction.Container([])])],
        Placement,
        ".c1",
    ),
    "button in a container": (
        lambda: [interaction.Container([button()])],
        Placement,
        ".c0",
    ),
    "button in an item": (lambda: [collapsible(button())], Placement, ".items[0].c0"),
    "container in an item": (
        lambda: [collapsible(interaction.Container([]))],
        Placement,
        ".items[0].c0",
    ),
    "nested collapsible": (
        lambda: [collapsible(Text("a"), collapsible())],
        Placement,
        ".items[0].c1",
    ),
    "button in a menu": (lambda: [menu(button())], Placement, ".groups[0].c0"),
    "wrong part": (
        lambda: [changed(collapsible(), items=[Text("a")])],
        Placement,
        ".items[0]",
    ),
    # Limits
    "6 buttons": (lambda: [Row(buttons(6))], Limit, ""),
    "2 selects": (lambda: [Row([select(), select("t")])], Limit, ""),
    "no row": (lambda: [Row()], Limit, ""),
    "button label": (lambda: [button(label="a" * 81)], Limit, ""),
    "button url": (lambda: [interaction.Button(style=5, url="a" * 513)], Limit, ""),
    "custom_id": (lambda: [button("a" * 101)], Limit, ""),
    "empty custom_id": (lambda: [select("")], Limit, ""),
    "26 options": (lambda: [select(count=26)], Limit, ""),
    "option label": (
        lambda: [interaction.Selection("a", options(1, label="a" * 101))],
        Limit,
        ".options[0]",
    ),
    "option description": (
        lambda: [interaction.Selection("a", options(1, description="a" * 101))],
        Limit,
        ".options[0]",
    ),
    "option value": (
        lambda: [interaction.Selection("a", [{"label": "a", "value": "a" * 101}])],
        Limit,
        ".options[0]",
    ),
    "placeholder": (lambda: [select(placeholder="a" * 151)], Limit, ""),
    "min_values": (lambda: [select(min_values=26)], Limit, ""),
    "max_values": (lambda: [select(max_values=26)], Limit, ""),
    "max_values 0": (lambda: [select(max_values=0)], Limit, ""),
    "4 texts": (lambda: [section(*[Text("a")] * 4)], Limit, ""),
    "no text": (lambda: [changed(section(), components=[])], Limit, ""),
    "description": (
        lambda: [section(accessory=interaction.Thumbnail(URL, "a" * 1025))],
        Limit,
        ".accessory",
    ),
    "gallery": (lambda: [gallery(11)], Limit, ""),
    "empty gallery": (lambda: [gallery(0)], Limit, ""),
    "gallery text": (lambda: [gallery(description="a" * 1025)], Limit, ".items[0]"),
    "no items": (lambda: [interaction.Collapsible([])], Limit, ""),
    "11 items": (
        lambda: [interaction.Collapsible([Item([Text("a")], "a")] * 11)],
        Limit,
        "",
    ),
    "item label": (lambda: [collapsible(label="a" * 101)], Limit, ".items[0]"),
    "empty item label": (lambda: [collapsible(label="")], Limit, ".items[0]"),
    "item description": (
        lambda: [collapsible(description="a" * 101)],
        Limit,
        ".items[0]",
    ),
    "empty item": (
        lambda: [interaction.Collapsible([Item([], "a")])],
        Limit,
        ".items[0]",
    ),
    "no groups": (lambda: [interaction.OverflowMenu([])], Limit, ""),
    "empty group": (
        lambda: [interaction.OverflowMenu([Group([])])],
        Limit,
        ".groups[0]",
    ),
    "9 menu items": (
        lambda: [
            interaction.OverflowMenu(
                [
                    Group([action(custom_id=f"{i}{j}") for j in range(3)])
                    for i in range(3)
                ]
            )
        ],
        Limit,
        "",
    ),
    "group label": (lambda: [menu(label="a" * 81)], Limit, ".groups[0]"),
    "menu item label": (lambda: [menu(action("a" * 81))], Limit, ".groups[0].c0"),
    # Fields
    "no custom_id": (lambda: [button(None)], Field, ""),
    "both": (lambda: [button(url=URL)], Field, ""),
    "no url": (lambda: [interaction.Button(style=5, label="a")], Field, ""),
    "link with custom_id": (
        lambda: [interaction.Button(style=5, url=URL, custom_id="a")],
        Field,
        "",
    ),
    "premium label": (lambda: [interaction.Button(sku_id=1, label="a")], Field, ""),
    "sku_id": (lambda: [button(sku_id=1)], Field, ""),
    "style": (lambda: [interaction.Button(style=9, custom_id="a")], Field, ""),
    "min over max": (lambda: [select(min_values=3, max_values=2)], Field, ""),
    "defaults": (
        lambda: [changed(interaction.UserSelection("a"), default=[1, 2])],
        Field,
        "",
    ),
    "option": (lambda: [interaction.Selection("a", ["a"])], Field, ".options[0]"),
    "no accessory": (lambda: [changed(section(), accessory=None)], Field, ""),
    "thumbnail size": (
        lambda: [section(accessory=interaction.Thumbnail(URL, size=5))],
        Field,
        ".accessory",
    ),
    "file url": (lambda: [interaction.File(URL)], Field, ""),
    "spacing": (lambda: [interaction.Separator(spacing=3)], Field, ""),
    "accent color": (
        lambda: [interaction.Container([], accent_color=0x1000000)],
        Field,
        "",
    ),
    "menu item both": (
        lambda: [menu(action(url=URL, custom_id="a"))],
        Field,
        ".groups[0].c0",
    ),
    "menu item without custom_id": (
        lambda: [menu(action(custom_id=None))],
        Field,
        ".groups[0].c0",
    ),
    "id": (lambda: [button(id=2**31)], Field, ""),
    "id type": (lambda: [button(id="1")], Field, ""),
}


@pytest.mark.parametrize("name", INVALID_MESSAGES)
def test_invalid_messages(name):
    create, error_type, suffix = INVALID_MESSAGES[name]
    # A component before it, so that the index is not always 0.
    components = [Row([button("first")]), *create()]

    with pytest.raises(error_type) as caught:
        build(components)

    error = caught.value
    path = "components[1]" + re.sub(r"\.c(\d)", r".components[\1]", suffix)
    assert type(error) is error_type
    assert error.path == path
    assert error.component is resolve(components, error.path)
    assert str(error).startswith(f"{path}: ")
    assert isinstance(error, interaction.ComponentError)
    assert isinstance(error, ValueError)


@pytest.mark.parametrize(
    "component, hint",
    [
        (interaction.Container([button()]), "ActionRow"),
        (collapsible(select()), "ActionRow"),
        (interaction.TextInput("a", 1), "modals"),
        (label(select()), "modals"),
    ],
)
def test_placement_errors_say_what_to_do(component, hint):
    with pytest.raises(Placement, match=hint):
        build([component])


# Limits of the whole message
def test_nested_components_count():
    # A container (1), a collapsible (1) with a text (1), a menu with an item in a row
    # (3) and 34 texts; the collapsible item and the group do not count.
    inner = [collapsible(), Row([menu()]), *(Text("a") for _ in range(34))]
    components = [interaction.Container(inner)]
    assert build(components)["flags"] == V2

    components.append(Text("last"))
    with pytest.raises(Limit, match="41 components") as caught:
        build(components)

    assert caught.value.path == "components[1]"
    assert caught.value.component is components[1]


def test_an_automatic_row_counts():
    texts = [Text("a") for _ in range(38)]
    build([*texts, button()])

    with pytest.raises(Limit, match="row of its own"):
        build([Text("a"), *texts, button()])


def test_text_of_the_whole_message():
    components = [Text("a" * 3000), section(Text("b"), Text("c" * 1000))]

    with pytest.raises(Limit, match="4001") as caught:
        build(components)

    assert caught.value.path == "components[1].components[1]"


def test_five_rows_without_v2():
    with pytest.raises(Limit) as caught:
        build([Row([x]) for x in buttons(6)])
    assert caught.value.path == "components[5]"
    assert "row of its own" not in str(caught.value)

    with pytest.raises(Limit, match="row of its own"):
        build(buttons(6))

    # With V2 the rows are only limited by the number of components.
    assert len(build([*buttons(6), Text("a")])["components"]) == 7


@pytest.mark.parametrize(
    "components, name, path, other",
    [
        ([button(), button()], "custom_id", "components[1]", "components[0]"),
        (
            [interaction.Container([Row([select()])]), menu(action(custom_id="s"))],
            "custom_id",
            "components[1].groups[0].components[0]",
            "components[0].components[0].components[0]",
        ),
        (
            [Text("a", id=3), section(accessory=button(id=3))],
            "id",
            "components[1].accessory",
            "components[0]",
        ),
        (
            [button("new"), interaction.UnknownComponent(FUTURE)],
            "custom_id",
            "components[1]",
            "components[0]",
        ),
    ],
)
def test_duplicates_are_found_everywhere(components, name, path, other):
    with pytest.raises(Duplicate) as caught:
        build(components)

    assert caught.value.path == path
    assert str(caught.value).startswith(f"{path}: The {name} ")
    assert other in caught.value.message


# Components V2
@pytest.mark.parametrize(
    "components, is_v2",
    [
        ([button()], False),
        ([Row([select()])], False),
        ([Text("a")], True),
        ([Row([button(), menu()])], True),
        ([menu()], True),
        ([button(), interaction.Separator()], True),
    ],
)
def test_flag_is_added_for_nested_components(components, is_v2):
    assert build(components).get("flags", 0) == (V2 if is_v2 else 0)


def test_flags_of_the_caller_are_kept():
    flags = discord.MessageFlags(suppress_notifications=True)

    assert build([Text("a")], flags=flags)["flags"] == V2 | flags.value
    assert flags.value == 1 << 12


FIELDS = {
    "content": "a",
    "embed": discord.Embed(),
    "embeds": [discord.Embed(title="a")],
    "stickers": [1],
}


@pytest.mark.parametrize("edited", [discord.utils.MISSING, None])
@pytest.mark.parametrize("name", FIELDS)
def test_fields_that_v2_does_not_allow(name, edited):
    components = [button(), Row([menu()])]

    with pytest.raises(Field, match=name) as caught:
        build(components, edited_message=edited, **{name: FIELDS[name]})

    assert caught.value.path == name
    assert caught.value.component is components[1].components[0]
    assert "components[1].components[0]" in str(caught.value)
    # They are fine without V2.
    assert "flags" not in build([button()], **{name: FIELDS[name]})


def test_poll_is_not_allowed_with_v2():
    question = discord.Poll(question="a", duration=datetime.timedelta(hours=1))
    question.add_answer(text="b")

    with pytest.raises(Field, match="poll"):
        build([Text("a")], poll=question)


EMPTY = {"content": None, "embeds": [], "stickers": [], "poll": None}


def test_empty_fields_clear_a_message_that_is_converted():
    payload = build([Text("a")], edited_message=None, **EMPTY)

    assert payload["flags"] == V2
    assert (payload["content"], payload["embeds"]) == (None, [])
    assert payload["sticker_ids"] == []


def test_a_new_v2_message_has_no_empty_fields():
    assert set(build([Text("a")], **EMPTY)) == {"components", "flags"}


# Attachments
@pytest.mark.parametrize(
    "component",
    [
        lambda url: interaction.File(url),
        lambda url: interaction.MediaGallery([interaction.MediaGalleryItem(url)]),
        lambda url: section(accessory=interaction.Thumbnail(url)),
    ],
)
def test_attachments_have_to_be_sent(component):
    components = [interaction.Container([component("attachment://a.txt")])]

    with handler_message_parameter(components=components, file=text_file()):
        pass
    for files in ({}, {"files": [text_file("b.txt")]}):
        with pytest.raises(Missing, match="a.txt") as caught:
            build(components, **files)
        assert caught.value.path.startswith("components[0].components[0]")
        assert caught.value.component is resolve(components, caught.value.path)


def test_names_of_spoiler_files():
    file = text_file(spoiler=True)

    with handler_message_parameter(components=[interaction.File(file.uri)], file=file):
        pass
    with pytest.raises(Missing, match="attachment://SPOILER_a.txt"):
        build([interaction.File("attachment://a.txt")], file=text_file(spoiler=True))


def test_names_that_discord_changes_are_not_rejected():
    for name in ("my file.txt", "my_file.txt", "my%20file.txt"):
        components = [interaction.File(f"attachment://{name}")]
        with handler_message_parameter(
            components=components, file=text_file("my file.txt")
        ):
            pass


def test_attachments_of_an_edit(client):
    data = {"id": "1", "filename": "kept.txt", "size": 1, "url": URL, "proxy_url": URL}
    kept = discord.Attachment(data=data, state=client._connection)
    components = [interaction.File("attachment://kept.txt")]

    build(components, edited_message=None, attachments=[kept])
    # Which attachments the message has is not known.
    build(components, edited_message=None)
    with pytest.raises(Missing):
        build(components, edited_message=None, attachments=[])


# Unknown and received components
def test_unknown_components_are_kept_at_any_depth(client):
    raw = [
        FUTURE,
        {
            "type": 17,
            "components": [
                {"type": 9, "components": [{"type": 98}], "accessory": {"type": 97}},
                {
                    "type": 24,
                    "items": [{"label": "a", "components": [{"type": 96, "a": [1]}]}],
                },
                {"type": 1, "components": [{"type": 95, "custom_id": "b"}]},
            ],
        },
    ]
    components = message(client, components=raw, flags=V2).components

    unknown, container = components
    assert type(unknown) is interaction.UnknownComponent
    assert unknown.data == FUTURE
    assert (unknown.type.value, unknown.id, unknown.custom_id) == (99, 7, "new")
    first, collapsed, row = build(components)["components"][1]["components"]
    assert build(components)["components"][0] == FUTURE
    assert first["components"] == [{"type": 98}]
    assert first["accessory"] == {"type": 97}
    assert collapsed["items"][0]["components"] == [{"type": 96, "a": [1]}]
    assert row["components"] == [{"type": 95, "custom_id": "b"}]


def test_unknown_components_do_not_share_their_data():
    data = copy.deepcopy(FUTURE)
    unknown = interaction.UnknownComponent(data)
    data["nested"].clear()
    unknown.to_dict()["nested"].clear()

    assert build([unknown])["components"] == [FUTURE]
    assert unknown == interaction.UnknownComponent(FUTURE)
    assert unknown != interaction.UnknownComponent({"type": 99})


def test_an_unknown_component_counts_once():
    unknown = [interaction.UnknownComponent({"type": 99}) for _ in range(40)]

    # The flag is set, as every type added since V2 needs it.
    assert build(unknown)["flags"] == V2
    with pytest.raises(Limit):
        build([*unknown, interaction.UnknownComponent({"type": 99})])


def test_an_unknown_component_does_not_convert_a_message(client):
    unknown = interaction.UnknownComponent({"type": 99})
    row = Row([button(), unknown])

    assert "flags" not in build([row], content="a")
    assert "flags" not in build([row], edited_message=message(client))
    assert build([row], edited_message=message(client, flags=V2))["flags"] == V2


CDN = {
    "url": "https://cdn.discordapp.com/a.txt",
    "proxy_url": "https://media.discordapp.net/a.txt",
    "attachment_id": "5",
}
# Beyond what this package allows, as Discord may raise limits and add places.
RECEIVED = [
    {"type": 13, "id": 1, "file": CDN, "name": "a.txt", "size": 3, "spoiler": False},
    {
        "type": 17,
        "id": 0,
        "spoiler": False,
        "components": [
            {
                "type": 1,
                "id": 0,
                "components": [
                    {
                        "type": 2,
                        "id": 0,
                        "style": 9,
                        "label": "a" * 90,
                        "custom_id": str(i),
                        "disabled": False,
                    }
                    for i in range(6)
                ],
            },
            {
                "type": 9,
                "id": 0,
                "components": [{"type": 10, "content": "a"}] * 4,
                "accessory": {
                    "type": 11,
                    "media": {"url": URL},
                    "spoiler": False,
                    "size": 9,
                },
            },
        ],
    },
    {"type": 14, "id": 0, "divider": True, "spacing": 7},
]


def test_received_components_can_be_sent_back(client):
    received = message(client, components=RECEIVED, flags=V2)

    payload = build(received.components, edited_message=received)

    assert payload["components"] == components_to_payload(received.components)
    assert payload["components"][1:] == RECEIVED[1:]
    assert payload["components"][0]["file"] == {"url": "attachment://a.txt"}


def test_changed_received_components_are_checked(client):
    received = message(client, components=RECEIVED, flags=V2)
    components = received.components

    # A file has a URL of Discord, also after something else was changed.
    components[0].spoiler = True
    build(components, edited_message=received)

    components[1].components[0].components[2].label = "b" * 81
    with pytest.raises(Limit) as caught:
        build(components, edited_message=received)
    # Its button has changed, so the row with 6 buttons is not as received any more.
    assert caught.value.path == "components[1].components[0]"


def test_a_component_can_be_added_to_received_ones(client):
    raw = [
        {"type": 1, "id": 1, "components": [{"type": 2, "style": 1, "custom_id": "a"}]}
    ]
    components = message(client, components=raw).components
    components[0].components.append(button("b"))
    build(components)

    components.append(button("a", label="again"))
    with pytest.raises(Duplicate):
        build(components)


def test_parsing_does_not_validate():
    [row, text] = from_payload(
        [{"type": 1, "components": []}, {"type": 10, "content": "a" * 5000}]
    )

    assert row.components == []
    assert len(text.content) == 5000


def test_components_parsed_by_discord_py_can_be_sent(client):
    raw = [{"type": 1, "components": [{"type": 2, "style": 1, "custom_id": "a"}]}]
    source = discord.Message(
        state=client._connection,
        channel=discord.PartialMessageable(state=client._connection, id=1),
        data=make_message(components=raw),
    )

    payload = build(source.components)

    assert payload["components"][0]["type"] == 1
    assert "flags" not in payload


@pytest.mark.parametrize("make", [tuple, iter])
def test_any_iterable_is_accepted(client, make):
    row = Row(make([button(), button("b")]))
    choices = interaction.Selection("s", make(options(2)))

    payload = build(make([row, choices]))

    assert len(payload["components"][0]["components"]) == 2
    assert len(payload["components"][1]["components"][0]["options"]) == 2


# Modals
def one_row(**kwargs):
    fields = {"custom_id": "a", "style": 1, "label": "a", **kwargs}
    return Row([interaction.TextInput(**fields)])


VALID_MODALS = {
    "row": lambda: [one_row(label="a" * 45, placeholder="a" * 100, value="a" * 4000)],
    "text": lambda: [Text("a")],
    "label": lambda: [
        label(interaction.TextInput("a", 1), label="a" * 45, description="a" * 100)
    ],
    # Deprecated, not forbidden.
    "text input with a label": lambda: [
        label(interaction.TextInput("a", 1, label="inner"))
    ],
    "optional select": lambda: [label(select(required=False, min_values=0))],
    "optional upload": lambda: [
        label(interaction.FileUpload("a", required=False, min_values=0, max_values=10))
    ],
    "file types": lambda: [
        label(interaction.FileUpload("a", file_types=["image", ".pdf"]))
    ],
    "optional group": lambda: [label(checkboxes(10, required=False, min_values=0))],
    "radio": lambda: [label(radio(10))],
    "checkbox": lambda: [label(interaction.Checkbox("a"))],
    "color": lambda: [label(interaction.ColorPicker("a", default=0xFFFFFF))],
    "unknown": lambda: [label(interaction.UnknownComponent(FUTURE))],
    "five": lambda: [Text("a") for _ in range(5)],
}


@pytest.mark.parametrize("name", VALID_MODALS)
def test_valid_modals(client, name):
    recorder = record_http(client)
    components = VALID_MODALS[name]()

    run(client, slash_context(client).modal("a" * 100, "a" * 45, components))

    [call] = recorder.calls
    # Nothing is wrapped, and there is no V2 flag.
    assert call.payload["data"]["components"] == components_to_payload(components)
    assert "flags" not in call.payload["data"]


INNER = "components[0].component"
INVALID_MODALS = {
    "text input": (lambda: [interaction.TextInput("a", 1)], Placement, "components[0]"),
    "select": (lambda: [select()], Placement, "components[0]"),
    "button": (lambda: [Row([button()])], Placement, "components[0].components[0]"),
    "select in a row": (
        lambda: [Row([select()])],
        Placement,
        "components[0].components[0]",
    ),
    "container": (lambda: [interaction.Container([])], Placement, "components[0]"),
    "button in a label": (lambda: [label(button())], Placement, INNER),
    "text in a label": (lambda: [label(Text("a"))], Placement, INNER),
    "none": (lambda: [], Limit, "components"),
    "six": (lambda: [Text("a") for _ in range(6)], Limit, "components[5]"),
    "text": (lambda: [Text("a" * 4000), Text("b")], Limit, "components[1]"),
    "label": (lambda: [label(select(), label="a" * 46)], Limit, "components[0]"),
    "label description": (
        lambda: [label(select(), description="a" * 101)],
        Limit,
        "components[0]",
    ),
    "row label": (
        lambda: [one_row(label="a" * 46)],
        Limit,
        "components[0].components[0]",
    ),
    "value": (
        lambda: [label(interaction.TextInput("a", 1, value="a" * 4001))],
        Limit,
        INNER,
    ),
    "max_length": (
        lambda: [label(interaction.TextInput("a", 1, max_length=4001))],
        Limit,
        INNER,
    ),
    "one radio option": (lambda: [label(radio(1))], Limit, INNER),
    "radio option": (
        lambda: [label(radio(label="a" * 101))],
        Limit,
        INNER + ".options[0]",
    ),
    "11 checkboxes": (lambda: [label(checkboxes(11))], Limit, INNER),
    "11 files": (
        lambda: [label(interaction.FileUpload("a", max_values=11))],
        Limit,
        INNER,
    ),
    "11 file types": (
        lambda: [label(interaction.FileUpload("a", file_types=[".a"] * 11))],
        Limit,
        INNER,
    ),
    "no row label": (
        lambda: [one_row(label=None)],
        Field,
        "components[0].components[0]",
    ),
    "no label": (lambda: [label(select(), label=None)], Field, "components[0]"),
    "no component": (lambda: [label(None)], Field, "components[0]"),
    "style": (lambda: [label(interaction.TextInput("a", 3))], Field, INNER),
    "lengths": (
        lambda: [label(interaction.TextInput("a", 1, min_length=5, max_length=4))],
        Field,
        INNER,
    ),
    "disabled": (lambda: [label(select(disabled=True))], Field, INNER),
    "min_values": (lambda: [label(select(min_values=0))], Field, INNER),
    "required min_values": (
        lambda: [label(select(min_values=0, required=True))],
        Field,
        INNER,
    ),
    "upload min_values": (
        lambda: [label(interaction.FileUpload("a", min_values=0))],
        Field,
        INNER,
    ),
    "group min_values": (lambda: [label(checkboxes(min_values=0))], Field, INNER),
    "file type": (
        lambda: [label(interaction.FileUpload("a", file_types=["pdf"]))],
        Field,
        INNER,
    ),
    "color": (
        lambda: [label(interaction.ColorPicker("a", default=0x1000000))],
        Field,
        INNER,
    ),
    "duplicate": (
        lambda: [label(select()), label(select())],
        Duplicate,
        "components[1].component",
    ),
}


@pytest.mark.parametrize("name", INVALID_MODALS)
def test_invalid_modals(client, name):
    create, error_type, path = INVALID_MODALS[name]
    recorder = record_http(client)
    ctx = slash_context(client)
    components = create()

    with pytest.raises(error_type) as caught:
        run(client, ctx.modal("modal", "title", components))

    assert type(caught.value) is error_type
    assert caught.value.path == path
    if path != "components":
        assert caught.value.component is resolve(components, path)
    assert recorder.calls == []
    # The interaction is unanswered, so another response is possible.
    run(client, ctx.modal("modal", "title", [Text("a")]))
    assert len(recorder.calls) == 1


@pytest.mark.parametrize(
    "custom_id, title, path",
    [("", "a", "custom_id"), ("a" * 101, "a", "custom_id"), ("a", "a" * 46, "title")],
)
def test_custom_id_and_title_of_a_modal(client, custom_id, title, path):
    record_http(client)

    with pytest.raises(Limit) as caught:
        run(client, slash_context(client).modal(custom_id, title, [Text("a")]))

    assert caught.value.path == path


def test_an_input_without_a_label_says_so(client):
    with pytest.raises(Placement, match="Label"):
        run(client, slash_context(client).modal("a", "a", [select()]))


# The methods that send
def callback(**fields):
    return {
        "interaction": {"id": "1", "type": 2},
        "resource": {"type": 4, "message": make_message(**fields)},
    }


def test_an_error_leaves_the_interaction_unanswered(client):
    recorder = record_http(client, default=callback())
    ctx = slash_context(client)
    file = text_file()

    with pytest.raises(Placement):
        run(client, ctx.send(file=file, components=[action()]))

    assert recorder.calls == []
    assert not ctx.responded and not ctx.deferred
    # The file is still open and can be sent.
    assert file.fp.read() == b"a"
    file.reset()
    run(client, ctx.send(file=file, components=[button()]))
    assert ctx.responded


def test_send_adds_the_flag_to_its_own(client):
    recorder = record_http(client, default=callback())

    run(client, slash_context(client).send(components=[Text("a")], hidden=True))

    data = recorder.calls[0].payload["data"]
    assert data["flags"] == V2 | 64
    assert "content" not in data


def test_send_after_defer_is_a_new_message(client):
    recorder = record_http(client, default=make_message())
    ctx = slash_context(client)
    run(client, ctx.defer())

    with pytest.raises(Missing):
        run(client, ctx.send(components=[interaction.File("attachment://a.txt")]))
    run(client, ctx.send(components=[Text("a")]))

    assert recorder.calls[-1].payload["flags"] == V2


def test_ctx_edit_does_not_know_the_message(client):
    recorder = record_http(client, default=make_message())
    ctx = slash_context(client)
    run(client, ctx.defer())

    run(client, ctx.edit(content="a"))
    # It may be a V2 message, which has no limit of rows.
    run(client, ctx.edit(components=buttons(6)))
    run(client, ctx.edit(content=None, components=[Text("a")]))
    with pytest.raises(Field):
        run(client, ctx.edit(content="a", components=[Text("a")]))

    assert [x.payload.get("flags") for x in recorder.calls[1:]] == [None, None, V2]


@pytest.mark.parametrize("fields", [{"content": "a"}, {"embed": discord.Embed()}])
def test_update_of_a_v2_message(client, fields):
    recorder = record_http(client)
    text = {"type": 10, "id": 1, "content": "a"}
    ctx = click_context(client, components=[text], flags=V2)

    with pytest.raises(Field) as caught:
        run(client, ctx.update(**fields))
    assert caught.value.path in fields
    with pytest.raises(Field):
        run(client, ctx.update(components=[button()], **fields))
    assert recorder.calls == []

    run(client, ctx.update(components=ctx.message.components))
    data = recorder.calls[0].payload["data"]
    assert (data["components"], data["flags"]) == ([text], V2)


def test_update_converts_a_message(client):
    recorder = record_http(client)
    ctx = click_context(client, content="a")

    run(client, ctx.update(content=None, components=[Text("a")]))

    data = recorder.calls[0].payload["data"]
    assert data["content"] is None
    assert data["flags"] == V2


def test_update_from_a_modal(client):
    record_http(client)
    payload = make_modal_interaction(message=make_message(flags=V2))

    with pytest.raises(Field):
        run(client, context(client, payload).update(content="a"))


def test_message_edit_knows_its_flags(client):
    recorder = record_http(client, default=make_message())
    known = message(client, flags=V2)

    with pytest.raises(Field):
        run(client, known.edit("a"))
    assert recorder.calls == []

    target = interaction.MessageEditable(known.channel, MESSAGE_ID)
    run(client, target.edit("a"))
    run(client, known.edit(content=None, embeds=[], components=[Text("a")]))
    assert recorder.calls[-1].payload["flags"] == V2


def test_channel_send_is_validated(client):
    recorder = record_http(client, default=make_message())
    channel = interaction.MessageTransferable(
        client._connection, message(client).channel
    )

    with pytest.raises(Field):
        run(client, channel.send("a", components=[Text("a")]))
    with pytest.raises(Placement) as caught:
        layout = [Row([button(), button("b"), select()])]
        run(client, channel.send(components=layout))
    assert caught.value.path == "components[0].components[2]"
    assert recorder.calls == []

    run(client, channel.send(components=[Text("a")], silent=True))
    assert recorder.calls[0].payload["flags"] == V2 | 1 << 12


# The examples of the specification that test_components_v2.py does not send
def test_specification_panel_example(client):
    recorder = record_http(client, default=callback())
    ctx = slash_context(client)

    run(
        client,
        ctx.send(
            "아래에서 선택해 주세요.",
            components=[
                interaction.ActionRow(
                    [
                        interaction.Button(
                            style=discord.ButtonStyle.primary,
                            label="확인",
                            custom_id="panel_ok",
                        ),
                        interaction.Button(
                            style=discord.ButtonStyle.link,
                            label="문서",
                            url="https://discord.com",
                        ),
                    ]
                ),
                interaction.Selection(
                    custom_id="panel_color",
                    placeholder="색상",
                    options=[
                        interaction.SelectOption(label="빨강", value="red", emoji="🔴"),
                        interaction.SelectOption(
                            label="파랑", value="blue", emoji="🔵"
                        ),
                    ],
                ),
                interaction.UserSelection(
                    "panel_users", max_values=3, default=[ctx.author]
                ),
            ],
        ),
    )

    data = recorder.calls[0].payload["data"]
    assert [x["type"] for x in data["components"]] == [1, 1, 1]
    assert "flags" not in data


def test_specification_confirm_example(client):
    recorder = record_http(client, default=callback())
    row = interaction.ActionRow(
        [
            interaction.Button(
                style=discord.ButtonStyle.danger, label="진행", custom_id="confirm_yes"
            ),
            interaction.Button(
                style=discord.ButtonStyle.secondary,
                label="취소",
                custom_id="confirm_no",
            ),
        ]
    )

    run(client, slash_context(client).send("계속할까요?", components=[row]))
    run(client, click_context(client).update(content="완료", components=[]))

    assert recorder.calls[1].payload["data"]["components"] == []


def test_specification_survey_example(client):
    recorder = record_http(client)
    components = [
        interaction.TextDisplay("의견을 남겨 주세요."),
        interaction.Label(interaction.TextInput("opinion", style=2), label="의견"),
        interaction.Label(
            interaction.RadioGroup(
                "score",
                [
                    interaction.RadioGroupOption("good", "좋음"),
                    interaction.RadioGroupOption("bad", "나쁨"),
                ],
            ),
            label="평가",
        ),
        interaction.Label(
            interaction.FileUpload("files", required=False, min_values=0), label="첨부"
        ),
        interaction.Label(
            interaction.ColorPicker(
                "color", required=False, default=discord.Color.blurple()
            ),
            label="색상",
        ),
    ]

    run(client, slash_context(client).modal("survey", "설문", components))

    sent = recorder.calls[0].payload["data"]["components"]
    assert [x["type"] for x in sent] == [10, 18, 18, 18, 18]
