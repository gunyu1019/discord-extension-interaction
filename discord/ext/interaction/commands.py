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
import dataclasses
import inspect
import types
import typing
from collections.abc import Callable, Iterable, Mapping

import discord

from .enums import (
    ApplicationCommandType,
    ApplicationContextType,
    ApplicationIntegrationType,
)
from .errors import InvalidArgument
from .localization import (
    _check_choice_name,
    _check_description,
    _check_free_name,
    _check_name,
    _same_localizations,
)
from .utils import get_enum

__all__ = [
    "CommandOption",
    "CommandOptionChoice",
    "ContextMenu",
    "UserCommand",
    "SlashCommand",
    "ApplicationSubcommandGroup",
    "ApplicationSubcommand",
    "ApplicationCommand",
    "ApplicationCommandType",
    "Mentionable",
    "option",
]

DEFAULT_DESCRIPTION = "No description."


# OptionType
class Mentionable:
    pass


# The channel types a channel class stands for. A class that is missing here, such as
# discord.abc.GuildChannel, does not restrict the channels.
_CHANNEL_TYPES: dict[type, tuple[discord.ChannelType, ...]] = {
    discord.TextChannel: (discord.ChannelType.text, discord.ChannelType.news),
    discord.VoiceChannel: (discord.ChannelType.voice,),
    discord.StageChannel: (discord.ChannelType.stage_voice,),
    discord.CategoryChannel: (discord.ChannelType.category,),
    discord.ForumChannel: (discord.ChannelType.forum, discord.ChannelType.media),
    discord.Thread: (
        discord.ChannelType.news_thread,
        discord.ChannelType.public_thread,
        discord.ChannelType.private_thread,
    ),
}


def _is_union(option_type) -> bool:
    return typing.get_origin(option_type) in (typing.Union, types.UnionType)


def _type_id(option_type) -> int | None:
    """The Discord option type number for a Python type, ``None`` if there is none."""
    if _is_union(option_type):
        type_ids = {_type_id(x) for x in typing.get_args(option_type)}
        if len(type_ids) == 1:
            return type_ids.pop() if type_ids <= {6, 7, 8, 9} else None
        # Users together with roles
        return 9 if type_ids <= {6, 8, 9} else None

    mro = getattr(option_type, "__mro__", ())
    if ApplicationSubcommand in mro:
        return 1
    elif ApplicationSubcommandGroup in mro:
        return 2
    elif str == option_type:
        return 3
    elif int == option_type:
        return 4
    elif bool == option_type:
        return 5
    elif discord.User in mro or discord.Member in mro:
        return 6
    elif discord.abc.GuildChannel in mro or discord.Thread in mro:
        return 7
    elif discord.Role in mro:
        return 8
    elif Mentionable in mro:
        return 9
    elif float == option_type:
        return 10
    elif discord.Attachment == option_type:
        return 11
    return None


def _implied_channel_types(option_type) -> list[int] | None:
    """The channel types a channel class or a union of them is limited to."""
    if _is_union(option_type):
        implied = [_implied_channel_types(x) for x in typing.get_args(option_type)]
        if None in implied:
            return None
        return list(dict.fromkeys(x for part in implied for x in part))
    for cls in getattr(option_type, "__mro__", ()):
        if cls in _CHANNEL_TYPES:
            return [x.value for x in _CHANNEL_TYPES[cls]]
    return None


@dataclasses.dataclass
class _TypeHint:
    """What a type hint says about an option."""

    type: typing.Any
    optional: bool = False
    # The values of a Literal
    values: tuple | None = None
    # Every CommandOption inside Annotated
    options: tuple["CommandOption", ...] = ()


def _literal_hint(values: Iterable, optional: bool = False, options=()) -> _TypeHint:
    values = tuple(dict.fromkeys((type(x), x) for x in values))
    value_types = {value_type for value_type, _ in values}
    if len(value_types) != 1 or not value_types <= {str, int, float}:
        raise TypeError("the values of a Literal must be all str, all int or all float")
    if len(values) > 25:
        raise TypeError("a Literal can have at most 25 values")
    return _TypeHint(value_types.pop(), optional, tuple(x for _, x in values), options)


