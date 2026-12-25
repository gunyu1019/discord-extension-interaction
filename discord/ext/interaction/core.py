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
from typing import Callable, Coroutine, Any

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
from .utils import async_all, deprecated_function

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


class BaseCore:
    def __init__(self, func: Callable, checks=None, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.func = func

        if checks is None:
            checks = []
        if hasattr(func, "__commands_checks__"):
            decorator_checks = getattr(func, "__commands_checks__")
            decorator_checks.reverse()
            checks += decorator_checks
        self.checks: list = checks
        self.cog = None

    def __call__(self, *args, **kwargs):
        return self.callback(*args, **kwargs)

    def callback(self, *args, **kwargs) -> Coroutine[Any, Any, Any]:
        if self.cog is None:
            return self.func(*args, **kwargs)
        return self.func(self.cog, *args, **kwargs)

    async def can_run(self, ctx):
        predicates = self.checks
        if len(predicates) == 0:
            # since we have no checks, then we just return True.
            return True

        return await async_all(predicate(ctx) for predicate in predicates)


# Subcommand
class SubCommand(BaseCore, ApplicationSubcommand):
    def __init__(self, func: Callable, parents, checks=None, *args, **kwargs):
        if kwargs.get("name") is None:
            kwargs["name"] = func.__name__
        self.parents: Command | SubCommandGroup = parents
        self.top_parents: Command = kwargs.pop("top_parents", self.parents)

        self.base_options = _declared_options(func, kwargs.get("options"))
        kwargs["options"] = self.base_options
        super().__init__(func=func, checks=checks, *args, **kwargs)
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


class SubCommandGroup(BaseCore, ApplicationSubcommandGroup):
    options: list[SubCommand]

    def __init__(self, func: Callable, parents, checks=None, *args, **kwargs):
        if kwargs.get("name") is None:
            kwargs["name"] = func.__name__
        self.parents: Command = parents
        kwargs["options"] = list(kwargs.get("options") or [])
        super().__init__(func=func, checks=checks, *args, **kwargs)
        self.parents.options.append(self)

    def subcommand(
        self,
        name: str = None,
        description: str = DEFAULT_DESCRIPTION,
        cls: classmethod = None,
        checks=None,
        options: list[CommandOption] | None = None,
    ):
        if cls is None:
            cls = SubCommand

        def decorator(func):
            return cls(
                func,
                name=name,
                description=description,
                checks=checks,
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
    def __init__(
        self, func: Callable, checks=None, sync_command: bool = None, *args, **kwargs
    ):
        if kwargs.get("name") is None:
            kwargs["name"] = func.__name__
        super().__init__(func=func, checks=checks, *args, **kwargs)
        self.sync_command: bool = sync_command


class Command(BaseCommand, SlashCommand):
    def __init__(
        self,
        func: Callable,
        checks=None,
        options: list[CommandOption | SubCommand | SubCommandGroup] = None,
        sync_command: bool = None,
        **kwargs,
    ):
        # As they were written; ``options`` has those of the parameters once the
        # command is added to a client.
        self.base_options = _declared_options(func, options)
        super().__init__(
            func=func,
            checks=checks,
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

    def subcommand(
        self,
        name: str = None,
        description: str = DEFAULT_DESCRIPTION,
        cls: classmethod = None,
        checks=None,
        options: list[CommandOption] = None,
    ):
        if cls is None:
            cls = SubCommand

        def decorator(func):
            new_cls = cls(
                func,
                name=name,
                description=description,
                checks=checks,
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


def command(
    name: str = None,
    description: str = DEFAULT_DESCRIPTION,
    cls: classmethod = None,
    checks=None,
    options: list[CommandOption] = None,
    sync_command: bool = None,
):
    if cls is None:
        cls = Command

    def decorator(func):
        return cls(
            func,
            name=name,
            description=description,
            checks=checks,
            options=options,
            sync_command=sync_command,
        )

    return decorator


def user(
    name: str = None,
    cls: classmethod = None,
    checks=None,
    sync_command: bool = None,
):
    """A decorator that creates a command for the context menu of a user.

    The name may contain spaces and capital letters. It has no description.
    """
    if cls is None:
        cls = MemberCommand

    def decorator(func):
        return cls(func, name=name, checks=checks, sync_command=sync_command)

    return decorator


def message(
    name: str = None,
    cls: classmethod = None,
    checks=None,
    sync_command: bool = None,
):
    """A decorator that creates a command for the context menu of a message.

    The name may contain spaces and capital letters. It has no description.
    """
    if cls is None:
        cls = ContextMenuCommand

    def decorator(func):
        return cls(func, name=name, checks=checks, sync_command=sync_command)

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
