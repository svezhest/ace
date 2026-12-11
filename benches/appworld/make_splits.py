"""Writes splits.json from AppWorld's dataset files: train = AppWorld's train, val = its dev, test = its
test_normal. test_challenge is not listed: it is never run.

    python3 benches/appworld/make_splits.py        AppWorld is in $APPWORLD_DIR, or ~/Projects/appworld"""
import json
import os
from pathlib import Path

DATASETS = Path(os.environ.get("APPWORLD_DIR") or Path.home() / "Projects" / "appworld") / "data" / "datasets"
NOTE = ("train = AppWorld train (material: random tasks); val = AppWorld dev; test = AppWorld test_normal; "
        "test_challenge is not used at all (not listed).")


def tasks(dataset):
    return [line.strip() for line in (DATASETS / f"{dataset}.txt").read_text().splitlines() if line.strip()]


def main():
    train, val, test, never_run = tasks("train"), tasks("dev"), tasks("test_normal"), tasks("test_challenge")
    listed = train + val + test
    assert len(set(listed)) == len(listed) and not set(listed) & set(never_run)
    splits = {"_note": NOTE, "train": train, "val": val, "test": test}
    Path(__file__).with_name("splits.json").write_text(json.dumps(splits, indent=0) + "\n")
    print({name: len(of_split) for name, of_split in splits.items() if name != "_note"})


if __name__ == "__main__":
    main()