def _parse_hint(annotation) -> _TypeHint:
    """Take ``Annotated``, ``Optional`` and ``Literal`` apart.

    A type that is not supported is returned unchanged. ``User | Member`` becomes
    ``User``, since Discord has one type for both.
    """
    origin = typing.get_origin(annotation)
    if origin is typing.Annotated:
        hint = _parse_hint(annotation.__origin__)
        options = [x for x in annotation.__metadata__ if isinstance(x, CommandOption)]
        return dataclasses.replace(hint, options=(*hint.options, *options))

    if origin is typing.Literal:
        values = typing.get_args(annotation)
        return _literal_hint((x for x in values if x is not None), None in values)

    if _is_union(annotation):
        args = typing.get_args(annotation)
        hints = [_parse_hint(x) for x in args if x is not type(None)]
        optional = type(None) in args or any(x.optional for x in hints)
        options = tuple(option for x in hints for option in x.options)
        if len(hints) == 1:
            return dataclasses.replace(hints[0], optional=optional)
        if all(x.values is not None for x in hints):
            return _literal_hint(
                (y for x in hints for y in x.values), optional, options
            )
        if any(x.values is not None for x in hints):
            raise TypeError("a Literal can only be combined with another Literal")
        members = tuple(x.type for x in hints)
        if set(members) == {discord.User, discord.Member}:
            return _TypeHint(discord.User, optional, options=options)
        return _TypeHint(typing.Union[members], optional, options=options)

    return _TypeHint(annotation)


def _convert_localizations(
    localizations: Mapping[discord.Locale | str, str] | None,
    check: Callable[[str], None],
) -> dict[str, str] | None:
    """Turn the keys into the strings Discord uses, such as ``"ko"``.

    ``check`` is called with each text and raises if Discord does not allow it.

    Raises
    ------
    ValueError
        A key is not a language of :class:`discord.Locale`, or a text is not allowed.
    """
    if localizations is None:
        return None
    known = {locale.value for locale in discord.Locale}
    result = {}
    for locale, text in localizations.items():
        key = locale.value if isinstance(locale, discord.Locale) else locale
        if key not in known:
            raise ValueError(f"{locale!r} is not a locale of Discord.")
        check(text)
        if key in result:
            raise ValueError(f"{key!r} has two translations.")
        result[key] = text
    return result


def _add_localizations(data: dict, source) -> None:
    """Add the translations of a command, subcommand or group to its JSON."""
    if source.name_localizations:
        data["name_localizations"] = source.name_localizations
    if source.description_localizations:
        data["description_localizations"] = source.description_localizations


def _same_translations(first, second) -> bool:
    """Compare the translations of two objects with the same name and description."""
    return _same_localizations(
        first.name_localizations, second.name_localizations, first.name
    ) and _same_localizations(
        first.description_localizations,
        second.description_localizations,
        first.description,
    )


# Option
class CommandOptionChoice:
    """Represents an application command option choice.

    Attributes
    ----------
    name: str
        The name of the choice. This is visible to the user; max 100 characters.
    value: Union[str, int, float]
        The value of the choice. This is not visible to the user; max 100 characters.
    name_localizations: Optional[dict[str, str]]
        The name of the choice in other languages. The keys can be given as
        :class:`discord.Locale` or as strings such as ``"ko"``.
    """

    def __init__(
        self,
        name: str,
        value: int | str | float,
        name_localizations: Mapping[discord.Locale | str, str] = None,
    ):
        self.name = name
        self.value = value
        self.name_localizations = _convert_localizations(
            name_localizations, _check_choice_name
        )

    @classmethod
    def from_payload(cls, data):
        new_cls = cls(name=data["name"], value=data["value"])
        # Discord may know languages which discord.py does not know yet.
        new_cls.name_localizations = data.get("name_localizations")
        return new_cls

    def to_dict(self) -> dict:
        data = {"name": self.name, "value": self.value}
        if self.name_localizations:
            data["name_localizations"] = self.name_localizations
        return data

    def __eq__(self, other):
        if not isinstance(other, CommandOptionChoice):
            return NotImplemented
        return (
            self.name == other.name
            and self.value == other.value
            and _same_localizations(
                self.name_localizations, other.name_localizations, self.name
            )
        )


# Attributes a CommandOption inside Annotated can set, with the value that means
# "not given" and the name of the argument.
_MERGED_ATTRIBUTES = {
    "_name": (None, "name"),
    "_type": (None, "option_type"),
    "description": (DEFAULT_DESCRIPTION, "description"),
    "choices": ([], "choices"),
    "_channel_type": (None, "channel_types"),
    "min_value": (None, "min_value"),
    "max_value": (None, "max_value"),
    "min_length": (None, "min_length"),
    "max_length": (None, "max_length"),
    "file_types": (None, "file_types"),
    "name_localizations": (None, "name_localizations"),
    "description_localizations": (None, "description_localizations"),
}


