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

from .interaction import InteractionContext, create_context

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
    """Receives interactions through an aiohttp web server instead of the gateway.

    Set the public HTTPS address of the route as the "Interactions Endpoint URL" in
    the Discord Developer Portal. Discord then sends every interaction there, and none
    to the gateway.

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

    Received interactions run the same commands, component and modal handlers,
    ``wait_for`` calls, Views and events as those of the gateway. The request is
    answered with ``202`` and no body as soon as they are scheduled, and the context
    responds through Discord's callback endpoint. The process has to keep running
    after the request, which some serverless platforms do not allow; use
    ``inline_handler`` there.

    The client has to be logged in with :meth:`discord.Client.login`, in the event loop
    of the web server. It never becomes ready: there is no ``on_ready``,
    :meth:`~discord.Client.wait_until_ready` waits forever, no guild is in the cache
    and commands are not synchronized automatically.

    Responses to requests, none of which has a body unless noted:

    ========  =================================================================
    ``200``   PONG for a PING, or the result of ``inline_handler`` (JSON body).
    ``202``   The interaction was accepted.
    ``400``   Signed by Discord, but not an interaction, or the request is broken.
    ``401``   The signature is missing, malformed or wrong, the timestamp is too far
              from the current time, or the interaction was received before.
    ``408``   The body did not arrive within 3 seconds.
    ``413``   The body is larger than ``max_body_size``.
    ``500``   The interaction could not be processed, or ``inline_handler`` failed or
              ran out of time before anything was sent.
    ``503``   The client is not logged in in this event loop, or is closed.
    ========  =================================================================

    Parameters
    ----------
    client: discord.Client
        The client that has the commands.
    public_key: str | bytes
        The "Public Key" of the application in the Discord Developer Portal, as
        hexadecimal characters or as 32 bytes.
    inline_handler: Optional[Callable[[InteractionContext], Awaitable[Optional[dict]]]]
        A coroutine function that gets the context of every interaction and returns the
        whole `interaction response`_, e.g. ``{"type": 4, "data": {"content": "Hi"}}``,
        which becomes the body of the HTTP response. No registered command, component
        handler, View or event runs. The raw interaction is ``ctx.envelope``.

        It may also respond through the context and return ``None``. If it does both,
        the returned value is dropped, since an interaction has one initial response.
        After a value was returned, ``ctx.send()`` sends a followup message or completes
        the deferral, for example in a task the handler has started.

        It has 2.5 seconds, as Discord waits for 3. After that it is cancelled and the
        user sees that the application did not respond, unless it had responded through
        the context. This and its exceptions are reported to ``client.on_error`` with
        the event name ``"inline_handler"``.
    max_timestamp_age: float
        How many seconds the signed timestamp may differ from the clock of this server,
        in both directions. Anyone who gets hold of a signed request could send it
        again, so old ones are refused. Discord names no limit. The default of five
        minutes tolerates a clock that is slightly wrong; a repeated interaction within
        that time is refused by its ID. IDs are remembered in this adapter only, so a
        lower value is useful with several server processes.
    max_body_size: int
        The largest accepted body in bytes, whatever the ``client_max_size`` of the
        web application is. Discord sends uploaded files as links, so the default of
        1 MiB is far more than an interaction needs.

    Raises
    ------
    ValueError
        The public key or a limit is invalid.

    .. _interaction response:
        https://docs.discord.com/developers/interactions/receiving-and-responding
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
        """Receive the interactions that are posted to a path of a web application.

        Parameters
        ----------
        app: aiohttp.web.Application
            The application to add the route to.
        path: str
            The path of the "Interactions Endpoint URL", e.g. ``"/interactions"``.
        """
        app.router.add_post(path, self.handle)

    async def handle(self, request: web.Request) -> web.Response:
        """The request handler, for applications that do their own routing.

        Nothing in front of it may change the body, since the signature covers its
        exact bytes.

        Parameters
        ----------
        request: aiohttp.web.Request
            The request, which does not have to be verified yet.

        Returns
        -------
        aiohttp.web.Response
            The response to return.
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
