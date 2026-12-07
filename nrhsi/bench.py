"""A benchmark the method runs on: benches/NAME/ (docs/add-bench.md says what goes there)."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from nrhsi import ROOT

BENCHES = Path(ROOT) / "benches"
TEMPLATE = BENCHES / "common" / "template"


def names():
    return sorted(folder.name for folder in BENCHES.iterdir() if (folder / "bench.json").exists())


class Bench:
    def __init__(self, name):
        self.name, self.folder = name, BENCHES / name
        self.task_protocol = json.loads((self.folder / "bench.json").read_text())["task_protocol"]

    def is_bench_of(self, harness):
        with tempfile.TemporaryDirectory() as folder:
            self.start_harness(f"{folder}/src")
            bridge, bridge_of_this_bench = Path(harness, "bridge.py"), Path(folder, "src", "bridge.py")
            return bridge.is_file() and bridge.read_text() == bridge_of_this_bench.read_text()

    @property
    def readme(self):
        return (self.folder / "README.md").read_text()

    def start_harness(self, src):
        src = Path(src)
        shutil.copytree(TEMPLATE, src)
        shared_by_task_protocol, of_this_bench = BENCHES / "common" / self.task_protocol / "start", self.folder / "start"
        for layer in (shared_by_task_protocol, of_this_bench):
            if layer.is_dir():
                apply_layer(src, layer)

    def run(self, view, out, tag, tasks, seed, workers, stand, output):
        subprocess.run([str(self.folder / ".venv/bin/python"), str(self.folder / "runner/run.py"), "--view", view,
                        "--out", out, "--tag", tag, "--split", "train", "--n", str(tasks), "--seed", str(seed),
                        "--workers", str(workers), "--stand", stand],
                       stdout=output, stderr=subprocess.STDOUT, check=True)


def apply_layer(src, layer):
    subprocess.run(["patch", "-s", "-p1", "-d", str(src), "-i", str(layer / "harness.patch")], check=True)
    for added_file in sorted(layer.iterdir()):
        if added_file.name != "harness.patch":
            shutil.copy(added_file, src / added_file.name)
    assert not [file.name for file in src.iterdir() if file.suffix in (".orig", ".rej")]
