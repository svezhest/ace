"""Runs a harness on ScienceWorld tasks.

    benches/scienceworld/.venv/bin/python benches/scienceworld/runner/run.py --view VIEW --out OUT --tag TAG --stand STAND

The tasks of a measurement are spread evenly over the task types."""
import random
import sys
from pathlib import Path

BENCH = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BENCH.parent.parent))
from benches.common import runner  # noqa: E402


def evenly_over_types(tasks, n, seed):
    """n of "<task type>:<variation>": the types in a random order, round after round, a random variation each time."""
    rng, variations = random.Random(seed), {}
    for task in tasks:
        variations.setdefault(task.rsplit(":", 1)[0], []).append(task)
    types, drawn = sorted(variations), []
    for of_type in variations.values():
        rng.shuffle(of_type)
    while len(drawn) < n and any(variations.values()):
        rng.shuffle(types)
        drawn += [variations[task_type].pop() for task_type in types if variations[task_type]]
    return drawn[:n]


def play(job):
    from benches.common.reply import episode
    from benches.scienceworld.task import fixture
    task = fixture.Task(job["task"])
    result = episode.play(job, task)
    result["meta"]["score"] = task.score
    return result


if __name__ == "__main__":
    runner.main("scienceworld", play, draw=evenly_over_types)
