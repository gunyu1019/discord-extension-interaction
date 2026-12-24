"""Shared test helpers. Import them as ``from tests.helpers import ...``.

The payload builders return complete dicts shaped like the ones Discord sends.
Keyword overrides replace top-level keys. Every call returns a new dict.
"""

import asyncio
import copy

import discord

APPLICATION_ID = 100000000000000001
BOT_ID = APPLICATION_ID
USER_ID = 100000000000000002
GUILD_ID = 200000000000000001
CHANNEL_ID = 200000000000000002
DM_CHANNEL_ID = 200000000000000003
ROLE_ID = 200000000000000004
MESSAGE_ID = 300000000000000001
INTERACTION_ID = 300000000000000002

TIMESTAMP = "2026-01-01T00:00:00+00:00"


def make_user(**overrides) -> dict:
    data = {
        "id": str(USER_ID),
        "username": "user",
        "discriminator": "0",
        "global_name": "User",
        "avatar": None,
        "bot": False,
        "public_flags": 0,
    }
    data.update(overrides)
    return data


def make_bot_user(**overrides) -> dict:
    return make_user(
        **{
            "id": str(BOT_ID),
            "username": "bot",
            "global_name": None,
            "bot": True,
            **overrides,
        }
    )


def make_member(user: dict = None, **overrides) -> dict:
    data = {
        "user": copy.deepcopy(user) if user is not None else make_user(),
        "nick": None,
        "avatar": None,
        "roles": [],
        "joined_at": TIMESTAMP,
        "premium_since": None,
        "deaf": False,
        "mute": False,
        "pending": False,
        "flags": 0,
    }
    data.update(overrides)
    return data


def make_role(**overrides) -> dict:
    data = {
        "id": str(ROLE_ID),
        "name": "role",
        "color": 0,
        "colors": {"primary_color": 0},
        "hoist": False,
        "icon": None,
        "unicode_emoji": None,
        "position": 1,
        "permissions": "0",
        "managed": False,
        "mentionable": True,
        "flags": 0,
    }
    data.update(overrides)
    return data


def make_text_channel(**overrides) -> dict:
    data = {
        "id": str(CHANNEL_ID),
        "type": 0,
        "guild_id": str(GUILD_ID),
        "name": "general",
        "position": 0,
        "permission_overwrites": [],
        "parent_id": None,
        "topic": None,
        "nsfw": False,
        "last_message_id": None,
        "rate_limit_per_user": 0,
    }
    data.update(overrides)
    return data


def make_dm_channel(**overrides) -> dict:
    data = {
        "id": str(DM_CHANNEL_ID),
        "type": 1,
        "recipients": [make_user()],
        "last_message_id": None,
    }
    data.update(overrides)
    return data


def make_guild(**overrides) -> dict:
    """A guild with an ``@everyone`` role, one more role, a text channel,
    the bot and one user as members.
    """
    guild_id = str(overrides.get("id", GUILD_ID))
    data = {
        "id": guild_id,
        "name": "guild",
        "icon": None,
        "owner_id": str(USER_ID),
        "roles": [
            make_role(id=guild_id, name="@everyone", position=0),
            make_role(),
        ],
        "channels": [make_text_channel(guild_id=guild_id)],
        "members": [make_member(make_bot_user()), make_member()],
        "member_count": 2,
        "emojis": [],
        "stickers": [],
        "features": [],
        "threads": [],
        "voice_states": [],
        "presences": [],
        "verification_level": 0,
        "default_message_notifications": 0,
        "explicit_content_filter": 0,
        "mfa_level": 0,
        "nsfw_level": 0,
        "premium_tier": 0,
        "preferred_locale": "en-US",
        "unavailable": False,
    }
    data.update(overrides)
    return data


