"""Interactions received by a web server instead of the gateway."""

import asyncio
import contextlib
import gzip
import json
import logging
import subprocess
import sys
import time

import discord
import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from nacl.signing import SigningKey

import discord.ext.interaction as interaction
from discord.ext.interaction import aiohttp_interactions
from discord.ext.interaction.aiohttp_interactions import AiohttpInteractionAdapter
from tests import fake_commands
from tests.conftest import ROOT
from tests.helpers import (
    APPLICATION_ID,
    BOT_ID,
    MESSAGE_ID,
    feed,
    make_autocomplete_interaction,
    make_bot_user,
    make_component_interaction,
    make_interaction,
    make_message,
    make_modal_interaction,
    make_user,
    make_user_installed_interaction,
    raise_event_errors,
    record_http,
    run,
    settle,
)

KEY = SigningKey.generate()
PUBLIC_KEY = bytes(KEY.verify_key).hex()
CALLBACK = "/interactions/300000000000000002/interaction-token/callback"
SECRET = "do-not-leak"


def make_command(**overrides) -> dict:
    data = {"id": "1", "name": "cmd", "type": 1}
    return {**make_interaction(2, data), **overrides}


def answer(call):
    """What Discord returns for a request of a context."""
    if call.path.endswith("/callback"):
        return {
            "interaction": {"id": "300000000000000002", "type": 2},
            "resource": {"type": 4, "message": make_message()},
        }
    return make_message()


def signed_headers(body: bytes, timestamp=None, key=KEY) -> dict:
    timestamp = str(int(time.time()) if timestamp is None else timestamp)
    signature = key.sign(timestamp.encode() + body).signature.hex()
    return {"X-Signature-Ed25519": signature, "X-Signature-Timestamp": timestamp}


class Endpoint:
    """A local web application with the adapter, and what it has answered."""

    def __init__(self, server: TestClient):
        self.server = server

    async def post(self, payload, headers=None, **kwargs):
        """``(status, body)`` for a request. It is signed unless there are headers."""
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        if headers is None:
            headers = signed_headers(body, **kwargs)
        async with self.server.post("/interactions", data=body, headers=headers) as r:
            self.content_type = r.content_type
            return r.status, await r.read()


@contextlib.asynccontextmanager
async def serve(client, *, debug=False, app=None, **kwargs):
    app = web.Application() if app is None else app
    kwargs.setdefault("public_key", PUBLIC_KEY)
    AiohttpInteractionAdapter(client, **kwargs).register(app, "/interactions")
    test_server = TestServer(app)
    await test_server.start_server(debug=debug)
    async with TestClient(test_server) as server:
        yield Endpoint(server)


def post(client, payload, headers=None, adapter=None, **kwargs):
    """Serve one request and let the event listeners finish."""

    async def main():
        existing = asyncio.all_tasks()
        async with serve(client, **(adapter or {})) as endpoint:
            result = await endpoint.post(payload, headers, **kwargs)
        await settle(ignore=existing)
        return result

    return run(client, main())


@pytest.fixture
def received(client):
    """The contexts of the command ``cmd``, which has been run."""
    contexts = []

    @interaction.command(name="cmd")
    async def cmd(ctx):
        contexts.append(ctx)

    client.add_interaction_command(cmd)
    return contexts


# Signature
def test_ping_gets_pong(client):
    status, body = post(client, {"type": 1, "id": "1", "token": "x"})

    assert (status, json.loads(body)) == (200, {"type": 1})


def test_pong_is_json(client):
    async def main():
        async with serve(client) as endpoint:
            await endpoint.post({"type": 1})
            return endpoint.content_type

    assert run(client, main()) == "application/json"


def test_signed_command_runs(client, received):
    assert post(client, make_command()) == (202, b"")
    raise_event_errors(client)
    assert len(received) == 1


def changed(name, value):
    def change(headers):
        return {**headers, name: value}

    return change


SIGNATURE, TIMESTAMP = "X-Signature-Ed25519", "X-Signature-Timestamp"


