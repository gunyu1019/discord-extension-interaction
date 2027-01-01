# Configuration of the Sphinx documentation builder.
# https://www.sphinx-doc.org/en/master/usage/configuration.html
#
# Build both languages from the root of the repository:
#
#   sphinx-build -b gettext docs/source docs/build/gettext
#   sphinx-intl update -p docs/build/gettext -d docs/source/locale -l ko
#   sphinx-build -W --keep-going -b html docs/source docs/build/en -D language=en
#   sphinx-build -W --keep-going -b html docs/source docs/build/ko -D language=ko

import pathlib
import re
import sys

import discord.ext

ROOT = pathlib.Path(__file__).resolve().parents[2]
# discord.ext is discord.py's: document this checkout, not an installed copy.
discord.ext.__path__ = [str(ROOT / "discord" / "ext"), *discord.ext.__path__]
sys.path.insert(0, str(pathlib.Path(__file__).parent / "_ext"))

project = "discord-extension-interaction"
copyright = "2021-present, gunyu1019"
author = "gunyu1019"
release = re.search(
    r'__version__ = "(.+?)"',
    (ROOT / "discord/ext/interaction/__init__.py").read_text("utf-8"),
)[1]

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "sphinx.ext.intersphinx",
    "photo",  # _ext/photo.py
    "code_colors",  # _ext/code_colors.py
]
add_module_names = False
autodoc_member_order = "bysource"
autodoc_inherit_docstrings = False  # discord.py's docstrings use |coro|, undefined here
autodoc_typehints = "none"
autodoc_preserve_defaults = True  # Intents.default(), not <Intents value=...>
nitpicky = True  # A link that leads nowhere is a warning.
intersphinx_mapping = {
    "py": ("https://docs.python.org/3", None),
    "aio": ("https://docs.aiohttp.org/en/stable/", None),
    "dpy": ("https://discordpy.readthedocs.io/en/stable/", None),
}

photo_spaces = False  # True shows a space for each photo that is missing in images/.

pygments_style = "code_colors.CodeColors"

templates_path = ["_templates"]

language = "en"
locale_dirs = ["locale/"]
gettext_compact = False
gettext_additional_targets = ["literal-block"]  # comments and texts in code examples

html_theme = "sphinxawesome_theme"
html_theme_options = {"show_prev_next": True}  # _templates/prev_next.html
html_static_path = ["_static"]
html_css_files = ["custom_theme.css"]
html_title = "discord-extension-interaction"
html_sidebars = {"**": ["sidebar_main_nav_links.html", "global_sidebar_toc.html"]}
