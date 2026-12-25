"""A local Discord for the tests: the REST API and the gateway on one aiohttp server.

``MockDiscord.run(client)`` logs a real client in and connects it over real sockets::

    async with mock_discord.run(client):
        response = await mock_discord.interact(command("ping"))
"""

import asyncio
import contextlib
import itertools
import json
import re
from typing import Any, NamedTuple
from unittest import mock

import discord
from aiohttp import web
from aiohttp.test_utils import TestServer
from discord.gateway import DiscordWebSocket
from discord.http import Route

APPLICATION_ID = 1
USER_ID = 2
GUILD_ID = 10
CHANNEL_ID = 11
ROLE_ID = 12
MESSAGE_ID = 20

TIME = "2026-01-01T00:00:00+00:00"
_ids = itertools.count(1000)


# Objects of Discord, with the fields that discord.py needs
def user(id: int = USER_ID, name: str = "tester", **fields) -> dict:
    data = {"id": str(id), "username": name, "discriminator": "0", "avatar": None}
    return {**data, **fields}


def member(permissions: discord.Permissions = discord.Permissions.none()) -> dict:
    return {
        "user": user(),
        "roles": [],
        "joined_at": TIME,
        "deaf": False,
        "mute": False,
        "flags": 0,
        "permissions": str(permissions.value),
    }


def role(id: int = ROLE_ID, name: str = "role") -> dict:
    return {
        "id": str(id),
        "name": name,
        "permissions": "0",
        "position": 0,
        "color": 0,
        "colors": {"primary_color": 0},
        "hoist": False,
        "managed": False,
        "mentionable": False,
        "flags": 0,
    }


def message(content: str = "", id: int = MESSAGE_ID, **fields) -> dict:
    data = {
        "id": str(id),
        "channel_id": str(CHANNEL_ID),
        "author": user(),
        "content": content,
        "timestamp": TIME,
        "edited_timestamp": None,
        "tts": False,
        "mention_everyone": False,
        "mentions": [],
        "mention_roles": [],
        "attachments": [],
        "embeds": [],
        "components": [],
        "pinned": False,
        "type": 0,
        "flags": 0,
    }
    return {**data, **fields}


CHANNEL = {
    "id": str(CHANNEL_ID),
    "type": 0,
    "name": "general",
    "position": 0,
    "permission_overwrites": [],
    "nsfw": False,
    "parent_id": None,
}
GUILD = {
    "id": str(GUILD_ID),
    "name": "guild",
    "owner_id": str(USER_ID),
    "member_count": 1,
    "roles": [role(GUILD_ID, "@everyone"), role()],
    "channels": [CHANNEL],
    "members": [],
    "threads": [],
    "stage_instances": [],
    "guild_scheduled_events": [],
    "soundboard_sounds": [],
}


# Payloads of INTERACTION_CREATE
def interaction_payload(type: int, data: dict, **fields) -> dict:
    payload = {
        "id": str(next(_ids)),
        "application_id": str(APPLICATION_ID),
        "type": type,
        "token": "token",
        "version": 1,
        "data": data,
        "guild_id": str(GUILD_ID),
        "channel": CHANNEL,
        "member": member(),
        "locale": "en-US",
        "attachment_size_limit": 10485760,
        "app_permissions": "0",
    }
    return {**payload, **fields}


def option(name: str, value: Any = None, type: int = 3, **fields) -> dict:
    """An option of a command. ``type`` 1 is a subcommand, 2 a subcommand group."""
    key = "options" if type in (1, 2) else "value"
    return {"name": name, "type": type, key: value, **fields}


def command(name: str, *options: dict, type: int = 1, data=None, **fields) -> dict:
    data = {"id": "100", "name": name, "type": type, **(data or {})}
    return interaction_payload(2, {**data, "options": list(options)}, **fields)


def autocomplete(name: str, *options: dict) -> dict:
    data = {"id": "100", "name": name, "type": 1, "options": list(options)}
    return interaction_payload(4, data)


def component(custom_id: str, type: int = 2, *, data=None, **fields) -> dict:
    """A click on a button, or with another ``type`` the use of a select menu."""
    data = {"custom_id": custom_id, "component_type": type, **(data or {})}
    return interaction_payload(3, data, message=message("panel"), **fields)


def modal(custom_id: str, *inputs: dict, **data) -> dict:
    """A submitted modal; every input is wrapped into a Label."""
    components = [{"type": 18, "id": 1, "component": x} for x in inputs]
    return interaction_payload(
        5, {"custom_id": custom_id, "components": components, **data}
    )


class Request(NamedTuple):
    """A request of the client. ``json`` is the ``payload_json`` if it has files."""

    method: str
    path: str
    json: Any
    files: dict[str, bytes]
    authorization: str | None


