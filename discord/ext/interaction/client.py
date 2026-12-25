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
import inspect
from typing import Any, Collection

import discord.http
from discord.ext import commands

from ._client_cog import CogMixin
from ._client_command import CommandMixin
from ._client_component import ComponentEventMixin
from ._client_dispatch import DispatchMixin
from ._client_extension import ExtensionMixin
from ._client_guild import GuildCommandMixin
from ._client_sync import SyncMixin
from ._types import CoroutineFunction
from .http import InteractionHTTPClient
from .utils import deprecated_method, remove_registration

__all__ = [
    "Client",
    "AutoShardedClient",
]


class ClientBase(
    DispatchMixin,
    ComponentEventMixin,
    CogMixin,
    # Before the mixins below: it holds their requests back during a reload.
    CommandMixin,
    SyncMixin,
    GuildCommandMixin,
    ExtensionMixin,
):
    _connection: discord.state.ConnectionState
    loop: asyncio.AbstractEventLoop
    http: discord.http.HTTPClient

    # Bot owner(s) checked by is_owner(). Fetched from the application info when unset.
    owner_id: int | None = None
    owner_ids: Collection[int] | None = None

    def __init__(
        self,
        global_sync_command: bool = False,
        intents: discord.Intents = discord.Intents.default(),
        **options,
    ):
        super().__init__(intents=intents, **options)
        self._multiple_setup_hook: list[CoroutineFunction] = list()

        self.extra_events: dict[str, list[CoroutineFunction]] = dict()

        self.interaction_http = InteractionHTTPClient(self.http)

        # Each mixin sets up its own state here instead of in an __init__, because
        # it may need what the __init__ of discord.py has created.
        self._init_commands()
        self._init_cogs()
        self._init_sync(global_sync_command)
        self._init_guild_commands()
        self._init_component_events()
        self._init_extensions()
        self._init_dispatch()

    def dispatch(self, event_name: str, /, *args: Any, **kwargs: Any) -> None:
        # Before super(), where the checks of wait_for() run user code.
        handler = self._get_event_handler(event_name, args)
        # super() will resolve to Client
        super().dispatch(event_name, *args, **kwargs)  # type: ignore
        ev = "on_" + event_name
        if handler is not None:
            self._schedule_event(handler, ev, *args, **kwargs)  # type: ignore

        # The bots of discord.ext.commands dispatch ``extra_events`` themselves.
        if isinstance(self, (commands.Bot, commands.AutoShardedBot)):
            return
        for event in self.extra_events.get(ev, []):
            self._schedule_event(event, ev, *args, **kwargs)  # type: ignore

    async def setup_hook(self):
        await super(ClientBase, self).setup_hook()
        for func in self._multiple_setup_hook:
            await func()
        return

    # Listener
    def add_listener(self, func: CoroutineFunction, name: str = None):
        """Add a listener for discord bot event call.

        Parameters
        ----------
        func
            Coroutine function to call when an event is called in Discord Bot
        name
        """
        name = name or func.__name__

        if not inspect.iscoroutinefunction(func):
            raise TypeError("Listeners must be coroutines")

        if name in self.extra_events:
            self.extra_events[name].append(func)
        else:
            self.extra_events[name] = [func]

        self._record_listener(func, name)

    def _record_listener(self, func: CoroutineFunction, name: str) -> None:
        """Record how to undo adding ``func`` to ``extra_events[name]``."""

        def undo():
            registered = self.extra_events.get(name, [])
            remove_registration(registered, func)
            if not registered:
                self.extra_events.pop(name, None)

        self._record_registration(undo)

    def remove_listener(self, func: CoroutineFunction, name: str = None):
        """Delete a listener for discord bot event call.

        Parameters
        ----------
        func
            Coroutine function to delete from bot listeners
        name : Optional[str]
            Name of the listener for the invoked event.
            The name of ``func`` if not given.
        """
        name = name or func.__name__

        registered = self.extra_events.get(name, [])
        # By equality: a bound method is a new object every time it is accessed.
        if func in registered:
            registered.remove(func)
            if not registered:
                del self.extra_events[name]

    def listener(self, name: str = None):
        """A decorator that add a listener to discord bot.

        A subclass that overrides the 0.6.2 name ``listen`` is not called by it;
        override ``listener`` instead.

        Parameters
        ----------
        name : Optional[str]
            Name of the listener for the invoked event.
        """

        def decorator(func: CoroutineFunction) -> CoroutineFunction:
            # discord.py's add_listener(), which is used if commands.Bot is the first
            # base class, does not take ``None`` as "no name".
            self.add_listener(func, name or func.__name__)
            return func

        return decorator

    # 0.6.2 name, kept for 1.x.
    listen = deprecated_method("listener", "listen")

    # Multiple setup_hook
    def add_setup_hook(self, func: CoroutineFunction):
        """Add a setup_hook

        Unlike the setup_hook in class:discord.Client,
        when discord bot ready to setup, it calls all the registered corutine functions at the same time.

        Parameters
        ----------
        func
            Coroutine function to call when setting up the loop
        """
        self._multiple_setup_hook.append(func)
        self._record_registration(
            lambda: remove_registration(self._multiple_setup_hook, func)
        )
        return

    def remove_setup_hook(self, func: CoroutineFunction):
        """Delete a setup_hook function from multi_setup_hook.

        Parameters
        ----------
        func
            Coroutine function to call when setting up the loop
        """
        try:
            self._multiple_setup_hook.remove(func)
        except ValueError:
            pass
        return

    def multiple_setup_hook(self):
        """A decorator that add a setup_hook to discord bot."""

        def decorator(func: CoroutineFunction) -> CoroutineFunction:
            self.add_setup_hook(func)
            return func

        return decorator

    async def is_owner(self, user: discord.abc.User) -> bool:
        """Checks if a user or member is the owner of this bot.

        If neither :attr:`owner_id` nor :attr:`owner_ids` is set, the owner is fetched from
        the application info and remembered. For a team owned application,
        the team members with the admin or developer role are the owners.

        Parameters
        ----------
        user : discord.abc.User
            The user to check for.

        Returns
        -------
        bool
            Whether the user is the owner.
        """
        if self.owner_id:
            return user.id == self.owner_id
        # commands.Bot starts with an empty set, which also means "not fetched yet".
        if not self.owner_ids:
            app: discord.AppInfo = await self.application_info()
            if not app.team:
                self.owner_id = app.owner.id
                return user.id == self.owner_id
            self.owner_ids = frozenset(
                member.id
                for member in app.team.members
                if member.role
                in (discord.TeamMemberRole.admin, discord.TeamMemberRole.developer)
            )
        return user.id in self.owner_ids


class Client(ClientBase, discord.Client):
    pass


class AutoShardedClient(ClientBase, discord.AutoShardedClient):
    pass
