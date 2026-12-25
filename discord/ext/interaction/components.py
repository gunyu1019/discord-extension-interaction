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

import copy
from abc import *
from collections.abc import Iterable, Mapping
from typing import Any
import discord

from .utils import get_enum

__all__ = [
    "Components",
    "UnknownComponent",
    "ActionRow",
    "Button",
    "BaseSelection",
    "Selection",
    "UserSelection",
    "RoleSelection",
    "MentionableSelection",
    "ChannelSelection",
    "TextInput",
    "SelectOption",
    "SelectDefaultValue",
]

# Component type number -> class that is built for it. Filled by ``Components``.
_COMPONENT_TYPES: dict[int, type["Components"]] = {}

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


def _to_list(values: Any) -> Any:
    # A list stays the same object. Anything else may only be iterable once, but is
    # read more than once.
    return values if values is None or isinstance(values, list) else list(values)


def _is_id(value: Any) -> bool:
    if isinstance(value, str):
        return value.isdigit()
    return isinstance(value, int) and not isinstance(value, bool)


class Components(metaclass=ABCMeta):
    """Base class of every component.

    A subclass that sets an integer ``TYPE`` in its own body is registered as the
    class that :func:`component_from_payload` builds for that type. A subclass that
    only inherits ``TYPE`` does not replace the registered class.

    Subclasses implement :meth:`to_dict`, returning the complete JSON including any
    children, and :meth:`from_dict`, the reverse. Containers use
    :func:`components_to_payload` and :func:`from_payload` for their children.

    Attributes
    ----------
    id : Optional[int]
        The identifier of the component within its message. Discord numbers the
        components that have none.
    """

    TYPE: int | None = None

    #: Whether a message puts this component into an :class:`ActionRow` of its
    #: own when it is passed without one.
    AUTO_ROW: bool = False

    id: int | None = None

    # The JSON the component was built from, if it was received. Only read.
    _received: dict[str, Any] | None = None

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        component_type = cls.__dict__.get("TYPE")
        if isinstance(component_type, int):
            _COMPONENT_TYPES[component_type] = cls

    def __init__(self, components_type: discord.ComponentType, id: int | None = None):
        self.type = components_type
        self.id = id

    def _with_id(self, data: dict) -> dict:
        if self.id is not None:
            data["id"] = self.id
        return data

    @abstractmethod
    def to_dict(self) -> dict:
        pass

    def to_all_dict(self) -> dict:
        """The complete JSON of the component; what is sent to Discord.

        Only :class:`ActionRow` overrides this, as its ``to_dict`` leaves the
        children unserialized.
        """
        return self.to_dict()

    @classmethod
    @abstractmethod
    def from_dict(cls, payload: dict) -> "Components":
        pass

    @classmethod
    def from_payload(cls, payload: dict) -> "Components":
        """Build the component, including its children, from its JSON.

        This is what :func:`component_from_payload` calls. Only :class:`ActionRow`
        overrides it, as its ``from_dict`` leaves the children unparsed.
        """
        return cls.from_dict(payload)

    def __eq__(self, other):
        if not isinstance(other, Components):
            return NotImplemented
        return self.type == other.type


class UnknownComponent(Components):
    """A component of a type that this package does not know.

    It takes the place of such a component in what was received, at any depth, and
    is sent back as it was received. Where it is put is not checked.

    Parameters
    ----------
    data : dict
        The complete JSON of the component. It is copied.

    Attributes
    ----------
    data : dict
        The JSON that is sent, including everything nested in the component.
    type : discord.ComponentType
        The type. ``type.value`` is the number that Discord sent.
    """

    def __init__(self, data: dict[str, Any]):
        super().__init__(
            components_type=discord.enums.try_enum(
                discord.ComponentType, data.get("type")
            ),
            id=data.get("id"),
        )
        self.data: dict[str, Any] = copy.deepcopy(data)

    def __repr__(self) -> str:
        return f"<UnknownComponent data={self.data!r}>"

    @property
    def custom_id(self) -> str | None:
        """The ``custom_id`` of the component, if it has one."""
        return self.data.get("custom_id")

    def to_dict(self) -> dict:
        return copy.deepcopy(self.data)

    @classmethod
    def from_dict(cls, payload: dict) -> "UnknownComponent":
        return cls(payload)

    def __eq__(self, other):
        if not isinstance(other, UnknownComponent):
            return NotImplemented
        return self.data == other.data


