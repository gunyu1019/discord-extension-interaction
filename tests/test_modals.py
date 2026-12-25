"""Modal inputs and the handlers of submitted modals (specification 13-2)."""

import asyncio
import logging
import re
import sys

import discord
import pytest
from discord.ext import commands

import discord.ext.interaction as interaction
from discord.ext.interaction.components import component_from_payload, from_payload
from tests.helpers import (
    feed,
    make_interaction,
    make_modal_interaction,
    make_user,
    record_http,
    run as run_client,
)

SELECTS = {
    3: "Selection",
    5: "UserSelection",
    6: "RoleSelection",
    7: "MentionableSelection",
    8: "ChannelSelection",
}


def run(client, coro):
    # Most waiters here have no timeout of their own.
    return run_client(client, asyncio.wait_for(coro, 5))


async def submit(client, custom_id="modal", user=None, inputs=None):
    extra = {}
    if user is not None:
        extra["user"] = make_user(id=str(user))
    await feed(
        client,
        "INTERACTION_CREATE",
        make_modal_interaction(inputs, custom_id=custom_id, **extra),
    )


def submitted(component: dict) -> dict:
    """The JSON of a label as it arrives in a submitted modal."""
    return {"type": 18, "id": 1, "component": {"id": 2, **component}}


def read(component: dict):
    label = component_from_payload(submitted(component))
    assert isinstance(label, interaction.Label)
    assert label.id == 1
    # TextInput and the select menus do not all keep an id yet.
    assert getattr(label.component, "id", 2) == 2
    return label.component


@pytest.fixture
def events(client):
    """The names of the dispatched modal events."""
    names = []
    dispatch = client._connection.dispatch

    def recorder(name, *args, **kwargs):
        if name.startswith("modal"):
            names.append(name)
        return dispatch(name, *args, **kwargs)

    client._connection.dispatch = recorder
    return names


@pytest.fixture
def add(client):
    """Registers a modal handler; returns the contexts it is called with."""

    def add(custom_id="modal", *, error=None, calls=None):
        calls = [] if calls is None else calls

        @interaction.detect_modal(custom_id=custom_id)
        async def handler(ctx):
            calls.append(ctx)
            if error is not None:
                raise error

        client.add_detect_modal(handler)
        return calls

    return add


# Sending
def test_the_modal_of_the_specification(client):
    http = record_http(client)
    payload = make_interaction(
        discord.InteractionType.application_command,
        {"id": "1", "name": "survey", "type": 1},
    )
    ctx = interaction.ApplicationContext(
        discord.Interaction(data=payload, state=client._connection), client
    )
    components = [
        interaction.TextDisplay("의견을 남겨 주세요."),
        interaction.Label(
            # ``label`` of a text input is not needed inside a Label.
            interaction.TextInput("opinion", style=2, label="x"),
            label="의견",
        ),
        interaction.Label(
            interaction.RadioGroup(
                "score",
                [
                    interaction.RadioGroupOption("good", "좋음"),
                    interaction.RadioGroupOption("bad", "나쁨"),
                ],
            ),
            label="평가",
        ),
        interaction.Label(
            interaction.FileUpload("files", required=False, min_values=0),
            label="첨부",
        ),
        interaction.Label(
            interaction.ColorPicker(
                "color", required=False, default=discord.Color.blurple()
            ),
            label="색상",
        ),
    ]

    run(client, ctx.modal("survey", "설문", components))

    [call] = http.calls
    assert call.payload["type"] == 9
    sent = call.payload["data"]["components"]
    assert sent[0] == {"type": 10, "content": "의견을 남겨 주세요."}
    assert [x["label"] for x in sent[1:]] == ["의견", "평가", "첨부", "색상"]
    assert sent[1]["component"]["custom_id"] == "opinion"
    assert sent[2] == {
        "type": 18,
        "label": "평가",
        "component": {
            "type": 21,
            "custom_id": "score",
            "options": [
                {"value": "good", "label": "좋음"},
                {"value": "bad", "label": "나쁨"},
            ],
            "required": True,
        },
    }
    assert sent[3]["component"] == {
        "type": 19,
        "custom_id": "files",
        "min_values": 0,
        "required": False,
    }
    assert sent[4]["component"] == {
        "type": 28,
        "custom_id": "color",
        "required": False,
        "default": discord.Color.blurple().value,
    }


