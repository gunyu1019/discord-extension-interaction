"""Layout and media components (specification 14)."""

import copy
import io

import discord
import pytest

import discord.ext.interaction as interaction
from discord.ext.interaction.components import (
    component_from_payload,
    components_to_payload,
    from_payload,
)
from discord.ext.interaction.interaction import create_context
from discord.ext.interaction.layout_component import (
    component_children,
    walk_components,
)
from discord.ext.interaction.message import Message
from tests.helpers import (
    DM_CHANNEL_ID,
    make_component_interaction,
    make_message,
    record_http,
    run,
)

DOCS = "https://discord.com/developers/docs"


def one_payload(component) -> dict:
    [payload] = components_to_payload([component])
    return payload


def text(content: str = "t") -> dict:
    return {"type": 10, "content": content}


def button(custom_id: str = "b") -> dict:
    return {
        "type": 2,
        "style": 1,
        "label": "b",
        "custom_id": custom_id,
        "disabled": False,
    }


def received_media(url: str) -> dict:
    return {
        "url": url,
        "proxy_url": "https://media.discordapp.net/x.png",
        "height": 10,
        "width": 20,
        "placeholder": "abc",
        "placeholder_version": 1,
        "content_type": "image/png",
        "flags": 1,
        "content_scan_metadata": {"flags": 0},
        "attachment_id": "400000000000000001",
    }


# One of each component as Discord returns it, and as it is sent back.
def received_and_sent(url: str = "https://cdn.discordapp.com/x.png"):
    received = received_media(url)
    sent = {"url": url}
    items = []

    def add(data: dict, replace: dict = None):
        items.append((data, {**data, **(replace or {})}))

    add({"type": 10, "id": 1, "content": "hello"})
    thumbnail = {
        "type": 11,
        "id": 4,
        "media": received,
        "description": "alt",
        "spoiler": True,
        "size": 4,
    }
    add(
        {
            "type": 9,
            "id": 2,
            "components": [{"type": 10, "id": 3, "content": "in a section"}],
            "accessory": thumbnail,
        },
        {"accessory": {**thumbnail, "media": sent}},
    )
    add(
        {
            "type": 12,
            "id": 5,
            "items": [{"media": received, "description": "d", "spoiler": False}],
        },
        {"items": [{"media": sent, "description": "d", "spoiler": False}]},
    )
    card = {"type": 13, "id": 6, "spoiler": False}
    # name and size are only ever set by Discord, which takes no other URL back.
    items.append(
        (
            {**card, "file": received, "name": "x.png", "size": 2048},
            {**card, "file": {"url": "attachment://x.png"}},
        )
    )
    add({"type": 14, "id": 7, "divider": False, "spacing": 2})
    add(
        {
            "type": 24,
            "id": 8,
            "items": [
                {
                    "label": "a",
                    "description": "about a",
                    "expanded": True,
                    "components": [{"type": 10, "id": 9, "content": "inside"}],
                }
            ],
        }
    )
    menu = {
        "type": 25,
        "id": 11,
        "groups": [
            {
                "label": "more",
                "components": [
                    {
                        "type": 26,
                        "id": 12,
                        "label": "remind",
                        "style": 2,
                        "custom_id": "remind",
                        "description": "later",
                        "emoji": {"id": None, "name": "\N{BELL}"},
                        "disabled": True,
                    }
                ],
            },
            {
                "components": [
                    {
                        "type": 26,
                        "id": 13,
                        "label": "docs",
                        "style": 3,
                        "url": DOCS,
                        "disabled": False,
                    }
                ]
            },
        ],
    }
    row = {"type": 1, "components": [button(), menu]}
    sent_row = copy.deepcopy(row)
    # PartialEmoji leaves the empty id out.
    del sent_row["components"][1]["groups"][0]["components"][0]["emoji"]["id"]
    items.append((row, sent_row))
    add(
        {
            "type": 17,
            "id": 14,
            "accent_color": 0,
            "spoiler": True,
            "components": [{"type": 10, "id": 15, "content": "boxed"}],
        }
    )
    return [a for a, _ in items], [b for _, b in items]


