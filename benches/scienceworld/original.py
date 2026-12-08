"""Shows that the starting harness of ScienceWorld is the zero-shot agent of TALES.

    benches/scienceworld/.venv/bin/python benches/scienceworld/original.py [--games N]

TALES is fetched at its commit. Then
  1. src/starting_prompt.md is SYSTEM_PROMPT of TALES's agents/llm.py;
  2. on every game TALES itself and the starting harness play against the same scripted model. TALES is run by
     the command of its scripts/example_script.sh — benchmark.py with the zero-shot agent in conversation mode,
     100 steps a game, a context of 100 turns. What they ask the model is the same call by call, and the game
     ends the same: the highest score, the steps, the times the game started again.
The games are test variations of ScienceWorld, the only ones TALES plays at this commit. The model says SCRIPTS,
which the simulator's own solution of the game is put into. No model is called."""
import argparse
import ast
import json
import math
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

BENCH = Path(__file__).resolve().parent
sys.path.insert(0, str(BENCH.parent.parent))
from benches.common import runner  # noqa: E402
from benches.common.original import Original  # noqa: E402
from benches.common.scripted_model import ScriptedModel  # noqa: E402
from benches.scienceworld.runner import run as scienceworld_runner  # noqa: E402
from nrhsi.bench import Bench  # noqa: E402

TALES = ("https://github.com/microsoft/tale-suite", "fdbdf2beea278f62b73ae468de00316a480de77b")
AGENT = "agents/llm.py"
STEPS, CONTEXT_TURNS = 100, 100
GENERATION = {"model": "gpt-4.1-scripted", "temperature": 0.0, "max_tokens": 100, "seed": 202411061}
FAILS_THE_TASK = "focus on air"
SOLUTION = object()
SCRIPTS = {
    "never finishes": ["look around", "  open door to kitchen \n", "go to kitchen\nlook around", "", "\\help", "help",
                       {"role": "assistant", "content": None, "reasoning_content": "The inventory next."}, "inventory"],
    "solves": [SOLUTION],
    "fails, starts again and solves": ["look around", FAILS_THE_TASK, "look around\ninventory", SOLUTION],
}


def system_prompt_of(agent_file):
    assigned = next(node.value for node in ast.parse(agent_file).body
                    if isinstance(node, ast.Assign) and node.targets[0].id == "SYSTEM_PROMPT")
    return ast.literal_eval(assigned)


def solution_of(task):
    from scienceworld import ScienceWorldEnv
    name, variation = task.rsplit(":", 1)
    simulator = ScienceWorldEnv(name, envStepLimit=math.inf)
    simulator.load(name, int(variation), simplificationStr="", generateGoldPath=True)
    actions = simulator.get_gold_action_sequence()
    simulator.close()
    return actions


def lines_of(script, task):
    return [line for said in script for line in (solution_of(task) if said is SOLUTION else [said])]


def tales_plays(task, test_tasks, tales, model_url, out):
    name, variation = task.rsplit(":", 1)
    game = f"ScienceWorld{name.title().replace('-', '')}"
    variations = [other.rsplit(":", 1)[1] for other in test_tasks if other.rsplit(":", 1)[0] == name]
    (out / "llm").mkdir(parents=True)
    (out / "llm" / "extra-openai-models.yaml").write_text(
        f"- model_id: {GENERATION['model']}\n  model_name: {GENERATION['model']}\n  api_base: \"{model_url}\"\n")
    played = subprocess.run(
        [sys.executable, "benchmark.py", "zero-shot", "--conversation", "--llm", GENERATION["model"], "--envs", game,
         "--context-limit", str(CONTEXT_TURNS), "--nb-steps", str(STEPS), "--seed", str(GENERATION["seed"]),
         "--game-seed", str(variations.index(variation)), "--log-dir", str(out / "logs")],
        cwd=tales, capture_output=True, text=True,
        env=dict(os.environ, LLM_USER_PATH=str(out / "llm"), OPENAI_API_KEY="none", TALES_CACHE_HOME=str(out / "cache"),
                 PYTHONDONTWRITEBYTECODE="1"))
    summaries = list((out / "logs").glob(f"*/{game}/*.json"))
    if played.returncode or len(summaries) != 1:
        return {"error": (played.stderr or played.stdout)[-2000:]}
    summary = json.loads(summaries[0].read_text())
    if summary["status"] != "finished":
        return {"error": f"TALES: the game is {summary['status']}"}
    return {"highest score": summary["highscore"], "steps": summary["nb_steps"], "starts again": summary["nb_resets"]}


