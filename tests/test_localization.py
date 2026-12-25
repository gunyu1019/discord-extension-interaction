"""Localized commands (specification 5)."""

import json
import os
import pathlib
import subprocess
import sys
import warnings

import discord
import pytest
from discord.ext import commands as ext_commands

import discord.ext.interaction as interaction
from discord.ext.interaction import commands
from tests.fake_commands import install, payload
from tests.helpers import feed, make_interaction, make_user, record_http, run

ROOT = pathlib.Path(__file__).resolve().parent.parent
Locale = discord.Locale


def option(name, value, type=3):
    return {"type": type, "name": name, "value": value}


def sub(name, *options, type=1):
    return {"type": type, "name": name, "options": list(options)}


def invoke(client, locale, *options, name="ping", type=1, **data):
    """Run a command like a user with that language."""
    data = {"id": "1", "name": name, "type": type, "options": list(options), **data}
    kind = discord.InteractionType.application_command
    event = make_interaction(kind, data, locale=locale)
    run(client, feed(client, "INTERACTION_CREATE", event))


def add(client, command):
    client.add_interaction_command(command, sync_command=False)
    return command


def make_ping(calls):
    @interaction.command(description="This is ping")
    async def ping(ctx, place: str = "here", days: int = 1):
        calls.append(("original", place, days))

    return ping


# The examples of the specification
def test_the_function_is_chosen_by_the_language_of_the_user(client):
    answers = []

    @interaction.command(description="This is ping")
    async def ping(ctx):
        answers.append("Pong!")

    @ping.localization(Locale.korean, name="핑", description="핑 명령어입니다")
    async def ping_korean(ctx):
        answers.append("퐁!")

    @ping.localization(Locale.japanese, description="これはpingです")
    async def ピング(ctx):
        pass

    add(client, ping)
    for locale in ("ko", "ja", "fr", "xx"):
        invoke(client, locale)

    assert answers == ["퐁!", "Pong!", "Pong!", "Pong!"]
    data = ping.to_register_dict()
    assert data["name"] == "ping"
    assert data["name_localizations"] == {"ko": "핑", "ja": "ピング"}
    assert data["description_localizations"] == {
        "ko": "핑 명령어입니다",
        "ja": "これはpingです",
    }


def test_the_function_is_returned_and_can_serve_several_languages(client):
    calls = []
    ping = make_ping(calls)

    async def english(ctx):
        calls.append(ctx.locale)

    assert ping.localization("en-US", name="ping")(english) is english
    ping.localization("en-GB", name="ping-gb")(english)
    add(client, ping)
    invoke(client, "en-US")
    invoke(client, "en-GB")

    assert calls == [Locale.american_english, Locale.british_english]


# Empty bodies (5-3)
_BODIES = '''
import asyncio, functools, json, sys
sys.path.insert(0, sys.argv[1])
from tests import conftest
import discord.ext.interaction as interaction

def wrap(func):
    @functools.wraps(func)
    async def wrapper(*args, **kwargs):
        return await func(*args, **kwargs)
    return wrapper

def closure(value):
    async def in_closure(ctx, name=value): pass
    return in_closure

EMPTY, FILLED = {}, {}

async def a(ctx): pass
EMPTY["pass"] = a
async def a(ctx): ...
EMPTY["ellipsis"] = a
async def a(ctx): return
EMPTY["return"] = a
async def a(ctx): return None
EMPTY["return None"] = a
async def a(ctx):
    """Docstring"""
EMPTY["docstring"] = a
async def a(ctx):
    """Docstring"""
    pass
EMPTY["docstring, pass"] = a
async def a(ctx):
    """Docstring"""
    return None
EMPTY["docstring, return None"] = a
async def a(ctx):
    ...
    return
EMPTY["ellipsis, return"] = a
async def a(self, ctx, x: int = 1, *args, y, **kwargs) -> None:
    # A comment

    pass
EMPTY["parameters"] = a
EMPTY["closure"] = closure(1)

async def a(ctx): await ctx.send("a")
FILLED["send"] = a
async def a(ctx): return 1
FILLED["return 1"] = a
async def a(ctx): return False
FILLED["return False"] = a
async def a(ctx): return ctx
FILLED["return ctx"] = a
async def a(ctx): print
FILLED["name"] = a
async def a(ctx): x = None
FILLED["assignment"] = a
async def a(ctx):
    if ctx: pass
FILLED["if"] = a
async def a(ctx): raise ValueError
FILLED["raise"] = a
async def a(ctx):
    """Docstring"""
    ctx.done()
FILLED["docstring, call"] = a
async def a(ctx):
    while True: pass
FILLED["loop"] = a
FILLED["wrapped"] = wrap(EMPTY["pass"])
FILLED["partial"] = functools.partial(EMPTY["pass"])

@interaction.command()
async def ping(ctx): pass

result = {}
locales = ["ko", "ja", "fr", "de", "it", "nl", "pl", "ru", "sv-SE", "tr", "uk", "vi"]
for name, functions in ("empty", EMPTY), ("filled", FILLED):
    for locale, (body, func) in zip(locales, functions.items(), strict=False):
        command = interaction.Command(ping.func)
        command.localization(locale, name="x")(func)
        chosen = command._get_localized_callback(locale)
        result[name + ": " + body] = chosen == command.callback
    assert len(functions) <= len(locales)
print(json.dumps([sys.flags.optimize, result]))
'''


