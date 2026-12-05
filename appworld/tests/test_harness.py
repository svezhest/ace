"""Stub-model tests for view_v3/src or $HARNESS_SRC (harness + bridge), runner/llm.py and runner/run.py. No LLM calls.
The benchmark process (runner/env_server.py in AppWorld's venv: AppWorld's own agent loop) is real.

  cd appworld && .venv/bin/python -m pytest -q tests
"""
import json
import os
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parents[1]
SRC = Path(os.environ.get("HARNESS_SRC") or ROOT / "view_v3" / "src")  # editor/check.py: правленая копия
sys.dont_write_bytecode = True
sys.path[:0] = [str(SRC), str(ROOT / "runner")]

import bridge  # noqa: E402
import harness  # noqa: E402
from hook_types import Block, Hint, Tips  # noqa: E402
import llm as llm_mod  # noqa: E402
from events import Recorder, events, honest  # noqa: E402
from fake import Fake  # noqa: E402
from llm import EpisodeEnd  # noqa: E402
from run import APPWORLD, Benchmark, hint  # noqa: E402

UPSTREAM_PROMPT = APPWORLD / "repo/experiments/prompts/react_code_agent/instructions.txt"
UPSTREAM_RUN = APPWORLD / "experiments/outputs/ornith9b_react_dev"  # upstream agent, logged lm_calls
SPLITS = json.loads((ROOT / "splits.json").read_text())
TASK = SPLITS["train"][0]
PRINT_SET = "Let me look.\n\n```python\nprint({'rock', 'jazz', 'pop', 'indie', 'folk', 'soul'})\n```\nThen more."
COMPLETE = "Done.\n\n```python\napis.supervisor.complete_task()\n```"


def play(script, task=TASK, hooks=None, tmp=None, full=False, guard=False):
    """-> (messages, llm, completed, evaluation) [+ (episode, recorder) if full]."""
    old = harness.hooks
    harness.hooks = hooks if hooks is not None else hooks_with()
    root = Path(tmp)
    (root / "data").symlink_to(APPWORLD / "data")
    bench = Benchmark(task, "test", root, root / "env.log")
    llm = Fake(script)
    try:
        ep = bridge.Episode(bench.url)
        rec = Recorder(ep, llm)
        try:
            msgs = harness.run(ep, bridge.guard(ep, llm) if guard else llm)
        except (EpisodeEnd, bridge.Loop):
            msgs = llm.conversation
        completed = bool(ep.end) and ep.end["reason"] == "finished"
        evaluation = bench.finish()
    finally:
        bench.close()
        harness.hooks = old
        (root / "data").unlink()
    if full:
        return msgs, llm, completed, evaluation, ep, rec
    return msgs, llm, completed, evaluation


@pytest.fixture
def tmp(tmp_path):
    return tmp_path


def hooks_with(**own):
    """All four hooks; those not given change nothing."""
    names = ("on_init", "make_pre_hint", "on_before_action", "on_post_step")
    return types.SimpleNamespace(**{n: own.get(n, lambda moment, memory: None) for n in names})


def test_start_state():
    ns = {}
    exec((SRC / "hooks.py").read_text(), ns)
    names = sorted(k for k, v in ns.items() if isinstance(v, types.FunctionType))
    assert names == ["make_pre_hint", "on_before_action", "on_init", "on_post_step"]
    assert all(ns[n](None, {}) is None for n in names)
    assert (SRC / "starting_prompt.md").read_bytes() == UPSTREAM_PROMPT.read_bytes()


def test_start_is_template_plus_patch(tmp_path):
    """The starting src/ is start/template/ + start/appworld.patch + start/appworld/ (tools/make_start.py), byte for byte; start/appworld.README.md is view_v3/README.md."""
    out = tmp_path / "src"
    subprocess.run([sys.executable, str(ROOT.parent / "tools" / "make_start.py"), "appworld", "--out", str(out)],
                   check=True, capture_output=True)
    names = sorted(p.name for p in SRC.iterdir() if p.is_file())
    assert sorted(p.name for p in out.iterdir()) == names
    assert all((out / n).read_bytes() == (SRC / n).read_bytes() for n in names)
    assert (ROOT.parent / "start" / "appworld.README.md").read_bytes() == (ROOT / "view_v3" / "README.md").read_bytes()


