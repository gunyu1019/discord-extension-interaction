"""Extensions, Cogs, listeners and client events."""

import asyncio
import itertools
import sys
import textwrap

import discord
import pytest
from discord.ext import commands

import discord.ext.interaction as interaction
from tests.helpers import (
    feed,
    make_interaction,
    make_message,
    run,
    settle,
)
from tests.test_receiving import prepare

Type = discord.InteractionType

_packages = itertools.count()

HEADER = "from discord.ext import interaction\n"


@pytest.fixture
def package(tmp_path, monkeypatch):
    """Writes the files of a new importable package and returns its name."""
    created = []
    monkeypatch.syspath_prepend(str(tmp_path))

    def make(files: dict, on_path: bool = True) -> str:
        name = f"ext_{next(_packages)}"
        created.append(name)
        root = tmp_path if on_path else tmp_path / "elsewhere"
        folder = root / name
        folder.mkdir(parents=True)
        for filename, source in files.items():
            path = folder / filename
            path.parent.mkdir(exist_ok=True)
            path.write_text(HEADER + textwrap.dedent(source), encoding="utf-8")
        return name

    make.directory = tmp_path / "elsewhere"
    yield make
    for module in list(sys.modules):
        if module.split(".")[0] in created:
            del sys.modules[module]


def registered(client):
    return (
        sorted(x.name for x in client.get_interaction()),
        sorted(client.get_detect_component()),
        sorted(client.extra_events),
        len(client._multiple_setup_hook),
        len(client.cog),
    )


EMPTY = ([], [], [], 0, 0)

EVERYTHING = """
    class Cog:
        @interaction.command()
        async def cog_command(self, ctx):
            pass

        @interaction.detect_component(custom_id="cog_button")
        async def button(self, ctx):
            pass

        @interaction.listener()
        async def on_components(self, ctx):
            pass


    @interaction.command()
    async def plain_command(ctx):
        pass


    @interaction.detect_component(custom_id="plain_button")
    async def plain_button(ctx):
        pass


    async def on_modal(ctx):
        pass


    def register(client, sync_command=False):
        client.add_interaction_cog(Cog())
        client.add_interaction_command(plain_command, sync_command=sync_command)
        client.add_detect_component(plain_button)
        client.add_listener(on_modal)
        client.add_setup_hook(on_modal)
    """


def cog_source(name):
    return f"""
        class Cog:
            @interaction.command()
            async def {name}(self, ctx):
                pass

        def setup(client):
            client.add_interaction_cog(Cog())
        """


# load_extensions
def test_b38_load_extensions_skips_init_and_sorts(client, package, monkeypatch):
    order = """
        def setup(client, order):
            order.append(__name__.rsplit(".", 1)[1])
        """
    name = package({"__init__.py": "", "c.py": order, "a.py": order, "b.py": order})
    loaded = []
    monkeypatch.chdir(package.directory.parent)

    client.load_extensions(name, order=loaded)

    assert loaded == ["a", "b", "c"]


def test_b38_load_extensions_of_a_nested_package(client, package):
    name = package(
        {"__init__.py": "", "sub/__init__.py": "", "sub/a.py": cog_source("a")}
    )

    client.load_extensions(f"{name}.sub")

    assert registered(client)[0] == ["a"]


@pytest.mark.parametrize("init", [True, False])
def test_b38_load_extensions_from_a_directory_off_the_path(client, package, init):
    files = {
        "a.py": "from .b import value\ndef setup(client, seen): seen.append(value)\n"
    }
    files["b.py"] = "value = 1\ndef setup(client, seen): seen.append(2)\n"
    if init:
        files["__init__.py"] = ""
    name = package(files, on_path=False)
    seen = []

    client.load_extensions(name, str(package.directory), seen=seen)

    assert seen == [1, 2]


def test_load_extensions_of_a_missing_package(client):
    with pytest.raises(interaction.ExtensionNotFound):
        client.load_extensions("no_such_package_here")


def test_load_extensions_stops_at_the_first_failure(client, package):
    name = package(
        {
            "a.py": cog_source("a"),
            "b.py": "def setup(client): raise ValueError\n",
            "c.py": cog_source("c"),
        }
    )

    with pytest.raises(interaction.ExtensionFailed):
        client.load_extensions(name)

    assert registered(client)[0] == ["a"]
    with pytest.raises(interaction.ExtensionAlreadyLoaded):
        client.load_extension(f"{name}.a")


