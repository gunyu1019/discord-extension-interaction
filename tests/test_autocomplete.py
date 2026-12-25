"""Autocomplete handlers of commands and the autocomplete events (specification 4)."""

import asyncio
import functools
import logging
from typing import Annotated

import discord
import pytest
from discord.ext import commands

import discord.ext.interaction as interaction
from tests.helpers import feed, make_interaction, record_http, run

Choice = interaction.CommandOptionChoice


def focused(name, value="", type=3):
    return {"type": type, "name": name, "value": value, "focused": True}


def filled(name, value, type=3):
    return {"type": type, "name": name, "value": value}


def sub(name, *options):
    return {"type": 1, "name": name, "options": list(options)}


def group(name, *options):
    return {"type": 2, "name": name, "options": list(options)}


def payload(*options, name="cmd"):
    data = {"id": "1", "name": name, "type": 1, "options": list(options)}
    return make_interaction(discord.InteractionType.autocomplete, data)


def request(client, *payloads, http=None):
    """Feed autocomplete interactions and return the recorded HTTP requests."""
    http = record_http(client) if http is None else http

    async def main():
        for item in payloads:
            await feed(client, "INTERACTION_CREATE", item)

    run(client, main())
    return http


def sent(http):
    """The choices of each response, as ``{name: value}``."""
    result = []
    for call in http.calls:
        assert call.method == "POST" and call.path.endswith("/callback")
        assert call.payload["type"] == 8
        choices = call.payload["data"]["choices"]
        result.append({x["name"]: x["value"] for x in choices})
    return result


def listen(client, event):
    received = []

    async def listener(*args):
        received.append(args)

    client.add_listener(listener, "on_" + event)
    return received


def add(client, command):
    client.add_interaction_command(command, sync_command=False)
    return command


def make_command(*names, **kwargs):
    """A command ``/cmd`` with a string option with autocomplete for each name."""

    async def cmd(ctx, **options):
        pass

    command = interaction.command(
        name="cmd",
        options=[interaction.CommandOption(x, str, autocomplete=True) for x in names],
        **kwargs,
    )
    parameters = ", ".join(f"{x}: str" for x in names)
    namespace = {}
    exec(f"async def cmd(ctx, {parameters}): pass", namespace)
    return command(namespace["cmd"])


# Running handlers
def test_specification_example(client):
    events = listen(client, "autocomplete")
    contexts = []

    @interaction.command(name="cmd")
    @interaction.option(name="argument1", autocomplete=True)
    @interaction.option(name="argument2", autocomplete=True)
    async def cmd(ctx, argument1: str, argument2: str):
        pass

    @cmd.autocomplete(option_name="argument1")
    async def first(context):
        contexts.append(context)
        await context.autocomplete(choices=[Choice(name="Hello", value="pick-1")])

    @cmd.autocomplete(option_name="argument2")
    async def second(context):
        contexts.append(context)
        return [Choice(name="Bye", value="pick-2")]

    add(client, cmd)
    http = request(
        client,
        payload(focused("argument1", "He")),
        payload(filled("argument1", "a"), focused("argument2", "B")),
    )

    assert sent(http) == [{"Hello": "pick-1"}, {"Bye": "pick-2"}]
    assert events == []
    assert [type(x) for x in contexts] == [interaction.AutocompleteContext] * 2
    assert contexts[0].function is cmd
    assert contexts[1].option_focused == ["argument2"]
    assert contexts[1].options == {"argument1": "a", "argument2": "B"}


def test_focused_number_is_given_as_typed(client):
    values = []

    @interaction.command(name="cmd")
    @interaction.option(name="amount", autocomplete=True)
    async def cmd(ctx, amount: float):
        pass

    @cmd.autocomplete(option_name="amount")
    async def amounts(ctx):
        values.append(ctx.options["amount"])
        return [1.5, 2]

    add(client, cmd)
    http = request(client, payload(focused("amount", "", type=10)))

    assert values == [""]
    assert sent(http) == [{"1.5": 1.5, "2": 2}]


