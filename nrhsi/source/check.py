"""Is src/ ready to be accepted: no conflict markers of git, every .py file compiles."""
import os
import re

CONFLICT = re.compile(r"^(<<<<<<<|>>>>>>>) ", re.M)
LINES_NAMED = 10


def syntax_error(text, name):
    if not name.endswith(".py"):
        return None
    try:
        compile(text, name, "exec")
    except SyntaxError as error:
        return f"SyntaxError: {error.msg} (line {error.lineno})"
    return None


def conflict_lines(text):
    return [text.count("\n", 0, mark.start()) + 1 for mark in CONFLICT.finditer(text)]


def problems(root):
    """What keeps src/ of the working copy `root` from being accepted as it is -> [a line per file]."""
    found = []
    for folder, folders, files in os.walk(os.path.join(root, "src")):
        folders[:] = sorted(inner for inner in folders if inner != "__pycache__")
        for file in sorted(files):
            path = os.path.join(folder, file)
            name = os.path.relpath(path, root)
            try:
                text = open(path, encoding="utf-8").read()
            except (UnicodeDecodeError, OSError):
                continue
            marks = conflict_lines(text)
            if marks:
                found.append(f"{name}: conflict markers at lines {', '.join(map(str, marks[:LINES_NAMED]))}")
            elif problem := syntax_error(text, name):
                found.append(f"{name}: {problem}")
    return found
