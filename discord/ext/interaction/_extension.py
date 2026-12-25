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
    ExtensionNotLoaded,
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


class _SourceLoader(importlib.machinery.SourceFileLoader):
    """Always compiles the source.

    A cached ``.pyc`` counts as current if the size and the time in whole seconds of the
    source are the same, so a file that is edited twice in a second would be stale.
    """

    def get_code(self, fullname: str) -> types.CodeType:
        path = self.get_filename(fullname)
        return self.source_to_code(self.get_data(path), path)


def _skip_bytecode(spec: importlib.machinery.ModuleSpec) -> None:
    # Not for subclasses, which may transform the source.
    if type(spec.loader) is importlib.machinery.SourceFileLoader:
        spec.loader = _SourceLoader(spec.loader.name, spec.loader.path)


class _SubmoduleFinder:
    """Makes the submodules of an extension compile from their source too."""

    def __init__(self, key: str):
        self._prefix = key + "."

    def find_spec(self, fullname, path=None, target=None):
        if not fullname.startswith(self._prefix):
            return None
        for finder in list(sys.meta_path):
            if isinstance(finder, _SubmoduleFinder):
                continue
            spec = finder.find_spec(fullname, path, target)
            if spec is not None:
                _skip_bytecode(spec)
                return spec
        return None


@contextlib.contextmanager
def _fresh_submodules(key: str) -> Iterator[None]:
    finder = _SubmoduleFinder(key)
    sys.meta_path.insert(0, finder)
    try:
        yield
    finally:
        with contextlib.suppress(ValueError):
            sys.meta_path.remove(finder)


@dataclasses.dataclass(eq=False)
class _Extension:
    """What is remembered about a loaded extension.

    A reload changes the object instead of replacing it, because the extension that
    loaded it identifies it by the object.
    """

    module: types.ModuleType
    # The arguments ``setup`` was called with.
    kwargs: dict[str, Any]
    # Undo functions of everything ``setup`` registered, in registration order.
    registrations: list[Callable[[], None]]
    # Where the file is, if it can not be found like an import.
    folder: str | None = None


# An extension and the entries of ``sys.modules`` that belonged to it.
_Removed = tuple[_Extension, dict[str, types.ModuleType]]


