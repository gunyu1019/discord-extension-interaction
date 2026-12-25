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

# Checks the components of a message or modal before anything is sent.
#
# The rules follow sources that Discord publishes. Where they are silent, nothing is
# rejected here: Discord decides. Read on 2026-12-25:
#   [ref] https://docs.discord.com/developers/components/reference
#   [msg] https://docs.discord.com/developers/resources/message
#   [int] https://docs.discord.com/developers/interactions/receiving-and-responding
#
# What                        Limit                                          Source
# --------------------------- ---------------------------------------------- ----------------------
# Components of a message     40 with nested ones (V2)                       [ref] introduction
#                             5 action rows at the top level (not V2)        [ref] legacy behavior
# Components of a modal       1-5 at the top level                           [int] modal
# Modal                       custom_id 1-100, title 45                      [int] modal
# Every component             id a 32 bit integer, unique, 0 is "none"       [ref] anatomy
#                             custom_id 1-100, unique                        [ref] custom ID
# Action row                  5 buttons and overflow menus, or 1 select menu [ref] action row
# Button                      label 80, url 512, fields by style             [ref] button
# Select menu                 placeholder 150, min_values 0-25,              [ref] string select,
#                             max_values 1-25, defaults within both          user select
# Selection                   25 options: label, value, description 100      [ref] string select
# Text input                  placeholder 100, value 4000,                   [ref] text input
#                             min_length 0-4000, max_length 1-4000
# Section                     1-3 text displays and an accessory             [ref] section
# Text display                4000 characters in all of them together        [ref] text display
# Thumbnail, gallery item     description 1024                               [ref] thumbnail, gallery
# Media gallery               1-10 items                                     [ref] media gallery
# File                        only attachment:// URLs                        [ref] file
# Separator                   spacing 1 or 2                                 [ref] separator
# Container                   accent color 0x000000-0xFFFFFF                 [ref] container
# Collapsible                 1-10 items: label and description 1-100,       [ref] collapsible
#                             at least 1 component
# Overflow menu               1-8 groups with 8 items in all, label 1-80     [ref] overflow menu
# Menu action item            label 1-80, description 1-100, url 512,        [ref] menu action item
#                             fields by style
# Label                       label 45, description 100                      [ref] label
# File upload                 min_values 0-10, max_values 10, 10 file_types  [ref] file upload
# Radio group                 2-10 options: value, label, description 100    [ref] radio group
# Checkbox group              1-10 options (as above), min_values 0-10,      [ref] checkbox group
#                             max_values 1-10
# Color picker                default 0x000000-0xFFFFFF                      [ref] color picker
# Inputs of a modal           min_values 0 needs required=False,             [ref] select menus,
#                             disabled is not allowed                        file upload, checkbox group
#
# The label of a text input in an action row (required, 45) is no longer documented; it
# was before labels existed, and the deprecated form still works.
#
# What an error points to: a wrong place, the component in that place; a wrong value or
# number of children, their owner; a limit of the whole message, the first component
# beyond it.

import enum
import re
from collections.abc import Iterable, Mapping
from typing import Any
from urllib.parse import unquote

from .base import Components, component_to_payload
from .errors import (
    ComponentFieldError,
    ComponentLimitError,
    ComponentPlacementError,
    DuplicateComponentError,
    MissingAttachmentError,
)
from .interactive_component import (
    BaseSelection,
    Button,
    ChannelSelection,
    MentionableSelection,
    MenuActionItem,
    OverflowMenu,
    OverflowMenuGroup,
    RoleSelection,
    Selection,
    UserSelection,
)
from .layout_component import (
    ActionRow,
    Collapsible,
    CollapsibleItem,
    Container,
    File,
    MediaGallery,
    MediaGalleryItem,
    Section,
    Separator,
    TextDisplay,
    Thumbnail,
    component_children,
)
from .modal_component import (
    Checkbox,
    CheckboxGroup,
    ColorPicker,
    FileUpload,
    Label,
    RadioGroup,
    TextInput,
)

