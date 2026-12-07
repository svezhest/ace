"""Splits a command line into its simple commands the way bash reads it: quotes, substitutions, redirects, pipes,
[[ ]], case, function definitions, here-documents. What bash would do and this cannot follow is refused."""
import os
import re
import shutil
from dataclasses import dataclass, field

from nrhsi.sandbox.paths import SEARCH_PATH
from nrhsi.sandbox.rules import SCRATCH, Denied, a_tool_not_a_program, read_only
from nrhsi.sandbox.utilities import KEYWORDS, SHELL_NAMES, WRITING_PROGRAMS

MAX_NESTING = 100
WORD_END = " \t\n;|&()<>"
REDIRECT = re.compile(r"(&>>?|>>?&?|<&?)\s*([^\s|;&<>()]*)")
FUNCTION = re.compile(r"function[ \t]+([A-Za-z_]\w*)(?:[ \t]*\([ \t]*\))?|([A-Za-z_]\w*)[ \t]*\([ \t]*\)")
HEREDOC = re.compile(r"<<(-?)[ \t]*(?:'([A-Za-z_][\w.-]*)'|\"([A-Za-z_][\w.-]*)\"|(\\?)([A-Za-z_][\w.-]*))")
HEREDOC_VARIABLE = "__H"
SUBSTITUTED, ARITHMETIC = "X", "0"    # what stands in a command's text for $(...), `...`, <(...) and for $((...))

SUBSTITUTION_IN_EXPANSION = ("command substitution inside ${...} or $((...)) is not supported; "
                             "assign it to a variable first: v=$(...)")
SUBSTITUTION_IN_CASE = "command substitution in a case pattern is not supported; assign it to a variable first: v=$(...)"


@dataclass
class Command:
    """A simple command. In `text` every $(...), `...` and <(...) is SUBSTITUTED and every $((...)) is ARITHMETIC: what
    they run is a command of its own, found before this one. ((...)) as a command is ":", a redirect is a space."""
    text: str = ""
    piped: bool = False                 # reads what the command before it prints
    process_substitution: bool = False  # has an argument <(...)
    input_redirected: bool = False      # has < FILE or a here-document
    backticks: str = None               # the text between the backticks the command stands in
    function: str = None                # the name, if this is the head of a function definition
    words: list = None                  # the program and its arguments, once the command is checked


@dataclass
class Found:
    """What scanning a line gives; a substitution adds to the same lists."""
    commands: list = field(default_factory=list)
    pipes_with_stderr: list = field(default_factory=list)     # where each |& stands
    scratch_from_root: list = field(default_factory=list)     # where each redirect target /scratch/... stands


class Heredocs:
    """The here-documents of a line: each << with its word, then the text up to that word on the lines below."""

    def __init__(self):
        self.operators = []     # (start, end, number) of each <<WORD
        self.waiting = []       # (word, tabs stripped, quoted, number): the text has not been met yet
        self.texts = {}         # number -> text; None if empty
        self.bodies = []        # (start, end) of the lines taken by the texts

    def open(self, operator, start):
        number = len(self.operators) + 1
        dash, single, double, backslash, bare = operator.groups()
        self.operators.append((start, operator.end(), number))
        self.waiting.append((single or double or bare, dash == "-", bool(single or double or backslash), number))

    def read_texts(self, line, start):
        """Takes the text of every waiting here-document from the lines at `start` -> where the texts end."""
        at = start
        for word, tabs_stripped, quoted, number in self.waiting:
            lines = []
            while at < len(line):
                end = line.find("\n", at)
                end = len(line) if end < 0 else end
                text = line[at:end].lstrip("\t") if tabs_stripped else line[at:end]
                at = end + 1
                if text.rstrip() == word:
                    break
                lines.append(text)
            body = "\n".join(lines) if lines else None
            if body is not None and not quoted and re.search(r"[$`\\]", body):
                raise Denied(f"the here-document delimiter {word} is unquoted, so bash would expand $, ` and \\ in its "
                             f"text; quote it: <<'{word}'")
            self.texts[number] = body
        self.waiting = []
        at = min(at, len(line))
        self.bodies.append((start, at))
        return at