# A failing setup
def test_b39_failed_setup_undoes_everything(client, package):
    source = EVERYTHING + """
    def setup(client):
        register(client)
        raise ValueError("broken")
    """
    name = package({"a.py": source})

    with pytest.raises(interaction.ExtensionFailed) as caught:
        client.load_extension(f"{name}.a")

    assert isinstance(caught.value.__cause__, ValueError)
    assert caught.value.original is caught.value.__cause__
    assert registered(client) == EMPTY
    assert f"{name}.a" not in sys.modules


def test_failed_import_keeps_the_cause(client, package):
    name = package({"a.py": "raise ValueError\n"})

    with pytest.raises(interaction.ExtensionFailed) as caught:
        client.load_extension(f"{name}.a")

    assert isinstance(caught.value.__cause__, ValueError)


def test_b39_failed_setup_removes_submodules(client, package):
    source = "def setup(client):\n    from . import helper\n    raise ValueError\n"
    name = package({"ext/__init__.py": source, "ext/helper.py": ""})

    with pytest.raises(interaction.ExtensionFailed):
        client.load_extension(f"{name}.ext")

    assert f"{name}.ext" not in sys.modules
    assert f"{name}.ext.helper" not in sys.modules


def test_b39_failing_undo_does_not_stop_the_others(client, package):
    source = EVERYTHING + """
    def broken():
        raise RuntimeError

    def setup(client):
        register(client)
        client._record_registration(broken)
        raise ValueError
    """
    name = package({"a.py": source})

    with pytest.raises(interaction.ExtensionFailed) as caught:
        client.load_extension(f"{name}.a")

    assert isinstance(caught.value.__cause__, ValueError)
    assert registered(client) == EMPTY


def test_b39_failure_undoes_nested_extensions(client, package):
    outer = """
        def setup(client):
            client.load_extension(__package__ + ".inner")
            raise ValueError
        """
    name = package({"inner.py": cog_source("inner"), "outer.py": outer})

    with pytest.raises(interaction.ExtensionFailed):
        client.load_extension(f"{name}.outer")

    assert registered(client) == EMPTY
    assert f"{name}.inner" not in sys.modules
    client.load_extension(f"{name}.inner")


def test_b39_nested_failure_can_be_handled_by_setup(client, package):
    outer = """
        class Cog:
            @interaction.command()
            async def outer(self, ctx):
                pass

        def setup(client):
            try:
                client.load_extension(__package__ + ".inner")
            except interaction.ExtensionFailed:
                pass
            client.add_interaction_cog(Cog())
        """
    inner = EVERYTHING + """
    def setup(client):
        register(client)
        raise ValueError
    """
    name = package({"inner.py": inner, "outer.py": outer})

    client.load_extension(f"{name}.outer")

    assert registered(client) == (["outer"], [], [], 0, 1)


def test_extension_that_loads_itself(client, package):
    name = package({"a.py": "def setup(client): client.load_extension(__name__)\n"})

    with pytest.raises(interaction.ExtensionFailed) as caught:
        client.load_extension(f"{name}.a")

    assert isinstance(caught.value.__cause__, interaction.ExtensionAlreadyLoaded)


@pytest.mark.parametrize("ready", [False, True])
def test_b39_failed_setup_withdraws_the_queued_sync(client, package, ready):
    source = EVERYTHING + """
    def setup(client):
        register(client, sync_command=True)
        raise ValueError
    """
    name = package({"a.py": source})

    async def main():
        if ready:
            client._ready.set()
        with pytest.raises(interaction.ExtensionFailed):
            client.load_extension(f"{name}.a")
        client._ready.set()
        client.dispatch("ready")
        await settle()

    # The ``client`` fixture fails on every HTTP request.
    run(client, main())
    assert client.event_errors == []


def test_registrations_after_setup_are_not_recorded(client, package):
    """What T50 will undo: only what ``setup`` registered."""
    name = package({"a.py": cog_source("a")})
    client.load_extension(f"{name}.a")

    async def later(ctx):
        pass

    client.add_listener(later, "on_modal")
    client._remove_extension(f"{name}.a")

    assert registered(client) == ([], [], ["on_modal"], 0, 0)
    assert f"{name}.a" not in sys.modules
    client.load_extension(f"{name}.a")


# add_interaction_cog
def test_cog_class_is_rejected(client):
    class Cog:
        @interaction.command()
        async def ping(self, ctx):
            pass

    with pytest.raises(TypeError):
        client.add_interaction_cog(Cog)

    assert registered(client) == EMPTY


