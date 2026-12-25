"""Type hints of options, the fields of an option and comparing them with Discord."""

import itertools
import sys
import textwrap
import typing
from typing import Annotated, Literal, Optional

import discord
import pytest

import discord.ext.interaction as interaction
from discord.ext.interaction import CommandOption, CommandOptionChoice, commands
from tests.helpers import feed, make_interaction, run

ChannelType = discord.ChannelType


def build(hint, *decorators, name="value", command_name="cmd"):
    async def func(ctx, value):
        pass

    func.__annotations__ = {"value": hint}
    for decorator in decorators:
        func = decorator(func)
    return interaction.command(name=command_name)(func)


def sent(client, command) -> dict:
    """The only option of ``command`` as it is sent to Discord."""
    client.add_interaction_command(command, sync_command=False)
    (option,) = command.to_register_dict()["options"]
    return option


def compile_module(source: str) -> dict:
    namespace = {"__name__": "tests.compiled_commands"}
    code = compile(textwrap.dedent(source), "<commands>", "exec", dont_inherit=True)
    exec(code, namespace)
    return namespace


# Annotated
def test_annotated(client):
    hint = Annotated[int, CommandOption(description="Sides", min_value=2)]

    option = sent(client, build(hint))

    assert (option["name"], option["type"]) == ("value", 4)
    assert (option["description"], option["min_value"]) == ("Sides", 2)
    assert option["required"] is True


@pytest.mark.parametrize(
    "hint",
    [
        Optional[Annotated[Literal["a"], CommandOption(description="x")]],
        Annotated[Optional[Literal["a"]], CommandOption(description="x")],
        Annotated[Literal["a", None], CommandOption(description="x")],
        Annotated[Literal["a"], CommandOption(description="x")] | None,
        "Optional[Annotated[Literal['a'], CommandOption(description='x')]]",
        Optional["Annotated[Literal['a'], CommandOption(description='x')]"],
        Annotated["Optional[Literal['a']]", CommandOption(description="x")],
        Annotated[str, "note", CommandOption(description="x", choices=[])] | None,
    ],
)
def test_nested_hints(client, hint):
    option = sent(client, build(hint))

    assert (option["type"], option["description"]) == (3, "x")
    assert option["required"] is False
    if "note" not in str(hint):
        assert option["choices"] == [{"name": "a", "value": "a"}]


def test_optional_annotated_hints_are_not_mixed_up(client):
    """``typing`` caches unions and would return the first one for an equal one."""
    first, second = (
        sent(client, build(Optional[Annotated[int, option]], command_name=name))
        for name, option in (
            ("a", CommandOption(name="x", min_value=1)),
            ("b", CommandOption(name="x", min_value=5)),
        )
    )

    assert (first["min_value"], second["min_value"]) == (1, 5)


def test_annotated_is_combined_with_the_decorator(client):
    hint = Annotated[int, CommandOption(description="Sides", min_value=2)]
    decorator = interaction.option(name="sides", max_value=9, min_value=2)

    option = sent(client, build(hint, decorator))

    assert (option["name"], option["description"]) == ("sides", "Sides")
    assert (option["min_value"], option["max_value"]) == (2, 9)


@pytest.mark.parametrize(
    "decorator, annotated",
    [
        ({"description": "a"}, {"description": "b"}),
        ({"name": "a"}, {"name": "b"}),
        ({"max_value": 1}, {"max_value": 2}),
        ({"max_value": 0}, {"max_value": 1}),
        ({"option_type": int}, {"option_type": float}),
        ({"name_localizations": {"ko": "a"}}, {"name_localizations": {"ko": "b"}}),
        (
            {"choices": [CommandOptionChoice("a", 1)]},
            {"choices": [CommandOptionChoice("b", 1)]},
        ),
    ],
)
def test_annotated_in_conflict_with_the_decorator(client, decorator, annotated):
    hint = Annotated[int, CommandOption(**annotated)]
    command = build(hint, interaction.option(**decorator))

    with pytest.raises(TypeError, match="given twice.*") as info:
        client.add_interaction_command(command)

    assert "'cmd'" in str(info.value) and "'value'" in str(info.value)


def test_explicit_type_wins_over_the_hint(client):
    command = build(Optional[dict], interaction.option(option_type=str))

    option = sent(client, command)

    assert (option["type"], option["required"]) == (3, False)


def test_required_wins_over_optional(client):
    option = sent(client, build(Optional[str], interaction.option(required=True)))

    assert option["required"] is True


