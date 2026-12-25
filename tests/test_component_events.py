"""Which waiter, handler or event gets a component (specification 12)."""

import asyncio
import inspect
import logging
import re
import sys
import types

import discord
import pytest
from discord.ext import commands

import discord.ext.interaction as interaction
from tests.helpers import (
    MESSAGE_ID,
    feed,
    make_component_interaction,
    make_message,
    make_user,
    run as run_client,
    settle,
)

UNHANDLED = ["components", "components_cancelled"]
COMPLETE = ["component_complete", "components"]

VOTE = re.compile(r"vote:(?P<poll>\d+):(?P<choice>\w+)")
ROW = {
    "type": 1,
    "id": 1,
    "components": [
        {"type": 2, "id": 2, "style": 1, "label": "x", "custom_id": "button"}
    ],
}


def run(client, coro):
    # Most waiters here have no timeout of their own.
    return run_client(client, asyncio.wait_for(coro, 5))


async def click(client, custom_id="button", user=None, **kwargs):
    if user is not None:
        kwargs["user"] = make_user(id=str(user))
    await feed(
        client, "INTERACTION_CREATE", make_component_interaction(custom_id, **kwargs)
    )


@pytest.fixture
def events(client):
    """The names of the dispatched component events."""
    names = []
    dispatch = client._connection.dispatch

    def recorder(name, *args, **kwargs):
        if name.startswith("component"):
            names.append(name)
        return dispatch(name, *args, **kwargs)

    client._connection.dispatch = recorder
    return names


@pytest.fixture
def add(client):
    """Registers a handler; returns the contexts it is called with."""

    def add(custom_id="button", *, error=None, calls=None, **kwargs):
        calls = [] if calls is None else calls

        @interaction.detect_component(custom_id=custom_id, **kwargs)
        async def handler(ctx):
            calls.append(ctx)
            if error is not None:
                raise error

        client.add_detect_component(handler)
        return calls

    return add


def errors_of(client, event):
    received = []

    async def listener(ctx, error):
        received.append(error)

    client.add_listener(listener, "on_" + event)
    return received


def record_on_error(client):
    """The calls of ``on_error`` with what ``sys.exc_info()`` returned in them."""
    calls = []

    async def on_error(event_method, *args, **kwargs):
        calls.append((event_method, args, kwargs, sys.exc_info()))

    client.on_error = on_error
    return calls


# Exactly one stage (12-3)
def test_b18_the_table_of_the_specification(client, events, add):
    """A, B and C click the same button that three places wait for."""
    called = add("yes")

    async def main():
        specific = asyncio.ensure_future(
            client.wait_for_component("yes", check=lambda c: c.author.id == 1)
        )
        anything = asyncio.ensure_future(
            client.wait_for_global_component(check=lambda c: c.author.id == 2)
        )
        await click(client, "yes", user=3)
        assert [ctx.author.id for ctx in called] == [3]
        assert not specific.done() and not anything.done()
        await click(client, "yes", user=2)
        assert (await anything).author.id == 2
        assert not specific.done()
        await click(client, "yes", user=1)
        assert (await specific).author.id == 1
        assert len(called) == 1
        # Nobody waits any more.
        await click(client, "yes", user=1)
        assert [ctx.author.id for ctx in called] == [3, 1]

    run(client, main())
    assert events == COMPLETE + ["components"] * 2 + COMPLETE


@pytest.mark.parametrize("specific", [True, False])
def test_b18_waiter_wins_over_the_handler(client, events, add, specific):
    called = add()

    async def main():
        if specific:
            waiting = client.wait_for_component("button", timeout=1)
        else:
            waiting = client.wait_for_global_component(timeout=1)
        await click(client)
        await waiting

    run(client, main())
    assert called == []
    assert events == ["components"]


def test_specific_waiter_wins_over_an_older_global_one(client):
    async def main():
        anything = client.wait_for_global_component(timeout=1)
        specific = client.wait_for_component("button", timeout=1)
        await click(client, user=1)
        await click(client, user=2)
        return (await specific).author.id, (await anything).author.id

    assert run(client, main()) == (1, 2)


