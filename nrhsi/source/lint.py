"""pyflakes on a change: only the warnings the change brought."""
import glob
import io
import os
import re

from pyflakes import api, reporter


def warnings(text, name):
    """-> [(line, message)]"""
    out = io.StringIO()
    api.check(text, name, reporter.Reporter(out, out))
    found = []
    for line in out.getvalue().splitlines():
        m = re.match(rf"{re.escape(name)}:(\d+):(?:\d+:?)?\s*(.*)", line)
        if m:
            found.append((int(m.group(1)), m.group(2)))
    return found


def new_warnings(before, after, name):
    """The warnings of `after` that `before` did not have, as a note for the model ("" if none)."""
    if not name.endswith(".py"):
        return ""
    known = {message for _, message in warnings(before, name)} if before else set()
    fresh = [(line, message) for line, message in warnings(after, name) if message not in known]
    if not fresh:
        return ""
    return (f"\npyflakes on {name} after this change:\n"
            + "".join(f"  line {line}: {message}\n" for line, message in fresh[:10]))


def new_warnings_in(root, original):
    """The same for every .py file of root/src; original(NAME) is the text of the file before the changes."""
    notes = ""
    for path in sorted(glob.glob(f"{root}/src/*.py")):
        before, after = original(os.path.basename(path)), open(path).read()
        if after != before:
            notes += new_warnings(before, after, os.path.relpath(path, root))
    return notes.strip()
