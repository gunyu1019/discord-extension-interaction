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

# The decorators ``command``, ``user`` and ``message``, and the commands they make of a
# function.

import functools
import inspect
import types
import warnings
from typing import Any, Callable, Coroutine, Iterable, Mapping

import discord

from ._localization import (
    _candidates,
    _check_description,
    _check_free_name,
    _check_name,
    _is_empty,
    _Localization,
)
from ._signature import (
    _POSITIONAL_OR_KEYWORD,
    _option_names,
    _parameters_after,
    _signature_parameters,
    get_signature_option,
)
from .application_command import ContextMenu, SlashCommand, UserCommand
from .command_option import (
    DEFAULT_DESCRIPTION,
    ApplicationSubcommand,
    ApplicationSubcommandGroup,
    CommandOption,
)
from .enums import (
    ApplicationCommandType,
    ApplicationContextType,
    ApplicationIntegrationType,
)
from .guild_scope import GlobalScope, GuildScope, _check_scope
from .utils import deprecated_function

__all__ = [
    "SubCommand",
    "SubCommandGroup",
    "Command",
    "MemberCommand",
    "ContextMenuCommand",
    "command",
    "user",
    "message",
    "context",
]


_CONTEXT_MENU_TYPES = (ApplicationCommandType.USER, ApplicationCommandType.MESSAGE)
# What the check and permission decorators of discord.py set on a function. This
# package applies none of them, so ignoring them would leave a handler unprotected.
_FOREIGN_PROTECTIONS = (
    "__commands_checks__",
    "__discord_app_commands_checks__",
    "__discord_app_commands_default_permissions__",
    "__discord_app_commands_guild_only__",
    "__discord_app_commands_contexts__",
    "__discord_app_commands_installation_types__",
)


def _foreign_protection_error(func) -> TypeError:
    return TypeError(
        f"{getattr(func, '__qualname__', func)!s} has a check or permission decorator "
        "of discord.py, which is not applied here: use interaction.permission, check "
        "in the function, or override Client.can_run."
    )


class BaseCore:
    def __init__(self, func: Callable, *args, **kwargs):
        if any(hasattr(func, x) for x in _FOREIGN_PROTECTIONS):
            raise _foreign_protection_error(func)
        if not isinstance(self, BaseCommand) and hasattr(
            func, "__command_permissions__"
        ):
            raise _not_a_command_error(func)
        super().__init__(*args, **kwargs)

        self.func = func
        self.cog = None

    def __setattr__(self, name: str, value) -> None:
        # A decorator of discord.py that is written above ours sets these.
        if name in _FOREIGN_PROTECTIONS:
            raise _foreign_protection_error(self.func)
        super().__setattr__(name, value)

    def __call__(self, *args, **kwargs):
        return self.callback(*args, **kwargs)

    def callback(self, *args, **kwargs) -> Coroutine[Any, Any, Any]:
        if self.cog is None:
            return self.func(*args, **kwargs)
        return self.func(self.cog, *args, **kwargs)