# Literal
@pytest.mark.parametrize(
    "hint, type_id, choices",
    [
        (Literal["a", "b"], 3, [("a", "a"), ("b", "b")]),
        (Literal[1, 2], 4, [("1", 1), ("2", 2)]),
        ("Literal[1.5]", 10, [("1.5", 1.5)]),
        (Literal["a"] | Literal["b"], 3, [("a", "a"), ("b", "b")]),
    ],
)
def test_literal(client, hint, type_id, choices):
    option = sent(client, build(hint))

    assert option["type"] == type_id
    assert [(x["name"], x["value"]) for x in option["choices"]] == choices


@pytest.mark.parametrize(
    "hint",
    [
        Literal["a", 1],
        Literal[True],
        Literal[None],
        Literal[tuple(range(26))],
        Literal["a"] | int,
    ],
)
def test_invalid_literal(client, hint):
    with pytest.raises(TypeError, match="'value'.*'cmd'.*Literal"):
        sent(client, build(hint))


def test_literal_of_25_values(client):
    assert len(sent(client, build(Literal[tuple(range(25))]))["choices"]) == 25


def test_named_choices_for_a_literal(client):
    def choices(*values):
        return interaction.option(choices=[CommandOptionChoice("n", x) for x in values])

    option = sent(client, build(Literal["a", "b"], choices("a")))
    assert option["choices"] == [{"name": "n", "value": "a"}]

    with pytest.raises(TypeError, match="'c'.*Literal"):
        sent(client, build(Literal["a", "b"], choices("c"), command_name="other"))


# Strings and names that do not exist when the command is added
def test_future_annotations_with_annotated(client):
    namespace = compile_module("""
        from __future__ import annotations

        import typing

        from discord.ext import interaction

        if typing.TYPE_CHECKING:
            from nowhere import Context


        @interaction.command()
        async def func(
            ctx: Context,
            a: typing.Annotated[
                typing.Literal["x"], interaction.CommandOption(name="shown")
            ],
            b: typing.Annotated[Later, interaction.CommandOption(min_value=1)] = 1,
        ):
            pass
        """)
    command = namespace["func"]
    client.add_interaction_command(command, sync_command=False)
    # Not known yet when the command was added.
    namespace["Later"] = int

    first, second = command.to_register_dict()["options"]

    assert (first["name"], first["type"], len(first["choices"])) == ("shown", 3, 1)
    assert (second["type"], second["min_value"]) == (4, 1)


def test_late_hint_with_another_option_name(client):
    namespace = compile_module("""
        from __future__ import annotations

        from typing import Annotated, Optional

        from discord.ext import interaction

        calls = []


        @interaction.command(name="cmd")
        async def func(
            ctx, value: Optional[Annotated[Later, interaction.CommandOption(name="x")]]
        ):
            calls.append(value)
        """)
    client.add_interaction_command(namespace["func"], sync_command=False)
    namespace["Later"] = str

    for options in ([{"name": "x", "type": 3, "value": "text"}], []):
        data = {"id": "1", "name": "cmd", "type": 1, "options": options}
        run(client, feed(client, "INTERACTION_CREATE", make_interaction(2, data)))

    assert namespace["calls"] == ["text", None]


@pytest.mark.skipif(sys.version_info < (3, 14), reason="annotations are eager")
def test_lazy_annotated(client):
    namespace = compile_module("""
        from typing import Annotated, Optional

        from discord.ext import interaction


        @interaction.command()
        async def func(
            ctx: Missing,
            value: Optional[
                Annotated[Later, interaction.CommandOption(description="x")]
            ],
        ):
            pass


        Later = int
        """)

    option = sent(client, namespace["func"])

    assert (option["type"], option["description"]) == (4, "x")
    assert option["required"] is False


@pytest.mark.parametrize("hint", ["Missing", int | str, list, "dict"])
def test_error_names_the_command_and_the_parameter(client, hint):
    @interaction.command(name="top")
    async def top(ctx):
        pass

    async def func(ctx, value):
        pass

    func.__annotations__ = {"value": hint}
    top.subcommand(name="sub")(func)
    client.add_interaction_command(top, sync_command=False)

    with pytest.raises(TypeError, match="parameter 'value' of .*command 'top sub'"):
        top.to_register_dict()


