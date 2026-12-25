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

from collections import Counter

from ._localization import _is_name_character
from .enums import ApplicationCommandType
from .errors import CommandLimitError

__all__ = []

# Commands of one scope that Discord allows, per type.
MAX_COMMANDS = {
    ApplicationCommandType.CHAT_INPUT: 100,
    ApplicationCommandType.USER: 15,
    ApplicationCommandType.MESSAGE: 15,
    ApplicationCommandType.PRIMARY_ENTRY_POINT: 1,
}

_MAX_CHARACTERS = 8000


def check_command(data: dict) -> None:
    """Check the JSON that registers a command against the limits of Discord.

    Raises
    ------
    CommandLimitError
        Discord would refuse the command.
    """
    command = f"Command {data['name']!r}"
    chat_input = data.get("type", 1) == ApplicationCommandType.CHAT_INPUT
    _check_length(command, "name", data["name"], 32)
    if chat_input:
        _check_characters(command, "name", data["name"])
    # User and message commands have no description.
    if chat_input or data.get("description"):
        _check_length(command, "description", data.get("description"), 100)
    _check_options(command, "", data.get("options") or [])

    total = _count_characters(data)
    if total > _MAX_CHARACTERS:
        raise CommandLimitError(
            f"{command}: names, descriptions and values may have {_MAX_CHARACTERS} "
            f"characters together, not {total}."
        )


def check_command_count(
    command_type: ApplicationCommandType, count: int, name: str, guild_id: int | None
) -> None:
    """Raise if a scope cannot have ``count`` commands of a type.

    ``name`` is the command that does not fit any more.
    """
    limit = MAX_COMMANDS.get(command_type)
    if limit is not None and count > limit:
        scope = "global scope" if guild_id is None else f"guild {guild_id}"
        raise CommandLimitError(
            f"Command {name!r}: the {scope} may have {limit} commands of type "
            f"{command_type.name}, not {count}."
        )


def check_command_counts(payloads: list[dict], guild_id: int | None) -> None:
    """:func:`check_command_count` for all commands of a scope."""
    counts = Counter()
    for data in payloads:
        command_type = data.get("type", 1)
        counts[command_type] += 1
        if command_type in MAX_COMMANDS:
            check_command_count(
                ApplicationCommandType(command_type),
                counts[command_type],
                data["name"],
                guild_id,
            )


def _check_length(command: str, field: str, text, limit: int, minimum: int = 1):
    length = len(text) if isinstance(text, str) else 0
    if not minimum <= length <= limit:
        raise CommandLimitError(
            f"{command}: {field} must have {minimum} to {limit} characters, "
            f"not {length}: {text!r}"
        )


def _check_characters(command: str, field: str, name: str) -> None:
    for character in name:
        if character != "'" and not _is_name_character(character):
            raise CommandLimitError(
                f"{command}: {field} may only have letters, numbers, '-', '_' and "
                f"apostrophes, not {character!r}: {name!r}"
            )
    if name != name.lower():
        raise CommandLimitError(f"{command}: {field} must be in lowercase: {name!r}")


def _check_size(command: str, field: str, values: list) -> None:
    if len(values) > 25:
        raise CommandLimitError(
            f"{command}: {field} may have 25 entries, not {len(values)}."
        )


def _check_options(command: str, path: str, options: list[dict]) -> None:
    _check_size(command, f"{path}options", options)
    for option in options:
        name = option["name"]
        field = f"{path}options[{name!r}]"
        _check_length(command, f"{field}.name", name, 32)
        _check_characters(command, f"{field}.name", name)
        _check_length(command, f"{field}.description", option.get("description"), 100)

        choices = option.get("choices") or []
        _check_size(command, f"{field}.choices", choices)
        for index, choice in enumerate(choices):
            where = f"{field}.choices[{index}]"
            _check_length(command, f"{where}.name", choice["name"], 100)
            if isinstance(choice["value"], str):
                _check_length(command, f"{where}.value", choice["value"], 100, 0)

        _check_options(command, f"{field}.", option.get("options") or [])
    _check_translated_names(command, path, options)


def _check_translated_names(command: str, path: str, options: list[dict]) -> None:
    """A translated option name must differ from the names of the other options."""
    names = {option["name"] for option in options}
    used = set()
    for option in options:
        for locale, text in (option.get("name_localizations") or {}).items():
            if (locale, text) in used or (text != option["name"] and text in names):
                raise CommandLimitError(
                    f"{command}: {path}options[{option['name']!r}].name_localizations"
                    f"[{locale!r}] is the name of another option: {text!r}"
                )
            used.add((locale, text))


def _count_characters(data: dict) -> int:
    """The characters that count towards the limit of one command.

    Of a translated field only the longest text counts.
    """
    total = 0
    for field in ("name", "description", "value"):
        texts = [data.get(field), *(data.get(f"{field}_localizations") or {}).values()]
        total += max((len(x) for x in texts if isinstance(x, str)), default=0)
    for key in ("options", "choices"):
        total += sum(_count_characters(x) for x in data.get(key) or ())
    return total