class _Autocompletable:
    """The autocomplete handlers of a command or subcommand."""

    # By the option name they were declared with. Replaced and never changed in place,
    # because the copy made for each instance of a cog shares it.
    _autocomplete_handlers: Mapping[str, Callable] = types.MappingProxyType({})
    # Whether ``options`` include those of the parameters, so names can be checked.
    _options_bound = False

    def autocomplete(self, option_name: str):
        """A decorator that defines the autocomplete handler of an option.

        The handler receives the :class:`AutocompleteContext`, preceded by ``self`` in a
        cog. For this option, only the handler is called, and ``on_autocomplete`` is not
        dispatched.

        The handler responds with :meth:`AutocompleteContext.autocomplete` or returns
        the choices as an iterable of :class:`CommandOptionChoice`, :class:`str`,
        :class:`int` or :class:`float`. For the latter three, the value is used as both
        the name and the value. The return value is ignored if the handler has already
        responded. If the handler returns ``None`` without responding, Discord displays
        that the options could not be loaded. To display an empty list, return ``[]``.

        Errors, including more than 25 choices and responses rejected by Discord, are
        dispatched as ``on_autocomplete_error(ctx, error)``. If no listener is
        registered, they are logged. :meth:`Client.can_run` is not applied.

        The function is returned unchanged, so it can be used for multiple options.
        Other decorators that wrap the function must be placed below this decorator.

        Parameters
        ----------
        option_name: str
            The name of the option on Discord. If no option has this name, the name of
            the parameter.

        Raises
        ------
        TypeError
            The option already has a handler, or the function is not a coroutine
            function. Also raised if the option does not exist or does not have
            ``autocomplete=True``. This is checked when the command is added to a
            client, or immediately if it has already been added.
        """
        if not isinstance(option_name, str):
            raise TypeError(
                "autocomplete() needs the name of an option: "
                '@command.autocomplete(option_name="...")'
            )

        def decorator(func):
            _check_autocomplete_handler(func)
            if option_name in self._autocomplete_handlers:
                raise TypeError(
                    f"Option {option_name!r} of command {_full_name(self)!r} already "
                    "has an autocomplete handler."
                )
            handlers = {**self._autocomplete_handlers, option_name: func}
            if self._options_bound:
                self._check_autocomplete_handlers(handlers)
            self._autocomplete_handlers = handlers
            return func

        return decorator

    def _check_autocomplete_handlers(self, handlers: Mapping[str, Callable]) -> None:
        """Raise if a handler does not fit the options of the command."""
        command_name = _full_name(self)
        handled = set()
        for option_name, func in handlers.items():
            # A decorator written above ``autocomplete`` has marked it since.
            _check_autocomplete_handler(func)
            opt = _find_option(self.options, option_name)
            if opt is None:
                raise TypeError(
                    f"Command {command_name!r} has an autocomplete handler for "
                    f"{option_name!r}, but no such option."
                )
            try:
                opt._resolve_type()  # Annotated can set autocomplete.
            except TypeError:
                pass
            # With a type hint that cannot be resolved yet, this is not known.
            if not opt.autocomplete and opt._evaluate_hint is None:
                raise TypeError(
                    f"Option {option_name!r} of command {command_name!r} has an "
                    "autocomplete handler, but not autocomplete=True."
                )
            if opt in handled:
                raise TypeError(
                    f"Option {opt.name!r} of command {command_name!r} has two "
                    "autocomplete handlers, by its name and its parameter name."
                )
            handled.add(opt)

    def _bind_autocomplete_handlers(self) -> None:
        """Call when ``options`` include those of the parameters."""
        self._check_autocomplete_handlers(self._autocomplete_handlers)
        self._options_bound = True

    def _get_autocomplete_handler(self, focused: str) -> Callable | None:
        """The handler of the option with this name in Discord, ready to call."""
        for option_name, func in self._autocomplete_handlers.items():
            opt = _find_option(self.options, option_name)
            if opt is None or opt.name != focused:
                continue
            if self.cog is None or inspect.ismethod(func):
                return func
            return functools.partial(func, self.cog)
        return None


class _Localizable:
    """The translations of a command, subcommand or group."""

    # By the value of the locale. Replaced and never changed in place, because the copy
    # made for each instance of a cog shares it. The same goes for the names and
    # descriptions.
    _localizations: Mapping[str, _Localization] = types.MappingProxyType({})

    def _add_localization(
        self,
        locale: str,
        func: Callable,
        name: str | None,
        description: str | None,
    ) -> None:
        """Add the name and description. ``func`` has the default for the name."""
        if name is None:
            name = getattr(func, "__name__", None)
            if name is None:
                raise TypeError(f"{func!r} has no name, so name= is required.")
        if getattr(self, "type", None) in _CONTEXT_MENU_TYPES:
            _check_free_name(name)
        else:
            _check_name(name)
        if locale in (self.name_localizations or {}):
            raise self._localized_twice_error(locale, "name")
        if description is not None:
            _check_description(description)
            if locale in (self.description_localizations or {}):
                raise self._localized_twice_error(locale, "description")
            self.description_localizations = {
                **(self.description_localizations or {}),
                locale: description,
            }
        self.name_localizations = {**(self.name_localizations or {}), locale: name}

    def _localized_twice_error(self, locale: str, field: str) -> ValueError:
        return ValueError(
            f"Command {_full_name(self)!r} already has a {field} for {locale!r}. Use "
            f"either localization() or {field}_localizations=, once for each language."
        )