def test_extract_code_matches_upstream_cases():
    assert harness.extract_code("a\n```python\nx = 1\n```\nb\n```python\ny\n```") == ("x = 1", "a\n```python\nx = 1\n```")
    assert harness.extract_code("a\n```python\nx = 1\n") == ("x = 1", "a\n```python\nx = 1\n```")
    assert harness.extract_code("a\n```python\nx = 1") == ("x = 1", "a\n```python\nx = 1\n```")
    assert harness.extract_code("no code") == ("", "no code")


@pytest.mark.skipif(not UPSTREAM_RUN.exists(), reason="upstream run not available")
def test_replay_equals_upstream_requests(tmp):
    """Upstream model replies fed back: every request equals what upstream AppWorld sent; same evaluation."""
    task = "0d8a4ee_1"
    calls = [json.loads(l) for l in open(UPSTREAM_RUN / "tasks" / task / "logs" / "lm_calls.jsonl")]
    msgs, llm, completed, ev = play([c["output"]["choices"][0]["message"]["content"] for c in calls], task, tmp=tmp)
    strip = lambda ms: [{"role": m["role"], "content": m["content"]} for m in ms]
    assert [strip(r) for r in llm.requests] == [strip(c["input"]["messages"]) for c in calls]
    assert completed and ev["success"]


def test_message_shapes_and_no_leaks(tmp):
    msgs, llm, completed, ev = play(["thinking, no code", PRINT_SET, COMPLETE], tmp=tmp)
    assert completed and not ev["success"] and len(llm.calls) == 3
    n_prompt = len(llm.requests[0])
    assert [m["role"] for m in msgs[:n_prompt]][:2] == ["user", "assistant"]
    assert msgs[n_prompt - 1]["content"].endswith("\n\n") and "{{" not in json.dumps(msgs)
    rest = msgs[n_prompt:]
    assert [m["role"] for m in rest] == ["assistant", "user"] * 3
    assert rest[0]["content"] == "thinking, no code\n\n"
    assert rest[1]["content"] == "Output:\n```\nNo code available to execute.\n```\n\n"
    assert rest[2]["content"].endswith("```\n\n") and "Then more" not in rest[2]["content"]
    for m in rest[1::2]:
        assert m["content"].startswith("Output:\n```\n") and m["content"].endswith("```\n\n")
    assert all(set(m) == {"role", "content"} for m in msgs)
    text = json.dumps(msgs)
    for leak in (TASK, "ground_truth", "experiment", "evaluation", "test_"):
        assert leak not in text


def test_reproducible_across_processes(tmp_path):
    (tmp_path / "a").mkdir(), (tmp_path / "b").mkdir()
    a = play([PRINT_SET, COMPLETE], tmp=tmp_path / "a")[0]
    b = play([PRINT_SET, COMPLETE], tmp=tmp_path / "b")[0]
    assert a == b


def test_step_limit(tmp):
    msgs, llm, completed, ev, ep, rec = play(["```python\nprint(1)\n```"], tmp=tmp, full=True)
    assert not completed and len(llm.calls) == ep.steps == bridge.STEP_LIMIT and ep.end == {"reason": "step limit"}
    assert msgs[-1]["content"] == "Output:\n```\n1\n```\n\n"  # the last step's output, as before


def test_noop_hooks_do_not_change_conversation(tmp_path):
    def none(moment, memory):
        memory["seen"] = memory.get("seen", 0) + 1
        moment.messages.clear()  # a copy of the conversation
        return None

    noop = hooks_with(on_init=none, make_pre_hint=none, on_before_action=none, on_post_step=none)
    (tmp_path / "a").mkdir(), (tmp_path / "b").mkdir()
    a = play([PRINT_SET, COMPLETE], tmp=tmp_path / "a")[0]
    b = play([PRINT_SET, COMPLETE], hooks=noop, tmp=tmp_path / "b")[0]
    assert a == b