@pytest.mark.parametrize("payload", [{"type": 1}, make_command()])
@pytest.mark.parametrize(
    "change",
    [
        lambda headers: {},
        lambda headers: {TIMESTAMP: headers[TIMESTAMP]},
        lambda headers: {SIGNATURE: headers[SIGNATURE]},
        lambda headers: {**headers, SIGNATURE: headers[SIGNATURE][:-2]},
        lambda headers: {**headers, SIGNATURE: headers[SIGNATURE] + "00"},
        lambda headers: {**headers, TIMESTAMP: str(int(headers[TIMESTAMP]) - 1)},
        lambda headers: {**headers, TIMESTAMP: "0" + headers[TIMESTAMP]},
        lambda headers: {**headers, TIMESTAMP: headers[TIMESTAMP] + ".0"},
        changed(SIGNATURE, ""),
        changed(SIGNATURE, "00" * 64),
        changed(SIGNATURE, "zz" * 64),
        changed(SIGNATURE, "0 " * 64),
        changed(SIGNATURE, "\u0661" * 128),
        changed(TIMESTAMP, ""),
        changed(TIMESTAMP, "now"),
        changed(TIMESTAMP, "nan"),
        changed(TIMESTAMP, "-1"),
        changed(TIMESTAMP, "9" * 5000),
        changed(TIMESTAMP, "\u0661" * 10),
    ],
)
def test_bad_headers_are_refused(client, received, payload, change):
    body = json.dumps(payload).encode()

    assert post(client, body, change(signed_headers(body))) == (401, b"")
    assert received == []


def test_changed_body_is_refused(client, received):
    body = json.dumps(make_command()).encode()

    assert post(client, body + b" ", signed_headers(body)) == (401, b"")
    assert post(client, b"", signed_headers(body)) == (401, b"")
    assert received == []


def test_signature_of_another_key_is_refused(client, received):
    other = SigningKey.generate()

    assert post(client, make_command(), key=other) == (401, b"")
    assert received == []


def test_body_is_not_parsed_before_the_signature_is_verified(client):
    # Invalid JSON would be a 400.
    assert post(client, b"{", {}) == (401, b"")
    assert post(client, b"{", key=SigningKey.generate()) == (401, b"")


def test_all_zero_key_can_not_be_forged(client, received):
    # A point of small order: a naive implementation accepts forged signatures.
    now = str(int(time.time()))
    for signature in ("00" * 64, "01" + "00" * 63):
        headers = {SIGNATURE: signature, TIMESTAMP: now}
        adapter = {"public_key": "00" * 32}
        assert post(client, make_command(), headers, adapter) == (401, b"")
    assert received == []


# Replays
@pytest.mark.parametrize("offset", [-310, 310, -(10**9)])
def test_timestamp_far_from_now_is_refused(client, received, offset):
    assert post(client, make_command(), timestamp=int(time.time()) + offset) == (
        401,
        b"",
    )
    assert received == []


@pytest.mark.parametrize("offset", [-280, 280])
def test_timestamp_within_the_tolerance_is_accepted(client, received, offset):
    status, _ = post(client, make_command(), timestamp=int(time.time()) + offset)

    assert status == 202
    assert len(received) == 1


def test_timestamp_tolerance_is_configurable(client):
    now = int(time.time())

    def ping(age, limit):
        adapter = {"max_timestamp_age": limit}
        return post(client, {"type": 1}, adapter=adapter, timestamp=now - age)[0]

    assert ping(30, limit=10) == 401
    assert ping(1000, limit=2000) == 200


@pytest.mark.parametrize("value", [0, -1, float("nan"), float("inf")])
def test_invalid_timestamp_tolerance(client, value):
    with pytest.raises(ValueError, match="max_timestamp_age"):
        AiohttpInteractionAdapter(
            client, public_key=PUBLIC_KEY, max_timestamp_age=value
        )


def test_repeated_interaction_runs_once(client, received):
    async def main():
        async with serve(client) as endpoint:
            body = json.dumps(make_command()).encode()
            headers = signed_headers(body)
            results = [await endpoint.post(body, headers) for _ in range(2)]
            results.append(await endpoint.post(make_command(id="7")))
            await asyncio.sleep(0.01)
            return results

    assert run(client, main()) == [(202, b""), (401, b""), (202, b"")]
    assert len(received) == 2


def test_received_ids_are_forgotten(client, received, monkeypatch):
    clock = [time.time()]
    monkeypatch.setattr(aiohttp_interactions.time, "time", lambda: clock[0])
    adapter = AiohttpInteractionAdapter(client, public_key=PUBLIC_KEY)

    for number in range(5):
        assert not adapter._is_repeated(str(number), int(clock[0]))
        assert adapter._is_repeated(str(number), int(clock[0]))
        clock[0] += 200

    assert len(adapter._received) <= 2


