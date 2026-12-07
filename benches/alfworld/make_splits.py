"""Writes splits.json: test = the test set of Harness-R1 (500 games, as published); train = the solvable games of
ALFWorld's train minus test; val = the solvable games of valid_seen; the valid_unseen games not in test are kept
aside, unused.

    python3 benches/alfworld/make_splits.py ALFWORLD_DATA HARNESS_R1_TEST_SET.json"""
import json
import os
import sys
from pathlib import Path

NOTE = ("splits.json: test = Harness-R1 test_set (500, as published); train = solvable official train minus test;\n"
        "val = solvable valid_seen; leftover valid_unseen not in test kept aside (unused).")


def solvable_games(data, split):
    games = []
    for folder, _, files in os.walk(os.path.join(data, "json_2.1.1", split)):
        game = os.path.join(folder, "game.tw-pddl")
        if "traj_data.json" in files and os.path.exists(game) and json.load(open(game)).get("solvable"):
            games.append(os.path.relpath(game, data))
    return sorted(games)


def main(data, harness_r1_test_set):
    test = json.load(open(harness_r1_test_set))["mixed"]
    train = [game for game in solvable_games(data, "train") if game not in set(test)]
    val = solvable_games(data, "valid_seen")
    aside = [game for game in solvable_games(data, "valid_unseen") if game not in set(test)]
    assert not set(train) & set(test) and not set(val) & set(test) and not set(train) & set(val)
    splits = {"_note": NOTE, "train": train, "val": val, "test": test, "unused_valid_unseen": aside}
    json.dump(splits, open(Path(__file__).with_name("splits.json"), "w"), indent=0)
    print({name: len(games) for name, games in splits.items() if name != "_note"})


if __name__ == "__main__":
    main(*sys.argv[1:])