def test_hook_effects_reach_conversation(tmp):
    seen = {"after": []}

    def on_init(start, memory):
        seen["task_msg"] = start.messages[-1]["content"]
        return Tips(["tip one"])

    def make_pre_hint(now, memory):
        if not now.earlier_steps and not memory.get("hinted"):
            memory["hinted"] = True
            return Hint("pre hint")
        return None

    def on_before_action(now, memory):
        seen["reply_text"] = now.reply_text
        return Block("blocked") if "print(1)" in now.proposed_code else None

    def on_post_step(now, memory):
        seen["after"].append(now)
        return None

    hooks = hooks_with(on_init=on_init, make_pre_hint=make_pre_hint, on_before_action=on_before_action,
                       on_post_step=on_post_step)
    msgs, llm, completed, ev, ep, rec = play(["```python\nprint(1)\n```", "```python\nprint(2)\n```", COMPLETE],
                                            hooks=hooks, tmp=tmp, full=True)
    n = len(llm.requests[0]) - 1  # pre hint is the last message of the first request
    assert "Task: " in seen["task_msg"]
    assert msgs[n - 1]["content"].endswith("Some tips that may help for this task:\n- tip one\n\n")
    assert msgs[n] == {"role": "user", "content": "pre hint"}
    assert msgs[n + 2] == {"role": "user", "content": "blocked"}
    assert msgs[n + 4]["content"] == "Output:\n```\n2\n```\n\n"
    assert completed and ep.steps == 2 and len(llm.calls) == 3  # the blocked code was not run: no step
    first, second = seen["after"]
    assert (first.step.code, first.step.output, first.earlier_steps) == ("print(2)", "2\n", ())
    assert second.earlier_steps == (first.step,) and first.steps_left == bridge.STEP_LIMIT - 1
    assert first.messages == msgs[:n + 5] and "complete_task" in seen["reply_text"]


def test_hook_errors_are_not_hidden(tmp_path):
    def broken(now, memory):
        raise RuntimeError("bad hook")

    (tmp_path / "a").mkdir(), (tmp_path / "b").mkdir()
    with pytest.raises(RuntimeError, match="bad hook"):
        play(["```python\nprint(1)\n```"], hooks=hooks_with(on_post_step=broken), tmp=tmp_path / "a")
    with pytest.raises(TypeError, match="returned dict, expected Block or None"):
        play(["```python\nprint(1)\n```"], tmp=tmp_path / "b", hooks=hooks_with(
            on_before_action=lambda now, memory: {"kind": "block_and_prompt", "message": "x"}))


def test_guard_ends_a_loop_without_steps(tmp):
    def block(now, memory):
        return Block("blocked")

    msgs, llm, completed, ev, ep, rec = play(["```python\nprint(1)\n```"], hooks=hooks_with(
        on_before_action=block), tmp=tmp, full=True, guard=True)
    assert ep.end == {"reason": "error", "detail": "repeated reply"} and ep.finished and not completed
    assert ep.steps == 0 and len(llm.calls) == 3  # three same replies, none run


def test_transport_body_and_endings(monkeypatch):
    sent = []

    class R:
        def __init__(self, code, body):
            self.status_code, self._b = code, body
            self.text = json.dumps(body)

        def json(self):
            return self._b

    ok = {"choices": [{"message": {"role": "assistant", "content": "<think>r</think>hi", "refusal": None},
                       "finish_reason": "stop"}], "usage": {"prompt_tokens": 5, "completion_tokens": 1}}
    replies = []
    monkeypatch.setattr(llm_mod.requests, "post", lambda url, json, **kw: sent.append(json) or replies.pop(0))
    monkeypatch.setattr(llm_mod.time, "sleep", lambda s: None)
    c = llm_mod.Client("http://x/v1", "m")
    replies.append(R(200, ok))
    assert c([{"role": "user", "content": "q"}]) == {"role": "assistant", "content": "hi", "reasoning_content": "r"}
    assert sent[0] == {"model": "m", "messages": [{"role": "user", "content": "q"}], "temperature": 0.0, "seed": 100}
    replies.append(R(400, {"error": "This model's maximum context length is 65536 tokens"}))
    with pytest.raises(EpisodeEnd, match="context exhausted"):
        c([])
    replies.extend([R(500, {"e": 1})] * 3)
    with pytest.raises(EpisodeEnd, match="model error"):
        c([])

    def timeout(*a, **k):
        raise requests.ReadTimeout()
    monkeypatch.setattr(llm_mod.requests, "post", timeout)
    with pytest.raises(EpisodeEnd, match="timeout"):
        c([])


def test_hint_levels():
    ev = {"num_tests": 3, "failures": [{"requirement": "assert  a\n b."}]}
    assert hint(ev, 0) is None
    assert hint(ev, 1) == "2 of 3 checks passed"
    assert hint(ev, 2) == "2 of 3 checks passed; failed: assert a b."