class CommandOption:
    """Represents an application command option.

    An option belongs to a parameter of the command's function. It is given with
    :func:`option`, in the ``options`` argument of the command, or in the type hint as
    ``typing.Annotated[int, CommandOption(...)]``. An argument that is left out is taken
    from the parameter: ``name`` from its name, ``option_type`` from its type hint.

    A parameter may have both an option of the first two kinds and one in its type hint.
    Their arguments are combined, and an argument given in both places must be the same,
    otherwise :exc:`TypeError` is raised.

    Attributes
    ----------
    description: str
        The description of the option; max 100 characters.
    choices: list[CommandOptionChoice]
        A list of choices for the command to choose from for this option; max 25.
        They cannot be used together with ``autocomplete``.
    min_value: Optional[Union[float, int]]
        For option type ``integer`` and ``number``, the minimum allowed value.
    max_value: Optional[Union[float, int]]
        For option type ``integer`` and ``number``, the maximum allowed value.
    min_length: Optional[int]
        For option type ``string``, the minimum allowed length; min 0, max 6000
    max_length: Optional[int]
        For option type ``string``, the maximum allowed length; min 1, max 6000
    required: bool
        Whether the option is required. (defaults to ``false``)
        An option whose parameter has neither a default value nor an ``Optional`` type
        hint is always required.
    autocomplete: bool
        Whether the option has autocomplete. (defaults to ``false``)
    file_types: Optional[list[str]]
        For option type ``attachment``, the files that can be chosen; max 10. Each is
        ``image``, ``video``, ``audio`` or an extension such as ``.pdf``. Upper case
        letters are converted to lower case.
    name_localizations: Optional[dict[str, str]]
        The name of the option in other languages. The keys can be given as
        :class:`discord.Locale` or as strings such as ``"ko"``.
    description_localizations: Optional[dict[str, str]]
        The description of the option in other languages.
    parameter_name: Optional[str]
        The parameter the value is passed to. Set when the command is added to a client.
    """

    def __init__(
        self,
        name: str = None,
        option_type: type = None,
        description: str = DEFAULT_DESCRIPTION,
        choices: list[CommandOptionChoice] = None,
        channel_type: discord.ChannelType | int = None,
        channel_types: list[discord.ChannelType | int] = None,
        min_value: float | int = None,
        max_value: float | int = None,
        required: bool = False,
        autocomplete: bool = False,
        min_length: int = None,
        max_length: int = None,
        file_types: list[str] = None,
        name_localizations: Mapping[discord.Locale | str, str] = None,
        description_localizations: Mapping[discord.Locale | str, str] = None,
    ):
        self._name = name
        self._type = None
        self.description = description
        self.choices = [] if choices is None else list(choices)
        self.required = required
        self.autocomplete = autocomplete

        # What is known about the parameter once the option is bound to one.
        self.parameter_name: str | None = None
        self._parameter_location: str | None = None
        self._has_default: bool = False
        self._explicitly_required: bool = required
        self._annotation = None
        self._evaluate_hint: Callable[[], _TypeHint] | None = None

        if channel_types is not None and channel_type is not None:
            raise InvalidArgument()
        if channel_type is not None:
            channel_types = [channel_type]
        # ``None`` stands for the types implied by the type of the option.
        self._channel_type: list[int] | None = None
        if channel_types is not None:
            self._channel_type = [getattr(x, "value", x) for x in channel_types]

        self.min_value: float | int | None = min_value
        self.max_value: float | int | None = max_value

        if min_length is not None and not 0 <= min_length <= 6000:
            raise ValueError("min_length must be between 0 and 6000.")
        if max_length is not None and not 1 <= max_length <= 6000:
            raise ValueError("max_length must be between 1 and 6000.")
        self.min_length: int | None = min_length
        self.max_length: int | None = max_length

        if file_types is not None:
            # As Discord stores them; another case would look like a change.
            file_types = [x.lower() for x in file_types]
            if len(file_types) > 10:
                raise ValueError("file_types can have at most 10 items.")
            for file_type in file_types:
                if file_type not in ("image", "video", "audio") and not (
                    file_type.startswith(".") and len(file_type) > 1
                ):
                    raise ValueError(
                        "file_types must be 'image', 'video', 'audio' or an extension "
                        f"such as '.pdf', not {file_type!r}."
                    )
        self.file_types: list[str] | None = file_types

        self.name_localizations = _convert_localizations(
            name_localizations, _check_name
        )
        self.description_localizations = _convert_localizations(
            description_localizations, _check_description
        )

        if option_type is not None:
            self._apply_hint(_parse_hint(option_type))
        self._check_arguments()

    # An option can be inside Annotated, and typing hashes the members of a union.
    # Options with equal fields must not be mixed up there, so this uses the identity.
    __hash__ = object.__hash__

    def _describe(self) -> str:
        """The option and its parameter for an error message."""
        name = self._name or self.parameter_name
        text = f"option {name!r}"
        if self._parameter_location is not None:
            text += f" ({self._parameter_location})"
        return text

    # Type hints
    def _bind(
        self,
        parameter: inspect.Parameter,
        evaluate: Callable[[], _TypeHint],
        location: str,
    ) -> None:
        """Connect the option to a parameter of the command's function.

        ``evaluate`` returns the parsed type hint. If it raises :exc:`TypeError`, the
        hint is evaluated again when the type is needed: Discord sends the values, so
        the command runs without it, and only registering it at Discord does not.
        """
        self.parameter_name = parameter.name
        self._parameter_location = location
        self._has_default = parameter.default is not parameter.empty
        self._explicitly_required = self.required
        self.required = self.required or not self._has_default
        self._annotation = parameter.annotation
        if parameter.annotation is parameter.empty:
            self._check_arguments()
            return
        self._evaluate_hint = evaluate
        try:
            evaluate()
        except TypeError:
            return
        self._resolve_type()

    def _resolve_type(self) -> None:
        """Apply the type hint of the parameter if that has not been possible yet."""
        if self._evaluate_hint is None:
            return
        try:
            hint = self._evaluate_hint()
        except TypeError:
            if self._type is not None:
                return  # The type was given as an argument.
            raise
        # Nothing may be left half applied, since this is tried again after an error.
        resolved = copy.copy(self)
        resolved._evaluate_hint = None
        resolved._apply_hint(hint)
        resolved.required = resolved._explicitly_required or not (
            self._has_default or hint.optional
        )
        resolved._check_arguments()
        self.__dict__.update(resolved.__dict__)

    def _apply_hint(self, hint: _TypeHint) -> None:
        for annotated in hint.options:
            self._merge(annotated)
        if self._type is not None:
            return
        self._type = hint.type
        if hint.values is None:
            return
        if not self.choices:
            self.choices = [CommandOptionChoice(str(x), x) for x in hint.values]
        for choice in self.choices:
            if choice.value not in hint.values:
                raise TypeError(
                    f"The choice {choice.value!r} of {self._describe()} is not a value "
                    "of its Literal type hint."
                )

    def _merge(self, other: "CommandOption") -> None:
        """Take over what is given in ``other``, which comes from ``Annotated``."""
        for attribute, (unset, argument) in _MERGED_ATTRIBUTES.items():
            current, value = getattr(self, attribute), getattr(other, attribute)
            if value == unset or value == current:
                continue
            if current != unset:
                raise TypeError(
                    f"{argument} of {self._describe()} is given twice with different "
                    f"values: {current!r}, and {value!r} in Annotated."
                )
            setattr(self, attribute, value)
        self.autocomplete = self.autocomplete or other.autocomplete
        self._explicitly_required = self._explicitly_required or other.required

    def _check_arguments(self) -> None:
        """Raise if arguments cannot be used together or with the type."""
        if self.choices and self.autocomplete:
            raise TypeError(
                f"choices and autocomplete of {self._describe()} cannot be used together."
            )
        if self.min_length is not None and self.max_length is not None:
            if self.min_length > self.max_length:
                raise ValueError("min_length must not be greater than max_length.")

        if self._type is None:
            return  # Without a type hint the type is still unknown.
        type_id = _type_id(self._type)
        for given, type_ids, arguments, types_ in (
            (
                self.choices or self.autocomplete,
                (3, 4, 10),
                "choices and autocomplete",
                "str, int and float",
            ),
            (
                self.min_value is not None or self.max_value is not None,
                (4, 10),
                "min_value and max_value",
                "int and float",
            ),
            (
                self.min_length is not None or self.max_length is not None,
                (3,),
                "min_length and max_length",
                "str",
            ),
            (self._channel_type is not None, (7,), "channel_types", "channels"),
            (
                self.file_types is not None,
                (11,),
                "file_types",
                "discord.Attachment",
            ),
        ):
            if given and type_id not in type_ids:
                raise TypeError(
                    f"{arguments} of {self._describe()} can only be used with {types_}, "
                    f"not {self._type!r}."
                )

    def _receives_none(self) -> bool:
        """Whether the function gets ``None`` when the user leaves the option out."""
        return (
            self.parameter_name is not None
            and not self._has_default
            and not self.required
        )

    @classmethod
    def empty_option(cls):
        return cls(None, None)

    @property
    def name(self) -> str:
        """The name of the option"""
        name = self._name or self.parameter_name
        if name is None:
            raise ValueError("The name of the option must be defined.")
        return name

    @name.setter
    def name(self, value):
        self._name = value

    @property
    def type(self) -> type:
        """The type of the option"""
        option_type = self._annotation if self._type is None else self._type
        if option_type is None:
            raise ValueError("The type of the option must be defined.")
        return option_type

    @property
    def _allowed_channel_types(self) -> list[int] | None:
        if self._channel_type is not None:
            return self._channel_type
        return _implied_channel_types(self._type)

    @property
    def channel_type(self) -> list[discord.ChannelType] | None:
        """A list of channel types that are allowed for this option."""
        channel_types = self._allowed_channel_types
        if _type_id(self.type) != 7 or channel_types is None:
            return
        return [get_enum(discord.ChannelType, x) for x in channel_types]

    @property
    def _get_type_id(self) -> int:
        self._resolve_type()
        type_id = _type_id(self.type)
        if type_id is None:
            if self.type is inspect.Parameter.empty:
                problem = "has no type"
            else:
                problem = f"has type {self.type!r}"
            raise TypeError(
                f"option type invalid: {self._describe()} {problem}. "
                "Use str, int, bool, float, discord.User, discord.Member, "
                "a discord.abc.GuildChannel subclass, discord.Thread, discord.Role, "
                "Mentionable or discord.Attachment. The only unions allowed are with "
                "None, of channels, and of users and roles. "
                "(Subcommand and Subcommand Group, please use decorator)"
            )
        return type_id

    def to_dict(self) -> dict:
        type_id = self._get_type_id
        data = {
            "name": self.name,
            "description": self.description,
            "type": type_id,
            "required": self.required,
            "choices": [choice.to_dict() for choice in self.choices],
            "autocomplete": self.autocomplete,
        }
        for key, value in (
            ("min_value", self.min_value),
            ("max_value", self.max_value),
            ("min_length", self.min_length),
            ("max_length", self.max_length),
        ):
            if value is not None:
                data[key] = value
        for key, value in (
            ("channel_types", self._allowed_channel_types),
            ("file_types", self.file_types),
            ("name_localizations", self.name_localizations),
            ("description_localizations", self.description_localizations),
        ):
            if value:
                data[key] = value
        return data

    def _same_fields(self, other: "CommandOption") -> bool:
        """Compare everything that does not depend on the type."""
        return (
            self.name == other.name
            and self.description == other.description
            and self.choices == other.choices
            and self.required == other.required
            and self.autocomplete == other.autocomplete
            and self.min_value == other.min_value
            and self.max_value == other.max_value
            and self.min_length == other.min_length
            and self.max_length == other.max_length
            and set(self.file_types or ()) == set(other.file_types or ())
            and _same_translations(self, other)
        )

    def __eq__(self, other):
        if not isinstance(other, CommandOption):
            return NotImplemented
        if self is other:
            return True
        try:
            self._resolve_type()
            other._resolve_type()
        except TypeError:
            if not self._same_fields(other):
                return False
            raise
        # Discord only knows the type number: a fetched option has discord.User
        # or GuildChannel where the local one may have any class sharing it.
        return (
            self._same_fields(other)
            and (_type_id(self._type) or self._type)
            == (_type_id(other._type) or other._type)
            and set(self._allowed_channel_types or ())
            == set(other._allowed_channel_types or ())
        )

    @classmethod
    def from_payload(cls, data: dict):
        tp_v = data["type"]
        if tp_v == 1:
            return ApplicationSubcommand.from_payload(data)
        if tp_v == 2:
            return ApplicationSubcommandGroup.from_payload(data)

        new_cls = cls.empty_option()
        new_cls.name = data["name"]
        new_cls.description = data.get("description")
        # optional--default false
        new_cls.required = data.get("required") or False
        new_cls.autocomplete = data.get("autocomplete") or False

        new_cls._type = {
            3: str,
            4: int,
            5: bool,
            6: discord.User,
            7: discord.abc.GuildChannel,
            8: discord.Role,
            9: Mentionable,
            10: float,
            11: discord.Attachment,
        }.get(tp_v)
        new_cls._channel_type = data.get("channel_types")
        for key in (
            "min_value",
            "max_value",
            "min_length",
            "max_length",
            "file_types",
            "name_localizations",
            "description_localizations",
        ):
            setattr(new_cls, key, data.get(key))
        new_cls.choices = [
            CommandOptionChoice.from_payload(x) for x in data.get("choices") or []
        ]
        return new_cls


