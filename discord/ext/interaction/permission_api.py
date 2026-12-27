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

# The permissions that the members of a guild set for its commands, edited over the REST
# API of Discord. The module permission declares who sees a command in the first place.

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Iterable
from typing import Any, NamedTuple, Protocol

import discord
from discord.http import Route

from .enums import CommandPermissionType

__all__ = ["CommandPermission", "GuildCommandPermissions", "CommandPermissionsAPI"]

_log = logging.getLogger(__name__)

_MAX_PERMISSIONS = 100
_MAX_ATTEMPTS = 5
_USER_AGENT = (
    "DiscordBot (https://github.com/gunyu1019/discord-extension-interaction, "
    f"discord.py {discord.__version__})"
)


class _Snowflake(Protocol):
    id: int


def _to_id(value: int | str | _Snowflake, name: str) -> int:
    raw = value if isinstance(value, (int, str)) else getattr(value, "id", None)
    if isinstance(raw, int) and not isinstance(raw, bool):
        return raw
    if isinstance(raw, str):
        if raw.isascii() and raw.isdigit():
            return int(raw)
        raise ValueError(f"{name} must be a numeric ID, not {raw!r}")
    raise TypeError(
        f"{name} must be an int, a str or an object with an id, "
        f"not {type(value).__name__}"
    )


class CommandPermission:
    """A permission entry of an application command in a guild.

    Parameters
    ----------
    id: int | str | discord.abc.Snowflake
        The role, user or channel to which the permission applies.
    type: CommandPermissionType
        The type of the target.
    permission: bool
        ``True`` to allow the command, ``False`` to deny it.
    """

    __slots__ = ("id", "type", "permission")

    def __init__(
        self,
        id: int | str | _Snowflake,
        type: CommandPermissionType | int,
        permission: bool,
    ):
        if not isinstance(permission, bool):
            raise TypeError("permission must be a bool")
        self.id: int = _to_id(id, "id")
        self.type: CommandPermissionType = CommandPermissionType(type)
        self.permission: bool = permission

    @classmethod
    def everyone(
        cls, guild: int | str | _Snowflake, permission: bool
    ) -> CommandPermission:
        """The entry for all members of a guild.

        Parameters
        ----------
        guild: int | str | discord.abc.Snowflake
            The target guild.
        permission: bool
            Whether the command is allowed.
        """
        return cls(_to_id(guild, "guild"), CommandPermissionType.ROLE, permission)

    @classmethod
    def all_channels(
        cls, guild: int | str | _Snowflake, permission: bool
    ) -> CommandPermission:
        """The entry for all channels of a guild.

        Parameters
        ----------
        guild: int | str | discord.abc.Snowflake
            The target guild.
        permission: bool
            Whether the command is allowed.
        """
        return cls(
            _to_id(guild, "guild") - 1, CommandPermissionType.CHANNEL, permission
        )

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> CommandPermission:
        return cls(payload["id"], payload["type"], payload["permission"])

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "type": int(self.type),
            "permission": self.permission,
        }

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, CommandPermission):
            return NotImplemented
        return (self.id, self.type, self.permission) == (
            other.id,
            other.type,
            other.permission,
        )

    def __hash__(self) -> int:
        return hash((self.id, self.type, self.permission))

    def __repr__(self) -> str:
        return (
            f"<CommandPermission id={self.id} type={self.type.name} "
            f"permission={self.permission}>"
        )


class GuildCommandPermissions:
    """The permissions of a command in a guild, as returned by Discord.

    Attributes
    ----------
    id: int
        The ID of the command, or the ID of the application for the permissions that
        apply to all commands without separate settings.
    application_id: int
        The ID of the application.
    guild_id: int
        The ID of the guild.
    permissions: list[CommandPermission]
        The permission entries.
    """

    __slots__ = ("id", "application_id", "guild_id", "permissions")

    def __init__(self, payload: dict[str, Any]):
        self.id: int = int(payload["id"])
        self.application_id: int = int(payload["application_id"])
        self.guild_id: int = int(payload["guild_id"])
        self.permissions: list[CommandPermission] = [
            CommandPermission.from_dict(item) for item in payload["permissions"]
        ]

    def __repr__(self) -> str:
        return (
            f"<GuildCommandPermissions id={self.id} guild_id={self.guild_id} "
            f"permissions={self.permissions!r}>"
        )