def starting_harness_plays(task, number, model_url, src):
    job = {"run": number, "task": task, "src": str(src), "wall_limit": 3600, "gen": {**GENERATION, "url": model_url}}
    meta = runner.episode_in_own_process(scienceworld_runner.play, job)["meta"]
    if "steps" not in meta:
        return {"error": meta.get("detail")}
    return {"highest score": meta["score"], "steps": meta["steps"], "starts again": meta["restarts"]}


def first_difference(original, ours):
    for call, (theirs, mine) in enumerate(zip(original, ours), 1):
        for name in sorted((set(theirs) | set(mine)) - {"messages"}):
            if theirs.get(name) != mine.get(name):
                return f"call {call}, {name}: {theirs.get(name)!r} and {mine.get(name)!r}"
        for at, (their_message, my_message) in enumerate(zip(theirs["messages"], mine["messages"])):
            if their_message != my_message:
                return f"call {call}, message {at}:\n      {json.dumps(their_message)[-300:]}\n      {json.dumps(my_message)[-300:]}"
        if len(theirs["messages"]) != len(mine["messages"]):
            return f"call {call}: {len(theirs['messages'])} and {len(mine['messages'])} messages"
    return None if len(original) == len(ours) else f"the model is called {len(original)} and {len(ours)} times"


def compare(number, task, script, test_tasks, tales, model, out):
    lines = lines_of(script, task)
    urls = {agent: model.url_for(f"{agent}-{number}", lines, repeat=SOLUTION not in script) for agent in ("original", "ours")}
    ended = {"original": tales_plays(task, test_tasks, tales, urls["original"], out / f"tales_{number}"),
             "ours": starting_harness_plays(task, number, urls["ours"], out / "src")}
    requests = {agent: model.requests_of(f"{agent}-{number}") for agent in urls}
    return {"calls": {agent: len(requests[agent]) for agent in urls},
            "asks_the_same": requests["original"] == requests["ours"],
            "first_difference": first_difference(requests["original"], requests["ours"]),
            "ends_the_same": ended["original"] == ended["ours"] and "error" not in ended["ours"],
            "end": ended["ours"], "errors": [end["error"] for end in ended.values() if "error" in end]}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--games", type=int, default=3, help="how many games, every one played with every script")
    given = parser.parse_args()

    tales = Original(*TALES)
    print(f"the original: {tales}")
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder)
        Bench("scienceworld").start_harness(out / "src")
        same_prompt = (out / "src" / "starting_prompt.md").read_text() == system_prompt_of(tales.file(AGENT))
        print(f"starting_prompt.md is SYSTEM_PROMPT of {AGENT}: {'the same text' if same_prompt else 'DIFFERENT'}")

        test_tasks = json.loads((BENCH / "splits.json").read_text())["test"]
        model, checkout, results = ScriptedModel(), tales.checked_out(), []
        games = [(task, name, script) for task in random.Random(0).sample(test_tasks, given.games)
                 for name, script in SCRIPTS.items()]
        for number, (task, name, script) in enumerate(games, 1):
            result = compare(number, task, script, test_tasks, checkout, model, out)
            results.append(result)
            print(f"{task:<45} {name:<31} calls {result['calls']['original']:>3} and {result['calls']['ours']:>3}   "
                  f"asks the model the same: {'yes' if result['asks_the_same'] else 'NO':<3}   "
                  f"ends the same: {'yes' if result['ends_the_same'] else 'NO':<3}   {result['end']}"
                  + "".join(f"\n    {error}" for error in result["errors"])
                  + (f"\n    {result['first_difference']}" if result["first_difference"] else ""), flush=True)

    equal = sum(result["asks_the_same"] and result["ends_the_same"] for result in results)
    calls = sum(result["calls"]["ours"] for result in results)
    print(f"{equal} of {len(results)} games are the same ({calls} calls of the model)")
    sys.exit(0 if same_prompt and results and equal == len(results) else 1)


if __name__ == "__main__":
    main()