def test_failing_cog_item_undoes_the_others(client):
    @interaction.command(name="b")
    async def taken(ctx):
        pass

    client.add_interaction_command(taken, sync_command=False)

    class Cog:
        @interaction.command(name="a")
        async def a(self, ctx):
            pass

        @interaction.detect_component(custom_id="button")
        async def a_button(self, ctx):
            pass

        @interaction.listener()
        async def on_modal(self, ctx):
            pass

        @interaction.command(name="b")
        async def z(self, ctx):
            pass

    with pytest.raises(interaction.CommandRegistrationError):
        client.add_interaction_cog(Cog())

    assert registered(client) == (["b"], [], [], 0, 0)


def test_cog_properties_are_not_evaluated(client):
    class Cog:
        @property
        def broken(self):
            raise AssertionError("evaluated")

        @interaction.command()
        async def ping(self, ctx):
            pass

    client.add_interaction_cog(Cog())

    assert registered(client)[0] == ["ping"]


def test_cog_listeners_of_static_and_class_methods(client):
    class Cog:
        @interaction.listener()
        @staticmethod
        async def on_static(ctx):
            pass

        @classmethod
        @interaction.listener()
        async def on_class(cls, ctx):
            pass

    client.add_interaction_cog(Cog())

    assert registered(client)[2] == ["on_class", "on_static"]


class ReversedBot(commands.Bot, interaction.Client):
    pass


def make_bot(cls):
    options = {"intents": discord.Intents.default()}
    if issubclass(cls, commands.Bot):
        options.update(command_prefix="!", help_command=None)
    return cls(**options)


class ListenerCog:
    @interaction.listener()
    async def on_modal(self, ctx):
        pass


BOTS = [interaction.Client, ReversedBot]


@pytest.mark.parametrize("cls", BOTS)
def test_removing_a_cog_removes_its_listeners(cls):
    client = make_bot(cls)
    client.add_listener(on_modal)
    client.add_interaction_cog(ListenerCog())
    assert len(client.extra_events["on_modal"]) == 2

    client.remove_interaction_cog("ListenerCog")

    assert client.extra_events["on_modal"] == [on_modal]


@pytest.mark.parametrize("cls", BOTS)
def test_failed_cog_leaves_no_listener(cls):
    @interaction.command(name="taken")
    async def taken(ctx):
        pass

    class Cog(ListenerCog):
        # Registered after the listener.
        @interaction.command(name="taken")
        async def z_taken(self, ctx):
            pass

    client = make_bot(cls)
    client.add_interaction_command(taken, sync_command=False)

    with pytest.raises(interaction.CommandRegistrationError):
        client.add_interaction_cog(Cog())

    assert not client.extra_events.get("on_modal")


@pytest.mark.parametrize("cls", BOTS)
def test_overridden_add_listener_sees_the_listeners_of_a_cog(cls):
    seen = []

    class Client(cls):
        def add_listener(self, func, name=None):
            seen.append(name)
            super().add_listener(func, name)

    client = make_bot(Client)
    client.add_interaction_cog(ListenerCog())
    assert seen == ["on_modal"]

    client.remove_interaction_cog("ListenerCog")
    assert not client.extra_events.get("on_modal")


class Shared:
    def __init__(self):
        self.calls = []

    @interaction.command()
    async def ping(self, ctx):
        self.calls.append("ping")

    @interaction.command()
    async def top(self, ctx):
        pass

    @top.subcommand()
    async def sub(self, ctx, value: int):
        self.calls.append(("sub", value))

    @top.subcommand_group()
    async def group(self, ctx):
        pass

    @group.subcommand()
    async def nested(self, ctx):
        self.calls.append("nested")

    @interaction.detect_component(custom_id="button")
    async def button(self, ctx):
        self.calls.append("button")


def use(client):
    sub = {
        "type": 1,
        "name": "sub",
        "options": [{"type": 4, "name": "value", "value": 1}],
    }
    nested = {"type": 2, "name": "group", "options": [{"type": 1, "name": "nested"}]}
    command = {"id": "1", "type": 1}
    for type, data, extra in (
        (Type.application_command, {**command, "name": "ping"}, {}),
        (Type.application_command, {**command, "name": "top", "options": [sub]}, {}),
        (Type.application_command, {**command, "name": "top", "options": [nested]}, {}),
        (
            Type.component,
            {"custom_id": "button", "component_type": 2},
            {"message": make_message()},
        ),
    ):
        run(
            client,
            feed(client, "INTERACTION_CREATE", make_interaction(type, data, **extra)),
        )


