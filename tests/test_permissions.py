"""The permission settings of commands, and the removal of the check decorators."""

import discord
import pytest
from discord import app_commands
from discord.ext import commands

import discord.ext.interaction as interaction
from discord.ext.interaction import permission
from discord.ext.interaction.application_command import from_payload
from discord.ext.interaction.enums import (
    ApplicationContextType as Context,
    ApplicationIntegrationType as Install,
)

from tests.fake_commands import command as fake_command, install, payload
from tests.helpers import GUILD_ID, run

PERMISSION_FIELDS = (
    "nsfw",
    "default_member_permissions",
    "contexts",
    "integration_types",
)
MANAGE = str(discord.Permissions(manage_messages=True).value)


async def callback(ctx):
    pass


def new_function():
    async def function(ctx):
        pass

    return function


# Every kind of command: its decorator factory.
FACTORIES = [interaction.command, interaction.user, interaction.message]


def all_permissions():
    return [
        permission.nsfw(),
        permission.has_permission(manage_messages=True),
        permission.context(private=False),
        permission.install(guild=False),
    ]


EXPECTED = {
    "nsfw": True,
    "default_member_permissions": MANAGE,
    "contexts": [0, 1],
    "integration_types": [1],
}


def sent(command):
    data = command.to_register_dict()
    return {key: data[key] for key in PERMISSION_FIELDS if key in data}


# Declaring
@pytest.mark.parametrize("factory", FACTORIES)
@pytest.mark.parametrize("where", ["above", "below", "arguments"])
def test_payload_of_each_way_to_declare(factory, where):
    func = new_function()
    if where == "arguments":
        command = factory(
            nsfw=True,
            default_member_permissions=discord.Permissions(manage_messages=True),
            contexts=[Context.BOT_DM, Context.GUILD],
            integration_types=[Install.USER_INSTALL],
        )(func)
    elif where == "below":
        for decorator in all_permissions():
            func = decorator(func)
        command = factory()(func)
    else:
        command = factory()(func)
        for decorator in all_permissions():
            assert decorator(command) is command

    assert sent(command) == EXPECTED


@pytest.mark.parametrize("factory", FACTORIES)
def test_nothing_is_sent_without_a_setting(factory):
    assert sent(factory()(new_function())) == {}


@pytest.mark.parametrize("above", [True, False])
def test_permissions_in_a_cog(client, above):
    class Cog:
        if above:

            @permission.guild_only()
            @interaction.command(name="ping")
            async def ping(self, ctx):
                pass

        else:

            @interaction.command(name="ping")
            @permission.guild_only()
            async def ping(self, ctx):
                pass

    cog = Cog()
    client.add_interaction_cog(cog)

    [registered] = client.get_interaction()
    assert registered is cog.ping
    assert sent(registered) == {"contexts": [0]}


@pytest.mark.parametrize(
    "decorator, expected",
    [
        (permission.nsfw(False), {"nsfw": False}),
        (permission.context(), {"contexts": [0, 1, 2]}),
        (permission.context(guild=False, private=False), {"contexts": [1]}),
        (permission.guild_only(), {"contexts": [0]}),
        (permission.install(), {"integration_types": [0, 1]}),
        (permission.install(user=False), {"integration_types": [0]}),
        (
            permission.has_permission(administrator=True),
            {"default_member_permissions": "8"},
        ),
        (
            permission.has_permission(ban_members=True, kick_members=True),
            {"default_member_permissions": "6"},
        ),
        (
            permission.has_permission(manage_messages=True, administrator=False),
            {"default_member_permissions": MANAGE},
        ),
    ],
)
def test_decorator_values(decorator, expected):
    assert sent(interaction.command()(decorator(new_function()))) == expected


@pytest.mark.parametrize(
    "value, expected",
    [
        (discord.Permissions.none(), "0"),
        (discord.Permissions(administrator=True), "8"),
        (0, "0"),
        (8, "8"),
        ("8", "8"),
    ],
)
def test_default_member_permissions_argument(value, expected):
    command = interaction.command(default_member_permissions=value)(new_function())
    assert sent(command) == {"default_member_permissions": expected}


