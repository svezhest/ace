"""Event log of one episode (logs/run_N.jsonl), from the conversation and the record of the bridge's calls.

One event per line, in the order of time; "n" is its number. Event 1 is the prompt: "messages" of the first
request to the model, with what the bridge's start filled it with ("template": the file in src/, "slots": the
values put into its slots). Then: model — the model's reply; bridge — send ("sent": the code handed to the
benchmark's loop) / end (how the loop ended the episode); env — a message with the benchmark's output, as the
model received it; harness — other messages of the harness ("from": its file in src/). The messages of event 1
and then the "message" fields in order are the conversation as the model saw it."""
import re
from pathlib import Path

SLOT = re.compile(r"\{\{\s*([\w.]+)\s*\}\}")


def slots_of(template, text):
    """Values of the {{ x }} slots of the template in the filled text -> {name: value}, or None."""
    parts = SLOT.split(template)
    rx = "".join(re.escape(p) if i % 2 == 0 else r"(.*?)" for i, p in enumerate(parts)) + r"\Z"
    m = re.match(rx, text, flags=re.DOTALL)
    if not m:
        return None
    out = {}
    for n, v in zip(parts[1::2], m.groups()):
        out.setdefault(n, v)
    return out


class Recorder:
    """Records the bridge's calls (start, send) of one episode, with the number of model calls so far."""

    def __init__(self, episode, llm):
        self.calls = []
        start, send = episode.start, episode.send

        def rec_start(text):
            out = start(text)
            self.calls.append({"call": "start", "text": text, "out": out, "after_model": len(llm.calls)})
            return out

        def rec_send(code):
            out = send(code)
            self.calls.append({"call": "send", "code": code, "out": out, "after_model": len(llm.calls)})
            return out
        episode.start, episode.send = rec_start, rec_send

    def codes(self):
        return [c["code"] for c in self.calls if c["call"] == "send"]


def honest(codes, outputs):
    """Every code run by the benchmark comes from a model reply (each of its lines is in the reply), in order."""
    i = 0
    for code in codes:
        lines = [x.strip() for x in code.splitlines() if x.strip()]
        while i < len(outputs) and not all(x in (outputs[i].get("content") or "") for x in lines):
            i += 1
        if i == len(outputs):
            return False
        i += 1
    return True


def numbered(ev, messages):
    """Puts the number first in every event; checks that the events hold the conversation, in order."""
    ev = [{"n": n, **e} for n, e in enumerate(ev, 1)]
    assert [m for e in ev for m in (e["messages"] if "messages" in e else [e["message"]] if "message" in e else [])] == messages
    return ev


def events(messages, rec, end, src, n_first):
    """n_first: the number of messages in the first request to the model (the prompt, before any reply).
    A call of start after the first one is its own bridge event (start), at its place in time."""
    md = {p.read_text(): f"src/{p.name}" for p in sorted(Path(src).glob("*.md"))}
    template = (Path(src) / "starting_prompt.md").read_text()
    calls = list(rec.calls)

    def filled(c):
        s = slots_of(c["text"], c["out"]) if c["text"] == template.lstrip() else None
        return {"template": "src/starting_prompt.md", "slots": s} if s is not None else {"text": c["text"]}

    ev, model_n, pending = [{"event": "prompt", "messages": messages[:n_first]}], 0, None
    first = next((c for c in calls if c["call"] == "start"), None)
    if first is not None:
        calls.remove(first)
        ev[0].update(filled(first))

    def bridge():
        """The calls made by now, in the order they were made."""
        nonlocal pending
        while calls and calls[0]["after_model"] <= model_n:
            c = calls.pop(0)
            if c["call"] == "start":
                ev.append({"event": "bridge", "call": "start", **filled(c)})
            else:
                pending = c
                ev.append({"event": "bridge", "call": "send", "sent": c["code"]})

    bridge()
    for m in messages[n_first:]:
        c = m.get("content") or ""
        if m["role"] == "assistant":
            model_n += 1
            ev.append({"event": "model", "message": m})
            bridge()
        elif pending is not None and m["role"] == "user" and (pending["out"] or "") in c:
            ev.append({"event": "env", "message": m})
            pending = None
        elif c in md:
            ev.append({"event": "harness", "from": md[c], "message": m})
        else:
            ev.append({"event": "harness", "message": m})
    ev.append({"event": "bridge", "call": "end", **(end or {"reason": "stopped"})})
    return numbered(ev, messages)