def _options_to_send(options: list) -> list:
    """The options in the order Discord requires: the required ones first."""
    for opt in options:
        if isinstance(opt, CommandOption):
            opt._resolve_type()
    return sorted(options, key=lambda opt: not getattr(opt, "required", True))


class ApplicationSubcommand:
    def __init__(
        self,
        name: str,
        description: str = DEFAULT_DESCRIPTION,
        options: list[CommandOption] | None = None,
        *,
        name_localizations: Mapping[discord.Locale | str, str] | None = None,
        description_localizations: Mapping[discord.Locale | str, str] | None = None,
    ):
        self.name = name
        self.description = description
        self.name_localizations = _convert_localizations(
            name_localizations, _check_name
        )
        self.description_localizations = _convert_localizations(
            description_localizations, _check_description
        )
        if options is None:
            options = []
        self.options = options

    @property
    def _get_type_id(self) -> int:
        return 1

    @classmethod
    def from_payload(cls, data: dict):
        new_cls = cls(name=data["name"], description=data["description"])
        new_cls.name_localizations = data.get("name_localizations")
        new_cls.description_localizations = data.get("description_localizations")
        if "options" in data:
            new_cls.options = [CommandOption.from_payload(x) for x in data["options"]]
        return new_cls

    def to_dict(self) -> dict:
        data = {
            "name": self.name,
            "description": self.description,
            "type": self._get_type_id,
            "options": [opt.to_dict() for opt in _options_to_send(self.options)],
        }
        _add_localizations(data, self)
        return data

    def __eq__(self, other):
        if not isinstance(other, ApplicationSubcommand):
            return NotImplemented
        default_check = (
            self.name == other.name
            and self.description == other.description
            and _same_translations(self, other)
            and _options_to_send(self.options) == _options_to_send(other.options)
        )
        return default_check


