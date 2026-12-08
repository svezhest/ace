"""Shows that the starting harness of ALFWorld is the baseline of Harness-R1: the ALFWorld task of AgentBench,
played with Harness-R1's two parameters.

    benches/alfworld/.venv/bin/python benches/alfworld/original.py [--games N] [--node FOLDER]

Both repositories are fetched at their commits. Then
  1. the files of the task (task/agentbench_alfworld/) are AgentBench's, byte for byte;
  2. the tool the model is given is the one of AgentBench's configs/tasks/alfworld.yaml;
  3. src/starting_prompt.md is the task's own system prompt;
  4. what is not AgentBench's is Harness-R1's, in its copy of AgentBench: the steps of an episode, and what the
     model is told after a reply without a tool call;
  5. on every game the task talks to a scripted model directly, the way it talks to an AgentBench agent — every
     turn the model gets the task's conversation so far and the tool — and the starting harness plays the same
     game against the same script: they ask the model the same call by call, and the episode ends the same.
The model says SCRIPTS, or with --node what a real model said in the runs of a measured node (FOLDER/meta.jsonl,
FOLDER/logs/); then the games are those runs'. No model is called."""
import argparse
import ast
import json
import random
import sys
import tempfile
from pathlib import Path

import yaml

BENCH = Path(__file__).resolve().parent
sys.path.insert(0, str(BENCH.parent.parent))
from benches.alfworld.runner import run as alfworld_runner  # noqa: E402
from benches.alfworld.task import fixture  # noqa: E402
from benches.common import runner  # noqa: E402
from benches.common.original import Original  # noqa: E402
from benches.common.reply.llm import Client  # noqa: E402
from benches.common.scripted_model import ScriptedModel  # noqa: E402
from nrhsi.bench import Bench  # noqa: E402

AGENTBENCH = ("https://github.com/THUDM/AgentBench", "d1e4a10db08c87075c78972e48ecc182be03e2d5")
HARNESS_R1 = ("https://github.com/DeepExperience/Harness-R1", "2b3f125710ed14ea8a863e6b39a2eb9951cc7181")
TASK_IN_AGENTBENCH = "src/server/tasks/alfworld"
TASK_PARAMETERS = "configs/tasks/alfworld.yaml"
AGENTBENCH_IN_HARNESS_R1 = "code/life-harness/AgentBench"
AGENTBENCH_SAYS_AFTER_NO_TOOL_CALL = "No executable tool calls found. Please call a tool instead"
GENERATION = {"model": "scripted", "temperature": 0.0, "max_tokens": 4096, "thinking": False}


def action(text):
    return {"role": "assistant", "content": "", "tool_calls": [{
        "id": "call_" + text.replace(" ", "_"), "type": "function",
        "function": {"name": "take_action", "arguments": json.dumps({"action": text})}}]}


BROKEN_ARGUMENTS = {"role": "assistant", "content": "", "tool_calls": [{
    "id": "call_0", "type": "function", "function": {"name": "take_action", "arguments": "{bad"}}]}
SCRIPTS = {
    "repeats an action": [action("look"), "I should look around first.", BROKEN_ARGUMENTS, action("inventory"),
                          action("go to the moon 1"), action("look"), action("look"), action("look")],
    "never ends": [action("look"), action("inventory")],
}


def scripts_of(node, games_wanted):
    if not node:
        games = random.Random(0).sample(json.loads((BENCH / "splits.json").read_text())["train"], games_wanted)
        return {(game, name): {"lines": lines, "repeat": name == "never ends"} for game in games for name, lines in SCRIPTS.items()}
    node = Path(node).expanduser()
    runs = sorted((json.loads(line) for line in open(node / "meta.jsonl")), key=lambda run: run["run"])
    return {(run["task"], f"run {run['run']}"): {"lines": replies_in(node / "logs" / f"run_{run['run']}.jsonl"), "repeat": False}
            for run in runs}


def replies_in(log):
    events = (json.loads(line) for line in open(log))
    return [event["message"] for event in events if event["event"] == "model"]


def parameters_of_the_task(repository, folder=""):
    return yaml.safe_load(repository.file(f"{folder}{TASK_PARAMETERS}"))["default"]["parameters"]


def harness_r1_says_after_no_tool_call(harness_r1):
    task = ast.parse(harness_r1.file(f"{AGENTBENCH_IN_HARNESS_R1}/{TASK_IN_AGENTBENCH}/task.py"))
    return next(ast.literal_eval(node.value) for node in ast.walk(task)
                if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "no_exec_msg")