class SelectOption:
    """Represents a select menu’s option.

    Attributes
    ----------
    label : str
        The label of option. This is visible to the user; max 100 characters.
    value : str
        The value of option. This is not visible to the user; max 100 characters.
    description : Optional[str]
        Additional description of the option; max 100 characters
    emoji : Optional[Union[str, discord.PartialEmoji, discord.Emoji, dict]]
        The emoji of the option, if available. A string is a unicode emoji or
        ``<:name:id>``. A dict has the keys ``id``, ``name`` and ``animated``.
    default : Optional[bool]
        Will show this option as selected by default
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
        The ID, or an object that has one.
    type : str
        ``"user"``, ``"role"`` or ``"channel"``, or the matching
        :class:`discord.SelectDefaultValueType`.

    Raises
    ------
    TypeError
        ``id`` is not an ID.
    ValueError
        ``type`` is none of the three.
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


class ActionRow(Components):
    """Represents an Action Row.

    An Action Row is a non-interactive container component for other types of components.
    This can contain up to five other Components.
    And, It cannot contain an Action Row.

    Attributes
    ----------
    components : list[Components]
        Contains up to five Components.
    """

    TYPE = 1

    def __init__(self, components: list[Components] = None, id: int | None = None):
        super().__init__(components_type=discord.ComponentType.action_row, id=id)

        self.components: list = _to_list(components)

    def to_dict(self) -> dict:
        return self._with_id({"type": 1, "components": self.components})

    def to_all_dict(self) -> dict:
        return self._with_id(
            {"type": 1, "components": components_to_payload(self.components)}
        )

    @classmethod
    def from_dict(cls, payload: dict):
        components = payload.get("components")
        return cls(components=components, id=payload.get("id"))

    @classmethod
    def from_payload(cls, payload: dict):
        components = from_payload(payload.get("components"))
        return cls(components=components, id=payload.get("id"))

    def __eq__(self, other):
        if not isinstance(other, ActionRow):
            return NotImplemented
        return self.components == other.components and super().__eq__(other)


class Button(Components):
    """Represents a Button.

    Attributes
    ----------
    style : Union[:class:`discord.ButtonStyle`, int]
        The style of the button. It may be left out with ``sku_id``, which makes a
        premium button.
    label : Optional[str]
        The label of the button.
    emoji : Optional[Union[str, discord.PartialEmoji, discord.Emoji, dict]]
        The emoji of the button, if available. A string is a unicode emoji or
        ``<:name:id>``. A dict has the keys ``id``, ``name`` and ``animated``.
    custom_id: Optional[str]
        The custom_id of button. This is not visible to the user; max 100 characters.
    url: Optional[str]
        The URl of button for link-style(5).
    disabled: Optional[bool]
        Whether the button is disabled. This default is ``false``
    sku_id: Optional[int]
        The SKU that a premium button(6) offers. An object with an ``id`` is
        accepted. A premium button has no label, emoji, custom_id or url.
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
    """Base class of the select menus.

    Attributes
    ----------
    custom_id: str
        The custom_id of select menu. This is not visible to the user; max 100 characters.
    disabled: Optional[bool]
        Whether the select menu is disabled. This default is ``false``. Only
        messages may disable a select menu.
    placeholder : Optional[str]
        The placeholder of the select menu.
    min_values : Optional[int]
        Minimum number of items that can be chosen (defaults to 1); min 0, max 25
    max_values: Optional[int]
        Maximum number of items that can be chosen (defaults to 1); max 25
    required: Optional[bool]
        Whether a choice must be made before a modal can be submitted (defaults to
        ``true``). Only for modals; leave it out in messages.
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
    """Represents a Select Menu of options that you define.

    The other attributes are those of :class:`BaseSelection`.

    Attributes
    ----------
    options : list[:class:`.SelectOption`]
        The options of the select menu.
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
        """The preselected values. Objects and IDs may be assigned."""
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

    The other attributes are those of :class:`BaseSelection`.

    Attributes
    ----------
    default : list[:class:`SelectDefaultValue`]
        The preselected users. Takes a :class:`discord.User`,
        :class:`discord.Member` or user ID, or a list of them. Their number has to
        be between ``min_values`` and ``max_values``.
    """

    TYPE = 5
    _default_types = ("user",)


class RoleSelection(_EntitySelection):
    """A select menu of roles.

    The other attributes are those of :class:`BaseSelection`.

    Attributes
    ----------
    default : list[:class:`SelectDefaultValue`]
        The preselected roles. Takes a :class:`discord.Role` or role ID, or a list
        of them. Their number has to be between ``min_values`` and ``max_values``.
    """

    TYPE = 6
    _default_types = ("role",)


class MentionableSelection(_EntitySelection):
    """A select menu of users and roles.

    The other attributes are those of :class:`BaseSelection`.

    Attributes
    ----------
    default : list[:class:`SelectDefaultValue`]
        The preselected users and roles. Takes a :class:`discord.User`,
        :class:`discord.Member`, :class:`discord.Role` or
        :class:`SelectDefaultValue`, or a list of them. A bare ID is not accepted,
        as it does not say what it belongs to. Their number has to be between
        ``min_values`` and ``max_values``.
    """

    TYPE = 7
    _default_types = ("user", "role")


class ChannelSelection(_EntitySelection):
    """A select menu of channels.

    The other attributes are those of :class:`BaseSelection`.

    Attributes
    ----------
    default : list[:class:`SelectDefaultValue`]
        The preselected channels. Takes a channel of a server, a
        :class:`discord.Thread` or a channel ID, or a list of them. Their number has
        to be between ``min_values`` and ``max_values``.
    channel_types : Optional[list[Union[:class:`discord.ChannelType`, int]]]
        The kinds of channel that can be chosen. Every kind if left out.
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