__all__ = []

_MAX_COMPONENTS = 40
_MAX_LEGACY_ROWS = 5
_MAX_TEXT = 4000
_MAX_CUSTOM_ID = 100
_ATTACHMENT = "attachment://"

_SELECTS = (
    Selection,
    UserSelection,
    RoleSelection,
    MentionableSelection,
    ChannelSelection,
)
_ROW_ITEMS = (Button, OverflowMenu)
_MODAL_INPUTS = (FileUpload, RadioGroup, CheckboxGroup, Checkbox, ColorPicker)
_INPUTS = (TextInput, *_SELECTS, *_MODAL_INPUTS)
_COLLAPSIBLE_CHILDREN = (ActionRow, Section, TextDisplay, MediaGallery, File, Separator)
_CONTAINER_CHILDREN = (*_COLLAPSIBLE_CHILDREN, Collapsible)
_MESSAGE_CHILDREN = (*_CONTAINER_CHILDREN, Container)

# Component types without a class that a message can have with and without the V2 flag.
_LEGACY_TYPES = frozenset(range(1, 9))
_V2_TYPES = frozenset((9, 10, 11, 12, 13, 14, 17, 24, 25, 26))


class Target(enum.Enum):
    """What the components are sent as."""

    message = "message"
    edit = "message edit"
    modal = "modal"


def validate_components(
    components: Iterable[Any],
    target: Target = Target.message,
    *,
    is_v2: bool = False,
    fields: Mapping[str, Any] | None = None,
    attachments: Iterable[str] | None = None,
) -> bool:
    """Check components as the user passed them, before automatic action rows.

    Nothing is changed. Parts of a received message that are still as Discord sent
    them are only checked against the rest of the message, not by themselves.

    Parameters
    ----------
    components: Iterable[Any]
        The components at the top level.
    target: Target
        What they are sent as.
    is_v2: bool
        Whether the message is known to have the ``IS_COMPONENTS_V2`` flag already.
    fields: Mapping[str, Any] | None
        The fields that such a message can not have, by the name of the argument.
        Empty values are allowed; they clear a field.
    attachments: Iterable[str] | None
        The names of the files the message will have, or ``None`` if not known.

    Returns
    -------
    bool
        Whether the message needs the ``IS_COMPONENTS_V2`` flag.

    Raises
    ------
    ComponentError
        Discord would reject the components.
    """
    validation = _Validation(target, attachments)
    validation.check_all(components)
    if target is Target.modal:
        return False

    used = [name for name, value in (fields or {}).items() if not _is_empty(value)]
    needs_flag = is_v2 or validation.v2_component is not None
    if validation.has_new_type and target is Target.message and not used:
        # Every type added since the flag exists needs it. In an edit, the message the
        # component came from has shown whether it does.
        needs_flag = True
    if needs_flag and used:
        path, component = validation.v2_component or (None, None)
        if path is None:
            reason = "the message uses Components V2, which can not be undone"
        else:
            reason = f"{path} is a {_name(component)}, which needs Components V2"
        raise ComponentFieldError(
            f"{used[0]} can not be used, because {reason}. Use a TextDisplay, "
            "Container or MediaGallery instead.",
            path=used[0],
            component=component,
        )
    if target is Target.message and not needs_flag:
        validation.check_legacy_rows()
    return needs_flag


def validate_modal(custom_id: str, title: str, components: Iterable[Any]) -> list:
    """Check a modal and return its components as a list."""
    components = list(components)
    for name, value, minimum, maximum in (
        ("custom_id", custom_id, 1, _MAX_CUSTOM_ID),
        ("title", title, 0, 45),
    ):
        if isinstance(value, str) and not minimum <= len(value) <= maximum:
            raise ComponentLimitError(
                f"The {name} of a modal has {len(value)} characters; "
                f"{_expected(minimum, maximum)}.",
                path=name,
            )
    validate_components(components, Target.modal)
    return components


def _is_empty(value: Any) -> bool:
    # An empty discord.Embed is false, but it is an embed.
    return value is None or (isinstance(value, (str, list, tuple)) and not value)