class ApplicationSubcommandGroup:
    def __init__(
        self,
        name: str,
        options: list[ApplicationSubcommand],
        description: str = DEFAULT_DESCRIPTION,
        *,
        name_localizations: Mapping[discord.Locale | str, str] | None = None,
        description_localizations: Mapping[discord.Locale | str, str] | None = None,
    ):
        self.name = name
        self.description = description
        self.name_localizations = _convert_localizations(
            name_localizations, _check_name
        )
        self.description_localizations = _convert_localizations(
            description_localizations, _check_description
        )
        self.options = options

    @property
    def _get_type_id(self) -> int:
        return 2

    @classmethod
    def from_payload(cls, data: dict):
        new_cls = cls(
            name=data["name"],
            description=data["description"],
            options=[ApplicationSubcommand.from_payload(x) for x in data["options"]],
        )
        new_cls.name_localizations = data.get("name_localizations")
        new_cls.description_localizations = data.get("description_localizations")
        return new_cls

    def to_dict(self) -> dict:
        data = {
            "name": self.name,
            "description": self.description,
            "type": self._get_type_id,
            "options": [opt.to_dict() for opt in self.options],
        }
        _add_localizations(data, self)
        return data

    def __eq__(self, other):
        if not isinstance(other, ApplicationSubcommandGroup):
            return NotImplemented
        default_check = (
            self.name == other.name
            and self.description == other.description
            and _same_translations(self, other)
            and self.options == other.options
        )
        return default_check


