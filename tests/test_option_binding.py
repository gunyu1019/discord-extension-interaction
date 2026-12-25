"""Which option belongs to which parameter, and the values the function receives."""

import asyncio
import typing

import discord
import pytest

import discord.ext.interaction as interaction
from discord.ext.interaction import commands
from tests.helpers import feed, make_interaction, run

VALUE_TYPES = {str: 3, int: 4, bool: 5, float: 10}


def command_data(values: dict, name: str = "cmd", path: tuple = ()) -> dict:
    """The ``data`` of a slash command, ``path`` being the group and subcommand."""
    options = [
        {"name": key, "type": VALUE_TYPES[type(value)], "value": value}
        for key, value in values.items()
    ]
    for depth, part in enumerate(reversed(path)):
        options = [{"type": 1 + depth, "name": part, "options": options}]
    return {"id": "1", "name": name, "type": 1, "options": options}


def invoke(client, values: dict, name: str = "cmd", path: tuple = ()):
    payload = make_interaction(
        discord.InteractionType.application_command, command_data(values, name, path)
    )
    run(client, feed(client, "INTERACTION_CREATE", payload))


def add(client, command):
    client.add_interaction_command(command, sync_command=False)
    return command


def described(command) -> dict:
    return {
        option["name"]: (option["type"], option["description"])
        for option in command.to_register_dict()["options"]
    }


def test_b26_options_in_another_order_than_the_parameters(client):
    calls = []

    @interaction.command(name="cmd")
    @interaction.option(name="days", description="days", min_value=1)
    @interaction.option(name="city", description="city")
    async def cmd(ctx, city: str, days: int = 1):
        calls.append((city, days))

    add(client, cmd)

    assert described(cmd) == {"city": (3, "city"), "days": (4, "days")}
    invoke(client, {"days": 3, "city": "Seoul"})
    invoke(client, {"city": "Busan"})
    assert calls == [("Seoul", 3), ("Busan", 1)]


def test_b26_remaining_options_follow_the_written_order(client):
    calls = []

    @interaction.command(name="cmd")
    @interaction.option(name="town", description="first of the rest")
    @interaction.option(name="days", description="by name")
    @interaction.option(name="hour", description="second of the rest")
    async def cmd(ctx, days: int, place: str, time: float):
        calls.append((days, place, time))

    add(client, cmd)

    assert described(cmd) == {
        "days": (4, "by name"),
        "town": (3, "first of the rest"),
        "hour": (10, "second of the rest"),
    }
    invoke(client, {"town": "Seoul", "hour": 1.5, "days": 2})
    assert calls == [(2, "Seoul", 1.5)]


def test_b26_one_option_for_a_later_parameter(client):
    calls = []

    @interaction.command(name="cmd")
    @interaction.option(name="second", description="second")
    async def cmd(ctx, first: str, second: int):
        calls.append((first, second))

    add(client, cmd)

    assert described(cmd) == {
        "first": (3, "No description."),
        "second": (4, "second"),
    }
    invoke(client, {"first": "a", "second": 1})
    assert calls == [("a", 1)]


@pytest.mark.parametrize("sent", [{"a": "A", "b": "B"}, {"b": "B", "a": "A"}])
def test_b26_names_that_cross(client, sent):
    calls = []

    async def func(
        ctx,
        a: typing.Annotated[str, interaction.CommandOption(name="b")],
        b: typing.Annotated[str, interaction.CommandOption(name="a")],
    ):
        calls.append((a, b))

    add(client, interaction.command(name="cmd")(func))
    invoke(client, sent)

    assert calls == [("B", "A")]


def test_b26_option_name_is_the_name_of_another_parameter(client):
    """Renaming the values one by one would overwrite ``b`` here."""
    calls = []

    async def func(
        ctx,
        a: typing.Annotated[str, interaction.CommandOption(name="c")],
        b: typing.Annotated[str, interaction.CommandOption(name="a")],
        c: typing.Annotated[str, interaction.CommandOption(name="b")],
    ):
        calls.append((a, b, c))

    add(client, interaction.command(name="cmd")(func))
    invoke(client, {"a": "A", "b": "B", "c": "C"})

    assert calls == [("C", "A", "B")]


