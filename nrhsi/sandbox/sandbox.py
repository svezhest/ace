"""A directory the model explores with a shell: listed programs only, nothing written outside scratch/, "/" is the directory."""
import os
import shutil
from dataclasses import dataclass

from nrhsi.sandbox import command, notes, process, profile
from nrhsi.sandbox.paths import BIN, SEARCH_PATH, SITE, interpreter
from nrhsi.sandbox.root import as_seen_inside, command_text, prelude
from nrhsi.sandbox.rules import SCRATCH, Denied, Rules
from nrhsi.sandbox.utilities import BASE_PROGRAMS

COMMAND_SECONDS = 20
STDERR_BYTES = 20_000
SCRATCH_BYTES = 64 * 2**20
SCRATCH_FILE_KB = 16384


@dataclass
class Output:
    shown: str              # what the model reads
    full: str               # the output before it was cut
    ran: bool
    ok: bool                # ran and ended in time
    truncated: bool = False


class Sandbox:
    """Runs the model's command lines in `root` under sandbox-exec."""

    def __init__(self, root, programs=(), scratch=False, tools=None):
        self.root = root
        self.programs = BASE_PROGRAMS | set(programs)
        self.scratch = os.path.join(root, SCRATCH) if scratch else None
        self.rules = Rules(frozenset(self.programs), bool(scratch), dict(tools or {}))
        self.python_home = interpreter()["home"]
        if self.scratch:
            os.makedirs(self.scratch, exist_ok=True)
        self.profile = profile.write(root, self.scratch, self.programs)

    def run(self, typed):
        try:
            line = command.read(typed, self.rules)
        except Denied as refusal:
            return Output(f"Error: {refusal}", f"Error: {refusal}", ran=False, ok=False)
        finished = process.run(self.script(line), self.profile, self.root, self.environment(line.variables),
                               COMMAND_SECONDS, notes.CAPTURED_BYTES, STDERR_BYTES)
        if finished.timed_out:
            text = (f"Error: the command did not end within {COMMAND_SECONDS}s and was stopped (a search over many "
                    "files, or a program that does not end). There is no timeout program here: every command "
                    f"is stopped after {COMMAND_SECONDS}s.")
            return Output(text, text, ran=True, ok=False)
        stdout = as_seen_inside(finished.stdout, self.root, self.python_home)
        stderr = notes.XARGS_BROKEN_PIPE.sub("", as_seen_inside(finished.stderr, self.root, self.python_home))
        full = stdout + (("\n[stderr]\n" + stderr) if stderr.strip() else "")
        if finished.exit_code and not full.strip():
            full = f"(no output, exit code {finished.exit_code})"
        elif not full:
            full = "(no output)"
        remarks = self.empty_scratch_if_too_big()
        remark = notes.nothing_to_read(line, printed_nothing=not stdout.strip())
        if remark:
            remarks.append(remark)
        if stderr.strip():
            remarks += notes.missing_log(stderr, self.root) + notes.not_on_this_machine(stderr)
        shown, truncated = notes.clip(full, line, self.root, finished.capped)
        if remarks:
            shown += "\n" + "\n".join(f"[note: {remark}]" for remark in remarks)
        return Output(shown, full, ran=True, ok=True, truncated=truncated)

    def script(self, line):
        """-> what bash runs: the functions that keep the programs inside the directory, then the command line."""
        return prelude(self.root, self.programs) + (f"ulimit -f {SCRATCH_FILE_KB}\n" if self.scratch else "") + command_text(line)

    def environment(self, variables):
        return {"PATH": SEARCH_PATH, "LANG": "en_US.UTF-8", "HOME": self.root, "PYTHONHASHSEED": "0",
                "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": SITE, "NRHSI_ROOT": self.root, "NRHSI_SYS": BIN,
                "RUNS_OUT_CHARS": str(notes.SHOWN_CHARS), **variables}

    def empty_scratch_if_too_big(self):
        """-> the remark about it, in a list. A file is capped by ulimit; the whole of scratch/ is capped here."""
        if not self.scratch:
            return []
        total = 0
        for folder, _, files in os.walk(self.scratch):
            for name in files:
                try:
                    total += os.lstat(os.path.join(folder, name)).st_size
                except OSError:
                    pass
        if total <= SCRATCH_BYTES:
            return []
        for name in os.listdir(self.scratch):
            path = os.path.join(self.scratch, name)
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                os.unlink(path)
        return [f"{SCRATCH}/ held {total // 2**20} MB, over the {SCRATCH_BYTES // 2**20} MB limit, and was emptied"]