def _convert_nsfw(value: bool | None) -> bool | None:
    if value is not None and not isinstance(value, bool):
        raise TypeError(f"nsfw must be a bool, not {value!r}")
    return value


def _convert_permissions(value: discord.Permissions | int | str | None) -> str | None:
    """The bit set of permissions as the string Discord uses."""
    if value is None:
        return None
    if isinstance(value, discord.Permissions):
        value = value.value
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise TypeError(
            "default_member_permissions must be discord.Permissions, int or str, "
            f"not {value!r}"
        )
    number = int(value)
    if number < 0:
        raise ValueError(f"default_member_permissions cannot be negative: {number}")
    return str(number)


def _convert_values(values, enum_type: type, field: str) -> list | None:
    if values is None:
        return None
    result = sorted({enum_type(x) for x in values})
    if not result:
        raise ValueError(
            f"{field} cannot be empty: the command could not be used anywhere."
        )
    return result


def _convert_contexts(values) -> list[ApplicationContextType] | None:
    return _convert_values(values, ApplicationContextType, "contexts")


def _convert_integration_types(values) -> list[ApplicationIntegrationType] | None:
    return _convert_values(values, ApplicationIntegrationType, "integration_types")


class ApplicationCommand:
    """Represents an application command.

    Attributes
    ----------
    id: int
        The id of application command
    name: str
        The name of application command
    description: str
        The description of application command
    version: int
        The version of application command
    type: ApplicationCommandType
        The type of application command
    application_id: ApplicationCommandType
        The application id of application command
    guild_id: Optional[int]
        The guild id of application command for private command
    default_member_permissions: Optional[str]
        The permissions a member needs to see the command, as a bit set. ``"0"``
        leaves it to administrators only. It can be given as
        :class:`discord.Permissions`, ``int`` or ``str``.
    nsfw: Optional[bool]
        Whether the command is age-restricted.
    contexts: Optional[list[ApplicationContextType]]
        Where the command can be used. Global commands only.
    integration_types: Optional[list[ApplicationIntegrationType]]
        The installations that have the command. Global commands only.
    name_localizations: Optional[dict[str, str]]
        The name in other languages. The keys can be given as
        :class:`discord.Locale` or as strings such as ``"ko"``.
    description_localizations: Optional[dict[str, str]]
        The description in other languages. User and message commands have none.

    For ``default_member_permissions``, ``nsfw``, ``contexts`` and
    ``integration_types``, ``None`` means not set: nothing is sent and Discord's default
    applies. :mod:`~discord.ext.interaction.permission` describes their effect.
    """

    # Whether the object was built from data of Discord, see __eq__().
    _received = False

    def __init__(
        self,
        name: str,
        description: str = None,
        guild_id: int | None = None,
        command_type: ApplicationCommandType = ApplicationCommandType.CHAT_INPUT,
        default_member_permissions: discord.Permissions | int | str | None = None,
        *,
        nsfw: bool | None = None,
        contexts: Iterable[ApplicationContextType | int] | None = None,
        integration_types: Iterable[ApplicationIntegrationType | int] | None = None,
        name_localizations: Mapping[discord.Locale | str, str] | None = None,
        description_localizations: Mapping[discord.Locale | str, str] | None = None,
    ):
        self.id: int = 0  # default: None
        self.name: str = name
        self.type: ApplicationCommandType = command_type
        self.application_id: int = 0  # default: None
        self.guild_id: int | None = guild_id
        self.description: str | None = description
        self.default_member_permissions: str | None = _convert_permissions(
            default_member_permissions
        )
        self.nsfw: bool | None = _convert_nsfw(nsfw)
        self.contexts: list[ApplicationContextType] | None = _convert_contexts(contexts)
        self.integration_types: list[ApplicationIntegrationType] | None = (
            _convert_integration_types(integration_types)
        )
        self.name_localizations: dict[str, str] | None = _convert_localizations(
            name_localizations,
            (
                _check_name
                if command_type == ApplicationCommandType.CHAT_INPUT
                else _check_free_name
            ),
        )
        self.description_localizations: dict[str, str] | None = _convert_localizations(
            description_localizations, _check_description
        )
        self.version: int = 1  # default: None

    @classmethod
    def from_payload(cls, data: dict):
        new_cls = cls(name=data["name"], guild_id=data.get("guild_id"))
        new_cls._received = True

        # Taken as Discord sends them, without the checks of the constructor.
        for key in (
            "id",
            "application_id",
            "version",
            "description",
            "default_member_permissions",
            "nsfw",
            "name_localizations",
            "description_localizations",
        ):
            value = data.get(key)
            setattr(new_cls, key, value)
        for key, enum_type in (
            ("contexts", ApplicationContextType),
            ("integration_types", ApplicationIntegrationType),
        ):
            values = data.get(key)
            if values is not None:
                values = [get_enum(enum_type, x) for x in values]
            setattr(new_cls, key, values)
        command_type = data["type"]
        new_cls.type = get_enum(ApplicationCommandType, command_type)
        return new_cls

    def to_register_dict(self) -> dict:
        data = {
            "name": self.name,
            "type": self.type.value,
        }
        if self.type not in (
            ApplicationCommandType.USER,
            ApplicationCommandType.MESSAGE,
        ):
            data["description"] = self.description
        if self.default_member_permissions is not None:
            data["default_member_permissions"] = self.default_member_permissions
        if self.nsfw is not None:
            data["nsfw"] = self.nsfw
        # Sent even if they name everything: without them, an edit would keep a limit
        # that was registered before.
        if self.contexts is not None:
            data["contexts"] = [int(x) for x in self.contexts]
        if self.integration_types is not None:
            data["integration_types"] = [int(x) for x in self.integration_types]
        _add_localizations(data, self)
        return data

    def to_guild_register_dict(self) -> dict:
        """The JSON that registers the command in a guild.

        A guild command has no ``contexts`` and ``integration_types``, so they are not
        sent. Those of a command received from Discord are dropped without a check.

        Raises
        ------
        TypeError
            ``integration_types`` is set, or ``contexts`` names a place outside of
            guilds. ``permission.guild_only()`` is allowed.
        """
        if not self._received:
            if self.integration_types is not None:
                raise TypeError(
                    f"Command {self.name!r} is a guild command, which cannot have "
                    "integration_types (permission.install)."
                )
            if any(x != ApplicationContextType.GUILD for x in self.contexts or ()):
                raise TypeError(
                    f"Command {self.name!r} is a guild command, which cannot be used "
                    "in direct messages (contexts, permission.context)."
                )
        data = self.to_register_dict()
        data.pop("contexts", None)
        data.pop("integration_types", None)
        return data

    @property
    def is_guild(self) -> bool:
        """Whether a private command(guild command)"""
        return self.guild_id is not None

    def __eq__(self, other):
        if not isinstance(other, ApplicationCommand):
            return NotImplemented
        # Discord sends an empty description for a command without one.
        return (
            self.name == other.name
            and self.type == other.type
            and (self.description or "") == (other.description or "")
            and self.default_member_permissions == other.default_member_permissions
            and bool(self.nsfw) == bool(other.nsfw)
            and _same_translations(self, other)
            and self._same_availability(other)
        )

    def _same_availability(self, other: "ApplicationCommand") -> bool:
        """Whether ``contexts`` and ``integration_types`` agree."""
        if self.guild_id is not None or other.guild_id is not None:
            return True  # Guild commands have neither.
        for key in ("contexts", "integration_types"):
            first, second = getattr(self, key), getattr(other, key)
            # Discord fills in a default for a field that the code does not set, and
            # an edit cannot reset it, so only what the code sets is compared.
            if self._received != other._received:
                if (second if self._received else first) is None:
                    continue
            if (None if first is None else set(first)) != (
                None if second is None else set(second)
            ):
                return False
        return True


