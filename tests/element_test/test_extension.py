"""Loading, unloading and reloading extensions."""

import pytest
from discord.ext import interaction

COMMAND = """
from discord.ext import interaction

@interaction.command(description="From an extension")
async def {name}(ctx):
    pass

def setup(client):
    client.add_interaction_command({name})
"""


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """A folder that extensions can be imported from."""
    monkeypatch.syspath_prepend(tmp_path)
    return tmp_path


def names(client) -> list[str]:
    return [x.name for x in client.get_interaction()]


def test_load_reload_and_unload(client, folder):
    file = folder / "ext_general.py"
    file.write_text(COMMAND.format(name="first"))
    client.load_extension("ext_general")
    assert names(client) == ["first"]
    with pytest.raises(interaction.ExtensionAlreadyLoaded):
        client.load_extension("ext_general")

    file.write_text(COMMAND.format(name="second"))
    client.reload_extension("ext_general")
    assert names(client) == ["second"]

    client.unload_extension("ext_general")
    assert names(client) == []
    with pytest.raises(interaction.ExtensionNotLoaded):
        client.unload_extension("ext_general")


def test_load_a_folder(client, folder):
    package = folder / "ext_cogs"
    package.mkdir()
    (package / "__init__.py").touch()
    for name in ("one", "two"):
        (package / f"{name}.py").write_text(COMMAND.format(name=name))
    client.load_extensions("ext_cogs")
    assert names(client) == ["one", "two"]


@pytest.mark.parametrize(
    "code, error",
    [
        (None, interaction.ExtensionNotFound),
        ("", interaction.NoEntryPointError),
        ("1 / 0", interaction.ExtensionFailed),
        (COMMAND.format(name="x") + "    1 / 0", interaction.ExtensionFailed),
    ],
    ids=["missing", "without setup", "import fails", "setup fails"],
)
def test_failing_extension_leaves_nothing_behind(client, folder, code, error):
    if code is not None:
        (folder / "ext_broken.py").write_text(code)
    with pytest.raises(error):
        client.load_extension("ext_broken")
    assert names(client) == []