def test_b26_too_many_options(client):
    @interaction.command(name="cmd")
    @interaction.option(name="known")
    @interaction.option(name="extra")
    @interaction.option(name="more")
    async def handler(ctx, known: str):
        pass

    with pytest.raises(TypeError) as info:
        client.add_interaction_command(handler)

    message = str(info.value)
    for word in ("'extra'", "'more'", "'cmd'", "handler"):
        assert word in message
    assert "'known'" not in message
    assert client.get_interaction() == []


def test_too_many_options_in_a_nested_subcommand(client):
    @interaction.command()
    async def top(ctx):
        pass

    @top.subcommand_group()
    async def group(ctx):
        pass

    @group.subcommand(name="sub")
    @interaction.option(name="extra")
    async def handler(ctx):
        pass

    with pytest.raises(TypeError, match="'extra'.*'top group sub'"):
        client.add_interaction_command(top)


def test_two_options_with_one_name(client):
    async def func(
        ctx, a: typing.Annotated[str, interaction.CommandOption(name="b")], b: str
    ):
        pass

    with pytest.raises(TypeError, match="'b'.*more than once"):
        client.add_interaction_command(interaction.command()(func))


def test_options_above_and_below_the_command_decorator(client):
    @interaction.option(name="one", description="1")
    @interaction.option(name="two", description="2")
    @interaction.command(
        options=[interaction.CommandOption(name="three", description="3")]
    )
    @interaction.option(name="four", description="4")
    async def cmd(ctx, a: str, b: str, c: str, d: str):
        pass

    add(client, cmd)

    options = [(x.parameter_name, x.name) for x in cmd.options]
    assert options == [("a", "one"), ("b", "two"), ("c", "three"), ("d", "four")]


# Registering more than once
def make_client():
    client = interaction.Client(intents=discord.Intents.default())
    client.event_errors = []
    return client


@pytest.mark.parametrize("target", ["other client", "same client"])
def test_registering_the_same_command_again(client, target):
    @interaction.command(name="cmd")
    @interaction.option(name="days", description="days")
    @interaction.option(name="town", description="town")
    async def cmd(ctx, place: str, days: int, text: str = ""):
        pass

    @interaction.command(name="top")
    async def top(ctx):
        pass

    @top.subcommand()
    @interaction.option(name="days", description="days")
    @interaction.option(name="town", description="town")
    async def sub(ctx, place: str, days: int, text: str = ""):
        pass

    for command in (cmd, top):
        add(client, command)
        first = command.to_register_dict()
        if target == "same client":
            client.delete_interaction(command, sync_command=False)
            add(client, command)
        else:
            add(make_client(), command)
        assert command.to_register_dict() == first


def test_shared_function_and_option_list(client):
    shared = [interaction.CommandOption(description="shared")]

    @interaction.option(name="second", description="second")
    @interaction.option(name="third", description="third")
    async def func(ctx, first: str, second: int, third: bool):
        pass

    commands_ = [
        interaction.command(name=name, options=shared)(func) for name in ("a", "b")
    ]
    for command in commands_:
        add(client, command)

    expected = {"first": (3, "shared"), "second": (4, "second"), "third": (5, "third")}
    assert [described(x) for x in commands_] == [expected, expected]
    (option,) = shared
    assert option.parameter_name is None
    with pytest.raises(ValueError):
        option.name
    with pytest.raises(ValueError):
        option.type


# Running
def test_ctx_options_keep_the_names_discord_sent(client):
    received = []

    @interaction.command(name="cmd")
    @interaction.option(name="town")
    async def cmd(ctx, place: str):
        received.append((place, dict(ctx.options)))

    add(client, cmd)
    invoke(client, {"town": "Seoul"})

    assert received == [("Seoul", {"town": "Seoul"})]