class MockDiscord:
    def __init__(self):
        self.requests: list[Request] = []
        # The application commands by scope: a guild ID, or None for the global ones.
        self.commands: dict[str | None, list[dict]] = {}
        self._received = asyncio.Condition()
        self._socket: web.WebSocketResponse | None = None

        self.app = web.Application()
        self.app.router.add_get("/gateway", self._handle_gateway)
        self.app.router.add_route("*", "/api{path:/.*}", self._handle_request)

    @contextlib.asynccontextmanager
    async def serve(self):
        """Run the server and send the requests of discord.py to it."""
        async with TestServer(self.app) as server:
            api, gateway = server.make_url("/api"), server.make_url("/gateway")
            with (
                mock.patch.object(Route, "BASE", str(api)),
                mock.patch.object(DiscordWebSocket, "DEFAULT_GATEWAY", gateway),
            ):
                yield server

    @contextlib.asynccontextmanager
    async def run(self, client: discord.Client):
        """Run the server with ``client`` logged in, connected and ready."""
        async with self.serve():
            async with client:
                await client.login("token")
                connection = asyncio.create_task(client.connect())
                ready = asyncio.create_task(client.wait_until_ready())
                await asyncio.wait(
                    (connection, ready), return_when=asyncio.FIRST_COMPLETED
                )
                if connection.done():
                    connection.result()  # Raises why the client could not connect.
                yield self
            await connection

    # What the tests do
    async def send(self, event: str, data: dict) -> None:
        """Send an event to the client through the gateway."""
        await self._socket.send_json({"op": 0, "s": 2, "t": event, "d": data})

    async def invalidate_session(self) -> None:
        """Make the client identify again, which ends with another READY."""
        await self._socket.send_json({"op": 9, "d": False})

    async def interact(self, payload: dict) -> Any:
        """Send an interaction and return the initial response of the client."""
        await self.send("INTERACTION_CREATE", payload)
        path = f"/interactions/{payload['id']}/token/callback"
        return (await self.wait_for("POST", path)).json

    async def wait_for(self, method: str, path: str) -> Request:
        """The first request to an endpoint; waits if the client did not send it yet.

        ``path`` is a pattern, for IDs that are not known.
        """

        def find():
            for request in self.requests:
                if request.method == method and re.fullmatch(path, request.path):
                    return request

        async with self._received:
            return await self._received.wait_for(find)

    # The gateway
    async def _handle_gateway(self, request: web.Request) -> web.WebSocketResponse:
        self._socket = socket = web.WebSocketResponse()
        await socket.prepare(request)
        await socket.send_json({"op": 10, "d": {"heartbeat_interval": 45000}})
        async for received in socket:
            data = received.json()
            code = data["op"]
            if code == 1:  # Heartbeat
                await socket.send_json({"op": 11})
            elif code == 2:  # Identify
                ready = {
                    "v": 10,
                    "user": user(APPLICATION_ID, "bot", bot=True),
                    "application": {"id": str(APPLICATION_ID), "flags": 0},
                    "guilds": [GUILD],
                    "session_id": "session",
                    "shard": data["d"].get("shard", [0, 1]),
                    "resume_gateway_url": str(request.url.with_scheme("ws")),
                }
                await socket.send_json({"op": 0, "s": 1, "t": "READY", "d": ready})
        return socket

    # The REST API
    async def _handle_request(self, request: web.Request) -> web.Response:
        body, files = None, {}
        if request.content_type == "multipart/form-data":
            for name, value in (await request.post()).items():
                if name == "payload_json":
                    body = json.loads(value)
                else:
                    files[value.filename] = value.file.read()
        elif request.can_read_body:
            body = await request.json()

        path = request.match_info["path"]
        received = Request(
            request.method, path, body, files, request.headers.get("Authorization")
        )
        status, response = self._respond(received)
        async with self._received:
            self.requests.append(received)
            self._received.notify_all()
        if response is None:
            return web.Response(status=status)
        # discord.py compares the whole header, so there must be no charset in it.
        return web.Response(
            status=status,
            body=json.dumps(response).encode(),
            headers={"Content-Type": "application/json"},
        )

    def _respond(self, request: Request) -> tuple[int, Any]:
        method, path, body, _, authorization = request
        if path == "/users/@me":
            return 200, user(APPLICATION_ID, "bot", bot=True)
        if path == "/oauth2/applications/@me":
            return 200, {
                "id": str(APPLICATION_ID),
                "name": "bot",
                "description": "",
                "icon": None,
                "bot_public": True,
                "bot_require_code_grant": False,
                "owner": user(),
                "verify_key": "",
            }
        if found := re.fullmatch(
            r"/applications/\d+(?:/guilds/(\d+))?/commands(?:/(\d+))?", path
        ):
            return self._respond_to_commands(method, *found.groups(), body)
        if path.endswith("/permissions"):
            if authorization != "Bearer oauth":
                return 403, {"code": 50001, "message": "Missing Access"}
            ids = {"id": "5", "application_id": "1", "guild_id": str(GUILD_ID)}
            return 200, {**ids, **body}
        if method == "DELETE":
            return 204, None
        if path.endswith("/callback"):
            interaction = {"id": "1", "type": 2}
            resource = {"type": body["type"]}
            if body["type"] in (4, 7):
                resource["message"] = self._to_message(body["data"])
                interaction["response_message_id"] = resource["message"]["id"]
            return 200, {"interaction": interaction, "resource": resource}
        if path.startswith("/webhooks/") or "/messages" in path:
            return 200, self._to_message(body or {})
        return 404, {"code": 0, "message": f"MockDiscord has no {method} {path}"}

    def _respond_to_commands(
        self, method: str, guild_id: str | None, command_id: str | None, body: Any
    ) -> tuple[int, Any]:
        commands = self.commands.setdefault(guild_id, [])
        if method == "GET":
            return 200, commands
        if method in ("POST", "PUT"):
            if method == "PUT":  # Replaces all commands.
                commands.clear()
            for command in body if method == "PUT" else [body]:
                ids = {"id": str(next(_ids)), "application_id": str(APPLICATION_ID)}
                commands.append({**ids, "version": "1", **command})
            return (200, commands) if method == "PUT" else (201, commands[-1])
        found = next(x for x in commands if x["id"] == command_id)
        if method == "DELETE":
            commands.remove(found)
            return 204, None
        found.update(body)
        return 200, found

    @staticmethod
    def _to_message(body: dict) -> dict:
        """The message that Discord makes of what the client sent."""
        sent = {k: body[k] for k in ("content", "flags", "components") if body.get(k)}
        return message(id=next(_ids), **sent)
