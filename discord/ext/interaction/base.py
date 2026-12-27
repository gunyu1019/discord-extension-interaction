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

# What the component modules share: the base classes, the registry of the component
# types and the conversion from and to JSON. It imports none of them.

import copy
from abc import ABCMeta, abstractmethod
from collections.abc import Iterable
from typing import Any

import discord

__all__ = [
    "Components",
    "UnknownComponent",
]

# Component type number -> class that is built for it. Filled by ``Components``.
_COMPONENT_TYPES: dict[int, type["Components"]] = {}


class Components(metaclass=ABCMeta):
    """The base class of all components.

    If a subclass defines an integer ``TYPE``, it is used instead of the class of this
    package for received components of this type. The subclass must implement
    ``to_dict``, which returns the complete JSON including nested components, and the
    class method ``from_dict``, which creates an object from the JSON.

    Attributes
    ----------
    id : Optional[int]
        The numeric identifier of the component within the message. If omitted, it is
        assigned by Discord.
    type : discord.ComponentType
        The type of the component.
    """

    # component_from_payload() builds the registered class. Containers use
    # components_to_payload() and from_payload() for their children.

    #: The number of the component type as defined by Discord.
    TYPE: int | None = None

    #: Whether the component is placed in an :class:`ActionRow` automatically when it is
    #: passed without one.
    AUTO_ROW: bool = False

    id: int | None = None

    # The JSON the component was built from, if it was received. Only read.
    _received: dict[str, Any] | None = None

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        component_type = cls.__dict__.get("TYPE")
        if isinstance(component_type, int):
            _COMPONENT_TYPES[component_type] = cls

    def __init__(self, components_type: discord.ComponentType, id: int | None = None):
        self.type = components_type
        self.id = id

    def _with_id(self, data: dict) -> dict:
        if self.id is not None:
            data["id"] = self.id
        return data

    @abstractmethod
    def to_dict(self) -> dict:
        pass

    def to_all_dict(self) -> dict:
        """The complete JSON of the component; what is sent to Discord."""
        # Only ActionRow overrides this, as its to_dict() leaves the children
        # unserialized.
        return self.to_dict()

    @classmethod
    @abstractmethod
    def from_dict(cls, payload: dict) -> "Components":
        pass

    @classmethod
    def from_payload(cls, payload: dict) -> "Components":
        """Build the component, including its children, from its JSON."""
        # component_from_payload() calls this. Only ActionRow overrides it, as its
        # from_dict() leaves the children unparsed.
        return cls.from_dict(payload)

    def __eq__(self, other):
        if not isinstance(other, Components):
            return NotImplemented
        return self.type == other.type


class UnknownComponent(Components):
    """A component of a type that is not supported by this package.

    It represents such components in received messages, including nested components, and
    is sent unchanged. Its placement is not validated.

    Parameters
    ----------
    data : dict
        The complete JSON of the component. The object is copied.

    Attributes
    ----------
    data : dict
        The JSON to send, including nested components.
    type : discord.ComponentType
        The type. ``type.value`` is the number sent by Discord.
    """

    def __init__(self, data: dict[str, Any]):
        super().__init__(
            components_type=discord.enums.try_enum(
                discord.ComponentType, data.get("type")
            ),
            id=data.get("id"),
        )
        self.data: dict[str, Any] = copy.deepcopy(data)

    def __repr__(self) -> str:
        return f"<UnknownComponent data={self.data!r}>"

    @property
    def custom_id(self) -> str | None:
        """The ``custom_id`` of the component, or ``None``."""
        return self.data.get("custom_id")

    def to_dict(self) -> dict:
        return copy.deepcopy(self.data)

    @classmethod
    def from_dict(cls, payload: dict) -> "UnknownComponent":
        return cls(payload)

    def __eq__(self, other):
        if not isinstance(other, UnknownComponent):
            return NotImplemented
        return self.data == other.data


class _ComparesByPayload:
    # Equal when the same JSON would be sent. Read-only fields are not compared.
    def __eq__(self, other):
        if type(other) is type(self):
            return self.to_dict() == other.to_dict()
        # Components.__eq__ only looks at the type and fails for other objects.
        return False if isinstance(other, Components) else NotImplemented


class _Component(_ComparesByPayload, Components):
    """A component that is compared by its payload and checks its ``id``."""

    def __init__(self, id: int | None = None):
        super().__init__(
            components_type=discord.enums.try_enum(discord.ComponentType, self.TYPE)
        )
        self.id: int | None = _check_type("id", id, int, optional=True)

    def _base_payload(self) -> dict[str, Any]:
        return _without_none(type=self.TYPE, id=self.id)


class _ComponentV2(_Component):
    """A component that needs the ``IS_COMPONENTS_V2`` message flag."""

    IS_V2 = True

    def __repr__(self) -> str:
        fields = ", ".join(f"{k}={v!r}" for k, v in self.to_dict().items())
        return f"<{type(self).__name__} {fields}>"


def component_from_payload(data: dict[str, Any]) -> Components:
    """Build one received component from its JSON.

    A type that is not known becomes an :class:`UnknownComponent`. ``data`` is kept to
    tell later whether the component was changed, and must not be modified.
    """
    component_type = _COMPONENT_TYPES.get(data.get("type"), UnknownComponent)
    component = component_type.from_payload(data)
    component._received = data
    return component


def from_payload(payload: Iterable[dict[str, Any]]) -> list[Components]:
    """Build received components from their JSON. See :func:`component_from_payload`."""
    return [component_from_payload(x) for x in payload]


def component_to_payload(component: Components) -> dict[str, Any]:
    """Serialize one component, including its children."""
    if isinstance(component, Components):
        return component.to_all_dict()
    return component.to_dict()


def components_to_payload(components: Iterable[Components]) -> list[dict[str, Any]]:
    """Serialize components as they are. Containers call this for their children."""
    return [component_to_payload(x) for x in components]


def _to_list(values: Any) -> Any:
    # A list stays the same object. Anything else may only be iterable once, but is
    # read more than once.
    return values if values is None or isinstance(values, list) else list(values)


def _check_type(name: str, value: Any, kind: type, optional: bool = False) -> Any:
    if isinstance(value, kind) or (optional and value is None):
        return value
    expected = f"{kind.__name__} or None" if optional else kind.__name__
    raise TypeError(f"{name} must be {expected}, not {type(value).__name__}")


def _check_list(name: str, values: Iterable[Any], kind: type) -> list:
    values = list(values)
    for index, value in enumerate(values):
        _check_type(f"{name}[{index}]", value, kind)
    return values


def _without_none(**fields) -> dict[str, Any]:
    return {key: value for key, value in fields.items() if value is not None}
