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

# Layout and media components, following
# https://docs.discord.com/developers/components/reference
# Except for ActionRow they belong to Components V2. Those only reject arguments of an
# obviously wrong type; placement, limits and field rules are checked when the
# components are sent.
# CollapsibleItem and MediaGalleryItem are parts of a component, not components: they do
# not derive from Components.

from collections.abc import Iterable, Iterator
from typing import Any
from urllib.parse import unquote, urlsplit

import discord

from .base import (
    Components,
    _check_list,
    _check_type,
    _ComparesByPayload,
    _ComponentV2,
    _to_list,
    _without_none,
    component_from_payload,
    component_to_payload,
    components_to_payload,
    from_payload,
)
from .enums import ThumbnailSize
from .utils import get_enum

__all__ = [
    "component_children",
    "walk_components",
    "UnfurledMediaItem",
    "ActionRow",
    "TextDisplay",
    "Thumbnail",
    "Section",
    "MediaGalleryItem",
    "MediaGallery",
    "File",
    "Separator",
    "Container",
    "CollapsibleItem",
    "Collapsible",
]


def component_children(parent: Any) -> Iterator[tuple[str, Any]]:
    """Iterate over the direct children of a component.

    This includes the ``accessory`` of a section and the parts that are not
    components themselves: collapsible items, overflow menu groups and media
    gallery items. Objects without children yield nothing.

    Parameters
    ----------
    parent: Any
        A component, or a part of one.

    Yields
    ------
    tuple[str, Any]
        Where the child is, relative to ``parent`` (``components[0]``,
        ``accessory``), and the child.
    """
    if isinstance(parent, ActionRow):
        attributes = ("components",)
    else:
        attributes = getattr(type(parent), "CHILD_ATTRIBUTES", ())

    for attribute in attributes:
        value = getattr(parent, attribute)
        if isinstance(value, (list, tuple)):
            for index, child in enumerate(value):
                yield f"{attribute}[{index}]", child
        elif value is not None:
            yield attribute, value


def walk_components(
    components: Iterable[Any], path: str = "components"
) -> Iterator[tuple[str, Any]]:
    """Iterate over components and everything nested in them, depth first.

    A parent is yielded before its children. See :func:`component_children` for
    what counts as a child.

    Parameters
    ----------
    components: Iterable[Any]
        The components, for example those of a message.
    path: str
        The name of the list, used as the start of every path.

    Yields
    ------
    tuple[str, Any]
        The full path, such as ``components[0].items[1].components[0]``, and the
        object found there.
    """
    for index, component in enumerate(components):
        yield from _walk(f"{path}[{index}]", component)


def _walk(path: str, value: Any) -> Iterator[tuple[str, Any]]:
    yield path, value
    for relative_path, child in component_children(value):
        yield from _walk(f"{path}.{relative_path}", child)


class UnfurledMediaItem(_ComparesByPayload):
    """Media used by a component, referred to by its URL.

    Only ``url`` can be set and is sent. The other attributes are filled in by
    Discord and are ``None`` for an item that was not received.

    Parameters
    ----------
    url: str
        A URL, or ``attachment://<filename>`` for a file sent with the message.

    Attributes
    ----------
    proxy_url: str | None
        The proxied URL of the media.
    height: int | None
        The height, for images and videos.
    width: int | None
        The width, for images and videos.
    placeholder: str | None
        The thumbhash placeholder, for images and videos.
    placeholder_version: int | None
        The version of the placeholder.
    content_type: str | None
        The media type of the content.
    flags: int | None
        The media flags; ``1 << 0`` marks an animated image.
    content_scan_metadata: dict | None
        The result of Discord's content scanning, as received.
    attachment_id: int | None
        The ID of the attachment, if the media was uploaded as one.
    """

    def __init__(self, url: str):
        self.url: str = _check_type("url", url, str)
        self.proxy_url: str | None = None
        self.height: int | None = None
        self.width: int | None = None
        self.placeholder: str | None = None
        self.placeholder_version: int | None = None
        self.content_type: str | None = None
        self.flags: int | None = None
        self.content_scan_metadata: dict | None = None
        self.attachment_id: int | None = None

    def __repr__(self) -> str:
        return f"<UnfurledMediaItem url={self.url!r}>"

    def to_dict(self) -> dict:
        return {"url": self.url}

    @classmethod
    def from_dict(cls, payload: dict) -> "UnfurledMediaItem":
        item = cls(payload["url"])
        item.proxy_url = payload.get("proxy_url")
        item.height = payload.get("height")
        item.width = payload.get("width")
        item.placeholder = payload.get("placeholder")
        item.placeholder_version = payload.get("placeholder_version")
        item.content_type = payload.get("content_type")
        item.flags = payload.get("flags")
        item.content_scan_metadata = payload.get("content_scan_metadata")
        attachment_id = payload.get("attachment_id")
        item.attachment_id = None if attachment_id is None else int(attachment_id)
        return item