class _LocalizedFunctions(_Localizable):
    """The translations of a command that runs a function."""

    def _localization_decorator(
        self,
        locale: discord.Locale | str,
        name: str | None,
        description: str | None,
        call_original: bool | None,
    ):
        locale = _convert_locale(locale)

        def decorator(func):
            _check_localized_function(func)
            original = call_original
            if original is None:
                original = _is_empty(func)
            if original is None:
                original = False
                warnings.warn(
                    f"{func!r} has no byte code, so it is not known whether its body "
                    f"is empty. It will run for {locale!r}. Set call_original=True to "
                    "run the function of the command instead, or call_original=False "
                    "to hide this warning.",
                    RuntimeWarning,
                    stacklevel=2,
                )
            localization = _Localization(func, bool(original))
            self._check_new_localization(localization)
            self._add_localization(locale, func, name, description)
            self._localizations = {**self._localizations, locale: localization}
            return func

        return decorator

    def _check_new_localization(self, localization: _Localization) -> None:
        """Check what is already known when the function is decorated."""

    def _check_parameters(
        self, localization: _Localization, skipping_argument: int
    ) -> None:
        """Raise if the function can not be called with the arguments of the command.

        ``skipping_argument`` is the number of parameters before the first option in
        the function of the command.
        """
        if localization.call_original:
            return
        func = localization.func
        location = f"{getattr(func, '__qualname__', func)!s}, a localization of "
        location += f"command {_full_name(self)!r},"
        leading = 1 if inspect.ismethod(func) else skipping_argument
        parameters = list(_signature_parameters(func).values())
        accepted = _parameters_after(parameters, leading)
        if accepted is None:
            raise TypeError(
                f"{location} must take {'self and ctx' if leading == 2 else 'ctx'}."
            )
        original = {
            x.name: x
            for x in list(_signature_parameters(self.func).values())[skipping_argument:]
        }
        options = {
            x.parameter_name
            for x in getattr(self, "options", ())
            if isinstance(x, CommandOption)
        }
        for parameter in accepted:
            if parameter.kind in (parameter.VAR_POSITIONAL, parameter.VAR_KEYWORD):
                continue
            if parameter.name not in original:
                raise TypeError(
                    f"{location} has the parameter {parameter.name!r}, which the "
                    f"command does not have. It has: {', '.join(original) or 'none'}."
                )
            if parameter.kind is parameter.POSITIONAL_ONLY:
                raise TypeError(
                    f"The parameter {parameter.name!r} of {location} can not be "
                    "positional-only."
                )
            if (
                parameter.name not in options
                and parameter.default is parameter.empty
                and original[parameter.name].default is parameter.empty
            ):
                raise TypeError(
                    f"{location} needs a value for {parameter.name!r}, which is not "
                    "an option."
                )

    def _find_localization(self, locale: str | None) -> _Localization | None:
        for candidate in _candidates(locale):
            if candidate in self._localizations:
                return self._localizations[candidate]
            # Discord shows this name, which belongs to the function of the command.
            if candidate in (self.name_localizations or {}):
                return None
        return None

    def _get_localized_callback(self, locale: str | None) -> Callable:
        localization = self._find_localization(locale)
        if localization is None or localization.call_original:
            return self.callback
        return functools.partial(self._run_localization, localization.func)

    async def _run_localization(self, func: Callable, ctx, /, **arguments):
        leading = [ctx]
        if self.cog is not None and not inspect.ismethod(func):
            leading.insert(0, self.cog)
        parameters = _parameters_after(
            list(_signature_parameters(func).values()), len(leading)
        )
        if not any(x.kind is x.VAR_KEYWORD for x in parameters):
            names = {x.name for x in parameters}
            arguments = {k: v for k, v in arguments.items() if k in names}
        # An option that was left out has the default of the command's function if the
        # localized one has none.
        for parameter in parameters:
            if (
                parameter.name in arguments
                or parameter.default is not parameter.empty
                or parameter.kind in (parameter.VAR_POSITIONAL, parameter.VAR_KEYWORD)
            ):
                continue
            original = _signature_parameters(self.func).get(parameter.name)
            if original is not None and original.default is not original.empty:
                arguments[parameter.name] = original.default
        return await func(*leading, **arguments)


class _LocalizedCommand(_LocalizedFunctions):
    """The translations of a slash command or subcommand."""

    def localization(
        self,
        locale: discord.Locale | str,
        name: str = None,
        description: str = None,
        call_original: bool = None,
    ):
        """A decorator that defines the localization of the command for a language.

        The translated name and description are displayed to users with this language,
        and the decorated function is called. If its body is empty (``pass``, ``...``,
        ``return``, ``return None`` or only a docstring), the original function is
        called instead.

        The function receives the options with the parameter names of the original
        function. Unused parameters can be omitted. The types, constraints, translations
        and autocomplete of the options are taken from the original command.

        If there is no translation for ``en-US``, Discord displays the one for ``en-GB``
        and vice versa. If there is none for ``es-419``, the one for ``es-ES`` is
        displayed. The function is selected by the same rule. For a command in American
        English with a translation for ``en-GB``, specify a translation for ``en-US`` as
        well.

        The function is returned unchanged, so it can be used for multiple languages.

        Parameters
        ----------
        locale: Union[discord.Locale, str]
            The language, such as ``discord.Locale.korean`` or ``"ko"``.
        name: Optional[str]
            The translated name. Defaults to the name of the function.
        description: Optional[str]
            The translated description. Defaults to the description of the command.
        call_original: Optional[bool]
            Whether to call the original function instead of the decorated function. By
            default, the original function is called if the body of the decorated
            function is empty. This cannot be determined for compiled functions (Cython,
            Nuitka), for which the argument is required.

        Raises
        ------
        ValueError
            The command already has a translation for the language, the language is not
            supported by Discord, or the name or description is invalid.
        TypeError
            The function is not a coroutine function. Also raised if the function has a
            parameter that the original function does not have. This is checked when the
            command is added to a client, or immediately if it has already been added.
        """
        return self._localization_decorator(locale, name, description, call_original)

    def _check_new_localization(self, localization: _Localization) -> None:
        if self._options_bound:
            self._check_options(localization)

    def _check_options(self, localization: _Localization) -> None:
        # The function of a command with subcommands never runs.
        if not getattr(self, "is_subcommand", False):
            self._check_parameters(localization, 1 if self.cog is None else 2)

    def _bind_localizations(self) -> None:
        """Call when ``options`` include those of the parameters."""
        for localization in self._localizations.values():
            # A decorator written above ``localization`` has marked it since.
            _check_localized_function(localization.func)
            self._check_options(localization)


