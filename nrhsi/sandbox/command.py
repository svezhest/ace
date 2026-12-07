"""Reads a command line before it runs: every command in it must be a listed program that only reads."""
import re
import shlex
from dataclasses import dataclass

from nrhsi.sandbox.rules import Denied, a_tool_not_a_program, read_only
from nrhsi.sandbox.syntax import SUBSTITUTED, Command, Found, Scanner, lift_heredocs
from nrhsi.sandbox.utilities import (BUILTINS, FIND_ACTIONS, FUNCTION_BUILTINS, KEYWORDS, WRITING_PROGRAMS,
                                     XARGS_OPTIONS_WITH_VALUE)

MAX_LENGTH = 8000


@dataclass
class Line:
    """A command line that may run."""
    typed: str
    text: str                   # what bash gets: the here-documents are read from `variables`
    variables: dict
    commands: list              # every command that runs a program, a function or a loop, with its words
    pipes_with_stderr: list     # where each |& stands in `text`
    scratch_from_root: list     # where each redirect target /scratch/... stands in `text`


def read(typed, rules):
    """-> Line; Denied says why the line does not run."""
    text, variables = lift_heredocs(typed, rules)
    if "\x00" in text:
        raise Denied("the command contains a NUL byte (\\x00); shell commands cannot contain it")
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise Denied("the command contains characters that are not valid UTF-8 (a lone surrogate); retype it") from None
    if len(text) > MAX_LENGTH:
        raise Denied(f"the command is {len(text)} characters long; the limit is {MAX_LENGTH}. Split it into shorter commands")
    found = Found()
    Scanner(text, rules, found).scan()
    return Line(typed, text, variables, checked(found.commands, rules), found.pipes_with_stderr, found.scratch_from_root)


def checked(commands, rules):
    """-> the commands that run something, each with its words; Denied if one of them may not run."""
    functions, running = set(), []
    for command in commands:
        if command.function:
            functions.add(command.function)
            continue
        try:
            words = shlex.split(command.text)
        except ValueError as problem:
            raise Denied(f"cannot parse: {problem}") from None
        while words and (words[0] in KEYWORDS or re.match(r"^[A-Za-z_]\w*=", words[0])):
            words = words[1:]
        if not words:
            continue
        command.words = words
        if words[0] == "case":
            if len(words) != 3 or words[2] != "in":
                raise Denied("case must look like: case \"$x\" in a*) echo yes;; *) echo no;; esac")
            continue
        running.append(command)
        if words[0] in functions or functions and words[0] in FUNCTION_BUILTINS:
            continue
        if words[0] == "for":
            if len(words) < 3 or not re.fullmatch(r"[A-Za-z_]\w*", words[1]) or words[2] != "in":
                raise Denied("loops must look like: for f in logs/*; do head -n 3 \"$f\"; done")
            continue
        refuse_unless_allowed(words, command, rules)
    return running


def refuse_unless_allowed(words, command, rules, by_xargs=False):
    program = words[0]
    if program in rules.tools:
        raise Denied(a_tool_not_a_program(program, rules))
    if program in WRITING_PROGRAMS:
        raise Denied(f"'{program}' writes files: {read_only(rules)}")
    if program not in rules.programs:
        raise Denied(not_a_program(program, None if by_xargs else command.backticks, rules))
    if program == "command" and not (len(words) > 2 and words[1] in ("-v", "-V")):
        raise Denied("command works here only as command -v NAME (where a program is)")
    if by_xargs and (program in BUILTINS or program == "xargs"):
        raise Denied(f"xargs can only run a program from the list, not '{program}'; "
                     "use a loop instead: ... | while read f; do ...; done")
    if program == "sed" and any(word.startswith(("-i", "-I", "--in-place")) for word in words[1:]):
        raise Denied(f"sed -i is not allowed: {read_only(rules)}")
    if program == "awk":
        refuse_awk_that_writes_or_runs(words)
    if program == "find" and FIND_ACTIONS & set(words):
        raise Denied("find actions like -exec/-delete are not allowed; pipe the file list into grep, head, xargs or a for loop")
    if program == "sort" and any(word == "-o" or word.startswith(("--output", "--compress")) for word in words):
        raise Denied(f"sort -o is not allowed: {read_only(rules)}")
    if program == "diff" and (command.process_substitution or command.piped and "-" in words[1:]
                              or any(word in ("-", "/dev/stdin") or word.startswith("/dev/fd/") for word in words[1:])):
        raise Denied("diff can only compare two files here (for piped input or <(...) it needs a temporary file, and "
                     "nothing can be written). To compare command outputs use comm: comm -3 <(cmd1 | sort) <(cmd2 | sort)")
    if program == "xargs":
        refuse_unless_allowed(command_of_xargs(words), Command(), rules, by_xargs=True)


