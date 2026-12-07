"""pyflakes on a change: only the warnings the change brought."""
import glob
import io
import os
import re

from pyflakes import api, reporter

WARNINGS_SHOWN = 10


def warnings(text, name):
    out = io.StringIO()
    api.check(text, name, reporter.Reporter(out, out))
    found = []
    for line in out.getvalue().splitlines():
        warning = re.match(rf"{re.escape(name)}:(?P<line>\d+):(?:\d+:?)?\s*(?P<message>.*)", line)
        if warning:
            found.append((int(warning["line"]), warning["message"]))
    return found


def note_on_new_warnings(before, after, name):
    if not name.endswith(".py"):
        return ""
    known = {message for _, message in warnings(before, name)} if before else set()
    fresh = [(line, message) for line, message in warnings(after, name) if message not in known]
    if not fresh:
        return ""
    return (f"\npyflakes on {name} after this change:\n"
            + "".join(f"  line {line}: {message}\n" for line, message in fresh[:WARNINGS_SHOWN]))


def notes_on_new_warnings_in(root, src_before):
    notes = ""
    for path in sorted(glob.glob(f"{root}/src/*.py")):
        before, after = src_before(os.path.basename(path)), open(path).read()
        if after != before:
            notes += note_on_new_warnings(before, after, os.path.relpath(path, root))
    return notes.strip()