def _expected(minimum: int, maximum: int | None) -> str:
    if maximum is None:
        return f"at least {minimum} is needed"
    if not minimum:
        return f"the limit is {maximum}"
    return f"{minimum} to {maximum} are allowed"


def _name(value: Any) -> str:
    return type(value).__name__


def _get(value: Any, name: str) -> Any:
    # The options of a Selection may be dicts.
    return value.get(name) if isinstance(value, dict) else getattr(value, name)


def _enum_value(value: Any) -> Any:
    return getattr(value, "value", value)


def _type_number(component: Any) -> Any:
    number = getattr(component, "TYPE", None)
    if not isinstance(number, int):
        number = _enum_value(getattr(component, "type", None))
    return number


def _is_component(value: Any) -> bool:
    if isinstance(value, Components):
        return True
    # What discord.py has parsed can be sent as well.
    return (
        not isinstance(value, type)
        and callable(getattr(value, "to_dict", None))
        and isinstance(_type_number(value), int)
    )


def _is_known(component: Any) -> bool:
    """Whether the rules of this module apply to the component.

    They do not for :class:`.UnknownComponent`, components of discord.py, and classes
    that a user has written for another type.
    """
    return any(
        isinstance(component, kind) and component.TYPE == kind.TYPE for kind in _CHECKS
    )


def _needs_v2(component: Any) -> bool | None:
    """Whether the component needs the V2 flag, ``None`` if its type is not known."""
    if getattr(component, "IS_V2", False):
        return True
    if _is_known(component):
        return False
    number = _type_number(component)
    if number in _V2_TYPES:
        return True
    return False if number in _LEGACY_TYPES else None


def _is_unchanged(component: Any) -> bool:
    """Whether a received component would be sent as Discord sent it."""
    received = getattr(component, "_received", None)
    if received is None:
        return False
    original = type(component).from_payload(received)
    try:
        return component_to_payload(original) == component_to_payload(component)
    except (AttributeError, TypeError, ValueError):
        # It was changed to something that can not be sent; the checks say why.
        return False


def _normalized(filename: str) -> str:
    # Discord changes other characters in a way that is not documented.
    return re.sub(r"[^0-9a-z.\-]", "", unquote(filename).lower())


def _check_length(
    path: str, value: Any, name: str, maximum: int, minimum: int = 0
) -> None:
    text = _get(value, name)
    if isinstance(text, str) and not minimum <= len(text) <= maximum:
        raise ComponentLimitError(
            f"{name} has {len(text)} characters; {_expected(minimum, maximum)}.",
            path=path,
            component=value,
        )


def _check_range(path: str, value: Any, name: str, minimum: int, maximum: int) -> None:
    number = getattr(value, name)
    if isinstance(number, int) and not minimum <= number <= maximum:
        raise ComponentLimitError(
            f"{name} is {number}, but has to be {minimum} to {maximum}.",
            path=path,
            component=value,
        )


def _check_order(path: str, value: Any, lower: str, upper: str) -> None:
    low, high = getattr(value, lower), getattr(value, upper)
    if isinstance(low, int) and isinstance(high, int) and low > high:
        raise ComponentFieldError(
            f"{lower} ({low}) is greater than {upper} ({high}).",
            path=path,
            component=value,
        )


def _check_count(
    path: str, value: Any, name: str, minimum: int, maximum: int | None
) -> None:
    items = getattr(value, name)
    count = 0 if items is None else len(items)
    if count < minimum or (maximum is not None and count > maximum):
        raise ComponentLimitError(
            f"{_name(value)} has {count} {name}; {_expected(minimum, maximum)}.",
            path=path,
            component=value,
        )


def _require(path: str, value: Any, names: Iterable[str], reason: str = "") -> None:
    for name in names:
        if _get(value, name) is None:
            raise ComponentFieldError(
                f"{_name(value)} needs a {name}{reason}.", path=path, component=value
            )