@pytest.mark.parametrize(
    "hint",
    [
        typing.Optional[str],
        "typing.Optional[str]",
        typing.Annotated[str | None, interaction.CommandOption(description="x")],
        typing.Literal["a", None],
    ],
)
def test_optional_parameter_without_a_default_receives_none(client, hint):
    calls = []

    async def func(ctx, value, other):
        calls.append((value, other))

    func.__annotations__ = {"value": hint, "other": int}
    command = add(client, interaction.command(name="cmd")(func))

    required = {x["name"]: x["required"] for x in command.to_register_dict()["options"]}
    assert required == {"value": False, "other": True}
    invoke(client, {"other": 1})
    invoke(client, {"other": 2, "value": "a"})
    assert calls == [(None, 1), ("a", 2)]


def test_optional_parameter_keeps_its_default(client):
    calls = []

    async def func(ctx, value: typing.Optional[str] = "default"):
        calls.append(value)

    add(client, interaction.command(name="cmd")(func))
    invoke(client, {})

    assert calls == ["default"]


def test_missing_required_value_is_an_error(client):
    async def func(ctx, value: str):
        raise AssertionError("There is no value")

    errors = []

    @client.listener()
    async def on_interaction_command_error(ctx, error):
        errors.append(error)

    add(client, interaction.command(name="cmd")(func))
    with pytest.raises(TypeError, match="value"):
        invoke(client, {})
    assert [type(x) for x in errors] == [TypeError]


def test_option_discord_knows_but_the_command_does_not(client):
    async def func(
        ctx, value: typing.Annotated[str, interaction.CommandOption(name="shown")]
    ):
        raise AssertionError("The value of another option was passed")

    add(client, interaction.command(name="cmd")(func))
    with pytest.raises(TypeError, match="'value'"):
        invoke(client, {"value": "old", "shown": "new"})


def make_tree(calls):
    @interaction.command()
    async def top(ctx):
        calls.append("top")

    @top.subcommand()
    @interaction.option(name="shown")
    async def sub(ctx, value: str, number: typing.Optional[int]):
        calls.append(("sub", value, number))

    @top.subcommand_group()
    async def group(ctx):
        calls.append("group")

    @group.subcommand(name="sub")
    @interaction.option(name="shown")
    async def nested(ctx, value: str, number: typing.Optional[int]):
        calls.append(("nested", value, number))

    return top


@pytest.mark.parametrize(
    "path, name", [(("sub",), "sub"), (("group", "sub"), "nested")]
)
def test_b24_only_the_chosen_subcommand_runs(client, path, name):
    calls = []
    add(client, make_tree(calls))

    invoke(client, {"shown": "text"}, "top", path)

    assert calls == [(name, "text", None)]


@pytest.mark.parametrize("path", [("gone",), ("group", "gone"), ("gone", "sub"), ()])
def test_unknown_subcommand_is_ignored(client, path):
    calls, events = [], []
    add(client, make_tree(calls))
    for name in (
        "on_interaction_command",
        "on_command_complete",
        "on_interaction_command_error",
    ):

        async def listener(*args, name=name):
            events.append(name)

        client.add_listener(listener, name)

    invoke(client, {}, "top", path)

    assert calls == []
    assert events == ["on_interaction_command"]


def test_declared_options_next_to_subcommands(client):
    @interaction.command()
    @interaction.option(name="value")
    async def top(ctx, value: str):
        pass

    @top.subcommand()
    async def sub(ctx):
        pass

    with pytest.raises(TypeError, match="'top'.*subcommands.*'value'"):
        client.add_interaction_command(top)


def test_command_events(client):
    events = []

    @interaction.command(name="cmd")
    async def cmd(ctx, fail: bool):
        events.append("body")
        await asyncio.sleep(0)
        if fail:
            raise ValueError

    async def on_interaction_command(ctx):
        events.append("command")

    async def on_command_complete(ctx):
        events.append("complete")

    async def on_interaction_command_error(ctx, error):
        events.append(type(error))

    add(client, cmd)
    for listener in (
        on_interaction_command,
        on_command_complete,
        on_interaction_command_error,
    ):
        client.add_listener(listener)

    invoke(client, {"fail": False})
    assert sorted(events) == ["body", "command", "complete"]
    assert events[-1] == "complete"

    events.clear()
    with pytest.raises(ValueError):
        invoke(client, {"fail": True})
    assert events[-1] is ValueError and "complete" not in events


