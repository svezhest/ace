"""Event log of one episode (logs/run_N.jsonl), from the conversation and the record of the bridge's calls.

One event per line, in the order of time; "n" is its number. Event 1 is the prompt: "messages" (and "tools")
of the first request to the model, with what the bridge's start gave ("env": the numbers of the messages that
are the task's own; "not_shown": the task's messages the harness did not put into the conversation). Then:
model — the model's reply; bridge — send (the reply was handed to the task as it is; "not_shown" as above) /
end (how the task ended the episode); env — a message of the task, as the model received it; harness — other
messages of the harness ("from": its file in src/). The messages of event 1 and then the "message" fields in
order are the conversation as the model saw it."""
import json
from pathlib import Path


def _key(m):
    return json.dumps(m, sort_keys=True, ensure_ascii=False)


class Recorder:
    """Wraps the bench side: records what went through the bridge."""

    def __init__(self, bench):
        self.bench, self.calls = bench, []

    def start(self):
        out = self.bench.start()
        self.calls.append({"call": "start", "messages": out["messages"], "status": out["status"]})
        return out

    def interact(self, reply):
        out = self.bench.interact(reply)
        self.calls.append({"call": "send", "reply": reply, "messages": out["messages"], "status": out["status"]})
        return out

    def end_of(self, status):
        return self.bench.end_of(status)

    def sent(self):
        return [c["reply"] for c in self.calls if c["call"] == "send"]

    def env_steps(self):
        return sum(m["role"] == "tool" for c in self.calls for m in c["messages"])


def honest(sent, outputs):
    """Every reply handed to the task is a model reply, in the model's order."""
    keys, i = [_key(o) for o in outputs], 0
    for s in map(_key, sent):
        while i < len(keys) and keys[i] != s:
            i += 1
        if i == len(keys):
            return False
        i += 1
    return True


def numbered(ev, messages):
    """Puts the number first in every event; checks that the events hold the conversation, in order."""
    ev = [{"n": n, **e} for n, e in enumerate(ev, 1)]
    assert [m for e in ev for m in (e["messages"] if "messages" in e else [e["message"]] if "message" in e else [])] == messages
    return ev


def events(messages, rec, end, src, n_first, tools=None):
    """n_first: the number of messages in the first request to the model; tools: the tools of that request."""
    md = {p.read_text(): f"src/{p.name}" for p in sorted(Path(src).glob("*.md"))}
    conv = {_key(m) for m in messages}
    calls = list(rec.calls)
    env_keys = set()

    def hidden(c):
        env_keys.update(_key(m) for m in c["messages"])
        return [m for m in c["messages"] if _key(m) not in conv]

    first = {"event": "prompt", "messages": messages[:n_first]}
    if tools:
        first["tools"] = tools
    if calls and calls[0]["call"] == "start":
        h = hidden(calls.pop(0))
        # the system message is the harness's (built from src/starting_prompt.md), also when its text equals the task's own
        first["task_messages"] = [i for i, m in enumerate(first["messages"], 1)
                                  if m["role"] != "system" and _key(m) in env_keys]
        if h:
            first["not_shown"] = h
    ev = [first]

    def starts():
        """A call of start after the first one: its own bridge event, before the reply that follows it."""
        while calls and calls[0]["call"] == "start":
            h = hidden(calls.pop(0))
            ev.append({"event": "bridge", "call": "start", **({"not_shown": h} if h else {})})

    for m in messages[n_first:]:
        k = _key(m)
        if m["role"] == "assistant":
            starts()
            ev.append({"event": "model", "message": m})
            if calls and _key(calls[0]["reply"]) == k:
                h = hidden(calls.pop(0))
                ev.append({"event": "bridge", "call": "send", **({"not_shown": h} if h else {})})
        elif k in env_keys:
            ev.append({"event": "env", "message": m})
        elif (m.get("content") or "") in md:
            ev.append({"event": "harness", "from": md[m["content"]], "message": m})
        else:
            ev.append({"event": "harness", "message": m})
    starts()
    ev.append({"event": "bridge", "call": "end", **(end or {"reason": "stopped"})})
    return numbered(ev, messages)