# Settings
@pytest.mark.parametrize(
    "key", ["", "00" * 31, "00" * 33, "zz" * 32, "00 " * 32, "0" * 63, b"", b"0" * 31]
)
def test_invalid_public_key_fails_at_once(client, key):
    with pytest.raises(ValueError, match="public_key") as info:
        AiohttpInteractionAdapter(client, public_key=key)
    if key:
        assert str(key) not in str(info.value)


def test_public_key_types(client):
    AiohttpInteractionAdapter(client, public_key=PUBLIC_KEY.upper())
    adapter = {"public_key": bytes(KEY.verify_key)}
    assert post(client, {"type": 1}, adapter=adapter)[0] == 200
    with pytest.raises(TypeError, match="public_key"):
        AiohttpInteractionAdapter(client, public_key=None)


def test_missing_pynacl_names_the_extra():
    code = (
        "import sys, tests.conftest\n"
        "sys.modules['nacl'] = None\n"
        "try:\n"
        "    import discord.ext.interaction.aiohttp_interactions\n"
        "except ImportError as error:\n"
        "    print(error)\n"
    )
    result = subprocess.run(
        [sys.executable, "-B", "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )

    assert "discord-extension-interaction[http]" in result.stdout


# Body
def test_large_body_is_refused(client):
    adapter = {"max_body_size": 1000}
    body = json.dumps({"type": 1, "x": "x" * 1000}).encode()

    assert post(client, body, adapter=adapter) == (413, b"")
    assert post(client, {"type": 1}, adapter=adapter)[0] == 200


def test_large_body_is_refused_before_it_is_complete(client, monkeypatch):
    monkeypatch.setattr(aiohttp_interactions, "_BODY_TIMEOUT", 0.3)

    async def main():
        answered = asyncio.Event()

        async def chunks():
            yield b"x" * 6000
            await answered.wait()

        async with serve(client, max_body_size=5000) as endpoint:
            async with endpoint.server.post(
                "/interactions", data=chunks(), headers=signed_headers(b"")
            ) as response:
                answered.set()
                return response.status

    assert run(client, main()) == 413


def test_compressed_body_counts_decompressed(client):
    body = gzip.compress(b"x" * 1_000_000)
    assert len(body) < 5000
    headers = {**signed_headers(body), "Content-Encoding": "gzip"}

    result = post(client, body, headers, adapter={"max_body_size": 5000})

    assert result == (413, b"")


def test_broken_encoding_is_refused(client):
    headers = {**signed_headers(b"text"), "Content-Encoding": "gzip"}

    assert post(client, b"text", headers) == (400, b"")


def test_limit_does_not_depend_on_the_application(client):
    app = web.Application(client_max_size=10)

    assert post(client, {"type": 1, "x": "x" * 100}, adapter={"app": app})[0] == 200


def test_body_read_by_a_middleware(client):
    @web.middleware
    async def read(request, handler):
        await request.read()
        return await handler(request)

    app = web.Application(middlewares=[read])
    assert post(client, {"type": 1}, adapter={"app": app})[0] == 200

    app = web.Application(middlewares=[read])
    adapter = {"app": app, "max_body_size": 5}
    assert post(client, {"type": 1}, adapter=adapter) == (413, b"")


def test_slow_body_is_refused(client, monkeypatch):
    monkeypatch.setattr(aiohttp_interactions, "_BODY_TIMEOUT", 0.05)

    async def chunks():
        yield b"{"
        await asyncio.sleep(0.5)

    async def main():
        async with serve(client) as endpoint:
            async with endpoint.server.post(
                "/interactions", data=chunks(), headers=signed_headers(b"")
            ) as response:
                return response.status

    assert run(client, main()) == 408


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"{",
        b"\xff\xfe\xfa",
        b"[" * 200_000,
        b"[]",
        b"null",
        b"1",
        b"{}",
        b'{"type": "1"}',
        b'{"type": true}',
        b'{"type": 1.0}',
        b'{"type": null}',
        b'{"type": 2}',
        b'{"type": 2, "id": []}',
    ],
)
def test_signed_body_that_is_no_interaction(client, body):
    assert post(client, body) == (400, b"")


def test_interaction_that_can_not_be_parsed_does_not_leak(client, caplog):
    payload = {"type": 2, "id": "1", "token": SECRET}

    assert post(client, payload, adapter={"debug": True}) == (500, b"")
    assert "Could not process an interaction" in caplog.text
    assert SECRET not in caplog.text