@pytest.mark.parametrize("specific", [True, False])
def test_waiters_are_asked_in_the_order_they_started(client, specific):
    asked = []

    def wait(name, result):
        def check(ctx):
            asked.append(name)
            return result

        if specific:
            return client.wait_for_component("button", check=check, timeout=1)
        return client.wait_for_global_component(check=check, timeout=1)

    async def main():
        rejecting, first, second = wait("a", False), wait("b", True), wait("c", True)
        await click(client, user=1)
        assert asked == ["a", "b"]
        await click(client, user=2)
        assert asked == ["a", "b", "a", "c"]
        # Awaiting in another order changes nothing.
        assert (await second).author.id == 2
        assert (await first).author.id == 1
        rejecting.close()

    run(client, main())


def test_two_clicks_at_once_go_to_two_places(client, add):
    called = add()

    async def main():
        waiting = client.wait_for_component("button", timeout=1)
        await asyncio.gather(click(client, user=1), click(client, user=2))
        return await waiting

    assert run(client, main()).author.id == 1
    assert [ctx.author.id for ctx in called] == [2]


@pytest.mark.parametrize("error", [ValueError("check"), StopIteration()])
def test_error_in_check_moves_the_click_on(client, events, add, error):
    called = add()

    def check(ctx):
        raise error

    async def main():
        broken = client.wait_for_component("button", check=check, timeout=1)
        await click(client)
        with pytest.raises((ValueError, RuntimeError)) as info:
            await broken
        assert error in (info.value, info.value.__cause__)

    run(client, main())
    assert len(called) == 1
    assert events == COMPLETE


def test_error_in_check_does_not_reach_the_next_waiter(client, add):
    called = add()

    async def main():
        broken = client.wait_for_component("button", check=lambda c: 1 / 0, timeout=1)
        healthy = client.wait_for_component("button", timeout=1)
        await click(client)
        assert (await healthy).custom_id == "button"
        with pytest.raises(ZeroDivisionError):
            await broken

    run(client, main())
    assert called == []


def test_coroutine_function_as_check_is_rejected(client):
    async def check(ctx):
        return False

    async def main():
        with pytest.raises(TypeError):
            client.wait_for_component("button", check=check)
        with pytest.raises(TypeError):
            client.wait_for_global_component(check=check)

    run(client, main())


# Waiters that are gone never take a click
@pytest.mark.parametrize("specific", [True, False])
@pytest.mark.parametrize("how", ["cancelled", "closed", "dropped"])
def test_waiter_that_never_started_running(client, events, add, specific, how):
    called = add()

    def wait():
        if specific:
            return client.wait_for_component("button")
        return client.wait_for_global_component()

    async def main():
        if how == "cancelled":
            task = asyncio.ensure_future(wait())
            task.cancel()  # Before the first step of the task.
            with pytest.raises(asyncio.CancelledError):
                await task
        elif how == "closed":
            wait().close()
        else:
            with pytest.warns(RuntimeWarning, match="never awaited"):
                wait()
        await click(client)

    run(client, main())
    assert len(called) == 1
    assert events == COMPLETE


def test_task_cancelled_right_before_the_click(client, add):
    called = add()

    async def main():
        task = asyncio.ensure_future(client.wait_for_component("button"))
        await asyncio.sleep(0)
        task.cancel()  # The task has not seen it yet.
        await click(client)
        assert task.cancelled()

    run(client, main())
    assert len(called) == 1


def test_click_that_arrives_with_the_timeout_is_not_lost(client, add):
    called = add()

    async def can_run(ctx):
        # The timer expires after the waiter got the click, but before its task runs.
        end = asyncio.get_running_loop().time() + 0.1
        while asyncio.get_running_loop().time() < end:
            pass
        await asyncio.sleep(0)
        return True

    client.can_run = can_run

    async def main():
        task = asyncio.ensure_future(client.wait_for_component("button", timeout=0.05))
        await asyncio.sleep(0)
        await click(client)
        return await task

    assert run(client, main()).custom_id == "button"
    assert called == []


