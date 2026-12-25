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

import dataclasses
import dis
import functools
import inspect
import types
import unicodedata
from collections.abc import Callable, Mapping

import discord

__all__ = []


# The language Discord shows if a text is not translated to the first one.
_FALLBACKS = {"en-US": "en-GB", "en-GB": "en-US", "es-419": "es-ES"}


# Displayed texts
def _candidates(locale: str) -> tuple[str, ...]:
    """The languages Discord looks for, in this order, before the default text."""
    if locale in _FALLBACKS:
        return locale, _FALLBACKS[locale]
    return (locale,)


def _displayed_text(
    localizations: Mapping[str, str], locale: str, default: str | None
) -> str | None:
    for candidate in _candidates(locale):
        if candidate in localizations:
            return localizations[candidate]
    return default


def _same_localizations(
    first: Mapping[str, str] | None,
    second: Mapping[str, str] | None,
    default: str | None,
) -> bool:
    """Whether a user sees the same text in every language.

    ``default`` is the text without a translation. Discord documents that it ignores
    translations that are equal to it, but not whether it returns them. It sends
    ``null`` if there are none.
    """
    first, second = first or {}, second or {}
    return first == second or all(
        _displayed_text(first, x, default) == _displayed_text(second, x, default)
        for x in {*first, *second, *_FALLBACKS}
    )


def _same_translations(first, second) -> bool:
    """Compare the translations of two objects with the same name and description."""
    return _same_localizations(
        first.name_localizations, second.name_localizations, first.name
    ) and _same_localizations(
        first.description_localizations,
        second.description_localizations,
        first.description,
    )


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


# Rules for the texts
# The characters of the scripts Devanagari and Thai. They include combining characters,
# which are not letters.
_SCRIPT_RANGES = (
    (0x0900, 0x0950),
    (0x0955, 0x0963),
    (0x0966, 0x097F),
    (0x0E01, 0x0E3A),
    (0x0E40, 0x0E5B),
    (0xA8E0, 0xA8FF),
    (0x11B00, 0x11B09),
)


def _check_length(text: str, limit: int, what: str) -> None:
    if not isinstance(text, str):
        raise TypeError(f"{what} must be a str, not {text!r}.")
    if not 1 <= len(text) <= limit:
        raise ValueError(f"{what} must have 1 to {limit} characters: {text!r}")


def _is_name_character(character: str) -> bool:
    return (
        character in "-_\u02bc"
        or unicodedata.category(character)[0] in "LN"
        or any(first <= ord(character) <= last for first, last in _SCRIPT_RANGES)
    )


def _check_name(name: str) -> None:
    """Check the translated name of a slash command, subcommand, group or option."""
    _check_length(name, 32, "A translated name")
    for character in name:
        if not _is_name_character(character):
            raise ValueError(
                f"The translated name {name!r} contains {character!r}, but only "
                "letters, numbers, '-' and '_' are allowed."
            )
    if name != name.lower():
        raise ValueError(f"The translated name {name!r} must be in lowercase.")


def _check_free_name(name: str) -> None:
    """Check the translated name of a command that may have spaces and capitals."""
    _check_length(name, 32, "A translated name")


def _check_choice_name(name: str) -> None:
    _check_length(name, 100, "The translated name of a choice")


def _check_description(description: str) -> None:
    _check_length(description, 100, "A translated description")


# Empty functions
def _instructions(code: types.CodeType) -> list[tuple[str, object]]:
    # NOP only keeps the line number of a statement that does nothing.
    return [
        (x.opname, x.argval)
        for x in dis.get_instructions(code)
        if x.opname not in ("NOP", "CACHE")
    ]


@functools.lru_cache(maxsize=None)
def _empty_instructions() -> list[tuple[str, object]]:
    # Compiled by the running interpreter, so nothing here depends on its version.
    module = compile("async def empty(): pass", "<empty>", "exec")
    code = next(x for x in module.co_consts if isinstance(x, types.CodeType))
    return _instructions(code)


def _is_empty(func: Callable) -> bool | None:
    """Whether a coroutine function runs no code and returns ``None``.

    That is a body of ``pass``, ``...``, ``return``, ``return None`` or a docstring.
    A function that is wrapped by another one is not empty. ``None`` if it can not be
    known because there is no byte code, as with Cython and Nuitka.
    """
    if isinstance(func, functools.partial) or hasattr(func, "__wrapped__"):
        return False
    if inspect.ismethod(func):
        func = func.__func__
    if not isinstance(func, types.FunctionType):
        return None
    return _instructions(func.__code__) == _empty_instructions()


@dataclasses.dataclass(frozen=True)
class _Localization:
    """The function of a command for one language."""

    func: Callable
    # Whether the function of the command runs instead.
    call_original: bool
