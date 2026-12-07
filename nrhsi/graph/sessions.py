"""Roles run as processes of their own; a session leaves its result in the last record of its log."""
import json
import os
import subprocess
import sys

from nrhsi import ROOT
from nrhsi.agents.multistep import NOT_THE_MODELS_WORK, log_path

ATTEMPTS = 2


class SessionKeepsFailing(Exception):
    pass


def end_record_in(path):
    if not os.path.exists(path):
        return None
    lines = open(path).read().splitlines()
    last = json.loads(lines[-1]) if lines else {}
    return last if last.get("type") == "end" else None


def run(role, home, tag, arguments, log, before_start):
    path, output_path = log_path(home, tag), f"{home}/{tag}.out"
    for attempt in range(1, ATTEMPTS + 1):
        end = end_record_in(path)
        if end is None:
            before_start()
            os.makedirs(home, exist_ok=True)
            with open(output_path, "w") as output:
                subprocess.run([sys.executable, "-m", f"nrhsi.agents.{role}", "--home", home, "--tag", tag, *arguments],
                               cwd=ROOT, stdout=output, stderr=subprocess.STDOUT)
            end = end_record_in(path)
        why = "the session left no end record" if end is None else end["reason"]
        ended_by_the_models_work = end is not None and not why.startswith(NOT_THE_MODELS_WORK)
        if ended_by_the_models_work:
            return end
        log(f"  ERROR {role} {tag}, attempt {attempt}: {why} — see {output_path}.broken{attempt}")
        for leftover in (path, output_path):
            if os.path.exists(leftover):
                os.replace(leftover, f"{leftover}.broken{attempt}")
    raise SessionKeepsFailing(f"{role} {tag}: {why}")
