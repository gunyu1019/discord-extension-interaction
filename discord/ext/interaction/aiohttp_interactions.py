"""MIT License

Copyright (c) 2021 gunyu1019

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

import asyncio
import copy
import json
import logging
import math
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any

import discord
from aiohttp import web
from discord.enums import try_enum

from .contexts import InteractionContext, create_context

try:
    from nacl.exceptions import BadSignatureError
    from nacl.signing import VerifyKey
except ImportError as error:
    raise ImportError(
        "Receiving interactions over HTTP needs PyNaCl. "
        'Install it with: pip install "discord-extension-interaction[http]"'
    ) from error

__all__ = ["AiohttpInteractionAdapter"]

log = logging.getLogger(__name__)

# Discord drops an interaction without an initial response after 3 seconds.
_BODY_TIMEOUT = 3.0
_INLINE_TIMEOUT = 2.5

InlineHandler = Callable[[InteractionContext], Awaitable[dict[str, Any] | None]]


def _parse_public_key(public_key: str | bytes) -> VerifyKey:
    # The messages never contain the value: it may be a token passed by mistake.
    if isinstance(public_key, str):
        # bytes.fromhex() would ignore spaces.
        if not re.fullmatch(r"[0-9a-fA-F]{64}", public_key):
            raise ValueError(
                "public_key must be the 64 hexadecimal characters of the "
                '"Public Key" in the Discord Developer Portal.'
            )
        public_key = bytes.fromhex(public_key)
    elif not isinstance(public_key, bytes):
        raise TypeError(
            f"public_key must be str or bytes, not {type(public_key).__name__}"
        )
    elif len(public_key) != 32:
        raise ValueError("public_key must be 32 bytes long.")
    return VerifyKey(public_key)


class AiohttpInteractionAdapter:
    """Receives interactions with an aiohttp web server instead of the gateway.

    Set the public HTTPS URL of the route as the "Interactions Endpoint URL" in the
    Discord Developer Portal. All interactions are then sent to this URL instead of the
    gateway.

    .. code-block:: python

        async def on_startup(app):
            await client.login("BOT_TOKEN")
            await client.apply_sync_commands()

        async def on_cleanup(app):
            await client.close()

        app = web.Application()
        AiohttpInteractionAdapter(client, public_key=PUBLIC_KEY).register(
            app, "/interactions"
        )
        app.on_startup.append(on_startup)
        app.on_cleanup.append(on_cleanup)

    Interactions are passed to the same commands, handlers, ``wait_for`` calls, Views
    and events as with the gateway. The adapter responds to the request with ``202`` and
    an empty body as soon as the processing is scheduled, and the context sends its
    response to the callback endpoint of Discord. The process must therefore keep
    running after the request. On serverless platforms that do not support this, use
    ``inline_handler``.

    The client must be logged in with :meth:`discord.Client.login` in the event loop of
    the web server. It does not become ready: ``on_ready`` is not dispatched,
    :meth:`~discord.Client.wait_until_ready` waits indefinitely, the cache contains no
    guilds, and commands are not synchronized automatically.

    Status codes of the responses. The body is empty unless noted otherwise.

    ========  ==========================================================================
    ``200``   PONG in response to a PING, or the result of ``inline_handler`` (JSON
              body).
    ``202``   The interaction was accepted.
    ``400``   The signature is valid, but the request is not an interaction or is
              malformed.
    ``401``   The signature is missing or invalid, the timestamp differs too much from
              the current time, or the interaction was already received.
    ``408``   The body was not received within 3 seconds.
    ``413``   The body exceeds ``max_body_size``.
    ``500``   The interaction could not be processed, or ``inline_handler`` failed or
              timed out before sending a response.
    ``503``   The client is closed or not logged in in this event loop.
    ========  ==========================================================================

    Parameters
    ----------
    client: discord.Client
        The client on which the commands are registered.
    public_key: str | bytes
        The "Public Key" of the application in the Discord Developer Portal, as a
        hexadecimal string or 32 bytes.
    inline_handler: Optional[Callable[[InteractionContext], Awaitable[Optional[dict]]]]
        A coroutine function that receives the context of each interaction and returns
        the complete `interaction response
        <https://docs.discord.com/developers/interactions/receiving-and-responding>`__,
        such as ``{"type": 4, "data": {"content": "Hi"}}``, which is sent as the body of
        the HTTP response. Registered commands, handlers, Views and events are not
        executed. The raw data of the interaction is available as ``ctx.envelope``.

        The function can also respond through the context and return ``None``. If it
        does both, the return value is ignored, as an interaction has only one first
        response. After a value is returned, ``ctx.send()`` sends a follow-up or
        completes the deferred response, for example in a task started by the function.

        The time limit is 2.5 seconds, as Discord waits for 3 seconds. After that, the
        function is cancelled, and Discord displays that the application did not
        respond, unless a response was sent through the context. Timeouts and exceptions
        are passed to ``client.on_error`` with the event name ``"inline_handler"``.
    max_timestamp_age: float
        The maximum difference in seconds between the signed timestamp and the clock of
        the server, in both directions. Older requests are rejected to prevent replay
        attacks. Discord does not specify a limit. The default of 5 minutes tolerates
        small deviations of the clock, and interactions that are repeated within this
        time are rejected by their ID. The IDs are stored only in this adapter, so a
        lower value is recommended if multiple server processes are used.
    max_body_size: int
        The maximum size of the body in bytes, regardless of ``client_max_size`` of the
        web application. Discord sends uploaded files as links, so the default of 1 MiB
        is sufficient.

    Raises
    ------
    ValueError
        The public key or a limit is invalid.
    """

    def __init__(
        self,
        client: discord.Client,
        *,
        public_key: str | bytes,
        inline_handler: InlineHandler | None = None,
        max_timestamp_age: float = 300.0,
        max_body_size: int = 1024 * 1024,
    ):
        if inline_handler is not None and not callable(inline_handler):
            raise TypeError("inline_handler must be a coroutine function")
        # Every comparison with NaN is false, which would accept any timestamp.
        if not (math.isfinite(max_timestamp_age) and max_timestamp_age > 0):
            raise ValueError("max_timestamp_age must be a positive number of seconds")
        if max_body_size <= 0:
            raise ValueError("max_body_size must be positive")

        self.client = client
        self.inline_handler = inline_handler
        self.max_timestamp_age = max_timestamp_age
        self.max_body_size = max_body_size
        self._verify_key = _parse_public_key(public_key)
        # ID of each received interaction -> when its timestamp gets too old.
        self._received: dict[str, float] = {}
        # The event loop only keeps weak references to tasks.
        self._tasks: set[asyncio.Task] = set()

    def register(self, app: web.Application, path: str) -> None:
        """Add a route to a web application that receives interactions.

        Parameters
        ----------
        app: aiohttp.web.Application
            The application to which the route is added.
        path: str
            The path of the "Interactions Endpoint URL", such as ``"/interactions"``.
        """
        app.router.add_post(path, self.handle)

    async def handle(self, request: web.Request) -> web.Response:
        """The request handler, for applications that define their own routes.

        The body must not be modified before the handler is called, as the signature is
        verified with the original bytes.

        Parameters
        ----------
        request: aiohttp.web.Request
            The request. It does not need to be verified in advance.

        Returns
        -------
        aiohttp.web.Response
            The response to the request.
        """
        # Nothing of the request is trusted, or worth a log entry, until it is verified.
        signature = request.headers.get("X-Signature-Ed25519", "")
        timestamp = request.headers.get("X-Signature-Timestamp", "")
        if (
            not re.fullmatch(r"[0-9a-fA-F]{128}", signature)
            or not re.fullmatch(r"[0-9]{1,15}", timestamp)
            or abs(time.time() - int(timestamp)) > self.max_timestamp_age
        ):
            return web.Response(status=401)

        body = await self._read_body(request)
        if isinstance(body, web.Response):
            return body
        try:
            self._verify_key.verify(
                timestamp.encode("ascii") + body, bytes.fromhex(signature)
            )
        except BadSignatureError:
            return web.Response(status=401)

        try:
            data = json.loads(body)
        except (ValueError, RecursionError):
            return web.Response(status=400)
        # ``True`` would be equal to the type of a PING.
        if not isinstance(data, dict) or type(data.get("type")) is not int:
            return web.Response(status=400)
        if data["type"] == discord.InteractionType.ping.value:
            return web.json_response(
                {"type": discord.InteractionResponseType.pong.value}
            )
        if not isinstance(data.get("id"), str):
            return web.Response(status=400)

        if self.inline_handler is None and not self._is_client_usable():
            log.error(
                "An interaction was received, but the client is not logged in "
                "in the event loop of the web server, or it is closed."
            )
            return web.Response(status=503)
        if self._is_repeated(data["id"], int(timestamp)):
            return web.Response(status=401)

        # aiohttp would answer an exception with a page, which has the traceback in
        # debug mode.
        try:
            if self.inline_handler is not None:
                return await self._respond_inline(data)
            # The same entry point as the gateway. It only schedules user code.
            self.client._connection.parsers["INTERACTION_CREATE"](data)
        except Exception:
            log.exception("Could not process an interaction received over HTTP.")
            return web.Response(status=500)
        return web.Response(status=202)

    async def _read_body(self, request: web.Request) -> bytes | web.Response:
        """The raw body, or the response if it is too large, too slow or broken."""
        limit = self.max_body_size

        async def read() -> bytes | None:
            body = bytearray()
            # Not request.read(), whose limit belongs to the application. The size is
            # that of the decompressed data.
            async for chunk in request.content.iter_any():
                body += chunk
                if len(body) > limit:
                    return None
            # Returns what a middleware has read before, if it did.
            return bytes(body) or await request.read()

        if request.content_length is not None and request.content_length > limit:
            return web.Response(status=413)
        try:
            body = await asyncio.wait_for(read(), _BODY_TIMEOUT)
        except asyncio.TimeoutError:
            return web.Response(status=408)
        except Exception:
            # The connection was lost, or the transfer or content encoding is invalid.
            return web.Response(status=400)
        if body is None or len(body) > limit:
            return web.Response(status=413)
        return body

    def _is_client_usable(self) -> bool:
        # login() sets both. Tasks for another loop would be created from the wrong
        # thread or never run.
        client = self.client
        return (
            not client.is_closed()
            and client.user is not None
            and client.loop is asyncio.get_running_loop()
        )

    def _is_repeated(self, interaction_id: str, timestamp: int) -> bool:
        """Whether an interaction was received before. Remembers it if not."""
        now = time.time()
        # Roughly in order of expiry, and only what Discord has signed gets in here.
        while self._received:
            oldest = next(iter(self._received))
            if self._received[oldest] >= now:
                break
            del self._received[oldest]
        if interaction_id in self._received:
            return True
        self._received[interaction_id] = timestamp + self.max_timestamp_age
        return False

    # Inline responses
    async def _respond_inline(self, data: dict[str, Any]) -> web.Response:
        # discord.py changes what it parses.
        payload = copy.deepcopy(data)
        interaction = discord.Interaction(data=data, state=self.client._connection)
        ctx = create_context(interaction, self.client, payload)
        if ctx is None:
            log.warning("Received an interaction of unknown type %d.", data["type"])
            return web.Response(status=400)

        task = asyncio.create_task(self._run_inline_handler(ctx))
        try:
            # wait_for() would wait on for a handler that ignores its cancellation.
            await asyncio.wait({task}, timeout=_INLINE_TIMEOUT)
        finally:
            finished = task.done()
            if not finished:
                task.cancel()
        if finished:
            text = None if task.cancelled() else task.result()
        else:
            text = None
            self._report_error(
                ctx,
                asyncio.TimeoutError(
                    f"inline_handler did not return within {_INLINE_TIMEOUT} seconds."
                ),
            )

        if text is not None:
            return web.Response(text=text, content_type="application/json")
        # Discord wants 202 without a body if the callback endpoint was used.
        answered = ctx._initial_response_type is not None
        return web.Response(status=202 if answered else 500)

    async def _run_inline_handler(self, ctx: InteractionContext) -> str | None:
        """Run the handler and return the JSON to respond with.

        ``None`` if there is nothing to respond with. Does not raise exceptions.
        """
        try:
            response = await discord.utils.maybe_coroutine(self.inline_handler, ctx)
            if response is None:
                if ctx._initial_response_type is None:
                    raise RuntimeError(
                        "inline_handler returned None without responding "
                        "to the interaction."
                    )
                return None
            if not isinstance(response, dict) or type(response.get("type")) is not int:
                raise TypeError(
                    "inline_handler must return an interaction response, "
                    'a dict with an integer "type", or None.'
                )
            data = response.get("data")
            if data is not None and not isinstance(data, dict):
                raise TypeError('"data" of the interaction response must be a dict.')
            text = json.dumps(response)
            hidden = bool(((data or {}).get("flags") or 0) & 64)

            # A task of the handler may be sending a response right now.
            async with ctx._response_lock:
                if ctx._initial_response_type is not None:
                    log.warning(
                        "The result of inline_handler was dropped, because the "
                        "interaction has already been responded to."
                    )
                    return None
                ctx._set_initial_response(
                    try_enum(discord.InteractionResponseType, response["type"])
                )
                if ctx.deferred:
                    ctx._deferred_hidden = hidden
            return text
        except Exception as error:
            self._report_error(ctx, error)
            return None

    def _report_error(self, ctx: InteractionContext, error: Exception) -> None:
        """Pass an exception to ``client.on_error`` without waiting for it."""

        async def fail(_):
            raise error

        # What discord.py runs event listeners with. Unlike dispatch(), this also works
        # for a client that is not logged in.
        task = asyncio.create_task(
            self.client._run_event(fail, "inline_handler", ctx),
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