def lift_heredocs(line, rules):
    """-> (the line with every here-document read from a variable instead, {variable: text}).
    bash keeps a here-document in a temporary file, and nothing can be written here."""
    if "<<" not in line:
        return line, {}
    heredocs = Heredocs()
    Scanner(line, rules, Found(), heredocs).scan()
    if heredocs.waiting:
        heredocs.read_texts(line, len(line))
    if not heredocs.operators:
        return line, {}
    replacements = [(start, end, "") for start, end in heredocs.bodies]
    for start, end, number in heredocs.operators:
        from_variable = f"< <(printf '%s\\n' \"${HEREDOC_VARIABLE}{number}\")"
        replacements.append((start, end, "</dev/null" if heredocs.texts[number] is None else from_variable))
    lifted, copied = [], 0
    for start, end, replacement in sorted(replacements):
        lifted.append(line[copied:start] + replacement)
        copied = end
    lifted.append(line[copied:])
    variables = {f"{HEREDOC_VARIABLE}{number}": text for number, text in heredocs.texts.items() if text is not None}
    return "".join(lifted), variables


class Scanner:
    """Reads a line, or the inside of one $(...), `...` or <(...), and adds its commands to `found`."""

    def __init__(self, line, rules, found, heredocs=None, depth=0):
        if depth > MAX_NESTING:
            raise Denied(f"command substitutions are nested more than {MAX_NESTING} levels deep")
        self.line, self.rules, self.found, self.heredocs, self.depth = line, rules, found, heredocs, depth
        self.at = 0
        self.pieces = []            # the text of the command being read
        self.command = Command()    # … and what is known about it
        self.in_test = False        # inside [[ ]]
        self.case_depth = 0
        self.in_case_head = False   # between `case` and `in`
        self.at_case_pattern = False

    def scan(self, start=0, close=None):
        """Reads from `start` to `close`, or to the end of the line without one -> the position after it."""
        self.at = start
        while self.at < len(self.line):
            if self.at_case_pattern:
                self.case_pattern()
            elif self.case_head_ends():
                self.enter_case_body()
            elif self.closes(close):
                self.end_command()
                return self.at + len(close)
            else:
                self.step()
        if close:
            raise Denied(f"unbalanced '{'$(' if close == ')' else close}'")
        if self.in_test:
            raise Denied("unbalanced '[['")
        if self.case_depth or self.in_case_head:
            raise Denied("unbalanced 'case': it must end with esac")
        self.end_command()
        return self.at

    def closes(self, close):
        if not close or self.in_test or not self.starts(close):
            return False
        return not (close == ")" and self.case_depth)    # in a case that ")" ends a pattern

    def step(self):
        line, at, char = self.line, self.at, self.line[self.at]
        if char == "\\":
            self.keep(2)
        elif char == "'":
            self.single_quotes()
        elif char == '"':
            self.double_quotes()
        elif self.starts("$(("):
            self.replace(ARITHMETIC, arithmetic_end(line, at + 1))
        elif self.starts("$("):
            self.replace(SUBSTITUTED, self.inside(at + 2, ")"))
        elif char == "`":
            self.replace(SUBSTITUTED, self.inside_backticks(at + 1))
        elif self.starts("${"):
            self.parameter_expansion()
        elif self.in_test and self.starts("]]"):
            self.in_test = False
            self.keep(2)
        elif self.in_test and (self.starts("&&") or self.starts("||")):
            self.keep(2)
        elif self.in_test and char in "<>()|":
            self.keep(1)
        elif self.starts("[[") and self.at_command_start() and line[at + 2:at + 3] in (" ", "\t", "\n"):
            self.in_test = True
            self.keep(2)
        elif self.starts("((") and self.at_command_start():
            self.replace(":", arithmetic_end(line, at))
        elif self.starts("<<<"):
            raise Denied("here-strings (<<<) are not supported (bash needs a temporary file for them); "
                         "pipe the text instead: printf '%s\\n' TEXT | ...")
        elif self.starts("<<"):
            self.heredoc()
        elif self.starts("<("):
            self.command.process_substitution = True
            self.replace(SUBSTITUTED, self.inside(at + 2, ")"))
        elif self.starts(">("):
            raise Denied("output process substitution >(...) is not supported; use a pipe")
        elif char in "<>" or self.starts("&>"):
            self.redirect()
        elif self.case_depth and (self.starts(";;") or self.starts(";&")):
            self.end_command()
            self.at += 3 if self.starts(";;&") else 2
            self.at_case_pattern = True
        elif self.case_depth and self.at_command_start() and self.word_here("esac"):
            self.end_command()
            self.case_depth -= 1
            self.at += 4
        elif not self.in_case_head and self.at_command_start() and self.word_here("case"):
            self.in_case_head = True
            self.keep(4)
        elif self.at_command_start() and self.function_here():
            self.function_definition()
        elif char == "#" and (at == 0 or line[at - 1] in " \t\n;|&("):
            end = line.find("\n", at)
            self.at = len(line) if end < 0 else end
        elif self.starts("&&") or self.starts("||"):
            self.end_command()
            self.at += 2
        elif self.starts("|&"):
            self.found.pipes_with_stderr.append(at)
            self.end_command(piped_next=True)
            self.at += 2
        elif char == "&":
            raise Denied("background jobs ('&') are not allowed")
        elif char == "|":
            self.end_command(piped_next=True)
            self.at += 1
        elif char == "(":
            self.end_command(piped_next=self.command.piped)
            self.at += 1
        elif char == "\n" and self.heredocs is not None and self.heredocs.waiting:
            self.heredoc_texts()
        elif char in ";\n)":
            self.end_command()
            self.at += 1
        else:
            self.keep(1)

    # ---- the text of the command

    def starts(self, text):
        return self.line.startswith(text, self.at)

    def keep(self, length):
        self.pieces.append(self.line[self.at:self.at + length])
        self.at += length

    def replace(self, piece, end):
        self.pieces.append(piece)
        self.at = end

    def end_command(self, piped_next=False):
        self.command.text = "".join(self.pieces)
        self.found.commands.append(self.command)
        self.pieces = []
        self.command = Command(piped=piped_next)

    def at_command_start(self):
        """Nothing of the command has been read yet but keywords such as `if` or `then`."""
        return all(word in KEYWORDS for word in "".join(self.pieces).split())

    def word_here(self, word):
        line, at, end = self.line, self.at, self.at + len(word)
        return self.starts(word) and (end == len(line) or line[end] in WORD_END) and (at == 0 or line[at - 1] in WORD_END)

    # ---- quotes and substitutions

    def single_quotes(self):
        end = self.line.find("'", self.at + 1)
        if end < 0:
            raise Denied("unbalanced quotes")
        self.keep(end + 1 - self.at)

    def double_quotes(self):
        line, at, inside = self.line, self.at + 1, ['"']
        while True:
            if at >= len(line):
                raise Denied("unbalanced quotes")
            if line[at] == "\\":
                inside.append(line[at:at + 2])
                at += 2
            elif line[at] == '"':
                break
            elif line.startswith("$((", at):
                at = arithmetic_end(line, at + 1)
                inside.append(ARITHMETIC)
            elif line.startswith("$(", at):
                at = self.inside(at + 2, ")")
                inside.append(SUBSTITUTED)
            elif line[at] == "`":
                at = self.inside_backticks(at + 1)
                inside.append(SUBSTITUTED)
            else:
                inside.append(line[at])
                at += 1
        self.replace("".join(inside) + '"', at + 1)

    def inside(self, start, close):
        """Reads a substitution that begins at `start` -> the position after its `close`."""
        return Scanner(self.line, self.rules, self.found, self.heredocs, self.depth + 1).scan(start, close)

    def inside_backticks(self, start):
        already_found = len(self.found.commands)
        end = self.inside(start, "`")
        for command in self.found.commands[already_found:]:
            if command.backticks is None:
                command.backticks = self.line[start:end - 1]
        return end

    def parameter_expansion(self):
        end = self.line.find("}", self.at)
        if end < 0:
            raise Denied("unbalanced ${")
        if "$(" in self.line[self.at:end] or "`" in self.line[self.at:end]:
            raise Denied(SUBSTITUTION_IN_EXPANSION)
        self.keep(end + 1 - self.at)

    # ---- redirects and here-documents

    def redirect(self):
        pieces = self.pieces
        if pieces and pieces[-1].isdigit() and (len(pieces) < 2 or pieces[-2].isspace()):
            pieces.pop()    # the number of the descriptor: 2>
        found = REDIRECT.match(self.line, self.at)
        operator, target = found.groups()
        if operator == "<" and not target and self.line.startswith("<(", found.end()):
            self.command.input_redirected = True
            self.replace(" ", self.inside(found.end() + 2, ")"))
            return
        if operator.startswith("<"):
            self.command.input_redirected = True
        elif target == "/dev/null" or operator.endswith("&") and target.isdigit():
            pass
        elif self.rules.scratch and in_scratch(target):
            if target.strip("'\"").startswith("/"):
                self.found.scratch_from_root.append(found.start(2))
        else:
            raise Denied(f"'{operator}{target}': {read_only(self.rules)}")
        self.replace(" ", found.end())

    def heredoc(self):
        if self.heredocs is None:
            raise Denied("here-documents (<<) are not supported here")
        if self.depth:
            raise Denied("here-documents (<<) are not supported inside $(...) or `...`")
        operator = HEREDOC.match(self.line, self.at)
        if not operator:
            raise Denied("a here-document needs a word after <<, e.g. <<'EOF'")
        self.heredocs.open(operator, self.at)
        self.command.input_redirected = True
        self.replace(" ", operator.end())

    def heredoc_texts(self):
        if self.depth:
            raise Denied("a line break inside $(...) or `...` follows a here-document (<<) on the same line")
        self.end_command()
        self.at = self.heredocs.read_texts(self.line, self.at + 1)

    # ---- case and functions

    def case_head_ends(self):
        if not self.in_case_head or self.line[self.at] not in " \t\n;":
            return False
        words = "".join(self.pieces).split()
        return len(words) >= 3 and words[-1] == "in"

    def enter_case_body(self):
        self.end_command()
        self.in_case_head, self.at_case_pattern, self.case_depth = False, True, self.case_depth + 1
        self.at += 1

    def case_pattern(self):
        if self.line[self.at] in " \t\n":
            self.at += 1
        elif self.word_here("esac"):
            self.at_case_pattern, self.case_depth = False, self.case_depth - 1
            self.at += 4
        else:
            self.at = case_pattern_end(self.line, self.at)
            self.at_case_pattern = False

    def function_here(self):
        return FUNCTION.match(self.line, self.at) and (self.at == 0 or self.line[self.at - 1] in WORD_END)

    def function_definition(self):
        head = FUNCTION.match(self.line, self.at)
        name = head.group(1) or head.group(2)
        refuse_function_name(name, self.rules)
        self.end_command()
        self.found.commands.append(Command(function=name))
        self.at = head.end()


