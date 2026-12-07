"""The events of a run read back: the conversation the model saw, and every call of the model."""
import json
from dataclasses import dataclass


def canonical(message):
    return json.dumps(message, sort_keys=True, ensure_ascii=False)


def same(messages, others):
    return [canonical(message) for message in messages] == [canonical(message) for message in others]


@dataclass
class ModelCall:
    event: int
    reply: dict
    conversation: list
    sources: list


class Recording:
    """`conversation` is what the model had seen by the end of the run; `sources[i]` is the event its message i
    came from. A call of the model holds the same two lists as they were just before the call."""

    def __init__(self, events):
        self.events = events
        self.conversation, self.sources, self.calls = [], [], []
        position_of_reply = {}
        for n, event in enumerate(self.events, 1):
            assert event.get("n") == n, f"line {n} is not event {n}"
            if "history" in event:
                self.conversation, self.sources = list(event["history"]), [n] * len(event["history"])
                position_of_reply = {}
            elif event["event"] == "model":
                self.calls.append(ModelCall(n, event["message"], list(self.conversation), list(self.sources)))
                position_of_reply[n] = len(self.conversation)
                self.say(event["message"], n)
            elif "reply" in event:
                position = position_of_reply.pop(event["reply"])
                if event.get("kept") is False:
                    del self.conversation[position], self.sources[position]
                    position_of_reply = {reply: later - (later > position) for reply, later in position_of_reply.items()}
                else:
                    self.conversation[position] = event["message"]
            else:
                for message in messages_of(event):
                    self.say(message, n)
        last = self.events[-1] if self.events[-1].get("call") == "end" else {}
        self.end = {field: value for field, value in last.items() if field not in ("n", "event", "call")}

    @classmethod
    def read(cls, path):
        return cls([json.loads(line) for line in open(path)])

    def say(self, message, event):
        self.conversation.append(message)
        self.sources.append(event)

    @property
    def prompt(self):
        return self.events[0] if self.events and self.events[0]["event"] == "prompt" else {}

    @property
    def ended_by_task(self):
        return self.end.get("reason") not in (None, "stopped") and self.end.get("detail") != "repeated reply"

    @property
    def stopped_by_stand(self):
        return self.end.get("reason") == "stopped"

    @property
    def ended_by_guard(self):
        return self.end.get("detail") == "repeated reply"

    @property
    def harness_events_recorded(self):
        """Logs made before the harness's own changes to the conversation were recorded as events."""
        return any("reply" in event or "history" in event for event in self.events)

    def task_steps_before(self, call):
        return sum(1 for event in self.events[:call.event - 1] if event["event"] == "bridge" and event.get("call") == "send")


def messages_of(event):
    if "messages" in event:
        return event["messages"]
    return [event["message"]] if "message" in event else []