ALL_FIELDS = [
    interaction.Label(
        interaction.RadioGroup(
            "radio",
            [interaction.RadioGroupOption("a", "A", "first", default=True)],
            required=False,
            id=2,
        ),
        "label",
        description="description",
        id=1,
    ),
    interaction.Label(
        interaction.CheckboxGroup(
            "group",
            [interaction.CheckboxGroupOption("a", "A", "first", default=True)],
            min_values=0,
            max_values=1,
            required=False,
            id=4,
        ),
        "label",
    ),
    interaction.Label(interaction.Checkbox("box", default=True, id=5), "label"),
    interaction.Label(
        interaction.FileUpload(
            "upload",
            min_values=1,
            max_values=3,
            file_types=["image", ".pdf"],
            id=6,
        ),
        "label",
    ),
    interaction.Label(interaction.ColorPicker("color", default=0, id=7), "label"),
]


@pytest.mark.parametrize("label", ALL_FIELDS, ids=lambda x: type(x.component).__name__)
def test_every_field_is_sent_and_read_back(label):
    payload = label.to_dict()

    rebuilt = component_from_payload(payload)

    assert type(rebuilt.component) is type(label.component)
    assert rebuilt.to_dict() == payload
    assert rebuilt == label


def test_omitted_fields_are_left_to_discord():
    option = interaction.CheckboxGroupOption("a", "A")

    assert interaction.CheckboxGroup("group", [option]).to_dict() == {
        "type": 22,
        "custom_id": "group",
        "options": [{"value": "a", "label": "A"}],
        "required": True,
    }
    assert interaction.Checkbox("box").to_dict() == {"type": 23, "custom_id": "box"}
    assert interaction.FileUpload("upload").to_dict() == {
        "type": 19,
        "custom_id": "upload",
        "required": True,
    }
    assert interaction.ColorPicker("color").to_dict() == {
        "type": 28,
        "custom_id": "color",
        "required": True,
    }


def test_color_picker_default_is_a_color():
    black = interaction.ColorPicker("color", default=0)

    assert black.default == discord.Color(0)
    assert black.to_dict()["default"] == 0


@pytest.mark.parametrize(
    "build",
    [
        lambda: interaction.Label("text", "label"),
        lambda: interaction.RadioGroup("radio", [{"value": "a", "label": "A"}]),
        lambda: interaction.CheckboxGroup(
            "group", [interaction.RadioGroupOption("a", "A")]
        ),
        lambda: interaction.RadioGroupOption(1, "A"),
        lambda: interaction.Checkbox(None),
        lambda: interaction.FileUpload("upload", file_types="image"),
        lambda: interaction.ColorPicker("color", default="#000000"),
    ],
)
def test_wrong_types_are_rejected(build):
    with pytest.raises(TypeError):
        build()


def test_the_options_of_the_caller_are_copied():
    options = [interaction.RadioGroupOption("a", "A")]
    group = interaction.RadioGroup("radio", options)

    group.options.append(interaction.RadioGroupOption("b", "B"))

    assert len(options) == 1


# Reading a submitted modal
@pytest.mark.parametrize("value", ["good", None])
def test_submitted_radio_group(value):
    component = read({"type": 21, "custom_id": "score", "value": value})

    assert isinstance(component, interaction.RadioGroup)
    assert (component.custom_id, component.value) == ("score", value)


@pytest.mark.parametrize("values", [["a", "b"], []])
def test_submitted_checkbox_group(values):
    component = read({"type": 22, "custom_id": "group", "values": values})

    assert isinstance(component, interaction.CheckboxGroup)
    assert component.values == values


@pytest.mark.parametrize("value", [True, False])
def test_submitted_checkbox(value):
    component = read({"type": 23, "custom_id": "box", "value": value})

    assert isinstance(component, interaction.Checkbox)
    assert component.value is value


@pytest.mark.parametrize("values", [["400000000000000001"], []])
def test_submitted_file_upload(values):
    component = read({"type": 19, "custom_id": "upload", "values": values})

    assert isinstance(component, interaction.FileUpload)
    assert component.values == values


@pytest.mark.parametrize("value", [0x5865F2, 0, None])
def test_submitted_color_picker(value):
    component = read({"type": 28, "custom_id": "color", "value": value})

    assert isinstance(component, interaction.ColorPicker)
    if value is None:
        assert component.value is None
    else:
        assert isinstance(component.value, discord.Color)
        assert component.value.value == value


def test_submitted_text_input():
    component = read({"type": 4, "custom_id": "opinion", "value": "fine"})

    assert isinstance(component, interaction.TextInput)
    assert component.value == "fine"


@pytest.mark.parametrize("component_type", SELECTS)
def test_submitted_select_menu(component_type):
    if not hasattr(interaction, SELECTS[component_type]):
        pytest.skip("the class of this select menu does not exist yet")
    component = read(
        {"type": component_type, "custom_id": "select", "values": ["1", "2"]}
    )

    assert isinstance(component, getattr(interaction, SELECTS[component_type]))
    assert component.values == ["1", "2"]