def test_refused_requests_are_not_logged(client, caplog):
    caplog.set_level(logging.WARNING)
    post(client, SECRET.encode(), {SIGNATURE: SECRET, TIMESTAMP: SECRET})
    post(client, SECRET.encode(), key=SigningKey.generate())

    assert caplog.text == ""


# Receiving
def test_unknown_interaction_type_only_dispatches_the_event(client, received):
    types = []

    @client.listener()
    async def on_interaction(received_interaction):
        types.append(received_interaction.type.value)

    assert post(client, make_command(type=99)) == (202, b"")
    raise_event_errors(client)
    assert types == [99]
    assert received == []


def test_context_responds_through_the_callback(client):
    http = record_http(client, answer)

    @interaction.command(name="cmd")
    async def cmd(ctx):
        await ctx.send("Hello")
        await ctx.send("Again")

    client.add_interaction_command(cmd)

    assert post(client, make_command()) == (202, b"")
    raise_event_errors(client)
    assert http.requests == [
        ("POST", CALLBACK),
        ("POST", f"/webhooks/{APPLICATION_ID}/interaction-token"),
    ]
    assert http.calls[0].payload["type"] == 4


def test_context_has_the_raw_payload(client, received):
    payload = make_user_installed_interaction(new_field={"a": [1]})

    post(client, payload)

    raise_event_errors(client)
    (ctx,) = received
    assert ctx.envelope.new_field.a == (1,)
    assert ctx._payload == payload
    assert ctx.guild is None
    assert isinstance(ctx.author, discord.User)
    assert ctx.me is client.user


def test_same_events_as_the_gateway(client, received):
    def record(action):
        events = []
        dispatch = client._connection.dispatch

        def recorder(name, *args):
            events.append(name)
            dispatch(name, *args)

        client._connection.dispatch = recorder
        try:
            action()
        finally:
            client._connection.dispatch = dispatch
        return events

    for payload in (
        make_command(),
        make_component_interaction(),
        make_modal_interaction(),
        make_autocomplete_interaction(),
    ):
        gateway = record(
            lambda: run(client, feed(client, "INTERACTION_CREATE", payload))
        )
        http = record(lambda: post(client, payload))
        assert http == gateway
        assert "interaction" in http


def test_component_and_modal_handlers_run(client):
    handled = []

    @interaction.detect_component(custom_id="button")
    async def button(ctx):
        handled.append(ctx.custom_id)

    @interaction.detect_modal(custom_id="modal")
    async def modal(ctx):
        handled.append(ctx.custom_id)

    client.add_detect_component(button)
    client.add_detect_modal(modal)
    post(client, make_component_interaction())
    post(client, make_modal_interaction())

    raise_event_errors(client)
    assert handled == ["button", "modal"]


def test_waiter_gets_the_component(client):
    async def main():
        waiting = asyncio.create_task(client.wait_for_component("button"))
        await asyncio.sleep(0)
        async with serve(client) as endpoint:
            await endpoint.post(make_component_interaction())
            return await asyncio.wait_for(waiting, 1)

    assert run(client, main()).custom_id == "button"


def test_view_gets_the_component(client):
    clicked = []

    class View(discord.ui.View):
        @discord.ui.button(custom_id="button")
        async def button(self, received_interaction, button):
            clicked.append(received_interaction.id)

    async def main():
        client.add_view(View(timeout=None), message_id=MESSAGE_ID)
        async with serve(client) as endpoint:
            result = await endpoint.post(make_component_interaction())
            await asyncio.sleep(0.01)
            return result

    assert run(client, main()) == (202, b"")
    assert len(clicked) == 1


def test_command_error_goes_to_the_events(client):
    errors = []

    @interaction.command(name="cmd")
    async def cmd(ctx):
        raise RuntimeError(SECRET)

    @client.listener()
    async def on_interaction_command_error(ctx, error):
        errors.append(error)

    client.add_interaction_command(cmd)

    assert post(client, make_command(), adapter={"debug": True}) == (202, b"")
    assert [str(x) for x in errors] == [SECRET]
    assert [str(x) for x in client.event_errors] == [SECRET]