@pytest.mark.parametrize(
    "arguments, error",
    [
        ({"default_member_permissions": True}, TypeError),
        ({"default_member_permissions": 1.5}, TypeError),
        ({"default_member_permissions": "ban_members"}, ValueError),
        ({"default_member_permissions": -1}, ValueError),
        ({"nsfw": "yes"}, TypeError),
        ({"contexts": []}, ValueError),
        ({"contexts": [3]}, ValueError),
        ({"integration_types": []}, ValueError),
        ({"integration_types": [2]}, ValueError),
    ],
)
def test_invalid_arguments(arguments, error):
    with pytest.raises(error):
        interaction.command(**arguments)(new_function())


@pytest.mark.parametrize(
    "make, error",
    [
        (lambda: permission.has_permission(fly=True), TypeError),
        (lambda: permission.has_permission(permissions=8), TypeError),
        (lambda: permission.has_permission(ban_members=1), TypeError),
        (lambda: permission.has_permission(), ValueError),
        (lambda: permission.has_permission(administrator=False), ValueError),
        (lambda: permission.context(guild=False, dm=False, private=False), ValueError),
        (lambda: permission.install(guild=False, user=False), ValueError),
        (lambda: permission.nsfw(1), TypeError),
    ],
)
def test_invalid_decorators(make, error):
    with pytest.raises(error):
        make()


DUPLICATES = [
    ("nsfw", True, permission.nsfw),
    (
        "default_member_permissions",
        8,
        lambda: permission.has_permission(administrator=True),
    ),
    ("contexts", [0], permission.guild_only),
    ("contexts", [0], permission.context),
    ("integration_types", [0], permission.install),
]


@pytest.mark.parametrize("field, value, decorator", DUPLICATES)
@pytest.mark.parametrize("above", [True, False])
def test_argument_and_decorator_for_one_field(field, value, decorator, above):
    with pytest.raises(TypeError, match=f"{field} is set more than once"):
        make = interaction.command(**{field: value})
        if above:
            decorator()(make(new_function()))
        else:
            make(decorator()(new_function()))


@pytest.mark.parametrize(
    "first, second",
    [
        (permission.nsfw, permission.nsfw),
        (permission.guild_only, permission.context),
        (permission.install, permission.install),
    ],
)
@pytest.mark.parametrize("places", ["below", "above", "both"])
def test_decorator_twice_for_one_field(first, second, places):
    with pytest.raises(TypeError, match="more than once"):
        if places == "below":
            second()(first()(new_function()))
        elif places == "above":
            second()(first()(interaction.command()(new_function())))
        else:
            second()(interaction.command()(first()(new_function())))


# Only top-level commands
def parent_command():
    return interaction.command(name="top")(new_function())


def parent_group():
    return parent_command().subcommand_group(name="group")(new_function())


@pytest.mark.parametrize(
    "parent, method",
    [
        (parent_command, "subcommand"),
        (parent_command, "subcommand_group"),
        (parent_group, "subcommand"),
    ],
)
@pytest.mark.parametrize("above", [True, False])
def test_not_on_subcommands_and_groups(parent, method, above):
    with pytest.raises(TypeError, match="top-level command"):
        make = getattr(parent(), method)(name="child")
        if above:
            permission.guild_only()(make(new_function()))
        else:
            make(permission.guild_only()(new_function()))


@pytest.mark.parametrize("above", [True, False])
def test_not_on_component_handlers(above):
    make = interaction.detect_component(custom_id="button")
    with pytest.raises(TypeError, match="top-level command"):
        if above:
            permission.guild_only()(make(new_function()))
        else:
            make(permission.guild_only()(new_function()))


@pytest.mark.parametrize(
    "target", [type("Cog", (), {}), commands.Command(new_function(), name="ping")]
)
def test_only_on_commands_and_functions(target):
    with pytest.raises(TypeError):
        permission.nsfw()(target)


@pytest.mark.parametrize("name", ["subcommand", "subcommand_group"])
def test_subcommands_have_no_permission_arguments(name):
    with pytest.raises(TypeError):
        getattr(parent_command(), name)(nsfw=True)(new_function())


# Guild commands
@pytest.mark.parametrize(
    "decorator, expected",
    [
        (permission.guild_only(), {}),
        (permission.context(dm=False, private=False), {}),
        (permission.nsfw(), {"nsfw": True}),
        (
            permission.has_permission(manage_messages=True),
            {"default_member_permissions": MANAGE},
        ),
    ],
)
def test_guild_payload(decorator, expected):
    command = decorator(interaction.command(name="ping")(new_function()))
    data = command.to_guild_register_dict()
    assert {key: data[key] for key in PERMISSION_FIELDS if key in data} == expected
    assert data["name"] == "ping"