def test_b21_finished_waiters_are_removed(client):
    async def main():
        for index in range(3):
            with pytest.raises(asyncio.TimeoutError):
                await client.wait_for_component(f"button-{index}", timeout=0)
            with pytest.raises(asyncio.TimeoutError):
                await client.wait_for_global_component(timeout=0)
        waiting = client.wait_for_component("button", timeout=1)
        await click(client)
        await waiting

    run(client, main())
    assert client._component_router._waiters == []


# Matching
@pytest.mark.parametrize(
    "custom_id, accepted, rejected",
    [
        ("Go", ["Go"], ["go", "GO", "Go!"]),
        (["yes", "no"], ["yes", "no"], ["y", "YES"]),
        (("yes",), ["yes"], ["no"]),
        ({"yes", "no"}, ["yes", "no"], ["maybe"]),
        (VOTE, ["vote:1:a"], ["vote:x:a", "vote:1:a!", " vote:1:a", "VOTE:1:a"]),
        (["yes", VOTE], ["yes", "vote:1:a"], ["no", "vote:1:"]),
    ],
)
def test_b17_custom_ids_a_waiter_accepts(client, custom_id, accepted, rejected):
    async def main():
        for expected in accepted:
            waiting = asyncio.ensure_future(client.wait_for_component(custom_id))
            for other in rejected:
                await click(client, other)
                assert not waiting.done()
            await click(client, expected)
            assert (await waiting).custom_id == expected

    run(client, main())


@pytest.mark.parametrize("custom_id", [None, 1, ["yes", 1], re.compile(b"yes")])
def test_invalid_custom_id(client, custom_id):
    async def main():
        with pytest.raises(TypeError):
            client.wait_for_component(custom_id)

    run(client, main())


@pytest.mark.parametrize("custom_id", [1, ["yes"], re.compile(b"yes")])
def test_invalid_custom_id_of_a_handler(custom_id):
    with pytest.raises(TypeError):

        @interaction.detect_component(custom_id=custom_id)
        async def handler(ctx):
            pass


def test_match_object_of_a_waiter(client):
    seen = []

    def reject(ctx):
        seen.append(ctx.custom_id_match["choice"])
        return False

    async def main():
        rejecting = client.wait_for_component(
            re.compile(r"(?P<choice>.*)"), check=reject
        )
        winning = client.wait_for_component(["other", VOTE], timeout=1)
        plain = client.wait_for_component(["plain", re.compile("p.*")], timeout=1)
        anything = client.wait_for_global_component(timeout=1)
        await click(client, "vote:12:red")
        await click(client, "plain")
        await click(client, "something")
        rejecting.close()
        return await winning, await plain, await anything

    winning, plain, anything = run(client, main())
    assert winning.custom_id_match["poll"] == "12"
    assert winning.custom_id_match["choice"] == "red"
    assert plain.custom_id_match is None
    assert anything.custom_id_match is None
    assert seen == ["vote:12:red", "plain", "something"]


def test_pattern_handler(client, events, add):
    called = add(VOTE)
    run(client, click(client, "vote:12:red"))
    run(client, click(client, "vote:12:red!"))

    [ctx] = called
    assert ctx.custom_id_match.groupdict() == {"poll": "12", "choice": "red"}
    assert events == COMPLETE + UNHANDLED


def test_exact_handler_wins_over_an_older_pattern(client, add):
    pattern, exact = add(re.compile("but.*")), add("button")
    run(client, click(client))

    assert pattern == []
    assert exact[0].custom_id_match is None


def test_only_the_first_registered_pattern_runs(client, events, add):
    first, second = add(re.compile("but.*")), add(re.compile(".*"))
    run(client, click(client))

    assert (len(first), len(second)) == (1, 0)
    assert events == COMPLETE


def test_patterns_keep_the_registration_order_with_types(client, add):
    """The same pattern is registered again after another one."""
    pattern = re.compile("but.*")
    selection = add(pattern, component_type=interaction.Selection)
    second = add(re.compile(".*"))
    third = add(pattern, component_type=interaction.Button)
    run(client, click(client))

    assert [len(x) for x in (selection, second, third)] == [0, 1, 0]