def test_request_does_not_wait_for_the_command(client):
    release = asyncio.Event()

    @interaction.command(name="cmd")
    async def cmd(ctx):
        await release.wait()

    client.add_interaction_command(cmd)

    async def main():
        async with serve(client) as endpoint:
            result = await endpoint.post(make_command())
            release.set()
            return result

    assert run(client, main()) == (202, b"")


def test_only_post_is_registered(client):
    async def main():
        async with serve(client) as endpoint:
            async with endpoint.server.get("/interactions") as response:
                return response.status

    assert run(client, main()) == 405


def test_handler_with_own_routing(client):
    adapter = AiohttpInteractionAdapter(client, public_key=PUBLIC_KEY)

    async def route(request):
        assert request.match_info["bot"] == "one"
        return await adapter.handle(request)

    async def main():
        app = web.Application()
        app.router.add_post("/bots/{bot}", route)
        body = b'{"type": 1}'
        async with TestClient(TestServer(app)) as server:
            async with server.post(
                "/bots/one", data=body, headers=signed_headers(body)
            ) as response:
                return await response.json()

    assert run(client, main()) == {"type": 1}


# Login without a gateway connection
def discord_api(client):
    """Fake the requests of ``login()`` and of command synchronization."""
    commands = fake_commands.install(client)
    command_request = client.http.request

    async def request(route, **kwargs):
        path = route.url.removeprefix(route.BASE)
        if path == "/users/@me":
            return make_bot_user()
        if path == "/oauth2/applications/@me":
            return {
                "id": str(BOT_ID),
                "name": "app",
                "description": "",
                "icon": None,
                "summary": "",
                "bot_public": True,
                "bot_require_code_grant": False,
                "verify_key": PUBLIC_KEY,
                "flags": 0,
                "owner": make_user(),
                "interactions_endpoint_url": "https://example.invalid/interactions",
            }
        if path.endswith("/callback"):
            commands.callbacks.append(kwargs["json"])
            return {
                "interaction": {"id": "300000000000000002", "type": 2},
                "resource": {"type": 4, "message": make_message()},
            }
        return await command_request(route, **kwargs)

    commands.callbacks = []
    client.http.request = request
    return commands


def test_works_after_login_without_run():
    client = interaction.Client(intents=discord.Intents.default())
    api = discord_api(client)

    @interaction.command(name="cmd", sync_command=True)
    async def cmd(ctx):
        assert ctx.me is client.user
        await ctx.send("Hello")

    client.add_interaction_command(cmd)
    results = []

    async def on_startup(app):
        await client.login("token")
        results.append(await client.apply_sync_commands())

    async def on_cleanup(app):
        await client.close()

    async def main():
        app = web.Application()
        app.on_startup.append(on_startup)
        app.on_cleanup.append(on_cleanup)
        async with serve(client, app=app) as endpoint:
            result = await endpoint.post(make_command())
            for _ in range(100):
                if api.callbacks:
                    break
                await asyncio.sleep(0.01)
            return result, client.is_ready()

    result, ready = asyncio.run(main())

    assert result == (202, b"")
    assert results[0].error is None and not results[0].failures
    assert api.count("create") == ["cmd"]
    assert [x["data"]["content"] for x in api.callbacks] == ["Hello"]
    assert not ready
    assert client.is_closed()


def test_client_that_is_not_logged_in(caplog):
    client = interaction.Client(intents=discord.Intents.default())

    async def main():
        async with serve(client) as endpoint:
            return [
                await endpoint.post(make_command()),
                (await endpoint.post({"type": 1}))[0],
                await endpoint.post(make_command(), {}),
            ]

    assert asyncio.run(main()) == [(503, b""), 200, (401, b"")]
    assert "not logged in" in caplog.text


def test_closed_client(client):
    async def main():
        async with serve(client) as endpoint:
            await client.close()
            return await endpoint.post(make_command())

    assert run(client, main()) == (503, b"")


# inline_handler
def inline(client, handler, payload=None):
    payload = make_command() if payload is None else payload
    return post(client, payload, adapter={"inline_handler": handler, "debug": True})


def test_inline_handler_returns_the_response(client, received):
    events = []
    client._connection.dispatch = lambda name, *args: events.append(name)
    contexts = []
    response = {"type": 4, "data": {"content": "안녕"}}

    async def handler(ctx):
        contexts.append(ctx)
        return response

    status, body = inline(client, handler)

    assert (status, json.loads(body)) == (200, response)
    (ctx,) = contexts
    assert isinstance(ctx, interaction.ApplicationContext)
    assert ctx.envelope.data.name == "cmd"
    assert ctx.responded
    assert events == [] and received == []


