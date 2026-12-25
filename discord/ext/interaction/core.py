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

import copy
import functools
import inspect
import sys
import types
import typing
from typing import Callable, Coroutine, Any, Iterable, Mapping

import discord

from .commands import (
    DEFAULT_DESCRIPTION,
    ApplicationSubcommand,
    ApplicationSubcommandGroup,
    CommandOption,
    SlashCommand,
    UserCommand,
    ContextMenu,
    _parse_hint,
    _TypeHint,
)
from .enums import ApplicationContextType, ApplicationIntegrationType
from .utils import deprecated_function

__all__ = [
    "Command",
    "ContextMenuCommand",
    "SubCommandGroup",
    "SubCommand",
    "MemberCommand",
    "command",
    "user",
    "message",
    "context",
]

if sys.version_info >= (3, 14):
    import annotationlib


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
        """A decorator that sets the autocomplete handler of an option.

        The handler is called with the :class:`AutocompleteContext`, after ``self``
        for a command of a cog. While the user types in that option, only this handler
        runs: ``on_autocomplete`` is not dispatched.

        It responds with :meth:`AutocompleteContext.autocomplete`, or returns the
        choices: a list or other iterable of :class:`CommandOptionChoice`, or of
        :class:`str`, :class:`int` and :class:`float`, which are both the name and the
        value of a choice. The return value is ignored if the handler has already
        responded. If it returns ``None`` without responding, nothing is sent and
        Discord tells the user that loading the options failed; return ``[]`` to show
        that there are none.

        Errors, including more than 25 choices and a response Discord
        rejects, are dispatched as ``on_autocomplete_error(ctx, error)``, and logged
        if nothing listens to it. :meth:`Client.can_run` is not asked.

        The function is returned unchanged, so it can handle several options. A
        decorator that wraps it has to be written below this one to take effect.

        Parameters
        ----------
        option_name: str
            The name of the option in Discord, or the name of its parameter if no
            option has that name in Discord.

        Raises
        ------
        TypeError
            The option already has a handler, or the function is not a coroutine
            function. When the command is added to a client, or here if that has
            happened already: it has no such option, or the option does not have
            ``autocomplete=True``.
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


# Subcommand
class SubCommand(_Autocompletable, BaseCore, ApplicationSubcommand):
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
        """Since add_interaction is called and cog information is entered in parents,
        parents value is reflected and skipping_argument value is determined.
        """
        self.options = get_signature_option(
            self.func,
            self.base_options,
            skipping_argument=1 if self.top_parents.cog is None else 2,
            command_name=_full_name(self),
        )
        self._bind_autocomplete_handlers()


class SubCommandGroup(BaseCore, ApplicationSubcommandGroup):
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
    ):
        if cls is None:
            cls = SubCommand

        def decorator(func):
            return cls(
                func,
                name=name,
                description=description,
                options=options,
                top_parents=self.parents,
                parents=self,
            )

        return decorator

    def set_signature_option(self) -> None:
        """Since add_interaction is called and cog information is entered in parents,
        parents value is reflected and skipping_argument value is determined.
        """
        for opt in self.options:
            opt.set_signature_option()


class BaseCommand(BaseCore):
    def __init__(self, func: Callable, sync_command: bool = None, *args, **kwargs):
        if kwargs.get("name") is None:
            kwargs["name"] = func.__name__
        for field, value in getattr(func, "__command_permissions__", {}).items():
            if kwargs.get(field) is not None:
                raise _set_twice_error(func, field)
            kwargs[field] = value
        super().__init__(func, *args, **kwargs)
        self.sync_command: bool = sync_command


class Command(_Autocompletable, BaseCommand, SlashCommand):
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
        """Since add_interaction is called and cog information is entered in parents,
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
        self._bind_autocomplete_handlers()

    def subcommand(
        self,
        name: str = None,
        description: str = DEFAULT_DESCRIPTION,
        cls: classmethod = None,
        options: list[CommandOption] = None,
    ):
        if cls is None:
            cls = SubCommand

        def decorator(func):
            new_cls = cls(
                func,
                name=name,
                description=description,
                options=options,
                top_parents=self,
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
    ):
        if cls is None:
            cls = SubCommandGroup

        def decorator(func):
            new_cls = cls(
                func, name=name, description=description, options=options, parents=self
            )
            return new_cls

        return decorator

    @property
    def is_subcommand(self) -> bool:
        for opt in self.options:
            if isinstance(opt, (SubCommand, SubCommandGroup)):
                return True
        else:
            return False


class MemberCommand(BaseCommand, UserCommand):
    pass


class ContextMenuCommand(BaseCommand, ContextMenu):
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


