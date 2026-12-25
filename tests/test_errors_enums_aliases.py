"""Exceptions, enums, the alias tool and the package layout of 1.0."""

import importlib
import inspect
import pathlib
import subprocess
import sys
import types
import warnings

import discord
import pytest
from discord.ext import commands

from discord.ext import interaction
from discord.ext.interaction import errors, utils
from discord.ext.interaction.application_command import from_payload

ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.mark.parametrize(
    "name",
    [
        "ComponentPlacementError",
        "ComponentLimitError",
        "ComponentFieldError",
        "DuplicateComponentError",
        "MissingAttachmentError",
    ],
)
def test_component_errors(name):
    component = object()
    cls = getattr(interaction, name)
    error = cls("too many", path="components[0]", component=component)

    assert isinstance(error, interaction.ComponentError)
    assert isinstance(error, discord.DiscordException)
    assert isinstance(error, ValueError)
    assert error.message == "too many"
    assert error.path == "components[0]"
    assert error.component is component
    assert str(error) == "components[0]: too many"


def test_component_error_without_path():
    error = interaction.ComponentError(message="wrong")

    assert error.path is None
    assert error.component is None
    assert str(error) == "wrong"


def test_command_limit_error():
    error = interaction.CommandLimitError("too long")

    assert isinstance(error, discord.DiscordException)
    assert isinstance(error, ValueError)
    assert str(error) == "too long"


def test_extension_not_loaded():
    error = errors.ExtensionNotLoaded("cogs.general")

    assert interaction.ExtensionNotLoaded is errors.ExtensionNotLoaded
    assert isinstance(error, commands.ExtensionNotLoaded)
    assert error.name == "cogs.general"


@pytest.mark.parametrize(
    "name, members",
    [
        (
            "ApplicationCommandType",
            {"CHAT_INPUT": 1, "USER": 2, "MESSAGE": 3, "PRIMARY_ENTRY_POINT": 4},
        ),
        ("ApplicationContextType", {"GUILD": 0, "BOT_DM": 1, "PRIVATE_CHANNEL": 2}),
        ("ApplicationIntegrationType", {"GUILD_INSTALL": 0, "USER_INSTALL": 1}),
        ("ActivityHandler", {"APP_HANDLER": 1, "DISCORD_LAUNCH_ACTIVITY": 2}),
        ("CommandPermissionType", {"ROLE": 1, "USER": 2, "CHANNEL": 3}),
        ("MenuActionItemStyle", {"default": 1, "danger": 2, "link": 3}),
        (
            "ThumbnailSize",
            {
                "large_responsive": 0,
                "large": 1,
                "medium_responsive": 2,
                "medium": 3,
                "small": 4,
            },
        ),
    ],
)
def test_numeric_enums(name, members):
    enum = getattr(interaction, name)

    assert {x.name: x.value for x in enum} == members
    for member in enum:
        assert member == member.value
        assert utils.to_json(member) == str(member.value)


@pytest.mark.parametrize(
    "name, values",
    [
        ("SyncOperation", ["create", "edit", "delete", "unchanged"]),
        ("SyncStatus", ["applied", "skipped", "unchanged", "failed"]),
    ],
)
def test_sync_enums(name, values):
    assert [x.value for x in getattr(interaction, name)] == values


def test_entry_point_command_is_parsed_as_an_activity_command():
    command = from_payload(
        {"id": "1", "type": 4, "name": "launch", "description": "Open"}
    )

    assert type(command) is interaction.ActivityCommand
    assert command.type is interaction.ApplicationCommandType.PRIMARY_ENTRY_POINT
    assert command.type == 4
    assert command.to_register_dict()["type"] == 4


def assert_warned_here(record, line: int, old: str, new: str):
    assert record
    for item in record:
        assert item.category is DeprecationWarning
        assert (item.filename, item.lineno) == (__file__, line)
        assert str(item.message).startswith(f"{old} is deprecated")
        assert f"use {new} instead" in str(item.message)


def next_line() -> int:
    return inspect.currentframe().f_back.f_lineno + 1


def test_deprecated_method():
    class Client:
        def listener(self, name, *, flag=False):
            return "base", name, flag

        listen = utils.deprecated_method("listener", "listen")

    class Child(Client):
        def listener(self, name, *, flag=False):
            return "child", name, flag

    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        line = next_line()
        result = Child().listen("on_ready", flag=True)

    assert result == ("child", "on_ready", True)
    assert Client.listen.__name__ == "listen"
    assert_warned_here(record, line, "listen", "listener")


