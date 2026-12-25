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

# The import path of the components before 1.0. The classes are defined in base,
# interactive_component, layout_component and modal_component; this package itself
# imports them from there.

from ._component_events import DetectComponent, detect_component
from .base import (
    Components,
    UnknownComponent,
    component_from_payload,
    component_to_payload,
    components_to_payload,
    from_payload,
)
from .interactive_component import (
    BaseSelection,
    Button,
    ChannelSelection,
    DefaultInput,
    EmojiInput,
    MentionableSelection,
    RoleSelection,
    SelectDefaultValue,
    Selection,
    SelectOption,
    UserSelection,
)
from .layout_component import (
    ActionRow,
    message_components_to_payload,
    wrap_components,
)
from .modal_component import TextInput

__all__ = [
    "Components",
    "UnknownComponent",
    "ActionRow",
    "Button",
    "BaseSelection",
    "Selection",
    "UserSelection",
    "RoleSelection",
    "MentionableSelection",
    "ChannelSelection",
    "TextInput",
    "SelectOption",
    "SelectDefaultValue",
]
