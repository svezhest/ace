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

    def takes(self, harness):
        """Whether the folder is a harness of this benchmark: its bridge is the benchmark's own."""
        with tempfile.TemporaryDirectory() as folder:
            self.start_harness(f"{folder}/src")
            bridge, own = Path(harness, "bridge.py"), Path(folder, "src", "bridge.py")
            return bridge.is_file() and bridge.read_text() == own.read_text()

    @property
    def readme(self):
        """What a role reads about src/ and logs/ of a node."""
        return (self.folder / "README.md").read_text()

    def start_harness(self, src):
        """The harness a graph starts from: the common template, changed layer by layer — first by what the
        benchmarks with this task protocol share, then by the benchmark itself."""
        src = Path(src)
        shutil.copytree(TEMPLATE, src)
        for layer in (BENCHES / "common" / self.task_protocol / "start", self.folder / "start"):
            if layer.is_dir():
                change(src, layer)

    def run(self, view, out, tag, tasks, seed, workers, stand, output):
        """Runs `tasks` tasks of the train split on src/ of `view` -> `out`: src/, logs/, summary.json."""
        subprocess.run([str(self.folder / ".venv/bin/python"), str(self.folder / "runner/run.py"), "--view", view,
                        "--out", out, "--tag", tag, "--split", "train", "--n", str(tasks), "--seed", str(seed),
                        "--workers", str(workers), "--stand", stand],
                       stdout=output, stderr=subprocess.STDOUT, check=True)


def change(src, layer):
    """A layer is harness.patch, applied to src/, and the files it adds there."""
    subprocess.run(["patch", "-s", "-p1", "-d", str(src), "-i", str(layer / "harness.patch")], check=True)
    for file in sorted(layer.iterdir()):
        if file.name != "harness.patch":
            shutil.copy(file, src / file.name)
    assert not [file.name for file in src.iterdir() if file.suffix in (".orig", ".rej")]
