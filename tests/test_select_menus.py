"""Buttons, select menus, text inputs and the automatic action row."""

import copy

import discord
import pytest

import discord.ext.interaction as interaction
from discord.ext.interaction.components import (
    component_from_payload,
    components_to_payload,
    from_payload,
    message_components_to_payload,
    wrap_components,
)
from discord.ext.interaction.interaction import create_context
from discord.ext.interaction.message import Message
from tests.helpers import (
    CHANNEL_ID,
    GUILD_ID,
    ROLE_ID,
    THREAD_ID,
    USER_ID,
    add_guild,
    feed,
    make_component_interaction,
    make_interaction,
    make_member,
    make_message,
    make_thread,
    make_user,
    record_http,
    run,
)

CUSTOM = {"id": "400000000000000001", "name": "blob"}
ENTITY_CLASSES = [
    (interaction.UserSelection, 5),
    (interaction.RoleSelection, 6),
    (interaction.MentionableSelection, 7),
    (interaction.ChannelSelection, 8),
]
OPTION = interaction.SelectOption(label="one", value="1")


def string_selection(**kwargs):
    return interaction.Selection("select", [OPTION], **kwargs)


ALL_SELECTIONS = [string_selection] + [
    lambda cls=cls, **kwargs: cls("select", **kwargs) for cls, _ in ENTITY_CLASSES
]


@pytest.fixture
def objects(client):
    """One object of every kind a select menu can preselect."""
    guild = add_guild(client)
    state = client._connection
    app_channel = discord.app_commands.AppCommandChannel(
        state=state,
        data={"id": "11", "type": 0, "name": "c", "permissions": "0"},
        guild_id=GUILD_ID,
    )
    app_thread = discord.app_commands.AppCommandThread(
        state=state,
        data=make_thread(id="12", permissions="0"),
        guild_id=GUILD_ID,
    )
    return {
        "user": state.store_user(make_user()),
        "member": discord.Member(guild=guild, state=state, data=make_member()),
        "client_user": client.user,
        "role": guild.get_role(ROLE_ID),
        "channel": guild.get_channel(CHANNEL_ID),
        "thread": discord.Thread(guild=guild, state=state, data=make_thread()),
        "partial_channel": discord.PartialMessageable(state=state, id=13),
        "app_channel": app_channel,
        "app_thread": app_thread,
    }


# Payloads of the select menus
@pytest.mark.parametrize("cls, number", ENTITY_CLASSES)
def test_entity_selection_payload(cls, number):
    menu = cls("pick")

    assert menu.to_dict() == {"type": number, "custom_id": "pick"}
    assert menu.type == discord.ComponentType(number)


def test_entity_selection_payload_with_every_argument():
    menu = interaction.ChannelSelection(
        "pick",
        default=[20, "21"],
        disabled=True,
        placeholder="channel",
        min_values=0,
        max_values=3,
        channel_types=[discord.ChannelType.text, 11],
        required=False,
        id=9,
    )

    assert menu.to_dict() == {
        "type": 8,
        "custom_id": "pick",
        "disabled": True,
        "placeholder": "channel",
        "min_values": 0,
        "max_values": 3,
        "default_values": [
            {"id": "20", "type": "channel"},
            {"id": "21", "type": "channel"},
        ],
        "channel_types": [0, 11],
        "required": False,
        "id": 9,
    }


@pytest.mark.parametrize("make", ALL_SELECTIONS)
def test_disabled_and_required_are_sent_only_when_meant(make):
    plain = make().to_dict()
    enabled = make(disabled=False).to_dict()

    assert "disabled" not in plain and "disabled" not in enabled
    assert "required" not in plain
    assert make(disabled=True).to_dict()["disabled"] is True
    assert make(required=True).to_dict()["required"] is True
    assert make(required=False).to_dict()["required"] is False


# Default values
@pytest.mark.parametrize(
    "cls, name, expected_type",
    [
        (interaction.UserSelection, "user", "user"),
        (interaction.UserSelection, "member", "user"),
        (interaction.UserSelection, "client_user", "user"),
        (interaction.RoleSelection, "role", "role"),
        (interaction.MentionableSelection, "user", "user"),
        (interaction.MentionableSelection, "member", "user"),
        (interaction.MentionableSelection, "role", "role"),
        (interaction.ChannelSelection, "channel", "channel"),
        (interaction.ChannelSelection, "thread", "channel"),
        (interaction.ChannelSelection, "partial_channel", "channel"),
        (interaction.ChannelSelection, "app_channel", "channel"),
        (interaction.ChannelSelection, "app_thread", "channel"),
    ],
)
def test_default_takes_objects(objects, cls, name, expected_type):
    value = objects[name]

    sent = cls("pick", default=value).to_dict()["default_values"]

    assert sent == [{"id": str(value.id), "type": expected_type}]


