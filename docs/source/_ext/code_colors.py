"""The colours of the code blocks, one for each role, as in an editor.

The Pygments style names the colours only, and custom_theme.css gives them for light and for
dark: the dark style of the theme would follow the system, not the button of the header.
The lexer adds what Pygments does not tell apart: calls, classes and whole decorators.
"""

import builtins

from pygments.lexers import PythonLexer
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


class CallLexer(PythonLexer):
    def __init__(self, **options) -> None:
        super().__init__(stripnl=False, **options)  # As in the lexer of Sphinx.

    def get_tokens_unprocessed(self, text):
        tokens = list(super().get_tokens_unprocessed(text))
        decorator = False
        for (index, token, value), after in zip(tokens, [t[2] for t in tokens[1:]] + [""]):
            if token is Name.Decorator:
                decorator = True
            elif decorator and (value == "." or token in Name):
                token = Name.Decorator  # @client.listener is one name, not only @client.
            else:
                decorator = False
                if token is Name or token is Name.Builtin:
                    token = role(token, value, after)
            yield index, token, value


def role(token, value: str, after: str):
    """The kind of a name, told by its spelling and by what follows it."""
    if value[0].isupper() and not value.isupper():  # CapWords, but not TOKEN.
        return Name.Class
    if after == "(":
        return Name.Function
    if token is Name.Builtin:
        # int in an annotation is a class. print alone, and type= in a call, are plain names.
        is_class = isinstance(getattr(builtins, value, None), type)
        return Name.Class if is_class and after != "=" else Name
    return token


def setup(app) -> dict[str, bool]:
    app.add_lexer("python", CallLexer)  # Also of py, python3 and blocks without a language.
    return {"parallel_read_safe": True, "parallel_write_safe": True}
