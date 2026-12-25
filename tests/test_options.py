"""Command options: annotations, comparison with fetched commands, length limits."""

import inspect
import itertools
import sys
import textwrap
import typing
from typing import Optional

import discord
import pytest

import discord.ext.interaction as interaction
from discord.ext.interaction import commands
from tests.helpers import feed, make_interaction, run

USER, CHANNEL, MENTIONABLE = 6, 7, 9

SUPPORTED = [
    (str, 3),
    (int, 4),
    (bool, 5),
    (discord.User, USER),
    (discord.Member, USER),
    (discord.User | discord.Member, USER),
    (typing.Union[discord.Member, discord.User, None], USER),
    (discord.abc.GuildChannel, CHANNEL),
    (discord.TextChannel, CHANNEL),
    (discord.VoiceChannel, CHANNEL),
    (discord.CategoryChannel, CHANNEL),
    (discord.Thread, CHANNEL),
    (discord.Role, 8),
    (interaction.Mentionable, 9),
    (float, 10),
    (discord.Attachment, 11),
    (Optional[str], 3),
    (int | None, 4),
    (Optional[discord.Member], USER),
    (discord.Thread | None, CHANNEL),
    (discord.TextChannel | discord.VoiceChannel | None, CHANNEL),
    (discord.abc.GuildChannel | discord.Thread, CHANNEL),
    (typing.Union[discord.Member, discord.Role], MENTIONABLE),
    (discord.User | discord.Member | discord.Role, MENTIONABLE),
    (typing.Union[discord.User, interaction.Mentionable], MENTIONABLE),
]


def is_optional(annotation) -> bool:
    return type(None) in typing.get_args(annotation)


def make_command(annotation, default=inspect.Parameter.empty, **option_kwargs):
    async def func(ctx, value):
        pass

    func.__annotations__ = {"value": annotation}
    if default is not inspect.Parameter.empty:
        func.__defaults__ = (default,)
    if option_kwargs:
        func = interaction.option(**option_kwargs)(func)
    return interaction.command()(func)


def register(client, command) -> dict:
    client.add_interaction_command(command, sync_command=False)
    return command.to_register_dict()


def compile_module(source: str) -> dict:
    """Run ``source`` as its own module, unaffected by this file's compiler flags."""
    namespace = {"__name__": "tests.compiled_commands"}
    code = compile(textwrap.dedent(source), "<commands>", "exec", dont_inherit=True)
    exec(code, namespace)
    return namespace


def assert_same(local, fetched):
    assert local == fetched
    assert fetched == local
    assert not local != fetched
    assert not fetched != local


def assert_differs(local, fetched):
    assert local != fetched
    assert fetched != local
    assert not local == fetched
    assert not fetched == local


@pytest.mark.parametrize("annotation, type_id", SUPPORTED)
def test_annotation(client, annotation, type_id):
    (option,) = register(client, make_command(annotation))["options"]

    assert option["type"] == type_id
    assert option["required"] is not is_optional(annotation)
    assert "min_length" not in option and "max_length" not in option


@pytest.mark.parametrize("annotation, type_id", SUPPORTED)
def test_explicit_option_type(client, annotation, type_id):
    command = make_command(inspect.Parameter.empty, option_type=annotation)

    (option,) = register(client, command)["options"]

    assert option["type"] == type_id
    # Only the type hint of the parameter can make the option optional.
    assert option["required"] is True


def test_optional_annotation_with_default(client):
    command = make_command(Optional[int], default=None)

    (option,) = register(client, command)["options"]

    assert option["type"] == 4
    assert option["required"] is False


@pytest.mark.parametrize(
    "option_type", [discord.Thread, discord.abc.GuildChannel, Optional[discord.Thread]]
)
def test_channel_types(client, option_type):
    command = make_command(
        inspect.Parameter.empty,
        option_type=option_type,
        channel_types=[discord.ChannelType.public_thread],
    )

    (option,) = register(client, command)["options"]

    assert option["channel_types"] == [discord.ChannelType.public_thread.value]
    assert command.options[0].channel_type == [discord.ChannelType.public_thread]


@pytest.mark.parametrize(
    "annotation",
    [
        int | str,
        typing.Union[int, float, None],
        discord.TextChannel | discord.Role,
        discord.User | str,
        discord.DMChannel,
        dict,
    ],
)
def test_unsupported_annotation(client, annotation):
    with pytest.raises(TypeError, match="option type invalid: option 'value'"):
        register(client, make_command(annotation))


