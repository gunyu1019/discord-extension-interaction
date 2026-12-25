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

# The cogs of a client.

import contextlib
import copy
import inspect
import types
from typing import Any, Callable, Mapping

import discord
from discord.ext import commands

from ._types import T
from .component_events import DetectComponent, DetectModal
from .decorator_command import BaseCommand, BaseCore, SubCommand, SubCommandGroup
from .guild_scope import GlobalScope, GuildScope, _check_scope

__all__ = []


def _copy_cog_item(item: BaseCore, copies: dict[int, BaseCore]) -> BaseCore:
    """Copy a command or component of a Cog, with its subcommands.

    It is a class attribute, so every instance of the Cog shares it, while
    registering binds it to one instance.

    Parameters
    ----------
    item: BaseCore
        The command, subcommand, subcommand group or component to copy.
    copies: dict[int, BaseCore]
        ``id()`` of each original to its copy. It is filled in.
    """
    if id(item) in copies:
        return copies[id(item)]
    clone = copies[id(item)] = copy.copy(item)

    options = getattr(item, "options", None)
    if options is not None:
        clone.options = [
            (
                _copy_cog_item(x, copies)
                if isinstance(x, (SubCommand, SubCommandGroup))
                else x
            )
            for x in options
        ]
        for child in clone.options:
            if not isinstance(child, (SubCommand, SubCommandGroup)):
                continue
            child.parents = clone
            if isinstance(clone, BaseCommand):
                # Including the subcommands of its groups.
                for grouped in (child, *getattr(child, "options", [])):
                    if isinstance(grouped, SubCommand):
                        grouped.top_parents = clone
    if hasattr(item, "base_options"):
        if item.base_options is options:
            clone.base_options = clone.options
        else:
            clone.base_options = list(item.base_options)
    return clone


def _member_names(obj: Any) -> list[str]:
    """The names of the attributes of ``obj``, in the order they are written.

    Those of base classes come first, and an overridden name takes the place of the
    override. The names which only the instance has come last.
    """
    names: dict[str, None] = {}
    for cls in reversed(type(obj).__mro__):
        for name in vars(cls):
            names.pop(name, None)
            names[name] = None
    # A name that is known keeps its place: registering a cog sets its copies on it.
    names.update(dict.fromkeys(getattr(obj, "__dict__", ())))
    return list(names)


