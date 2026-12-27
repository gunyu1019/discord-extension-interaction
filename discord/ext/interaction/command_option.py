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

# The options of a slash command. For Discord, subcommands and their groups are options
# too, of the types 1 and 2.

import copy
import dataclasses
import inspect
import types
import typing
from collections.abc import Callable, Iterable, Mapping

import discord

from ._localization import (
    _add_localizations,
    _check_choice_name,
    _check_description,
    _check_name,
    _convert_localizations,
    _same_localizations,
    _same_translations,
)
from .errors import InvalidArgument
from .utils import get_enum

__all__ = [
    "Mentionable",
    "CommandOptionChoice",
    "CommandOption",
    "ApplicationSubcommand",
    "ApplicationSubcommandGroup",
    "option",
]


DEFAULT_DESCRIPTION = "No description."


# OptionType
class Mentionable:
    """The type hint of an option in which users and roles can be selected.

    The function receives a :class:`discord.Member`, a :class:`discord.User` or a
    :class:`discord.Role`. The class is used only as a type hint.
    """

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
    if str == option_type:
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


# Option
class CommandOptionChoice:
    """A choice of an option.

    Attributes
    ----------
    name: str
        The name displayed to the user. Max. 100 characters.
    value: Union[str, int, float]
        The value passed to the function. Not displayed to the user. Max. 100
        characters.
    name_localizations: Optional[dict[str, str]]
        The translations of the name of the choice. The keys are :class:`discord.Locale`
        objects or strings such as ``"ko"``.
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
    """An option of a slash command.

    An option is assigned to a parameter of the function. It is specified with
    :func:`option`, in the ``options`` argument of the command, or in the type hint as
    ``typing.Annotated[int, CommandOption(...)]``. The arguments are the same as in
    :func:`option`. Omitted arguments are taken from the parameter: ``name`` from its
    name, ``option_type`` from its type hint.

    An option specified with one of the first two methods can be combined with an option
    in the type hint. If an argument is specified in both, the values must be identical.
    Otherwise a :exc:`TypeError` is raised.

    Attributes
    ----------
    description: str
        The description of the option. Max. 100 characters.
    choices: list[CommandOptionChoice]
        The choices of the option. Max. 25. Cannot be used together with
        ``autocomplete``.
    min_value: Optional[Union[float, int]]
        The minimum value of an ``integer`` or ``number`` option.
    max_value: Optional[Union[float, int]]
        The maximum value of an ``integer`` or ``number`` option.
    min_length: Optional[int]
        The minimum length of a ``string`` option, from 0 to 6000.
    max_length: Optional[int]
        The maximum length of a ``string`` option, from 1 to 6000.
    required: bool
        Whether the option is required. Defaults to ``False``. If the parameter has
        neither a default value nor an ``Optional`` type hint, the option is always
        required.
    autocomplete: bool
        Whether the option uses autocomplete. Defaults to ``False``.
    file_types: Optional[list[str]]
        The file types allowed for an ``attachment`` option. Max. 10. Each is ``image``,
        ``video``, ``audio`` or an extension such as ``.pdf``. Uppercase letters are
        converted to lowercase.
    name_localizations: Optional[dict[str, str]]
        The translations of the name of the option. The keys are :class:`discord.Locale`
        objects or strings such as ``"ko"``.
    description_localizations: Optional[dict[str, str]]
        The translations of the description of the option.
    parameter_name: Optional[str]
        The parameter to which the value is passed. Set when the command is added to a
        client.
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
        """The name of the option.

        If no name was specified, this is the name of the parameter.
        """
        name = self._name or self.parameter_name
        if name is None:
            raise ValueError("The name of the option must be defined.")
        return name

    @name.setter
    def name(self, value):
        self._name = value

    @property
    def type(self) -> type:
        """The type of the option, such as :class:`str` or :class:`discord.User`."""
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
        """The types of channels that can be selected.

        ``None`` if all types are allowed or if the option is not a channel option.
        """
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
    """A subcommand registered on Discord, contained in the options of a
    :class:`SlashCommand`.

    Attributes
    ----------
    name: str
        The name of the subcommand.
    description: str
        The description of the subcommand.
    options: list[CommandOption]
        The options of the subcommand.
    name_localizations: Optional[dict[str, str]]
        The translations of the name.
    description_localizations: Optional[dict[str, str]]
        The translations of the description.
    """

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
    """A group of subcommands registered on Discord, contained in the options of a
    :class:`SlashCommand`.

    Attributes
    ----------
    name: str
        The name of the group.
    description: str
        The description of the group.
    options: list[ApplicationSubcommand]
        The subcommands of the group.
    name_localizations: Optional[dict[str, str]]
        The translations of the name.
    description_localizations: Optional[dict[str, str]]
        The translations of the description.
    """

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

    An option is assigned to the parameter with the same name. The remaining options are
    assigned to the remaining parameters in the order of definition. For parameters
    without an option, an option is created from the name and the type hint.

    For the combination with a ``CommandOption`` in the type hint of the parameter, see
    :class:`CommandOption`.

    Parameters
    ----------
    name: Optional[str]
        The name of the option. Max. 32 characters, lowercase and without spaces.
        Defaults to the name of the parameter.
    option_type: Optional[Any]
        The type of the option. Defaults to the type hint. Supported types:
        :class:`str`, :class:`int`, :class:`float`, :class:`bool`,
        :class:`discord.User`, :class:`discord.Member`, channel classes,
        :class:`discord.Thread`, :class:`discord.Role`, :class:`Mentionable` and
        :class:`discord.Attachment`.
    description: str
        The description of the option. Max. 100 characters.
    choices: Optional[list[CommandOptionChoice]]
        The choices of a ``str``, ``int`` or ``float`` option. Max. 25. Only these
        values can be selected. Cannot be used together with ``autocomplete``.
    channel_type: Optional[Union[discord.ChannelType, int]]
        The type of channel that can be selected.
    channel_types: Optional[list[Union[discord.ChannelType, int]]]
        The types of channels that can be selected. Cannot be used together with
        ``channel_type``. If both are omitted, the types are determined by the type
        hint. For example, :class:`discord.VoiceChannel` allows only voice channels.
    min_value: Optional[Union[float, int]]
        The minimum value of an ``int`` or ``float`` option.
    max_value: Optional[Union[float, int]]
        The maximum value of an ``int`` or ``float`` option.
    required: bool
        Whether the option is required even if the parameter has a default value or an
        ``Optional`` type hint. Otherwise an option is always required.
    autocomplete: bool
        Whether the option uses autocomplete. See :meth:`Command.autocomplete`.
    min_length: Optional[int]
        The minimum length of a ``str`` option, from 0 to 6000.
    max_length: Optional[int]
        The maximum length of a ``str`` option, from 1 to 6000.
    file_types: Optional[list[str]]
        The file types allowed for a :class:`discord.Attachment` option. Max. 10. Each
        is ``image``, ``video``, ``audio`` or an extension such as ``.pdf``.
    name_localizations: Mapping[Union[discord.Locale, str], str]
        The translations of the name, such as ``{"ko": "..."}``.
    description_localizations: Mapping[Union[discord.Locale, str], str]
        The translations of the description.

    Raises
    ------
    TypeError
        An argument is not supported for the type, or ``choices`` and ``autocomplete``
        are used together. If the type is determined by the type hint, the exception is
        raised when the command is added to a client.
    ValueError
        A length or a file type is invalid.
    InvalidArgument
        ``channel_type`` and ``channel_types`` are used together.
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