class _MediaAttribute:
    # Turns a URL into an UnfurledMediaItem, on assignment too.
    def __set_name__(self, owner: type, name: str):
        self.name = name
        self.private_name = "_" + name

    def __get__(self, instance: Any, owner: type = None):
        if instance is None:
            return self
        return getattr(instance, self.private_name)

    def __set__(self, instance: Any, value: str | UnfurledMediaItem):
        if isinstance(value, str):
            value = UnfurledMediaItem(value)
        if not isinstance(value, UnfurledMediaItem):
            raise TypeError(
                f"{self.name} must be a URL or an UnfurledMediaItem, not "
                f"{type(value).__name__}. A file sent with the message is referred "
                "to as 'attachment://<filename>'."
            )
        setattr(instance, self.private_name, value)


class ActionRow(Components):
    """A row of buttons, or of one select menu.

    Buttons that belong side by side have to be in the same row. A button or select menu
    outside of a row gets a row of its own when a message is sent.

    Attributes
    ----------
    components : list[Components]
        Up to five :class:`Button` and :class:`OverflowMenu`, or one select menu.
    """

    TYPE = 1

    def __init__(self, components: list[Components] = None, id: int | None = None):
        super().__init__(components_type=discord.ComponentType.action_row, id=id)

        self.components: list = _to_list(components)

    def to_dict(self) -> dict:
        return self._with_id({"type": 1, "components": self.components})

    def to_all_dict(self) -> dict:
        return self._with_id(
            {"type": 1, "components": components_to_payload(self.components)}
        )

    @classmethod
    def from_dict(cls, payload: dict):
        components = payload.get("components")
        return cls(components=components, id=payload.get("id"))

    @classmethod
    def from_payload(cls, payload: dict):
        components = from_payload(payload.get("components"))
        return cls(components=components, id=payload.get("id"))

    def __eq__(self, other):
        if not isinstance(other, ActionRow):
            return NotImplemented
        return self.components == other.components and super().__eq__(other)


class TextDisplay(_ComponentV2):
    """Markdown text.

    Parameters
    ----------
    content: str
        The text. All text displays of a message share 4000 characters.
    id: int | None
        The identifier of the component.
    """

    TYPE = 10

    def __init__(self, content: str, id: int | None = None):
        super().__init__(id)
        self.content: str = _check_type("content", content, str)

    def to_dict(self) -> dict:
        return {**self._base_payload(), "content": self.content}

    @classmethod
    def from_dict(cls, payload: dict) -> "TextDisplay":
        return cls(payload["content"], id=payload.get("id"))