def _forbid(path: str, value: Any, names: Iterable[str], reason: str) -> None:
    for name in names:
        # Empty strings are taken as "not set", as some code passes them for that.
        if getattr(value, name) not in (None, ""):
            raise ComponentFieldError(
                f"{_name(value)} can not have a {name}{reason}.",
                path=path,
                component=value,
            )


def _check_choice(path: str, value: Any, name: str, allowed: range) -> None:
    number = _enum_value(getattr(value, name))
    if number not in allowed:
        raise ComponentFieldError(
            f"{name} has to be {allowed[0]} to {allowed[-1]}, not {number!r}.",
            path=path,
            component=value,
        )


# Fields of each class. The children, and what concerns the whole message, are checked
# by _Validation.


def _check_nothing(path: str, component: Any, modal: bool) -> None:
    pass


def _check_action_row(path: str, row: ActionRow, modal: bool) -> None:
    if row.components is None:
        raise ComponentLimitError(
            "ActionRow has no components.", path=path, component=row
        )
    selects = [x for x in row.components if isinstance(x, _SELECTS)]
    if len(selects) > 1:
        raise ComponentLimitError(
            f"ActionRow has {len(selects)} select menus; the limit is 1.",
            path=path,
            component=row,
        )
    _check_count(path, row, "components", 0, 5)


def _check_button(path: str, button: Button, modal: bool) -> None:
    _check_choice(path, button, "style", range(1, 7))
    style = _enum_value(button.style)
    if style == 5:
        needed, forbidden = "url", ("custom_id", "sku_id")
        reason = " with the link style"
    elif style == 6:
        needed, forbidden = "sku_id", ("custom_id", "label", "url", "emoji")
        reason = " with the premium style"
    else:
        needed, forbidden = "custom_id", ("url", "sku_id")
        reason = " unless it has the link or premium style"
    _forbid(path, button, forbidden, reason)
    _require(path, button, (needed,), reason)
    _check_length(path, button, "label", 80)
    _check_length(path, button, "url", 512)


def _check_choices(path: str, component: Any, modal: bool, maximum: int) -> None:
    """``min_values`` and ``max_values`` of an input or select menu."""
    _check_range(path, component, "min_values", 0, maximum)
    _check_order(path, component, "min_values", "max_values")
    if modal and component.min_values == 0 and component.required in (None, True):
        raise ComponentFieldError(
            "min_values can only be 0 with required=False.",
            path=path,
            component=component,
        )


def _check_options(path: str, component: Any, minimum: int, maximum: int) -> None:
    _check_count(path, component, "options", minimum, maximum)
    for index, option in enumerate(component.options):
        option_path = f"{path}.options[{index}]"
        if not isinstance(option, dict) and not hasattr(option, "label"):
            raise ComponentFieldError(
                f"{option!r} is not an option.", path=option_path, component=option
            )
        _require(option_path, option, ("label", "value"))
        for name in ("label", "value", "description"):
            _check_length(option_path, option, name, 100)


def _check_select(path: str, menu: BaseSelection, modal: bool) -> None:
    _require(path, menu, ("custom_id",))
    if modal and menu.disabled:
        raise ComponentFieldError(
            "disabled can not be used in a modal.", path=path, component=menu
        )
    _check_length(path, menu, "placeholder", 150)
    _check_range(path, menu, "max_values", 1, 25)
    _check_choices(path, menu, modal, 25)
    if isinstance(menu, Selection):
        _check_options(path, menu, 0, 25)
        return
    try:
        menu._check_default_count()
    except ValueError as error:
        raise ComponentFieldError(str(error), path=path, component=menu) from None


def _check_text_input(path: str, text: TextInput, modal: bool) -> None:
    _require(path, text, ("custom_id",))
    _check_choice(path, text, "style", range(1, 3))
    _check_length(path, text, "label", 45)
    _check_length(path, text, "placeholder", 100)
    _check_length(path, text, "value", 4000)
    _check_range(path, text, "min_length", 0, 4000)
    _check_range(path, text, "max_length", 1, 4000)
    _check_order(path, text, "min_length", "max_length")