# Channels
THREADS = {
    ChannelType.news_thread,
    ChannelType.public_thread,
    ChannelType.private_thread,
}
CHANNELS = [
    (discord.TextChannel, {ChannelType.text, ChannelType.news}),
    (discord.VoiceChannel, {ChannelType.voice}),
    (discord.StageChannel, {ChannelType.stage_voice}),
    (discord.CategoryChannel, {ChannelType.category}),
    (discord.ForumChannel, {ChannelType.forum, ChannelType.media}),
    (discord.Thread, THREADS),
    (Optional[discord.VoiceChannel], {ChannelType.voice}),
    (
        discord.TextChannel | discord.VoiceChannel,
        {ChannelType.text, ChannelType.news, ChannelType.voice},
    ),
    (discord.StageChannel | discord.Thread, {ChannelType.stage_voice, *THREADS}),
    (discord.abc.GuildChannel, None),
    (discord.abc.GuildChannel | discord.Thread, None),
]


@pytest.mark.parametrize("hint, expected", CHANNELS)
def test_channel_hint_restricts_the_channels(client, hint, expected):
    command = build(hint)

    option = sent(client, command)

    assert option["type"] == 7
    if expected is None:
        assert "channel_types" not in option
        assert command.options[0].channel_type is None
    else:
        assert set(option["channel_types"]) == {x.value for x in expected}
        assert len(option["channel_types"]) == len(expected)
        assert set(command.options[0].channel_type) == expected


def test_explicit_channel_types_win(client):
    news = interaction.option(channel_type=ChannelType.news)
    assert sent(client, build(discord.TextChannel, news))["channel_types"] == [5]

    everything = interaction.option(channel_types=[])
    option = sent(client, build(discord.Thread, everything, command_name="all"))
    assert "channel_types" not in option


def test_order_of_channel_types_does_not_matter(client):
    command = build(discord.TextChannel | discord.Thread)
    sent(client, command)
    data = command.to_register_dict()
    data["options"][0]["channel_types"].reverse()
    fetched = commands.from_payload(data)

    assert command == fetched and fetched == command
    data["options"][0]["channel_types"].pop()
    fetched = commands.from_payload(data)
    assert command != fetched and fetched != command


# Arguments that need a certain type
CHOICES = [CommandOptionChoice("a", "a")]


@pytest.mark.parametrize(
    "arguments, allowed",
    [
        ({"choices": CHOICES}, {str, int, float}),
        ({"autocomplete": True}, {str, int, float}),
        ({"min_value": 0}, {int, float}),
        ({"max_value": 0}, {int, float}),
        ({"min_length": 0}, {str}),
        ({"channel_types": [0]}, {discord.TextChannel}),
        ({"file_types": ["image"]}, {discord.Attachment}),
    ],
)
def test_arguments_need_a_matching_type(client, arguments, allowed):
    types = [str, int, float, bool, discord.User, discord.TextChannel]
    for option_type in [*types, discord.Attachment]:
        command = build(option_type, interaction.option(**arguments))
        if option_type in allowed:
            CommandOption(option_type=option_type, **arguments)
            command.set_signature_option()
            continue
        with pytest.raises(TypeError, match="can only be used with"):
            CommandOption(option_type=option_type, **arguments)
        with pytest.raises(TypeError, match="can only be used with"):
            command.set_signature_option()


def test_choices_and_autocomplete(client):
    with pytest.raises(TypeError, match="cannot be used together"):
        interaction.option(choices=CHOICES, autocomplete=True)
    with pytest.raises(TypeError, match="cannot be used together"):
        client.add_interaction_command(
            build(Literal["a"], interaction.option(autocomplete=True))
        )


# File types
def test_file_types(client):
    file_types = ["image", ".pdf"]

    option = sent(
        client, build(discord.Attachment, interaction.option(file_types=file_types))
    )

    assert option["file_types"] == file_types


@pytest.mark.parametrize(
    "file_types", [["pdf"], ["."], ["image/png"], [""], "image", [".a"] * 11]
)
def test_invalid_file_types(file_types):
    with pytest.raises(ValueError, match="file_types"):
        CommandOption(file_types=file_types)


# Localizations
def test_localizations(client):
    decorator = interaction.option(
        name="city",
        name_localizations={discord.Locale.korean: "도시", "ja": "都市"},
        description_localizations={"ko": "설명"},
        choices=[CommandOptionChoice("Seoul", "s", name_localizations={"ko": "서울"})],
    )

    option = sent(client, build(str, decorator))

    assert option["name_localizations"] == {"ko": "도시", "ja": "都市"}
    assert option["description_localizations"] == {"ko": "설명"}
    assert option["choices"][0]["name_localizations"] == {"ko": "서울"}
    assert all(type(key) is str for key in option["name_localizations"])
    assert "name_localizations" not in sent(client, build(str, command_name="b"))


