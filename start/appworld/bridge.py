"""Bridge to the AppWorld benchmark. Not part of the harness: do not edit.

This is the only place that knows the benchmark. The benchmark runs as a separate process (a black
box): AppWorld's own agent loop as published, with the harness as the agent; the bridge only carries
the harness's requests to it:
  - start(text): renders `text` as a Jinja2 template with this task's values and returns it.
    The variables (slots) are fixed by the benchmark:
      {{ instruction }}                  the task, in the supervisor's words
      {{ main_user.first_name }}, {{ main_user.last_name }}, {{ main_user.email }},
      {{ main_user.phone_number }}       the supervisor, on whose behalf the agent works
      {{ app_descriptions }}             the apps of this task with their descriptions, as JSON
    Their values are available to the harness only through start().
  - send(code): the loop runs Python code in the task's REPL, where `apis` gives access to the apps;
    variables persist between calls. Returns what the code printed, or the error. Every call of send
    is a step; the loop allows STEP_LIMIT steps and ends the episode when the task has been marked
    complete (the code called apis.supervisor.complete_task).
  - finished, end: whether the loop has ended the episode, and how: {"reason": "finished" | "step limit" |
    "error", ...}.

Success is checked by the benchmark after the episode; the agent never sees anything about it.
The model reaches the harness through guard(): the same reply REPEATS times in a row ends the episode
(end: "error", detail "repeated reply").
"""
import json
import urllib.request

STEP_LIMIT = 50  # steps (calls of send) per episode


class Episode:
    def __init__(self, url):
        self.url = url.rstrip("/")
        self.steps = 0
        self.finished = False
        self.end = None
        self._call("/start", {})

    def _call(self, path, payload=None):
        data = None if payload is None else json.dumps(payload).encode()
        req = urllib.request.Request(self.url + path, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=900) as r:
            return json.loads(r.read())

    def start(self, text):
        return self._call("/fill", {"text": text})

    def send(self, code):
        assert not self.finished, "the episode is over"
        out = self._call("/execute", {"code": code})
        self.steps += 1
        if out["finish"]:
            self.finished = True
            self.end = {k: v for k, v in out["end"].items() if k != "steps"}
        return out["output"]


REPEATS = 3  # the same model reply this many times in a row ends the episode (guard)


class Loop(Exception):
    """guard() ended the episode: the model sent the same reply REPEATS times in a row."""


def _same(m):
    calls = [(c["function"]["name"], c["function"]["arguments"]) for c in m.get("tool_calls") or []]
    return m.get("content"), calls


def guard(episode, llm):
    """The model as the harness gets it, with a crude guard of the stand (not part of the harness): before
    each call, if the model's last REPEATS replies in the conversation are the same, the episode ends with
    end = {"reason": "error", "detail": "repeated reply"} and Loop is raised."""
    def call(messages, *args, **kwargs):
        last = [_same(m) for m in messages if m.get("role") == "assistant"][-REPEATS:]
        if len(last) == REPEATS and all(x == last[0] for x in last):
            episode.finished = True
            episode.end = {"reason": "error", "detail": "repeated reply"}
            raise Loop()
        return llm(messages, *args, **kwargs)
    return call