def _check_section(path: str, section: Section, modal: bool) -> None:
    _check_count(path, section, "components", 1, 3)
    if section.accessory is None:
        raise ComponentFieldError(
            "Section needs an accessory. Use a TextDisplay for text alone.",
            path=path,
            component=section,
        )


def _check_thumbnail(path: str, thumbnail: Thumbnail, modal: bool) -> None:
    _check_length(path, thumbnail, "description", 1024)
    _check_choice(path, thumbnail, "size", range(5))


def _check_media_gallery(path: str, gallery: MediaGallery, modal: bool) -> None:
    _check_count(path, gallery, "items", 1, 10)


def _check_media_gallery_item(path: str, item: MediaGalleryItem, modal: bool) -> None:
    _check_length(path, item, "description", 1024)


def _check_file(path: str, file: File, modal: bool) -> None:
    if not file._sent_url.startswith(_ATTACHMENT):
        raise ComponentFieldError(
            "File only shows files sent with the message, as "
            f"'{_ATTACHMENT}<filename>', not {file.file.url!r}.",
            path=path,
            component=file,
        )


def _check_separator(path: str, separator: Separator, modal: bool) -> None:
    _check_choice(path, separator, "spacing", range(1, 3))


def _check_color(path: str, value: Any, name: str) -> None:
    color = getattr(value, name)
    if color is not None and not 0 <= color.value <= 0xFFFFFF:
        raise ComponentFieldError(
            f"{name} has to be 0x000000 to 0xFFFFFF, not {color.value:#x}.",
            path=path,
            component=value,
        )


def _check_container(path: str, container: Container, modal: bool) -> None:
    _check_color(path, container, "accent_color")


def _check_collapsible(path: str, collapsible: Collapsible, modal: bool) -> None:
    _check_count(path, collapsible, "items", 1, 10)


def _check_collapsible_item(path: str, item: CollapsibleItem, modal: bool) -> None:
    _require(path, item, ("label",))
    _check_length(path, item, "label", 100, minimum=1)
    _check_length(path, item, "description", 100, minimum=1)
    _check_count(path, item, "components", 1, None)


def _check_overflow_menu(path: str, menu: OverflowMenu, modal: bool) -> None:
    _check_count(path, menu, "groups", 1, 8)
    count = sum(len(getattr(group, "components", ())) for group in menu.groups)
    if count > 8:
        raise ComponentLimitError(
            f"OverflowMenu has {count} items in all of its groups; the limit is 8.",
            path=path,
            component=menu,
        )


def _check_overflow_menu_group(
    path: str, group: OverflowMenuGroup, modal: bool
) -> None:
    _check_length(path, group, "label", 80, minimum=1)
    _check_count(path, group, "components", 1, 8)


def _check_menu_action_item(path: str, item: MenuActionItem, modal: bool) -> None:
    _check_choice(path, item, "style", range(1, 4))
    if _enum_value(item.style) == 3:
        _forbid(path, item, ("custom_id",), " with the link style")
        _require(path, item, ("url",), " with the link style")
    else:
        _forbid(path, item, ("url",), " unless it has the link style")
        _require(path, item, ("custom_id",), " unless it has the link style")
    _require(path, item, ("label",))
    _check_length(path, item, "label", 80, minimum=1)
    _check_length(path, item, "description", 100, minimum=1)
    _check_length(path, item, "url", 512)


def _check_label(path: str, label: Label, modal: bool) -> None:
    _require(path, label, ("label", "component"))
    _check_length(path, label, "label", 45)
    _check_length(path, label, "description", 100)


def _check_file_upload(path: str, upload: FileUpload, modal: bool) -> None:
    _check_range(path, upload, "max_values", 0, 10)
    _check_choices(path, upload, modal, 10)
    if upload.file_types is None:
        return
    _check_count(path, upload, "file_types", 0, 10)
    for file_type in upload.file_types:
        if file_type not in ("image", "video", "audio") and file_type[:1] != ".":
            raise ComponentFieldError(
                "file_types takes 'image', 'video', 'audio' or an extension with its "
                f"dot such as '.pdf', not {file_type!r}.",
                path=path,
                component=upload,
            )


