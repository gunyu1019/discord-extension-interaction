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
        """Called once when the bot starts, after the login and before it connects.

        It awaits the functions of :meth:`add_setup_hook`. A subclass that overrides it
        has to call ``await super().setup_hook()``, or these functions are not called.
        """
        await super(ClientBase, self).setup_hook()
        for func in self._multiple_setup_hook:
            await func()

    # Listener
    def add_listener(self, func: CoroutineFunction, name: str = None):
        """Add a function that is called when an event happens.

        An event can have any number of listeners. They are called in addition to the
        function of ``@client.event`` and to the method of a subclass.

        Parameters
        ----------
        func
            The coroutine function to call, with the arguments of the event.
        name : Optional[str]
            The name of the event, e.g. ``on_ready``.
            The name of ``func`` if not given.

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
        """Remove a listener. Nothing happens if there is no such listener.

        Parameters
        ----------
        func
            The function that was added.
        name : Optional[str]
            The name of the event it was added for.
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
        """A decorator that adds a listener, as :meth:`add_listener` does.

        It needs the parentheses: ``@client.listener()``.

        Parameters
        ----------
        name : Optional[str]
            The name of the event, e.g. ``on_ready``.
            The name of the function if not given.
        """

        def decorator(func: CoroutineFunction) -> CoroutineFunction:
            self.add_listener(func, name)
            return func

        return decorator

    # 0.6.2 name, kept for 1.x. A subclass that overrides it is not called by listener().
    listen = deprecated_method("listener", "listen")

    # Multiple setup_hook
    def add_setup_hook(self, func: CoroutineFunction):
        """Add a function that is called once when the bot starts.

        The functions are awaited one after another in the order they were added, after
        the login and before the bot connects to Discord. If one raises an exception, the
        rest are not called and the bot does not start.

        Parameters
        ----------
        func
            The coroutine function to call, without arguments.
        """
        self._multiple_setup_hook.append(func)
        self._record_registration(
            lambda: remove_registration(self._multiple_setup_hook, func)
        )

    def remove_setup_hook(self, func: CoroutineFunction):
        """Remove a function that was added with :meth:`add_setup_hook`.

        Nothing happens if there is no such function.

        Parameters
        ----------
        func
            The function that was added.
        """
        try:
            self._multiple_setup_hook.remove(func)
        except ValueError:
            pass

    def multiple_setup_hook(self):
        """A decorator that adds a function, as :meth:`add_setup_hook` does.

        It needs the parentheses: ``@client.multiple_setup_hook()``.
        """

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
    """A Discord bot with application commands, components and modals.

    It is a :class:`discord.Client`, so the events, methods and attributes of that class
    are available too.

    Parameters
    ----------
    global_sync_command: bool
        Whether to make the global commands at Discord match the code when the bot is
        ready for the first time. New commands are registered, changed ones edited, and
        those that are not in the code **deleted**.
    intents: discord.Intents
        The groups of events the bot receives. Commands, components and modals are
        received with any intents.
    **options
        Any other argument of :class:`discord.Client`.

    Attributes
    ----------
    global_sync_command: bool
        The value of the argument. It is also the default of ``sync_command`` for global
        commands that are added or deleted.
    ignore_component_custom_id: list[str | re.Pattern]
        The ``custom_id`` of components that are handled in another way:
        ``on_components_cancelled`` is not dispatched for them. A pattern has to match
        the whole ``custom_id``.
    owner_id: int | None
        The ID of the user that :meth:`is_owner` accepts.
    owner_ids: Collection[int] | None
        The IDs of the users that :meth:`is_owner` accepts, if there are several.
    """

    pass


class AutoShardedClient(ClientBase, discord.AutoShardedClient):
    """A :class:`Client` that splits its connection into shards.

    It is meant for bots in a large number of guilds. It is a
    :class:`discord.AutoShardedClient`, and has the same arguments, attributes and methods
    as :class:`Client`. Commands are synchronized once, not once for each shard.
    """

    pass