@pytest.mark.parametrize(
    "cls, name",
    [
        (interaction.UserSelection, "role"),
        (interaction.UserSelection, "channel"),
        (interaction.RoleSelection, "member"),
        (interaction.MentionableSelection, "channel"),
        (interaction.MentionableSelection, "thread"),
        (interaction.ChannelSelection, "user"),
        (interaction.ChannelSelection, "role"),
    ],
)
def test_default_of_the_wrong_kind_is_rejected(objects, cls, name):
    with pytest.raises(TypeError, match=cls.__name__):
        cls("pick", default=objects[name])


@pytest.mark.parametrize(
    "cls, expected_type",
    [
        (interaction.UserSelection, "user"),
        (interaction.RoleSelection, "role"),
        (interaction.ChannelSelection, "channel"),
    ],
)
def test_default_takes_ids(cls, expected_type):
    # ``ctx.values`` holds strings.
    menu = cls("pick", default=(THREAD_ID, "5"), max_values=2)

    assert menu.to_dict()["default_values"] == [
        {"id": str(THREAD_ID), "type": expected_type},
        {"id": "5", "type": expected_type},
    ]
    assert cls("pick", default=5).default == [
        interaction.SelectDefaultValue(5, expected_type)
    ]


@pytest.mark.parametrize("value", [USER_ID, str(USER_ID), [USER_ID]])
def test_mentionable_selection_needs_to_know_the_kind_of_an_id(value):
    with pytest.raises(TypeError, match="SelectDefaultValue"):
        interaction.MentionableSelection("pick", default=value)


def test_mentionable_selection_takes_default_values(objects):
    menu = interaction.MentionableSelection(
        "pick",
        default=[
            interaction.SelectDefaultValue(objects["user"], "user"),
            discord.SelectDefaultValue(
                id=ROLE_ID, type=discord.SelectDefaultValueType.role
            ),
        ],
        max_values=2,
    )

    assert menu.to_dict()["default_values"] == [
        {"id": str(USER_ID), "type": "user"},
        {"id": str(ROLE_ID), "type": "role"},
    ]


def test_default_value_of_the_wrong_kind_is_rejected():
    with pytest.raises(TypeError, match="UserSelection"):
        interaction.UserSelection(
            "pick", default=interaction.SelectDefaultValue(1, "role")
        )


@pytest.mark.parametrize("value", [True, 1.5, "name", object(), {"id": "1"}])
def test_default_that_is_not_an_id_or_object_is_rejected(value):
    with pytest.raises(TypeError):
        interaction.UserSelection("pick", default=value)


def test_select_default_value_checks_its_arguments():
    with pytest.raises(ValueError, match="'user', 'role' or 'channel'"):
        interaction.SelectDefaultValue(1, "emoji")
    with pytest.raises(TypeError):
        interaction.SelectDefaultValue("one", "user")


@pytest.mark.parametrize(
    "default, limits",
    [
        ([1, 2], {}),
        ([1], {"min_values": 2, "max_values": 3}),
        ([1, 2, 3], {"max_values": 2}),
        ([1], {"min_values": 0, "max_values": 0}),
    ],
)
def test_number_of_defaults_has_to_fit_the_limits(default, limits):
    with pytest.raises(ValueError, match="defaults"):
        interaction.UserSelection("pick", default=default, **limits)


def test_no_defaults_are_not_counted():
    menu = interaction.UserSelection("pick", default=[], min_values=2, max_values=3)

    assert "default_values" not in menu.to_dict()


def test_number_of_defaults_is_checked_again_when_sent():
    menu = interaction.RoleSelection("pick", default=1)
    menu.default = [1, 2]

    with pytest.raises(ValueError, match="defaults"):
        menu.to_dict()

    menu.max_values = 2
    assert len(menu.to_dict()["default_values"]) == 2


# Buttons
def test_premium_button():
    class SKU:
        id = 42

    for button in (
        interaction.Button(sku_id=42),
        interaction.Button(style=discord.ButtonStyle.premium, sku_id=SKU()),
        interaction.Button(style=6, sku_id="42"),
    ):
        assert button.to_dict() == {"type": 2, "style": 6, "sku_id": "42"}


def test_button_without_style_and_sku_is_rejected():
    with pytest.raises(TypeError, match="style"):
        interaction.Button(label="button")