class TextInput(Components):
    """Represents a TextInput.

    Notes
    -----
    Text inputs are an interactive component that render on modals.

    Attributes
    ----------
    custom_id: str
        The custom_id of text input. This is not visible to the user; max 100 characters.
    style : Union[:class:`discord.TextStyle`, int]
        The style of the text input.
    label: Optional[str]
        The label of text input. This is visible to the user; max 45 characters.
        Leave it out inside a ``Label``, which has a label of its own.
    placeholder : Optional[str]
        The placeholder of the text input.
    min_length : Optional[int]
        Minimum input length for a text input; min 0, max 4000
    max_length: Optional[int]
        Maximum input length for a text input; min 1, max 4000
    required: Optional[bool]
        Whether this input text is required to be filled (defaults to ``true``)
    value: Optional[str]
        Pre-filled value for this component; max 4000 characters
    """

    TYPE = 4

    def __init__(
        self,
        custom_id: str,
        style: int | discord.TextStyle,
        label: str | None = None,
        min_length: int | None = None,
        max_length: int | None = None,
        required: bool = True,
        value: str | None = None,
        placeholder: str | None = None,
        id: int | None = None,
    ):
        super().__init__(components_type=discord.ComponentType.text_input, id=id)

        self.custom_id = custom_id
        self.style = style
        self.label = label
        self.placeholder = placeholder
        self.min_length = min_length
        self.max_length = max_length
        self.required = required
        self.value = value

    def __eq__(self, other):
        if not isinstance(other, TextInput):
            return NotImplemented
        return self.custom_id == other.custom_id and super().__eq__(other)

    def to_dict(self) -> dict:
        base = {
            "type": 4,
            "custom_id": self.custom_id,
            # A submitted input has no style; discord.TextStyle is not JSON.
            "style": None if self.style is None else int(self.style),
            "required": self.required,
        }
        if self.label is not None:
            base["label"] = self.label
        if self.placeholder is not None:
            base["placeholder"] = self.placeholder
        if self.min_length is not None:
            base["min_length"] = self.min_length
        if self.max_length is not None:
            base["max_length"] = self.max_length
        if self.value is not None:
            base["value"] = self.value

        return self._with_id(base)

    @classmethod
    def from_dict(cls, payload: dict):
        custom_id = payload["custom_id"]
        style = payload.get("style")
        label = payload.get("label")
        placeholder = payload.get("placeholder")
        min_length = payload.get("min_length")
        max_length = payload.get("max_length")
        required = payload.get("required", True)
        value = payload.get("value")
        return cls(
            custom_id=custom_id,
            style=style,
            label=label,
            placeholder=placeholder,
            min_length=min_length,
            max_length=max_length,
            required=required,
            value=value,
            id=payload.get("id"),
        )


def component_from_payload(data: dict[str, Any]) -> Components:
    """Build one received component from its JSON.

    A type that is not known becomes an :class:`UnknownComponent`. ``data`` is kept to
    tell later whether the component was changed, and must not be modified.
    """
    component_type = _COMPONENT_TYPES.get(data.get("type"), UnknownComponent)
    component = component_type.from_payload(data)
    component._received = data
    return component


def from_payload(payload: Iterable[dict[str, Any]]) -> list[Components]:
    """Build received components from their JSON. See :func:`component_from_payload`."""
    return [component_from_payload(x) for x in payload]


def component_to_payload(component: Components) -> dict[str, Any]:
    """Serialize one component, including its children."""
    if isinstance(component, Components):
        return component.to_all_dict()
    return component.to_dict()


def components_to_payload(components: Iterable[Components]) -> list[dict[str, Any]]:
    """Serialize components as they are. Containers call this for their children."""
    return [component_to_payload(x) for x in components]


def wrap_components(components: Iterable[Components]) -> list[Components]:
    """The top-level components of a message as Discord takes them.

    Every button and select menu that is not in an :class:`ActionRow` gets a row
    of its own; neighbours are not put into one row, so pass an ``ActionRow`` for
    buttons that belong side by side. Only the given level is wrapped, not the
    children of containers. The list and its objects are not changed.

    Messages only: a modal holds its inputs in other containers.
    """
    return [ActionRow([x]) if getattr(x, "AUTO_ROW", False) else x for x in components]


def message_components_to_payload(
    components: Iterable[Components],
) -> list[dict[str, Any]]:
    """Serialize the components of a message. Everything that sends a message calls this."""
    return components_to_payload(wrap_components(components))


def __getattr__(name: str):
    # These moved to _component_events, which imports this module.
    if name in ("DetectComponent", "detect_component"):
        from . import _component_events

        return getattr(_component_events, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
