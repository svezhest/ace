"""The part of a runner that every benchmark shares: the tasks of a split, a process per episode, the logs.

A benchmark's runner/run.py calls main() with its play(job): one episode of the harness on one task
-> {"run", "ok", "reason", "events", "meta"}. play puts job["src"] first on the import path and imports the
harness from there. Runners are outside src/: the roles neither see nor edit them.

    OUT/src/                      the harness that ran
    OUT/logs/run_N.jsonl          the events of run N        } what the roles read
    OUT/logs/results.jsonl        {run, ok, reason} per run  }
    OUT/meta.jsonl, OUT/run.json  the task of every run, timings, tokens, the stand
    OUT/summary.json              {"ok", "n", "wall_sec"}"""
import argparse
import concurrent.futures
import hashlib
import json
import multiprocessing
import random
import shutil
import sys
import time
import traceback
from pathlib import Path

from nrhsi.stand import Stand

BENCHES = Path(__file__).resolve().parent.parent
WALL_LIMITS_BEFORE_THE_PROCESS_IS_KILLED = 2    # the wall limit is checked at a call of the model; a harness may never call it



def sample(tasks, n, seed):
    return random.Random(seed).sample(tasks, n)


def src_hash(src):
    digest = hashlib.sha256()
    for path in sorted(Path(src).glob("*")):
        if path.is_file():
            digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()[:16]


def in_episode_process(play, job, result_goes_to):
    sys.dont_write_bytecode = True
    try:
        result = play(job)
    except Exception:
        result = runner_error(job, traceback.format_exc())
    result_goes_to.send(result)


def episode_in_own_process(play, job):
    spawn = multiprocessing.get_context("spawn")
    result_comes_from, result_goes_to = spawn.Pipe(duplex=False)
    process = spawn.Process(target=in_episode_process, args=(play, job, result_goes_to))
    process.start()
    result_goes_to.close()
    longest_episode = job["wall_limit"] * WALL_LIMITS_BEFORE_THE_PROCESS_IS_KILLED
    try:
        if result_comes_from.poll(longest_episode):
            return result_comes_from.recv()
        process.kill()
        return runner_error(job, f"the episode did not end within {longest_episode}s and its process was killed")
    except EOFError:
        return runner_error(job, "the process of the episode ended without a result")
    finally:
        process.join()


def runner_error(job, detail):
    return {"run": job["run"], "ok": False, "reason": "runner error", "events": [],
            "meta": {"run": job["run"], "task": job["task"], "detail": detail}}


def main(bench, play, draw=sample, prepare=None, job_fields=None):
    splits = json.loads((BENCHES / bench / "splits.json").read_text())
    given = arguments(bench, splits)
    out = Path(given.out).resolve()
    if out.exists():
        sys.exit(f"{out} exists")
    tasks = draw(splits[given.split], given.n, given.seed)
    stand = Stand(given.stand)
    generation = stand.generation("executor", bench)

    out.mkdir(parents=True)
    shutil.copytree(Path(given.view).resolve() / "src", out / "src", ignore=shutil.ignore_patterns("__pycache__"))
    (out / "logs").mkdir()
    if prepare:
        prepare(out)
    info = {"tag": given.tag, "src_hash": src_hash(out / "src"), "split": given.split, "seed": given.seed, "n": len(tasks),
            "tasks": tasks, "workers": given.workers, "started": time.strftime("%Y-%m-%d %H:%M:%S"),
            "stand": stand.check_against_profile(["executor"]), "gen": generation}
    (out / "run.json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info), flush=True)

    jobs = [{"run": run, "task": task, "src": str(out / "src"), "gen": generation, "wall_limit": given.wall_limit,
             **(job_fields(out, run) if job_fields else {})} for run, task in enumerate(tasks, 1)]
    started = time.time()
    results = play_all(play, jobs, given.workers, out)
    with open(out / "logs" / "results.jsonl", "w") as f:
        for result in results:
            f.write(json.dumps({key: result[key] for key in ("run", "ok", "reason")}, ensure_ascii=False) + "\n")
    summary = {"ok": sum(result["ok"] for result in results), "n": len(results), "wall_sec": round(time.time() - started, 1)}
    (out / "summary.json").write_text(json.dumps(summary))
    print(json.dumps(summary), flush=True)


def arguments(bench, splits):
    parser = argparse.ArgumentParser(description=f"Runs the harness of VIEW/src on tasks of {bench}.")
    parser.add_argument("--view", required=True, help="the folder with src/")
    parser.add_argument("--out", required=True, help="the folder of the run; must not exist")
    parser.add_argument("--tag", required=True)
    parser.add_argument("--split", default="train", choices=[split for split in ("train", "val", "test") if split in splits])
    parser.add_argument("--allow-test", action="store_true", help="the test split is for the final measurement only")
    parser.add_argument("--n", type=int, default=8, help="tasks to run")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--workers", type=int, default=2, help="episodes at the same time")
    parser.add_argument("--stand", required=True, help="the stand profile (stands/NAME.json)")
    parser.add_argument("--wall-limit", type=int, default=3600, help="seconds per episode")
    given = parser.parse_args()
    if given.split == "test" and not given.allow_test:
        sys.exit("the test split is reserved for the final measurement (use --allow-test)")
    return given


def play_all(play, jobs, workers, out):
    results, started = [], time.time()
    with concurrent.futures.ThreadPoolExecutor(workers) as waiting_for_episodes:
        episodes = [waiting_for_episodes.submit(episode_in_own_process, play, job) for job in jobs]
        for episode in concurrent.futures.as_completed(episodes):
            results.append(episode.result())
            save_episode(out, results[-1], time.time() - started)
    return sorted(results, key=lambda result: result["run"])


def save_episode(out, result, seconds):
    with open(out / "logs" / f"run_{result['run']}.jsonl", "w") as f:
        for event in result["events"]:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
    with open(out / "meta.jsonl", "a") as f:
        f.write(json.dumps(result["meta"], ensure_ascii=False) + "\n")
    meta = result["meta"]
    print(f"[{seconds:7.0f}s] run {result['run']:3d} ok={result['ok']!s:5} {result['reason']:<18} "
          f"calls={meta.get('model_calls')} ctx={meta.get('max_prompt_tokens')} sec={meta.get('sec')}", flush=True)