# Handlers
def test_b23_component_type(client, events, add):
    button = add(component_type=interaction.Button)
    selection = add(component_type=interaction.Selection)
    run(client, click(client))
    assert (len(button), len(selection)) == (1, 0)
    run(client, click(client, component_type=3, values=["a"]))
    assert (len(button), len(selection)) == (1, 1)
    assert events == COMPLETE * 2


def test_b23_other_type_is_no_match(client, events, add):
    exact = add(component_type=interaction.Selection)
    run(client, click(client))
    assert events == UNHANDLED
    # The next stage is asked.
    pattern = add(re.compile("button"), component_type=interaction.Button)
    run(client, click(client))
    assert (len(exact), len(pattern)) == (0, 1)


def test_component_type_needs_a_component_class():
    for component_type in (discord.ui.Button, interaction.Components, 2):
        with pytest.raises(TypeError):
            interaction.detect_component(component_type=component_type)(click)


def test_every_exact_handler_runs(client, events, add):
    error = ValueError()
    calls = [add(), add(error=error), add()]
    received = errors_of(client, "component_error")
    with pytest.raises(ValueError) as info:
        run(client, click(client))

    assert info.value is error
    assert [len(x) for x in calls] == [1, 1, 1]
    assert received == [error]
    assert events == [
        "component_complete",
        "component_error",
        "component_complete",
        "components",
    ]


@pytest.mark.parametrize("error", [ValueError(), commands.CheckFailure()])
def test_b16_error_in_a_handler(client, events, add, error):
    add(error=error)
    received = errors_of(client, "component_error")
    with pytest.raises(type(error)) as info:
        run(client, click(client))

    assert info.value is error
    assert received == [error]
    assert events == ["component_error", "components"]


@pytest.mark.parametrize("listening", [None, "listener", "method"])
def test_error_is_logged_once(client, add, caplog, listening):
    add(error=ValueError("broken handler"))
    if listening == "listener":
        errors_of(client, "component_error")
    elif listening == "method":

        async def on_component_error(ctx, error):
            pass

        client.event(on_component_error)
    del client.on_error  # the default of discord.py
    with caplog.at_level(logging.ERROR):
        run(client, click(client))

    [record] = [x for x in caplog.records if x.levelno >= logging.ERROR]
    assert record.getMessage() == "Ignoring exception in detect_component"
    assert str(record.exc_info[1]) == "broken handler"


def test_checks_argument_is_gone():
    with pytest.raises(TypeError):
        interaction.detect_component(custom_id="button", checks=[])
    with pytest.raises(TypeError):
        interaction.DetectComponent(click, "button", checks=[])


def test_check_decorator_is_not_ignored_silently():
    @commands.has_permissions(administrator=True)
    async def handler(ctx):
        pass

    with pytest.raises(TypeError, match="check"):
        interaction.detect_component(custom_id="button")(handler)


# Client.can_run
class Gate:
    def __init__(self, client, result):
        self.result = result
        self.calls = 0
        client.can_run = self

    async def __call__(self, ctx):
        self.calls += 1
        await asyncio.sleep(0)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.mark.parametrize("result", [False, commands.NotOwner()])
@pytest.mark.parametrize("handlers", [0, 1, 2])
def test_b20_rejected_by_can_run(client, events, add, result, handlers):
    calls = []
    for _ in range(handlers):
        add(calls=calls)
    gate = Gate(client, result)
    received = errors_of(client, "component_permission_error")
    run(client, click(client))

    assert events == ["component_permission_error", "components"]
    assert calls == []
    assert gate.calls == 1
    if result is False:
        assert type(received[0]) is commands.CheckFailure
    else:
        assert received == [result]


def test_b20_can_run_fails(client, events, add):
    error = ValueError()
    calls = add()
    Gate(client, error)
    received = errors_of(client, "component_error")
    with pytest.raises(ValueError) as info:
        run(client, click(client))

    assert info.value is error
    assert received == [error]
    assert events == ["component_error", "components"]
    assert calls == []