@pytest.mark.parametrize(
    "component",
    [
        interaction.ActionRow([], id=3),
        interaction.Button(style=1, custom_id="a", id=3),
        string_selection(id=3),
        interaction.UserSelection("a", id=3),
        interaction.RoleSelection("a", id=3),
        interaction.MentionableSelection("a", id=3),
        interaction.ChannelSelection("a", id=3),
        interaction.TextInput("a", 1, id=3),
    ],
    ids=lambda x: type(x).__name__,
)
def test_every_component_sends_and_reads_back_its_id(component):
    payload = components_to_payload([component])[0]

    assert payload["id"] == 3
    assert component_from_payload(payload).id == 3


# Emoji
@pytest.mark.parametrize(
    "emoji, expected",
    [
        ("\N{LARGE RED CIRCLE}", {"name": "\N{LARGE RED CIRCLE}"}),
        ("<:blob:400000000000000001>", CUSTOM),
        ("<a:blob:400000000000000001>", {**CUSTOM, "animated": True}),
        (discord.PartialEmoji(name="blob", id=400000000000000001), CUSTOM),
        (CUSTOM, CUSTOM),
    ],
    ids=["unicode", "custom", "animated", "partial", "dict"],
)
def test_emoji_of_buttons_and_options(emoji, expected):
    button = interaction.Button(style=1, custom_id="a", emoji=emoji)
    option = interaction.SelectOption(label="one", value="1", emoji=emoji)

    assert button.to_dict()["emoji"] == expected
    assert option.to_dict()["emoji"] == expected


def test_emoji_of_a_server(client):
    emoji = discord.Emoji(
        guild=add_guild(client),
        state=client._connection,
        data={**CUSTOM, "animated": True, "require_colons": True, "managed": False},
    )

    button = interaction.Button(style=1, custom_id="a", emoji=emoji)
    option = interaction.SelectOption(label="one", value="1", emoji=emoji)

    assert button.to_dict()["emoji"] == {**CUSTOM, "animated": True}
    assert option.to_dict()["emoji"] == {**CUSTOM, "animated": True}


def test_emoji_in_discord_py_shape_is_read_like_a_received_one():
    unicode = {"type": 2, "style": 1, "emoji": {"id": None, "name": "x"}}
    custom = {"type": 2, "style": 1, "emoji": {"id": 400000000000000001, "name": "b"}}

    assert component_from_payload(unicode).emoji == {"name": "x"}
    assert component_from_payload(custom).emoji["id"] == "400000000000000001"


# Text input
def test_text_input_is_required_and_has_no_label_by_default():
    text = interaction.TextInput("opinion", style=discord.TextStyle.paragraph)

    assert text.to_dict() == {
        "type": 4,
        "custom_id": "opinion",
        "style": 2,
        "required": True,
    }


def test_text_input_positional_arguments_stay():
    text = interaction.TextInput("opinion", 1, "label", 2, 3, False, "v", "p")

    assert text.to_dict() == {
        "type": 4,
        "custom_id": "opinion",
        "style": 1,
        "label": "label",
        "min_length": 2,
        "max_length": 3,
        "required": False,
        "value": "v",
        "placeholder": "p",
    }


def test_received_text_input_without_required_is_required():
    received = component_from_payload({"type": 4, "custom_id": "a", "style": 1})
    optional = component_from_payload(
        {"type": 4, "custom_id": "a", "style": 1, "required": False}
    )

    assert received.required is True
    assert optional.required is False


# Automatic action row
def loose_components():
    return [
        interaction.Button(style=1, label="a", custom_id="a"),
        interaction.Button(style=2, label="b", custom_id="b"),
        string_selection(),
        interaction.UserSelection("u"),
        interaction.RoleSelection("r"),
        interaction.MentionableSelection("m"),
        interaction.ChannelSelection("c"),
    ]


def test_each_loose_component_gets_its_own_row():
    components = loose_components()

    sent = message_components_to_payload(components)

    assert sent == [{"type": 1, "components": [x.to_dict()]} for x in components]


def test_rows_are_left_as_they_are():
    buttons = [interaction.Button(style=1, custom_id=str(i)) for i in range(2)]
    row = interaction.ActionRow(buttons)
    loose = interaction.Button(style=1, custom_id="loose")
    components = [row, loose]

    wrapped = wrap_components(components)

    assert wrapped[0] is row
    assert wrapped[1].components == [loose]
    assert components == [row, loose] and components[1] is loose
    assert row.components is buttons and len(buttons) == 2


