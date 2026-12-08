"""Shows that the starting harness of AppWorld is AppWorld's own ReAct agent.

    benches/appworld/.venv/bin/python benches/appworld/original.py [--tasks N] [--experiment FOLDER]

AppWorld's repository in $APPWORLD_DIR/repo has to be at COMMIT with the agent's code and prompts untouched. Then
  1. src/starting_prompt.md of the starting harness is the agent's prompt file, byte for byte;
  2. on every task the original agent (experiments/code/simplified/react_code_agent.py, run by
     runner/original_agent.py) and the starting harness play the episode against the same scripted model: what
     they ask the model is the same call by call, and so is AppWorld's evaluation of what they did.
The model says SCRIPTS, or with --experiment what a real model answered the original agent in that experiment
of AppWorld (FOLDER/tasks/*/logs/lm_calls.jsonl); then the tasks are that experiment's. No model is called."""
import argparse
import concurrent.futures
import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

BENCH = Path(__file__).resolve().parent
sys.path.insert(0, str(BENCH.parent.parent))
from benches.appworld.runner import run as appworld_runner  # noqa: E402
from benches.common import runner  # noqa: E402
from benches.common.scripted_model import Refusal, ScriptedModel  # noqa: E402
from nrhsi.bench import Bench  # noqa: E402

REPOSITORY = "https://github.com/StonyBrookNLP/appworld"
COMMIT = "42b5bcf"
AGENT_FILES = ("experiments/code", "experiments/prompts")
PROMPT = "experiments/prompts/react_code_agent/instructions.txt"
GENERATION = {"model": "scripted", "temperature": 0.0, "seed": 100}
CODE = "```python\n{}\n```"
SCRIPTS = {
    "finishes": [
        CODE.format("print(apis.api_docs.show_app_descriptions())"),
        "I will think about it first.",
        "<think>the profile next</think>" + CODE.format("print(apis.supervisor.show_profile())"),
        CODE.format("print(1 + 1)") + "\nand then\n" + CODE.format("print(2 + 2)"),
        "```python\nprint(apis.api_docs.show_api_descriptions(app_name='supervisor'))",
        CODE.format("print(no_such_name)") + "\nThat should do it.",
        CODE.format("apis.supervisor.complete_task()"),
    ],
    "never finishes": [CODE.format("print(apis.supervisor.show_profile())")],
}


def repository():
    return appworld_runner.APPWORLD / "repo"


def git(*command):
    return subprocess.run(["git", "-C", str(repository()), *command], capture_output=True, check=True).stdout


def the_original_is_untouched():
    at = git("rev-parse", "HEAD").decode().strip()
    changed = git("status", "--porcelain", "--", *AGENT_FILES).decode().strip()
    return at.startswith(COMMIT) and not changed, f"{repository()} is at {at[:7]}" + (f", changed:\n{changed}" if changed else "")


def scripts_of(experiment, tasks_wanted):
    if not experiment:
        tasks = json.loads((BENCH / "splits.json").read_text())["train"]
        return {(task, name): {"lines": lines, "repeat": name == "never finishes"}
                for task in random.Random(0).sample(tasks, tasks_wanted) for name, lines in SCRIPTS.items()}
    folders = sorted(Path(experiment).expanduser().glob("tasks/*/logs/lm_calls.jsonl"))
    return {(calls.parts[-3], "the experiment"): {"lines": [line_of(json.loads(call)["output"]) for call in open(calls)],
                                                  "repeat": False} for calls in folders[:tasks_wanted or None]}


def line_of(logged_output):
    if logged_output.get("error"):
        return Refusal(400, logged_output["error"])
    message = logged_output["choices"][0]["message"]
    return {name: message[name] for name in ("role", "content", "reasoning_content") if name in message}


def original_agent_plays(task, experiment, model_url, out):
    played = subprocess.run(
        [str(appworld_runner.APPWORLD / ".venv" / "bin" / "python"), str(BENCH / "runner" / "original_agent.py"),
         "--task-id", task, "--experiment", experiment, "--model-url", model_url, "--generation", json.dumps(GENERATION)],
        cwd=appworld_runner.appworld_root(out), capture_output=True, text=True,
        env=dict(os.environ, APPWORLD_ROOT=str(appworld_runner.appworld_root(out)), MODEL_SERVER_URL=model_url,
                 PYTHONDONTWRITEBYTECODE="1", PYTHONHASHSEED="0"))
    (out / "env" / f"{experiment}.log").write_text(played.stdout + played.stderr)
    if played.returncode:
        return {"error": played.stderr[-2000:]}
    return json.loads(played.stdout.strip().splitlines()[-1])["evaluation"]