def test_every_received_component_is_sent_back_without_losing_anything():
    received, sent = received_and_sent()
    original = copy.deepcopy(received)

    components = from_payload(received)

    assert [type(x).__name__ for x in components] == [
        "TextDisplay",
        "Section",
        "MediaGallery",
        "File",
        "Separator",
        "Collapsible",
        "ActionRow",
        "Container",
    ]
    assert components_to_payload(components) == sent
    # The same objects can be sent twice, and parsing does not touch the data.
    assert components_to_payload(components) == sent
    assert received == original
    assert from_payload(sent) == components


def test_received_read_only_fields_are_readable():
    received, _ = received_and_sent()
    components = from_payload(received)
    file = components[3]
    media = components[1].accessory.media

    assert (file.name, file.size) == ("x.png", 2048)
    assert media.url == "https://cdn.discordapp.com/x.png"
    assert media.proxy_url == "https://media.discordapp.net/x.png"
    assert (media.height, media.width) == (10, 20)
    assert (media.placeholder, media.placeholder_version) == ("abc", 1)
    assert (media.content_type, media.flags) == ("image/png", 1)
    assert media.content_scan_metadata == {"flags": 0}
    assert media.attachment_id == 400000000000000001
    assert file.file.attachment_id == 400000000000000001


def test_constructed_file_has_no_name_or_size():
    file = interaction.File("attachment://a.txt")

    assert file.name is None and file.size is None
    assert file.file.proxy_url is None and file.file.attachment_id is None
    with pytest.raises(AttributeError):
        file.name = "other"


def test_minimal_payloads_parse():
    components = from_payload(
        [
            {"type": 11, "media": {"url": "u"}},
            {"type": 13, "file": {"url": "attachment://a"}},
            {"type": 14},
            {"type": 17, "components": [], "accent_color": None},
            {
                "type": 25,
                "groups": [{"components": [{"type": 26, "label": "l"}]}],
            },
        ]
    )
    thumbnail, file, separator, container, menu = components

    assert thumbnail.size is interaction.ThumbnailSize.large_responsive
    assert thumbnail.spoiler is False and thumbnail.description is None
    assert file.spoiler is False and file.id is None
    assert (separator.divider, separator.spacing) == (True, 1)
    assert container.accent_color is None
    item = menu.groups[0].components[0]
    assert item.style is interaction.MenuActionItemStyle.default
    assert item.disabled is False


def test_unknown_child_types_do_not_break_parsing():
    section = component_from_payload(
        {"type": 9, "components": [text()], "accessory": {"type": 999}}
    )
    container = component_from_payload(
        {"type": 17, "components": [{"type": 999}, text()]}
    )

    assert len(section.components) == 1
    assert section.accessory is None or section.accessory.TYPE != 2
    assert [x for x in container.components if isinstance(x, interaction.TextDisplay)]


def test_unknown_enum_values_are_kept():
    thumbnail = component_from_payload({"type": 11, "media": {"url": "u"}, "size": 9})
    item = component_from_payload({"type": 26, "label": "l", "style": 9})

    assert one_payload(thumbnail)["size"] == 9
    assert one_payload(item)["style"] == 9


@pytest.mark.parametrize(
    "cls, number",
    [
        (interaction.Section, 9),
        (interaction.TextDisplay, 10),
        (interaction.Thumbnail, 11),
        (interaction.MediaGallery, 12),
        (interaction.File, 13),
        (interaction.Separator, 14),
        (interaction.Container, 17),
        (interaction.Collapsible, 24),
        (interaction.OverflowMenu, 25),
        (interaction.MenuActionItem, 26),
    ],
)
def test_types_are_registered_and_need_the_v2_flag(cls, number):
    assert cls.TYPE == number
    assert cls.IS_V2 is True
    assert issubclass(cls, interaction.Components)


def test_parts_of_components_are_not_components():
    for cls in (
        interaction.CollapsibleItem,
        interaction.OverflowMenuGroup,
        interaction.MediaGalleryItem,
        interaction.UnfurledMediaItem,
    ):
        assert not issubclass(cls, interaction.Components)


