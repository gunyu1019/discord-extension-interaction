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
        for event in self.extra_events.get(ev, []):
            self._schedule_event(event, ev, *args, **kwargs)  # type: ignore

    async def setup_hook(self):
        """Called once when the bot starts, after the login and before the connection to
        the gateway.

        This method executes the functions registered with :meth:`add_setup_hook`. If it
        is overridden in a subclass, ``await super().setup_hook()`` must be called.
        """
        await super(ClientBase, self).setup_hook()
        for func in self._multiple_setup_hook:
            await func()

    # Listener
    def add_listener(self, func: CoroutineFunction, name: str = None):
        """Register a function that is called when an event occurs.

        Multiple listeners can be registered for an event. They are called in addition
        to the function registered with ``@client.event`` and the method of a subclass.

        Parameters
        ----------
        func
            The coroutine function to call with the arguments of the event.
        name : Optional[str]
            The name of the event, such as ``on_ready``. Defaults to the name of
            ``func``.

        Raises
        ------
        TypeError
            ``func`` is not a coroutine function.
        """
        name = name or func.__name__

        if not inspect.iscoroutinefunction(func):
            raise TypeError("Listeners must be coroutines")

        if name in self.extra_events:
            self.extra_events[name].append(func)
        else:
            self.extra_events[name] = [func]

        def undo():
            registered = self.extra_events.get(name, [])
            remove_registration(registered, func)
            if not registered:
                self.extra_events.pop(name, None)

        self._record_registration(undo)

    def remove_listener(self, func: CoroutineFunction, name: str = None):
        """Remove a listener. If the listener does not exist, the call is ignored.

        Parameters
        ----------
        func
            The registered function.
        name : Optional[str]
            The name of the event for which the listener was registered. Defaults to the
            name of ``func``.
        """
        name = name or func.__name__

        registered = self.extra_events.get(name, [])
        # By equality: a bound method is a new object every time it is accessed.
        if func in registered:
            registered.remove(func)
            if not registered:
                del self.extra_events[name]

    def listener(self, name: str = None):
        """A decorator that registers a listener. Equivalent to :meth:`add_listener`.

        The parentheses are required: ``@client.listener()``.

        Parameters
        ----------
        name : Optional[str]
            The name of the event, such as ``on_ready``. Defaults to the name of the
            function.
        """

        def decorator(func: CoroutineFunction) -> CoroutineFunction:
            self.add_listener(func, name)
            return func

        return decorator

    # 0.6.2 name, kept for 1.x. A subclass that overrides it is not called by listener().
    listen = deprecated_method("listener", "listen")

    # Multiple setup_hook
    def add_setup_hook(self, func: CoroutineFunction):
        """Register a function that is called once when the bot starts.

        The functions are executed one after another in the order of registration, after
        the login and before the connection to the gateway. If a function raises an
        exception, the remaining functions are not called and the bot does not start.

        Parameters
        ----------
        func
            The coroutine function to call without arguments.
        """
        self._multiple_setup_hook.append(func)
        self._record_registration(
            lambda: remove_registration(self._multiple_setup_hook, func)
        )

    def remove_setup_hook(self, func: CoroutineFunction):
        """Remove a function registered with :meth:`add_setup_hook`.

        If the function does not exist, the call is ignored.

        Parameters
        ----------
        func
            The registered function.
        """
        try:
            self._multiple_setup_hook.remove(func)
        except ValueError:
            pass

    def multiple_setup_hook(self):
        """A decorator that registers a startup task. Equivalent to
        :meth:`add_setup_hook`.

        The parentheses are required: ``@client.multiple_setup_hook()``.
        """

        def decorator(func: CoroutineFunction) -> CoroutineFunction:
            self.add_setup_hook(func)
            return func

        return decorator

    async def is_owner(self, user: discord.abc.User) -> bool:
        """Check whether a user is an owner of the bot.

        If neither :attr:`owner_id` nor :attr:`owner_ids` is set, the owner is fetched
        from the application info and cached. For an application that belongs to a team,
        the members with the role admin or developer are owners.

        Parameters
        ----------
        user : discord.abc.User
            The user to check.

        Returns
        -------
        bool
            Whether the user is an owner.
        """
        if self.owner_id:
            return user.id == self.owner_id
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
    """A Discord client with support for application commands, components and modals.

    It inherits from :class:`discord.Client` and supports all of its events, methods and
    attributes.

    Parameters
    ----------
    global_sync_command: bool
        Whether to synchronize the global commands with Discord when the bot is ready
        for the first time. New commands are registered, changed commands are edited,
        and commands that are not defined in the code are **deleted**.
    intents: discord.Intents
        The gateway intents. Commands, components and modals are received regardless of
        the intents.
    **options
        Other arguments of :class:`discord.Client`.

    Attributes
    ----------
    global_sync_command: bool
        The value of the argument. It is also the default of ``sync_command`` when
        global commands are added or deleted.
    ignore_component_custom_id: list[str | re.Pattern]
        The ``custom_id`` of components that are handled outside of this package.
        ``on_components_cancelled`` is not dispatched for these components. A pattern
        must match the entire ``custom_id``.
    owner_id: int | None
        The user ID of the owner of the bot, used by :meth:`is_owner`.
    owner_ids: Collection[int] | None
        The user IDs of the owners of the bot, used by :meth:`is_owner`.
    """

    pass


class AutoShardedClient(ClientBase, discord.AutoShardedClient):
    """A :class:`Client` that uses multiple shards.

    Intended for bots in a large number of guilds. It inherits from
    :class:`discord.AutoShardedClient` and has the same arguments, attributes and
    methods as :class:`Client`. Commands are synchronized once, not for each shard.
    """

    pass