@pytest.mark.parametrize("instances", [1, 2])
def test_cog_shared_between_clients(client, instances):
    other = prepare(interaction.Client(intents=discord.Intents.default()))
    first = Shared()
    second = first if instances == 1 else Shared()
    client.add_interaction_cog(first)
    other.add_interaction_cog(second)
    expected = ["ping", ("sub", 1), "nested", "button"]

    use(client)
    assert first.calls == expected
    if instances == 2:
        assert second.calls == []
    first.calls.clear()
    use(other)
    assert second.calls == expected
    assert client.event_errors == other.event_errors == []


def test_cog_attributes_are_the_registered_copies(client):
    cog = Shared()
    client.add_interaction_cog(cog)

    assert cog.ping in client.get_interaction()
    assert cog.ping.cog is cog
    assert cog.sub is cog.top.options[0]
    assert cog.nested is cog.group.options[0]
    assert cog.sub.parents is cog.top is cog.sub.top_parents
    assert cog.nested.top_parents is cog.top
    assert Shared.ping.cog is None and Shared.button.cog is None
    client.remove_detect_component("button", cog.button)
    assert "button" not in client.get_detect_component()


# Listeners and setup hooks
class Listeners:
    async def on_modal(self, ctx):
        pass


async def on_modal(ctx):
    pass


@pytest.mark.parametrize("func", [on_modal, Listeners().on_modal], ids=["def", "bound"])
def test_b40_remove_listener_without_a_name(client, func):
    client.add_listener(func)

    client.remove_listener(func)

    assert not client.extra_events.get("on_modal")


def test_b40_remove_listener_of_a_bound_method_again_accessed(client):
    owner = Listeners()
    client.add_listener(owner.on_modal)

    client.remove_listener(owner.on_modal)

    assert not client.extra_events.get("on_modal")


def test_b41_remove_setup_hook(client):
    client.add_setup_hook(on_modal)

    client.remove_setup_hook(on_modal)

    assert client._multiple_setup_hook == []


# Events of specification 13
EVENTS = [
    "interaction_command",
    "command_complete",
    "interaction_command_error",
    "components",
    "component_complete",
    "component_error",
    "component_permission_error",
    "components_cancelled",
    "autocomplete",
    "modal",
    "interaction_message",
]


async def trigger(client, event):
    """Do what makes the client dispatch ``event``."""

    async def callback(ctx):
        if event.endswith("_error") and event != "component_permission_error":
            raise ValueError

    if "command" in event:
        client.add_interaction_command(
            interaction.command(name="ping")(callback), sync_command=False
        )
        type, data, extra = (
            Type.application_command,
            {"id": "1", "name": "ping", "type": 1},
            {},
        )
    elif event.startswith("component"):
        if event != "components_cancelled":
            client.add_detect_component(
                interaction.detect_component(custom_id="button")(callback)
            )
        if event == "component_permission_error":

            async def deny(ctx):
                return False

            client.can_run = deny
        type, data = Type.component, {"custom_id": "button", "component_type": 2}
        extra = {"message": make_message()}
    elif event == "autocomplete":
        type, data, extra = (
            Type.autocomplete,
            {"id": "1", "name": "ping", "type": 1},
            {},
        )
    elif event == "modal":
        type, data, extra = Type.modal_submit, {"custom_id": "m", "components": []}, {}
    else:
        await feed(client, "MESSAGE_CREATE", make_message())
        return
    await feed(client, "INTERACTION_CREATE", make_interaction(type, data, **extra))


@pytest.mark.parametrize("how", ["listen", "cog", "event", "wait_for"])
@pytest.mark.parametrize("event", EVENTS)
def test_every_event_is_received_every_way(client, event, how):
    received = []

    async def listener(*args):
        received.append(args)

    listener.__name__ = "on_" + event

    async def main():
        waiting = None
        if how == "listen":
            client.listener()(listener)
        elif how == "event":
            client.event(listener)
        elif how == "cog":

            class Cog:
                handler = staticmethod(interaction.listener("on_" + event)(listener))

            client.add_interaction_cog(Cog())
        else:
            waiting = asyncio.ensure_future(client.wait_for(event, timeout=1))
            await asyncio.sleep(0)
        if event in ("interaction_command_error", "component_error"):
            # The error of a command or a component also reaches on_error.
            with pytest.raises(ValueError):
                await trigger(client, event)
        else:
            await trigger(client, event)
        if waiting is not None:
            received.append(await waiting)

    run(client, main())
    assert len(received) == 1