def test_cog(client):
    class Cog:
        @interaction.command()
        async def cog_command(
            self,
            ctx,
            member: discord.Member,
            thread: "discord.Thread",
            text: Optional["str"] = None,
        ):
            pass

    cog = Cog()
    client.add_interaction_cog(cog)

    options = cog.cog_command.to_register_dict()["options"]
    assert [(x["name"], x["type"], x["required"]) for x in options] == [
        ("member", USER, True),
        ("thread", CHANNEL, True),
        ("text", 3, False),
    ]


@pytest.mark.parametrize("in_cog", [False, True])
def test_subcommands(client, in_cog):
    namespace = compile_module("""
        from __future__ import annotations

        from typing import TYPE_CHECKING, Optional

        import discord
        from discord.ext import interaction

        if TYPE_CHECKING:
            from nowhere import Context, Cog


        def build(self_parameter):
            @interaction.command()
            async def parent(ctx: Context):
                pass

            @parent.subcommand()
            @interaction.option(max_length=10)
            async def child(ctx: Context, name: str, who: discord.Member | None):
                pass

            @parent.subcommand_group()
            async def group(ctx: Context):
                pass

            @group.subcommand()
            async def nested(ctx: Context, where: Optional[discord.Thread] = None):
                pass

            return parent


        def build_cog():
            class Commands:
                @interaction.command()
                async def parent(self: Cog, ctx: Context):
                    pass

                @parent.subcommand()
                @interaction.option(max_length=10)
                async def child(
                    self: Cog, ctx: Context, name: str, who: discord.Member | None
                ):
                    pass

                @parent.subcommand_group()
                async def group(self: Cog, ctx: Context):
                    pass

                @group.subcommand()
                async def nested(
                    self: Cog, ctx: Context, where: Optional[discord.Thread] = None
                ):
                    pass

            return Commands
        """)
    if in_cog:
        cog = namespace["build_cog"]()()
        client.add_interaction_cog(cog)
        parent = cog.parent
    else:
        parent = namespace["build"](None)
        client.add_interaction_command(parent, sync_command=False)

    data = parent.to_register_dict()

    child, group = data["options"]
    assert [(x["name"], x["type"]) for x in child["options"]] == [
        ("name", 3),
        ("who", USER),
    ]
    assert child["options"][0]["max_length"] == 10
    (nested,) = group["options"]
    assert [(x["type"], x["required"]) for x in nested["options"]] == [(CHANNEL, False)]
    assert_same(parent, commands.from_payload(data))


def test_string_annotations_with_type_checking_only_context(client):
    namespace = compile_module("""
        from __future__ import annotations

        import typing
        from typing import TYPE_CHECKING, Optional

        import discord
        from discord.ext import interaction

        if TYPE_CHECKING:
            from nowhere import Context


        @interaction.command()
        async def func(
            ctx: Context,
            a: int,
            b: discord.Member,
            c: Optional[discord.TextChannel],
            d: "discord.Role",
            e: typing.Optional["float"],
            f: discord.User | discord.Member | None = None,
            g: None = None,
        ):
            pass
        """)

    options = register(client, namespace["func"])["options"]

    assert [(x["name"], x["type"], x["required"]) for x in options] == [
        ("a", 4, True),
        ("b", USER, True),
        ("d", 8, True),
        ("c", CHANNEL, False),  # Discord wants the required options first.
        ("e", 10, False),
        ("f", USER, False),
    ]


def test_quoted_annotations(client):
    async def func(
        ctx: "Context",  # noqa: F821
        a: "int",
        b: "Optional[discord.Member]",
        c: Optional["discord.Thread"],
    ):
        pass

    options = register(client, interaction.command()(func))["options"]

    assert [x["type"] for x in options] == [4, USER, CHANNEL]


@pytest.mark.skipif(sys.version_info < (3, 14), reason="annotations are eager")
def test_lazy_annotations(client):
    namespace = compile_module("""
        from typing import TYPE_CHECKING, Optional

        import discord
        from discord.ext import interaction

        if TYPE_CHECKING:
            from nowhere import Context, Cog


        def build():
            Alias = discord.Role

            class Commands:
                @interaction.command()
                async def func(
                    self: Cog,
                    ctx: Context,
                    a: int,
                    b: Alias,
                    c: discord.Member | None,
                    d: Optional["discord.Thread"],
                    e: Later,
                ):
                    pass

            return Commands


        cog = build()
        Later = float
        """)
    cog = namespace["cog"]()

    client.add_interaction_cog(cog)

    options = cog.func.to_register_dict()["options"]
    assert {x["name"]: x["type"] for x in options} == {
        "a": 4,
        "b": 8,
        "c": USER,
        "d": CHANNEL,
        "e": 10,
    }


