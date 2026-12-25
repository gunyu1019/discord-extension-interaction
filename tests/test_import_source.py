"""The tests must run the code of the checkout they are in.

Each case starts a new interpreter that pretends to have an editable install
of another checkout, then runs pytest on this one.
"""

import os
import pathlib
import subprocess
import sys
import textwrap

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Code run before pytest starts. ``other`` is the root of the other checkout.
SIMULATIONS = {
    # A .pth file that adds the other checkout to sys.path.
    "pth": """
        import site
        site.addsitedir(site_dir)
    """,
    # The same, with "discord" imported before pytest adds this checkout.
    "discord imported early": """
        import site
        site.addsitedir(site_dir)
        import discord
    """,
    # A finder of an editable install that takes precedence over sys.path.
    "meta path finder": """
        import importlib.abc
        import importlib.util

        class Finder(importlib.abc.MetaPathFinder):
            def find_spec(self, fullname, path=None, target=None):
                if not (fullname + ".").startswith("discord.ext.interaction."):
                    return None
                found = pathlib.Path(other, *fullname.split("."))
                if found.is_dir():
                    return importlib.util.spec_from_file_location(
                        fullname,
                        found / "__init__.py",
                        submodule_search_locations=[str(found)],
                    )
                return importlib.util.spec_from_file_location(
                    fullname, found.with_suffix(".py")
                )

        sys.meta_path.insert(0, Finder())
    """,
}


@pytest.fixture
def other_checkout(tmp_path):
    """A directory holding another checkout and a ``.pth`` file pointing to it."""
    package = tmp_path / "other" / "discord" / "ext" / "interaction"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "client.py").write_text("", encoding="utf-8")
    site_dir = tmp_path / "site"
    site_dir.mkdir()
    (site_dir / "editable.pth").write_text(
        str(tmp_path / "other") + "\n", encoding="utf-8"
    )
    return tmp_path


def run_script(tmp_path, simulation: str, body: str) -> subprocess.CompletedProcess:
    header = textwrap.dedent(f"""
        import os
        import pathlib
        import sys

        other = {str(tmp_path / "other")!r}
        site_dir = {str(tmp_path / "site")!r}
    """)
    script = tmp_path / "script.py"
    script.write_text(
        header + textwrap.dedent(SIMULATIONS[simulation]) + textwrap.dedent(body),
        encoding="utf-8",
    )
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env.pop("PYTEST_ADDOPTS", None)
    return subprocess.run(
        [sys.executable, str(script)],
        cwd=tmp_path,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
    )


def run_pytest(tmp_path, simulation: str, before: str = ""):
    """Collect this file with pytest, then report where the package came from."""
    body = f"""
{before}
import pytest

os.chdir({str(ROOT)!r})
code = pytest.main(
    ["--collect-only", "-q", "-p", "no:cacheprovider", {str(__file__)!r}]
)
if code == 0:
    import discord.ext.interaction.client as module
    print("IMPORTED", module.__file__)
sys.exit(code)
"""
    return run_script(tmp_path, simulation, body)


def imported_file(result: subprocess.CompletedProcess) -> pathlib.Path:
    assert result.returncode == 0, result.stdout + result.stderr
    return pathlib.Path(result.stdout.split("IMPORTED ", 1)[1].strip()).resolve()


@pytest.mark.parametrize("simulation", SIMULATIONS)
def test_simulation_redirects_a_plain_import(other_checkout, simulation):
    # Without this, the tests below could pass because the simulation does nothing.
    body = """
        import discord.ext.interaction.client as module
        print("IMPORTED", module.__file__)
    """
    imported = imported_file(run_script(other_checkout, simulation, body))
    assert imported.is_relative_to((other_checkout / "other").resolve())


@pytest.mark.parametrize("simulation", SIMULATIONS)
def test_pytest_imports_this_checkout(other_checkout, simulation):
    imported = imported_file(run_pytest(other_checkout, simulation))
    assert imported == ROOT / "discord" / "ext" / "interaction" / "client.py"


def test_pytest_fails_if_another_checkout_is_already_imported(other_checkout):
    result = run_pytest(
        other_checkout, "meta path finder", before="import discord.ext.interaction"
    )
    assert result.returncode != 0
    assert "was imported from" in result.stdout + result.stderr