def make_message(guild: dict = None, **overrides) -> dict:
    """A message by the default user. Without ``guild`` it is a DM message.

    With ``guild`` (from :func:`make_guild`) it is sent in its first channel.
    """
    author = overrides.get("author", make_user())
    data = {
        "id": str(MESSAGE_ID),
        "channel_id": str(DM_CHANNEL_ID),
        "author": copy.deepcopy(author),
        "content": "content",
        "timestamp": TIMESTAMP,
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
    if guild is not None:
        member = make_member(author)
        del member["user"]
        data["guild_id"] = guild["id"]
        data["channel_id"] = guild["channels"][0]["id"]
        data["member"] = member
    data.update(overrides)
    return data


def make_interaction(
    type, data: dict, guild: dict = None, channel: dict = None, **overrides
) -> dict:
    """An INTERACTION_CREATE payload.

    Parameters
    ----------
    type: int | discord.InteractionType
    data: dict
        The inner ``data`` object.
    guild: dict
        A :func:`make_guild` payload. ``None`` makes a DM interaction.
    channel: dict
        Defaults to the first channel of ``guild``, or a DM channel.
    overrides
        Top-level keys, e.g. ``message=make_message(...)`` for components.
    """
    payload = {
        "id": str(INTERACTION_ID),
        "application_id": str(APPLICATION_ID),
        "type": getattr(type, "value", type),
        "data": copy.deepcopy(data),
        "token": "interaction-token",
        "version": 1,
        "attachment_size_limit": 10 * 1024 * 1024,
        "app_permissions": "0",
        "locale": "en-US",
        "entitlements": [],
    }
    if guild is not None:
        channel = channel or guild["channels"][0]
        payload.update(
            guild_id=guild["id"],
            guild={"id": guild["id"], "locale": "en-US", "features": []},
            guild_locale="en-US",
            member=make_member(permissions="0"),
            context=0,
            authorizing_integration_owners={"0": guild["id"]},
        )
    else:
        channel = channel or make_dm_channel()
        payload.update(
            user=make_user(),
            context=1,
            authorizing_integration_owners={"0": "0"},
        )
    payload["channel"] = copy.deepcopy(channel)
    payload["channel_id"] = channel["id"]
    payload.update(overrides)
    return payload


def add_guild(client: discord.Client, payload: dict = None) -> discord.Guild:
    """Put a guild in the client's cache. ``payload`` defaults to :func:`make_guild`."""
    payload = make_guild() if payload is None else copy.deepcopy(payload)
    return client._connection._add_guild_from_data(payload)


async def settle(timeout: float = 1.0, ignore: set = frozenset()) -> None:
    """Wait until every task other than the current one and ``ignore`` is done.

    Raises ``TimeoutError`` if some task is still running after ``timeout`` seconds.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while True:
        # One iteration lets callbacks that create further tasks run.
        await asyncio.sleep(0)
        pending = asyncio.all_tasks() - {asyncio.current_task()} - set(ignore)
        if not pending:
            return
        remaining = deadline - loop.time()
        if remaining <= 0:
            raise TimeoutError(f"Tasks did not finish: {pending}")
        await asyncio.wait(pending, timeout=remaining)


def raise_event_errors(client: discord.Client) -> None:
    """Raise the first exception an event listener raised on the ``client`` fixture."""
    if client.event_errors:
        raise client.event_errors.pop(0)


async def feed(
    client: discord.Client, event: str, payload: dict, timeout: float = 1.0
) -> None:
    """Pass a gateway payload to discord.py's parser and let the listeners finish.

    Call it inside :func:`run`. Tasks that already existed (e.g. a pending
    ``wait_for``) are not waited for. Exceptions raised by listeners are
    re-raised here.
    """
    existing = asyncio.all_tasks()
    client._connection.parsers[event](copy.deepcopy(payload))
    await settle(timeout, ignore=existing)
    raise_event_errors(client)


def run(client: discord.Client, coro):
    """Run ``coro`` in a new event loop attached to ``client``, without logging in."""

    async def runner():
        async with client:
            return await coro

    try:
        return asyncio.run(runner())
    finally:
        # Lets the same client be used by another run() call.
        client._closing_task = None