def _check_autocomplete_handler(func) -> None:
    if any(hasattr(func, x) for x in _FOREIGN_PROTECTIONS):
        raise _foreign_protection_error(func)
    if hasattr(func, "__command_permissions__"):
        raise _not_a_command_error(func)
    if not inspect.iscoroutinefunction(inspect.unwrap(func)):
        raise TypeError(
            f"The autocomplete handler {getattr(func, '__qualname__', func)!s} must "
            "be a coroutine function."
        )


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
):
    """A decorator that creates a slash command.

    ``nsfw``, ``default_member_permissions``, ``contexts`` and ``integration_types``
    can be given here or with the decorators of
    :mod:`~discord.ext.interaction.permission`, but not both for the same field.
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
):
    """A decorator that creates a command for the context menu of a user.

    The name may contain spaces and capital letters. It has no description.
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
):
    """A decorator that creates a command for the context menu of a message.

    The name may contain spaces and capital letters. It has no description.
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
        )

    return decorator


context = deprecated_function(message, "context")


def _declared_options(func, options: list | None) -> list:
    """The options in the order they are written: the argument, then the decorators."""
    return [*(options or []), *getattr(func, "__command_options__", [])]


def _option_names(options: list[CommandOption]) -> str:
    return ", ".join(repr(x._name) if x._name else "without a name" for x in options)


def _full_name(command) -> str:
    """The name of a command with those of its group and top-level command."""
    parents = getattr(command, "parents", None)
    if parents is None:
        return command.name
    return f"{_full_name(parents)} {command.name}"


def _signature_parameters(func):
    if sys.version_info < (3, 14):
        return inspect.signature(func).parameters
    # 3.14 evaluates annotations when they are read, so a name which only exists
    # for type checkers would raise here, even on ``ctx``.
    try:
        return inspect.signature(
            func, annotation_format=annotationlib.Format.FORWARDREF
        ).parameters
    except Exception:
        return inspect.signature(
            func, annotation_format=annotationlib.Format.STRING
        ).parameters


def _evaluate_annotation(annotation, func):
    """Evaluate strings and forward references, including those inside a union."""
    if isinstance(annotation, typing.ForwardRef):
        if hasattr(annotation, "evaluate"):  # 3.14+, knows the enclosing scopes
            annotation = annotation.evaluate(owner=func)
        else:
            annotation = annotation.__forward_arg__
    if isinstance(annotation, str):
        namespace = getattr(func, "__globals__", {})
        return _evaluate_annotation(eval(annotation, namespace), func)
    if typing.get_origin(annotation) in (typing.Union, types.UnionType):
        args = typing.get_args(annotation)
        return typing.Union[tuple(_evaluate_annotation(x, func) for x in args)]
    if typing.get_origin(annotation) is typing.Annotated:
        origin = _evaluate_annotation(annotation.__origin__, func)
        return typing.Annotated[(origin, *annotation.__metadata__)]
    return annotation


def _resolve_annotation(func, parameter: inspect.Parameter, location: str) -> _TypeHint:
    # Each hint on its own rather than typing.get_type_hints(), which fails if any
    # of them does, e.g. that of ``ctx`` with a name that only type checkers know.
    try:
        return _parse_hint(
            _evaluate_annotation(parameter.annotation, inspect.unwrap(func))
        )
    except Exception as error:
        raise TypeError(
            f"Could not resolve the annotation {parameter.annotation!r} of "
            f"{location}: {error}"
        ) from error


def _match_options(
    parameters: list[inspect.Parameter], options: list[CommandOption]
) -> tuple[dict[str, CommandOption], list[CommandOption]]:
    """Find the option of each parameter: by name first, the rest in written order.

    Returns the options by parameter name, and those for which no parameter is left.
    """
    names = {parameter.name for parameter in parameters}
    matched, rest = {}, []
    for opt in options:
        if opt._name in names and opt._name not in matched:
            matched[opt._name] = opt
        else:
            rest.append(opt)
    free = [x.name for x in parameters if x.name not in matched]
    matched.update(zip(free, rest))
    count = len(free)
    return matched, rest[count:]


def get_signature_option(
    func,
    options: list[CommandOption],
    skipping_argument: int = 1,
    command_name: str | None = None,
) -> list[CommandOption]:
    """Create the options of a command from the parameters of its function.

    Parameters
    ----------
    func
        The function of the command.
    options: list[CommandOption]
        The options that were declared. They are copied, not changed.
    skipping_argument: int
        The number of parameters before the first option, such as ``ctx``.
    command_name: Optional[str]
        The name for error messages.

    Raises
    ------
    TypeError
        There are more options than parameters, two options have the same name, or an
        option does not fit the type hint of its parameter.
    """
    function_name = getattr(func, "__qualname__", repr(func))
    of_command = f"function {function_name!r}"
    if command_name is not None:
        of_command += f" (command {command_name!r})"

    parameters = list(_signature_parameters(func).values())[skipping_argument:]
    matched, left_over = _match_options(parameters, options)
    if left_over:
        raise TypeError(
            f"There is no parameter for the options {_option_names(left_over)} "
            f"of {of_command}."
        )

    result, names = [], set()
    for parameter in parameters:
        opt = copy.copy(matched.get(parameter.name)) or CommandOption.empty_option()
        location = f"parameter {parameter.name!r} of {of_command}"

        # A parameter with the type hint ``None`` is not an option.
        if parameter.annotation in (None, "None"):
            continue
        opt._bind(
            parameter,
            functools.partial(_resolve_annotation, func, parameter, location),
            location,
        )
        if opt.name in names:
            raise TypeError(
                f"The option name {opt.name!r} is used more than once in {of_command}."
            )
        names.add(opt.name)
        result.append(opt)
    return result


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
