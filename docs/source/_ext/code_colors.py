"""The colours of the code blocks, one for each role, as in an editor.

The Pygments style names the colours only, and custom_theme.css gives them for light and for
dark: the dark style of the theme would follow the system, not the button of the header.
"""

from pygments.style import Style
from pygments.token import Comment, Keyword, Name, Number, Operator, String


class CodeColors(Style):
    styles = {
        Comment: "var(--code-comment)",
        Keyword: "var(--code-keyword)",
        Keyword.Constant: "var(--code-constant)",
        Operator.Word: "var(--code-keyword)",  # and, in, not
        Name.Function: "var(--code-function)",
        Name.Decorator: "var(--code-function)",
        Name.Class: "var(--code-class)",
        Name.Exception: "var(--code-class)",
        Name.Builtin.Pseudo: "var(--code-self)",
        Number: "var(--code-constant)",
        String: "var(--code-string)",
        String.Escape: "var(--code-constant)",
        String.Interpol: "noinherit",  # The braces of an f-string are not text.
    }
