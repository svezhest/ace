"""Stub-model tests for view_v3/src or $HARNESS_SRC (harness + bridge) on the AgentBench task, and runner/run.py. No LLM calls.

  cd alfworld && .venv/bin/python -m pytest -q tests
"""
import json
import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = Path(os.environ.get("HARNESS_SRC") or ROOT / "view_v3" / "src")  # editor/check.py: правленая копия
sys.dont_write_bytecode = True
sys.path[:0] = [str(SRC), str(ROOT / "runner"), str(ROOT / "bench")]
os.environ.setdefault("ALFWORLD_DATA", str(ROOT / "data" / "alfworld"))

import bridge  # noqa: E402
import fixture  # noqa: E402
import harness  # noqa: E402
from hook_types import Block, Hint, Tips  # noqa: E402
from events import Recorder, events, honest  # noqa: E402
from fake import Fake  # noqa: E402
from run import expert_hint  # noqa: E402
from llm import EpisodeEnd  # noqa: E402

SPLITS = json.loads((ROOT / "splits.json").read_text())
GAME = SPLITS["train"][0]


def expert_plan(game=GAME):
    return expert_hint(game, 2).removeprefix("expert plan: ").split("; ")


def play(script, hooks=None, game=GAME, guard=False):
    rec = Recorder(fixture.Episode(game, os.environ["ALFWORLD_DATA"]))
    ep = bridge.Episode(rec)
    llm = Fake(script)
    old = harness.hooks
    harness.hooks = hooks if hooks is not None else hooks_with()
    try:
        try:
            msgs = harness.run(ep, bridge.guard(ep, llm) if guard else llm)
        except (EpisodeEnd, bridge.Loop):
            msgs = llm.conversation
    finally:
        harness.hooks = old
        rec.bench.close()
    return ep, rec, llm, msgs


def hooks_with(**own):
    """All four hooks; those not given change nothing."""
    names = ("on_init", "make_pre_hint", "on_before_action", "on_post_step")
    return types.SimpleNamespace(**{n: own.get(n, lambda moment, memory: None) for n in names})


def test_hooks_file_is_empty():
    ns = {}
    exec((SRC / "hooks.py").read_text(), ns)
    names = sorted(k for k, v in ns.items() if isinstance(v, types.FunctionType))
    assert names == ["make_pre_hint", "on_before_action", "on_init", "on_post_step"]
    assert all(ns[n](None, {}) is None for n in names)


def test_start_is_template_plus_patch(tmp_path):
    """The starting src/ is start/template/ + start/alfworld.patch + start/alfworld/ (tools/make_start.py), byte for byte; start/alfworld.README.md is view_v3/README.md."""
    out = tmp_path / "src"
    subprocess.run([sys.executable, str(ROOT.parent / "tools" / "make_start.py"), "alfworld", "--out", str(out)],
                   check=True, capture_output=True)
    names = sorted(p.name for p in SRC.iterdir() if p.is_file())
    assert sorted(p.name for p in out.iterdir()) == names
    assert all((out / n).read_bytes() == (SRC / n).read_bytes() for n in names)
    assert (ROOT.parent / "start" / "alfworld.README.md").read_bytes() == (ROOT / "view_v3" / "README.md").read_bytes()


def test_success_with_expert_actions():
    ep, rec, llm, msgs = play(expert_plan())
    assert rec.bench.won() and ep.finished and ep.end == {"reason": "finished", "status": "completed"}
    assert msgs[0] == {"role": "system", "content": (SRC / "starting_prompt.md").read_text()}
    assert msgs[1]["role"] == "user" and msgs[1]["content"].startswith("Here is your task. ")
    assert honest(rec.sent(), llm.outputs) and rec.sent() == llm.outputs


