"""The event log of an AppWorld episode: the task runs the code of the model's reply (benches/common/text/events.py
says what the events of such a task are).

What a start adds: the prompt and every later start have what start filled ("template": the file in src/, "slots":
the values put into its slots; or "text", when the text is not that file)."""
import re
from pathlib import Path

from benches.common.text import events as of_text_task

SLOT = re.compile(r"\{\{\s*([\w.]+)\s*\}\}")


def slots_of(template, text):
    parts = SLOT.split(template)
    pattern = "".join(re.escape(part) if at % 2 == 0 else r"(.*?)" for at, part in enumerate(parts)) + r"\Z"
    filled = re.match(pattern, text, flags=re.DOTALL)
    if not filled:
        return None
    slots = {}
    for name, value in zip(parts[1::2], filled.groups()):
        slots.setdefault(name, value)
    return slots


def events(conversation, recorder, end, src, replies, requests):
    template = (Path(src) / "starting_prompt.md").read_text()

    def what_start_filled(start):
        text, = start["asked"]
        slots = slots_of(text, start["out"]) if text == template.lstrip() else None
        return {"text": text} if slots is None else {"template": "src/starting_prompt.md", "slots": slots}
    return of_text_task.events(conversation, recorder, end, src, replies, requests, what_start_filled)