def _check_radio_group(path: str, group: RadioGroup, modal: bool) -> None:
    _check_options(path, group, 2, 10)


def _check_checkbox_group(path: str, group: CheckboxGroup, modal: bool) -> None:
    _check_options(path, group, 1, 10)
    _check_range(path, group, "max_values", 1, 10)
    _check_choices(path, group, modal, 10)


def _check_color_picker(path: str, picker: ColorPicker, modal: bool) -> None:
    _check_color(path, picker, "default")


# The components this module knows, and how their own fields are checked.
_CHECKS = {
    ActionRow: _check_action_row,
    Button: _check_button,
    **{kind: _check_select for kind in _SELECTS},
    TextInput: _check_text_input,
    Section: _check_section,
    TextDisplay: _check_nothing,
    Thumbnail: _check_thumbnail,
    MediaGallery: _check_media_gallery,
    File: _check_file,
    Separator: _check_separator,
    Container: _check_container,
    Collapsible: _check_collapsible,
    OverflowMenu: _check_overflow_menu,
    MenuActionItem: _check_menu_action_item,
    Label: _check_label,
    FileUpload: _check_file_upload,
    RadioGroup: _check_radio_group,
    CheckboxGroup: _check_checkbox_group,
    Checkbox: _check_nothing,
    ColorPicker: _check_color_picker,
}
# Parts of components, which are not components and are not counted.
_PART_CHECKS = {
    MediaGalleryItem: _check_media_gallery_item,
    CollapsibleItem: _check_collapsible_item,
    OverflowMenuGroup: _check_overflow_menu_group,
}
_PARTS = {
    MediaGallery: MediaGalleryItem,
    Collapsible: CollapsibleItem,
    OverflowMenu: OverflowMenuGroup,
}
_MEDIA = {Thumbnail: "media", MediaGalleryItem: "media", File: "file"}


def _check_fields(path: str, value: Any, modal: bool, checks: Mapping) -> None:
    for kind, check in checks.items():
        if isinstance(value, kind):
            check(path, value, modal)
            return


def _allowed_children(parent: Any, relative_path: str, modal: bool) -> tuple:
    if isinstance(parent, ActionRow):
        return (TextInput,) if modal else (*_ROW_ITEMS, *_SELECTS)
    if isinstance(parent, Section):
        if relative_path == "accessory":
            return (Button, Thumbnail, OverflowMenu)
        return (TextDisplay,)
    if isinstance(parent, Container):
        return _CONTAINER_CHILDREN
    if isinstance(parent, CollapsibleItem):
        return _COLLAPSIBLE_CHILDREN
    if isinstance(parent, OverflowMenuGroup):
        return (MenuActionItem,)
    return _INPUTS  # Label


def _placement_hint(component: Any, allowed: tuple, modal: bool) -> str:
    if modal:
        if isinstance(component, _INPUTS) and Label in allowed:
            return " Put it into a Label."
        if isinstance(component, _INPUTS):
            return " Only a TextInput can be in an ActionRow; use a Label instead."
        return ""
    if isinstance(component, (TextInput, Label, *_MODAL_INPUTS)):
        return " It is only for modals."
    if isinstance(component, (*_ROW_ITEMS, *_SELECTS)) and ActionRow in allowed:
        return " It needs an ActionRow around it."
    return ""