class _LocalizedMenuCommand(_LocalizedFunctions):
    """The translations of a user or message command."""

    def localization(
        self,
        locale: discord.Locale | str,
        name: str = None,
        *,
        call_original: bool = None,
    ):
        """A decorator that defines the localization of the command for a language.

        Same as :meth:`Command.localization`, but without a description. The name can
        contain spaces and uppercase letters.

        Parameters
        ----------
        locale: Union[discord.Locale, str]
            The language, such as ``discord.Locale.korean`` or ``"ko"``.
        name: Optional[str]
            The translated name. Defaults to the name of the function.
        call_original: Optional[bool]
            Whether to call the original function instead of the decorated function.

        Raises
        ------
        ValueError
            The command already has a translation for the language, the language is not
            supported by Discord, or the name is invalid.
        TypeError
            The function is not a coroutine function, or its parameters differ from the
            original function.
        """
        return self._localization_decorator(locale, name, None, call_original)

    def _check_new_localization(self, localization: _Localization) -> None:
        # Whether there is a ``self`` is only known from the function of the command.
        parameters = _signature_parameters(self.func).values()
        if any(x.kind is x.VAR_POSITIONAL for x in parameters):
            return
        positional = (inspect.Parameter.POSITIONAL_ONLY, _POSITIONAL_OR_KEYWORD)
        required = [
            x for x in parameters if x.kind in positional and x.default is x.empty
        ]
        self._check_parameters(localization, len(required))


# Subcommand
class SubCommand(_Autocompletable, _LocalizedCommand, BaseCore, ApplicationSubcommand):
    """A subcommand created by :meth:`Command.subcommand` or
    :meth:`SubCommandGroup.subcommand`.

    Attributes
    ----------
    name: str
        The name of the subcommand.
    description: str
        The description of the subcommand.
    options: list[CommandOption]
        The options. Options defined by the parameters of the function are included
        after the command is added to a client.
    parents: Union[Command, SubCommandGroup]
        The command or group to which the subcommand belongs.
    top_parents: Command
        The top-level command to which the subcommand belongs, including subcommands in
        a group.
    cog: Optional[object]
        The cog to which the subcommand belongs.
    """

    def __init__(self, func: Callable, parents, *args, **kwargs):
        if kwargs.get("name") is None:
            kwargs["name"] = func.__name__
        self.parents: Command | SubCommandGroup = parents
        self.top_parents: Command = kwargs.pop("top_parents", self.parents)

        self.base_options = _declared_options(func, kwargs.get("options"))
        kwargs["options"] = self.base_options
        super().__init__(func, *args, **kwargs)
        self.parents.options.append(self)

    def set_signature_option(self) -> None:
        """Since add_interaction_command is called and cog information is entered in parents,
        parents value is reflected and skipping_argument value is determined.
        """
        self.options = get_signature_option(
            self.func,
            self.base_options,
            skipping_argument=1 if self.top_parents.cog is None else 2,
            command_name=_full_name(self),
        )
        self._bind_localizations()
        self._bind_autocomplete_handlers()


