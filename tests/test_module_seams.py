"""The internal connection points between the modules of the package."""

import asyncio
import copy

import discord
import pytest
from discord.ext import commands

import discord.ext.interaction as interaction
from discord.ext.interaction import components as components_module
from discord.ext.interaction.client import ClientBase
from discord.ext.interaction.components import (
    Components,
    component_from_payload,
    components_to_payload,
    from_payload,
)
from discord.ext.interaction.interaction import create_context
from discord.ext.interaction.message import Message
from tests.helpers import (
    USER_ID,
    feed,
    make_autocomplete_interaction,
    make_bot_user,
    make_component_interaction,
    make_guild,
    make_interaction,
    make_member,
    make_message,
    make_modal_interaction,
    make_user,
    run,
    settle,
)

UNKNOWN = {"type": 99, "id": 7, "text": "from the future"}
ROW = {
    "type": 1,
    "components": [
        {
            "type": 3,
            "custom_id": "select",
            "disabled": True,
            "min_values": 1,
            "max_values": 1,
            "options": [{"label": "one", "value": "1", "default": False}],
        }
    ],
}


class MixedBot(ClientBase, commands.Bot):
    pass


class ReversedBot(commands.Bot, interaction.Client):
    pass


def make_client(cls):
    options = {"intents": discord.Intents.default()}
    if issubclass(cls, commands.Bot):
        options.update(command_prefix="!", help_command=None)
    client = cls(**options)
    client.event_errors = []
    client._connection.user = discord.ClientUser(
        state=client._connection, data=make_bot_user()
    )
    return client


@pytest.fixture
def registry(monkeypatch):
    """Undo the registration of component classes a test defines."""
    types = dict(components_module._COMPONENT_TYPES)
    monkeypatch.setattr(components_module, "_COMPONENT_TYPES", types)
    return types


@pytest.fixture
def future_component(registry):
    """A component of a type that discord.py does not know."""

    class Future(Components):
        TYPE = 99

        def __init__(self, text):
            super().__init__(components_type=99)
            self.text = text

        def to_dict(self):
            return {"type": 99, "text": self.text}

        @classmethod
        def from_dict(cls, payload):
            return cls(payload["text"])

    return Future


def collect(client, event):
    received = []

    async def listener(value):
        received.append(value)

    client.add_listener(listener, "on_" + event)
    return received


# (a) Raw payload
@pytest.mark.parametrize(
    "cls",
    [interaction.Client, interaction.AutoShardedClient, MixedBot, ReversedBot],
)
def test_each_context_gets_its_own_payload(cls):
    client = make_client(cls)
    received = collect(client, "modal")
    payloads = [
        make_modal_interaction(id=str(number), custom_id=f"modal-{number}")
        for number in (1, 2)
    ]

    async def main():
        # Both are parsed before the handler of the first one runs.
        for payload in payloads:
            client._connection.parsers["INTERACTION_CREATE"](copy.deepcopy(payload))
        await settle()

    run(client, main())
    assert [ctx._payload for ctx in received] == payloads


@pytest.mark.parametrize(
    "event, payload",
    [
        ("modal", make_modal_interaction()),
        ("autocomplete", make_autocomplete_interaction()),
        ("components", make_component_interaction()),
    ],
)
def test_every_context_type_gets_the_payload(client, event, payload):
    received = collect(client, event)
    run(client, feed(client, "INTERACTION_CREATE", payload))

    assert [ctx._payload for ctx in received] == [payload]


def test_subcommand_contexts_share_the_payload(client):
    received = collect(client, "autocomplete")
    run(client, feed(client, "INTERACTION_CREATE", make_autocomplete_interaction()))

    [ctx] = received
    assert ctx.options["subcommand"]._payload is ctx._payload


def test_payload_is_what_discord_sent(client):
    # Reading a resolved member makes discord.py write into the payload.
    member = make_member()
    del member["user"]
    data = {
        "id": "1",
        "name": "cmd",
        "type": 1,
        "options": [{"type": 6, "name": "who", "value": str(USER_ID)}],
        "resolved": {
            "users": {str(USER_ID): make_user()},
            "members": {str(USER_ID): member},
        },
    }

    @interaction.command(name="cmd")
    async def cmd(ctx, who: discord.Member):
        pass

    client.add_interaction_command(cmd, sync_command=False)
    received = collect(client, "interaction_command")
    payload = make_interaction(2, data, guild=make_guild())
    run(client, feed(client, "INTERACTION_CREATE", payload))

    assert received[0]._payload == payload


