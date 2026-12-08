"""Runs a harness on ScienceWorld tasks.

    benches/scienceworld/.venv/bin/python benches/scienceworld/runner/run.py --view VIEW --out OUT --tag TAG --stand STAND

The tasks of a measurement are spread evenly over the task types."""
import random
import sys
import time
from pathlib import Path

BENCH = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BENCH.parent.parent))
from benches.common import runner  # noqa: E402
from benches.common.episode import bridge_and_harness_of, how_it_ended, record_of_episode, run_harness  # noqa: E402
from benches.common.text.events import Recorder, events  # noqa: E402
from benches.scienceworld.runner.llm import Client  # noqa: E402


def evenly_over_types(tasks, n, seed):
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
    from benches.scienceworld.task.game import Game
    bridge, harness = bridge_and_harness_of(job["src"])
    started = time.time()
    game = Game(job["task"])
    try:
        llm = Client(job["gen"], job["wall_limit"])
        episode = bridge.Episode(game)
        recorder = Recorder(episode, llm)
        conversation, reason, detail = run_harness(harness, episode, llm)
    finally:
        game.close()
    if game.won:
        reason = "success"
    elif reason is None:
        reason = how_it_ended(episode.end)
    return record_of_episode(job, started, llm, conversation, reason, detail, episode,
                             events(conversation, recorder, episode.end, job["src"], llm.outputs, llm.requests),
                             score=game.highscore, restarts=game.restarts)


if __name__ == "__main__":
    runner.main("scienceworld", play, draw=evenly_over_types)