@pytest.mark.parametrize(
    "decorator",
    [
        permission.context(),
        permission.context(private=False),
        permission.context(dm=False),
        permission.context(guild=False),
        permission.install(),
        permission.install(user=False),
    ],
)
def test_guild_command_rejects_global_settings(client, decorator):
    fake = install(client)
    command = decorator(interaction.command(name="ping")(new_function()))

    with pytest.raises(TypeError, match="guild command"):
        command.to_guild_register_dict()
    with pytest.raises(TypeError, match="guild command"):
        run(client, client.register_command(command, scope=GUILD_ID))
    assert fake.writes == []


def test_guild_registration_does_not_send_contexts(client):
    fake = install(client)
    command = interaction.command(name="ping", contexts=[0])(new_function())

    run(client, client.register_command(command, scope=GUILD_ID))

    assert fake.count("create", GUILD_ID) == ["ping"]
    assert "contexts" not in fake.bodies[-1]


def test_fetched_command_can_be_used_in_a_guild():
    """Discord's own data is not a setting of the developer: dropped, not refused."""
    fetched = from_payload(payload(1, "ping", integration_types=[0], contexts=[0, 1]))
    data = fetched.to_guild_register_dict()
    assert "contexts" not in data and "integration_types" not in data


# Comparison with Discord
DISCORD_DEFAULTS = {
    "default_member_permissions": None,
    "nsfw": False,
    "contexts": None,
    "integration_types": [0],
}


@pytest.mark.parametrize("command_type", [1, 2, 3])
def test_from_payload_reads_all_fields(command_type):
    command = from_payload(
        payload(
            1,
            "ping",
            type=command_type,
            default_member_permissions="8",
            nsfw=True,
            contexts=[2, 0],
            integration_types=[1, 5],
        )
    )

    assert command.default_member_permissions == "8"
    assert command.nsfw is True
    assert command.contexts == [Context.PRIVATE_CHANNEL, Context.GUILD]
    # A value that is newer than this package is kept.
    assert command.integration_types == [Install.USER_INSTALL, 5]


def synchronize(client, fake, command):
    client.add_interaction_command(command, sync_command=False)
    result = run(client, client.apply_sync_commands())
    assert result.failures == []
    return fake.count("edit")


def test_discord_defaults_are_not_a_difference(client):
    fake = install(client, payload(1, "ping", **DISCORD_DEFAULTS))
    assert synchronize(client, fake, fake_command("ping")) == []


@pytest.mark.parametrize(
    "registered, local",
    [
        ({"contexts": [1, 0]}, {"contexts": [0, 1]}),
        ({"integration_types": [1, 0]}, {"integration_types": [0, 1]}),
        ({"integration_types": [0]}, {"integration_types": [0]}),
        ({"nsfw": True}, {"nsfw": True}),
        ({"nsfw": False}, {"nsfw": False}),
        ({"default_member_permissions": "0"}, {"default_member_permissions": 0}),
        # An edit cannot reset these, so leaving them out is not a difference.
        ({"contexts": [0]}, {}),
        ({"integration_types": [1]}, {}),
    ],
)
def test_same_settings_are_not_edited(client, registered, local):
    fake = install(client, payload(1, "ping", **{**DISCORD_DEFAULTS, **registered}))
    assert synchronize(client, fake, fake_command("ping", **local)) == []


@pytest.mark.parametrize(
    "registered, local, edited",
    [
        ({"nsfw": True}, {}, {"nsfw": False}),
        (
            {"default_member_permissions": "8"},
            {},
            {"default_member_permissions": None},
        ),
        ({"default_member_permissions": "0"}, {}, {"default_member_permissions": None}),
        ({}, {"default_member_permissions": 0}, {"default_member_permissions": "0"}),
        ({}, {"nsfw": True}, {"nsfw": True}),
        ({}, {"contexts": [0, 1, 2]}, {"contexts": [0, 1, 2]}),
        ({"contexts": [0]}, {"contexts": [0, 1]}, {"contexts": [0, 1]}),
        ({}, {"integration_types": [0, 1]}, {"integration_types": [0, 1]}),
    ],
)
def test_changed_settings_are_edited(client, registered, local, edited):
    fake = install(client, payload(1, "ping", **{**DISCORD_DEFAULTS, **registered}))

    assert synchronize(client, fake, fake_command("ping", **local)) == ["1"]
    body = fake.bodies[-1]
    assert {key: body[key] for key in edited} == edited
    # Then it is the same, so the next start does not edit again.
    run(client, client.apply_sync_commands())
    assert fake.count("edit") == ["1"]


