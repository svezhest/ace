"""What a role is told: system prompts, first messages, notes of the harness, tool descriptions. (What a tool answers is
in the code of the role, next to the check it reports.)

A file is a template: {{name}} is a slot filled by the role that uses it."""
import json
import re
from pathlib import Path

HERE = Path(__file__).parent
SLOT = re.compile(r"\{\{(\w+)\}\}")


def fill(template, **values):
    used = set()

    def value(slot):
        used.add(slot.group(1))
        return str(values[slot.group(1)])
    text = SLOT.sub(value, template)
    assert used == set(values), f"slots {sorted(used)}, values {sorted(values)}"
    return text


def text(name, **values):
    return fill((HERE / name).read_text().removesuffix("\n"), **values)


def data(name):
    return json.loads((HERE / name).read_text())


def notes(role):
    return data(f"{role}/notes.json")


def tools(role):
    return {tool["function"]["name"]: tool for tool in data(f"{role}/tools.json")}