class Thumbnail(_ComponentV2):
    """A small image, used as the accessory of a :class:`Section`.

    Parameters
    ----------
    media: str | UnfurledMediaItem
        The image.
    description: str | None
        Alternative text; max 1024 characters.
    spoiler: bool
        Whether the image is blurred out.
    size: ThumbnailSize | int
        The display size.
    id: int | None
        The identifier of the component.
    """

    TYPE = 11
    media = _MediaAttribute()

    def __init__(
        self,
        media: str | UnfurledMediaItem,
        description: str | None = None,
        spoiler: bool = False,
        size: ThumbnailSize | int = ThumbnailSize.large_responsive,
        id: int | None = None,
    ):
        super().__init__(id)
        self.media = media
        self.description = _check_type("description", description, str, optional=True)
        self.spoiler = spoiler
        self.size = get_enum(ThumbnailSize, _check_type("size", size, int))

    def to_dict(self) -> dict:
        return {
            **self._base_payload(),
            "media": self.media.to_dict(),
            **_without_none(description=self.description),
            "spoiler": self.spoiler,
            "size": int(self.size),
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "Thumbnail":
        return cls(
            UnfurledMediaItem.from_dict(payload["media"]),
            description=payload.get("description"),
            spoiler=payload.get("spoiler", False),
            size=payload.get("size", ThumbnailSize.large_responsive),
            id=payload.get("id"),
        )


class Section(_ComponentV2):
    """Text with a component next to it.

    Parameters
    ----------
    components: list[TextDisplay]
        One to three text displays.
    accessory: Button | Thumbnail | OverflowMenu
        The component on the right side.
    id: int | None
        The identifier of the component.
    """

    TYPE = 9
    CHILD_ATTRIBUTES = ("components", "accessory")

    def __init__(
        self,
        components: list[Components],
        accessory: Components,
        id: int | None = None,
    ):
        super().__init__(id)
        self.components = _check_list("components", components, Components)
        # None if discord.py parsed the message and did not know the accessory's type.
        self.accessory = _check_type("accessory", accessory, Components, optional=True)

    def to_dict(self) -> dict:
        payload = {
            **self._base_payload(),
            "components": components_to_payload(self.components),
        }
        if self.accessory is not None:
            payload["accessory"] = component_to_payload(self.accessory)
        return payload

    @classmethod
    def from_dict(cls, payload: dict) -> "Section":
        accessory = payload.get("accessory")
        if accessory is not None:
            accessory = component_from_payload(accessory)
        return cls(
            from_payload(payload.get("components", [])),
            accessory,
            id=payload.get("id"),
        )


class MediaGalleryItem(_ComparesByPayload):
    """One image or video of a :class:`MediaGallery`.

    Parameters
    ----------
    media: str | UnfurledMediaItem
        The image or video.
    description: str | None
        Alternative text; max 1024 characters.
    spoiler: bool
        Whether the media is blurred out.
    """

    media = _MediaAttribute()

    def __init__(
        self,
        media: str | UnfurledMediaItem,
        description: str | None = None,
        spoiler: bool = False,
    ):
        self.media = media
        self.description = _check_type("description", description, str, optional=True)
        self.spoiler = spoiler

    def __repr__(self) -> str:
        return f"<MediaGalleryItem media={self.media!r}>"

    def to_dict(self) -> dict:
        return {
            "media": self.media.to_dict(),
            **_without_none(description=self.description),
            "spoiler": self.spoiler,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "MediaGalleryItem":
        return cls(
            UnfurledMediaItem.from_dict(payload["media"]),
            description=payload.get("description"),
            spoiler=payload.get("spoiler", False),
        )


class MediaGallery(_ComponentV2):
    """A gallery of images and videos.

    Parameters
    ----------
    items: list[MediaGalleryItem]
        One to ten items.
    id: int | None
        The identifier of the component.
    """

    TYPE = 12
    CHILD_ATTRIBUTES = ("items",)

    def __init__(self, items: list[MediaGalleryItem], id: int | None = None):
        super().__init__(id)
        self.items = _check_list("items", items, MediaGalleryItem)

    def to_dict(self) -> dict:
        return {
            **self._base_payload(),
            "items": [item.to_dict() for item in self.items],
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "MediaGallery":
        return cls(
            [MediaGalleryItem.from_dict(x) for x in payload.get("items", [])],
            id=payload.get("id"),
        )


class File(_ComponentV2):
    """A card for a file sent with the message.

    Parameters
    ----------
    file: str | UnfurledMediaItem
        ``attachment://<filename>``. Discord accepts no other URL when sending. The
        file of a received component keeps its real URL here and is sent back as
        ``attachment://<filename>``, for which the message still needs the file.
    spoiler: bool
        Whether the file is blurred out.
    id: int | None
        The identifier of the component.
    """

    TYPE = 13
    file = _MediaAttribute()

    def __init__(
        self,
        file: str | UnfurledMediaItem,
        spoiler: bool = False,
        id: int | None = None,
    ):
        super().__init__(id)
        self.file = file
        self.spoiler = spoiler
        self._name: str | None = None
        self._size: int | None = None

    @property
    def name(self) -> str | None:
        """The name of the file; only known for a received component."""
        return self._name

    @property
    def size(self) -> int | None:
        """The size of the file in bytes; only known for a received component."""
        return self._size

    @property
    def _sent_url(self) -> str:
        url = self.file.url
        is_received = self._received is not None or self.file.attachment_id is not None
        if not is_received or url.startswith("attachment://"):
            return url
        filename = unquote(urlsplit(url).path).rpartition("/")[2]
        return f"attachment://{filename or self._name}"

    def to_dict(self) -> dict:
        return {
            **self._base_payload(),
            "file": {"url": self._sent_url},
            "spoiler": self.spoiler,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "File":
        component = cls(
            UnfurledMediaItem.from_dict(payload["file"]),
            spoiler=payload.get("spoiler", False),
            id=payload.get("id"),
        )
        component._name = payload.get("name")
        component._size = payload.get("size")
        return component


class Separator(_ComponentV2):
    """Vertical space between components, optionally with a line.

    Parameters
    ----------
    divider: bool
        Whether a line is drawn.
    spacing: discord.SeparatorSpacing | int
        ``1`` for small and ``2`` for large space.
    id: int | None
        The identifier of the component.
    """

    TYPE = 14

    def __init__(
        self,
        divider: bool = True,
        spacing: discord.SeparatorSpacing | int = 1,
        id: int | None = None,
    ):
        super().__init__(id)
        if isinstance(spacing, discord.SeparatorSpacing):
            spacing = spacing.value
        self.divider = divider
        self.spacing: int = _check_type("spacing", spacing, int)

    def to_dict(self) -> dict:
        return {
            **self._base_payload(),
            "divider": self.divider,
            "spacing": self.spacing,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "Separator":
        return cls(
            divider=payload.get("divider", True),
            spacing=payload.get("spacing", 1),
            id=payload.get("id"),
        )


class Container(_ComponentV2):
    """A box around components, with an optional accent color.

    Parameters
    ----------
    components: list[Components]
        The components in the box.
    accent_color: discord.Colour | int | None
        The color of the accent bar. ``accent_colour`` is accepted as well.
    spoiler: bool
        Whether the box is blurred out.
    id: int | None
        The identifier of the component.
    """

    TYPE = 17
    CHILD_ATTRIBUTES = ("components",)

    def __init__(
        self,
        components: list[Components],
        accent_color: discord.Color | int | None = None,
        spoiler: bool = False,
        id: int | None = None,
        *,
        accent_colour: discord.Color | int | None = None,
    ):
        super().__init__(id)
        if accent_color is not None and accent_colour is not None:
            raise TypeError("Cannot mix accent_color and accent_colour.")
        self.components = _check_list("components", components, Components)
        self.accent_color = accent_color if accent_colour is None else accent_colour
        self.spoiler = spoiler

    @property
    def accent_color(self) -> discord.Color | None:
        """The color of the accent bar, ``None`` for no color.

        A :class:`discord.Colour` or :class:`int` can be assigned. ``accent_colour`` is
        another name for it.
        """
        return self._accent_color

    @accent_color.setter
    def accent_color(self, value: discord.Color | int | None):
        if isinstance(value, int):
            value = discord.Color(value)
        self._accent_color = _check_type(
            "accent_color", value, discord.Color, optional=True
        )

    accent_colour = accent_color

    def to_dict(self) -> dict:
        payload = {
            **self._base_payload(),
            "components": components_to_payload(self.components),
            "spoiler": self.spoiler,
        }
        if self.accent_color is not None:
            payload["accent_color"] = self.accent_color.value
        return payload

    @classmethod
    def from_dict(cls, payload: dict) -> "Container":
        return cls(
            from_payload(payload.get("components", [])),
            accent_color=payload.get("accent_color"),
            spoiler=payload.get("spoiler", False),
            id=payload.get("id"),
        )


class CollapsibleItem(_ComparesByPayload):
    """One entry of a :class:`Collapsible`.

    Parameters
    ----------
    components: list[Components]
        What is shown when the item is expanded; at least one.
    label: str
        Plain text; 1-100 characters.
    description: str | None
        Plain text below the label; 1-100 characters.
    expanded: bool
        Whether the item is expanded when the message is first displayed.
    """

    CHILD_ATTRIBUTES = ("components",)

    def __init__(
        self,
        components: list[Components],
        label: str,
        description: str | None = None,
        expanded: bool = False,
    ):
        self.components = _check_list("components", components, Components)
        self.label = _check_type("label", label, str)
        self.description = _check_type("description", description, str, optional=True)
        self.expanded = expanded

    def __repr__(self) -> str:
        return f"<CollapsibleItem label={self.label!r}>"

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            **_without_none(description=self.description),
            "expanded": self.expanded,
            "components": components_to_payload(self.components),
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "CollapsibleItem":
        return cls(
            from_payload(payload.get("components", [])),
            label=payload["label"],
            description=payload.get("description"),
            expanded=payload.get("expanded", False),
        )


class Collapsible(_ComponentV2):
    """Items that a user can expand and collapse.

    Expanding and collapsing sends no interaction.

    Parameters
    ----------
    items: list[CollapsibleItem]
        One to ten items.
    id: int | None
        The identifier of the component.
    """

    TYPE = 24
    CHILD_ATTRIBUTES = ("items",)

    def __init__(self, items: list[CollapsibleItem], id: int | None = None):
        super().__init__(id)
        self.items = _check_list("items", items, CollapsibleItem)

    def to_dict(self) -> dict:
        return {
            **self._base_payload(),
            "items": [item.to_dict() for item in self.items],
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "Collapsible":
        return cls(
            [CollapsibleItem.from_dict(x) for x in payload.get("items", [])],
            id=payload.get("id"),
        )


def wrap_components(components: Iterable[Components]) -> list[Components]:
    """The top-level components of a message as Discord takes them.

    Every button and select menu that is not in an :class:`ActionRow` gets a row
    of its own; neighbours are not put into one row, so pass an ``ActionRow`` for
    buttons that belong side by side. Only the given level is wrapped, not the
    children of containers. The list and its objects are not changed.

    Messages only: a modal holds its inputs in other containers.
    """
    return [ActionRow([x]) if getattr(x, "AUTO_ROW", False) else x for x in components]


def message_components_to_payload(
    components: Iterable[Components],
) -> list[dict[str, Any]]:
    """Serialize the components of a message. Everything that sends a message calls this."""
    return components_to_payload(wrap_components(components))
