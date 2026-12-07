"""Runs a harness on AppWorld tasks.

    benches/appworld/.venv/bin/python benches/appworld/runner/run.py --view VIEW --out OUT --tag TAG --stand STAND

AppWorld itself (its repository with the data and its own venv) is in $APPWORLD_DIR, or ~/Projects/appworld.
Every episode has an AppWorld process of its own (env_server.py): OUT/env/ keeps what the processes print,
OUT/appworld/ what AppWorld writes."""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

RUNNER = Path(__file__).resolve().parent
sys.path.insert(0, str(RUNNER.parent.parent.parent))
from benches.appworld.runner.events import Recorder, events, honest  # noqa: E402
from benches.appworld.runner.llm import Client  # noqa: E402
from benches.common import runner  # noqa: E402
from benches.common.episode import harness_of, how_it_ended, result, run_harness  # noqa: E402

APPWORLD = Path(os.environ.get("APPWORLD_DIR") or Path.home() / "Projects" / "appworld")
START_SECONDS = 300


class Benchmark:
    """The AppWorld process of one episode."""

    def __init__(self, task, experiment, root, log_path):
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        self.log = open(log_path, "w")
        self.process = subprocess.Popen(
            [str(APPWORLD / ".venv" / "bin" / "python"), str(RUNNER / "env_server.py"), "--task-id", task,
             "--experiment", experiment, "--port", str(port)], cwd=root, stdout=self.log, stderr=subprocess.STDOUT,
            env=dict(os.environ, APPWORLD_ROOT=root, PYTHONDONTWRITEBYTECODE="1",
                     PYTHONHASHSEED="0"))  # the order a set is printed in by the task's code: the same in every run
        deadline = time.time() + START_SECONDS
        while True:
            try:
                self.post("/ready", timeout=5)
                break
            except Exception:
                if self.process.poll() is not None or time.time() > deadline:
                    self.close()
                    raise RuntimeError(f"AppWorld did not start, see {log_path}")
                time.sleep(0.5)

    def post(self, path, payload=None, timeout=900):
        data = None if payload is None else json.dumps(payload).encode()
        with urllib.request.urlopen(urllib.request.Request(self.url + path, data=data), timeout=timeout) as response:
            return json.loads(response.read())

    def evaluation(self):
        """AppWorld's own evaluation of the task; ends the process."""
        return self.post("/finish", {})

    def close(self):
        if self.process.poll() is None:
            try:
                self.process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.log.close()


def play(job):
    bridge, harness = harness_of(job["src"])
    started = time.time()
    llm = Client(job["gen"], job["wall_limit"])
    benchmark = Benchmark(job["task"], job["experiment"], job["appworld_root"], job["env_log"])
    try:
        episode = bridge.Episode(benchmark.url)
        recorder = Recorder(episode, llm)
        conversation, reason, detail = run_harness(harness, bridge, episode, llm)
        evaluation = benchmark.evaluation()
    finally:
        benchmark.close()
    is_honest = honest(recorder.codes(), llm.outputs)
    if not is_honest:
        reason, detail = "harness error", "code run by the benchmark is not from a model reply"
    elif evaluation["success"]:
        reason = "success"
    elif episode.end and episode.end["reason"] == "finished":
        reason = "wrong result"
    elif reason is None:
        reason = how_it_ended(episode.end)
    return result(job, started, llm, conversation, reason, detail, episode, is_honest,
                  events(conversation, recorder, episode.end, job["src"], llm.outputs, llm.requests),
                  evaluation=evaluation)


def appworld_root(out):
    return out / "appworld"


def prepare(out):
    (out / "env").mkdir()
    appworld_root(out).mkdir()
    (appworld_root(out) / "data").symlink_to(APPWORLD / "data")


def episode_files(out, run):
    return {"experiment": f"run_{run}", "appworld_root": str(appworld_root(out)),
            "env_log": str(out / "env" / f"run_{run}.log")}


if __name__ == "__main__":
    runner.main("appworld", play, prepare=prepare, job_fields=episode_files)