def arithmetic_end(line, start):
    """`start` is at the "((" of $((...)) or ((...)) -> the position after its "))"."""
    end = line.find("))", start)
    if end < 0:
        raise Denied("unbalanced $((")
    if "$(" in line[start + 2:end] or "`" in line[start + 2:end]:
        raise Denied(SUBSTITUTION_IN_EXPANSION)
    return end + 2


def case_pattern_end(line, at):
    """-> the position after the ")" that ends the pattern at `at`."""
    if line[at] == "(":
        at += 1
    while at < len(line):
        char = line[at]
        if char == "\\":
            at += 2
        elif char == "'":
            end = line.find("'", at + 1)
            if end < 0:
                raise Denied("unbalanced quotes")
            at = end + 1
        elif char == '"':
            at += 1
            while at < len(line) and line[at] != '"':
                if line[at] == "`" or line.startswith("$(", at):
                    raise Denied(SUBSTITUTION_IN_CASE)
                at += 2 if line[at] == "\\" else 1
            if at >= len(line):
                raise Denied("unbalanced quotes")
            at += 1
        elif char == "`" or line.startswith("$(", at):
            raise Denied(SUBSTITUTION_IN_CASE)
        elif char == ")":
            return at + 1
        elif char in ";&<>":
            break
        else:
            at += 1
    raise Denied("a case pattern must end with ')', e.g. case \"$x\" in a*) echo yes;; *) echo no;; esac")


def in_scratch(target):
    """Whether the redirect target is a file in scratch/, written from the directory or as /scratch/..."""
    path = target.strip("'\"")
    if not path or "$" in path or "`" in path:
        return False
    parts = os.path.normpath(path).split("/")
    if path.startswith("/"):
        parts = parts[1:]
    else:
        while parts and parts[0] == "..":    # the directory is "/": there is nothing above it
            parts = parts[1:]
    return len(parts) >= 2 and parts[0] == SCRATCH


def refuse_function_name(name, rules):
    if name in rules.tools:
        raise Denied(a_tool_not_a_program(name, rules))
    if (name in rules.programs or name in WRITING_PROGRAMS or name in SHELL_NAMES
            or shutil.which(name, path=SEARCH_PATH)):
        raise Denied(f"a function cannot be named '{name}' here: that name is already a program or a shell command; "
                     "choose another name")
