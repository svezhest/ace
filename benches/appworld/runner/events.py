"""The event log of an AppWorld episode: the task runs the code of the model's reply (benches/common/events.py
says what an event is).

What the bridge adds to the events: the prompt and every later start have what start filled ("template": the file
in src/, "slots": the values put into its slots; or "text", when the text is not that file); a send has "sent":
the code handed to the benchmark's loop. An env message is the output of a send, as the model received it."""
import re
from pathlib import Path

from benches.common.episode import in_order
from benches.common.events import (about_the_reply, complete, harness_message, model_event, prompt_event, prompt_files,
                                   steps)

SLOT = re.compile(r"\{\{\s*([\w.]+)\s*\}\}")


def slots_of(template, text):
    """The values of the {{ x }} slots of the template in the filled text -> {name: value}, or None."""
    parts = SLOT.split(template)
    pattern = "".join(re.escape(part) if at % 2 == 0 else r"(.*?)" for at, part in enumerate(parts)) + r"\Z"
    filled = re.match(pattern, text, flags=re.DOTALL)
    if not filled:
        return None
    slots = {}
    for name, value in zip(parts[1::2], filled.groups()):
        slots.setdefault(name, value)
    return slots


class Recorder:
    """Records the bridge's calls (start, send) of one episode, with the number of model calls so far."""

    def __init__(self, episode, llm):
        self.calls = []
        start, send = episode.start, episode.send

        def recorded_start(text):
            filled = start(text)
            self.calls.append({"call": "start", "text": text, "out": filled, "after_model": len(llm.calls)})
            return filled

        def recorded_send(code):
            output = send(code)
            self.calls.append({"call": "send", "code": code, "out": output, "after_model": len(llm.calls)})
            return output
        episode.start, episode.send = recorded_start, recorded_send

    def codes(self):
        return [call["code"] for call in self.calls if call["call"] == "send"]


def honest(codes, replies):
    """Every code run by the benchmark comes from a model reply (each of its lines is in the reply), in order."""
    def lines_are_in(code, reply):
        return all(line.strip() in (reply.get("content") or "") for line in code.splitlines() if line.strip())
    return in_order(codes, replies, lines_are_in)


class Calls:
    """The recorded calls of the bridge, put into the log in the order they were made."""

    def __init__(self, calls, src):
        self.waiting = list(calls)
        self.template = (Path(src) / "starting_prompt.md").read_text()

    def first_start(self):
        """-> what the first call of start filled the prompt with: the fields of the prompt event."""
        first = next((call for call in self.waiting if call["call"] == "start"), None)
        if first is None:
            return {}
        self.waiting.remove(first)
        return self.filled(first)

    def filled(self, start):
        slots = slots_of(start["text"], start["out"]) if start["text"] == self.template.lstrip() else None
        return {"text": start["text"]} if slots is None else {"template": "src/starting_prompt.md", "slots": slots}

    def made_by(self, model_calls):
        """Takes the calls made by the time the model had replied `model_calls` times."""
        made = [call for call in self.waiting if call["after_model"] <= model_calls]
        self.waiting = [call for call in self.waiting if call["after_model"] > model_calls]
        return made

    def events(self, calls):
        return [{"event": "bridge", "call": "start", **self.filled(call)} if call["call"] == "start" else
                {"event": "bridge", "call": "send", "sent": call["code"]} for call in calls]


def behind(message, made):
    """Takes from `made` the calls that stand behind a message the harness added: up to the next send, if the
    message is a user message with its output, and the starts right after it -> those calls; None if the message
    is the harness's own."""
    send = next((call for call in made if call["call"] == "send"), None)
    if send is None or message["role"] != "user" or (send["out"] or "") not in (message.get("content") or ""):
        return None
    count = made.index(send) + 1
    while count < len(made) and made[count]["call"] == "start":
        count += 1
    taken, made[:] = made[:count], made[count:]
    return taken


def events(conversation, recorder, end, src, replies, requests):
    """replies: as the model client returned them; requests: the conversation at each call of the model (copies)."""
    files, calls = prompt_files(src), Calls(recorder.calls, src)
    log = [{**prompt_event(requests, conversation), **calls.first_start()}]
    log += calls.events(calls.made_by(0))
    for number, step in enumerate(steps(requests, replies, conversation), 1):
        model = model_event(step.reply) if step.reply is not None else None
        log += [model] if model else []
        made = calls.made_by(number)
        if step.history is not None:
            log += calls.events(made) + [{"event": "harness", "history": step.history}]
            continue
        log += about_the_reply(step, model)
        for message in step.added:
            calls_behind = behind(message, made)
            if calls_behind is None:
                log.append(harness_message(message, files))
            else:
                log += calls.events(calls_behind) + [{"event": "env", "message": message}]
        log += calls.events(made)
    return complete(log + calls.events(calls.waiting), end, conversation)