class CogMixin:
    """Adds and removes cogs."""

    def _init_cogs(self) -> None:
        self._cogs: dict[str, Any] = {}
        # Cog name -> undo functions of what the cog registered.
        self._cog_registrations: dict[str, list[Callable[[], None]]] = {}

    @property
    def cog(self) -> Mapping[str, Any]:
        """The registered cogs by name, read-only.

        The values are the instances given to :meth:`add_interaction_cog`. Each has a
        ``scope``: the :class:`GuildScope` it declares, otherwise a :class:`GlobalScope`.
        The cogs of :class:`discord.ext.commands.Bot` are not included.
        """
        return types.MappingProxyType(self._cogs)

    def add_interaction_cog(self, interaction_cog: T, name: str | None = None):
        """Add a "cog" to the bot.

        A cog is an instance of a class that has its own event listeners,
        detect_components, detect_modals and commands.

        The commands and components of the class are copied for the instance, and
        the attributes of the instance are set to the copies which are registered.

        They are registered in the order they are written, those of base classes first.
        If the patterns of several handlers match a ``custom_id``, the first one wins.

        If the cog has a :class:`GuildScope` in its attribute ``scope``, its commands
        belong to that scope, except those declared with a ``scope`` of their own.
        Without the attribute they are global, and ``scope`` of the instance is set to a
        :class:`GlobalScope`. Assigning another scope later has no effect.

        Parameters
        ----------
        interaction_cog : object
            The cog to register to the bot.
        name : str | None
            The key in :attr:`cog`. The name of the class if not given.

        Raises
        ------
        TypeError
            A class was passed instead of an instance, or ``scope`` is not a scope.
        discord.ClientException
            There is already a cog with this name.
        CommandRegistrationError
            A command name is already taken. Nothing of the cog stays registered.
        """
        if isinstance(interaction_cog, type):
            raise TypeError(
                f"add_interaction_cog() needs an instance, not the class "
                f"{interaction_cog.__name__!r}."
            )

        if name is None:
            name = type(interaction_cog).__name__
        elif not isinstance(name, str):
            raise TypeError(f"name must be a str, not {name!r}")
        if name in self._cogs:
            raise discord.ClientException(
                f"There is already a cog named {name!r}. Use "
                "add_interaction_cog(cog, name=...) to give it another name."
            )
        scope = getattr(interaction_cog, "scope", None)
        if scope is not None:
            _check_scope(scope)

        # The add_listener() of discord.py does not record what it adds.
        mro = type(self).__mro__
        bot_base = commands.bot.BotBase
        records_listeners = not (
            bot_base in mro and mro.index(bot_base) < mro.index(CogMixin)
        )

        copies: dict[int, BaseCore] = {}
        attributes: list[tuple[str, BaseCore]] = []
        with self._recording() as record:
            if isinstance(scope, GuildScope):
                scope._attach(self)
                self._declared_guilds.setdefault(scope, scope.guilds)
            self._add_cog(name, interaction_cog, record)
            if scope is None:
                scope = self._set_global_scope(interaction_cog)
            # The items of the cog record themselves below.
            for name in _member_names(interaction_cog):
                try:
                    # getattr() would run the properties of the cog.
                    member = inspect.getattr_static(interaction_cog, name)
                except AttributeError:
                    continue

                if isinstance(member, (BaseCommand, SubCommand, SubCommandGroup)):
                    attributes.append((name, member))
                    if isinstance(member, BaseCommand):
                        command = _copy_cog_item(member, copies)
                        if command.scope is None:
                            command.scope = scope
                        self.add_interaction_command(
                            command, command.sync_command, interaction_cog
                        )
                elif isinstance(member, DetectComponent):
                    attributes.append((name, member))
                    self.add_detect_component(
                        _copy_cog_item(member, copies), interaction_cog
                    )
                elif isinstance(member, DetectModal):
                    attributes.append((name, member))
                    self.add_detect_modal(
                        _copy_cog_item(member, copies), interaction_cog
                    )
                else:
                    func = member
                    if isinstance(
                        member, (staticmethod, classmethod, types.MethodType)
                    ):
                        func = member.__func__
                    if inspect.isfunction(func) and getattr(
                        func, "__cog_listener__", False
                    ):
                        listener = getattr(interaction_cog, name)
                        for event in func.__cog_listener_names__:
                            self.add_listener(listener, name=event)
                            if not records_listeners:
                                self._record_listener(listener, event)

        # An extension that is being loaded has to be able to undo the cog too.
        for undo in record:
            self._record_registration(undo)

        for name, member in attributes:
            if id(member) in copies:
                # A cog with __slots__ keeps the originals.
                with contextlib.suppress(AttributeError):
                    setattr(interaction_cog, name, copies[id(member)])

    def remove_interaction_cog(
        self, name: str, *, sync_command: bool | None = None
    ) -> None:
        """Remove a cog with its commands, components, modals and listeners.

        Functions that are running and :meth:`wait_for_component` are not stopped.

        Parameters
        ----------
        name : str
            The name of the cog in :attr:`cog`: the name of its class, unless another one
            was given to :meth:`add_interaction_cog`.
        sync_command : bool | None
            Whether to delete its commands at Discord, right away or once the client is
            ready. The same as for :meth:`unload_extension`.

        Raises
        ------
        discord.ClientException
            There is no cog with this name.
        """
        if name not in self._cogs:
            raise discord.ClientException(f"There is no cog named {name!r}.")
        before = self._get_command_state()
        self._undo_registrations(self._cog_registrations[name])
        self._request_changed_commands(before, sync_command)

    def _add_cog(
        self, name: str, interaction_cog: Any, record: list[Callable[[], None]]
    ) -> None:
        self._cogs[name] = interaction_cog
        self._cog_registrations[name] = record

        def undo():
            if self._cogs.get(name) is interaction_cog:
                del self._cogs[name]
                del self._cog_registrations[name]

        self._record_registration(undo)

    def _set_global_scope(self, interaction_cog: Any) -> GlobalScope:
        """Give a cog that declares no scope the attribute ``scope``."""
        scope = GlobalScope()
        try:
            interaction_cog.scope = scope
        except AttributeError:
            # With __slots__. For the class it means the same.
            with contextlib.suppress(AttributeError, TypeError):
                type(interaction_cog).scope = scope
            return scope

        def undo():
            if getattr(interaction_cog, "scope", None) is scope:
                del interaction_cog.scope

        self._record_registration(undo)
        return scope