class _ResponseInfo(NamedTuple):
    # Given to discord.py's exceptions instead of the aiohttp response, whose
    # request_info holds the Authorization header.
    status: int
    reason: str | None
    headers: Any


class CommandPermissionsAPI:
    """Fetches and edits the command permissions of a guild.

    The permissions correspond to "Server Settings > Integrations". A bot token is not
    supported: ``oauth_token`` is the OAuth2 access token of a user with the scope
    ``applications.commands.permissions.update``. To edit the permissions, the user must
    be able to manage the guild and its roles.

    Rate-limited requests are retried after the time specified by ``retry_after``, with
    up to 5 requests in total. The waiting time is not limited.

    Parameters
    ----------
    session: aiohttp.ClientSession
        The session used for the requests. It is not closed by this class.
    oauth_token: str
        The access token without the prefix ``Bearer``.

    Raises
    ------
    ValueError
        The token is empty, has a prefix or contains whitespace.
    """

    def __init__(self, session: Any, oauth_token: str):
        # No message below may contain the token.
        if not isinstance(oauth_token, str):
            raise TypeError("oauth_token must be a str")
        prefix = oauth_token.lstrip().lower()
        if prefix.startswith("bot "):
            raise ValueError(
                "A bot token cannot be used here: Discord only accepts the OAuth2 "
                "access token of a user who granted "
                "applications.commands.permissions.update"
            )
        if prefix.startswith("bearer "):
            raise ValueError("Pass the access token without the 'Bearer ' prefix")
        if not oauth_token or any(char.isspace() for char in oauth_token):
            raise ValueError("oauth_token must not be empty or contain whitespace")
        self._session = session
        self._token = oauth_token

    async def fetch_guild_command_permissions(
        self,
        application_id: int | str | _Snowflake,
        guild_id: int | str | _Snowflake,
    ) -> list[GuildCommandPermissions]:
        """Fetch the permissions of all commands of the application in a guild.

        Parameters
        ----------
        application_id: int | str | discord.abc.Snowflake
            The application.
        guild_id: int | str | discord.abc.Snowflake
            The target guild.

        Returns
        -------
        list[GuildCommandPermissions]
            An object for each command with permission settings.

        Raises
        ------
        discord.HTTPException
            The request failed (:class:`discord.Forbidden`,
            :class:`discord.NotFound` and others).
        """
        route = Route(
            "GET",
            "/applications/{application_id}/guilds/{guild_id}/commands/permissions",
            application_id=_to_id(application_id, "application_id"),
            guild_id=_to_id(guild_id, "guild_id"),
        )
        return [GuildCommandPermissions(item) for item in await self._request(route)]

    async def fetch_command_permissions(
        self,
        application_id: int | str | _Snowflake,
        guild_id: int | str | _Snowflake,
        command_id: int | str | _Snowflake,
    ) -> GuildCommandPermissions:
        """Fetch the permissions of a command in a guild.

        Parameters
        ----------
        application_id: int | str | discord.abc.Snowflake
            The application.
        guild_id: int | str | discord.abc.Snowflake
            The target guild.
        command_id: int | str | discord.abc.Snowflake
            The affected command.

        Returns
        -------
        GuildCommandPermissions
            The permissions of the command.

        Raises
        ------
        discord.NotFound
            The command does not exist or has no permission settings.
        discord.HTTPException
            The request failed.
        """
        route = self._command_route("GET", application_id, guild_id, command_id)
        return GuildCommandPermissions(await self._request(route))

    async def edit_command_permissions(
        self,
        application_id: int | str | _Snowflake,
        guild_id: int | str | _Snowflake,
        command_id: int | str | _Snowflake,
        permissions: Iterable[CommandPermission],
    ) -> GuildCommandPermissions:
        """Replace all permissions of a command in a guild.

        Parameters
        ----------
        application_id: int | str | discord.abc.Snowflake
            The application.
        guild_id: int | str | discord.abc.Snowflake
            The target guild.
        command_id: int | str | discord.abc.Snowflake
            The affected command.
        permissions: Iterable[CommandPermission]
            The new permissions. Max. 100.

        Returns
        -------
        GuildCommandPermissions
            The updated permissions.

        Raises
        ------
        TypeError
            An item is not a :class:`CommandPermission`.
        ValueError
            The number of items exceeds 100, or a target is specified more than once.
        discord.Forbidden
            The user of the token is not allowed to edit the permissions.
        discord.HTTPException
            The request failed.
        """
        route = self._command_route("PUT", application_id, guild_id, command_id)
        entries = list(permissions)
        if len(entries) > _MAX_PERMISSIONS:
            raise ValueError(
                f"A command takes at most {_MAX_PERMISSIONS} permissions, "
                f"got {len(entries)}"
            )
        targets = set()
        for entry in entries:
            if not isinstance(entry, CommandPermission):
                raise TypeError(
                    "permissions must contain CommandPermission, "
                    f"not {type(entry).__name__}"
                )
            target = (entry.type, entry.id)
            if target in targets:
                raise ValueError(
                    f"Duplicate permission for {entry.type.name} {entry.id}"
                )
            targets.add(target)

        payload = {"permissions": [entry.to_dict() for entry in entries]}
        return GuildCommandPermissions(await self._request(route, payload))

    @staticmethod
    def _command_route(
        method: str,
        application_id: int | str | _Snowflake,
        guild_id: int | str | _Snowflake,
        command_id: int | str | _Snowflake,
    ) -> Route:
        return Route(
            method,
            "/applications/{application_id}/guilds/{guild_id}"
            "/commands/{command_id}/permissions",
            application_id=_to_id(application_id, "application_id"),
            guild_id=_to_id(guild_id, "guild_id"),
            command_id=_to_id(command_id, "command_id"),
        )

    async def _request(
        self, route: Route, payload: dict[str, Any] | None = None
    ) -> Any:
        options: dict[str, Any] = {
            "headers": {
                "Authorization": f"Bearer {self._token}",
                "User-Agent": _USER_AGENT,
            },
            # aiohttp's own status error would carry the request headers.
            "raise_for_status": False,
        }
        if payload is not None:
            options["json"] = payload

        for attempt in range(1, _MAX_ATTEMPTS + 1):
            async with self._session.request(
                route.method, route.url, **options
            ) as response:
                status = response.status
                info = _ResponseInfo(status, response.reason, response.headers)
                text = await response.text()

            try:
                data = json.loads(text)
            except ValueError:
                data = text

            if 200 <= status < 300:
                return data
            if status != 429 or attempt == _MAX_ATTEMPTS:
                break

            retry_after = self._retry_after(data, info.headers)
            _log.warning(
                "%s %s is rate limited. Retrying in %.2f seconds.",
                route.method,
                route.url,
                retry_after,
            )
            await asyncio.sleep(retry_after)

        if status == 403:
            raise discord.Forbidden(info, data)
        if status == 404:
            raise discord.NotFound(info, data)
        if status >= 500:
            raise discord.DiscordServerError(info, data)
        raise discord.HTTPException(info, data)

    @staticmethod
    def _retry_after(data: Any, headers: Any) -> float:
        value = data.get("retry_after") if isinstance(data, dict) else None
        if value is None:
            value = headers.get("Retry-After", 1)
        return float(value)