def test_payload_survives_clear(client):
    received = collect(client, "modal")

    async def main():
        client.clear()
        client._connection.user = discord.ClientUser(
            state=client._connection, data=make_bot_user()
        )
        await feed(client, "INTERACTION_CREATE", make_modal_interaction())

    run(client, main())
    assert received[0]._payload == make_modal_interaction()


def test_event_without_a_parser_has_no_payload(client):
    received = collect(client, "modal")

    async def main():
        await feed(client, "INTERACTION_CREATE", make_modal_interaction(id="1"))
        # The same event again, now dispatched by something else than the parser.
        client.dispatch("interaction", received[0].interaction)
        await settle()

    run(client, main())
    assert [ctx._payload is None for ctx in received] == [False, True]
    assert received[1].custom_id == "modal"


def test_event_dispatched_during_the_parsing_does_not_take_the_payload(client):
    received = collect(client, "modal")
    other = discord.Interaction(
        data=make_modal_interaction(id="2", custom_id="other"),
        state=client._connection,
    )

    def check(value):
        if value is not other:
            client.dispatch("interaction", other)
        return False

    async def main():
        waiting = client.wait_for("interaction", check=check, timeout=0.01)
        await feed(client, "INTERACTION_CREATE", make_modal_interaction(id="1"))
        with pytest.raises(asyncio.TimeoutError):
            await waiting

    run(client, main())
    payloads = {ctx.custom_id: ctx._payload for ctx in received}
    assert payloads == {"other": None, "modal": make_modal_interaction(id="1")}


@pytest.mark.parametrize("how", ["listener", "check"])
def test_user_code_that_raises_does_not_mix_up_payloads(client, how):
    received = collect(client, "modal")
    errors = []

    async def on_error(event, *args, **kwargs):
        errors.append((event, args, kwargs))

    client.on_error = on_error

    async def on_interaction(value):
        raise ValueError

    def check(value):
        raise ValueError

    async def main():
        if how == "listener":
            client.add_listener(on_interaction)
        else:
            waiting = client.wait_for("interaction", check=check, timeout=1)
        for number in ("1", "2"):
            await feed(client, "INTERACTION_CREATE", make_modal_interaction(id=number))
        if how == "check":
            with pytest.raises(ValueError):
                await waiting

    run(client, main())
    assert [ctx._payload["id"] for ctx in received] == ["1", "2"]
    assert len(errors) == (2 if how == "listener" else 0)


def test_payload_of_a_failed_parse_is_forgotten(client):
    received = collect(client, "modal")
    valid = make_modal_interaction(id="1")
    broken = copy.deepcopy(valid)
    del broken["token"]

    async def main():
        with pytest.raises(KeyError):
            client._connection.parsers["INTERACTION_CREATE"](broken)
        value = discord.Interaction(data=valid, state=client._connection)
        client.dispatch("interaction", value)
        await settle()

    run(client, main())
    assert [ctx._payload for ctx in received] == [None]


def test_on_error_does_not_see_the_payload(client):
    errors = []

    async def on_error(event, *args, **kwargs):
        errors.append((event, len(args), kwargs))

    client.on_error = on_error
    payload = make_modal_interaction()
    payload["data"]["components"] = [{"type": 4, "value": "no custom_id"}]
    run(client, feed(client, "INTERACTION_CREATE", payload))

    assert errors == [("on_interaction", 1, {})]


def test_message_components_come_from_the_payload(client, future_component):
    received = collect(client, "interaction_message")
    raw = make_message(components=[UNKNOWN, ROW], referenced_message=None)
    run(client, feed(client, "MESSAGE_CREATE", raw))

    [message] = received
    assert [type(x) for x in message.components] == [
        future_component,
        interaction.ActionRow,
    ]
    assert components_to_payload(message.components[1:]) == [ROW]