UNRESOLVABLE = "parameter 'value' of function 'broken'"


def compile_broken(style: str, annotation: str, decorator: str = "") -> dict:
    """A command whose option annotation names something that does not exist."""
    header = "from __future__ import annotations" if style == "future" else ""
    if style == "quoted":
        annotation = f'"{annotation}"'
    return compile_module(f"""
        {header}
        from typing import Optional

        import discord
        from discord.ext import interaction

        received = []


        @interaction.command()
        {decorator}
        async def broken(ctx, value: {annotation}):
            received.append(value)
        """)


STYLES = [
    "future",
    "quoted",
    pytest.param(
        "lazy",
        marks=pytest.mark.skipif(
            sys.version_info < (3, 14), reason="annotations are eager"
        ),
    ),
]


@pytest.mark.parametrize("style", STYLES)
@pytest.mark.parametrize(
    "annotation", ["Missing", "Optional[Missing]", "Missing | None", "discord.Nope"]
)
def test_unresolvable_option_annotation(client, style, annotation):
    namespace = compile_broken(style, annotation)
    command = namespace["broken"]
    data = {
        "id": "1",
        "name": "broken",
        "type": 1,
        "options": [{"name": "value", "type": 3, "value": "text"}],
    }

    client.add_interaction_command(command)
    run(client, feed(client, "INTERACTION_CREATE", make_interaction(2, data)))

    assert namespace["received"] == ["text"]
    for _ in range(2):
        with pytest.raises(TypeError, match=f"{UNRESOLVABLE}.*(Missing|Nope)"):
            command.to_register_dict()


@pytest.mark.parametrize("style", STYLES)
def test_unresolvable_option_compared_with_fetched_command(client, style):
    command = compile_broken(style, "Missing")["broken"]
    client.add_interaction_command(command)
    (local,) = command.options
    fetched = commands.from_payload(
        {
            "name": "broken",
            "type": 1,
            "description": "No description.",
            "options": [option(str, required=True).to_dict()],
        }
    )

    assert local.type is not None and local.channel_type is None
    assert local == local
    assert local != option(str)  # differs without looking at the type
    assert repr(local)
    with pytest.raises(TypeError, match=UNRESOLVABLE):
        fetched != command
    with pytest.raises(TypeError, match=UNRESOLVABLE):
        command != fetched


@pytest.mark.parametrize("style", STYLES)
def test_annotation_defined_after_the_command_was_added(client, style):
    namespace = compile_broken(style, "Later")
    command = namespace["broken"]
    client.add_interaction_command(command)

    namespace["Later"] = discord.Member

    (data,) = command.to_register_dict()["options"]
    assert data["type"] == USER


@pytest.mark.parametrize("style", STYLES)
def test_length_limit_on_unresolved_annotation(client, style):
    namespace = compile_broken(style, "Later", "@interaction.option(max_length=5)")
    command = namespace["broken"]
    client.add_interaction_command(command)

    with pytest.raises(TypeError, match=UNRESOLVABLE):
        command.to_register_dict()

    namespace["Later"] = int
    for _ in range(2):
        with pytest.raises(TypeError, match="can only be used with str"):
            command.to_register_dict()

    namespace["Later"] = str
    (data,) = command.to_register_dict()["options"]
    assert (data["type"], data["max_length"]) == (3, 5)


def test_explicit_option_type_skips_annotation(client):
    command = make_command("Missing", option_type=int)

    (option,) = register(client, command)["options"]

    assert option["type"] == 4


def option(option_type, **kwargs) -> commands.CommandOption:
    return commands.CommandOption(name="value", option_type=option_type, **kwargs)


def fetch(local):
    return commands.CommandOption.from_payload(local.to_dict())


@pytest.mark.parametrize("option_type, type_id", SUPPORTED)
def test_round_trip(option_type, type_id):
    local = option(option_type, required=True)

    assert_same(local, fetch(local))


