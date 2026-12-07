"""Writes splits.json: the simulator's own split of task variations (train / dev / test), every task and variation
as "<task name>:<variation>".

    benches/scienceworld/.venv/bin/python benches/scienceworld/make_splits.py"""
import json
from pathlib import Path

from scienceworld import ScienceWorldEnv

NOTE = ("ScienceWorld's own split of variations: train = get_variations_train, val = get_variations_dev, "
        "test = get_variations_test; entries are '<task name>:<variation>'.")


def main():
    simulator = ScienceWorldEnv("")
    splits = {"_note": NOTE, "train": [], "val": [], "test": []}
    for task in sorted(simulator.get_task_names()):
        simulator.load(task, 0, "")
        for split, variations in (("train", simulator.get_variations_train()), ("val", simulator.get_variations_dev()),
                                  ("test", simulator.get_variations_test())):
            splits[split] += [f"{task}:{variation}" for variation in variations]
    simulator.close()
    Path(__file__).with_name("splits.json").write_text(json.dumps(splits, indent=0))
    print({name: len(of_split) for name, of_split in splits.items() if name != "_note"})


if __name__ == "__main__":
    main()