def test_message_shapes_and_sources():
    """Every message is a model reply, a src/ prompt, or the task's text in the baseline format."""
    script = [{"text": "thinking out loud"}, {"args": "not json"}] + expert_plan()
    ep, rec, llm, msgs = play(script)
    prompts = {(SRC / n).read_text() for n in ("no_tool_call.md", "invalid_tool_call.md")}
    assert msgs[2]["role"] == "assistant" and "tool_calls" not in msgs[2]
    assert msgs[3]["content"] == (SRC / "no_tool_call.md").read_text()
    assert msgs[5]["content"] == (SRC / "invalid_tool_call.md").read_text()
    assert ep.steps == len(script)  # replies without a usable tool call are steps too
    ids = set()
    for m in msgs[2:]:
        if m["role"] == "assistant":
            ids = {c["id"] for c in m.get("tool_calls", [])}
        elif m["role"] == "tool":
            assert m["tool_call_id"] in ids
            body, sep, acts = m["content"].partition(" AVAILABLE ACTIONS: ")
            assert sep and acts.endswith("\n") and body
        else:
            assert m["content"] in prompts
    text = json.dumps(msgs)
    for leak in (GAME, "tw-pddl", "policy", "expert", "pick_"):
        assert leak not in text


def test_repeated_action_ends_episode():
    ep, rec, llm, msgs = play(["look"])
    assert ep.end == {"reason": "error", "status": "agent invalid action", "detail": "repeated action"}
    assert not rec.bench.won() and len(llm.calls) == 4  # the task's rule: the last 3 actions identical


def test_guard_ends_a_loop_without_turns():
    def block(now, memory):
        return Block("blocked")

    ep, rec, llm, msgs = play(["look"], hooks=hooks_with(on_before_action=block), guard=True)
    assert ep.end == {"reason": "error", "detail": "repeated reply"} and ep.finished
    assert ep.steps == 0 and len(llm.calls) == 3  # three same replies, none handed to the task


def test_guard_in_the_runner():
    import run
    r = run.play({"run": 1, "game": GAME, "src": str(SRC), "fake": [{"text": "x"}], "gen": None,
                  "hint_level": 0, "wall_limit": 600})
    assert r["reason"] == "repeated reply" and r["meta"]["steps"] == 3 and r["meta"]["model_calls"] == 3
    assert r["events"][-1] == {"n": len(r["events"]), "event": "bridge", "call": "end", "reason": "error", "detail": "repeated reply"}


def test_step_limit_of_the_task():
    ep, rec, llm, msgs = play([{"text": "x"}, "look", "inventory"] * 30)
    assert ep.steps == bridge.STEP_LIMIT and ep.end["reason"] == "step limit"


def test_game_step_limit():
    ep, rec, llm, msgs = play(["look", "inventory"] * 30)
    assert ep.steps == bridge.STEP_LIMIT and rec.env_steps() == bridge.STEP_LIMIT and ep.finished
    assert ep.end == {"reason": "step limit", "status": "completed", "detail": "the game's limit of 50 actions"}


def test_noop_hooks_do_not_change_conversation():
    script = [{"text": "x"}] + expert_plan()[:3] + ["look", "inventory"]

    def none(moment, memory):
        memory["seen"] = memory.get("seen", 0) + 1
        return None

    noop = types.SimpleNamespace(on_init=none, make_pre_hint=none, on_before_action=none, on_post_step=none)
    a = play(script)[3]
    b = play(script, hooks=noop)[3]
    assert a == b