def test_inline_handler_does_not_get_a_ping(client):
    status, body = inline(client, pytest.fail, {"type": 1})

    assert (status, json.loads(body)) == (200, {"type": 1})


def test_inline_handler_works_without_login():
    client = interaction.Client(intents=discord.Intents.default())

    async def handler(ctx):
        return {"type": 8, "data": {"choices": []}}

    async def main():
        async with serve(client, inline_handler=handler) as endpoint:
            return await endpoint.post(make_autocomplete_interaction())

    assert asyncio.run(main())[0] == 200


def test_inline_deferral_is_completed_by_the_context(client):
    http = record_http(client, answer)

    async def handler(ctx):
        async def finish():
            await asyncio.sleep(0.02)
            await ctx.send("Done", hidden=True)

        handler.task = asyncio.create_task(finish())
        return {"type": 5, "data": {"flags": 64}}

    assert inline(client, handler)[0] == 200
    raise_event_errors(client)
    ((method, path),) = http.requests
    assert method == "PATCH"
    assert path.endswith("/interaction-token/messages/%40original")


@pytest.mark.parametrize("result", [None, {"type": 4, "data": {"content": "2"}}])
def test_inline_handler_that_used_the_callback(client, result):
    http = record_http(client, answer)

    async def handler(ctx):
        await ctx.send("1")
        return result

    assert inline(client, handler) == (202, b"")
    assert http.requests == [("POST", CALLBACK)]
    assert client.event_errors == []


@pytest.mark.parametrize(
    "result",
    [
        None,
        "text",
        {},
        {"type": "4"},
        {"type": discord.InteractionResponseType.channel_message},
        {"type": 4, "data": "text"},
        {"type": 4, "data": {"content": object()}},
    ],
)
def test_inline_handler_with_an_invalid_result(client, result):
    async def handler(ctx):
        return result

    assert inline(client, handler) == (500, b"")
    assert isinstance(client.event_errors[0], (TypeError, RuntimeError))


def test_inline_handler_error_does_not_leak(client):
    async def handler(ctx):
        raise ValueError(SECRET)

    assert inline(client, handler) == (500, b"")
    assert [str(x) for x in client.event_errors] == [SECRET]


def test_inline_handler_error_after_the_callback(client):
    record_http(client, answer)

    async def handler(ctx):
        await ctx.defer()
        raise ValueError(SECRET)

    assert inline(client, handler) == (202, b"")
    assert len(client.event_errors) == 1


def test_inline_handler_that_cancels_itself(client):
    async def handler(ctx):
        raise asyncio.CancelledError

    assert inline(client, handler) == (500, b"")


@pytest.mark.parametrize("deferred", [False, True])
def test_inline_handler_that_is_too_slow(client, monkeypatch, deferred):
    monkeypatch.setattr(aiohttp_interactions, "_INLINE_TIMEOUT", 0.05)
    record_http(client, answer)
    events = []

    async def handler(ctx):
        if deferred:
            await ctx.defer()
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            events.append("cancelled")
            raise

    assert inline(client, handler) == (202 if deferred else 500, b"")
    assert events == ["cancelled"]
    (error,) = client.event_errors
    assert isinstance(error, asyncio.TimeoutError)


def test_inline_handler_that_ignores_its_cancellation(client, monkeypatch):
    monkeypatch.setattr(aiohttp_interactions, "_INLINE_TIMEOUT", 0.05)

    async def handler(ctx):
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            await asyncio.sleep(0.3)
        return {"type": 4, "data": {"content": "late"}}

    async def main():
        async with serve(client, inline_handler=handler) as endpoint:
            start = time.monotonic()
            result = await endpoint.post(make_command())
            return result, time.monotonic() - start

    result, seconds = run(client, main())
    assert result == (500, b"")
    assert seconds < 0.3


def test_inline_handler_has_time_before_discord_gives_up():
    assert aiohttp_interactions._INLINE_TIMEOUT == 2.5


def test_inline_handler_and_an_unknown_type(client):
    assert inline(client, pytest.fail, make_command(type=99)) == (400, b"")
    assert client.event_errors == []


def test_inline_handler_must_be_callable(client):
    with pytest.raises(TypeError, match="inline_handler"):
        AiohttpInteractionAdapter(client, public_key=PUBLIC_KEY, inline_handler={})
