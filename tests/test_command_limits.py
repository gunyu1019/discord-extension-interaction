import asyncio

import pytest

from discord.ext import interaction
from discord.ext.interaction._sync import SyncCommand
from discord.ext.interaction.enums import SyncStatus

from tests.fake_commands import command, install, payload

GUILD_ID = 555


def with_options(name="cmd", options=(), **kwargs):
    async def callback(ctx):
        pass

    result = interaction.Command(
        callback, name=name, options=list(options), description="d", **kwargs
    )
    # The options of the parameters are not what these tests are about.
    result.options = list(options)
    return result


def option(name="a", **kwargs):
    kwargs.setdefault("description", "d")
    return interaction.CommandOption(name=name, option_type=str, **kwargs)


def choices(count, name="c", value="v"):
    return [
        interaction.CommandOptionChoice(f"{name}{i}", f"{value}{i}")
        for i in range(count)
    ]


def apply(client, *commands, scope=None, **kwargs):
    client._local_commands = lambda guild_id: list(commands)
    client._is_sync_wanted = lambda item: True
    return asyncio.run(client.apply_sync_commands(scope, **kwargs))


@pytest.mark.parametrize(
    "bad, field",
    [
        (lambda: command("a" * 33), "name"),
        (lambda: command(""), "name"),
        (lambda: command("Ping"), "lowercase"),
        (lambda: command("a b"), "' '"),
        (lambda: command("cmd", "x" * 101), "description"),
        (lambda: command("cmd", ""), "description"),
        (lambda: with_options(options=[option(f"o{i}") for i in range(26)]), "25"),
        (lambda: with_options(options=[option("A")]), "options['A'].name"),
        (lambda: with_options(options=[option(description="x" * 101)]), "101"),
        (lambda: with_options(options=[option(choices=choices(26))]), "choices"),
        (
            lambda: with_options(options=[option(choices=choices(1, "c" * 100))]),
            "choices[0].name",
        ),
        (
            lambda: with_options(options=[option(choices=choices(1, value="v" * 100))]),
            "choices[0].value",
        ),
        (
            lambda: with_options(
                options=[
                    option("a"),
                    option("b", name_localizations={"ko": "a"}),
                ]
            ),
            "name_localizations",
        ),
        (
            lambda: with_options(
                options=[
                    option("a", name_localizations={"ko": "z"}),
                    option("b", name_localizations={"ko": "z"}),
                ]
            ),
            "name_localizations",
        ),
    ],
)
def test_field_limits(client, bad, field):
    fake = install(client)
    bad = bad()
    result = apply(client, bad, command("good"))

    assert fake.count("create") == ["good"]
    (failure,) = result.failures
    assert isinstance(failure.error, interaction.CommandLimitError)
    assert field in str(failure.error)
    assert repr(bad.name) in str(failure.error)


def test_values_at_the_limits_are_sent(client):
    fake = install(client)
    good = with_options(
        "a" * 30 + "'한",
        [
            option("b" * 32, description="x" * 100, choices=choices(25, "c" * 98, "v")),
            option("c", min_length=0, max_length=6000),
        ],
    )
    menu = interaction.UserCommand(name="Report this User!")

    assert not apply(client, good, menu).failures
    assert len(fake.count("create")) == 2


def test_character_total(client):
    fake = install(client)

    extra = {9: [100] * 3, 10: [10]}

    def sized(name, last, **kwargs):
        # A choice of 100 characters counts 200, its name and its value.
        options = [
            option(
                f"o{i:02}",
                choices=[
                    interaction.CommandOptionChoice(f"{j}" * size, f"{j}" * size)
                    for j, size in enumerate([100] * 4 if i < 9 else extra.get(i, []))
                ],
            )
            for i in range(20)
        ]
        options.append(option("z" * 10, description="x" * last))
        return with_options(name, options, **kwargs)

    base = 4 + 1 + 20 * 4 + 9 * 800 + 600 + 20 + 10
    fits = sized("fits", 8000 - base)
    over = sized("over", 8001 - base)
    # Only the longest text of a field counts.
    translated = sized(
        "tran", 8000 - base, description_localizations={"ko": "x", "ja": "y"}
    )
    longer = sized("long", 8000 - base, description_localizations={"ko": "xx"})
    result = apply(client, fits, over, translated, longer)

    assert fake.count("create") == ["fits", "tran"]
    assert [str(x.error).rsplit(" ", 1)[1] for x in result.failures] == [
        "8001.",
        "8001.",
    ]


def test_count_includes_what_stays_registered(client):
    remote = [payload(i, f"old{i}", type=2, description="") for i in range(14)]
    fake = install(client, *remote)
    new = [interaction.UserCommand(name=f"new{i}") for i in range(2)]

    result = apply(client, *new, policy=SyncCommand(delete=False))

    assert fake.count("create") == ["new0"]
    (failure,) = result.failures
    assert "15 commands of type USER, not 16" in str(failure.error)
    assert failure.item.local is new[1]


def test_count_ignores_what_is_deleted(client):
    remote = [payload(i, f"old{i}", type=3, description="") for i in range(15)]
    fake = install(client, guilds={GUILD_ID: remote})
    new = [interaction.ContextMenu(name=f"new{i}") for i in range(15)]

    result = apply(client, *new, scope=GUILD_ID)

    assert not result.failures
    assert len(fake.count("create", GUILD_ID)) == 15


def test_unchanged_command_is_not_checked(client):
    install(client, payload(1, "Old Name", options=[]))
    local = with_options("Old Name")
    local.description = "No description."

    (item,) = apply(client, local).items

    assert item.status is SyncStatus.unchanged


def test_direct_methods_refuse_bad_commands(client):
    fake = install(client)

    async def main():
        with pytest.raises(interaction.CommandLimitError):
            await client.register_command(command("Bad"))
        with pytest.raises(interaction.CommandLimitError):
            await client.overwrite_commands(
                [interaction.UserCommand(name=f"u{i}") for i in range(16)]
            )

    asyncio.run(main())
    assert fake.count("create") == []
    assert fake.count("overwrite") == []


def test_command_that_is_never_sent_can_be_added(client):
    @interaction.command(name="Not Sent", description="x" * 101)
    async def not_sent(ctx):
        pass

    client.add_interaction_command(not_sent, sync_command=False)

    assert client._interactions[0]["Not Sent"] is not_sent


def test_required_options_are_sent_first(client):
    fake = install(client)
    mixed = with_options(options=[option("a"), option("b", required=True)])

    apply(client, mixed)

    assert [x["name"] for x in fake.bodies[-1]["options"]] == ["b", "a"]