@pytest.mark.parametrize("key", ["kr", "korean", "", "en"])
def test_unknown_locale(key):
    for argument in ("name_localizations", "description_localizations"):
        with pytest.raises(ValueError, match=repr(key)):
            interaction.option(**{argument: {key: "text"}})
    with pytest.raises(ValueError, match=repr(key)):
        CommandOptionChoice("a", "a", name_localizations={key: "text"})


# Comparing with Discord's copy
def make(option_type, **arguments):
    return CommandOption(name="value", option_type=option_type, **arguments)


VARIANTS = [
    make(discord.Attachment),
    make(discord.Attachment, file_types=["image", ".pdf"]),
    make(discord.Attachment, file_types=["image"]),
    make(str),
    make(str, name_localizations={"ko": "a"}),
    make(str, name_localizations={"ko": "b"}),
    make(str, description_localizations={"ko": "a"}),
    make(str, choices=[CommandOptionChoice("a", "a")]),
    make(str, choices=[CommandOptionChoice("a", "a", {"ko": "b"})]),
    make(str, choices=[CommandOptionChoice("a", "b")]),
    make(int),
    make(int, min_value=0),
    make(float, min_value=0),
    make(discord.TextChannel),
    make(discord.VoiceChannel),
    make(discord.abc.GuildChannel),
    make(discord.TextChannel | discord.VoiceChannel),
    make(discord.User | discord.Role),
    make(discord.Role),
    make(discord.User),
]


def fetched_payload(option) -> dict:
    """What Discord returns: false and empty fields are left out or ``null``."""
    data = option.to_dict()
    for key in ("required", "autocomplete", "choices"):
        if not data[key]:
            del data[key]
    data.setdefault("name_localizations", None)
    data.setdefault("description_localizations", None)
    if "file_types" in data:
        data["file_types"].reverse()
    return data


def test_only_the_same_option_is_equal():
    for (i, local), (j, other) in itertools.product(enumerate(VARIANTS), repeat=2):
        fetched = CommandOption.from_payload(fetched_payload(other))
        assert (local == fetched) is (fetched == local) is (i == j), (i, j)


@pytest.mark.parametrize("empty", [None, {}])
def test_missing_localizations_are_equal(empty):
    data = {**make(str).to_dict(), "name_localizations": empty}
    data["choices"] = [{"name": "a", "value": "a", "name_localizations": empty}]

    fetched = CommandOption.from_payload(data)

    assert fetched == make(str, choices=CHOICES, description_localizations={})


def test_locale_unknown_to_discord_py_is_kept():
    data = {**make(str).to_dict(), "name_localizations": {"xx": "a"}}

    fetched = CommandOption.from_payload(data)

    assert fetched.to_dict()["name_localizations"] == {"xx": "a"}


def test_unknown_option_type_can_be_fetched():
    data = {"name": "cmd", "type": 1, "description": "No description."}
    data["options"] = [{"name": "value", "description": "x", "type": 99}]

    assert commands.from_payload(data) != commands.from_payload({**data, "options": []})


def test_every_kind_of_option_equals_discords_copy(client):
    async def func(
        ctx,
        a: Optional[str],
        b: Literal[1, 2],
        c: Annotated[float, CommandOption(min_value=0.5, autocomplete=True)],
        d: discord.TextChannel | discord.Thread,
        e: typing.Union[discord.Member, discord.Role],
        f: Annotated[discord.Attachment, CommandOption(file_types=[".pdf", "image"])],
        g: bool = False,
        h: interaction.Mentionable = None,
    ):
        pass

    command = interaction.command()(func)
    client.add_interaction_command(command, sync_command=False)
    data = command.to_register_dict()
    data["options"] = [
        fetched_payload(CommandOption.from_payload(x)) for x in data["options"]
    ]
    fetched = commands.from_payload(data)

    required = [x.get("required", False) for x in data["options"]]
    assert required == sorted(required, reverse=True)
    assert command == fetched and fetched == command
    assert not command != fetched and not fetched != command


def test_file_types_equal_what_discord_stores(client):
    """Discord stores extensions in lower case. Seen on a real server."""

    @interaction.command(name="compare_types", description="Upper case file type")
    @interaction.option(
        name="upload", description="A file", file_types=["image", ".PDF"]
    )
    async def compare_types(ctx, upload: discord.Attachment = None):
        pass

    client.add_interaction_command(compare_types, sync_command=False)
    stored = {
        "type": 11,
        "name": "upload",
        "name_localizations": None,
        "description": "A file",
        "description_localizations": None,
        "file_types": ["image", ".pdf"],
    }

    [option] = compare_types.options

    assert option == CommandOption.from_payload(stored)
    assert option.to_dict()["file_types"] == ["image", ".pdf"]