class SubCommandGroup(_Localizable, BaseCore, ApplicationSubcommandGroup):
    """A group of subcommands created by :meth:`Command.subcommand_group`.

    A group cannot be used itself, so its function is not executed.

    Attributes
    ----------
    name: str
        The name of the group.
    description: str
        The description of the group.
    options: list[SubCommand]
        The subcommands of the group.
    parents: Command
        The command to which the group belongs.
    cog: Optional[object]
        The cog to which the group belongs.
    """

    options: list[SubCommand]

    def __init__(self, func: Callable, parents, *args, **kwargs):
        if kwargs.get("name") is None:
            kwargs["name"] = func.__name__
        self.parents: Command = parents
        kwargs["options"] = list(kwargs.get("options") or [])
        super().__init__(func, *args, **kwargs)
        self.parents.options.append(self)

    def subcommand(
        self,
        name: str = None,
        description: str = DEFAULT_DESCRIPTION,
        cls: classmethod = None,
        options: list[CommandOption] | None = None,
        *,
        name_localizations: Mapping[discord.Locale | str, str] = None,
        description_localizations: Mapping[discord.Locale | str, str] = None,
    ):
        """A decorator that adds a subcommand to the group.

        Parameters
        ----------
        name: Optional[str]
            The name of the subcommand. Defaults to the name of the function.
        description: str
            The description of the subcommand. Max. 100 characters.
        cls
            The class of the created object. Changing it is usually not required.
        options: Optional[list[CommandOption]]
            The options, if they are not defined with :func:`option`.
        name_localizations: Mapping[Union[discord.Locale, str], str]
            The translations of the name, such as ``{"ko": "..."}``.
        description_localizations: Mapping[Union[discord.Locale, str], str]
            The translations of the description.
        """
        if cls is None:
            cls = SubCommand

        def decorator(func):
            return cls(
                func,
                name=name,
                description=description,
                options=options,
                top_parents=self.parents,
                name_localizations=name_localizations,
                description_localizations=description_localizations,
                parents=self,
            )

        return decorator

    def localization(
        self,
        locale: discord.Locale | str,
        name: str = None,
        description: str = None,
    ):
        """A decorator that defines the localization of the name and description of the
        group.

        A group is not executed, so the decorated function is not called. The function
        is returned unchanged.

        Parameters
        ----------
        locale: Union[discord.Locale, str]
            The language, such as ``discord.Locale.korean`` or ``"ko"``.
        name: Optional[str]
            The translated name. Defaults to the name of the function.
        description: Optional[str]
            The translated description. Defaults to the description of the group.

        Raises
        ------
        ValueError
            The group already has a translation for the language, the language is not
            supported by Discord, or the name or description is invalid.
        """
        locale = _convert_locale(locale)

        def decorator(func):
            self._add_localization(locale, func, name, description)
            return func

        return decorator

    def set_signature_option(self) -> None:
        """Since add_interaction_command is called and cog information is entered in parents,
        parents value is reflected and skipping_argument value is determined.
        """
        for opt in self.options:
            opt.set_signature_option()


class BaseCommand(BaseCore):
    def __init__(
        self,
        func: Callable,
        sync_command: bool = None,
        *args,
        scope: GuildScope | GlobalScope = None,
        **kwargs,
    ):
        if scope is not None:
            _check_scope(scope)
        if kwargs.get("name") is None:
            kwargs["name"] = func.__name__
        for field, value in getattr(func, "__command_permissions__", {}).items():
            if kwargs.get(field) is not None:
                raise _set_twice_error(func, field)
            kwargs[field] = value
        super().__init__(func, *args, **kwargs)
        self.sync_command: bool = sync_command
        # Read when the command is added to a client.
        self.scope: GuildScope | GlobalScope | None = scope