def test_subcommands_and_groups(client):
    seen = []

    @interaction.command(name="cmd")
    async def cmd(ctx):
        pass

    @cmd.subcommand(name="one")
    @interaction.option(name="query", autocomplete=True)
    async def one(ctx, query: str):
        pass

    @cmd.subcommand_group(name="group")
    async def grouped(ctx):
        pass

    @grouped.subcommand(name="two")
    @interaction.option(name="query", autocomplete=True)
    async def two(ctx, query: str):
        pass

    @one.autocomplete(option_name="query")
    async def of_one(ctx):
        seen.append((ctx.function, ctx.option_focused, ctx.options))
        return ["one"]

    @two.autocomplete(option_name="query")
    async def of_two(ctx):
        seen.append((ctx.function, ctx.option_focused, ctx.options))
        return ["two"]

    add(client, cmd)
    http = request(
        client,
        payload(sub("one", focused("query", "a"))),
        payload(group("group", sub("two", focused("query", "b")))),
    )

    assert sent(http) == [{"one": "one"}, {"two": "two"}]
    assert [x[0] for x in seen] == [one, two]
    assert [x[1] for x in seen] == [["query"], ["query"]]
    assert seen[0][2]["subcommand"].options == {"query": "a"}
    inner = seen[1][2]["subcommand_group"].options["subcommand"]
    assert inner.options == {"query": "b"}


class Cog:
    def __init__(self, label):
        self.label = label

    @interaction.command(name="top")
    @interaction.option(name="query", autocomplete=True)
    async def top(self, ctx, query: str):
        pass

    @top.autocomplete(option_name="query")
    async def of_top(self, ctx):
        return [self.label]


class GroupCog:
    def __init__(self, label):
        self.label = label

    @interaction.command(name="cmd")
    async def cmd(self, ctx):
        pass

    @cmd.subcommand(name="sub")
    @interaction.option(name="query", autocomplete=True)
    async def sub(self, ctx, query: str):
        pass

    @cmd.subcommand_group(name="group")
    async def group(self, ctx):
        pass

    @group.subcommand(name="deep")
    @interaction.option(name="query", autocomplete=True)
    async def deep(self, ctx, query: str):
        pass

    @sub.autocomplete(option_name="query")
    @deep.autocomplete(option_name="query")
    async def queries(self, ctx):
        assert ctx.parents is self
        return [self.label]


@pytest.mark.parametrize("cog_type", [Cog, GroupCog])
def test_cog_instances_use_their_own_self(client, cog_type):
    other = interaction.Client(intents=discord.Intents.default())
    other._connection.user = client._connection.user
    other.event_errors = []
    other.http.request = client.http.request
    first, second = cog_type("first"), cog_type("second")
    client.add_interaction_cog(first)
    other.add_interaction_cog(second)

    if cog_type is Cog:
        payloads = [payload(focused("query"), name="top")]
    else:
        payloads = [
            payload(sub("sub", focused("query"))),
            payload(group("group", sub("deep", focused("query")))),
        ]

    for target, label in ((client, "first"), (other, "second")):
        http = request(target, *payloads)
        assert sent(http) == [{label: label}] * len(payloads)


def test_handler_added_to_one_instance_is_not_shared(client):
    class Late:
        @interaction.command(name="cmd")
        @interaction.option(name="query", autocomplete=True)
        async def cmd(self, ctx, query: str):
            pass

    first, second = Late(), Late()
    client.add_interaction_cog(first)

    async def handler(cog, ctx):
        assert cog is second
        return ["late"]

    class Owner:
        async def method(self, ctx):
            return ["method"]

    # A bound method already has its ``self``.
    first.cmd.autocomplete(option_name="query")(Owner().method)
    http = request(client, payload(focused("query")))
    assert sent(http) == [{"method": "method"}]

    client.delete_interaction(first.cmd, sync_command=False)
    client.add_interaction_cog(second, name="second")
    events = listen(client, "autocomplete")
    assert request(client, payload(focused("query"))).calls == []
    assert len(events) == 1
    second.cmd.autocomplete(option_name="query")(handler)
    assert sent(request(client, payload(focused("query")))) == [{"late": "late"}]


def test_one_handler_for_two_options_and_a_wrapper(client):
    calls = []

    def logged(func):
        @functools.wraps(func)
        async def wrapper(ctx):
            calls.append(ctx.option_focused[0])
            return await func(ctx)

        return wrapper

    command = make_command("a", "b")

    @command.autocomplete(option_name="a")
    @command.autocomplete(option_name="b")
    @logged
    async def both(ctx):
        return ["x"]

    add(client, command)
    http = request(client, payload(focused("a")), payload(focused("b")))

    assert sent(http) == [{"x": "x"}] * 2
    assert calls == ["a", "b"]


