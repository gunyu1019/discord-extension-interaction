"""The directive ``photo``: a photo from images/, or a space for it as long as it is missing.

    .. photo:: buttons-light

       What the photo shows

It takes images/buttons-light.ko.png in the Korean pages if there is one, and
images/buttons-light.png otherwise. Set ``photo_spaces = False`` in conf.py to hide the
spaces of missing photos.
"""

import pathlib

from docutils import nodes
from sphinx.util.docutils import SphinxDirective

SUFFIXES = (".png", ".jpg", ".gif", ".webp")


class Photo(SphinxDirective):
    has_content = True
    required_arguments = 1

    def run(self) -> list[nodes.Node]:
        name = self.arguments[0]
        (text,) = self.parse_content_to_nodes()
        folder = pathlib.Path(self.env.srcdir, "images")
        for language in (f".{self.config.language}", ""):
            for suffix in SUFFIXES:
                file = f"{name}{language}{suffix}"
                if (folder / file).is_file():
                    # Of the same source, so that the translation of the text is found.
                    caption = nodes.caption(text.rawsource, "", *text.children)
                    caption.source, caption.line = text.source, text.line
                    image = nodes.image(uri=f"/images/{file}")
                    return [nodes.figure("", image, caption, classes=["photo"])]

        # Read this page again in the next build, for the photo may be there then.
        self.env.note_dependency(f"images/{name}.png")
        path = nodes.paragraph("", "", nodes.literal("", f"images/{name}.png"))
        return [nodes.container("", path, text, classes=["photo-space"])]


def finish(app, doctree: nodes.document, docname: str) -> None:
    for figure in doctree.findall(nodes.figure):
        if "photo" in figure["classes"]:
            image, caption = figure.children
            image["alt"] = caption.astext()  # Translated by now.
    if not app.config.photo_spaces:
        for space in list(doctree.findall(nodes.container)):
            if "photo-space" in space["classes"]:
                space.parent.remove(space)


def setup(app) -> dict[str, bool]:
    app.add_config_value("photo_spaces", True, "env", bool)
    app.add_directive("photo", Photo)
    app.connect("doctree-resolved", finish)
    return {"parallel_read_safe": True, "parallel_write_safe": True}