def test_component_message_comes_from_the_payload(client, future_component):
    received = collect(client, "components")
    message = make_message(components=[UNKNOWN, ROW])
    payload = make_component_interaction(message=message)
    run(client, feed(client, "INTERACTION_CREATE", payload))

    assert type(received[0].message.components[0]) is future_component


def test_replied_message_comes_from_the_payload(client, future_component):
    received = collect(client, "interaction_message")
    replied = make_message(id="1", components=[UNKNOWN])
    raw = make_message(
        type=19,
        message_reference={"message_id": "1", "channel_id": replied["channel_id"]},
        referenced_message=replied,
    )
    run(client, feed(client, "MESSAGE_CREATE", raw))

    resolved = received[0].reference.resolved
    assert type(resolved.components[0]) is future_component


def test_message_without_a_payload(client, future_component):
    received = collect(client, "interaction_message")
    raw = make_message(components=[UNKNOWN, ROW])
    channel = discord.PartialMessageable(
        state=client._connection, id=int(raw["channel_id"])
    )

    async def main():
        client.dispatch(
            "message",
            discord.Message(state=client._connection, channel=channel, data=raw),
        )
        await settle()

    run(client, main())
    # discord.py has dropped the type it does not know.
    assert components_to_payload(received[0].components) == [ROW]


# Factory
@pytest.mark.parametrize(
    "payload, expected",
    [
        (
            make_interaction(2, {"id": "1", "name": "cmd", "type": 1}),
            interaction.ApplicationContext,
        ),
        (make_component_interaction(), interaction.ComponentsContext),
        (make_autocomplete_interaction(), interaction.AutocompleteContext),
        (make_modal_interaction(), interaction.ModalSubmitContext),
        (make_interaction(1, {}), None),
        (make_interaction(99, {}), None),
    ],
)
def test_create_context(client, payload, expected):
    async def main():
        value = discord.Interaction(data=payload, state=client._connection)
        return create_context(value, client), create_context(value, client, payload)

    plain, with_payload = run(client, main())
    if expected is None:
        assert plain is with_payload is None
        return
    assert type(plain) is type(with_payload) is expected
    assert plain._payload is None
    assert with_payload._payload is payload


# (b) Undo log
def make_command(name="ping"):
    @interaction.command(name=name)
    async def ping(ctx):
        pass

    return ping


def make_detect_component():
    @interaction.detect_component(custom_id="button")
    async def button(ctx):
        pass

    return button


async def listener_function(*args):
    pass


def registrations(client):
    """A copy of everything that can be registered."""
    return (
        [dict(x) for x in client._interactions],
        {k: list(v) for k, v in client.get_detect_component().items()},
        {k: list(v) for k, v in client.extra_events.items()},
        list(client._multiple_setup_hook),
        list(client.cog),
    )


@pytest.fixture
def undo_log(client):
    log = []
    client._record_registration = log.append
    return log


REGISTER = {
    "command": lambda client: client.add_interaction_command(
        make_command(), sync_command=False
    ),
    "component": lambda client: client.add_detect_component(make_detect_component()),
    "listener": lambda client: client.add_listener(listener_function, "on_event"),
    "setup hook": lambda client: client.add_setup_hook(listener_function),
    "cog": lambda client: client.add_interaction_cog(
        object(), name=f"cog {len(client.cog)}"
    ),
}


@pytest.mark.parametrize("kind", REGISTER)
def test_undo_removes_the_registration(client, undo_log, kind):
    before = registrations(client)
    REGISTER[kind](client)
    assert registrations(client) != before

    [undo] = undo_log
    undo()
    assert registrations(client) == before
    # It may already have been removed by the user.
    undo()
    assert registrations(client) == before


@pytest.mark.parametrize("kind", ["component", "listener", "setup hook", "cog"])
def test_undo_keeps_other_registrations_of_the_same_name(client, undo_log, kind):
    REGISTER[kind](client)
    before = registrations(client)
    REGISTER[kind](client)
    undo_log[-1]()

    assert registrations(client) == before


def test_undo_keeps_an_equal_command(client, undo_log):
    first, second = make_command(), make_command()
    assert first == second
    client.add_interaction_command(first, sync_command=False)
    client.delete_interaction(first, sync_command=False)
    client.add_interaction_command(second, sync_command=False)
    undo_log[0]()

    assert client.get_interaction() == [second]
    assert client.get_interaction()[0] is second


