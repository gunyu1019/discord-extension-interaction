"""Waiting for components and the ``components_cancelled`` event."""

import asyncio

import discord
import pytest

import discord.ext.interaction as interaction
from tests.helpers import feed, make_interaction, make_message, run

# Component events, without the "interaction" event that precedes them.
HANDLED = ["components"]
UNHANDLED = ["components", "components_cancelled"]


async def click(client, custom_id="button"):
    data = {"custom_id": custom_id, "component_type": 2}
    payload = make_interaction(
        discord.InteractionType.component, data, message=make_message()
    )
    await feed(client, "INTERACTION_CREATE", payload)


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


def add_callback(client, custom_id="button", error=None):
    @interaction.detect_component(custom_id=custom_id)
    async def callback(ctx):
        if error is not None:
            raise error

    client.add_detect_component(callback)


# Matching
@pytest.mark.parametrize("custom_id", ["button", "MyButton", "BUTTON:1"])
def test_custom_id_is_matched_exactly(client, events, custom_id):
    async def main():
        waiting = client.wait_for_component(custom_id, timeout=1)
        await click(client, custom_id.swapcase())
        assert events == UNHANDLED
        events.clear()
        await click(client, custom_id)
        return await waiting

    assert run(client, main()).custom_id == custom_id
    assert events == HANDLED


def test_waiter_is_registered_at_call_time(client):
    async def main():
        # Neither awaited nor wrapped in a task before the click.
        specific = client.wait_for_component("button", timeout=1)
        anything = client.wait_for_global_component(timeout=1)
        await click(client)
        await click(client, "other")
        return await specific, await anything

    first, second = run(client, main())
    assert isinstance(first, interaction.ComponentsContext)
    assert (first.custom_id, second.custom_id) == ("button", "other")


def test_two_waiters_for_the_same_id(client, events):
    async def main():
        waiting = [client.wait_for_component("button", timeout=1) for _ in range(2)]
        await click(client)
        await click(client)
        return await asyncio.gather(*waiting)

    first, second = run(client, main())
    assert first is not second
    assert events == HANDLED * 2


def test_b22_specific_and_global_waiters_are_independent(client, events):
    async def main():
        button = client.wait_for_component("button", timeout=1)
        other = client.wait_for_component("other", timeout=1)
        anything = client.wait_for_global_component(timeout=1)

        await click(client, "other")
        assert (await other).custom_id == "other"
        await click(client, "other")
        assert (await anything).custom_id == "other"

        await click(client, "button")
        assert (await button).custom_id == "button"

        await click(client, "button")

    run(client, main())
    assert events == HANDLED * 3 + UNHANDLED


@pytest.mark.parametrize("specific", [True, False])
def test_check_rejects_then_accepts(client, events, specific):
    seen = []

    def check(ctx):
        seen.append(ctx)
        return len(seen) == 2

    async def main():
        if specific:
            waiting = client.wait_for_component("button", check=check, timeout=1)
            # The check is only asked about its own custom_id.
            await click(client, "other")
            assert seen == []
            events.clear()
        else:
            waiting = client.wait_for_global_component(check=check, timeout=1)
        await click(client)
        assert events == UNHANDLED
        events.clear()
        await click(client)
        return await waiting

    assert run(client, main()) is seen[1]
    assert events == HANDLED


# Waiters that are gone
def wait(client, specific, **kwargs):
    if specific:
        return client.wait_for_component("button", **kwargs)
    return client.wait_for_global_component(**kwargs)


@pytest.mark.parametrize("specific", [True, False])
@pytest.mark.parametrize("timeout", [0, 0.01])
def test_click_after_timeout_is_unhandled(client, events, specific, timeout):
    async def main():
        with pytest.raises(asyncio.TimeoutError):
            await wait(client, specific, timeout=timeout)
        await click(client)

    run(client, main())
    assert events == UNHANDLED
    assert not client._component_router.has_waiter("button")


@pytest.mark.parametrize("specific", [True, False])
def test_click_after_cancellation_is_unhandled(client, events, specific):
    async def main():
        task = asyncio.ensure_future(wait(client, specific))
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await click(client)

    run(client, main())
    assert events == UNHANDLED
    assert not client._component_router.has_waiter("button")


@pytest.mark.parametrize("specific", [True, False])
def test_error_in_check_goes_to_the_waiter(client, events, specific):
    def check(ctx):
        raise ValueError("check")

    async def main():
        waiting = wait(client, specific, check=check, timeout=1)
        await click(client)
        with pytest.raises(ValueError, match="check"):
            await waiting

    run(client, main())
    assert events == UNHANDLED


# components_cancelled
@pytest.mark.parametrize("callback", ["none", "completes", "fails"])
@pytest.mark.parametrize("specific", ["none", "accepts", "rejects"])
@pytest.mark.parametrize("anything", ["none", "accepts", "rejects"])
def test_cancelled_only_when_nothing_handled_it(
    client, events, callback, specific, anything
):
    error = ValueError() if callback == "fails" else None
    if callback != "none":
        add_callback(client, error=error)
    # A waiter that accepts keeps the callback from running.
    fails = callback == "fails" and "accepts" not in (specific, anything)

    async def main():
        waiting = []
        for mode, is_specific in ((specific, True), (anything, False)):
            if mode != "none":
                accepts = mode == "accepts"
                coro = wait(client, is_specific, check=lambda _, x=accepts: x)
                waiting.append(asyncio.ensure_future(coro))
        if fails:
            with pytest.raises(ValueError) as info:
                await click(client)
            assert info.value is error
        else:
            await click(client)
        for task in waiting:
            task.cancel()
        await asyncio.gather(*waiting, return_exceptions=True)

    run(client, main())
    if "accepts" in (specific, anything):
        assert events == HANDLED
    else:
        assert (
            events
            == {
                "none": UNHANDLED,
                "completes": ["component_complete", *HANDLED],
                "fails": ["component_error", *HANDLED],
            }[callback]
        )


def test_failing_callback_does_not_stop_the_next_one(client, events):
    error = ValueError()
    add_callback(client, error=error)
    add_callback(client)
    with pytest.raises(ValueError) as info:
        run(client, click(client))

    assert info.value is error

    assert events == ["component_error", "component_complete", "components"]


def test_plain_wait_for_does_not_count(client, events):
    async def main():
        waiting = client.wait_for("components", timeout=1)
        await click(client)
        return await waiting

    assert run(client, main()).custom_id == "button"
    assert events == UNHANDLED


def test_process_components_needs_only_the_context(client, events):
    add_callback(client)

    async def main():
        waiting = client.wait_for("components", timeout=1)
        await click(client, "other")
        ctx = await waiting
        ctx.custom_id = "button"
        events.clear()
        await client.process_components(ctx)

    run(client, main())
    assert events == ["component_complete"]