def test_the_class_attribute_decides_what_is_wrapped():
    class Loose(interaction.TextInput):
        AUTO_ROW = True

    class Bare(interaction.Button):
        AUTO_ROW = False

    wrapped = wrap_components([Loose("a", 1), Bare(style=1, custom_id="b")])

    assert [type(x) for x in wrapped] == [interaction.ActionRow, Bare]


def test_children_and_modals_are_not_wrapped():
    components = loose_components()

    assert components_to_payload(components) == [x.to_dict() for x in components]


def test_modal_is_sent_without_rows(client):
    payload = make_interaction(2, {"id": "1", "name": "cmd", "type": 1})
    ctx = create_context(
        discord.Interaction(data=copy.deepcopy(payload), state=client._connection),
        client,
        payload,
    )
    recorder = record_http(client)
    menu = string_selection()

    label = interaction.Label(menu, label="Menu")

    run(client, ctx.modal("modal", "title", [label]))

    assert recorder.calls[0].payload["data"]["components"] == [
        {"type": 18, "label": "Menu", "component": menu.to_dict()}
    ]


# Reading a message and sending its components again
RECEIVED = [
    {
        "type": 1,
        "id": 1,
        "components": [
            {
                "type": 2,
                "id": 2,
                "style": 1,
                "label": "a",
                "custom_id": "a",
                "emoji": CUSTOM,
                "disabled": True,
            },
            {"type": 2, "id": 3, "style": 6, "sku_id": "42", "disabled": False},
        ],
    },
    {
        "type": 1,
        "id": 4,
        "components": [
            {
                "type": 3,
                "id": 5,
                "custom_id": "s",
                "disabled": True,
                "options": [
                    {"label": "one", "value": "1", "emoji": CUSTOM, "default": True}
                ],
            }
        ],
    },
    {
        "type": 1,
        "id": 6,
        "components": [
            {
                "type": 7,
                "id": 7,
                "custom_id": "m",
                "min_values": 0,
                "max_values": 2,
                "default_values": [
                    {"id": "1", "type": "user"},
                    {"id": "2", "type": "role"},
                ],
            }
        ],
    },
    {
        "type": 1,
        "id": 8,
        "components": [
            {"type": 8, "id": 9, "custom_id": "c", "channel_types": [0, 99]}
        ],
    },
    {"type": 1, "id": 10, "components": [{"type": 5, "id": 11, "custom_id": "u"}]},
    {"type": 1, "id": 12, "components": [{"type": 6, "id": 13, "custom_id": "r"}]},
]


def test_received_components_are_sent_back_unchanged(client):
    original = copy.deepcopy(RECEIVED)
    raw = make_message(components=RECEIVED)
    source = discord.Message(
        state=client._connection,
        channel=discord.PartialMessageable(state=client._connection, id=1),
        data=copy.deepcopy(raw),
    )

    message = Message.from_message(source, raw)

    assert message_components_to_payload(message.components) == original
    assert RECEIVED == original


# Comparisons
@pytest.mark.parametrize("component", from_payload(RECEIVED) + loose_components())
@pytest.mark.parametrize("other", [None, 1, "a", {}, OPTION])
def test_comparing_with_other_types_does_not_raise(component, other):
    assert (component == other) is False
    assert (component != other) is True


def test_components_of_different_classes_differ():
    components = loose_components() + [
        interaction.TextInput("a", 1),
        interaction.ActionRow([]),
    ]

    for index, left in enumerate(components):
        for right in components[index + 1 :]:
            assert left != right
            assert right != left


def test_link_and_premium_buttons_differ_by_their_target():
    link = interaction.Button(style=5, url="https://a.invalid")

    assert link == interaction.Button(style=5, url="https://a.invalid")
    assert link != interaction.Button(style=5, url="https://b.invalid")
    assert interaction.Button(sku_id=1) != interaction.Button(sku_id=2)


def test_option_compared_with_a_dict_does_not_raise():
    assert OPTION != {"value": "1"}
    assert interaction.Selection("s", [OPTION]) != interaction.Selection(
        "s", [OPTION.to_dict()]
    )


# Component events
@pytest.mark.parametrize("cls, number", ENTITY_CLASSES)
def test_entity_selection_click_reaches_its_handler(client, cls, number):
    received = []

    @interaction.detect_component(custom_id="pick", component_type=cls)
    async def pick(ctx):
        received.append(ctx.component_type)

    client.add_detect_component(pick)
    payload = make_component_interaction("pick", number, values=[str(USER_ID)])

    run(client, feed(client, "INTERACTION_CREATE", payload))

    assert received == [number]
