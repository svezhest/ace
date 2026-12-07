"""What the model is told besides the output of a command: where a long output was cut and how to read on, why a
program read nothing, what the utilities of this machine do not have."""
import os
import re
from dataclasses import dataclass

from nrhsi.sandbox.syntax import SUBSTITUTED
from nrhsi.sandbox.utilities import JQ_OPTIONS_WITH_FILE, OPTIONS_WITH_VALUE, READ_STDIN_WITHOUT_FILE

SHOWN_CHARS = 8000
CAPTURED_BYTES = 200_000
LINES_TO_READ_ON = 150
COUNTED_BYTES = 10 * 2**20

XARGS_BROKEN_PIPE = re.compile(r"^xargs: .*terminated with signal 13; aborting\n?", re.M)
NO_SUCH_FILE = re.compile(r"([^\s:'\"]+): No such file or directory")
WITH_FILE = {"grep": "grep -n PATTERN FILE (or grep -rn PATTERN DIR for a directory)", "sed": "sed -n '1,40p' FILE",
             "awk": "awk -F'|' '{print $1}' FILE"}
NOT_ON_THIS_MACHINE = [
    (re.compile(r"grep: (?:invalid|unrecognized) option -- '?P"), "BSD grep has no -P; use grep -E (write [0-9] for \\d)."),
    (re.compile(r"find: -printf: unknown primary"),
     "BSD find has no -printf; print the paths and shorten them with basename, dirname or sed."),
    (re.compile(r"head: illegal line count -- 0"), "BSD head needs a count of at least 1."),
    (re.compile(r"(?:illegal|invalid|unrecognized) option|unknown primary"),
     "these are macOS/BSD utilities; GNU-only options do not exist here.")]


# ---- a program that read nothing

def nothing_to_read(line, printed_nothing):
    """-> the note about a command that waits for input no one gives it, or None. Here stdin is always empty."""
    input_somewhere = bool(re.search(r"<(?![(<])", line.text))
    for command in line.commands:
        if command.piped or command.input_redirected:
            continue
        program = command.words[0]
        if program == "read":
            if not input_somewhere:
                return ("`read` got no input: nothing is piped into it and there is no other input here. "
                        "Pipe a list into the loop, e.g. ls logs | while read f; do ...; done")
            continue
        files = file_operands(command.words)
        if files is None:
            continue
        if not files or files == ["-"]:
            return (f"`{program}` was given no file and nothing was piped into it, so it read nothing (input comes only "
                    f"from files and pipes here). Name the file, e.g. {WITH_FILE.get(program, program + ' FILE')}")
        note = perhaps_empty(files, program, line.text) if printed_nothing else None
        if note:
            return note
    return None


def perhaps_empty(files, program, text):
    """Every file is named by a variable or a substitution: if that was empty, the program read stdin."""
    if not all(re.fullmatch(r"\$\{?[A-Za-z_]\w*\}?|" + SUBSTITUTED, file) for file in files):
        return None
    first = files[0]
    if first == SUBSTITUTED:
        named, shown = "the $(...) result", "$(...)"
    elif re.search(rf"\bfor\s+{re.sub(r'[${}]', '', first)}\s+in\b", text):
        return None
    else:
        named = shown = first
    return (f"if {named} was empty, `{program}` got no file name and read nothing (there is no input here except "
            f"files and pipes); check it, e.g. echo \"[{shown}]\"")


def file_operands(words):
    """-> the arguments of the program that name its input files; None if it does not read stdin without them."""
    program = words[0]
    if program not in READ_STDIN_WITHOUT_FILE:
        return None
    with_value = OPTIONS_WITH_VALUE.get(program, "").split() + (JQ_OPTIONS_WITH_FILE.split() if program == "jq" else [])
    at, script_in_option = 1, False
    while at < len(words) and words[at].startswith("-") and words[at] != "-":
        option = words[at]
        at += 1
        if option == "--":
            break
        if program in ("grep", "sed") and re.fullmatch(r"-[a-zA-Z]*[ef]", option):
            script_in_option = True
            at += 1
        elif program in ("grep", "sed") and re.match(r"-[ef].", option) or program == "awk" and option.startswith("-f"):
            script_in_option = True
            at += option == "-f"
        elif option in with_value:
            at += 1
    operands = words[at:]
    if program in ("grep", "sed", "awk") and not script_in_option:
        operands = operands[1:]
    if program == "awk":
        operands = [operand for operand in operands if not re.match(r"^[A-Za-z_]\w*=", operand)]
    return [] if program == "tr" else operands


# ---- what stderr says

def missing_log(stderr, root):
    for path in dict.fromkeys(NO_SUCH_FILE.findall(stderr)):
        if re.search(r"(^|/)run_\d+\.jsonl$", path) and not os.path.isfile(os.path.join(root, path)):
            return ["logs/results.jsonl lists the runs in this directory."]
    return []


def not_on_this_machine(stderr):
    return [note for pattern, note in NOT_ON_THIS_MACHINE if pattern.search(stderr)][:1]


# ---- a long output

