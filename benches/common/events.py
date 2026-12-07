"""The event log of an episode (logs/run_N.jsonl: one event per line, "n" is its number), whatever the benchmark.

Event 1 is the prompt: "messages" (and "tools") of the first request to the model, with what the bridge's start
gave. Then:
model — the model's reply, as the model client returned it;
bridge — a call of the bridge: start, send, or end (how the episode ended);
env — a message of the benchmark, as the model received it;
harness — what the harness did to the conversation: a message it added ("from": its file in src/), or what it did
with the reply of event "reply" ("message": what it put into the conversation in place of the reply; "kept": false —
it did not put the reply into the conversation), or "history" — it changed earlier messages, and the conversation
is now this list. A reply with no such event after it is in the conversation as the model wrote it.

So the conversation the model saw can always be rebuilt from the events (nrhsi/replay/recording.py)."""
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from nrhsi.replay.recording import Recording, canonical, same


@dataclass
class Step:
    """What became of the conversation from one call of the model to the next one, or to the end of the episode."""
    reply: Optional[dict]      # as the model client returned it; None — the call gave no reply
    history: Optional[list]    # the conversation after the step, when it is not the one before it with messages added
    kept_as: Optional[dict]    # the reply as the harness put it into the conversation; None — it did not put it
    added: list                # the messages the harness put after the reply


def steps(requests, replies, conversation):
    """requests: the conversation at each call of the model (copies); conversation: at the end of the episode."""
    at_each_call = requests + [conversation]
    for number, (before, after) in enumerate(zip(at_each_call, at_each_call[1:])):
        reply = replies[number] if number < len(replies) else None
        new = after[len(before):]
        reply_at = None
        if reply is not None:
            reply_at = next((at for at, message in enumerate(new) if message["role"] == "assistant"), None)
        if not same(after[:len(before)], before) or reply_at:    # earlier messages changed, or new ones stand before the reply
            yield Step(reply, after, None, [])
        elif reply_at == 0:
            yield Step(reply, None, new[0], new[1:])
        else:
            yield Step(reply, None, None, new)


def prompt_event(requests, conversation):
    return {"event": "prompt", "messages": (requests + [conversation])[0]}


def model_event(reply):
    return {"event": "model", "message": reply}


def about_the_reply(step, model):
    """-> the harness event about the reply of the step, in a list; none if the reply is in the conversation as it is."""
    if step.reply is None:
        return []
    if step.kept_as is None:
        return [{"event": "harness", "reply": model, "kept": False}]
    if canonical(step.kept_as) != canonical(step.reply):
        return [{"event": "harness", "reply": model, "message": step.kept_as}]
    return []


def prompt_files(src):
    """-> {the text of a prompt file of src/: its name}"""
    return {path.read_text(): f"src/{path.name}" for path in sorted(Path(src).glob("*.md"))}


def harness_message(message, files):
    text = message.get("content") or ""
    return {"event": "harness", **({"from": files[text]} if text in files else {}), "message": message}


def complete(events, end, conversation):
    """Adds how the episode ended and numbers the events; checks that they hold the conversation, in order."""
    events = events + [{"event": "bridge", "call": "end", **(end or {"reason": "stopped"})}]
    for event in events:
        if "reply" in event:
            event["reply"] = next(number for number, other in enumerate(events, 1) if other is event["reply"])
    events = [{"n": number, **event} for number, event in enumerate(events, 1)]
    assert same(Recording(events).conversation, conversation)
    return events