def test_component_type_is_exposed_like_the_other_components():
    assert interaction.TextDisplay("t").type is discord.ComponentType.text_display
    assert interaction.Collapsible([]).type.value == 24


def test_only_the_overflow_menu_is_wrapped_into_a_row_automatically():
    assert interaction.OverflowMenu.AUTO_ROW is True
    assert not getattr(interaction.TextDisplay, "AUTO_ROW", False)
    assert not getattr(interaction.MenuActionItem, "AUTO_ROW", False)


def test_file_is_this_packages_class():
    assert interaction.File is interaction.layout_component.File
    assert interaction.File is not discord.File


def test_media_accepts_a_url_or_an_item():
    item = interaction.UnfurledMediaItem("https://a")

    assert interaction.Thumbnail("https://a").media == item
    assert interaction.Thumbnail(item).media is item
    assert interaction.MediaGalleryItem("https://a").media == item
    assert interaction.File("https://a").file == item

    thumbnail = interaction.Thumbnail("https://a")
    thumbnail.media = "https://b"
    assert one_payload(thumbnail)["media"] == {"url": "https://b"}


def test_optional_id_is_sent():
    assert one_payload(interaction.TextDisplay("t", id=5))["id"] == 5
    assert "id" not in one_payload(interaction.TextDisplay("t"))
    assert one_payload(interaction.Separator(id=6))["id"] == 6
    assert one_payload(interaction.Container([], id=7))["id"] == 7


@pytest.mark.parametrize("name", ["accent_color", "accent_colour"])
@pytest.mark.parametrize("value", [0x5865F2, discord.Color(0x5865F2)])
def test_accent_color(name, value):
    container = interaction.Container([], **{name: value})

    assert container.accent_color == container.accent_colour == discord.Color(0x5865F2)
    assert one_payload(container)["accent_color"] == 0x5865F2


def test_black_accent_color_is_sent():
    assert one_payload(interaction.Container([], 0))["accent_color"] == 0
    assert "accent_color" not in one_payload(interaction.Container([]))


def test_separator_accepts_discords_enum():
    separator = interaction.Separator(spacing=discord.SeparatorSpacing.large)

    assert one_payload(separator) == {"type": 14, "divider": True, "spacing": 2}


def test_menu_action_item_style_follows_the_url():
    style = interaction.MenuActionItemStyle

    assert interaction.MenuActionItem("a", custom_id="a").style is style.default
    assert interaction.MenuActionItem("a", url=DOCS).style is style.link
    assert one_payload(interaction.MenuActionItem("a", url=DOCS))["style"] == 3
    danger = interaction.MenuActionItem("a", custom_id="a", style=2)
    assert danger.style is style.danger


def test_menu_action_item_keeps_conflicting_fields_for_validation():
    item = interaction.MenuActionItem("a", custom_id="a", url=DOCS)

    payload = one_payload(item)

    assert (payload["custom_id"], payload["url"]) == ("a", DOCS)


@pytest.mark.parametrize(
    "emoji, expected",
    [
        ("\N{BELL}", {"name": "\N{BELL}"}),
        ("<:bell:123456789012345678>", {"name": "bell", "id": 123456789012345678}),
        (
            discord.PartialEmoji(name="a", id=1, animated=True),
            {"name": "a", "id": 1, "animated": True},
        ),
        ({"name": "x"}, {"name": "x"}),
    ],
)
def test_menu_action_item_emoji(emoji, expected):
    item = interaction.MenuActionItem("a", custom_id="a", emoji=emoji)

    assert one_payload(item)["emoji"] == expected


def test_menu_action_item_accepts_a_guild_emoji(client):
    emoji = discord.Emoji(
        guild=discord.Object(1),
        state=client._connection,
        data={"id": "2", "name": "e", "animated": False},
    )

    item = interaction.MenuActionItem("a", custom_id="a", emoji=emoji)

    assert one_payload(item)["emoji"] == {"name": "e", "id": 2}