@pytest.mark.parametrize("key", ["shown", "query"])
def test_name_in_discord_or_parameter_name(client, key):
    @interaction.command(name="cmd")
    async def cmd(
        ctx,
        query: Annotated[str, interaction.CommandOption("shown", autocomplete=True)],
    ):
        pass

    @cmd.autocomplete(option_name=key)
    async def handler(ctx):
        return ["x"]

    add(client, cmd)
    assert sent(request(client, payload(focused("shown")))) == [{"x": "x"}]


def test_name_in_discord_wins_over_a_parameter_name(client):
    @interaction.command(name="cmd")
    async def cmd(
        ctx,
        a: Annotated[str, interaction.CommandOption("b", autocomplete=True)],
        b: Annotated[str, interaction.CommandOption("c", autocomplete=True)],
    ):
        pass

    @cmd.autocomplete(option_name="b")
    async def handler(ctx):
        return ["first"]

    add(client, cmd)
    fallback = listen(client, "autocomplete")
    http = request(client, payload(focused("b")), payload(focused("c")))

    assert sent(http) == [{"first": "first"}]
    assert len(fallback) == 1


# Mistakes in the definition
def test_unknown_option_is_an_error_at_registration(client):
    command = make_command("a")

    @command.autocomplete(option_name="nope")
    async def handler(ctx):
        pass

    with pytest.raises(TypeError, match="'nope'.*no such option"):
        add(client, command)
    assert client.get_interaction() == []


def test_option_without_autocomplete_is_an_error(client):
    @interaction.command(name="cmd")
    async def cmd(ctx, plain: str):
        pass

    @cmd.autocomplete(option_name="plain")
    async def handler(ctx):
        pass

    with pytest.raises(TypeError, match="not autocomplete=True"):
        add(client, cmd)


def test_command_with_subcommands_has_no_options_to_complete(client):
    @interaction.command(name="cmd")
    async def cmd(ctx):
        pass

    @cmd.subcommand(name="one")
    async def one(ctx):
        pass

    @cmd.autocomplete(option_name="query")
    async def handler(ctx):
        pass

    with pytest.raises(TypeError, match="no such option"):
        add(client, cmd)


def test_subcommand_is_checked_too(client):
    @interaction.command(name="cmd")
    async def cmd(ctx):
        pass

    @cmd.subcommand_group(name="group")
    async def grouped(ctx):
        pass

    @grouped.subcommand(name="two")
    async def two(ctx, plain: str):
        pass

    @two.autocomplete(option_name="plain")
    async def handler(ctx):
        pass

    with pytest.raises(TypeError, match="cmd group two"):
        add(client, cmd)


def test_cog_with_a_wrong_handler_registers_nothing(client):
    class Wrong:
        @interaction.command(name="aaa")
        async def aaa(self, ctx):
            pass

        @interaction.command(name="cmd")
        async def cmd(self, ctx):
            pass

        @cmd.autocomplete(option_name="nope")
        async def handler(self, ctx):
            pass

    with pytest.raises(TypeError):
        client.add_interaction_cog(Wrong())
    assert client.get_interaction() == []


def test_second_handler_is_an_error_when_defined():
    command = make_command("a")

    async def handler(ctx):
        pass

    command.autocomplete(option_name="a")(handler)
    with pytest.raises(TypeError, match="already has an autocomplete handler"):
        command.autocomplete(option_name="a")(handler)


def test_second_handler_by_the_parameter_name(client):
    @interaction.command(name="cmd")
    async def cmd(
        ctx,
        query: Annotated[str, interaction.CommandOption("shown", autocomplete=True)],
    ):
        pass

    async def handler(ctx):
        pass

    cmd.autocomplete(option_name="shown")(handler)
    cmd.autocomplete(option_name="query")(handler)
    with pytest.raises(TypeError, match="two autocomplete handlers"):
        add(client, cmd)


def test_definition_after_registration_is_checked_at_once(client):
    @interaction.command(name="cmd")
    @interaction.option(name="a", autocomplete=True)
    async def cmd(ctx, a: str, plain: str):
        pass

    add(client, cmd)

    async def handler(ctx):
        return ["x"]

    for name in ("nope", "plain"):
        with pytest.raises(TypeError):
            cmd.autocomplete(option_name=name)(handler)
    # A rejected handler is not remembered.
    cmd.autocomplete(option_name="a")(handler)
    assert sent(request(client, payload(focused("a")))) == [{"x": "x"}]