class SlashCommand(ApplicationCommand):
    """Represents an application command for ``CHAT_INPUT`` type.

    Attributes
    ----------
    options: list[Union[CommandOption, ApplicationSubcommand, ApplicationSubcommandGroup]]
        A list of options for application command.
    """

    def __init__(
        self,
        options: list[
            CommandOption | ApplicationSubcommandGroup | ApplicationSubcommand
        ] = None,
        **kwargs,
    ):
        if options is None:
            options = []
        super().__init__(**kwargs)
        self.type = ApplicationCommandType.CHAT_INPUT
        self.options: list[
            CommandOption | ApplicationSubcommand | ApplicationSubcommandGroup
        ] = options

    def __eq__(self, other):
        if self is other:
            return True
        if not isinstance(other, SlashCommand):
            return NotImplemented
        return super().__eq__(other) and (
            _options_to_send(self.options) == _options_to_send(other.options)
        )

    @classmethod
    def from_payload(cls, data: dict):
        new_cls = super().from_payload(data)
        new_cls.options = [
            CommandOption.from_payload(opt) for opt in data.get("options", [])
        ]
        return new_cls

    def to_register_dict(self) -> dict:
        data = super().to_register_dict()
        data["options"] = [opt.to_dict() for opt in _options_to_send(self.options)]
        return data