class _Validation:
    """One pass over the components of a message or modal."""

    def __init__(self, target: Target, attachments: Iterable[str] | None):
        self.modal = target is Target.modal
        self.attachments = None if attachments is None else list(attachments)
        self.top_level: list[Any] = []
        self.has_loose = False
        self.count = 0
        self.text_length = 0
        self.first_excess: tuple[str, Any] | None = None
        self.first_text_excess: tuple[str, Any] | None = None
        self.custom_ids: dict[Any, str] = {}
        self.ids: dict[int, str] = {}
        # The first component that needs the V2 flag, with its path.
        self.v2_component: tuple[str, Any] | None = None
        # Whether there is a component of a type nothing is known about.
        self.has_new_type = False

    def check_all(self, components: Iterable[Any]) -> None:
        self.top_level = list(components)
        for index, component in enumerate(self.top_level):
            path = f"components[{index}]"
            allowed = _MESSAGE_CHILDREN
            if self.modal:
                allowed = (Label, TextDisplay, ActionRow)
            elif getattr(component, "AUTO_ROW", False):
                # It is sent in a row of its own, which counts as well.
                self.has_loose = True
                self._add_to_count(path, component)
                allowed = (*_ROW_ITEMS, *_SELECTS)
            self._check_placement(path, component, allowed, None)
            self._visit(path, component, trusted=False)

        if self.modal:
            self._check_modal_count()
        elif self.first_excess is not None:
            path, component = self.first_excess
            raise ComponentLimitError(
                f"There are {self.count} components, nested ones included; the limit "
                f"is {_MAX_COMPONENTS}.{self._loose_hint()}",
                path=path,
                component=component,
            )
        if self.first_text_excess is not None:
            path, component = self.first_text_excess
            raise ComponentLimitError(
                f"All TextDisplays have {self.text_length} characters together; the "
                f"limit is {_MAX_TEXT}.",
                path=path,
                component=component,
            )

    def _loose_hint(self) -> str:
        if not self.has_loose:
            return ""
        return (
            " Every button, overflow menu and select menu without an ActionRow gets a "
            "row of its own. Put buttons that belong together into one ActionRow."
        )

    def _check_modal_count(self) -> None:
        count = len(self.top_level)
        if 1 <= count <= 5:
            return
        raise ComponentLimitError(
            f"The modal has {count} components; 1 to 5 are allowed.",
            path="components[5]" if count else "components",
            component=self.top_level[5] if count else None,
        )

    def check_legacy_rows(self) -> None:
        count = len(self.top_level)
        if count > _MAX_LEGACY_ROWS:
            raise ComponentLimitError(
                f"The message has {count} action rows; the limit is "
                f"{_MAX_LEGACY_ROWS} without Components V2.{self._loose_hint()}",
                path=f"components[{_MAX_LEGACY_ROWS}]",
                component=self.top_level[_MAX_LEGACY_ROWS],
            )

    def _check_placement(
        self, path: str, component: Any, allowed: tuple, parent: Any
    ) -> None:
        if not _is_component(component):
            raise ComponentPlacementError(
                f"{component!r} is not a component of this package.",
                path=path,
                component=component,
            )
        if not _is_known(component) or isinstance(component, allowed):
            return
        if parent is not None:
            place = f"in {_name(parent)}"
        else:
            place = "at the top level of a " + ("modal" if self.modal else "message")
        raise ComponentPlacementError(
            f"{_name(component)} is not allowed {place}."
            + _placement_hint(component, allowed, self.modal),
            path=path,
            component=component,
        )

    def _visit(self, path: str, component: Any, trusted: bool) -> None:
        """Check one component and everything in it.

        ``trusted`` components are as Discord sent them, so only what depends on the
        rest of the message is checked.
        """
        self._add_to_count(path, component)
        if not trusted and not self.modal:
            trusted = _is_known(component) and _is_unchanged(component)
        self._check_ids(path, component, trusted)
        needs_v2 = _needs_v2(component)
        if needs_v2 is None:
            self.has_new_type = True
        elif needs_v2 and self.v2_component is None:
            self.v2_component = (path, component)

        if not _is_known(component):
            return
        if isinstance(component, TextDisplay):
            self.text_length += len(component.content)
            if self.text_length > _MAX_TEXT and self.first_text_excess is None:
                self.first_text_excess = (path, component)
        if not trusted:
            self._check_row_mix(path, component)
            _check_fields(path, component, self.modal, _CHECKS)
        self._check_media(path, component)
        self._visit_children(path, component, trusted)

    def _visit_children(self, path: str, parent: Any, trusted: bool) -> None:
        part = next((v for k, v in _PARTS.items() if isinstance(parent, k)), None)
        for relative_path, child in component_children(parent):
            child_path = f"{path}.{relative_path}"
            if part is not None:
                if not isinstance(child, part):
                    raise ComponentPlacementError(
                        f"{_name(parent)} only has {part.__name__}s, not "
                        f"{_name(child)}.",
                        path=child_path,
                        component=child,
                    )
                if not trusted:
                    _check_fields(child_path, child, self.modal, _PART_CHECKS)
                self._check_media(child_path, child)
                self._visit_children(child_path, child, trusted)
                continue
            if not trusted:
                allowed = _allowed_children(parent, relative_path, self.modal)
                self._check_placement(child_path, child, allowed, parent)
                if isinstance(parent, ActionRow) and isinstance(child, TextInput):
                    _require(child_path, child, ("label",), " without a Label")
            self._visit(child_path, child, trusted)

    def _check_row_mix(self, path: str, row: Any) -> None:
        # Before the number of children: two buttons and a menu are not "too many".
        if self.modal or not isinstance(row, ActionRow) or not row.components:
            return
        first = None
        for index, child in enumerate(row.components):
            for kind in (_ROW_ITEMS, _SELECTS):
                if not isinstance(child, kind):
                    continue
                first = first or kind
                if kind is not first:
                    raise ComponentPlacementError(
                        "An ActionRow has either buttons and overflow menus or one "
                        "select menu, not both.",
                        path=f"{path}.components[{index}]",
                        component=child,
                    )

    def _add_to_count(self, path: str, component: Any) -> None:
        self.count += 1
        if self.count > _MAX_COMPONENTS and self.first_excess is None:
            self.first_excess = (path, component)

    def _check_ids(self, path: str, component: Any, trusted: bool) -> None:
        check_values = _is_known(component) and not trusted
        number = getattr(component, "id", None)
        if number is not None and check_values:
            if (
                not isinstance(number, int)
                or isinstance(number, bool)
                or not -(2**31) <= number < 2**31
            ):
                raise ComponentFieldError(
                    f"id has to be a 32 bit integer, not {number!r}.",
                    path=path,
                    component=component,
                )
        if number:  # 0 is treated as "no id".
            self._check_unique("id", number, self.ids, path, component)

        custom_id = getattr(component, "custom_id", None)
        if custom_id is not None:
            if check_values:
                _check_length(path, component, "custom_id", _MAX_CUSTOM_ID, minimum=1)
            self._check_unique("custom_id", custom_id, self.custom_ids, path, component)

    @staticmethod
    def _check_unique(
        name: str, value: Any, seen: dict[Any, str], path: str, component: Any
    ) -> None:
        if seen.setdefault(value, path) != path:
            raise DuplicateComponentError(
                f"The {name} {value!r} is already used by {seen[value]}.",
                path=path,
                component=component,
            )

    def _check_media(self, path: str, value: Any) -> None:
        if self.attachments is None:
            return
        for kind, attribute in _MEDIA.items():
            if isinstance(value, kind):
                break
        else:
            return
        # A received file is sent under another URL than it has.
        url = getattr(value, "_sent_url", None) or getattr(value, attribute).url
        if not url.startswith(_ATTACHMENT):
            return

        filename = _normalized(url.removeprefix(_ATTACHMENT))
        names = {_normalized(x): x for x in self.attachments}
        if filename in names:
            return
        spoiler = names.get(_normalized(f"SPOILER_{filename}"))
        if spoiler is not None:
            hint = f"The file is a spoiler, use '{_ATTACHMENT}{spoiler}'."
        elif self.attachments:
            hint = "The files are " + ", ".join(map(repr, self.attachments)) + "."
        else:
            hint = "The message has no files."
        raise MissingAttachmentError(
            f"There is no file for {url!r}. {hint}", path=path, component=value
        )