@pytest.mark.parametrize(
    "option_type, kwargs",
    [
        (str, {"choices": [interaction.CommandOptionChoice("a", "b")]}),
        (str, {"autocomplete": True}),
        (str, {"min_length": 0, "max_length": 6000}),
        (int, {"min_value": 0, "max_value": 10}),
        (float, {"min_value": 0.5}),
        (discord.TextChannel, {"channel_types": [discord.ChannelType.news]}),
        (discord.Thread, {"channel_type": discord.ChannelType.private_thread}),
    ],
)
def test_round_trip_with_constraints(option_type, kwargs):
    local = option(option_type, **kwargs)

    assert_same(local, fetch(local))
    assert_differs(local, fetch(option(option_type)))


def test_different_type_numbers_differ():
    by_id = {type_id: option_type for option_type, type_id in SUPPORTED}

    for first, second in itertools.permutations(by_id.values(), 2):
        assert_differs(option(first), fetch(option(second)))


@pytest.mark.parametrize(
    "change",
    [
        {"description": "other"},
        {"required": True},
        {"autocomplete": True},
        {"choices": [interaction.CommandOptionChoice("a", "b")]},
    ],
)
def test_changes_are_detected(change):
    assert_differs(option(str), fetch(option(str, **change)))


def test_compare_with_subcommand_and_group():
    subcommand = commands.ApplicationSubcommand(name="value")
    group = commands.ApplicationSubcommandGroup(name="value", options=[])
    others = [option(str), subcommand, group]

    for first, second in itertools.permutations(others, 2):
        assert_differs(first, second)
    for fetched in (subcommand, group):
        assert_same(fetched, commands.CommandOption.from_payload(fetched.to_dict()))


def test_command_round_trip(client):
    async def func(
        ctx,
        a: str,
        b: discord.TextChannel,
        c: discord.Thread,
        d: discord.Member,
        e: discord.User | discord.Member = None,
    ):
        pass

    command = interaction.command()(interaction.option(min_length=2)(func))
    data = register(client, command)

    assert_same(command, commands.from_payload(data))


@pytest.mark.parametrize(
    "kwargs",
    [
        {"min_length": -1},
        {"min_length": 6001},
        {"max_length": 0},
        {"max_length": 6001},
        {"min_length": 5, "max_length": 4},
    ],
)
def test_length_out_of_range(kwargs):
    with pytest.raises(ValueError):
        interaction.option(**kwargs)
    with pytest.raises(ValueError):
        option(str, **kwargs)


@pytest.mark.parametrize("name", ["min_length", "max_length"])
@pytest.mark.parametrize("option_type", [int, bool, discord.User, int | str])
def test_length_on_known_non_string_type(option_type, name):
    with pytest.raises(TypeError, match="can only be used with str"):
        option(option_type, **{name: 1})


@pytest.mark.parametrize("annotation", [int, "Optional[int]", discord.Member])
def test_length_on_non_string_annotation(client, annotation):
    command = make_command(annotation, max_length=1)

    with pytest.raises(TypeError, match="can only be used with str"):
        client.add_interaction_command(command, sync_command=False)


@pytest.mark.parametrize("annotation", [str, "str", Optional[str]])
def test_length_on_string_annotation(client, annotation):
    command = make_command(annotation, min_length=3, max_length=3)

    (data,) = register(client, command)["options"]

    assert (data["min_length"], data["max_length"]) == (3, 3)


def test_length_without_type(client):
    command = make_command(inspect.Parameter.empty, max_length=1)

    with pytest.raises(TypeError, match="option type invalid"):
        register(client, command)


def test_positional_arguments_keep_their_meaning():
    for factory in (commands.CommandOption, interaction.option):
        names = list(inspect.signature(factory).parameters)
        assert names[:10] == [
            "name",
            "option_type",
            "description",
            "choices",
            "channel_type",
            "channel_types",
            "min_value",
            "max_value",
            "required",
            "autocomplete",
        ]
        assert names[10:] == [
            "min_length",
            "max_length",
            "file_types",
            "name_localizations",
            "description_localizations",
        ]


def test_parameters_that_can_not_be_passed_by_name(client):
    async def variable(ctx, *values: int):
        pass

    async def keywords(ctx, **values: int):
        pass

    async def positional(ctx, value: int, /):
        pass

    for function in (variable, keywords, positional):
        with pytest.raises(TypeError, match="cannot be an option"):
            register(client, interaction.command(name="cmd")(function))