class UserCommand(ApplicationCommand):
    """Represents an application command for ``User`` type.

    Discord does not allow a description for it.
    """

    def __init__(self, **kwargs):
        if "description" in kwargs or "description_localizations" in kwargs:
            raise TypeError("User and message commands have no description.")
        kwargs["command_type"] = ApplicationCommandType.USER
        super().__init__(**kwargs)


class ContextMenu(ApplicationCommand):
    """Represents an application command for ``Context Menu`` type.

    Discord does not allow a description for it.
    """

    def __init__(self, **kwargs):
        if "description" in kwargs or "description_localizations" in kwargs:
            raise TypeError("User and message commands have no description.")
        kwargs["command_type"] = ApplicationCommandType.MESSAGE
        super().__init__(**kwargs)


command_types = SlashCommand | UserCommand | ContextMenu


def from_payload(data: dict) -> command_types:
    if data["type"] == ApplicationCommandType.CHAT_INPUT:
        _result = SlashCommand.from_payload(data)
    elif data["type"] == ApplicationCommandType.USER:
        _result = UserCommand.from_payload(data)
    elif data["type"] == ApplicationCommandType.MESSAGE:
        _result = ContextMenu.from_payload(data)
    elif data["type"] == ApplicationCommandType.PRIMARY_ENTRY_POINT:
        from .activity import ActivityCommand  # It imports this module.

        _result = ActivityCommand.from_payload(data)
    else:
        _result = ApplicationCommand.from_payload(data)
    return _result


# For Decorator
def option(
    name: str = None,
    option_type: type = None,
    description: str = DEFAULT_DESCRIPTION,
    choices: list[CommandOptionChoice] = None,
    channel_type: discord.ChannelType | int = None,
    channel_types: list[discord.ChannelType | int] = None,
    min_value: float | int = None,
    max_value: float | int = None,
    required: bool = False,
    autocomplete: bool = False,
    min_length: int = None,
    max_length: int = None,
    file_types: list[str] = None,
    name_localizations: Mapping[discord.Locale | str, str] = None,
    description_localizations: Mapping[discord.Locale | str, str] = None,
):
    """A decorator that adds an option to a command.

    An option belongs to the parameter with the same name. The options that are left
    belong to the parameters that are left, in the order in which they are written.
    A parameter without an option gets one from its name and type hint.

    The parameters are those of :class:`CommandOption`, which also explains how an
    option is combined with a ``CommandOption`` in the type hint of the parameter.
    """
    options = CommandOption(
        name=name,
        option_type=option_type,
        description=description,
        choices=choices,
        channel_type=channel_type,
        channel_types=channel_types,
        min_value=min_value,
        max_value=max_value,
        required=required,
        autocomplete=autocomplete,
        min_length=min_length,
        max_length=max_length,
        file_types=file_types,
        name_localizations=name_localizations,
        description_localizations=description_localizations,
    )

    # Decorators run from the bottom up, so this one is written before the others.
    def decorator(func):
        if hasattr(func, "options"):
            getattr(func, "base_options", func.options).insert(0, options)
        else:
            func.__command_options__ = [
                options,
                *getattr(func, "__command_options__", []),
            ]
        return func

    return decorator
