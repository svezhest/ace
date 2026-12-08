"""The task of a recorded run, played back to the harness: it answers what the log says it answered.

Three protocols between a harness and its benchmark (benches/NAME/bench.json names one): "reply" — the model's
reply goes to the task as it is; "code" — the harness runs the code of the reply in the task; "action" — the
harness hands the task the action the reply names. In the last two the task is sent a text and answers with a
text, which the harness shows the model inside a message of its own."""
import re

from nrhsi.replay.recording import canonical

TASK_SYSTEM = {"role": "system", "content": "<the task's own system message: not in the log>"}
AROUND_THE_ANSWER = {"reply": ("", ""), "code": ("Output:\n```\n", "```\n\n"), "action": ("", "\n> ")}
NOT_IN_THE_LOG = {"code": "the harness runs code the log does not have",
                  "action": "the harness takes an action the log does not have"}
DIFFERS = {"code": "the code run in the task differs", "action": "the action taken in the task differs"}


def recorded_task(protocol, bridge, replay):
    return {"reply": reply_task, "code": code_task, "action": action_task}[protocol](bridge, replay)


def reply_task(bridge, replay):
    log, prompt = replay.log, replay.log.prompt
    step = {"hidden": list(prompt.get("not_shown") or []),
            "shown": [prompt["messages"][number - 1] for number in prompt.get("task_messages") or []]}
    steps, sent, last_reply = [step], [], None
    for event in log.events[1:]:
        if event["event"] == "model":
            last_reply = event["message"]
        elif event["event"] == "bridge" and event["call"] == "send":
            step = {"hidden": list(event.get("not_shown") or []), "shown": []}
            steps.append(step)
            sent.append(event.get("sent", last_reply))
        elif event["event"] == "env":
            step["shown"].append(event["message"])

    class Task:
        def start(self):
            return {"messages": [TASK_SYSTEM] + steps[0]["shown"] + steps[0]["hidden"], "status": "running", "finish": False}

        def interact(self, reply):
            replay.task_steps += 1
            taken = replay.task_steps
            if taken >= len(steps):
                replay.stop(kind="bridge", call=replay.model_calls, new=[reply], old=[],
                            text="the harness hands the task a reply the log does not have")
            if canonical(reply) != canonical(sent[taken - 1]):
                replay.stop(kind="bridge", call=replay.model_calls, new=[reply], old=[sent[taken - 1]],
                            text="the reply handed to the task differs")
            last = taken + 1 == len(steps) and log.ended_by_task
            return {"messages": steps[taken]["shown"] + steps[taken]["hidden"],
                    "status": log.end.get("status", "running") if last else "running", "finish": last}

        def end_of(self, status):
            return log.end

    return bridge.Episode(Task())


class SentTexts:
    """The task of a log that was sent texts: every send is answered with what the log says it was answered."""

    def __init__(self, protocol, replay):
        self.protocol, self.replay = protocol, replay
        events = replay.log.events
        self.recorded = [{"sent": event["sent"], "answer": recorded_answer(protocol, events[position + 1:])}
                         for position, event in enumerate(events)
                         if event["event"] == "bridge" and event.get("call") == "send"]
        self.steps, self.finished, self.end = 0, False, None

    def send(self, text):
        replay, log = self.replay, self.replay.log
        now = [{"role": self.protocol, "content": text}]
        if self.steps >= len(self.recorded):
            replay.stop(kind="bridge", call=replay.model_calls, new=now, old=[], text=NOT_IN_THE_LOG[self.protocol])
        step = self.recorded[self.steps]
        if text != step["sent"]:
            replay.stop(kind="bridge", call=replay.model_calls, new=now,
                        old=[{"role": self.protocol, "content": step["sent"]}], text=DIFFERS[self.protocol])
        self.steps += 1
        replay.task_steps += 1
        if self.steps == len(self.recorded) and log.ended_by_task:
            self.finished, self.end = True, log.end
        return step["answer"]


def code_task(bridge, replay):
    log = replay.log
    slots = next((event["slots"] for event in log.events if event.get("slots")), None) or {}

    class Episode(SentTexts):
        def start(self, text):
            def value(slot):
                name = slot.group(1).strip()
                if name not in slots:
                    replay.stop(kind="bridge", call=replay.model_calls, new=[], old=[],
                                text=f"the prompt asks for slot {{{{ {name} }}}}, not in the log")
                return slots[name]
            return re.sub(r"{{(.*?)}}", value, text)

    return Episode("code", replay)


def action_task(bridge, replay):
    first_text_of_the_task = next(message for message in replay.log.prompt["messages"] if message["role"] == "user")

    class Episode(SentTexts):
        def start(self):
            return bare_answer("action", first_text_of_the_task["content"])

    return Episode("action", replay)


def recorded_answer(protocol, events_after_send):
    for event in events_after_send:
        if event["event"] == "env":
            return bare_answer(protocol, event["message"]["content"])
        if event["event"] == "model" or (event["event"] == "bridge" and event.get("call") != "start"):
            return None
    return None


def bare_answer(protocol, content):
    head, tail = AROUND_THE_ANSWER[protocol]
    wrapped = content.startswith(head) and content.endswith(tail)
    return content[len(head):len(content) - len(tail)] if wrapped else content