class Command(_Autocompletable, _LocalizedCommand, BaseCommand, SlashCommand):
    """A slash command created by :func:`command`.

    Also has the attributes of :class:`SlashCommand`.

    Attributes
    ----------
    sync_command: Optional[bool]
        The value of ``sync_command`` specified in the declaration of the command.
    scope: Optional[Union[GuildScope, GlobalScope]]
        The scope specified in the declaration of the command, or the scope of the cog.
    cog: Optional[object]
        The cog to which the command belongs.
    """

    def __init__(
        self,
        func: Callable,
        options: list[CommandOption | SubCommand | SubCommandGroup] = None,
        sync_command: bool = None,
        **kwargs,
    ):
        # As they were written; ``options`` has those of the parameters once the
        # command is added to a client.
        self.base_options = _declared_options(func, options)
        super().__init__(
            func=func,
            sync_command=sync_command,
            options=self.base_options,
            **kwargs,
        )

    def set_signature_option(self) -> None:
        """Since add_interaction_command is called and cog information is entered in parents,
        parents value is reflected and skipping_argument value is determined.
        """
        if self.is_subcommand:
            declared = [x for x in self.base_options if isinstance(x, CommandOption)]
            if declared:
                raise TypeError(
                    f"Command {self.name!r} has subcommands, so it cannot have the "
                    f"options {_option_names(declared)}."
                )
            # Options from the parameters, if it was added before its subcommands
            self.options = [x for x in self.options if not isinstance(x, CommandOption)]
            for opt in self.options:
                opt.set_signature_option()
        else:
            self.options = get_signature_option(
                self.func,
                self.base_options,
                skipping_argument=1 if self.cog is None else 2,
                command_name=self.name,
            )
        self._bind_localizations()
        self._bind_autocomplete_handlers()

    def subcommand(
        self,
        name: str = None,
        description: str = DEFAULT_DESCRIPTION,
        cls: classmethod = None,
        options: list[CommandOption] = None,
        *,
        name_localizations: Mapping[discord.Locale | str, str] = None,
        description_localizations: Mapping[discord.Locale | str, str] = None,
    ):
        """A decorator that adds a subcommand.

        A command with subcommands cannot be used itself: its function is not executed,
        and it cannot have options. The permissions and the scope of the command apply
        to all subcommands.

        Parameters
        ----------
        name: Optional[str]
            The name of the subcommand. Defaults to the name of the function.
        description: str
            The description of the subcommand. Max. 100 characters.
        cls
            The class of the created object. Changing it is usually not required.
        options: Optional[list[CommandOption]]
            The options, if they are not defined with :func:`option`.
        name_localizations: Mapping[Union[discord.Locale, str], str]
            The translations of the name, such as ``{"ko": "..."}``.
        description_localizations: Mapping[Union[discord.Locale, str], str]
            The translations of the description.
        """
        if cls is None:
            cls = SubCommand

        def decorator(func):
            new_cls = cls(
                func,
                name=name,
                description=description,
                options=options,
                top_parents=self,
                name_localizations=name_localizations,
                description_localizations=description_localizations,
                parents=self,
            )

            return new_cls

        return decorator

    def subcommand_group(
        self,
        name: str = None,
        description: str = DEFAULT_DESCRIPTION,
        cls: classmethod = None,
        options: list = None,
        *,
        name_localizations: Mapping[discord.Locale | str, str] = None,
        description_localizations: Mapping[discord.Locale | str, str] = None,
    ):
        """A decorator that adds a group of subcommands.

        The function specifies only the name and is not executed. Groups cannot be
        nested.

        Parameters
        ----------
        name: Optional[str]
            The name of the group. Defaults to the name of the function.
        description: str
            The description of the group. Max. 100 characters.
        cls
            The class of the created object. Changing it is usually not required.
        options: Optional[list[SubCommand]]
            Existing subcommands. Subcommands are usually added with
            :meth:`SubCommandGroup.subcommand`.
        name_localizations: Mapping[Union[discord.Locale, str], str]
            The translations of the name, such as ``{"ko": "..."}``.
        description_localizations: Mapping[Union[discord.Locale, str], str]
            The translations of the description.
        """
        if cls is None:
            cls = SubCommandGroup

        def decorator(func):
            new_cls = cls(
                func,
                name=name,
                description=description,
                options=options,
                parents=self,
                name_localizations=name_localizations,
                description_localizations=description_localizations,
            )
            return new_cls

        return decorator

    @property
    def is_subcommand(self) -> bool:
        """Whether the command has subcommands or groups."""
        for opt in self.options:
            if isinstance(opt, (SubCommand, SubCommandGroup)):
                return True
        else:
            return False


class MemberCommand(_LocalizedMenuCommand, BaseCommand, UserCommand):
    """A user command created by :func:`user`.

    Also has the attributes of :class:`UserCommand`.

    Attributes
    ----------
    sync_command: Optional[bool]
        The value of ``sync_command`` specified in the declaration of the command.
    scope: Optional[Union[GuildScope, GlobalScope]]
        The scope specified in the declaration of the command, or the scope of the cog.
    cog: Optional[object]
        The cog to which the command belongs.
    """

    pass


class ContextMenuCommand(_LocalizedMenuCommand, BaseCommand, ContextMenu):
    """A message command created by :func:`message`.

    Also has the attributes of :class:`ContextMenu`.

    Attributes
    ----------
    sync_command: Optional[bool]
        The value of ``sync_command`` specified in the declaration of the command.
    scope: Optional[Union[GuildScope, GlobalScope]]
        The scope specified in the declaration of the command, or the scope of the cog.
    cog: Optional[object]
        The cog to which the command belongs.
    """

    pass


decorator_command_types = Command | MemberCommand | ContextMenuCommand


def _not_a_command_error(target) -> TypeError:
    return TypeError(
        f"{getattr(target, '__qualname__', target)!s}: permissions can only be set on "
        "a top-level command, not on a subcommand, group or component handler."
    )


def _set_twice_error(target, field: str) -> TypeError:
    name = getattr(target, "__qualname__", target)
    return TypeError(f"{name!s}: {field} is set more than once.")


def _check_unprotected(func) -> None:
    if any(hasattr(func, x) for x in _FOREIGN_PROTECTIONS):
        raise _foreign_protection_error(func)
    if hasattr(func, "__command_permissions__"):
        raise _not_a_command_error(func)