def test_guild_copy_without_contexts_is_not_a_difference():
    remote = from_payload(payload(1, "ping", guild_id=str(GUILD_ID)))
    local = fake_command("ping", contexts=[0])
    assert local == remote and remote == local


# can_run is the only common condition
def test_can_run_allows_by_default(client):
    assert run(client, client.can_run(None)) is True


# Decorators of discord.py would be ignored, so they are refused.
FOREIGN = [
    commands.check(lambda ctx: False),
    commands.has_role(1),
    commands.is_owner(),
    app_commands.check(lambda i: False),
    app_commands.default_permissions(administrator=True),
    app_commands.guild_only(),
    app_commands.allowed_contexts(guilds=True),
    app_commands.allowed_installs(guilds=True),
]


@pytest.mark.parametrize("foreign", FOREIGN)
@pytest.mark.parametrize("above", [True, False])
@pytest.mark.parametrize(
    "factory", [*FACTORIES, lambda: interaction.detect_component(custom_id="x")]
)
def test_check_decorators_of_discord_py_are_refused(foreign, above, factory):
    with pytest.raises(TypeError, match="(?i)check"):
        if above:
            foreign(factory()(new_function()))
        else:
            factory()(foreign(new_function()))


@pytest.mark.parametrize("method", ["subcommand", "subcommand_group"])
@pytest.mark.parametrize("above", [True, False])
def test_check_decorators_on_subcommands_are_refused(method, above):
    foreign = commands.check(lambda ctx: False)
    make = getattr(parent_command(), method)(name="child")
    with pytest.raises(TypeError, match="check"):
        if above:
            foreign(make(new_function()))
        else:
            make(foreign(new_function()))


# Removed names
REMOVED = [
    "check",
    "check_any",
    "CheckFailure",
    "has_role",
    "has_any_role",
    "bot_has_role",
    "bot_has_any_role",
    "has_permissions",
    "bot_has_permissions",
    "has_guild_permissions",
    "bot_has_guild_permissions",
    "dm_only",
    "guild_only",
    "is_owner",
    "is_nsfw",
    "checks",
    # They came along with ``from .checks import *``.
    "discord",
    "functools",
    "inspect",
    "Callable",
    "BaseCommand",
    "CommandError",
    "MissingPermissions",
    "NoPrivateMessage",
    "NotOwner",
]

OWN_ERRORS = [
    "CommandRegistrationError",
    "CommandNotFound",
    "ExtensionFailed",
    "ExtensionNotLoaded",
    "ExtensionNotFound",
    "ExtensionAlreadyLoaded",
    "NoEntryPointError",
]


@pytest.mark.parametrize("name", REMOVED)
def test_removed_name_is_not_importable(name):
    with pytest.raises(ImportError):
        exec(f"from discord.ext.interaction import {name}", {})


def test_checks_module_is_gone():
    with pytest.raises(ModuleNotFoundError):
        exec("import discord.ext.interaction.checks", {})


def test_no_error_of_discord_ext_commands_is_re_exported():
    exported = set(commands.errors.__all__) & set(vars(interaction))
    assert exported == set(OWN_ERRORS)


@pytest.mark.parametrize("name", OWN_ERRORS)
def test_own_errors_are_exported(name):
    error = getattr(interaction, name)
    assert error is getattr(interaction.errors, name)
    assert error is not getattr(commands, name)
    assert issubclass(error, getattr(commands, name))
    assert name in interaction.errors.__all__


@pytest.mark.parametrize(
    "factory", [*FACTORIES, lambda **kw: parent_command().subcommand(**kw)]
)
def test_checks_argument_is_gone(factory):
    with pytest.raises(TypeError):
        factory(checks=[])(new_function())


def test_client_has_no_check_events_or_lists(client):
    assert not hasattr(client, "_checks")
    command = interaction.command()(new_function())
    assert not hasattr(command, "checks")
    assert not hasattr(command, "can_run")