def test_undoing_a_cog_in_reverse_order(client, undo_log):
    class Cog:
        button = make_detect_component()

        @interaction.command(name="ping")
        async def ping(self, ctx):
            pass

        @interaction.listener()
        async def on_event(self):
            pass

    before = registrations(client)
    client.add_interaction_cog(Cog())
    # The cog, its scope, and the three items.
    assert len(undo_log) == 5
    for undo in reversed(undo_log):
        undo()

    assert registrations(client) == before


def test_undone_command_is_not_synced(client, undo_log):
    # The ``client`` fixture fails on every HTTP request.
    client.add_interaction_command(make_command(), sync_command=True)
    undo_log[0]()

    async def main():
        client._ready.set()
        client.dispatch("ready")
        await settle()

    run(client, main())
    assert client.event_errors == []


# (c) Synchronous component hook
def test_component_is_inspected_before_a_view_can_react():
    order, views = [], []

    class Client(interaction.Client):
        def _inspect_component(self, value):
            order.append(("inspect", views[0].is_finished()))
            return value.id

        async def _receive_component(self, ctx, inspected=None):
            order.append(("receive", inspected == ctx.id, views[0].is_finished()))

    class View(discord.ui.View):
        @discord.ui.button(custom_id="button")
        async def button(self, value, item):
            order.append("callback")
            self.stop()

    client = make_client(Client)

    async def main():
        views.append(View(timeout=None))
        client.add_view(views[0])
        await feed(client, "INTERACTION_CREATE", make_component_interaction())

    run(client, main())
    assert order == [("inspect", False), "callback", ("receive", True, True)]


def test_only_components_are_inspected(client):
    client._inspect_component = lambda value: pytest.fail("not a component")
    run(client, feed(client, "INTERACTION_CREATE", make_modal_interaction()))


# (d) Component types
def test_defining_a_type_registers_the_class(registry, future_component):
    assert registry[99] is future_component

    built = component_from_payload(UNKNOWN)
    assert type(built) is future_component
    assert built.text == UNKNOWN["text"]


def test_inheriting_a_type_does_not_replace_the_class(registry):
    class MyButton(interaction.Button):
        pass

    data = {"type": 2, "style": 1, "custom_id": "button"}
    assert MyButton.TYPE == 2
    assert type(component_from_payload(data)) is interaction.Button


def test_unknown_types_are_kept():
    row = {"type": 1, "components": [UNKNOWN]}
    for raw in (UNKNOWN, {}, row):
        assert components_to_payload([component_from_payload(raw)]) == [raw]
    assert type(component_from_payload(UNKNOWN)) is interaction.UnknownComponent


def test_containers_build_and_serialize_registered_children(future_component):
    raw = {"type": 1, "components": [{"type": 99, "text": "child"}]}
    [row] = from_payload([raw])

    assert type(row.components[0]) is future_component
    assert components_to_payload([row]) == [raw]


def test_action_row_keeps_both_ways():
    child = {"type": 2, "style": 1, "custom_id": "button"}
    raw = {"type": 1, "components": [child]}

    assert interaction.ActionRow.from_dict(raw).components == [child]
    row = interaction.ActionRow.from_payload(raw)
    assert row.to_dict()["components"] is row.components
    assert row.to_all_dict() == components_to_payload([row])[0]


def test_disabled_select_survives_a_round_trip():
    assert components_to_payload(from_payload([ROW])) == [ROW]


def test_modal_ignores_top_level_components_without_children(client, future_component):
    received = collect(client, "modal")
    payload = make_modal_interaction()
    payload["data"]["components"] = [
        UNKNOWN,
        {"type": 1, "components": [{"type": 4, "custom_id": "text", "value": "x"}]},
    ]
    run(client, feed(client, "INTERACTION_CREATE", payload))

    assert [x.custom_id for x in received[0].components] == ["text"]


def test_detect_component_is_still_importable_from_components():
    from discord.ext.interaction.components import DetectComponent, detect_component

    assert DetectComponent is interaction.DetectComponent
    assert detect_component is interaction.detect_component
    with pytest.raises(ImportError):
        from discord.ext.interaction.components import missing  # noqa: F401