def starting_harness_plays(task, number, model_url, out):
    job = {"run": number, "task": task, "src": str(out / "src"), "wall_limit": 3600,
           "gen": {**GENERATION, "max_tokens": None, "thinking": False, "url": model_url},
           **appworld_runner.episode_files(out, number)}
    played = runner.episode_in_own_process(appworld_runner.play, job)
    return played["meta"].get("evaluation") or {"error": played["meta"].get("detail")}


def asked(request):
    """What a request asks the model. The original's client also sends, in the messages, fields that say nothing:
    those of an earlier reply that it left null, and on the last message the mark for providers that cache
    prompts (cache_control)."""
    messages = [{name: value for name, value in message.items() if value is not None and name != "cache_control"}
                for message in request["messages"]]
    return {**request, "messages": messages}


def first_difference(original, ours):
    for call, (theirs, mine) in enumerate(zip(original, ours), 1):
        for name in sorted(set(theirs) | set(mine) - {"messages"}):
            if name != "messages" and theirs.get(name) != mine.get(name):
                return f"call {call}, {name}: {theirs.get(name)!r} and {mine.get(name)!r}"
        for at, (their_message, my_message) in enumerate(zip(theirs["messages"], mine["messages"])):
            if their_message != my_message:
                return f"call {call}, message {at}:\n      {json.dumps(their_message)[-300:]}\n      {json.dumps(my_message)[-300:]}"
        if len(theirs["messages"]) != len(mine["messages"]):
            return f"call {call}: {len(theirs['messages'])} and {len(mine['messages'])} messages"
    return None if len(original) == len(ours) else f"the model is called {len(original)} and {len(ours)} times"


def compare(number, task, script, model, out):
    urls = {agent: model.url_for(f"{agent}-{number}", script["lines"], script["repeat"]) for agent in ("original", "ours")}
    evaluation = {"original": original_agent_plays(task, f"original_{number}", urls["original"], out),
                  "ours": starting_harness_plays(task, number, urls["ours"], out)}
    requests = {agent: [asked(request) for request in model.requests_of(f"{agent}-{number}")] for agent in urls}
    return {"calls": {agent: len(requests[agent]) for agent in urls},
            "asks_the_same": requests["original"] == requests["ours"],
            "first_difference": first_difference(requests["original"], requests["ours"]),
            "evaluated_the_same": evaluation["original"] == evaluation["ours"] and "error" not in evaluation["ours"],
            "success": evaluation["ours"].get("success"), "errors": [e["error"] for e in evaluation.values() if "error" in e]}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--tasks", type=int, help="how many tasks (default: 3 of train; with --experiment, all)")
    parser.add_argument("--experiment", help="a folder of AppWorld's experiments/outputs made by the original agent")
    parser.add_argument("--workers", type=int, default=2)
    given = parser.parse_args()

    untouched, found = the_original_is_untouched()
    print(f"the original: {REPOSITORY} at {COMMIT} — {found}")
    if not untouched:
        sys.exit(f"check out {COMMIT} with {' and '.join(AGENT_FILES)} unchanged")

    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder)
        Bench("appworld").start_harness(out / "src")
        appworld_runner.prepare(out)
        same_prompt = (out / "src" / "starting_prompt.md").read_bytes() == git("show", f"HEAD:{PROMPT}")
        print(f"starting_prompt.md is {PROMPT}: {'the same bytes' if same_prompt else 'DIFFERENT'}")

        model, scripts = ScriptedModel(), scripts_of(given.experiment, given.tasks or (0 if given.experiment else 3))
        with concurrent.futures.ThreadPoolExecutor(given.workers) as pool:
            episodes = {pool.submit(compare, number, task, script, model, out): (task, name)
                        for number, ((task, name), script) in enumerate(scripts.items(), 1)}
            results = []
            for episode in concurrent.futures.as_completed(episodes):
                task, name = episodes[episode]
                result = episode.result()
                results.append(result)
                print(f"{task:<12} {name:<15} calls {result['calls']['original']:>2} and {result['calls']['ours']:>2}   "
                      f"asks the model the same: {'yes' if result['asks_the_same'] else 'NO':<3}   "
                      f"evaluated the same: {'yes' if result['evaluated_the_same'] else 'NO':<3}   "
                      f"success: {result['success']}" + "".join(f"\n    {error}" for error in result["errors"])
                      + (f"\n    {result['first_difference']}" if result["first_difference"] else ""), flush=True)

    equal = sum(result["asks_the_same"] and result["evaluated_the_same"] for result in results)
    calls = sum(result["calls"]["ours"] for result in results)
    print(f"{equal} of {len(results)} episodes are the same ({calls} calls of the model)")
    sys.exit(0 if same_prompt and results and equal == len(results) else 1)


if __name__ == "__main__":
    main()