def _check_autocomplete_handler(func) -> None:
    _check_unprotected(func)
    if not inspect.iscoroutinefunction(inspect.unwrap(func)):
        raise TypeError(
            f"The autocomplete handler {getattr(func, '__qualname__', func)!s} must "
            "be a coroutine function."
        )


def _check_localized_function(func) -> None:
    _check_unprotected(func)
    unwrapped = inspect.unwrap(func)
    if inspect.iscoroutinefunction(unwrapped):
        return
    # Compiled functions are not recognized as coroutine functions.
    others = (BaseCore, type, functools.partial, types.FunctionType, types.MethodType)
    if isinstance(unwrapped, others) or not callable(unwrapped):
        raise TypeError(
            f"The localization {getattr(func, '__qualname__', func)!s} must be a "
            "coroutine function."
        )


def _convert_locale(locale: discord.Locale | str) -> str:
    try:
        return discord.Locale(getattr(locale, "value", locale)).value
    except ValueError:
        raise ValueError(
            f"{locale!r} is not a locale of Discord: "
            "@command.localization(discord.Locale.korean)"
        ) from None


def _find_option(options: list, name: str) -> CommandOption | None:
    """The option with that name in Discord, otherwise that with that parameter name."""
    options = [x for x in options if isinstance(x, CommandOption)]
    for opt in options:
        if (opt._name or opt.parameter_name) == name:
            return opt
    return next((x for x in options if x.parameter_name == name), None)


def _set_command_permission(target, field: str, value):
    """Set a permission field of a command, or of the function that will become one."""
    if isinstance(target, BaseCore):
        if not isinstance(target, BaseCommand):
            raise _not_a_command_error(target.func)
        if getattr(target, field) is not None:
            raise _set_twice_error(target.func, field)
        setattr(target, field, value)
        return target
    # Not on other objects, such as a command of discord.py, which would ignore it.
    if not inspect.isfunction(target):
        raise TypeError(f"Permissions can only be set on a command, not {target!r}.")
    declared = getattr(target, "__command_permissions__", {})
    if field in declared:
        raise _set_twice_error(target, field)
    target.__command_permissions__ = {**declared, field: value}
    return target


def command(
    name: str = None,
    description: str = DEFAULT_DESCRIPTION,
    cls: classmethod = None,
    options: list[CommandOption] = None,
    sync_command: bool = None,
    *,
    nsfw: bool = None,
    default_member_permissions: discord.Permissions | int | str = None,
    contexts: Iterable[ApplicationContextType | int] = None,
    integration_types: Iterable[ApplicationIntegrationType | int] = None,
    name_localizations: Mapping[discord.Locale | str, str] = None,
    description_localizations: Mapping[discord.Locale | str, str] = None,
    scope: GuildScope | GlobalScope = None,
):
    """A decorator that defines a slash command.

    ``nsfw``, ``default_member_permissions``, ``contexts`` and ``integration_types`` can
    be specified as arguments or with the decorators of
    :mod:`~discord.ext.interaction.permission`, but not both for the same field.

    Translations of the name and description can be specified as arguments or with
    :meth:`Command.localization`, but not both for the same language.

    Parameters
    ----------
    name: Optional[str]
        The name of the command. Max. 32 characters, lowercase and without spaces.
        Defaults to the name of the function.
    description: str
        The description of the command. Max. 100 characters.
    cls
        The class of the created object. Changing it is usually not required.
    options: Optional[list[CommandOption]]
        The options, if they are not defined with :func:`option`.
    sync_command: Optional[bool]
        Whether to register the command on Discord when it is added to a client. See
        :meth:`Client.add_interaction_command`.
    nsfw: Optional[bool]
        Whether the command is age-restricted.
    default_member_permissions: Optional[Union[discord.Permissions, int, str]]
        The permissions required to view the command.
    contexts: Optional[Iterable[Union[ApplicationContextType, int]]]
        The places in which the command can be used. Only for global commands.
    integration_types: Optional[Iterable[Union[ApplicationIntegrationType, int]]]
        The installation types for which the command is available. Only for global
        commands.
    name_localizations: Mapping[Union[discord.Locale, str], str]
        The translations of the name, such as ``{"ko": "..."}``.
    description_localizations: Mapping[Union[discord.Locale, str], str]
        The translations of the description.
    scope: Optional[Union[GuildScope, GlobalScope]]
        If a :class:`GuildScope` is specified, the command is registered only in the
        guilds of the scope. Takes precedence over the ``scope`` of a cog.
    """
    if cls is None:
        cls = Command

    def decorator(func):
        return cls(
            func,
            name=name,
            description=description,
            options=options,
            sync_command=sync_command,
            nsfw=nsfw,
            default_member_permissions=default_member_permissions,
            contexts=contexts,
            integration_types=integration_types,
            name_localizations=name_localizations,
            description_localizations=description_localizations,
            scope=scope,
        )

    return decorator


