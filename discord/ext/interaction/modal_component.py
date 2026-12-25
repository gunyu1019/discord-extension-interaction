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

# The components of modals: https://docs.discord.com/developers/components/reference
# As in layout_component, only arguments of an obviously wrong type are rejected;
# placement and limits are checked when the modal is sent.
# An object also stands for a submitted input, for which Discord only sends the
# type, the id, the custom_id and what the user chose.

from collections.abc import Iterable
from typing import Any

import discord

from .base import (
    Components,
    _check_list,
    _check_type,
    _ComparesByPayload,
    _Component,
    _without_none,
    component_from_payload,
    component_to_payload,
)

__all__ = [
    "Label",
    "TextInput",
    "RadioGroupOption",
    "RadioGroup",
    "CheckboxGroupOption",
    "CheckboxGroup",
    "Checkbox",
    "FileUpload",
    "ColorPicker",
]

# String, user, role, mentionable and channel select menus.
_SELECT_TYPES = frozenset((3, 5, 6, 7, 8))


class _Input(_Component):
    def __init__(self, custom_id: str, id: int | None = None):
        super().__init__(id)
        self.custom_id: str = _check_type("custom_id", custom_id, str)

    def _base_payload(self) -> dict[str, Any]:
        return {**super()._base_payload(), "custom_id": self.custom_id}


class Label(_Component):
    """A title and a description around one input of a modal.

    Every input of a modal is put directly into a label.

    Parameters
    ----------
    component: Components
        A :class:`.TextInput`, a select menu, :class:`.RadioGroup`,
        :class:`.CheckboxGroup`, :class:`.Checkbox`, :class:`.FileUpload` or
        :class:`.ColorPicker`.
    label: str
        The title of the input; max 45 characters. ``None`` for a submitted label.
    description: str | None
        A text below the title; max 100 characters.
    id: int | None
        The identifier of the component.

    Attributes
    ----------
    component: Components | None
        The input. For a submitted label it has what the user chose: ``value`` or
        ``values``, also a select menu has ``values`` (the strings Discord sent).
        An :class:`.UnknownComponent` if the package does not know its type.
    """

    TYPE = 18
    CHILD_ATTRIBUTES = ("component",)

    def __init__(
        self,
        component: Components,
        label: str,
        description: str | None = None,
        id: int | None = None,
    ):
        super().__init__(id)
        self.component: Components | None = _check_type(
            "component", component, Components, optional=True
        )
        self.label: str | None = _check_type("label", label, str, optional=True)
        self.description: str | None = _check_type(
            "description", description, str, optional=True
        )

    def to_dict(self) -> dict:
        data = {
            **self._base_payload(),
            **_without_none(label=self.label, description=self.description),
        }
        if self.component is not None:
            data["component"] = component_to_payload(self.component)
        return data

    @classmethod
    def from_dict(cls, payload: dict) -> "Label":
        data = payload.get("component")
        component = None if data is None else component_from_payload(data)
        if component is not None and data["type"] in _SELECT_TYPES:
            component.values = list(data.get("values", []))
        return cls(
            component,
            payload.get("label"),
            description=payload.get("description"),
            id=payload.get("id"),
        )


class TextInput(Components):
    """Represents a TextInput.

    Notes
    -----
    Text inputs are an interactive component that render on modals.

    Attributes
    ----------
    custom_id: str
        The custom_id of text input. This is not visible to the user; max 100 characters.
    style : Union[:class:`discord.TextStyle`, int]
        The style of the text input.
    label: Optional[str]
        The label of text input. This is visible to the user; max 45 characters.
        Leave it out inside a ``Label``, which has a label of its own.
    placeholder : Optional[str]
        The placeholder of the text input.
    min_length : Optional[int]
        Minimum input length for a text input; min 0, max 4000
    max_length: Optional[int]
        Maximum input length for a text input; min 1, max 4000
    required: Optional[bool]
        Whether this input text is required to be filled (defaults to ``true``)
    value: Optional[str]
        Pre-filled value for this component; max 4000 characters
    """

    TYPE = 4

    def __init__(
        self,
        custom_id: str,
        style: int | discord.TextStyle,
        label: str | None = None,
        min_length: int | None = None,
        max_length: int | None = None,
        required: bool = True,
        value: str | None = None,
        placeholder: str | None = None,
        id: int | None = None,
    ):
        super().__init__(components_type=discord.ComponentType.text_input, id=id)

        self.custom_id = custom_id
        self.style = style
        self.label = label
        self.placeholder = placeholder
        self.min_length = min_length
        self.max_length = max_length
        self.required = required
        self.value = value

    def __eq__(self, other):
        if not isinstance(other, TextInput):
            return NotImplemented
        return self.custom_id == other.custom_id and super().__eq__(other)

    def to_dict(self) -> dict:
        base = {
            "type": 4,
            "custom_id": self.custom_id,
            # A submitted input has no style; discord.TextStyle is not JSON.
            "style": None if self.style is None else int(self.style),
            "required": self.required,
        }
        if self.label is not None:
            base["label"] = self.label
        if self.placeholder is not None:
            base["placeholder"] = self.placeholder
        if self.min_length is not None:
            base["min_length"] = self.min_length
        if self.max_length is not None:
            base["max_length"] = self.max_length
        if self.value is not None:
            base["value"] = self.value

        return self._with_id(base)

    @classmethod
    def from_dict(cls, payload: dict):
        custom_id = payload["custom_id"]
        style = payload.get("style")
        label = payload.get("label")
        placeholder = payload.get("placeholder")
        min_length = payload.get("min_length")
        max_length = payload.get("max_length")
        required = payload.get("required", True)
        value = payload.get("value")
        return cls(
            custom_id=custom_id,
            style=style,
            label=label,
            placeholder=placeholder,
            min_length=min_length,
            max_length=max_length,
            required=required,
            value=value,
            id=payload.get("id"),
        )