def test_can_run_guards_the_waiters(client, events):
    gate = Gate(client, False)
    asked = []

    async def main():
        waiting = asyncio.ensure_future(
            client.wait_for_component("button", check=lambda c: not asked.append(c))
        )
        await click(client)
        assert not waiting.done() and asked == []
        gate.result = True
        await click(client)
        await waiting

    run(client, main())
    assert events == ["component_permission_error", "components", "components"]


def test_can_run_is_asked_once_for_several_handlers(client, events, add):
    gate = Gate(client, True)
    calls = add() + add()
    add(calls=calls)
    run(client, click(client))

    assert gate.calls == 1
    assert events == ["component_complete"] * 3 + ["components"]


def test_b19_complete_only_after_a_handler_ran(client, events, add):
    add("other")
    add(component_type=interaction.Selection)
    error = ValueError()
    add(error=error)
    with pytest.raises(ValueError) as info:
        run(client, click(client))
    assert info.value is error
    Gate(client, False)
    run(client, click(client))

    assert "component_complete" not in events


@pytest.mark.parametrize("listening", [False, True])
def test_error_reaches_on_error(client, events, add, listening):
    error = ValueError()
    called = add(error=error)
    received = errors_of(client, "component_error") if listening else []
    calls = record_on_error(client)
    run(client, click(client))

    [(event_method, args, kwargs, exc_info)] = calls
    assert (event_method, args, kwargs) == ("detect_component", (called[0],), {})
    assert exc_info[0] is ValueError
    assert exc_info[1] is error
    assert exc_info[2] is not None
    assert received == ([error] if listening else [])
    assert events == ["component_error", "components"]


def test_error_reaches_on_error_without_a_login():
    # An inline_handler can call process_components() on such a client.
    client = interaction.Client(intents=discord.Intents.none())
    calls = record_on_error(client)
    error, completed = ValueError(), []

    @interaction.detect_component(custom_id="button")
    async def fails(ctx):
        raise error

    @interaction.detect_component(custom_id="button")
    async def works(ctx):
        completed.append(ctx)

    client.add_detect_component(fails)
    client.add_detect_component(works)
    ctx = types.SimpleNamespace(custom_id="button", component_type=2)

    async def main():
        assert await client.process_components(ctx)
        await settle()

    asyncio.run(main())

    assert completed == [ctx]
    assert [exc_info[1] for *_, exc_info in calls] == [error]


def test_failing_handler_does_not_stop_the_next_one(client, events, add):
    error = ValueError()
    failed = add(error=error)
    completed = add()
    calls = record_on_error(client)
    run(client, click(client))

    assert len(failed) == len(completed) == 1
    assert [exc_info[1] for *_, exc_info in calls] == [error]
    assert events == ["component_error", "component_complete", "components"]


@pytest.mark.parametrize("result", [False, commands.NotOwner()])
def test_rejection_does_not_reach_on_error(client, events, add, result):
    add()
    Gate(client, result)
    calls = record_on_error(client)
    run(client, click(client))

    assert calls == []
    assert events == ["component_permission_error", "components"]


# discord.ui (B-15)
class View(discord.ui.View):
    def __init__(self, clicks, **kwargs):
        super().__init__(**kwargs)
        self.clicks = clicks

    @discord.ui.button(custom_id="button")
    async def button(self, value, item):
        self.clicks.append(value)
        self.stop()


class Layout(discord.ui.LayoutView):
    row = discord.ui.ActionRow()

    def __init__(self, clicks, **kwargs):
        super().__init__(**kwargs)
        self.clicks = clicks

    @row.button(custom_id="button")
    async def button(self, value, item):
        self.clicks.append(value)


class Dynamic(discord.ui.DynamicItem[discord.ui.Button], template=r"but(?P<x>.*)"):
    clicks = []

    @classmethod
    async def from_custom_id(cls, value, item, match):
        return cls(discord.ui.Button(custom_id="button"))

    async def callback(self, value):
        self.clicks.append(value)