@pytest.mark.parametrize("flags", [[], ["-O"], ["-OO"]], ids=["normal", "O", "OO"])
def test_empty_bodies_call_the_original(tmp_path, flags):
    script = tmp_path / "bodies.py"
    script.write_text(_BODIES, encoding="utf-8")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("PYTHONOPTIMIZE", None)
    result = subprocess.run(
        [sys.executable, *flags, "-W", "ignore", str(script), str(ROOT)],
        cwd=tmp_path,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    optimize, calls_original = json.loads(result.stdout)

    assert optimize == len("".join(flags).strip("-"))
    assert len(calls_original) == 22
    for body, original in calls_original.items():
        assert original is body.startswith("empty"), body


def docstring_only():
    async def func(ctx):
        """この本文は空です"""

    return func


def with_other_parameters():
    async def func(whatever, unknown, *, more):
        pass

    return func


@pytest.mark.parametrize("make", [docstring_only, with_other_parameters])
def test_empty_body_gives_the_original_its_own_arguments(client, make):
    calls = []
    ping = make_ping(calls)
    ping.localization("ja", name="ピング")(make())
    add(client, ping)
    invoke(client, "ja", option("days", 3, 4), option("place", "x"))
    invoke(client, "ja")

    assert calls == [("original", "x", 3), ("original", "here", 1)]


@pytest.mark.parametrize("call_original", [True, False])
def test_call_original_is_stronger_than_the_body(client, call_original):
    calls = []
    ping = make_ping(calls)

    @ping.localization("fr", name="ping-fr", call_original=call_original)
    async def french(ctx):
        calls.append("french")

    @ping.localization("ko", name="핑", call_original=call_original)
    async def korean(ctx):
        pass

    add(client, ping)
    invoke(client, "fr")
    invoke(client, "ko")

    original = ("original", "here", 1)
    assert calls == ([original, original] if call_original else ["french"])


class Compiled:
    """Like a function compiled by Cython: callable, but without byte code."""

    __name__ = "compiled"

    def __init__(self, calls):
        self.calls = calls

    async def __call__(self, ctx):
        self.calls.append("compiled")


def test_function_without_byte_code_warns_and_needs_call_original(client):
    calls = []
    ping = make_ping(calls)
    with pytest.warns(RuntimeWarning, match="call_original=True") as record:
        ping.localization("ko")(Compiled(calls))
    assert record[0].filename == __file__
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        ping.localization("ja", call_original=True)(Compiled(calls))
        ping.localization("fr", call_original=False)(Compiled(calls))
    add(client, ping)
    for locale in ("ko", "ja", "fr"):
        invoke(client, locale)

    assert calls == ["compiled", ("original", "here", 1), "compiled"]


# Fallbacks (5-4)
@pytest.mark.parametrize(
    "registered, locale, expected",
    [
        (["en-GB"], "en-US", "en-GB"),
        (["en-US"], "en-GB", "en-US"),
        (["en-US", "en-GB"], "en-GB", "en-GB"),
        (["es-ES"], "es-419", "es-ES"),
        (["es-419", "es-ES"], "es-419", "es-419"),
        (["es-419"], "es-ES", "original"),
        (["zh-CN"], "zh-TW", "original"),
        (["en-GB"], "ko", "original"),
    ],
)
def test_fallback_languages(client, registered, locale, expected):
    calls = []

    @interaction.command()
    async def ping(ctx):
        calls.append("original")

    for key in registered:

        def make(key):
            async def func(ctx):
                calls.append(key)

            return func

        ping.localization(key, name="x")(make(key))
    add(client, ping)
    invoke(client, locale)

    assert calls == [expected]


def test_the_function_belongs_to_the_displayed_name(client):
    calls = []

    @interaction.command(name_localizations={"en-GB": "pong"})
    async def ping(ctx):
        calls.append("original")

    @ping.localization("en-US", name="ping")
    async def american(ctx):
        calls.append("american")

    @ping.localization("es-419", name="pin")
    async def latin(ctx):
        pass

    @ping.localization("es-ES", name="pin-es")
    async def spain(ctx):
        calls.append("spain")

    add(client, ping)
    for locale in ("en-GB", "en-US", "es-419", "es-ES"):
        invoke(client, locale)

    assert calls == ["original", "american", "original", "spain"]


# Parameters (5-5)
def test_parameters_are_found_by_name_and_can_be_left_out(client):
    calls = []

    @interaction.command()
    @interaction.option(name="city")
    @interaction.option(name="memo")
    async def ping(ctx, place: str, days: int = 1, memo: str | None = None):
        calls.append("original")

    @ping.localization("ko", name="날씨")
    async def korean(ctx, days, place):
        calls.append((place, days))

    @ping.localization("ja", name="天気")
    async def japanese(ctx, *, days=7):
        calls.append(days)

    @ping.localization("fr", name="meteo")
    async def french(ctx, **values):
        calls.append(values)

    add(client, ping)
    values = [option("city", "Seoul"), option("days", 3, 4), option("memo", "x")]
    for locale in ("ko", "ja", "fr"):
        invoke(client, locale, *values)
        invoke(client, locale, values[0])

    assert calls == [
        ("Seoul", 3),
        ("Seoul", 1),  # The default of the command's function
        3,
        7,
        {"place": "Seoul", "days": 3, "memo": "x"},
        {"place": "Seoul"},
    ]


def test_an_omitted_optional_option_is_none(client):
    calls = []

    @interaction.command()
    async def ping(ctx, memo: str | None):
        calls.append("original")

    @ping.localization("ko", name="핑")
    async def korean(ctx, memo):
        calls.append(memo)

    add(client, ping)
    invoke(client, "ko")

    assert calls == [None]


async def unknown_parameter(ctx, city):
    return 1


async def unknown_with_default(ctx, city="x"):
    return 1


async def positional_only(ctx, place, /):
    return 1


async def without_ctx():
    return 1


@pytest.mark.parametrize(
    "func, message",
    [
        (unknown_parameter, "'city'.*place, days"),
        (unknown_with_default, "'city'"),
        (positional_only, "positional-only"),
        (without_ctx, "must take ctx"),
    ],
)
@pytest.mark.parametrize("late", [False, True])
def test_parameters_are_checked_at_registration(client, func, message, late):
    ping = make_ping([])
    if late:
        add(client, ping)
        with pytest.raises(TypeError, match=message):
            ping.localization("ko", name="핑")(func)
        assert not ping.name_localizations
    else:
        ping.localization("ko", name="핑")(func)
        with pytest.raises(TypeError, match=message):
            add(client, ping)


def test_the_name_of_an_option_is_not_a_parameter(client):
    @interaction.command()
    @interaction.option(name="city")
    async def ping(ctx, place: str):
        pass

    ping.localization("ko", name="핑")(unknown_parameter)
    with pytest.raises(TypeError, match="'city'"):
        add(client, ping)


@pytest.mark.parametrize("func", [lambda ctx: None, make_ping([]), int, None])
def test_only_coroutine_functions(func):
    with pytest.raises(TypeError, match="coroutine function"):
        make_ping([]).localization("ko", name="핑")(func)


def test_checks_on_a_localized_function_are_refused(client):
    ping = make_ping([])
    with pytest.raises(TypeError, match="decorator of discord.py"):

        @ping.localization("ko", name="핑")
        @ext_commands.is_owner()
        async def korean(ctx):
            pass

    with pytest.raises(TypeError, match="top-level command"):

        @ping.localization("ko", name="핑")
        @interaction.permission.nsfw()
        async def korean2(ctx):
            pass

    @ext_commands.is_owner()
    @ping.localization("ko", name="핑")
    async def korean3(ctx):
        return 1

    with pytest.raises(TypeError, match="decorator of discord.py"):
        add(client, ping)


def test_errors_and_can_run_work_as_for_the_command(client):
    events = []
    ping = make_ping(events)

    @ping.localization("ko", name="핑")
    async def korean(ctx):
        raise LookupError

    @client.listener()
    async def on_interaction_command_error(ctx, error):
        events.append((type(error), ctx.function is ping))

    async def can_run(ctx):
        return allowed

    client.can_run = can_run
    add(client, ping)
    for allowed in (True, False):
        with pytest.raises((LookupError, ext_commands.CheckFailure)):
            invoke(client, "ko")

    assert events == [(LookupError, True), (ext_commands.CheckFailure, True)]


# Subcommands, groups and cogs
class Cog:
    def __init__(self, label, calls):
        self.label = label
        self.calls = calls

    @interaction.command()
    async def ping(self, ctx, place: str = "here"):
        self.calls.append((self.label, "original", place))

    @ping.localization("ko", name="핑")
    async def ping_korean(self, ctx, place):
        self.calls.append((self.label, "korean", place))

    @ping.localization("ja", name="ピング")
    async def ping_japanese(self, ctx):
        """空"""

    @interaction.command()
    async def top(self, ctx):
        pass

    @top.localization("ko", name="위")
    async def top_korean(self, ctx):
        pass

    @top.subcommand_group(description="Group")
    async def group(self, ctx):
        pass

    @group.localization("ko", description="그룹입니다")
    async def 그룹(self, ctx):
        pass

    @group.subcommand()
    async def leaf(self, ctx, count: int):
        self.calls.append((self.label, "leaf", count))

    @leaf.localization("ko", name="잎", description="잎입니다")
    async def leaf_korean(self, ctx, count):
        self.calls.append((self.label, "잎", count))

    @leaf.localization("ja", name="葉")
    async def leaf_japanese(self, ctx):
        pass

    @interaction.user()
    async def who(self, ctx):
        self.calls.append((self.label, "who", ctx.target.id))

    @who.localization("ko", name="누구 인가요")
    async def who_korean(self, ctx):
        self.calls.append((self.label, "누구", ctx.target.id))


def test_cogs_and_subcommands(client):
    calls = []
    other = interaction.Client(intents=discord.Intents.none())
    first, second = Cog("first", calls), Cog("second", calls)
    client.add_interaction_cog(first)
    other.add_interaction_cog(second)
    assert first.ping is not second.ping

    for locale in ("ko", "ja", "fr"):
        invoke(client, locale, option("place", "x"))
        invoke(client, locale)
        leaf = sub("leaf", option("count", 2, 4))
        invoke(client, locale, sub("group", leaf, type=2), name="top")

    assert calls == [
        ("first", "korean", "x"),
        ("first", "korean", "here"),
        ("first", "잎", 2),
        *[
            ("first", "original", "x"),
            ("first", "original", "here"),
            ("first", "leaf", 2),
        ]
        * 2,
    ]


def test_context_menu_in_a_cog(client):
    calls = []
    client.add_interaction_cog(Cog("cog", calls))
    user = make_user(id="77")
    for locale in ("ko", "ja"):
        invoke(
            client,
            locale,
            name="who",
            type=2,
            target_id="77",
            resolved={"users": {"77": user}},
        )

    assert calls == [("cog", "누구", 77), ("cog", "who", 77)]


def test_subcommand_and_group_payload():
    data = Cog.top.to_register_dict()
    group = data["options"][0]
    leaf = group["options"][0]

    assert data["name_localizations"] == {"ko": "위"}
    assert "description_localizations" not in data
    assert group["name_localizations"] == {"ko": "그룹"}
    assert group["description_localizations"] == {"ko": "그룹입니다"}
    assert leaf["name_localizations"] == {"ko": "잎", "ja": "葉"}
    assert leaf["description_localizations"] == {"ko": "잎입니다"}


def test_a_cog_function_needs_self(client):
    class Broken:
        @interaction.command()
        async def ping(self, ctx):
            pass

        @ping.localization("ko", name="핑")
        async def korean(ctx):
            return 1

    with pytest.raises(TypeError, match="must take self and ctx"):
        client.add_interaction_cog(Broken())


def test_a_localization_of_an_instance_stays_there(client):
    calls = []
    cog = Cog("cog", calls)
    client.add_interaction_cog(cog)

    @cog.ping.localization("fr", name="ping-fr")
    async def french(self, ctx):
        calls.append(self.label)

    invoke(client, "fr")

    assert calls == ["cog"]
    assert "fr" not in Cog.ping.name_localizations


def test_autocomplete_of_a_localized_command(client):
    http = record_http(client)

    @interaction.command()
    @interaction.option(name="city", autocomplete=True)
    async def ping(ctx, city: str):
        pass

    @ping.autocomplete(option_name="city")
    async def complete(ctx):
        return ["Seoul"]

    @ping.localization("ko", name="핑")
    async def korean(ctx, city):
        return 1

    add(client, ping)
    data = {"id": "1", "name": "ping", "type": 1}
    data["options"] = [{**option("city", "s"), "focused": True}]
    kind = discord.InteractionType.autocomplete
    event = make_interaction(kind, data, locale="ko")
    run(client, feed(client, "INTERACTION_CREATE", event))

    assert http.calls[0].payload["data"]["choices"][0]["value"] == "Seoul"


def test_context_menus_have_no_description():
    @interaction.message(name="Save", name_localizations={"ja": "Save It 保存"})
    async def save(ctx):
        pass

    with pytest.raises(TypeError, match="description"):
        save.localization("ko", name="저장", description="저장합니다")
    with pytest.raises(TypeError, match="no description"):
        interaction.UserCommand(name="a", description_localizations={"ko": "a"})

    @save.localization("ko", name="메시지 저장")
    async def korean(ctx):
        pass

    data = save.to_register_dict()
    assert data["name_localizations"] == {"ja": "Save It 保存", "ko": "메시지 저장"}
    assert "description_localizations" not in data


def test_context_menu_parameters_are_checked():
    @interaction.user()
    async def who(ctx):
        pass

    with pytest.raises(TypeError, match="'city'"):
        who.localization("ko")(unknown_parameter)
    with pytest.raises(TypeError, match="must take ctx"):
        who.localization("ko")(without_ctx)


# Duplicates (5-6)
def targets():
    values = {
        "name_localizations": {"ko": "가"},
        "description_localizations": {"ja": "あ"},
    }

    async def func(ctx):
        pass

    top = interaction.command(name="top", **values)(func)
    group = top.subcommand_group(name="group", **values)(func)
    leaf = group.subcommand(name="leaf", **values)(func)
    direct = top.subcommand(name="direct", **values)(func)
    return {"top": top, "group": group, "leaf": leaf, "direct": direct}


@pytest.mark.parametrize("target", ["top", "group", "leaf", "direct"])
def test_a_language_can_be_given_once(target):
    command = targets()[target]

    async def func(ctx):
        pass

    with pytest.raises(ValueError, match="already has a name for 'ko'"):
        command.localization(Locale.korean, name="나")(func)
    with pytest.raises(ValueError, match="already has a description for 'ja'"):
        command.localization("ja", name="い", description="い")(func)
    command.localization("ja", name="い")(func)
    with pytest.raises(ValueError, match="already has a name for 'ja'"):
        command.localization("ja", name="う")(func)

    assert command.name_localizations == {"ko": "가", "ja": "い"}
    assert command.description_localizations == {"ja": "あ"}


def test_a_language_can_not_be_two_keys():
    with pytest.raises(ValueError, match="two translations"):
        interaction.command(
            name="a", name_localizations={"ko": "a", Locale.korean: "b"}
        )(unknown_parameter)


@pytest.mark.parametrize("locale", ["kr", None, unknown_parameter])
def test_unknown_languages(locale):
    with pytest.raises(ValueError, match="not a locale"):
        make_ping([]).localization(locale, name="a")


# Names
GOOD_NAMES = ["핑", "ピング", "пинг", "ping-fr_1", "नमस्ते", "สวัสดี", "ʼn", "x" * 32]
BAD_NAMES = ["Ping", "Пинг", "a b", "a!", "", "x" * 33, "a।", "😀"]


@pytest.mark.parametrize("name", GOOD_NAMES + BAD_NAMES)
def test_names_follow_the_rules_of_discord(name):
    async def func(ctx):
        pass

    attempts = [
        lambda: interaction.command(name="a")(func).localization("ko", name=name)(func),
        lambda: interaction.command(name="a", name_localizations={"ko": name})(func),
        lambda: interaction.CommandOption("a", str, name_localizations={"ko": name}),
        lambda: targets()["group"].localization("fr", name=name)(func),
    ]
    for attempt in attempts:
        if name in GOOD_NAMES:
            attempt()
        else:
            with pytest.raises(ValueError):
                attempt()


def test_length_of_other_texts():
    ping = make_ping([])

    async def func(ctx):
        pass

    for text in ("", "x" * 101):
        with pytest.raises(ValueError, match="1 to 100"):
            ping.localization("ko", name="a", description=text)(func)
        with pytest.raises(ValueError, match="1 to 100"):
            interaction.CommandOptionChoice("a", "a", {"ko": text})
    assert not ping.name_localizations and not ping.description_localizations
    with pytest.raises(TypeError, match="must be a str"):
        interaction.CommandOptionChoice("a", "a", {"ko": 1})


# Comparing and synchronizing
def localized_command(description="핑입니다"):
    async def func(ctx):
        pass

    top = interaction.command(name="top", description="Top")(func)
    top.localization("ko", name="위", description=description)(func)
    top.localization("fr", name="top", description="Top")(func)
    group = top.subcommand_group(name="group", description="Group")(func)
    group.localization("ko", name="그룹", description=description)(func)
    leaf = group.subcommand(name="leaf", description="Leaf")(func)
    leaf.localization("ko", name="잎", description=description)(func)
    leaf.localization("de", name="leaf")(func)
    return top


def drop_defaults(data, dropped):
    """Remove the translations that are equal to the default, as Discord might."""
    if isinstance(data, list):
        return [drop_defaults(x, dropped) for x in data]
    if not isinstance(data, dict):
        return data
    data = {k: drop_defaults(v, dropped) for k, v in data.items()}
    for field in ("name", "description"):
        key = field + "_localizations"
        if key in data:
            kept = {k: v for k, v in data[key].items() if v != data[field]}
            data[key] = kept or dropped
    return data


@pytest.mark.parametrize("dropped", ["kept", None, {}])
def test_an_unchanged_command_is_not_edited(client, dropped):
    top = localized_command()
    data = top.to_register_dict()
    if dropped != "kept":
        data = drop_defaults(data, dropped)
        assert "fr" not in data["name_localizations"]
    fake = install(client, {**payload(5, "top"), **data})
    add(client, top)
    result = run(client, client._synchronize_commands([top]))

    assert result.error is None and not result.failures
    assert fake.writes == []


def test_a_changed_translation_is_edited(client):
    data = localized_command().to_register_dict()
    fake = install(client, {**payload(5, "top"), **data})
    top = add(client, localized_command("새 설명"))
    run(client, client._synchronize_commands([top]))

    assert fake.writes == [("edit", "5")]
    assert fake.bodies[-1]["description_localizations"] == {
        "ko": "새 설명",
        "fr": "Top",
    }


def test_a_default_that_replaces_a_fallback_is_a_change():
    def make(**names):
        return interaction.SlashCommand(name="color", name_localizations=names)

    british = {"en-GB": "colour"}
    assert make(**british) != make(**british, **{"en-US": "color"})
    assert make(**british) == make(**british, **{"en-US": "colour"})
    assert make(**{"en-US": "color"}) == make()


@pytest.mark.parametrize("empty", [None, {}])
def test_missing_translations_are_equal(empty):
    async def func(ctx):
        pass

    top = interaction.command(name="top")(func)
    top.subcommand_group(name="g")(func).subcommand(name="leaf")(func)
    data = top.to_register_dict()
    fields = {"name_localizations": empty, "description_localizations": empty}
    group = {**data["options"][0], **fields}
    group["options"] = [{**group["options"][0], **fields}]
    fetched = commands.from_payload(
        {**payload(1, "top"), **data, **fields, "options": [group]}
    )

    assert fetched == top and top == fetched
    assert "name_localizations" not in fetched.to_register_dict()


def test_languages_discord_py_does_not_know_are_kept():
    data = localized_command().to_register_dict()
    data["name_localizations"]["xx"] = "NEW name"
    data["options"][0]["name_localizations"]["xx"] = "new"
    fetched = commands.from_payload({**payload(1, "top"), **data})

    assert fetched.to_register_dict()["name_localizations"]["xx"] == "NEW name"
    assert fetched.to_register_dict()["options"][0]["name_localizations"]["xx"] == "new"
    assert fetched != localized_command()