def test_deprecated_function():
    def message(name: str = None):
        """A decorator factory."""
        return lambda func: (name, func)

    context = utils.deprecated_function(message, "context")

    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        line = next_line()
        decorator = context(name="Report")

    assert decorator(len) == ("Report", len)
    assert context.__name__ == "context"
    assert context.__doc__ == message.__doc__
    assert_warned_here(record, line, "context", "message")


@pytest.mark.parametrize("is_package", [False, True])
def test_deprecated_class(monkeypatch, is_package):
    class ModalSubmitContext:
        pass

    module = types.ModuleType("alias_dummy")
    if is_package:
        module.__path__ = []
    module.ModalSubmitContext = ModalSubmitContext
    module.__getattr__ = utils.deprecated_class_getattr(
        "alias_dummy", {"ModalContext": "ModalSubmitContext"}
    )
    monkeypatch.setitem(sys.modules, "alias_dummy", module)

    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        line = next_line()
        old = module.ModalContext
    assert_warned_here(record, line, "ModalContext", "ModalSubmitContext")

    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        line = next_line()
        from alias_dummy import ModalContext
    assert_warned_here(record, line, "ModalContext", "ModalSubmitContext")

    assert old is ModalContext is ModalSubmitContext

    class Sub(old):
        pass

    assert isinstance(Sub(), ModalSubmitContext)
    with pytest.raises(AttributeError, match="has no attribute 'Missing'"):
        module.Missing


PRIVATE_MODULES = sorted(
    path.stem
    for path in pathlib.Path(interaction.__file__).parent.glob("_*.py")
    if path.stem not in ("__init__", "_types")
)


@pytest.mark.parametrize("name", PRIVATE_MODULES)
def test_private_modules_export_nothing(name):
    module = importlib.import_module(f"discord.ext.interaction.{name}")

    assert module.__all__ == []


# The names of the modules of 0.6.2 that are split or renamed, without the removed ones.
OLD_PATHS = {
    "commands": """Mentionable CommandOptionChoice CommandOption ApplicationSubcommand
        ApplicationSubcommandGroup ApplicationCommand SlashCommand UserCommand
        ContextMenu command_types from_payload option""",
    "components": """Components SelectOption ActionRow Button Selection TextInput
        from_payload DetectComponent detect_component""",
    "core": """BaseCore SubCommand SubCommandGroup BaseCommand Command MemberCommand
        ContextMenuCommand decorator_command_types command user context
        get_signature_option""",
    "interaction": """InteractionContext ModalPossible BaseApplicationContext
        SubcommandContext ApplicationContext ComponentsContext AutocompleteContext""",
}


@pytest.mark.parametrize("name", OLD_PATHS)
def test_import_paths_of_0_6_2(name):
    module = importlib.import_module(f"discord.ext.interaction.{name}")

    assert getattr(interaction, name) is module
    for x in OLD_PATHS[name].split():
        assert getattr(interaction, x, getattr(module, x)) is getattr(module, x), x


def test_old_context_name_in_its_old_module():
    module = importlib.import_module("discord.ext.interaction.interaction")

    with pytest.warns(DeprecationWarning, match="ModalContext is deprecated"):
        assert module.ModalContext is interaction.ModalSubmitContext


def test_package_exports_every_name_in_all():
    modules = [
        value
        for value in vars(interaction).values()
        if isinstance(value, types.ModuleType)
        and value.__name__.startswith("discord.ext.interaction.")
        and value.__name__.rsplit(".", 1)[1]
        not in ("permission", "_types", "aiohttp_interactions")
    ]

    assert len(modules) > 20
    for module in modules:
        for name in module.__all__:
            assert getattr(interaction, name) is getattr(module, name), name


def test_permission_stays_a_module():
    assert isinstance(interaction.permission, types.ModuleType)


def test_package_does_not_import_the_http_adapter():
    # A fresh interpreter: other tests import the module by its path.
    code = (
        "import sys, tests.conftest; "
        "print('discord.ext.interaction.aiohttp_interactions' in sys.modules)"
    )
    result = subprocess.run(
        [sys.executable, "-B", "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )

    assert result.stdout.strip() == "False"