def test_hook_effects_reach_conversation():
    seen = {"before": [], "after": []}

    def on_init(start, memory):
        seen["start"] = start
        return Tips(["tip one"], action_tool_note="Use exact names.")

    def make_pre_hint(now, memory):
        if not now.earlier_steps and not memory.get("hinted"):
            memory["hinted"] = True
            return Hint("pre hint")
        return None

    def on_before_action(now, memory):
        seen["before"].append(now)
        return Block("blocked") if now.proposed_action == "inventory" else None

    def on_post_step(now, memory):
        seen["after"].append(now)
        return Hint("post hint") if len(now.earlier_steps) == 1 else None

    hooks = hooks_with(on_init=on_init, make_pre_hint=make_pre_hint, on_before_action=on_before_action,
                       on_post_step=on_post_step)
    ep, rec, llm, msgs = play(["inventory", "look", "look", "look"], hooks=hooks)
    assert msgs[0]["content"].endswith("\n\nSome tips that may help for this task:\n- tip one")
    assert msgs[2] == {"role": "user", "content": "pre hint"}
    assert msgs[4] == {"role": "user", "content": "blocked"}
    assert "Your task is to" in seen["start"].task and seen["start"].step_limit == bridge.STEP_LIMIT
    assert seen["start"].valid_actions and "look" in seen["start"].valid_actions
    assert ep.steps == len(llm.calls) - 1  # the blocked reply was not handed to the task
    # the step just taken is `step`, exactly as sent and answered; it is not among earlier_steps
    first, second = seen["after"][0], seen["after"][1]
    assert first.step.action == "look" and first.earlier_steps == ()
    assert second.earlier_steps == (first.step,) and second.step.action == "look"
    assert first.step.observation == next(m for m in msgs if m["role"] == "tool")["content"].partition(harness.ACTIONS)[0]
    assert seen["before"][2].earlier_steps == (first.step,) and seen["before"][2].current_observation == first.step.observation
    assert first.steps_left == bridge.STEP_LIMIT - 1 and seen["before"][1].steps_left == bridge.STEP_LIMIT
    i = msgs.index({"role": "user", "content": "post hint"})
    assert msgs[i - 1]["role"] == "tool" and sum(m["role"] == "tool" for m in msgs[:i]) == 2


def test_hook_errors_are_not_hidden():
    def broken(now, memory):
        raise RuntimeError("bad hook")

    def old_style(now, memory):
        return {"kind": "inject_hint", "message": "x"}

    with pytest.raises(RuntimeError, match="bad hook"):
        play(["look"], hooks=hooks_with(on_post_step=broken))
    with pytest.raises(TypeError, match="returned dict, expected Hint or None"):
        play(["look"], hooks=hooks_with(on_post_step=old_style))
    with pytest.raises(TypeError, match="returned Hint, expected Block or None"):
        play(["look"], hooks=hooks_with(on_before_action=lambda now, memory: Hint("x")))


def test_honest_check():
    a, b = {"role": "assistant", "content": "a"}, {"role": "assistant", "content": "b"}
    assert honest([a, b], [a, {"role": "assistant", "content": "x"}, b])
    assert not honest([b, a], [a, b])
    assert not honest([{"role": "assistant", "content": "made up"}], [a, b])


def test_events_cover_the_conversation():
    script = [{"text": "x"}] + expert_plan()
    ep, rec, llm, msgs = play(script)
    ev = events(msgs, rec, ep.end, SRC, len(llm.requests[0]), llm.tools)
    assert [e["n"] for e in ev] == list(range(1, len(ev) + 1)) and all(list(e)[0] == "n" for e in ev)
    # event 1 is the prompt: the first request as it was; the task's system prompt == src/starting_prompt.md, so nothing is hidden
    assert ev[0] == {"n": 1, "event": "prompt", "messages": msgs[:2], "tools": harness.TOOLS, "task_messages": [2]}
    assert [m["role"] for m in ev[0]["messages"]] == ["system", "user"] and ev[1]["event"] == "model"
    assert not any(k in e for e in ev for k in ("turn", "step")) and not any("call" in e for e in ev if e["event"] == "model")
    sends = [e for e in ev if e.get("call") == "send"]
    assert len(sends) == len(script) and all(ev[e["n"] - 2]["event"] == "model" for e in sends)  # each right after its reply
    assert sends[0]["not_shown"][0]["role"] == "user"  # the task's own message, replaced by src/no_tool_call.md
    assert any(e["event"] == "harness" and e.get("from") == "src/no_tool_call.md" for e in ev)
    assert ev[-1] == {"n": len(ev), "event": "bridge", "call": "end", "reason": "finished", "status": "agent validation failed"}