def add_view(client, kind):
    """Register a View and return the list its callback adds the clicks to."""
    clicks = []
    store = client._connection.store_view
    if kind == "message":
        store(View(clicks, timeout=60), MESSAGE_ID)
    elif kind == "persistent":
        client.add_view(View(clicks, timeout=None))
    elif kind == "layout":
        store(Layout(clicks), MESSAGE_ID)
    else:
        Dynamic.clicks = clicks
        client.add_dynamic_items(Dynamic)
    return clicks


KINDS = ["message", "persistent", "layout", "dynamic"]


@pytest.mark.parametrize("kind", KINDS)
def test_b15_view_component_is_not_cancelled(client, events, kind):
    gate = Gate(client, False)

    async def main():
        clicks = add_view(client, kind)
        await click(client, message=make_message(components=[ROW]))
        assert len(clicks) == 1

    run(client, main())
    assert events == ["components"]
    assert gate.calls == 0


@pytest.mark.parametrize("kind", KINDS)
def test_b15_component_of_no_view(client, events, kind):
    async def main():
        clicks = add_view(client, kind)
        message = make_message(id="1", components=[ROW])
        await click(client, "other", message=message)
        if kind != "dynamic":
            await click(client, component_type=3, values=[], message=message)
        if kind in ("message", "layout"):
            await click(client, message=message)
        assert clicks == []

    run(client, main())
    assert events == UNHANDLED * (len(events) // 2)
    assert events


def test_b15_finished_view(client, events):
    async def main():
        view = View([], timeout=None)
        client.add_view(view)
        view.stop()
        await click(client)

    run(client, main())
    assert events == UNHANDLED


def test_b15_view_made_without_an_event_loop(client, events):
    """discord.py ignores the clicks on such a View."""
    clicks = []
    client.add_view(View(clicks, timeout=None))
    run(client, click(client))

    assert clicks == []
    assert events == UNHANDLED


def test_b15_explicit_match_still_gets_a_view_component(client, events, add):
    called = add()

    async def main():
        add_view(client, "persistent")
        waiting = client.wait_for_component("button", timeout=1)
        await click(client)
        await waiting
        add_view(client, "persistent")
        await click(client)

    run(client, main())
    assert len(called) == 1
    assert events == ["components"] + COMPLETE


@pytest.mark.parametrize("broken", ["store", "views"])
def test_b15_changed_discord_py_only_loses_the_detection(
    client, events, monkeypatch, broken
):
    async def main():
        add_view(client, "persistent")
        payload = discord.Interaction(
            data=make_component_interaction(), state=client._connection
        )
        if broken == "store":
            monkeypatch.delattr(client._connection, "_view_store")
        else:
            monkeypatch.delattr(client._connection._view_store, "_views")
        client.dispatch("interaction", payload)
        await asyncio.sleep(0.01)

    run(client, main())
    assert events == UNHANDLED


# ignore_component_custom_id (12-4)
def test_ignored_components(client, events, add):
    assert client.ignore_component_custom_id == []
    client.ignore_component_custom_id = ["external", re.compile("legacy:.*")]
    gate = Gate(client, False)
    for custom_id in ("external", "legacy:1"):
        run(client, click(client, custom_id))
    assert events == ["components"] * 2
    assert gate.calls == 0

    gate.result = True
    events.clear()
    run(client, click(client, "External"))
    assert events == UNHANDLED

    client.ignore_component_custom_id.append("External")
    events.clear()
    run(client, click(client, "External"))
    assert events == ["components"]

    # Only on_components_cancelled is suppressed.
    called = add("external")
    events.clear()
    run(client, click(client, "external"))
    assert len(called) == 1
    assert events == COMPLETE


@pytest.mark.parametrize("ignored", ["external", re.compile("ext.*")])
def test_ignoring_a_single_custom_id(client, events, ignored):
    client.ignore_component_custom_id = ignored
    run(client, click(client, "external"))
    assert events == ["components"]


# Registration
def test_remove_by_pattern(client, add):
    first, second = add(VOTE), add(re.compile(".*"))
    assert list(client.get_detect_component()) == [VOTE, re.compile(".*")]
    client.remove_detect_component(re.compile(VOTE.pattern))
    run(client, click(client, "vote:1:a"))

    assert (len(first), len(second)) == (0, 1)
    with pytest.raises(KeyError):
        client.remove_detect_component(VOTE)


def test_remove_one_handler(client, add):
    calls = add(), add()
    handlers = client.get_detect_component()["button"]
    assert len(handlers) == 2
    client.remove_detect_component("button", handlers[0])
    run(client, click(client))
    assert [len(x) for x in calls] == [0, 1]
    client.remove_detect_component("button")
    assert client.get_detect_component() == {}


def test_cog_with_a_pattern(client, events):
    class Cog:
        def __init__(self):
            self.polls = []

        @interaction.detect_component(custom_id=VOTE)
        async def vote(self, ctx):
            self.polls.append(ctx.custom_id_match["poll"])

    cog = Cog()
    client.add_interaction_cog(cog)
    run(client, click(client, "vote:7:a"))
    assert cog.polls == ["7"]


ITEM = re.compile(r"item:.*")
SPECIAL = re.compile(r"item:special:.*")


class PatternCog:
    def __init__(self):
        self.calls = []

    # Not in alphabetical order.
    @interaction.detect_component(custom_id=SPECIAL)
    async def special(self, ctx):
        self.calls.append("special")

    @interaction.detect_component(custom_id=ITEM)
    async def anything(self, ctx):
        self.calls.append("anything")


def clicked(client, cog):
    cog.calls.clear()
    run(client, click(client, "item:special:1"))
    return cog.calls


def test_cog_patterns_are_tried_in_the_written_order(client):
    cog = PatternCog()
    client.add_interaction_cog(cog)

    assert clicked(client, cog) == ["special"]


def test_cog_keeps_the_order_when_it_is_added_again(client):
    cog = PatternCog()
    client.add_interaction_cog(cog)
    client.remove_interaction_cog("PatternCog")
    client.add_interaction_cog(cog)

    assert clicked(client, cog) == ["special"]


def test_cog_override_takes_its_own_place(client):
    calls = []

    class Base:
        # Against the alphabetical order.
        @interaction.detect_component(custom_id=ITEM)
        async def a_overridden(self, ctx):
            calls.append("base")

        @interaction.detect_component(custom_id=SPECIAL)
        async def b_kept(self, ctx):
            calls.append("kept")

    class Cog(Base):
        @interaction.detect_component(custom_id=ITEM)
        async def a_overridden(self, ctx):
            calls.append("override")

    client.add_interaction_cog(Cog())
    run(client, click(client, "item:special:1"))

    assert calls == ["kept"]


def test_cog_with_slots_keeps_the_written_order(client):
    calls = []

    class Cog:
        __slots__ = ()

        @interaction.detect_component(custom_id=SPECIAL)
        async def special(self, ctx):
            calls.append("special")

        @interaction.detect_component(custom_id=ITEM)
        async def anything(self, ctx):
            calls.append("anything")

    client.add_interaction_cog(Cog())
    run(client, click(client, "item:special:1"))

    assert calls == ["special"]


def test_registration_is_recorded_for_patterns(client, add):
    log = []
    client._record_registration = log.append
    add(VOTE)
    [undo] = log
    undo()
    undo()
    assert client.get_detect_component() == {}


def test_process_components_asks_can_run(client, events, add):
    """A context that is processed by hand does not get around the common check."""
    called = add()

    async def main():
        waiting = client.wait_for("components", timeout=1)
        await click(client)
        ctx = await waiting
        events.clear()
        Gate(client, False)
        await client.process_components(ctx)

    run(client, main())
    assert events == ["component_permission_error"]
    assert len(called) == 1


def test_waiting_functions_return_a_coroutine(client):
    async def main():
        for waiting in (
            client.wait_for_component("button"),
            client.wait_for_global_component(),
        ):
            assert inspect.iscoroutine(waiting)
            waiting.close()

    run(client, main())