@pytest.mark.parametrize(
    "build",
    [
        lambda: interaction.TextDisplay(1),
        lambda: interaction.TextDisplay("t", id="1"),
        lambda: interaction.Section(["text"], None),
        lambda: interaction.Section([], "button"),
        lambda: interaction.Section(interaction.TextDisplay("t"), None),
        lambda: interaction.Thumbnail(discord.File(io.BytesIO(), "a.png")),
        lambda: interaction.Thumbnail("u", size="large"),
        lambda: interaction.MediaGallery(["https://a"]),
        lambda: interaction.File(None),
        lambda: interaction.Separator(spacing="large"),
        lambda: interaction.Container(["text"]),
        lambda: interaction.Container([], accent_color="red"),
        lambda: interaction.Container([], accent_color=1, accent_colour=1),
        lambda: interaction.CollapsibleItem([], label=None),
        lambda: interaction.Collapsible([interaction.TextDisplay("t")]),
        lambda: interaction.MenuActionItem(None),
        lambda: interaction.MenuActionItem("a", style=discord.ButtonStyle.danger),
        lambda: interaction.MenuActionItem("a", emoji=1),
        lambda: interaction.OverflowMenu([interaction.MenuActionItem("a")]),
        lambda: interaction.OverflowMenuGroup(["a"]),
    ],
)
def test_obviously_wrong_types_raise(build):
    with pytest.raises(TypeError):
        build()


def test_equality_compares_what_would_be_sent():
    row = interaction.ActionRow([])

    assert interaction.TextDisplay("a") == interaction.TextDisplay("a")
    assert interaction.TextDisplay("a") != interaction.TextDisplay("b")
    assert interaction.TextDisplay("a") != interaction.Separator()
    assert not interaction.TextDisplay("a") == row
    assert interaction.TextDisplay("a") != None  # noqa: E711
    assert interaction.MediaGalleryItem("u") != "u"


def layout() -> list:
    return [
        interaction.Section([interaction.TextDisplay("a")], interaction.Thumbnail("u")),
        interaction.Container(
            [
                interaction.Collapsible(
                    [
                        interaction.CollapsibleItem(
                            [
                                interaction.ActionRow(
                                    [
                                        interaction.OverflowMenu(
                                            [
                                                interaction.OverflowMenuGroup(
                                                    [interaction.MenuActionItem("m")]
                                                )
                                            ]
                                        )
                                    ]
                                )
                            ],
                            label="l",
                        )
                    ]
                )
            ]
        ),
        interaction.MediaGallery([interaction.MediaGalleryItem("u")]),
    ]


def test_walk_components_reaches_everything_with_its_path():
    found = [(path, type(x).__name__) for path, x in walk_components(layout())]

    menu = "components[1].components[0].items[0].components[0].components[0]"
    assert found == [
        ("components[0]", "Section"),
        ("components[0].components[0]", "TextDisplay"),
        ("components[0].accessory", "Thumbnail"),
        ("components[1]", "Container"),
        ("components[1].components[0]", "Collapsible"),
        ("components[1].components[0].items[0]", "CollapsibleItem"),
        ("components[1].components[0].items[0].components[0]", "ActionRow"),
        (menu, "OverflowMenu"),
        (menu + ".groups[0]", "OverflowMenuGroup"),
        (menu + ".groups[0].components[0]", "MenuActionItem"),
        ("components[2]", "MediaGallery"),
        ("components[2].items[0]", "MediaGalleryItem"),
    ]
    assert interaction.walk_components is walk_components


def test_component_children_of_things_without_children():
    assert list(component_children(interaction.TextDisplay("a"))) == []
    assert list(component_children(interaction.ActionRow())) == []
    assert list(component_children({"items": 1})) == []


# The examples of specification 14, sent as written.


def send(client, **kwargs) -> dict:
    recorder = record_http(client, default=make_message())

    async def main():
        channel = discord.PartialMessageable(state=client._connection, id=DM_CHANNEL_ID)
        target = interaction.MessageTransferable(client._connection, channel)
        await target.send(**kwargs)

    run(client, main())
    [call] = recorder.calls
    return call.payload


