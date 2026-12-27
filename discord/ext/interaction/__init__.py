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

__title__ = "Discord-Extension-Interaction"
__author__ = "gunyu1019"
__license__ = "MIT"
__copyright__ = "Copyright 2021-present gunyu1019"
__version__ = "1.0.0"  # version_info.to_string()

from typing import NamedTuple, Literal, Optional

from . import permission
from .client import *
from .application_command import *
from .base import *
from .command_option import *
from .component_events import *
from .contexts import *
from .enums import *
from .errors import *
from .guild_scope import *
from .http import *
from .interactive_component import *
from .layout_component import *
from .listener import *
from .modal_component import *
from .permission_api import *
from .sync import *

# Keep .message above .decorator_command. Importing the submodule binds the attribute "message",
# so the "message" in its __all__ only wins if it is bound afterwards.
from .message import *
from .decorator_command import *
from .utils import *

# The import paths of 0.6.2, kept for 1.x.
from . import commands, components, core, interaction

__getattr__ = utils.deprecated_class_getattr(
    __name__, {"ModalContext": "ModalSubmitContext"}
)


class VersionInfo(NamedTuple):
    """The version of this package, as :data:`version_info`.

    Its parts are ``major``, ``minor``, ``micro``, ``release_level`` and ``serial``. The
    last two are only of interest for a version before a release, such as a beta.
    """

    major: int
    minor: int
    micro: int
    release_level: Optional[Literal["alpha", "beta", "candidate", "final"]]
    serial: int

    def to_string(self) -> str:
        """The version as text, e.g. ``1.0.0``."""
        _version_info = f"{self.major}.{self.minor}.{self.micro}"
        if self.release_level is not None:
            _version_info += "-{}".format(self.release_level) + str(self.serial)
        return _version_info


version_info: VersionInfo = VersionInfo(
    major=1, minor=0, micro=0, release_level=None, serial=0
)