def test_submission_with_every_input_reaches_the_handler(client, add):
    called = add()
    inputs = [
        {"type": 4, "custom_id": "text", "value": "t"},
        {"type": 3, "custom_id": "select", "values": ["a"]},
        {"type": 21, "custom_id": "radio", "value": None},
        {"type": 22, "custom_id": "group", "values": []},
        {"type": 23, "custom_id": "box", "value": True},
        {"type": 19, "custom_id": "upload", "values": []},
        {"type": 28, "custom_id": "color", "value": None},
        # Not known to the package; it must not lose the whole submission.
        {"type": 99, "custom_id": "future", "value": "?"},
    ]

    run(client, submit(client, inputs=inputs))

    [ctx] = called
    assert ctx.custom_id == "modal"
    labels = from_payload(ctx._payload["data"]["components"])
    assert len(labels) == len(inputs)


# detect_modal (13-2-1)
def test_handler_replaces_on_modal(client, events, add):
    called = add()

    run(client, submit(client))

    assert [ctx.custom_id for ctx in called] == ["modal"]
    assert called[0].custom_id_match is None
    assert events == ["modal_complete"]


def test_unhandled_submission_dispatches_on_modal(client, events, add):
    called = add("other")

    async def main():
        waiting = client.wait_for("modal", timeout=1)
        await submit(client)
        return await waiting

    ctx = run(client, main())
    assert ctx.custom_id == "modal"
    assert ctx.custom_id_match is None
    assert called == []
    assert events == ["modal"]


def test_custom_id_defaults_to_the_function_name(client):
    called = []

    @interaction.detect_modal()
    async def survey(ctx):
        called.append(ctx)

    client.add_detect_modal(survey)
    run(client, submit(client, "survey"))

    assert survey.custom_id == "survey"
    assert len(called) == 1


def test_exact_custom_id_wins_over_patterns(client, add):
    broad = add(re.compile(r"report:.*"))
    narrow = add(re.compile(r"report:(?P<user>\d+)"))
    exact = add("report:1")

    async def main():
        await submit(client, "report:1")
        await submit(client, "report:2")
        # A pattern has to match the whole custom ID.
        await submit(client, "old report:3")

    run(client, main())
    assert [ctx.custom_id for ctx in exact] == ["report:1"]
    # The first registered pattern.
    assert [ctx.custom_id for ctx in broad] == ["report:2"]
    assert narrow == []


def test_pattern_match_is_on_the_context(client, add):
    called = add(re.compile(r"report:(?P<user>\d+)"))

    run(client, submit(client, "report:42"))

    assert called[0].custom_id_match["user"] == "42"


def test_every_handler_of_a_custom_id_runs(client, events, add):
    calls = []
    add(calls=calls)
    add(calls=calls)

    run(client, submit(client))

    assert len(calls) == 2
    assert events == ["modal_complete"] * 2


def test_error_of_a_handler(client, events, add):
    error = ValueError("nope")
    add(error=error)
    received = []

    async def on_modal_error(ctx, error):
        received.append((ctx.custom_id, error))

    client.add_listener(on_modal_error)
    with pytest.raises(ValueError) as info:
        run(client, submit(client))

    assert info.value is error
    assert received == [("modal", error)]
    assert events == ["modal_error"]


@pytest.mark.parametrize("listening", [False, True])
def test_error_reaches_on_error(client, events, add, listening):
    error = ValueError("nope")
    called = add(error=error)
    calls = []

    async def on_error(event_method, *args, **kwargs):
        calls.append((event_method, args, kwargs, sys.exc_info()))

    async def on_modal_error(ctx, error):
        pass

    client.on_error = on_error
    if listening:
        client.add_listener(on_modal_error)
    run(client, submit(client))

    [(event_method, args, kwargs, exc_info)] = calls
    assert (event_method, args, kwargs) == ("detect_modal", (called[0],), {})
    assert exc_info[0] is ValueError
    assert exc_info[1] is error
    assert exc_info[2] is not None
    assert events == ["modal_error"]


def test_error_is_logged_once(client, add, caplog):
    add(error=ValueError("nope"))
    del client.on_error  # the default of discord.py

    with caplog.at_level(logging.ERROR):
        run(client, submit(client))

    [record] = [x for x in caplog.records if x.levelno >= logging.ERROR]
    assert record.getMessage() == "Ignoring exception in detect_modal"
    assert record.exc_info[0] is ValueError


def test_can_run_is_not_asked(client, add):
    called = add()

    async def can_run(ctx):
        raise AssertionError("asked")

    client.can_run = can_run
    run(client, submit(client))

    assert len(called) == 1