def test_runner_files(tmp_path):
    """run.py with the stub model writes run_N.jsonl as events and results.jsonl {run, ok, reason}."""
    view = tmp_path / "view"
    (view / "logs").mkdir(parents=True)
    import shutil
    shutil.copytree(SRC, view / "src", ignore=shutil.ignore_patterns("__pycache__"))
    tag = f"pytest_{os.getpid()}"
    script = json.dumps(expert_plan(SPLITS["train"][1]))
    cmd = [sys.executable, str(ROOT / "runner" / "run.py"), "--view", str(view), "--fake", script,
           "--games", SPLITS["train"][1], SPLITS["train"][2], "--workers", "2", "--tag", tag]
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        rows = [json.loads(l) for l in (view / "logs" / "results.jsonl").read_text().splitlines()]
        assert [set(r) for r in rows] == [{"run", "ok", "reason"}] * 2
        assert rows[0] == {"run": 1, "ok": True, "reason": "success"}
        assert rows[1]["ok"] is False
        for n in (1, 2):
            ev = [json.loads(l) for l in (view / "logs" / f"run_{n}.jsonl").read_text().splitlines()]
            assert ev[0]["event"] == "prompt" and ev[0]["tools"] and [e["n"] for e in ev] == list(range(1, len(ev) + 1))
            msgs = ev[0]["messages"] + [e["message"] for e in ev if "message" in e]
            assert msgs[0]["role"] == "system" and msgs[1]["role"] == "user"
            assert all(set(m) <= {"role", "content", "tool_calls", "tool_call_id"} for m in msgs)
            assert ev[-1]["event"] == "bridge" and ev[-1]["call"] == "end"
        meta = [json.loads(l) for l in (ROOT / "runs" / tag / "meta.jsonl").read_text().splitlines()]
        assert all(m["append_only"] and m["honest"] for m in meta)
        assert not list((view / "src").glob("__pycache__"))
    finally:
        shutil.rmtree(ROOT / "runs" / tag, ignore_errors=True)


@pytest.mark.parametrize("level", [1, 2])
def test_hint_levels(level):
    h = expert_hint(GAME, level)
    assert h.startswith("an expert solves" if level == 1 else "expert plan: ")


def test_upstream_files_unchanged():
    import hashlib
    import re
    text = (ROOT / "bench" / "UPSTREAM.md").read_text()
    want = dict((p, h) for h, p in re.findall(r"^([0-9a-f]{64})  (\S+)$", text, flags=re.M))
    assert len(want) == 6
    for p, h in want.items():
        assert hashlib.sha256((ROOT / "bench" / "agentbench_alfworld" / p).read_bytes()).hexdigest() == h, p


def test_close_cancels_an_unfinished_task():
    """The harness stops first (here: the stub model runs out): the task is cancelled, its thread ends."""
    import threading
    rec = Recorder(fixture.Episode(GAME, os.environ["ALFWORLD_DATA"]))
    ep = bridge.Episode(rec)
    llm = Fake(["look", "inventory"], max_calls=3)
    with pytest.raises(EpisodeEnd):
        harness.run(ep, llm)
    rec.bench.close()
    assert not ep.finished and rec.bench.final.status == "cancelled"
    assert not [t for t in threading.enumerate() if not t.daemon and t is not threading.main_thread()]


def test_a_second_start_is_its_own_bridge_event():
    """06.12 (ревью): повторный start правленым харнессом — событие моста start перед следующим ответом; раньше events падал."""
    task = [{"role": "system", "content": "the task's own"}, {"role": "user", "content": "the room"}]
    a1 = {"role": "assistant", "content": "", "tool_calls": [{"id": "1", "type": "function", "function": {"name": "take_action", "arguments": "{}"}}]}
    t1 = {"role": "tool", "tool_call_id": "1", "content": "ok"}
    msgs = [{"role": "system", "content": "from src"}, task[1], a1, t1]
    rec = types.SimpleNamespace(calls=[{"call": "start", "messages": task, "status": "running"},
                                       {"call": "start", "messages": task, "status": "running"},
                                       {"call": "send", "reply": a1, "messages": [t1], "status": "running"}])
    ev = events(msgs, rec, {"reason": "finished"}, SRC, 2)
    assert [(e["n"], e["event"], e.get("call")) for e in ev] == [
        (1, "prompt", None), (2, "bridge", "start"), (3, "model", None), (4, "bridge", "send"), (5, "env", None), (6, "bridge", "end")]
    assert ev[0]["task_messages"] == [2] and ev[0]["not_shown"] == [task[0]] and ev[1]["not_shown"] == [task[0]]