# User and message commands
@pytest.mark.parametrize(
    "decorator, command_type", [(interaction.user, 2), (interaction.message, 3)]
)
def test_context_menu_commands(client, decorator, command_type):
    calls = []

    @decorator(name="Save This")
    async def func(ctx):
        calls.append(ctx.name)

    @decorator()
    async def plain_name(ctx):
        pass

    add(client, func)
    add(client, plain_name)

    data = func.to_register_dict()
    assert data == {"name": "Save This", "type": command_type}
    assert plain_name.name == "plain_name"
    fetched = commands.from_payload({**data, "id": "1", "description": ""})
    assert func == fetched and fetched == func
    assert not func != fetched and not fetched != func

    payload = make_interaction(
        2, {"id": "1", "name": "Save This", "type": command_type, "target_id": "1"}
    )
    run(client, feed(client, "INTERACTION_CREATE", payload))
    assert calls == ["Save This"]


@pytest.mark.parametrize("decorator", [interaction.user, interaction.message])
def test_context_menu_commands_have_no_description(decorator):
    with pytest.raises(TypeError):
        decorator(description="text")

    for cls in (interaction.MemberCommand, interaction.ContextMenuCommand):
        with pytest.raises(TypeError, match="description"):
            cls(test_context_menu_commands_have_no_description, description="text")


def test_context_is_a_deprecated_alias_of_message(recwarn):
    async def func(ctx):
        pass

    command = interaction.message(name="Save This")(func)
    assert not recwarn.list
    with pytest.warns(DeprecationWarning, match="context.*message") as caught:
        alias = interaction.context(name="Save This")(func)

    assert caught[0].filename == __file__
    assert type(alias) is type(command) is interaction.ContextMenuCommand
    assert alias == command


def test_message_module_is_still_importable():
    from discord.ext.interaction.message import Message

    assert Message is interaction.Message
    assert callable(interaction.message)


class Weather:
    def __init__(self, calls):
        self.calls = calls

    @interaction.command()
    @interaction.option(name="days", description="days")
    @interaction.option(name="town", description="town")
    async def forecast(self, ctx, place: str, days: int, note: typing.Optional[str]):
        self.calls.append((self, place, days, note))

    @interaction.command()
    async def top(self, ctx):
        self.calls.append("top")

    @top.subcommand_group()
    async def group(self, ctx):
        self.calls.append("group")

    @group.subcommand()
    @interaction.option(name="days", description="days")
    @interaction.option(name="town", description="town")
    async def sub(self, ctx, place: str, days: int, note: typing.Optional[str]):
        self.calls.append((self, place, days, note))


@pytest.mark.parametrize("instances", [1, 2])
def test_b25_b26_cog_in_two_clients(client, instances):
    calls = []
    clients = [client, make_client()]
    cogs = [Weather(calls)] * 2 if instances == 1 else [Weather(calls), Weather(calls)]

    for target, cog in zip(clients, cogs):
        target.add_interaction_cog(cog)

    sent = [[x.to_register_dict() for x in y.get_interaction()] for y in clients]
    assert sent[0] == sent[1]
    forecast = next(x for x in sent[0] if x["name"] == "forecast")
    assert [(x["name"], x["description"]) for x in forecast["options"]] == [
        ("town", "town"),
        ("days", "days"),
        ("note", "No description."),
    ]

    values = {"days": 2, "town": "Seoul"}
    for target, cog in zip(clients, cogs):
        invoke(target, values, "forecast")
        invoke(target, values, "top", ("group", "sub"))
        assert calls == [(cog, "Seoul", 2, None)] * 2
        assert all(x[0] is cog for x in calls)
        calls.clear()
    # The class still has what was written, for the next instance.
    assert [x.parameter_name for x in Weather.forecast.options] == [None, None]