class _GroupOption(_ComparesByPayload):
    def __init__(
        self,
        value: str,
        label: str,
        description: str | None = None,
        default: bool = False,
    ):
        self.value: str = _check_type("value", value, str)
        self.label: str = _check_type("label", label, str)
        self.description: str | None = _check_type(
            "description", description, str, optional=True
        )
        self.default: bool = default

    def __repr__(self) -> str:
        return f"<{type(self).__name__} value={self.value!r} label={self.label!r}>"

    def to_dict(self) -> dict:
        data = {"value": self.value, "label": self.label}
        if self.description is not None:
            data["description"] = self.description
        if self.default:
            data["default"] = True
        return data

    @classmethod
    def from_dict(cls, payload: dict):
        return cls(
            payload["value"],
            payload["label"],
            description=payload.get("description"),
            default=payload.get("default", False),
        )


class RadioGroupOption(_GroupOption):
    """One choice of a :class:`RadioGroup`.

    Unlike :class:`.SelectOption`, the value comes first.

    Parameters
    ----------
    value: str
        What is submitted; max 100 characters.
    label: str
        What the user sees; max 100 characters.
    description: str | None
        A further text; max 100 characters.
    default: bool
        Whether the option is selected when the modal opens.
    """


class RadioGroup(_Input):
    """A list of choices of which the user picks one.

    Parameters
    ----------
    custom_id: str
        The ID of the input; max 100 characters.
    options: Iterable[RadioGroupOption]
        2 to 10 choices.
    required: bool
        Whether the user has to pick one.
    id: int | None
        The identifier of the component.

    Attributes
    ----------
    value: str | None
        The submitted value. ``None`` if the user picked nothing, and for a group
        that was not submitted.
    """

    TYPE = 21

    def __init__(
        self,
        custom_id: str,
        options: Iterable[RadioGroupOption],
        required: bool = True,
        id: int | None = None,
    ):
        super().__init__(custom_id, id)
        self.options: list[RadioGroupOption] = _check_list(
            "options", options, RadioGroupOption
        )
        self.required: bool = required
        self.value: str | None = None

    def to_dict(self) -> dict:
        return {
            **self._base_payload(),
            "options": [option.to_dict() for option in self.options],
            "required": self.required,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "RadioGroup":
        group = cls(
            payload["custom_id"],
            [RadioGroupOption.from_dict(x) for x in payload.get("options", [])],
            required=payload.get("required", True),
            id=payload.get("id"),
        )
        group.value = payload.get("value")
        return group


class CheckboxGroupOption(_GroupOption):
    """One choice of a :class:`CheckboxGroup`.

    Unlike :class:`.SelectOption`, the value comes first.

    Parameters
    ----------
    value: str
        What is submitted; max 100 characters.
    label: str
        What the user sees; max 100 characters.
    description: str | None
        A further text; max 100 characters.
    default: bool
        Whether the option is checked when the modal opens.
    """


class CheckboxGroup(_Input):
    """A list of choices of which the user can check several.

    Parameters
    ----------
    custom_id: str
        The ID of the input; max 100 characters.
    options: Iterable[CheckboxGroupOption]
        1 to 10 choices.
    min_values: int | None
        The least number of checked choices; 0 to 10, Discord's default is 1.
        It has to be at least 1 if the input is required.
    max_values: int | None
        The greatest number of checked choices; 1 to 10, Discord's default is the
        number of options.
    required: bool
        Whether the user has to check something.
    id: int | None
        The identifier of the component.

    Attributes
    ----------
    values: list[str]
        The submitted values. Empty if the user checked nothing, and for a group
        that was not submitted.
    """

    TYPE = 22

    def __init__(
        self,
        custom_id: str,
        options: Iterable[CheckboxGroupOption],
        min_values: int | None = None,
        max_values: int | None = None,
        required: bool = True,
        id: int | None = None,
    ):
        super().__init__(custom_id, id)
        self.options: list[CheckboxGroupOption] = _check_list(
            "options", options, CheckboxGroupOption
        )
        self.min_values: int | None = _check_type(
            "min_values", min_values, int, optional=True
        )
        self.max_values: int | None = _check_type(
            "max_values", max_values, int, optional=True
        )
        self.required: bool = required
        self.values: list[str] = []

    def to_dict(self) -> dict:
        return {
            **self._base_payload(),
            "options": [option.to_dict() for option in self.options],
            **_without_none(min_values=self.min_values, max_values=self.max_values),
            "required": self.required,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "CheckboxGroup":
        group = cls(
            payload["custom_id"],
            [CheckboxGroupOption.from_dict(x) for x in payload.get("options", [])],
            min_values=payload.get("min_values"),
            max_values=payload.get("max_values"),
            required=payload.get("required", True),
            id=payload.get("id"),
        )
        group.values = list(payload.get("values", []))
        return group


class Checkbox(_Input):
    """A single checkbox.

    It can not be required; use a :class:`CheckboxGroup` with one option for that.

    Parameters
    ----------
    custom_id: str
        The ID of the input; max 100 characters.
    default: bool
        Whether it is checked when the modal opens.
    id: int | None
        The identifier of the component.

    Attributes
    ----------
    value: bool
        Whether the user submitted it checked. ``False`` for a checkbox that was
        not submitted.
    """

    TYPE = 23

    def __init__(self, custom_id: str, default: bool = False, id: int | None = None):
        super().__init__(custom_id, id)
        self.default: bool = default
        self.value: bool = False

    def to_dict(self) -> dict:
        data = self._base_payload()
        if self.default:
            data["default"] = True
        return data

    @classmethod
    def from_dict(cls, payload: dict) -> "Checkbox":
        checkbox = cls(
            payload["custom_id"],
            default=payload.get("default", False),
            id=payload.get("id"),
        )
        checkbox.value = bool(payload.get("value", False))
        return checkbox


class FileUpload(_Input):
    """An input to upload files with.

    Parameters
    ----------
    custom_id: str
        The ID of the input; max 100 characters.
    min_values: int | None
        The least number of files; 0 to 10, Discord's default is 1. It has to be at
        least 1 if the input is required.
    max_values: int | None
        The greatest number of files; 1 to 10, Discord's default is 1.
    required: bool
        Whether the user has to upload something.
    file_types: Iterable[str] | None
        The accepted files, at most 10 entries: ``"image"``, ``"video"``,
        ``"audio"`` or an extension with its dot such as ``".pdf"``.
    id: int | None
        The identifier of the component.

    Attributes
    ----------
    values: list[str]
        The IDs of the uploaded files, the keys of ``resolved.attachments`` in the
        interaction. Empty if nothing was uploaded, and for an input that was not
        submitted.
    """

    TYPE = 19

    def __init__(
        self,
        custom_id: str,
        min_values: int | None = None,
        max_values: int | None = None,
        required: bool = True,
        file_types: Iterable[str] | None = None,
        id: int | None = None,
    ):
        super().__init__(custom_id, id)
        self.min_values: int | None = _check_type(
            "min_values", min_values, int, optional=True
        )
        self.max_values: int | None = _check_type(
            "max_values", max_values, int, optional=True
        )
        self.required: bool = required
        if isinstance(file_types, str):
            raise TypeError("file_types must be a list of str, not a str")
        self.file_types: list[str] | None = (
            None if file_types is None else _check_list("file_types", file_types, str)
        )
        self.values: list[str] = []

    def to_dict(self) -> dict:
        return {
            **self._base_payload(),
            **_without_none(min_values=self.min_values, max_values=self.max_values),
            "required": self.required,
            **_without_none(file_types=self.file_types),
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "FileUpload":
        upload = cls(
            payload["custom_id"],
            min_values=payload.get("min_values"),
            max_values=payload.get("max_values"),
            required=payload.get("required", True),
            file_types=payload.get("file_types"),
            id=payload.get("id"),
        )
        upload.values = list(payload.get("values", []))
        return upload


class ColorPicker(_Input):
    """An input to pick a color with.

    Parameters
    ----------
    custom_id: str
        The ID of the input; max 100 characters.
    required: bool
        Whether the user has to pick a color.
    default: discord.Color | int | None
        The color picked when the modal opens, ``0x000000`` to ``0xFFFFFF``.
    id: int | None
        The identifier of the component.

    Attributes
    ----------
    default: discord.Color | None
        The color picked when the modal opens.
    value: discord.Color | None
        The submitted color. ``None`` if the user picked none, and for a picker
        that was not submitted. Black is a color with the value 0, not ``None``.
    """

    TYPE = 28

    def __init__(
        self,
        custom_id: str,
        required: bool = True,
        default: discord.Color | int | None = None,
        id: int | None = None,
    ):
        super().__init__(custom_id, id)
        self.required: bool = required
        if default is not None and not isinstance(default, discord.Color):
            default = discord.Color(_check_type("default", default, int))
        self.default: discord.Color | None = default
        self.value: discord.Color | None = None

    def to_dict(self) -> dict:
        data = {**self._base_payload(), "required": self.required}
        if self.default is not None:
            data["default"] = self.default.value
        return data

    @classmethod
    def from_dict(cls, payload: dict) -> "ColorPicker":
        picker = cls(
            payload["custom_id"],
            required=payload.get("required", True),
            default=payload.get("default"),
            id=payload.get("id"),
        )
        value = payload.get("value")
        picker.value = None if value is None else discord.Color(value)
        return picker
