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

# Reads the options of a command from the parameters of its function.

import copy
import functools
import inspect
import sys
import types
import typing

from .command_option import CommandOption, _parse_hint, _TypeHint

__all__ = []

if sys.version_info >= (3, 14):
    import annotationlib


_POSITIONAL_OR_KEYWORD = inspect.Parameter.POSITIONAL_OR_KEYWORD


def _parameters_after(
    parameters: list[inspect.Parameter], leading: int
) -> list[inspect.Parameter] | None:
    """What is left after ``leading`` positional arguments, ``None`` if too many."""
    for index, parameter in enumerate(parameters):
        if leading == 0 or parameter.kind is parameter.VAR_POSITIONAL:
            return parameters[index:]
        if parameter.kind not in (parameter.POSITIONAL_ONLY, _POSITIONAL_OR_KEYWORD):
            return None
        leading -= 1
    return [] if leading == 0 else None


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


def _option_names(options: list[CommandOption]) -> str:
    return ", ".join(repr(x._name) if x._name else "without a name" for x in options)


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
        if parameter.kind not in (
            parameter.POSITIONAL_OR_KEYWORD,
            parameter.KEYWORD_ONLY,
        ):
            raise TypeError(
                f"The {location} cannot be an option: "
                "options are passed by name, one for each parameter."
            )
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