def test_runner_files(tmp_path):
    """run.py with the stub model writes run_N.jsonl in chat form and results.jsonl {run, ok, reason}."""
    view = tmp_path / "view"
    (view / "logs").mkdir(parents=True)
    shutil.copytree(SRC, view / "src", ignore=shutil.ignore_patterns("__pycache__"))
    tag = f"pytest_{os.getpid()}"
    cmd = [sys.executable, str(ROOT / "runner" / "run.py"), "--view", str(view), "--fake", json.dumps([COMPLETE]),
           "--tasks", SPLITS["train"][1], SPLITS["val"][0], "--workers", "2", "--tag", tag]
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        rows = [json.loads(l) for l in (view / "logs" / "results.jsonl").read_text().splitlines()]
        assert rows == [{"run": 1, "ok": False, "reason": "wrong result"}, {"run": 2, "ok": False, "reason": "wrong result"}]
        for n in (1, 2):
            ev = [json.loads(l) for l in (view / "logs" / f"run_{n}.jsonl").read_text().splitlines()]
            assert [e["n"] for e in ev] == list(range(1, len(ev) + 1))
            msgs = ev[0]["messages"] + [e["message"] for e in ev if "message" in e]
            assert msgs[0]["role"] == "user" and msgs[-1]["content"].startswith("Output:")
            assert all(set(m) == {"role", "content"} for m in msgs)
            assert ev[0]["event"] == "prompt" and ev[0]["template"] == "src/starting_prompt.md" and "instruction" in ev[0]["slots"]
            assert ev[-1] == {"n": len(ev), "event": "bridge", "call": "end", "reason": "finished"}
        meta = [json.loads(l) for l in (ROOT / "runs" / tag / "meta.jsonl").read_text().splitlines()]
        assert all(m["append_only"] and m["honest"] and m["end"] == {"reason": "finished"} for m in meta)
        assert not list((view / "src").glob("__pycache__"))
        bad = subprocess.run(cmd[:-2] + ["--tasks", "x_1", "--tag", tag + "b"], capture_output=True, text=True)
        assert bad.returncode != 0 and "outside train/val" in bad.stderr
    finally:
        shutil.rmtree(ROOT / "runs" / tag, ignore_errors=True)


def test_honest_check():
    a = {"role": "assistant", "content": "x\n```python\nprint(1)\nprint(2)\n```"}
    assert honest(["print(1)\nprint(2)", ""], [a, {"role": "assistant", "content": "no code"}])
    assert not honest(["print(3)"], [a])


def test_events_of_an_episode(tmp):
    msgs, llm, completed, ev, ep, rec = play(["no code", PRINT_SET, COMPLETE], tmp=tmp, full=True)
    e = events(msgs, rec, ep.end, SRC, len(llm.requests[0]))
    n = len(llm.requests[0])
    assert [x["n"] for x in e] == list(range(1, len(e) + 1)) and all(list(x)[0] == "n" for x in e)
    assert e[0]["event"] == "prompt" and e[0]["messages"] == msgs[:n]  # event 1: the whole first request, demo turns too
    assert e[0]["template"] == "src/starting_prompt.md" and "instruction" in e[0]["slots"] and "tools" not in e[0]
    assert [x["event"] for x in e[1:]] == ["model", "bridge", "env"] * 3 + ["bridge"]
    assert [x["call"] for x in e if x["event"] == "bridge"] == ["send"] * 3 + ["end"]
    assert [x["sent"] for x in e if x.get("call") == "send"] == rec.codes()
    assert not any(k in x for x in e for k in ("turn", "step", "code")) and not any("call" in x for x in e if x["event"] == "model")


def test_bridge_calls_keep_the_order_they_were_made():
    """06.12 (ревью): повторный start после шага стоит в журнале после send этого шага — по времени."""
    import types
    template = (SRC / "starting_prompt.md").read_text().lstrip()
    a1 = {"role": "assistant", "content": "```python\nprint(1)\n```"}
    o1 = {"role": "user", "content": "Output:\n```\n1\n```\n\n"}
    msgs = [{"role": "user", "content": "the prompt"}, a1, o1]
    rec = types.SimpleNamespace(calls=[{"call": "start", "text": "other text", "out": "the prompt", "after_model": 0},
                                       {"call": "send", "code": "print(1)", "out": "1\n", "after_model": 1},
                                       {"call": "start", "text": "again", "out": "again", "after_model": 1}])
    assert template != "other text"
    e = events(msgs, rec, {"reason": "finished"}, SRC, 1)
    assert [(x["n"], x["event"], x.get("call")) for x in e] == [
        (1, "prompt", None), (2, "model", None), (3, "bridge", "send"), (4, "bridge", "start"), (5, "env", None), (6, "bridge", "end")]
    assert e[0]["text"] == "other text" and e[3]["text"] == "again" and e[2]["sent"] == "print(1)"
