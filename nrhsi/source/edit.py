"""The tool edit(path, old_string, new_string): one replacement in a file of src/."""
import os
import re

from nrhsi.source import check, lint

ARGUMENTS = ("path", "old_string", "new_string")
CONTEXT_LINES = 2
SHOWN_LINES = 80
MATCH_WORTH_NAMING = 20
CHARS_AFTER_MATCH = 60


class Refused(Exception):
    """The edit is not applied: `kind` for the log, `message` for the model."""

    def __init__(self, kind, message):
        super().__init__(kind, message)
        self.kind, self.message = kind, message


def apply(arguments, root):
    """One replacement in a file of root/src -> (what the model reads, the record for the log)."""
    record = {"path": arguments.get("path"), "old": arguments.get("old_string"), "new": arguments.get("new_string")}
    try:
        path, old, new = strings(arguments)
        name = record["rel"] = name_from_root(path, root)
        file = file_of_src(name, path, root)
        before = open(file, encoding="utf-8").read() if os.path.isfile(file) else None
        if old == "":
            refuse_unless_empty_or_new(before, new, name, file)
            lines_above, written, after = 0, new, new
        else:
            start, end, record["loose"] = the_one_place(before, old, name)
            lines_above = before.count("\n", 0, start)
            if old == new:
                record["at_lines"] = (line_at(before, start), line_at(before, end))
                record["noop"] = True
                return nothing_changed(name, *record["at_lines"]), record
            written = without_spaces_of(old, new) if record["loose"] else new
            after = before[:start] + written + before[end:]
    except Refused as refusal:
        record["fail"] = refusal.kind
        return f"Error: edit not applied. {refusal.message}", record
    write(file, after)
    record["applied"], record["created"] = True, before is None
    problem = check.syntax_error(after, name)
    if problem:
        record["syntax"] = problem
        note = still_broken(after, name, problem)
    else:
        note = lint.new_warnings(before or "", after, name)
    record["lint"] = note.strip() or None
    matched_loosely = (f"old_string was not in {name} exactly: it matched once when spaces and line breaks were not "
                       "compared, and that text was replaced. ") if record.get("loose") else ""
    return matched_loosely + applied(after, written, lines_above, name, before is None) + note, record


def strings(arguments):
    unexpected = sorted(set(arguments) - set(ARGUMENTS))
    if unexpected:
        raise Refused("args", f"Unexpected argument: {unexpected[0]}. edit takes path, old_string and new_string.")
    for name in ARGUMENTS:
        if arguments.get(name) is None:
            raise Refused("args", f"Missing required argument: {name}.")
        if not isinstance(arguments[name], str):
            raise Refused("args", f"{name}: Expected type: string, got: {type(arguments[name]).__name__}.")
    return [arguments[name] for name in ARGUMENTS]


def name_from_root(path, root):
    """src/harness.py, however the model wrote the path: with spaces around, from "/", with dots."""
    path = path.strip()
    if path.startswith(root + os.sep):
        path = os.path.relpath(path, root)
    return os.path.normpath(path)


def file_of_src(name, path, root):
    """-> the full path of a file that may be edited (it need not exist)."""
    file, src = os.path.realpath(os.path.join(root, name)), os.path.join(root, "src")
    if not file.startswith(src + os.sep) or "__pycache__" in name:
        raise Refused("path", f"{path} is not a file in src/; only files in src/ can be changed.")
    if os.path.relpath(file, src) == "bridge.py":
        raise Refused("bridge", "src/bridge.py is the connection to the benchmark, not part of the harness "
                                "(README.md); it cannot be changed.")
    if os.path.exists(file) and not os.path.isfile(file):
        raise Refused("path", f"{name} is not a file.")
    return file


def refuse_unless_empty_or_new(before, new, name, file):
    """An empty old_string writes the whole file: one that does not exist yet, or an empty one."""
    if before:
        raise Refused("empty_old", f"old_string is empty, but {name} is not empty; copy the text to replace from it.")
    if before is None and not os.path.isdir(os.path.dirname(file)):
        raise Refused("path", f"the directory of {name} does not exist.")
    if new == "":
        raise Refused("same", "old_string and new_string are both empty, so there is nothing to change.")


