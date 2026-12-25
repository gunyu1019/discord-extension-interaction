"""A fake of Discord's application command endpoints, for synchronization tests."""

import asyncio
import copy
import re

from discord.ext.interaction.decorator_command import Command

from tests.helpers import APPLICATION_ID, make_http_error

_PATH = re.compile(
    r"/applications/(?P<app>\d+)(/guilds/(?P<guild>\d+))?/commands(/(?P<id>\d+))?"
)
_NAMES = {
    ("GET", False): "list",
    ("GET", True): "get",
    ("POST", False): "create",
    ("PATCH", True): "edit",
    ("DELETE", True): "delete",
    ("PUT", False): "overwrite",
}
_LOCALIZED = ("name_localizations", "description_localizations")


def payload(command_id, name, type=1, description="No description.", **fields):
    """A command as Discord returns it."""
    return {
        "id": str(command_id),
        "application_id": str(APPLICATION_ID),
        "name": name,
        "type": type,
        "description": description,
        "default_member_permissions": None,
        "version": "1",
        **fields,
    }


def command(name, description="No description.", **kwargs):
    async def callback(ctx):
        pass

    return Command(callback, name=name, description=description, **kwargs)


class FakeCommands:
    """Keeps the commands of every scope and records every request.

    Attributes
    ----------
    scopes: dict[int | None, dict[str, dict]]
        Guild ID (``None``: global) -> command ID -> command.
    calls: list[tuple[str, int | None, str | None]]
        Operation, guild ID and the name (create) or ID (get, edit, delete).
    bodies: list
        The JSON body of each entry in ``calls``.
    errors: dict[tuple, Exception]
        Raised for the operation, or for ``(operation, name or ID)``, until removed.
    delays: dict[str, float]
        Seconds an operation is in flight.
    """

    def __init__(self, *commands, guilds=None):
        self.scopes = {None: {x["id"]: x for x in commands}}
        for guild_id, guild_commands in (guilds or {}).items():
            self.scopes[guild_id] = {
                x["id"]: {**x, "guild_id": str(guild_id)} for x in guild_commands
            }
        self.calls = []
        self.bodies = []
        self.errors = {}
        self.delays = {}
        self.next_id = 1000

    @property
    def commands(self):
        return self.scopes[None]

    def count(self, operation, guild=None):
        """The arguments of every request of that kind in one scope."""
        return [x[2] for x in self.calls if x[:2] == (operation, guild)]

    def names(self, guild=None):
        return sorted(x["name"] for x in self.scopes.get(guild, {}).values())

    @property
    def writes(self):
        return [x[:1] + x[2:] for x in self.calls if x[0] not in ("list", "get")]

    async def __call__(self, route, *, json=None, params=None, **kwargs):
        match = _PATH.fullmatch(route.url.removeprefix(route.BASE))
        assert match, f"Unexpected request: {route.method} {route.url}"
        assert match["app"] == str(APPLICATION_ID)
        operation = _NAMES[route.method, match["id"] is not None]
        guild = match["guild"] and int(match["guild"])
        argument = match["id"] or (json["name"] if operation == "create" else None)
        self.calls.append((operation, guild, argument))
        self.bodies.append(copy.deepcopy(json))
        await asyncio.sleep(self.delays.get(operation, 0))
        error = self.errors.get(operation) or self.errors.get((operation, argument))
        if error is not None:
            raise error
        commands = self.scopes.setdefault(guild, {})
        if match["id"] and match["id"] not in commands:
            raise make_http_error(404, code=10063, message="Unknown command")
        return copy.deepcopy(
            getattr(self, "_" + operation)(commands, guild, argument, json, params)
        )

    def _list(self, commands, guild, argument, json, params):
        if (params or {}).get("with_localizations") == "true":
            return list(commands.values())
        return [
            {k: v for k, v in x.items() if k not in _LOCALIZED}
            for x in commands.values()
        ]

    def _get(self, commands, guild, argument, json, params):
        return commands[argument]

    def _new(self, commands, guild, json):
        key = (json["name"], json["type"])
        known = [x for x in commands.values() if (x["name"], x["type"]) == key]
        if known:
            command_id = known[0]["id"]
        else:
            self.next_id += 1
            command_id = str(self.next_id)
        fields = {**json, "description": json.get("description") or ""}
        data = {**payload(command_id, json["name"]), **fields, "id": command_id}
        if guild is not None:
            data["guild_id"] = str(guild)
        return data

    def _create(self, commands, guild, argument, json, params):
        data = self._new(commands, guild, json)
        commands[data["id"]] = data
        return data

    def _edit(self, commands, guild, argument, json, params):
        commands[argument].update(json)
        return commands[argument]

    def _delete(self, commands, guild, argument, json, params):
        del commands[argument]

    def _overwrite(self, commands, guild, argument, json, params):
        kept = [x for x in commands.values() if x["type"] == 4]
        if kept and not any(x["type"] == 4 for x in json):
            raise make_http_error(400, code=50240, message="Entry point is missing")
        new = [self._new(commands, guild, x) for x in json]
        commands.clear()
        commands.update({x["id"]: x for x in new})
        return new


def install(client, *commands, guilds=None) -> FakeCommands:
    """Answer the command requests of ``client``; any other request fails."""
    fake = FakeCommands(*commands, guilds=guilds)
    client.http.request = fake
    client._application_id_value = APPLICATION_ID
    return fake