class ExtensionMixin:
    """Loads, unloads and reloads extensions: modules with a ``setup`` function."""

    def _init_extensions(self) -> None:
        self.__extensions: dict[str, _Extension] = dict()
        # Extensions whose code, ``setup`` or ``teardown`` is running.
        self.__loading: set[str] = set()
        # One list per block that is collecting registrations, the innermost last.
        self.__recordings: list[list[Callable[[], None]]] = []
        # While an extension is removed for a reload: the extensions it had loaded.
        self.__removed: dict[str, _Removed] | None = None
        # While a reload is rolled back: the same, to be used instead of the files.
        self.__restorable: dict[str, _Removed] | None = None
        # While this is set, added and removed commands request no synchronization.
        self._command_syncs_held: bool = False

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

    def _take_modules(self, key: str) -> dict[str, types.ModuleType]:
        """Remove a module and its submodules from ``sys.modules`` and return them."""
        taken = {}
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
            taken[name] = sys.modules.pop(name)
        return taken

    def _remove_extension(
        self, key: str, undone: Callable[[], None] | None = None
    ) -> dict[str, types.ModuleType]:
        """Undo what ``setup`` registered, call ``teardown`` and forget the modules.

        ``undone`` is called before ``teardown``. Returns the modules.
        """
        extension = self.__extensions.pop(key)
        reloading = key in self.__loading
        self.__loading.add(key)
        try:
            self._undo_registrations(extension.registrations)
            if undone is not None:
                undone()
            teardown = getattr(extension.module, "teardown", None)
            if teardown is not None:
                try:
                    teardown(self)
                except Exception:
                    log.exception('teardown of the extension "%s" failed', key)
        finally:
            if not reloading:
                self.__loading.discard(key)
            modules = self._take_modules(key)
        if self.__removed is not None:
            self.__removed[key] = (extension, modules)
        return modules

    @staticmethod
    def _find_spec(key: str, folder: str | None) -> importlib.machinery.ModuleSpec:
        # The file may be newer than what the import system knows about its folder.
        importlib.invalidate_caches()
        if folder is None:
            spec = importlib.util.find_spec(key)
        else:
            # The package may have been imported from another place before.
            spec = importlib.machinery.PathFinder.find_spec(key, [folder])
        if spec is None:
            raise ExtensionNotFound(key)
        return spec

    @staticmethod
    def _execute_module(
        spec: importlib.machinery.ModuleSpec, key: str
    ) -> types.ModuleType:
        """Run the file of an extension. The caller cleans up ``sys.modules``."""
        _skip_bytecode(spec)
        lib = importlib.util.module_from_spec(spec)
        sys.modules[key] = lib
        try:
            with _fresh_submodules(key):
                spec.loader.exec_module(lib)  # type: ignore
        except Exception as e:
            raise ExtensionFailed(key, e) from e
        if not hasattr(lib, "setup"):
            raise NoEntryPointError(key)
        return lib

    def _run_setup(
        self,
        key: str,
        module: types.ModuleType,
        kwargs: dict[str, Any],
        replaced_scopes: Any = None,
    ) -> list[Callable[[], None]]:
        """Call ``setup`` and return the undo functions of what it registered.

        ``replaced_scopes`` are those of the version that is being reloaded.
        """
        with self._recording() as record:
            try:
                with _fresh_submodules(key):
                    module.setup(self, **kwargs)
                if replaced_scopes is not None:
                    self._inherit_guilds(replaced_scopes)
            except Exception as e:
                raise ExtensionFailed(key, e) from e
        return record

    def _load(self, key: str, kwargs: dict[str, Any], folder: str | None) -> None:
        self._check_not_loaded(key)
        restored = (self.__restorable or {}).pop(key, None)
        spec = self._find_spec(key, folder) if restored is None else None
        self.__loading.add(key)
        try:
            if restored is None:
                module = self._execute_module(spec, key)
            else:
                previous, modules = restored
                module, folder = previous.module, previous.folder
                sys.modules.update(modules)
            record = self._run_setup(key, module, kwargs)
        except BaseException:
            self._take_modules(key)
            raise
        finally:
            self.__loading.discard(key)

        extension = _Extension(module, kwargs, record, folder)
        self.__extensions[key] = extension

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

        An optional function ``teardown``, with the client as its only argument, is
        called when the extension is unloaded. It is not a coroutine function either.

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
        self._load(self._resolve_name(name, package), kwargs, None)

    def _get_loaded(self, name: str, package: str | None) -> tuple[str, _Extension]:
        try:
            key = self._resolve_name(name, package)
        except ExtensionNotFound:
            raise ExtensionNotLoaded(name)
        if key not in self.__extensions or key in self.__loading:
            raise ExtensionNotLoaded(key)
        return key, self.__extensions[key]

    def unload_extension(
        self,
        name: str,
        *,
        package: str | None = None,
        sync_command: bool | None = None,
    ) -> None:
        """Unloads an extension.

        Everything that its ``setup`` registered is removed in reverse order, including
        the extensions it loaded. Then its ``teardown(client)`` is called, if there is
        one, and the module and its submodules are forgotten, so that loading it again
        reads the files again.

        What was registered after ``setup`` is not removed; ``teardown`` can do that. An
        exception in ``teardown`` is logged and the extension is unloaded nevertheless.

        Functions that are running and :meth:`wait_for_component` are not stopped.

        Parameters
        ----------
        name : str
            The name of the extension, as for :meth:`load_extension`.
        package : Optional[str]
            The package name to resolve relative imports with.
        sync_command : Optional[bool]
            Whether to delete the commands of the extension at Discord, right away or
            once the client is ready. If it is None, the commands that were synchronized
            when they were added are deleted: global commands depending on their
            ``sync_command`` and ``global_sync_command``, commands of guilds in all of
            their guilds.

            ``False`` does not protect a global command from a later synchronization that
            deletes everything that is not in the code, like the one of
            ``global_sync_command`` when the client becomes ready.

        Raises
        ------
        ExtensionNotLoaded
            The extension is not loaded.
        """
        key, _ = self._get_loaded(name, package)
        before = self._get_command_state()
        self._remove_extension(
            key, lambda: self._request_changed_commands(before, sync_command)
        )

    def reload_extension(self, name: str, *, package: str | None = None) -> None:
        """Loads the changed code of an extension without restarting the bot.

        The new file is executed first. If that works, the extension is unloaded as in
        :meth:`unload_extension` and the new ``setup`` is called with the arguments the
        extension was loaded with. If it fails, the previous ``setup`` is called again.
        In both cases of a failure nothing is sent to Discord.

        Only the differences are sent to Discord: changed commands are edited, missing
        ones deleted and new ones created, for the commands that are synchronized. The
        permissions that were set in a guild are kept, unless a command is renamed.

        The guilds of a :class:`GuildScope` are kept. The scope of a cog is recognized
        by the name of the cog, any other scope by the type and name of its commands.

        The extension and its submodules are read again, other modules it imports are not.
        An autocomplete handler or a translation that the extension adds to a command of
        such a module stays on that command. Adding it again fails, and so does the
        reload; define it next to the command instead.

        Functions added with :meth:`add_setup_hook` are only called when the bot starts.

        Parameters
        ----------
        name : str
            The name of the extension, as for :meth:`load_extension`.
        package : Optional[str]
            The package name to resolve relative imports with.

        Raises
        ------
        ExtensionNotLoaded
            The extension is not loaded.
        ExtensionNotFound
            The file does not exist any more. Nothing was changed.
        NoEntryPointError
            The new code has no ``setup`` function. Nothing was changed.
        ExtensionFailed
            The new code or its ``setup`` raised. The error is its ``__cause__``. The
            previous version is active again. If its ``setup`` fails too, that is logged
            and the extension is not loaded any more.
        """
        key, extension = self._get_loaded(name, package)
        self.__loading.add(key)
        try:
            self._reload(key, extension)
        finally:
            self.__loading.discard(key)

    def _reload(self, key: str, extension: _Extension) -> None:
        old_modules = self._take_modules(key)
        try:
            spec = self._find_spec(key, extension.folder)
            module = self._execute_module(spec, key)
        finally:
            new_modules = self._take_modules(key)
            sys.modules.update(old_modules)

        before, scopes = self._get_command_state(), self._get_scope_uses()
        outer, self.__removed = self.__removed, {}
        try:
            with self._hold_command_syncs():
                old_modules = self._remove_extension(key)
            removed = self.__removed
        finally:
            self.__removed = outer
        scopes = self._get_replaced_scopes(scopes)

        sys.modules.update(new_modules)
        try:
            with self._hold_command_syncs():
                record = self._run_setup(key, module, extension.kwargs, scopes)
        except BaseException:
            self._take_modules(key)
            sys.modules.update(old_modules)
            self._restore_extension(key, extension, removed, scopes, before)
            raise
        extension.module, extension.registrations = module, record
        self.__extensions[key] = extension
        self._request_changed_commands(before)

    def _restore_extension(
        self,
        key: str,
        extension: _Extension,
        removed: dict[str, _Removed],
        scopes: Any,
        before: dict,
    ) -> None:
        """Call the previous ``setup`` again after the new one failed."""
        scopes.restore()
        outer, self.__restorable = self.__restorable, removed
        try:
            with self._hold_command_syncs():
                extension.registrations = self._run_setup(
                    key, extension.module, extension.kwargs, scopes
                )
        except Exception:
            log.exception(
                'The previous version of the extension "%s" could not be restored. '
                "It is not loaded any more.",
                key,
            )
            self._take_modules(key)
            return
        finally:
            self.__restorable = outer
        self.__extensions[key] = extension
        # What waits for the client to be ready may have waited for replaced objects.
        if not self.is_ready():
            self._request_changed_commands(before)

    @contextlib.contextmanager
    def _hold_command_syncs(self) -> Iterator[None]:
        """Request no synchronization for commands that are added or removed."""
        outer, self._command_syncs_held = self._command_syncs_held, True
        try:
            yield
        finally:
            self._command_syncs_held = outer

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
        if self.__restorable is not None:
            # A reload is undone: not what the folder contains now, but what it did.
            for name in sorted(self.__restorable):
                if name.rpartition(".")[0] == package:
                    self.load_extension(name, **kwargs)
            return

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
            else:
                self._load(name, dict(kwargs), folder)