def the_one_place(text, old, name):
    """-> (where old_string starts in the text, where it ends, whether it matched only loosely)."""
    if text is None:
        raise Refused("missing", f"{name} does not exist.")
    places, loose = exact_places(text, old), False
    if not places:
        places, loose = loose_places(text, old), True
    if not places:
        raise Refused("not_found", f"old_string does not occur in {name}; it must be copied exactly from the "
                                   "file's current text." + how_far_it_matches(text, old))
    if len(places) > 1:
        lines = [line_at(text, start) for start, _ in places]
        raise Refused("multiple", f"old_string occurs {len(places)} times in {name} (starting at lines "
                                  f"{', '.join(map(str, lines[:check.LINES_NAMED]))}); include more of the neighbouring text "
                                  "so that it occurs once.")
    return *places[0], loose


def exact_places(text, old):
    places, start = [], text.find(old)
    while start >= 0:
        places.append((start, start + len(old)))
        start = text.find(old, start + 1)
    return places


def loose_places(text, old):
    """Where the words of old_string stand in the text in the same order, whatever spaces and line breaks separate them."""
    words = old.split()
    if not words:
        return []
    not_inside_a_word_before = r"(?<!\w)" if re.match(r"\w", words[0]) else ""
    not_inside_a_word_after = r"(?!\w)" if re.search(r"\w$", words[-1]) else ""
    pattern = not_inside_a_word_before + r"\s+".join(map(re.escape, words)) + not_inside_a_word_after
    return [match.span() for match in re.finditer(pattern, text)]


def how_far_it_matches(text, old):
    """-> a sentence about the longest beginning of old_string that is in the text."""
    matched, upper = 0, len(old)
    while matched < upper:
        middle = (matched + upper + 1) // 2
        if old[:middle] in text:
            matched = middle
        else:
            upper = middle - 1
    if matched < MATCH_WORTH_NAMING:
        return " Even its beginning does not occur in the file."
    at = text.find(old[:matched])
    return (f" Its first {matched} characters match the file at line {line_at(text, at)}; after them the file has "
            f"{text[at + matched:at + matched + CHARS_AFTER_MATCH]!r}, old_string has "
            f"{old[matched:matched + CHARS_AFTER_MATCH]!r}.")


def without_spaces_of(old, new):
    """The spaces around a loosely matched old_string are not part of the match, so new_string gives up the same
    ones: otherwise they would be in the file twice."""
    before, after = old[:len(old) - len(old.lstrip())], old[len(old.rstrip()):]
    if before and new.startswith(before):
        new = new[len(before):]
    if after and new.endswith(after):
        new = new[:len(new) - len(after)]
    return new


def line_at(text, position):
    return text.count("\n", 0, position) + 1


def write(file, text):
    with open(file + ".edit_tmp", "w", encoding="utf-8") as temporary:
        temporary.write(text)
    os.replace(file + ".edit_tmp", file)


# ---- what the model reads

def nothing_changed(name, first, last):
    where = f"line {first}" if first == last else f"lines {first}-{last}"
    return (f"Warning: nothing was changed. old_string is in {name} at {where}, and new_string is the same text, so "
            f"{name} is as it was.")


def still_broken(text, name, problem):
    marks = check.conflict_lines(text)
    if marks:
        return f"\n{name} still has conflict markers at lines {', '.join(map(str, marks[:check.LINES_NAMED]))}.\n"
    return f"\n{name} does not parse as Python now: {problem}.\n"


def applied(text, written, lines_above, name, created):
    """What was done, and the lines of the file around the new text, numbered."""
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    lines_written = max(1, written.count("\n") + (0 if written.endswith("\n") else 1)) if written else 0
    first, last = lines_above + 1, lines_above + lines_written
    shown_from = max(0, lines_above - CONTEXT_LINES)
    shown_to = min(len(lines), last + CONTEXT_LINES)
    what = (f"Applied: {name} created." if created else
            f"Applied: {name}, the new text is at lines {first}-{max(first, last)}." if written else
            f"Applied: text removed from {name} at line {first}.")
    if not lines:
        return f"{what} The file is now empty."
    numbered = [f"{number:>6}\t{line}" for number, line in enumerate(lines, 1)][shown_from:shown_to]
    if len(numbered) > SHOWN_LINES:
        numbered = numbered[:SHOWN_LINES] + [f"[... {len(numbered) - SHOWN_LINES} more lines]\n"]
    return f"{what} Lines {shown_from + 1}-{shown_to} now read:\n" + "".join(numbered)
