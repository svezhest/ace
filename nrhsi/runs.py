"""The program `runs` (nrhsi/sandbox/programs/runs) describes itself: its tool schema, prompt line and README part
come from it."""
import json
import os
import shlex
import subprocess
import types

from nrhsi.sandbox import PROGRAMS, PYTHON, RUNS

SOURCE = os.path.join(PROGRAMS, "runs")
program = types.ModuleType("runs")
exec(compile(open(SOURCE).read(), SOURCE, "exec"), program.__dict__)

tool_schema, prompt_line, readme, tool_call = program.tool_schema, program.prompt_line, program.readme, program.tool_call
single_values_as_lists = program.single_values_as_lists


def results(view):
    return program.read_results(f"{view}/logs")


def events_in(view, run):
    return len(program.log_lines(f"{view}/logs", run))


def as_command_line(arguments):
    return "runs --call " + shlex.quote(json.dumps(arguments, ensure_ascii=False))


def printed(view, *arguments):
    env = {"PATH": "/usr/bin:/bin", "LANG": "en_US.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run([PYTHON, RUNS, *arguments], cwd=view, env=env, capture_output=True, text=True, check=True)
    return done.stdout.rstrip("\n")
