"""MIT License

Copyright (c) 2021 gunyu1019

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

# Buttons, select menus and overflow menus. The inputs that only modals have are in
# modal_component.
# OverflowMenuGroup is a part of a component, not a component: it does not derive from
# Components.

from collections.abc import Iterable, Mapping
from typing import Any

import discord

from .base import (
    Components,
    _check_list,
    _check_type,
    _ComparesByPayload,
    _ComponentV2,
    _to_list,
    _without_none,
    components_to_payload,
    from_payload,
)
from .enums import MenuActionItemStyle
from .utils import get_enum

__all__ = [
    "SelectOption",
    "SelectDefaultValue",
    "Button",
    "BaseSelection",
    "Selection",
    "UserSelection",
    "RoleSelection",
    "MentionableSelection",
    "ChannelSelection",
    "MenuActionItem",
    "OverflowMenuGroup",
    "OverflowMenu",
]

EmojiInput = str | discord.PartialEmoji | discord.Emoji | dict
# What ``default`` of a select menu takes, alone or in a list.
DefaultInput = Any


def _emoji_to_payload(emoji: EmojiInput) -> dict:
    """The JSON of an emoji. A string is a unicode emoji or ``<:name:id>``."""
    if isinstance(emoji, str):
        emoji = discord.PartialEmoji.from_str(emoji)
    elif isinstance(emoji, discord.Emoji):
        emoji = discord.PartialEmoji(
            name=emoji.name, animated=emoji.animated, id=emoji.id
        )

    if not isinstance(emoji, discord.PartialEmoji):
        return dict(emoji)
    data = {"name": emoji.name or None}
    if emoji.id is not None:
        data["id"] = str(emoji.id)
    if emoji.animated:
        data["animated"] = True
    return data


def _emoji_from_payload(emoji: dict | None) -> dict | None:
    """A received emoji with a string ID, or without ``id`` for a unicode emoji."""
    if emoji is None or "id" not in emoji:
        return emoji
    data = dict(emoji)
    if data["id"] is None:
        del data["id"]
    else:
        data["id"] = str(data["id"])
    return data


def _is_id(value: Any) -> bool:
    if isinstance(value, str):
        return value.isdigit()
    return isinstance(value, int) and not isinstance(value, bool)


class SelectOption:
    """An option of a :class:`Selection`.

    Attributes
    ----------
    label : str
        The label displayed to the user. Max. 100 characters.
    value : str
        The value sent to the bot. Max. 100 characters.
    description : Optional[str]
        The description displayed below the label. Max. 100 characters.
    emoji : Optional[Union[str, discord.PartialEmoji, discord.Emoji, dict]]
        The emoji of the option. A string must be a unicode emoji or ``<:name:id>``. A
        dictionary has the keys ``id``, ``name`` and ``animated``.
    default : Optional[bool]
        Whether the option is preselected.
    """

    def __init__(
        self,
        label: str,
        value: str,
        description: str | None = None,
        emoji: EmojiInput | None = None,
        default: bool = False,
    ):
        self.label = label
        self.value = value
        self.description = description
        self.emoji = emoji
        self.default = default

    def __str__(self) -> str:
        if self.emoji:
            base = f"{self.emoji} {self.label}"
        else:
            base = self.label

        if self.description:
            return f"{base}\n{self.description}"
        return base

    def __eq__(self, other):
        if not isinstance(other, SelectOption):
            return NotImplemented
        return self.value == other.value

    def to_dict(self) -> dict:
        data = {"label": self.label, "value": self.value}

        if self.description is not None:
            data["description"] = self.description
        if self.emoji is not None:
            data["emoji"] = _emoji_to_payload(self.emoji)
        if self.default is not None:
            data["default"] = self.default

        return data

    @classmethod
    def from_dict(cls, payload: dict):
        label: str = payload.get("label")
        value: str = payload.get("value")
        description: str | None = payload.get("description")
        emoji = _emoji_from_payload(payload.get("emoji"))
        default: bool = payload.get("default", False)
        return cls(
            label=label,
            value=value,
            description=description,
            emoji=emoji,
            default=default,
        )


class SelectDefaultValue:
    """A preselected user, role or channel of a select menu.

    Parameters
    ----------
    id : Union[int, str, discord.abc.Snowflake]
        The ID, or an object with an ``id``.
    type : str
        ``"user"``, ``"role"`` or ``"channel"``, or the corresponding
        :class:`discord.SelectDefaultValueType`.

    Raises
    ------
    TypeError
        ``id`` is not a valid ID.
    ValueError
        ``type`` is not one of the supported values.
    """

    def __init__(self, id: Any, type: str | discord.SelectDefaultValueType):
        id = getattr(id, "id", id)
        type = getattr(type, "value", type)
        if not _is_id(id):
            raise TypeError(f"The id of a default value must be an ID, not {id!r}.")
        if type not in ("user", "role", "channel"):
            raise ValueError(
                f"The type of a default value must be 'user', 'role' or 'channel', "
                f"not {type!r}."
            )
        self.id = int(id)
        self.type = type

    def __eq__(self, other):
        if not isinstance(other, SelectDefaultValue):
            return NotImplemented
        return self.id == other.id and self.type == other.type

    def __hash__(self):
        return hash((self.id, self.type))

    def __repr__(self) -> str:
        return f"<SelectDefaultValue id={self.id} type={self.type!r}>"

    def to_dict(self) -> dict:
        return {"id": str(self.id), "type": self.type}

    @classmethod
    def from_dict(cls, payload: dict):
        return cls(payload["id"], payload["type"])


class Button(Components):
    """A button.

    Attributes
    ----------
    style : Union[discord.ButtonStyle, int]
        The style of the button. Can be omitted if ``sku_id`` is specified, which
        creates a premium button.
    label : Optional[str]
        The label of the button. Max. 80 characters.
    emoji : Optional[Union[str, discord.PartialEmoji, discord.Emoji, dict]]
        The emoji of the button. A string must be a unicode emoji or ``<:name:id>``. A
        dictionary has the keys ``id``, ``name`` and ``animated``.
    custom_id: Optional[str]
        The ID that identifies the button. Max. 100 characters. Not displayed to the
        user. Not available for link and premium buttons.
    url: Optional[str]
        The URL opened by a button with the style ``link`` (5). No event is sent to the
        bot.
    disabled: Optional[bool]
        Whether the button is disabled.
    sku_id: Optional[int]
        The SKU of a button with the style ``premium`` (6). Objects with an ``id`` are
        also accepted. A premium button cannot have a label, emoji, ``custom_id`` or
        URL.
    """

    TYPE = 2
    AUTO_ROW = True

    def __init__(
        self,
        style: int | discord.ButtonStyle | None = None,
        label: str = None,
        emoji: EmojiInput | None = None,
        custom_id: str = None,
        url: str = None,
        disabled: bool = None,
        sku_id: int | str | discord.abc.Snowflake | None = None,
        id: int | None = None,
    ):
        super().__init__(components_type=discord.ComponentType.button, id=id)

        if style is None:
            if sku_id is None:
                raise TypeError("A button needs a style unless it has a sku_id.")
            style = discord.ButtonStyle.premium
        # Accepting a button's style as an int will be disabled.
        if isinstance(style, int):
            style = get_enum(discord.ButtonStyle, style)
        sku_id = getattr(sku_id, "id", sku_id)
        self.style = style
        self.label = label
        self.emoji = emoji
        self.custom_id = custom_id
        self.url = url
        self.disabled = disabled
        self.sku_id = None if sku_id is None else int(sku_id)

    def to_dict(self) -> dict:
        base = {"type": 2, "style": int(self.style)}

        if self.label is not None:
            base["label"] = self.label
        if self.emoji is not None:
            base["emoji"] = _emoji_to_payload(self.emoji)

        style = int(self.style)
        # A received button may have a style that is not known yet; it keeps all.
        is_new = not 1 <= style <= 6
        if (style < 5 or is_new) and self.custom_id is not None:
            base["custom_id"] = self.custom_id
        if (style == 5 or is_new) and self.url is not None:
            base["url"] = self.url
        if (style == 6 or is_new) and self.sku_id is not None:
            base["sku_id"] = str(self.sku_id)

        if self.disabled is not None:
            base["disabled"] = self.disabled

        return self._with_id(base)

    @classmethod
    def from_dict(cls, payload: dict):
        style = get_enum(discord.ButtonStyle, payload["style"])
        label = payload.get("label")
        emoji = _emoji_from_payload(payload.get("emoji"))
        custom_id = payload.get("custom_id")
        url = payload.get("url")
        disabled = payload.get("disabled", False)
        return cls(
            style=style,
            label=label,
            emoji=emoji,
            custom_id=custom_id,
            url=url,
            disabled=disabled,
            sku_id=payload.get("sku_id"),
            id=payload.get("id"),
        )

    def __eq__(self, other):
        if not isinstance(other, Button):
            return NotImplemented
        return (
            self.custom_id == other.custom_id
            and self.url == other.url
            and self.sku_id == other.sku_id
            and super().__eq__(other)
        )


class BaseSelection(Components):
    """The common attributes of all select menus.

    Attributes
    ----------
    custom_id: str
        The ID that identifies the menu. Max. 100 characters. Not displayed to the user.
    disabled: Optional[bool]
        Whether the menu is disabled. Only available in messages.
    placeholder : Optional[str]
        The text displayed while nothing is selected. Max. 150 characters.
    min_values : Optional[int]
        The minimum number of items to select, from 0 to 25. The default of Discord is
        1.
    max_values: Optional[int]
        The maximum number of items to select, from 1 to 25. The default of Discord is
        1.
    required: Optional[bool]
        Whether a selection is required to submit the modal. Defaults to ``True``. Only
        available in modals.
    """

    AUTO_ROW = True

    def __init__(
        self,
        components_type: discord.ComponentType,
        custom_id: str,
        disabled: bool = False,
        placeholder: str = None,
        min_values: int = None,
        max_values: int = None,
        required: bool | None = None,
        id: int | None = None,
    ):
        super().__init__(components_type=components_type, id=id)

        self.custom_id = custom_id
        self.disabled = disabled
        self.placeholder = placeholder
        self.min_values = min_values
        self.max_values = max_values
        self.required = required

    def to_dict(self) -> dict:
        base = {"type": self.TYPE, "custom_id": self.custom_id}
        # Modals reject the field, and messages replace components as a whole.
        if self.disabled:
            base["disabled"] = True
        if self.placeholder is not None:
            base["placeholder"] = self.placeholder
        if self.min_values is not None:
            base["min_values"] = self.min_values
        if self.max_values is not None:
            base["max_values"] = self.max_values
        if self.required is not None:
            base["required"] = self.required

        return self._with_id(base)

    @staticmethod
    def _common_arguments(payload: dict) -> dict[str, Any]:
        return {
            "custom_id": payload["custom_id"],
            "disabled": payload.get("disabled", False),
            "placeholder": payload.get("placeholder"),
            "min_values": payload.get("min_values"),
            "max_values": payload.get("max_values"),
            "required": payload.get("required"),
            "id": payload.get("id"),
        }

    def __eq__(self, other):
        if not isinstance(other, BaseSelection):
            return NotImplemented
        return self.custom_id == other.custom_id and super().__eq__(other)


class Selection(BaseSelection):
    """A select menu with options defined in the code.

    For the other arguments, see the attributes of :class:`BaseSelection`.

    Attributes
    ----------
    options : list[SelectOption]
        The options of the menu. Max. 25.
    """

    TYPE = 3

    def __init__(
        self,
        custom_id: str,
        options: list[dict | SelectOption],
        disabled: bool = False,
        placeholder: str = None,
        min_values: int = None,
        max_values: int = None,
        required: bool | None = None,
        id: int | None = None,
    ):
        super().__init__(
            components_type=discord.ComponentType.select,
            custom_id=custom_id,
            disabled=disabled,
            placeholder=placeholder,
            min_values=min_values,
            max_values=max_values,
            required=required,
            id=id,
        )
        self.options = _to_list(options)

    def to_dict(self) -> dict:
        base = super().to_dict()
        base["options"] = [
            option.to_dict() if isinstance(option, SelectOption) else option
            for option in self.options
        ]
        return base

    def __eq__(self, other):
        if not isinstance(other, Selection):
            return NotImplemented
        return super().__eq__(other) and self.options == other.options

    @classmethod
    def from_dict(cls, payload: dict):
        options = [SelectOption.from_dict(x) for x in payload.get("options", [])]
        return cls(options=options, **cls._common_arguments(payload))


class _EntitySelection(BaseSelection):
    """A select menu whose choices Discord provides."""

    # Values of ``SelectDefaultValue.type`` that the menu can preselect.
    _default_types: tuple[str, ...] = ()

    def __init__(
        self,
        custom_id: str,
        default: DefaultInput = None,
        disabled: bool = False,
        placeholder: str = None,
        min_values: int = None,
        max_values: int = None,
        required: bool | None = None,
        id: int | None = None,
    ):
        super().__init__(
            components_type=discord.ComponentType(self.TYPE),
            custom_id=custom_id,
            disabled=disabled,
            placeholder=placeholder,
            min_values=min_values,
            max_values=max_values,
            required=required,
            id=id,
        )
        self.default = default
        self._check_default_count()

    @property
    def default(self) -> list[SelectDefaultValue]:
        """The preselected values. All values supported by the argument can be assigned."""
        return self._default

    @default.setter
    def default(self, value: DefaultInput):
        if value is None:
            values = []
        elif isinstance(value, Iterable) and not isinstance(value, (str, Mapping)):
            values = list(value)
        else:
            values = [value]
        self._default = [self._to_default(x) for x in values]

    def _to_default(self, value: Any) -> SelectDefaultValue:
        name = type(self).__name__
        if isinstance(value, discord.SelectDefaultValue):
            value = SelectDefaultValue(value.id, value.type)

        if isinstance(value, SelectDefaultValue):
            if value.type in self._default_types:
                return value
        elif _is_id(value):
            if len(self._default_types) > 1:
                raise TypeError(
                    f"{name} cannot tell whether the ID {value} is a user or a role. "
                    "Pass SelectDefaultValue(id, 'user') or "
                    "SelectDefaultValue(id, 'role')."
                )
            return SelectDefaultValue(value, self._default_types[0])
        else:
            for default_type, classes in _DEFAULT_CLASSES.items():
                if default_type in self._default_types and isinstance(value, classes):
                    return SelectDefaultValue(value.id, default_type)
        raise TypeError(f"{name} does not accept {value!r} as a default.")

    def _check_default_count(self):
        count = len(self._default)
        if not count:
            return
        minimum = 1 if self.min_values is None else self.min_values
        maximum = 1 if self.max_values is None else self.max_values
        if not minimum <= count <= maximum:
            raise ValueError(
                f"{type(self).__name__} {self.custom_id!r} has {count} defaults, but "
                f"min_values and max_values allow {minimum} to {maximum}."
            )

    def to_dict(self) -> dict:
        base = super().to_dict()
        # The limits or the list may have changed since the menu was made.
        self._check_default_count()
        if self._default:
            base["default_values"] = [x.to_dict() for x in self._default]
        return base

    @classmethod
    def from_dict(cls, payload: dict):
        new = cls(**cls._common_arguments(payload))
        # Assigned afterwards: what Discord sent is not checked again.
        new._default = [
            SelectDefaultValue.from_dict(x) for x in payload.get("default_values", [])
        ]
        return new

    def __eq__(self, other):
        if not isinstance(other, _EntitySelection):
            return NotImplemented
        return super().__eq__(other) and self.default == other.default


# The objects that stand for each value of ``SelectDefaultValue.type``.
_DEFAULT_CLASSES: dict[str, tuple[type, ...]] = {
    "user": (discord.User, discord.Member, discord.ClientUser),
    "role": (discord.Role,),
    "channel": (
        discord.abc.GuildChannel,
        discord.Thread,
        discord.PartialMessageable,
        discord.app_commands.AppCommandChannel,
        discord.app_commands.AppCommandThread,
    ),
}


class UserSelection(_EntitySelection):
    """A select menu of users.

    For the other arguments, see the attributes of :class:`BaseSelection`.

    Parameters
    ----------
    default
        The preselected users: a :class:`discord.User`, :class:`discord.Member` or user
        ID, or a list of them. The number must be between ``min_values`` and
        ``max_values``.
    """

    TYPE = 5
    _default_types = ("user",)


class RoleSelection(_EntitySelection):
    """A select menu of roles.

    For the other arguments, see the attributes of :class:`BaseSelection`.

    Parameters
    ----------
    default
        The preselected roles: a :class:`discord.Role` or role ID, or a list of them.
        The number must be between ``min_values`` and ``max_values``.
    """

    TYPE = 6
    _default_types = ("role",)


class MentionableSelection(_EntitySelection):
    """A select menu of users and roles.

    For the other arguments, see the attributes of :class:`BaseSelection`.

    Parameters
    ----------
    default
        The preselected users and roles: a :class:`discord.User`,
        :class:`discord.Member`, :class:`discord.Role` or :class:`SelectDefaultValue`,
        or a list of them. An ID alone is not supported, as its type cannot be
        determined. The number must be between ``min_values`` and ``max_values``.
    """

    TYPE = 7
    _default_types = ("user", "role")


class ChannelSelection(_EntitySelection):
    """A select menu of channels.

    For the other arguments, see the attributes of :class:`BaseSelection`.

    Parameters
    ----------
    default
        The preselected channels: a channel of a server, a :class:`discord.Thread` or a
        channel ID, or a list of them. The number must be between ``min_values`` and
        ``max_values``.

    Attributes
    ----------
    channel_types : Optional[list[Union[discord.ChannelType, int]]]
        The types of channels that can be selected. If omitted, all types are allowed.
    """

    TYPE = 8
    _default_types = ("channel",)

    def __init__(
        self,
        custom_id: str,
        default: DefaultInput = None,
        disabled: bool = False,
        placeholder: str = None,
        min_values: int = None,
        max_values: int = None,
        channel_types: list[discord.ChannelType | int] | None = None,
        required: bool | None = None,
        id: int | None = None,
    ):
        super().__init__(
            custom_id=custom_id,
            default=default,
            disabled=disabled,
            placeholder=placeholder,
            min_values=min_values,
            max_values=max_values,
            required=required,
            id=id,
        )
        self.channel_types = None if channel_types is None else list(channel_types)

    def to_dict(self) -> dict:
        base = super().to_dict()
        if self.channel_types:
            base["channel_types"] = [getattr(x, "value", x) for x in self.channel_types]
        return base

    @classmethod
    def from_dict(cls, payload: dict):
        new = super().from_dict(payload)
        if "channel_types" in payload:
            new.channel_types = [
                get_enum(discord.ChannelType, x) for x in payload["channel_types"]
            ]
        return new


class MenuActionItem(_ComponentV2):
    """An item of an :class:`OverflowMenu`.

    When the item is clicked, a component interaction with the ``custom_id`` is sent,
    except for links.

    Parameters
    ----------
    label: str
        The label of the item, 1 to 80 characters.
    custom_id: str | None
        The ID sent with the interaction, 1 to 100 characters. Not available for links.
    style: MenuActionItemStyle | int | None
        The style of the item. Defaults to ``link`` if ``url`` is specified, otherwise
        ``default``.
    description: str | None
        The description displayed below the label, 1 to 100 characters.
    url: str | None
        The URL opened by a link item. Max. 512 characters.
    emoji: discord.PartialEmoji | discord.Emoji | str | dict | None
        A unicode emoji, ``<:name:id>``, or an emoji object.
    disabled: bool
        Whether the item is disabled.
    id: int | None
        The numeric identifier of the component.
    """

    TYPE = 26

    def __init__(
        self,
        label: str,
        custom_id: str | None = None,
        style: MenuActionItemStyle | int | None = None,
        description: str | None = None,
        url: str | None = None,
        emoji: discord.PartialEmoji | discord.Emoji | str | dict | None = None,
        disabled: bool = False,
        id: int | None = None,
    ):
        super().__init__(id)
        if style is None:
            style = (
                MenuActionItemStyle.default if url is None else MenuActionItemStyle.link
            )
        if emoji is not None and not isinstance(
            emoji, (str, dict, discord.PartialEmoji, discord.Emoji)
        ):
            raise TypeError(f"emoji cannot be {type(emoji).__name__}")
        self.label = _check_type("label", label, str)
        self.custom_id = _check_type("custom_id", custom_id, str, optional=True)
        self.style = get_enum(MenuActionItemStyle, _check_type("style", style, int))
        self.description = _check_type("description", description, str, optional=True)
        self.url = _check_type("url", url, str, optional=True)
        self.emoji = emoji
        self.disabled = disabled

    def to_dict(self) -> dict:
        emoji = self.emoji
        if isinstance(emoji, str):
            emoji = discord.PartialEmoji.from_str(emoji)
        elif isinstance(emoji, discord.Emoji):
            emoji = discord.PartialEmoji(
                name=emoji.name, id=emoji.id, animated=emoji.animated
            )
        if isinstance(emoji, discord.PartialEmoji):
            emoji = _without_none(**emoji.to_dict())

        # custom_id and url are both sent if both are set, so that the mistake is
        # reported instead of one of them being dropped.
        return {
            **self._base_payload(),
            "label": self.label,
            "style": int(self.style),
            **_without_none(
                custom_id=self.custom_id,
                description=self.description,
                url=self.url,
                emoji=emoji,
            ),
            "disabled": self.disabled,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "MenuActionItem":
        emoji = payload.get("emoji")
        if emoji is not None:
            emoji = discord.PartialEmoji.from_dict(emoji)
        return cls(
            payload["label"],
            custom_id=payload.get("custom_id"),
            style=payload.get("style", MenuActionItemStyle.default),
            description=payload.get("description"),
            url=payload.get("url"),
            emoji=emoji,
            disabled=payload.get("disabled", False),
            id=payload.get("id"),
        )


class OverflowMenuGroup(_ComparesByPayload):
    """A group of items of an :class:`OverflowMenu`.

    Parameters
    ----------
    components: list[MenuActionItem]
        1 to 8 items. A menu can contain up to 8 items across all groups.
    label: str | None
        The heading of the group, 1 to 80 characters.
    """

    CHILD_ATTRIBUTES = ("components",)

    def __init__(self, components: list[MenuActionItem], label: str | None = None):
        self.components = _check_list("components", components, Components)
        self.label = _check_type("label", label, str, optional=True)

    def __repr__(self) -> str:
        return f"<OverflowMenuGroup label={self.label!r}>"

    def to_dict(self) -> dict:
        return {
            **_without_none(label=self.label),
            "components": components_to_payload(self.components),
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "OverflowMenuGroup":
        return cls(
            from_payload(payload.get("components", [])),
            label=payload.get("label"),
        )


class OverflowMenu(_ComponentV2):
    """A button that opens a menu of actions.

    It is placed in an :class:`ActionRow` or used as the accessory of a
    :class:`Section`. At the top level of a message, it is placed in an
    :class:`ActionRow` automatically.

    Parameters
    ----------
    groups: list[OverflowMenuGroup]
        1 to 8 groups.
    id: int | None
        The numeric identifier of the component.
    """

    TYPE = 25
    AUTO_ROW = True
    CHILD_ATTRIBUTES = ("groups",)

    def __init__(self, groups: list[OverflowMenuGroup], id: int | None = None):
        super().__init__(id)
        self.groups = _check_list("groups", groups, OverflowMenuGroup)

    def to_dict(self) -> dict:
        return {
            **self._base_payload(),
            "groups": [group.to_dict() for group in self.groups],
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "OverflowMenu":
        return cls(
            [OverflowMenuGroup.from_dict(x) for x in payload.get("groups", [])],
            id=payload.get("id"),
        )
