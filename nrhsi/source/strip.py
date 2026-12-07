"""Removes comments and docstrings from Python source; the code behaves the same."""
import ast
import io
import os
import re
import tokenize

COMMIT_MESSAGE = "Comments and docstrings removed; the behaviour is the same"
DEFINITIONS = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def docstrings(tree):
    found = []
    for node in ast.walk(tree):
        if isinstance(node, DEFINITIONS) and node.body:
            docstring = node.body[0]
            if (isinstance(docstring, ast.Expr) and isinstance(docstring.value, ast.Constant)
                    and isinstance(docstring.value.value, str)):
                found.append((node, docstring))
    return found


def without_docstrings(tree):
    for node, _ in docstrings(tree):
        node.body = node.body[1:] or [ast.Pass()]
    return ast.dump(tree)


def strip(source):
    lines = source.split("\n")
    comment_at = {token.start[0]: token.start[1] for token in tokenize.generate_tokens(io.StringIO(source).readline)
                  if token.type == tokenize.COMMENT}
    docstring_lines = set()
    for _, docstring in docstrings(ast.parse(source)):
        first, last = lines[docstring.lineno - 1], lines[docstring.end_lineno - 1]
        if docstring.end_lineno in comment_at:
            last = last[:comment_at[docstring.end_lineno]]
        code_before_it = docstring.col_offset != len(first) - len(first.lstrip())
        code_after_it = docstring.end_col_offset != len(last.rstrip().encode())
        assert not code_before_it, docstring.lineno
        assert not code_after_it, docstring.end_lineno
        docstring_lines.update(range(docstring.lineno, docstring.end_lineno + 1))
    kept = []
    for number, line in enumerate(lines, 1):
        if number in docstring_lines:
            continue
        if number in comment_at:
            line = line[:comment_at[number]].rstrip()
            if not line.strip():
                continue
        kept.append(line)
    text = re.sub(r"\n{4,}", "\n\n\n", "\n".join(kept))
    text = with_pass_in_empty_bodies(re.sub(r"^\n+", "", text))
    assert without_docstrings(ast.parse(source)) == without_docstrings(ast.parse(text)), "the behaviour would change"
    return text


def with_pass_in_empty_bodies(text):
    while True:
        try:
            ast.parse(text)
            return text
        except SyntaxError as error:
            assert "expected an indented block" in str(error), error
            lines = text.split("\n")
            header = lines[error.lineno - 2]
            lines.insert(error.lineno - 1, " " * (len(header) - len(header.lstrip()) + 4) + "pass")
            text = "\n".join(lines)


def strip_folder(src):
    not_stripped = []
    for name in sorted(os.listdir(src)):
        if name.endswith(".py"):
            path = os.path.join(src, name)
            try:
                stripped = strip(open(path).read())
            except (AssertionError, SyntaxError, tokenize.TokenError, IndexError) as error:
                not_stripped.append(f"{name}: {type(error).__name__} {error}")
                continue
            open(path, "w").write(stripped)
    return not_stripped
