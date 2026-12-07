"""For the shell "/" is the directory of the session: a program gets the argument "/path" as "<root>/path", and what
it prints shows "<root>/path" as "/path"."""
import re

from nrhsi.git import GIT, NO_CONFIGURATION
from nrhsi.sandbox.paths import BIN, SITE
from nrhsi.sandbox.utilities import NO_PATH_ARGUMENTS, OPTIONS_WITH_PATH, OPTIONS_WITH_VALUE, PATTERN_FIRST

GIT_READ_ONLY = " ".join(f"{name}={value}" for name, value in {
    **NO_CONFIGURATION, "GIT_ATTR_NOSYSTEM": "1", "GIT_OPTIONAL_LOCKS": "0", "GIT_PAGER": "cat"}.items())

# The number of lines here is part of what the model reads: bash counts them in the line it names in a syntax error.
# __p PATH GLOB_DONE   adds PATH to __A as a path inside $__R: "/" is $__R, ".." does not leave it
# __m PATTERN_FIRST "OPTIONS WITH A VALUE" "OPTIONS WITH A PATH" ARGUMENTS...   fills __A with the arguments, paths mapped:
#     the argument after an option with a value stays as it is, the first one of a program that takes a pattern too
# cd stays inside $__R; command -v answers like which
PATH_ARGUMENTS = r"""__p(){ if [[ $1 == / || $1 == /. ]]; then __A+=("$__R")
  elif [[ $PWD == "$__R" && ( $1 == .. || $1 == ../* ) ]]; then local below=$1; while [[ $below == .. || $below == ../* ]]; do below=${below#..}; below=${below#/}; done; __A+=("$__R/$below")
  elif [[ $1 == /* && $1 != "$__R" && $1 != "$__R"/* && $1 != /dev/* ]]; then
    if [[ $2 == 0 && $1 == *[*?[]* ]]; then local matched=( $__R$1 ); if [[ -e ${matched[0]} ]]; then __A+=("${matched[@]}"); else __A+=("$__R$1"); fi; else __A+=("$__R$1"); fi
  else __A+=("$1"); fi; }
__m(){ local pattern_first=$1 with_value=" $2 " with_path=" $3 " argument pattern_seen=0 next=; shift 3; __A=(); for argument in "$@"; do
  if [[ $next == value ]]; then next=; __A+=("$argument"); continue; fi
  if [[ $next == path ]]; then next=; __p "$argument" 1; continue; fi
  if [[ $argument == -?* ]]; then __A+=("$argument")
    if [[ $with_value == *" $argument "* ]]; then next=value; elif [[ $with_path == *" $argument "* ]]; then next=path; fi
    if [[ $pattern_first == 1 && ( $argument == -e || $argument == --regexp ) ]]; then pattern_seen=1; next=value; elif [[ $pattern_first == 1 && ( $argument == -f || $argument == --file ) ]]; then pattern_seen=1; fi
    continue; fi
  if [[ $pattern_first == 1 && $pattern_seen == 0 ]]; then pattern_seen=1; __A+=("$argument"); continue; fi
  __p "$argument" 0; done; }
cd(){ local landed; if [[ $# == 0 ]]; then builtin cd "$__R"; return; fi; __m 0 "" "" "$@"; landed=$(builtin cd "${__A[@]}" 2>/dev/null && builtin pwd -P 2>/dev/null); if [[ $landed == "$__R" || $landed == "$__R"/* ]]; then builtin cd "${__A[@]}"; elif [[ ${__A[0]} == /* ]]; then builtin cd "${__A[@]}"; elif (builtin cd "${__A[@]}" 2>/dev/null); then builtin cd "$__R"; else builtin cd "${__A[@]}"; fi; }
command(){ if [[ $1 == -v || $1 == -V ]]; then shift; /usr/bin/which "$@"; else builtin command "$@"; fi; }
"""


def prelude(root, programs):
    """-> the shell functions put before a command line: one over each program that takes paths."""
    functions = []
    for program in sorted(programs - NO_PATH_ARGUMENTS):
        run = f"{GIT_READ_ONLY} {GIT}" if program == "git" else f"command {program}"
        functions.append(f'{program}(){{ __m {int(program in PATTERN_FIRST)} "{OPTIONS_WITH_VALUE.get(program, "")}" '
                         f'"{OPTIONS_WITH_PATH.get(program, "")}" "$@"; {run} "${{__A[@]}}"; }}')
    runs = 'runs(){ command python3 "$NRHSI_SYS/runs" "$@"; }\n' if "runs" in programs else ""
    return "__R='" + root.replace("'", "'\\''") + "'\n" + PATH_ARGUMENTS + "\n".join(functions) + "\n" + runs


def command_text(line):
    """-> the command line as bash gets it: |& spelled out (bash 3.2 has none), a redirect to /scratch/x led to
    scratch/x of the directory."""
    text = line.text
    changes = [(at, 2, " 2>&1 |") for at in line.pipes_with_stderr] + [(at, 0, '"$__R"') for at in line.scratch_from_root]
    for at, length, replacement in sorted(changes, reverse=True):
        text = text[:at] + replacement + text[at + length:]
    return text


def as_seen_inside(text, root, python_home):
    text = re.sub(r'  File "' + re.escape(SITE) + r'/sitecustomize\.py", line \d+, in \w+\n[^\n]*\n', "", text)
    text = re.sub(r"/bin/bash: line \d+: ", "bash: ", text)
    text = text.replace(BIN, "/usr/bin").replace(root + "/", "/").replace(root, "/")
    return text.replace(python_home, "/usr/local")
