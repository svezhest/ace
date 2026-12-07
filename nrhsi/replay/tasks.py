"""The task of a recorded run, played back to the harness: it answers what the log says it answered.

Two protocols between a harness and its benchmark (benches/NAME/bench.json names one): "reply" — the model's
reply goes to the task as it is; "code" — the harness runs the code of the reply in the task."""
import re

from nrhsi.replay.recording import canonical

TASK_SYSTEM = {"role": "system", "content": "<the task's own system message: not in the log>"}
OUTPUT_HEAD, OUTPUT_TAIL = "Output:\n```\n", "```\n\n"


def recorded_task(protocol, bridge, replay):
    return {"reply": reply_task, "code": code_task}[protocol](bridge, replay)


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


def code_task(bridge, replay):
    log = replay.log
    slots = next((event["slots"] for event in log.events if event.get("slots")), None) or {}
    steps = []
    for position, event in enumerate(log.events):
        if event["event"] == "bridge" and event.get("call") == "send":
            steps.append({"code": event["sent"], "output": recorded_output_of_code(log.events[position + 1:])})

    class Episode:
        def __init__(self):
            self.steps, self.finished, self.end = 0, False, None

        def start(self, text):
            def value(slot):
                name = slot.group(1).strip()
                if name not in slots:
                    replay.stop(kind="bridge", call=replay.model_calls, new=[], old=[],
                                text=f"the prompt asks for slot {{{{ {name} }}}}, not in the log")
                return slots[name]
            return re.sub(r"{{(.*?)}}", value, text)

        def send(self, code):
            if self.steps >= len(steps):
                replay.stop(kind="bridge", call=replay.model_calls, new=[{"role": "code", "content": code}], old=[],
                            text="the harness runs code the log does not have")
            step = steps[self.steps]
            if code != step["code"]:
                replay.stop(kind="bridge", call=replay.model_calls, new=[{"role": "code", "content": code}],
                            old=[{"role": "code", "content": step["code"]}], text="the code run in the task differs")
            self.steps += 1
            replay.task_steps += 1
            if self.steps == len(steps) and log.ended_by_task:
                self.finished, self.end = True, log.end
            return step["output"]

    return Episode()


def recorded_output_of_code(events_after_send):
    for event in events_after_send:
        if event["event"] == "env":
            return bare_output(event["message"]["content"])
        if event["event"] == "model" or (event["event"] == "bridge" and event.get("call") != "start"):
            return None
    return None


def bare_output(content):
    wrapped = content.startswith(OUTPUT_HEAD) and content.endswith(OUTPUT_TAIL)
    return content[len(OUTPUT_HEAD):-len(OUTPUT_TAIL)] if wrapped else content