def clip(output, line, root, capped):
    """-> (what the model is shown, whether it was cut). A cut output ends with how to read the rest."""
    if len(output) <= SHOWN_CHARS and not capped:
        return output, False
    shown = output[:SHOWN_CHARS]
    lines_shown = shown.count("\n")
    if capped:
        total = f"more than {CAPTURED_BYTES} bytes (the command was stopped there)"
    else:
        total = f"{len(output)} characters, {output.count(chr(10)) + (not output.endswith(chr(10)))} lines"
    file = lines_of_one_file(line, root)
    if lines_shown == 0:
        what = f"the first line alone is longer than {SHOWN_CHARS} characters"
        rest_of_line = f"cut -c {SHOWN_CHARS + 1}-{2 * SHOWN_CHARS}"
        how = (f"`sed -n '{file.before + 1}p' {file.path} | {rest_of_line}`" if file
               else piped_into(f"head -n 1 | {rest_of_line}", line.typed))
    elif file:
        next_line = file.before + lines_shown + 1
        what = f"shown: lines {file.before + 1}-{file.before + lines_shown} of {file.path}, which has {file.total} lines"
        how = f"`sed -n '{next_line},{max(next_line, min(file.last, next_line + LINES_TO_READ_ON - 1))}p' {file.path}`"
    else:
        what = f"shown: lines 1-{lines_shown} of the output"
        how = piped_into(f"sed -n '{lines_shown + 1},{lines_shown + LINES_TO_READ_ON}p'", line.typed)
    return (shown + f"\n\n[output truncated: showing the first {SHOWN_CHARS} of {total}; {what}. "
            f"To read on: {how}. Or narrow it with grep -n.]"), True


def piped_into(reader, typed):
    """-> how to run the same command again with its output piped into `reader`."""
    command = typed.strip().rstrip(";").strip()
    if not command or "\n" in command or "#" in command or len(command) > 200:
        return f"run the same command again with `| {reader}` added at the end (wrap it as {{ ...; }} if it has several parts)"
    if re.search(r";|&&|\|\|", command):
        command = "{ " + command + "; }"
    return f"`{command} | {reader}`"


@dataclass
class FileLines:
    """The lines of one file that a command prints."""
    path: str       # from the directory
    before: int     # lines of the file above the first printed one
    last: int       # the number of the last printed line
    total: int


def lines_of_one_file(line, root):
    """-> FileLines if all the line does is print lines of one file of the directory: cat, sed -n 'A,Bp', head or
    tail, perhaps after cd. Then the note can name the lines shown and the command that prints the next ones."""
    typed = line.typed
    if not line.commands or "|" in typed or "$" in typed.replace("$p'", "") or "`" in typed:
        return None
    if any(command.piped or command.process_substitution for command in line.commands):
        return None
    *changes_of_directory, printing = [command.words for command in line.commands]
    directory = root
    for words in changes_of_directory:
        if words[0] != "cd" or len(words) != 2:
            return None
        directory = os.path.normpath(os.path.join(directory, words[1].replace("~", root, 1)))
    file, before, last, from_end = file_and_range(printing) or (None, 0, None, None)
    if not file or file.startswith("-") or re.search(r"[*?\[{~]", file):
        return None
    path = os.path.normpath(os.path.join(directory, file))
    if not path.startswith(root + "/") or not os.path.isfile(path):
        return None
    total = count_lines(path)
    if total is None:
        return None
    if from_end is not None:
        before = max(0, total - from_end)
    return FileLines(os.path.relpath(path, root), before, min(last or total, total), total)


def file_and_range(words):
    """-> (file, lines above the first printed one, the last printed line if it is given, lines counted from the end
    if they are); None if the command is not one of the four."""
    program, arguments = words[0], words[1:]
    if program == "cat" and len(arguments) == 1:
        return arguments[0], 0, None, None
    if program == "sed" and len(arguments) == 3 and arguments[0] == "-n":
        span = re.fullmatch(r"(\d+)(?:,(\d+|\$))?p", arguments[1])
        if span:
            first, last = span.group(1), span.group(2) or span.group(1)
            return arguments[2], int(first) - 1, None if last == "$" else int(last), None
    if program in ("head", "tail"):
        count = "10"
        if len(arguments) >= 2 and arguments[0] == "-n":
            count, arguments = arguments[1], arguments[2:]
        elif arguments and re.fullmatch(r"-n?\+?\d+", arguments[0]):
            count, arguments = arguments[0].lstrip("-n"), arguments[1:]
        if len(arguments) == 1 and re.fullmatch(r"\+?\d+", count):
            if program == "head":
                return arguments[0], 0, None, None
            if count.startswith("+"):
                return arguments[0], int(count[1:]) - 1, None, None
            return arguments[0], 0, None, int(count)
    return None


def count_lines(path):
    """-> the number of lines; None for a file too big to count."""
    lines, size, last_byte = 0, 0, b""
    with open(path, "rb") as file:
        while chunk := file.read(1 << 20):
            size += len(chunk)
            if size > COUNTED_BYTES:
                return None
            lines += chunk.count(b"\n")
            last_byte = chunk[-1:]
    return lines + (1 if size and last_byte != b"\n" else 0)
