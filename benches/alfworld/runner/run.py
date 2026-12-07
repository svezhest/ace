"""Runs a harness on ALFWorld games.

    benches/alfworld/.venv/bin/python benches/alfworld/runner/run.py --view VIEW --out OUT --tag TAG --stand STAND

The game files of the splits are in $ALFWORLD_DATA, or benches/alfworld/data/alfworld."""
import os
import sys
from pathlib import Path

BENCH = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BENCH.parent.parent))
from benches.common import runner  # noqa: E402

DATA = Path(os.environ.get("ALFWORLD_DATA") or BENCH / "data" / "alfworld")


def play(job):
    from benches.alfworld.task import fixture
    from benches.common.reply import episode
    return episode.play(job, fixture.Task(job["task"], str(DATA)))


if __name__ == "__main__":
    runner.main("alfworld", play)
