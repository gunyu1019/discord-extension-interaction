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

import contextlib
import dataclasses
import importlib
import importlib.machinery
import importlib.util
import logging
import os
import sys
import types
from collections.abc import Callable, Iterator
from typing import Any

from .errors import (
    ExtensionAlreadyLoaded,
    ExtensionFailed,
    ExtensionNotFound,
    NoEntryPointError,
)

__all__ = []

log = logging.getLogger(__name__)


def remove_registration(registered: list, item: Any) -> None:
    """Remove the last occurrence of the object ``item`` itself, if there is one.

    ``list.remove()`` would also take an object that only compares equal.
    """
    for index in reversed(range(len(registered))):
        if registered[index] is item:
            del registered[index]
            return


@dataclasses.dataclass(eq=False)
class _Extension:
    """What is remembered about a loaded extension."""

    module: types.ModuleType
    # The arguments ``setup`` was called with.
    kwargs: dict[str, Any]
    # Undo functions of everything ``setup`` registered, in registration order.
    registrations: list[Callable[[], None]]


class ExtensionMixin:
    """Loads extensions: modules with a ``setup`` function."""

    def _init_extensions(self) -> None:
        self.__extensions: dict[str, _Extension] = dict()
        # Extensions whose ``setup`` is running.
        self.__loading: set[str] = set()
        # One list per block that is collecting registrations, the innermost last.
        self.__recordings: list[list[Callable[[], None]]] = []

    def _record_registration(self, undo: Callable[[], None]) -> None:
        """Called once for everything that is registered on the client.

        Parameters
        ----------
        undo: Callable[[], None]
            Removes exactly this registration. It does nothing if the registration
            is already gone, and it never sends a request to Discord.
        """
        # Registrations outside ``setup`` and Cogs are the user's to remove.
        if self.__recordings:
            self.__recordings[-1].append(undo)

    @contextlib.contextmanager
    def _recording(self) -> Iterator[list[Callable[[], None]]]:
        """Collect what is registered in the block, and undo it if the block raises.

        The collected undo functions do not reach an enclosing block on their own.
        """
        record: list[Callable[[], None]] = []
        self.__recordings.append(record)
        try:
            yield record
        except BaseException:
            self._undo_registrations(record)
            raise
        finally:
            self.__recordings.pop()

    @staticmethod
    def _undo_registrations(record: list[Callable[[], None]]) -> None:
        """Undo in reverse order. A failure is logged and does not stop the rest."""
        for undo in reversed(record):
            try:
                undo()
            except Exception:
                log.exception("Failed to undo a registration")
        record.clear()

    def _discard_modules(self, key: str) -> None:
        """Forget a module and its submodules, so that they are read again."""
        for name in list(sys.modules):
            if name != key and not name.startswith(key + "."):
                continue
            # A submodule may have been loaded as an extension of its own.
            if name != key and any(
                name == other or name.startswith(other + ".")
                for other in self.__extensions
                if other.startswith(key + ".")
            ):
                continue
            del sys.modules[name]

    def _remove_extension(self, key: str) -> None:
        """Undo everything ``setup`` of a loaded extension registered and forget it."""
        extension = self.__extensions.pop(key)
        self._undo_registrations(extension.registrations)
        self._discard_modules(key)

    def _load_from_module_spec(
        self,
        spec: importlib.machinery.ModuleSpec,
        key: str,
        kwargs: dict[str, Any],
    ) -> None:
        # precondition: key is neither loaded nor being loaded
        lib = importlib.util.module_from_spec(spec)
        sys.modules[key] = lib
        self.__loading.add(key)
        try:
            try:
                spec.loader.exec_module(lib)  # type: ignore
            except Exception as e:
                raise ExtensionFailed(key, e) from e

            try:
                setup = getattr(lib, "setup")
            except AttributeError:
                raise NoEntryPointError(key)

            with self._recording() as record:
                try:
                    setup(self, **kwargs)
                except Exception as e:
                    raise ExtensionFailed(key, e) from e
        except BaseException:
            self._discard_modules(key)
            raise
        finally:
            self.__loading.discard(key)

        extension = self.__extensions[key] = _Extension(lib, kwargs, record)

        # Loaded from the setup of another extension: it is part of what that did.
        def undo():
            if self.__extensions.get(key) is extension:
                self._remove_extension(key)

        self._record_registration(undo)

    @staticmethod
    def _resolve_name(name: str, package: str | None) -> str:
        try:
            return importlib.util.resolve_name(name, package)
        except ImportError:
            raise ExtensionNotFound(name)

    def _check_not_loaded(self, name: str) -> None:
        if name in self.__extensions or name in self.__loading:
            raise ExtensionAlreadyLoaded(name)

    def load_extension(
        self, name: str, *, package: str | None = None, **kwargs
    ) -> None:
        """Loads an extension.

        An extension is a python module that contains commands, cogs, or listeners.

        An extension must have a global function,
         setup defined as the entry point on what to do when the extension is loaded.
        This entry point must have a single argument, the bot.

        If ``setup`` fails, everything it registered is removed again.

        Parameters
        ----------
        name : str
            The extension name to load. It must be dot separated like regular Python imports if accessing a submodule.
            e.g. `foo.test` if you want to import `foo/test.py`.
        package : Optional[str]
            The package name to resolve relative imports with.
            This is required when loading an extension using a relative path,
            e.g `.foo.test.` Defaults to None.
        kwargs :
            Additional argument values to pass to predefined setup function.

        Raises
        ------
        ExtensionNotFound
            The module does not exist.
        ExtensionAlreadyLoaded
            The extension is loaded or being loaded.
        NoEntryPointError
            The module has no ``setup`` function.
        ExtensionFailed
            Importing the module or ``setup`` raised. The error is its ``__cause__``.
        """
        name = self._resolve_name(name, package)
        self._check_not_loaded(name)

        spec = importlib.util.find_spec(name)
        if spec is None:
            raise ExtensionNotFound(name)

        self._load_from_module_spec(spec, name, kwargs)

    @staticmethod
    def _import_from_directory(package: str, directory: str) -> None:
        """Import ``package`` and its parents from ``directory``, if not yet imported.

        ``directory`` does not have to be on ``sys.path`` for this.
        """
        path = [os.path.abspath(directory)]
        name = ""
        for part in package.split("."):
            parent, name = name, f"{name}.{part}" if name else part
            module = sys.modules.get(name)
            if module is None:
                spec = importlib.machinery.PathFinder.find_spec(name, path)
                if spec is None:
                    raise ExtensionNotFound(name)
                module = sys.modules[name] = importlib.util.module_from_spec(spec)
                try:
                    if spec.loader is not None:  # None for namespace packages on 3.10
                        spec.loader.exec_module(module)
                except Exception as e:
                    del sys.modules[name]
                    raise ExtensionFailed(name, e) from e
                if parent:
                    setattr(sys.modules[parent], part, module)
            path = list(module.__path__)

    def load_extensions(
        self, package: str, directory: str | None = None, **kwargs
    ) -> None:
        """Loads every ``.py`` file of a folder as an extension, except ``__init__.py``.

        The files are loaded in the order of their names. Loading stops at the first
        file that fails and its error is raised: that file leaves nothing behind,
        the extensions loaded before it stay loaded, the rest are not tried.

        Parameters
        ----------
        package : str
            The dot separated name of the package that contains the extensions.
        directory : Optional[str]
            The folder that contains ``package``, usually an absolute path.
            It does not have to be on ``sys.path``.
            If not given, ``package`` is searched for like an import.
        kwargs :
            Additional argument values to pass to predefined setup function.

        Raises
        ------
        ExtensionNotFound
            There is no such package.
        """
        if directory is None:
            try:
                spec = importlib.util.find_spec(package)
            except ModuleNotFoundError as e:
                raise ExtensionNotFound(package) from e
            if spec is None or spec.submodule_search_locations is None:
                raise ExtensionNotFound(package)
            folders = list(spec.submodule_search_locations)
        else:
            folder = os.path.join(directory, *package.split("."))
            if not os.path.isdir(folder):
                raise ExtensionNotFound(package)
            self._import_from_directory(package, directory)
            folders = [folder]

        files = {
            file[:-3]: folder
            for folder in folders
            for file in os.listdir(folder)
            if file.endswith(".py") and file != "__init__.py"
        }
        for stem, folder in sorted(files.items()):
            name = f"{package}.{stem}"
            if directory is None:
                self.load_extension(name, **kwargs)
                continue
            # The package may have been imported from another place before.
            self._check_not_loaded(name)
            spec = importlib.machinery.PathFinder.find_spec(name, [folder])
            if spec is None:
                raise ExtensionNotFound(name)
            self._load_from_module_spec(spec, name, dict(kwargs))