def not_a_program(program, backticks, rules):
    if backticks is not None:
        text = " ".join(backticks.split())
        text = text if len(text) <= 60 else text[:57] + "..."
        return (f"bash runs the text between backticks as a command, also inside double quotes: here `{text}` would "
                f"run, and '{program}' is not a program from the list. Backticks are plain characters inside single "
                "quotes and in a here-document with a quoted word (python3 - <<'EOF' ... EOF).")
    if program == SUBSTITUTED:
        return ("the output of $(...) or `...` cannot be run as a command here; "
                "run the program by its name, e.g. cat FILE, not $(echo cat) FILE")
    return f"'{program}' is not allowed. Allowed programs: {', '.join(sorted(rules.programs))}"


def command_of_xargs(words):
    """-> the words xargs runs: what follows its options; echo if nothing does."""
    at = 1
    while at < len(words) and words[at].startswith("-") and len(words[at]) > 1:
        option = words[at]
        at += 1
        if option == "--":
            break
        for position, letter in enumerate(option[1:]):
            if letter in XARGS_OPTIONS_WITH_VALUE:
                if position == len(option) - 2:    # the value is the next word, not the rest of this one
                    at += 1
                break
    return words[at:] or ["echo"]


def refuse_awk_that_writes_or_runs(words):
    at = 1
    while at < len(words):
        option = words[at]
        if option == "--":
            at += 1
            break
        if option.startswith("-f"):
            raise Denied("awk -f (program from a file) is not allowed; give the program inline")
        if option in ("-F", "-v"):
            at += 2
        elif option.startswith("-") and len(option) > 1:
            at += 1
        else:
            break
    if at < len(words) and awk_writes_or_runs(words[at]):
        raise Denied("awk may only read and print (no system(), getline, or print/printf output to files or commands with > or |)")


def awk_writes_or_runs(program):
    """Whether the awk program calls system or getline, or sends what print or printf gives to a file or a command."""
    at, depth, in_print, print_depth, previous = 0, 0, False, 0, ""
    while at < len(program):
        char = program[at]
        if char == '"' or char == "/" and (previous == "" or previous in "(,~!{;&|?:\n"):    # a string or a regex
            end = at + 1
            while end < len(program) and program[end] != char:
                end += 2 if program[end] == "\\" else 1
            at, previous = end + 1, char
        elif char == "#":
            end = program.find("\n", at)
            at = len(program) if end < 0 else end
        elif char.isalpha() or char == "_":
            word = re.match(r"[A-Za-z_]\w*", program[at:]).group(0)
            if word in ("system", "getline"):
                return True
            if word in ("print", "printf"):
                in_print, print_depth = True, depth
            at, previous = at + len(word), "a"
        elif char in ">|" and in_print and depth == print_depth:
            if program[at:at + 2] != "||":
                return True
            at, previous = at + 2, "|"
        else:
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            elif char in "{};\n":
                in_print = False
            if not char.isspace():
                previous = char
            at += 1
    return False