def test_what_cannot_be_a_handler():
    command = make_command("a")

    with pytest.raises(TypeError, match="option_name"):

        @command.autocomplete
        async def without_name(ctx):
            pass

    def not_async(ctx):
        pass

    with pytest.raises(TypeError, match="coroutine function"):
        command.autocomplete(option_name="a")(not_async)


@pytest.mark.parametrize("above", [False, True])
def test_check_decorators_are_rejected(client, above):
    command = make_command("a")

    async def handler(ctx):
        pass

    if above:
        command.autocomplete(option_name="a")(handler)
        commands.guild_only()(handler)
        with pytest.raises(TypeError, match="not applied"):
            add(client, command)
    else:
        commands.guild_only()(handler)
        with pytest.raises(TypeError, match="not applied"):
            command.autocomplete(option_name="a")(handler)


def test_permission_decorators_are_rejected():
    command = make_command("a")

    @interaction.permission.nsfw()
    async def handler(ctx):
        pass

    with pytest.raises(TypeError, match="top-level command"):
        command.autocomplete(option_name="a")(handler)


# The event
@pytest.mark.parametrize("how", ["listener", "event", "cog"])
def test_on_autocomplete_is_an_ordinary_event_listener(client, how):
    failure = ValueError("broken")

    async def on_autocomplete(ctx):
        await ctx.autocomplete([Choice("sent", "sent")])
        raise failure

    if how == "event":
        client.event(on_autocomplete)
    elif how == "cog":

        class Listeners:
            @interaction.listener(name="on_autocomplete")
            async def respond(self, ctx):
                await on_autocomplete(ctx)

        client.add_interaction_cog(Listeners())
    else:
        client.add_listener(on_autocomplete)

    add(client, make_command("a"))
    errors = listen(client, "autocomplete_error")
    http = record_http(client)

    # feed() raises what reached on_error().
    with pytest.raises(ValueError) as raised:
        request(client, payload(focused("a")), http=http)
    assert raised.value is failure
    assert sent(http) == [{"sent": "sent"}]
    assert errors == []


def test_return_value_of_on_autocomplete_is_ignored(client):
    async def on_autocomplete(ctx):
        return [Choice("ignored", "ignored")]

    client.add_listener(on_autocomplete)
    add(client, make_command("a"))

    assert request(client, payload(focused("a"))).calls == []


@pytest.mark.parametrize(
    "options, name",
    [
        ([focused("b")], "cmd"),  # an option without a handler
        ([focused("gone")], "cmd"),  # outdated at Discord
        ([sub("gone", focused("a"))], "cmd"),
        ([focused("a")], "unknown"),
    ],
)
def test_on_autocomplete_without_a_handler(client, options, name):
    events = listen(client, "autocomplete")
    command = make_command("a", "b")

    @command.autocomplete(option_name="a")
    async def handler(ctx):
        raise AssertionError("Not the focused option")

    if options[0]["name"] == "gone" and options[0]["type"] == 1:
        command = make_command("b")
    add(client, command)
    errors = listen(client, "autocomplete_error")
    http = request(client, payload(*options, name=name))

    assert [ctx.name for ctx, in events] == [name]
    assert errors == [] and http.calls == []


def test_wait_for_autocomplete_still_works(client):
    add(client, make_command("a"))
    received = []

    async def main():
        waiting = asyncio.ensure_future(client.wait_for("autocomplete", timeout=1))
        await asyncio.sleep(0)
        await feed(client, "INTERACTION_CREATE", payload(focused("a")))
        received.append(await waiting)

    run(client, main())
    assert received[0].option_focused == ["a"]


# What is returned
@pytest.mark.parametrize(
    "result, choices",
    [
        (["a", 1, 2.5], {"a": "a", "1": 1, "2.5": 2.5}),
        (("a",), {"a": "a"}),
        ((x for x in "ab"), {"a": "a", "b": "b"}),
        ([], {}),
        ([str(x) for x in range(25)], {str(x): str(x) for x in range(25)}),
    ],
    ids=["mixed", "tuple", "generator", "empty", "25"],
)
def test_returned_choices(client, result, choices):
    command = make_command("a")

    @command.autocomplete(option_name="a")
    async def handler(ctx):
        return result

    add(client, command)
    assert sent(request(client, payload(focused("a")))) == [choices]


