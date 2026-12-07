"""Roles run as processes of their own; a session leaves its result in the last record of its log."""
import json
import os
import subprocess
import sys

from nrhsi import ROOT
from nrhsi.agents.multistep import NOT_THE_MODELS_WORK, log_path

ATTEMPTS = 2


class RoleError(Exception):
    """A session failed for a reason that is not the model's work, twice: the graph stops with its state untouched,
    and a restart runs this session again."""


def end_of(path):
    """The last record of a finished session's log, or None."""
    if not os.path.exists(path):
        return None
    lines = open(path).read().splitlines()
    last = json.loads(lines[-1]) if lines else {}
    return last if last.get("type") == "end" else None


def run(role, home, tag, arguments, log, before_start):
    """Runs the session unless it is already finished -> its end record.
    `before_start` is called before every start of the process: it may raise to stop the graph there."""
    path, output_path = log_path(home, tag), f"{home}/{tag}.out"
    for attempt in range(1, ATTEMPTS + 1):
        end = end_of(path)
        if end is None:
            before_start()
            os.makedirs(home, exist_ok=True)
            with open(output_path, "w") as output:
                subprocess.run([sys.executable, "-m", f"nrhsi.agents.{role}", "--home", home, "--tag", tag, *arguments],
                               cwd=ROOT, stdout=output, stderr=subprocess.STDOUT)
            end = end_of(path)
        why = "the session left no end record" if end is None else end["reason"]
        if end is not None and not why.startswith(NOT_THE_MODELS_WORK):
            return end
        log(f"  ERROR {role} {tag}, attempt {attempt}: {why} — see {output_path}.broken{attempt}")
        for left in (path, output_path):
            if os.path.exists(left):
                os.replace(left, f"{left}.broken{attempt}")
    raise RoleError(f"{role} {tag}: {why}")