def user(
    name: str = None,
    cls: classmethod = None,
    sync_command: bool = None,
    *,
    nsfw: bool = None,
    default_member_permissions: discord.Permissions | int | str = None,
    contexts: Iterable[ApplicationContextType | int] = None,
    integration_types: Iterable[ApplicationIntegrationType | int] = None,
    name_localizations: Mapping[discord.Locale | str, str] = None,
    scope: GuildScope | GlobalScope = None,
):
    """A decorator that defines a user command, which is displayed in the context menu
    of a user.

    The function receives a :class:`UserCommandContext`. User commands do not have a
    description.

    Parameters
    ----------
    name: Optional[str]
        The name of the command. Max. 32 characters. Can contain spaces and uppercase
        letters. Defaults to the name of the function.
    cls
        The class of the created object. Changing it is usually not required.
    sync_command: Optional[bool]
        Same as in :func:`command`. This also applies to the following arguments.
    """
    if cls is None:
        cls = MemberCommand

    def decorator(func):
        return cls(
            func,
            name=name,
            sync_command=sync_command,
            nsfw=nsfw,
            default_member_permissions=default_member_permissions,
            contexts=contexts,
            integration_types=integration_types,
            name_localizations=name_localizations,
            scope=scope,
        )

    return decorator


def message(
    name: str = None,
    cls: classmethod = None,
    sync_command: bool = None,
    *,
    nsfw: bool = None,
    default_member_permissions: discord.Permissions | int | str = None,
    contexts: Iterable[ApplicationContextType | int] = None,
    integration_types: Iterable[ApplicationIntegrationType | int] = None,
    name_localizations: Mapping[discord.Locale | str, str] = None,
    scope: GuildScope | GlobalScope = None,
):
    """A decorator that defines a message command, which is displayed in the context
    menu of a message.

    The function receives a :class:`MessageCommandContext`. Message commands do not have
    a description.

    Parameters
    ----------
    name: Optional[str]
        The name of the command. Max. 32 characters. Can contain spaces and uppercase
        letters. Defaults to the name of the function.
    cls
        The class of the created object. Changing it is usually not required.
    sync_command: Optional[bool]
        Same as in :func:`command`. This also applies to the following arguments.
    """
    if cls is None:
        cls = ContextMenuCommand

    def decorator(func):
        return cls(
            func,
            name=name,
            sync_command=sync_command,
            nsfw=nsfw,
            default_member_permissions=default_member_permissions,
            contexts=contexts,
            integration_types=integration_types,
            name_localizations=name_localizations,
            scope=scope,
        )

    return decorator


context = deprecated_function(message, "context")


def _declared_options(func, options: list | None) -> list:
    """The options in the order they are written: the argument, then the decorators."""
    return [*(options or []), *getattr(func, "__command_options__", [])]


def _full_name(command) -> str:
    """The name of a command with those of its group and top-level command."""
    parents = getattr(command, "parents", None)
    if parents is None:
        return command.name
    return f"{_full_name(parents)} {command.name}"


def get_call_arguments(
    command: Command | SubCommand, values: dict[str, Any]
) -> dict[str, Any]:
    """Turn the values Discord sent into the arguments of the command's function.

    Parameters
    ----------
    command: Union[Command, SubCommand]
        The command that is called.
    values: dict[str, Any]
        The values by option name.

    Raises
    ------
    TypeError
        The command has no option with that name.
    """
    for opt in command.options:
        try:
            opt._resolve_type()  # It may contain the name of the option.
        except TypeError:
            pass
    options = {opt.name: opt for opt in command.options}
    unknown = [name for name in values if name not in options]
    if unknown:
        raise TypeError(
            f"Command {_full_name(command)!r} has no option "
            f"{', '.join(map(repr, unknown))}. The command registered at Discord "
            "may be out of date."
        )

    # Built anew because an option can have the name of another parameter.
    arguments = {
        options[name].parameter_name or name: value for name, value in values.items()
    }
    for opt in options.values():
        if opt.name not in values and opt._receives_none():
            arguments[opt.parameter_name] = None
    return arguments


def get_localized_callback(command, locale: discord.Locale | None) -> Callable:
    """The callback of a command for a user's language.

    That is a localized function if there is one, otherwise the function of the command.
    It is called with ``ctx`` and the result of :func:`get_call_arguments`.
    """
    if not isinstance(command, _LocalizedFunctions):
        return command.callback
    return command._get_localized_callback(getattr(locale, "value", locale))