def what_is_checked_in_the_files(agentbench, harness_r1, src):
    from agentbench_alfworld import ALFWorld
    ours = sorted(path for path in fixture.UPSTREAM.rglob("*") if path.is_file() and "__pycache__" not in path.parts)
    task_files = all(path.read_bytes() == agentbench.file(f"{TASK_IN_AGENTBENCH}/{path.relative_to(fixture.UPSTREAM)}")
                     for path in ours)
    published, of_harness_r1 = parameters_of_the_task(agentbench), parameters_of_the_task(harness_r1, AGENTBENCH_IN_HARNESS_R1 + "/")
    return {
        f"the {len(ours)} files of the task are AgentBench's": task_files,
        "the tool is the one of AgentBench's task parameters": fixture.TOOLS == published["tools"],
        "starting_prompt.md is the task's own system prompt":
            (src / "starting_prompt.md").read_text() == ALFWorld.get_task_instruction(),
        f"{fixture.MAX_STEP} steps an episode are Harness-R1's (AgentBench: {published['max_step']})":
            fixture.MAX_STEP == of_harness_r1["max_step"],
        "no_tool_call.md is what Harness-R1's task says after a reply without a tool call":
            (src / "no_tool_call.md").read_text() == harness_r1_says_after_no_tool_call(harness_r1),
        "invalid_tool_call.md is what the task says after a tool call it cannot read":
            (src / "invalid_tool_call.md").read_text() in agentbench.file(f"{TASK_IN_AGENTBENCH}/task.py").decode(),
    }


def the_task_talks_to_the_model(job):
    task, llm = fixture.Task(job["task"], str(alfworld_runner.DATA)), Client(job["gen"], job["wall_limit"])
    answer = task.start()
    conversation = as_harness_r1_says(answer["messages"], job)
    try:
        while not answer["finish"]:
            reply = llm(conversation, fixture.TOOLS)
            answer = task.interact(reply)
            conversation += [reply] + as_harness_r1_says(answer["messages"], job)
        return {"won": task.won(), "end": task.end_of(answer["status"])}
    finally:
        task.close()


def as_harness_r1_says(messages, job):
    return [{**message, "content": job["after_no_tool_call"]}
            if message["content"] == AGENTBENCH_SAYS_AFTER_NO_TOOL_CALL else message for message in messages]


def compare(number, game, script, model, src, after_no_tool_call):
    urls = {agent: model.url_for(f"{agent}-{number}", script["lines"], script["repeat"]) for agent in ("original", "ours")}
    job = {"run": number, "task": game, "src": str(src), "wall_limit": 3600, "after_no_tool_call": after_no_tool_call}
    original = runner.episode_in_own_process(the_task_talks_to_the_model, {**job, "gen": {**GENERATION, "url": urls["original"]}})
    ours = runner.episode_in_own_process(alfworld_runner.play, {**job, "gen": {**GENERATION, "url": urls["ours"]}})
    requests = {agent: model.requests_of(f"{agent}-{number}") for agent in urls}
    ended = {"won": ours["ok"], "end": ours["meta"].get("end")}
    return {"calls": {agent: len(requests[agent]) for agent in urls}, "asks_the_same": requests["original"] == requests["ours"],
            "ends_the_same": original == ended, "end": ended["end"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--games", type=int, default=3, help="games of train to play the scripts on")
    parser.add_argument("--node", help="a measured node: the model says what it said in the runs of this node")
    given = parser.parse_args()

    agentbench, harness_r1 = Original(*AGENTBENCH), Original(*HARNESS_R1)
    print(f"the originals: {agentbench}; {harness_r1}")
    with tempfile.TemporaryDirectory() as folder:
        src = Path(folder) / "src"
        Bench("alfworld").start_harness(src)
        files = what_is_checked_in_the_files(agentbench, harness_r1, src)
        for what, holds in files.items():
            print(f"{'yes' if holds else 'NO':<4}{what}")

        model, results, after_no_tool_call = ScriptedModel(), [], harness_r1_says_after_no_tool_call(harness_r1)
        for number, ((game, name), script) in enumerate(scripts_of(given.node, given.games).items(), 1):
            result = compare(number, game, script, model, src, after_no_tool_call)
            results.append(result)
            print(f"{game.split('/')[-3][:44]:<45}{name:<18} calls {result['calls']['original']:>2} and {result['calls']['ours']:>2}   "
                  f"asks the model the same: {'yes' if result['asks_the_same'] else 'NO':<3}   "
                  f"ends the same: {'yes' if result['ends_the_same'] else 'NO':<3}   {json.dumps(result['end'])}", flush=True)

    equal = sum(result["asks_the_same"] and result["ends_the_same"] for result in results)
    print(f"{equal} of {len(results)} episodes are the same ({sum(result['calls']['ours'] for result in results)} calls of the model)")
    sys.exit(0 if all(files.values()) and results and equal == len(results) else 1)


if __name__ == "__main__":
    main()