def test_get_and_remove(client, add):
    called = add()
    add("other")
    [handler] = client.get_detect_modal()["modal"]
    assert isinstance(handler, interaction.DetectModal)

    client.remove_detect_modal("modal", handler)
    run(client, submit(client))

    assert called == []
    assert list(client.get_detect_modal()) == ["other"]
    client.remove_detect_modal("other")
    assert client.get_detect_modal() == {}
    with pytest.raises(KeyError):
        client.remove_detect_modal("other")


def test_modal_and_component_handlers_are_separate(client, add):
    add()

    assert client.get_detect_component() == {}


def test_cog_is_passed_to_the_function(client):
    called = []

    class Cog:
        @interaction.detect_modal()
        async def survey(self, ctx):
            called.append(self)

    cog = Cog()
    client.add_detect_modal(Cog.survey, _parent=cog)
    run(client, submit(client, "survey"))

    assert called == [cog]


def test_cog_registers_its_modal_handlers(client):
    called = []

    class Cog:
        @interaction.detect_modal()
        async def survey(self, ctx):
            called.append(self)

    cog = Cog()
    client.add_interaction_cog(cog)
    run(client, submit(client, "survey"))

    assert called == [cog]


def test_cog_modal_patterns_are_tried_in_the_written_order(client):
    called = []

    class Cog:
        # Not in alphabetical order.
        @interaction.detect_modal(custom_id=re.compile(r"item:special:.*"))
        async def special(self, ctx):
            called.append("special")

        @interaction.detect_modal(custom_id=re.compile(r"item:.*"))
        async def anything(self, ctx):
            called.append("anything")

    client.add_interaction_cog(Cog())
    run(client, submit(client, "item:special:1"))

    assert called == ["special"]


def test_failed_extension_setup_removes_the_handler(client, tmp_path, monkeypatch):
    (tmp_path / "broken_modal_extension.py").write_text(
        "from discord.ext import interaction\n"
        "@interaction.detect_modal()\n"
        "async def survey(ctx):\n"
        "    pass\n"
        "def setup(client):\n"
        "    client.add_detect_modal(survey)\n"
        "    raise ValueError\n",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))

    with pytest.raises(Exception):
        client.load_extension("broken_modal_extension")

    assert client.get_detect_modal() == {}


def test_functions_that_can_not_be_handlers():
    def sync(ctx):
        pass

    @commands.check(lambda ctx: False)
    async def checked(ctx):
        pass

    with pytest.raises(TypeError):
        interaction.detect_modal()(sync)
    with pytest.raises(TypeError):
        interaction.detect_modal()(checked)


# wait_for_modal
def test_waiter_then_handler_then_event(client, events, add):
    """The same order as for components (12-3)."""
    called = add()

    async def main():
        waiting = asyncio.ensure_future(
            client.wait_for_modal("modal", check=lambda c: c.author.id == 1)
        )
        unhandled = client.wait_for("modal", timeout=1)
        # The check says no: the handler gets it.
        await submit(client, user=2)
        assert [ctx.author.id for ctx in called] == [2]
        assert not waiting.done()

        await submit(client, user=1)
        assert (await waiting).author.id == 1
        assert len(called) == 1
        assert events == ["modal_complete"]

        client.remove_detect_modal("modal")
        # Nobody waits any more and there is no handler.
        await submit(client, user=1)
        assert (await unhandled).author.id == 1

    run(client, main())
    assert events == ["modal_complete", "modal"]


def test_wait_for_event_does_not_see_handled_submissions(client, add):
    add()

    async def main():
        waiting = client.wait_for("modal", timeout=0.01)
        await submit(client)
        with pytest.raises(asyncio.TimeoutError):
            await waiting

    run(client, main())


def test_wait_for_modal_with_patterns(client):
    async def main():
        waiting = client.wait_for_modal([re.compile(r"edit:(\d+)"), "new"])
        await submit(client, "edit:7")
        return await waiting

    assert run(client, main()).custom_id_match[1] == "7"


def test_wait_for_modal_timeout(client, events):
    async def main():
        with pytest.raises(asyncio.TimeoutError):
            await client.wait_for_modal("modal", timeout=0.01)
        await submit(client)

    run(client, main())
    assert events == ["modal"]


def test_error_of_a_check_goes_to_the_waiter(client, add):
    called = add()

    def check(ctx):
        raise ValueError("check")

    async def main():
        waiting = client.wait_for_modal("modal", check=check, timeout=1)
        await submit(client)
        with pytest.raises(ValueError):
            await waiting

    run(client, main())
    assert len(called) == 1


def test_wait_for_modal_needs_a_custom_id(client):
    with pytest.raises(TypeError):
        client.wait_for_modal(None)
