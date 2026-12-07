"""The event log of an episode whose task takes the model's reply as it is (benches/common/events.py says what
an event is).

What the bridge adds to the events: the prompt has "task_messages" (the numbers of the messages that are the
task's own) and "not_shown" (the task's messages the harness did not put into the conversation); a send has
"not_shown" as well, and "sent" when what was handed to the task is not the reply as the model wrote it."""
from benches.common.events import (complete, harness_event_about_reply, harness_message, model_event,
                                   names_of_prompt_files_by_text, prompt_event, steps)
from nrhsi.replay.recording import canonical


class Recorder:
    def __init__(self, task):
        self.task, self.calls = task, []

    def start(self):
        answer = self.task.start()
        self.calls.append({"call": "start", "messages": answer["messages"], "status": answer["status"]})
        return answer

    def interact(self, reply):
        answer = self.task.interact(reply)
        self.calls.append({"call": "send", "reply": reply, "messages": answer["messages"], "status": answer["status"]})
        return answer

    def end_of(self, status):
        return self.task.end_of(status)

    def env_steps(self):
        return sum(message["role"] == "tool" for call in self.calls for message in call["messages"])


class Calls:
    def __init__(self, calls, conversation):
        self.waiting = list(calls)
        self.in_conversation = {canonical(message) for message in conversation}
        self.of_task = set()    # the messages of the task in the calls put into the log so far

    def next_is(self, call):
        return bool(self.waiting) and self.waiting[0]["call"] == call

    def take_next(self):
        call = self.waiting.pop(0)
        self.of_task.update(canonical(message) for message in call["messages"])
        not_shown = [message for message in call["messages"] if canonical(message) not in self.in_conversation]
        return {"not_shown": not_shown} if not_shown else {}

    def events_of_starts(self):
        events = []
        while self.next_is("start"):
            events.append({"event": "bridge", "call": "start", **self.take_next()})
        return events

    def event_of_send(self, reply, kept_as=None):
        forms = [canonical(reply)] + ([canonical(kept_as)] if kept_as is not None else [])
        if not self.next_is("send") or canonical(self.waiting[0]["reply"]) not in forms:
            return []
        sent = self.waiting[0]["reply"]
        return [{"event": "bridge", "call": "send", **({} if canonical(sent) == forms[0] else {"sent": sent}), **self.take_next()}]

    def said(self, message):
        return canonical(message) in self.of_task


def events(conversation, recorder, end, src, replies, requests, tools=None):
    files, calls = names_of_prompt_files_by_text(src), Calls(recorder.calls, conversation)
    prompt = prompt_event(requests, conversation)
    if tools:
        prompt["tools"] = tools
    if calls.next_is("start"):
        not_shown = calls.take_next()
        # the system message is the harness's (built from src/starting_prompt.md), also when its text equals the task's own
        prompt["task_messages"] = [number for number, message in enumerate(prompt["messages"], 1)
                                   if message["role"] != "system" and calls.said(message)]
        prompt.update(not_shown)
    log = [prompt]
    for step in steps(requests, replies, conversation):
        model = None
        if step.reply is not None:
            model = model_event(step.reply)
            log += calls.events_of_starts() + [model]
        if step.history is not None:
            if model:
                log += calls.event_of_send(step.reply)
            log.append({"event": "harness", "history": step.history})
            continue
        log += harness_event_about_reply(step, model)
        if model:
            log += calls.event_of_send(step.reply, step.kept_as)
        log += [{"event": "env", "message": message} if calls.said(message) else harness_message(message, files)
                for message in step.added]
    return complete(log + calls.events_of_starts(), end, conversation)