def test_specification_notice_example(client):
    payload = send(
        client,
        file=discord.File(io.BytesIO(b"notice"), "notice.txt"),
        components=[
            interaction.Container(
                [
                    interaction.Section(
                        [interaction.TextDisplay("## 공지")],
                        accessory=interaction.Button(
                            style=discord.ButtonStyle.primary,
                            label="확인",
                            custom_id="notice_ok",
                        ),
                    ),
                    interaction.Separator(spacing=2),
                    interaction.File(
                        interaction.UnfurledMediaItem("attachment://notice.txt")
                    ),
                ],
                accent_color=0x5865F2,
            ),
        ],
    )

    [container] = payload["components"]
    section, separator, file = container["components"]
    assert (container["type"], container["accent_color"]) == (17, 0x5865F2)
    assert section["components"] == [text("## 공지")]
    assert section["accessory"]["custom_id"] == "notice_ok"
    assert separator == {"type": 14, "divider": True, "spacing": 2}
    assert file == {
        "type": 13,
        "file": {"url": "attachment://notice.txt"},
        "spoiler": False,
    }


def test_specification_release_example(client):
    payload = send(
        client,
        components=[
            interaction.TextDisplay("# 3.5 버전"),
            interaction.Collapsible(
                [
                    interaction.CollapsibleItem(
                        [interaction.TextDisplay("- 새 캐릭터 2종")],
                        label="새 콘텐츠",
                        expanded=True,
                    ),
                    interaction.CollapsibleItem(
                        [interaction.TextDisplay("- 버그 수정")],
                        label="수정 사항",
                        description="총 4건",
                    ),
                ]
            ),
            interaction.ActionRow(
                [
                    interaction.Button(
                        style=discord.ButtonStyle.primary,
                        label="적용",
                        custom_id="apply",
                    ),
                    interaction.OverflowMenu(
                        [
                            interaction.OverflowMenuGroup(
                                [
                                    interaction.MenuActionItem(
                                        "다시 알림", custom_id="remind"
                                    ),
                                    interaction.MenuActionItem(
                                        "건너뛰기",
                                        custom_id="skip",
                                        style=interaction.MenuActionItemStyle.danger,
                                    ),
                                ],
                                label="추가 작업",
                            ),
                            interaction.OverflowMenuGroup(
                                [interaction.MenuActionItem("문서", url=DOCS)]
                            ),
                        ]
                    ),
                ]
            ),
        ],
    )

    title, collapsible, row = payload["components"]
    assert title == text("# 3.5 버전")
    assert collapsible == {
        "type": 24,
        "items": [
            {
                "label": "새 콘텐츠",
                "expanded": True,
                "components": [text("- 새 캐릭터 2종")],
            },
            {
                "label": "수정 사항",
                "description": "총 4건",
                "expanded": False,
                "components": [text("- 버그 수정")],
            },
        ],
    }
    menu = row["components"][1]
    item = {"type": 26, "disabled": False}
    assert menu == {
        "type": 25,
        "groups": [
            {
                "label": "추가 작업",
                "components": [
                    {**item, "label": "다시 알림", "style": 1, "custom_id": "remind"},
                    {**item, "label": "건너뛰기", "style": 2, "custom_id": "skip"},
                ],
            },
            {"components": [{**item, "label": "문서", "style": 3, "url": DOCS}]},
        ],
    }


def test_modal_example_text_display():
    assert one_payload(interaction.TextDisplay("의견을 남겨 주세요.")) == text(
        "의견을 남겨 주세요."
    )


def test_received_message_exposes_v2_components(client):
    received, sent = received_and_sent()
    data = make_message(components=received, flags=1 << 15)
    state = client._connection
    channel = discord.PartialMessageable(state=state, id=DM_CHANNEL_ID)

    message = Message(state=state, channel=channel, data=copy.deepcopy(data))

    assert components_to_payload(message.components) == sent


def test_click_on_a_menu_item_reports_its_type(client):
    ctx = create_context(
        discord.Interaction(
            data=make_component_interaction("remind", component_type=26),
            state=client._connection,
        ),
        client,
    )

    assert ctx.component_type == interaction.MenuActionItem.TYPE
    assert ctx.custom_id == "remind"