def test_name_localizations_are_sent(client):
    command = make_command("a")

    @command.autocomplete(option_name="a")
    async def handler(ctx):
        return [Choice("Seoul", "seoul", {discord.Locale.korean: "서울"})]

    add(client, command)
    [call] = request(client, payload(focused("a"))).calls
    assert call.payload["data"]["choices"] == [
        {"name": "Seoul", "value": "seoul", "name_localizations": {"ko": "서울"}}
    ]


def test_returning_none_sends_nothing(client):
    command = make_command("a")
    contexts = []

    @command.autocomplete(option_name="a")
    async def handler(ctx):
        contexts.append(ctx)

    add(client, command)
    errors = listen(client, "autocomplete_error")

    assert request(client, payload(focused("a"))).calls == []
    assert errors == [] and not contexts[0].responded


@pytest.mark.parametrize("through", ["context", "interaction"])
def test_returned_value_is_ignored_after_a_response(client, through):
    command = make_command("a")
    sends = []

    @command.autocomplete(option_name="a")
    async def handler(ctx):
        if through == "context":
            await ctx.autocomplete([Choice("sent", "sent")])
        else:
            # A response of discord.py does not go through ``client.http.request``.
            ctx.interaction.response._response_type = (
                discord.InteractionResponseType.autocomplete_result
            )
            sends.append(True)
        return ["ignored"]

    add(client, command)
    errors = listen(client, "autocomplete_error")
    http = request(client, payload(focused("a")))

    assert sent(http) == ([{"sent": "sent"}] if through == "context" else [])
    assert errors == []


@pytest.mark.parametrize("count", [25, 26])
def test_at_most_25_choices_are_sent(client, count):
    command = make_command("a")
    rejected = []

    @command.autocomplete(option_name="a")
    async def handler(ctx):
        try:
            await ctx.autocomplete(Choice(str(x), x) for x in range(count))
        except interaction.CommandLimitError:
            rejected.append(ctx.responded)
            await ctx.autocomplete([])  # Nothing was sent, so this still can.

    add(client, command)
    [choices] = sent(request(client, payload(focused("a"))))

    assert len(choices) == (25 if count == 25 else 0)
    assert rejected == ([] if count == 25 else [False])


# Errors
@pytest.mark.parametrize(
    "result, error",
    [
        ([str(x) for x in range(26)], interaction.CommandLimitError),
        ("abc", TypeError),
        ({"a": "b"}, TypeError),
        (5, TypeError),
        ([True], TypeError),
        ([object()], TypeError),
    ],
    ids=["26", "str", "dict", "int", "bool item", "object item"],
)
def test_wrong_return_value_sends_nothing(client, result, error):
    command = make_command("a")

    @command.autocomplete(option_name="a")
    async def handler(ctx):
        return result

    add(client, command)
    errors = listen(client, "autocomplete_error")

    assert request(client, payload(focused("a"))).calls == []
    [(ctx, raised)] = errors
    assert type(raised) is error
    assert isinstance(ctx, interaction.AutocompleteContext)


def test_exception_of_a_handler(client):
    failure = ValueError("broken")
    command = make_command("a")

    @command.autocomplete(option_name="a")
    async def handler(ctx):
        raise failure

    add(client, command)
    errors = listen(client, "autocomplete_error")

    # feed() would raise what reaches on_error().
    request(client, payload(focused("a")))
    assert [error for _, error in errors] == [failure]


@pytest.mark.parametrize("how", ["returned", "called"])
def test_error_of_sending_the_response(client, how):
    command = make_command("a")

    @command.autocomplete(option_name="a")
    async def handler(ctx):
        if how == "called":
            await ctx.autocomplete([])
        return []

    add(client, command)
    errors = listen(client, "autocomplete_error")
    http = record_http(client)
    http.fail(400)
    request(client, payload(focused("a")), http=http)

    [(ctx, error)] = errors
    assert isinstance(error, discord.HTTPException)
    assert not ctx.responded


@pytest.mark.parametrize("listening", [False, True])
def test_unhandled_error_is_logged(client, caplog, listening):
    command = make_command("a")

    @command.autocomplete(option_name="a")
    async def handler(ctx):
        raise ValueError("broken")

    add(client, command)
    if listening:
        listen(client, "autocomplete_error")
    with caplog.at_level(logging.ERROR, "discord.ext.interaction"):
        request(client, payload(focused("a")))

    logged = [x for x in caplog.records if x.name.endswith("_dispatch")]
    assert len(logged) == (0 if listening else 1)
