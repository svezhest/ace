"""The event log of an episode whose task takes the model's reply as it is (benches/common/events.py says what
an event is).

What the bridge adds to the events: the prompt has "task_messages" (the numbers of the messages that are the
task's own) and "not_shown" (the task's messages the harness did not put into the conversation); a send has
"not_shown" as well, and "sent" when what was handed to the task is not the reply as the model wrote it."""
from benches.common.episode import in_order
from benches.common.events import about_the_reply, complete, harness_message, model_event, prompt_event, prompt_files, steps
from nrhsi.replay.recording import canonical


class Recorder:
    """Stands between the bridge and the task: records what went through."""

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

    def sent(self):
        return [call["reply"] for call in self.calls if call["call"] == "send"]

    def env_steps(self):
        return sum(message["role"] == "tool" for call in self.calls for message in call["messages"])


def honest(sent, replies):
    """Every reply handed to the task is a model reply, in the model's order."""
    return in_order(sent, replies, lambda handed, reply: canonical(handed) == canonical(reply))


class Calls:
    """The recorded calls of the bridge, put into the log one by one in the order they were made."""

    def __init__(self, calls, conversation):
        self.waiting = list(calls)
        self.in_conversation = {canonical(message) for message in conversation}
        self.of_task = set()    # the messages of the task in the calls put into the log so far

    def next_is(self, call):
        return bool(self.waiting) and self.waiting[0]["call"] == call

    def take(self):
        """-> {"not_shown": the messages of the next call that are not in the conversation}, or {} if all are."""
        call = self.waiting.pop(0)
        self.of_task.update(canonical(message) for message in call["messages"])
        not_shown = [message for message in call["messages"] if canonical(message) not in self.in_conversation]
        return {"not_shown": not_shown} if not_shown else {}

    def starts(self):
        """A call of start after the first one is an event of its own, before the reply that follows it."""
        events = []
        while self.next_is("start"):
            events.append({"event": "bridge", "call": "start", **self.take()})
        return events

    def send(self, reply, kept_as=None):
        """-> the send that handed the task this reply, as the model wrote it or as the harness kept it, in a list;
        none if the next call is not that."""
        forms = [canonical(reply)] + ([canonical(kept_as)] if kept_as is not None else [])
        if not self.next_is("send") or canonical(self.waiting[0]["reply"]) not in forms:
            return []
        sent = self.waiting[0]["reply"]
        return [{"event": "bridge", "call": "send", **({} if canonical(sent) == forms[0] else {"sent": sent}), **self.take()}]

    def said(self, message):
        return canonical(message) in self.of_task


def events(conversation, recorder, end, src, replies, requests, tools=None):
    """replies: as the model client returned them; requests: the conversation at each call of the model (copies);
    tools: the tools of the first request."""
    files, calls = prompt_files(src), Calls(recorder.calls, conversation)
    prompt = prompt_event(requests, conversation)
    if tools:
        prompt["tools"] = tools
    if calls.next_is("start"):
        not_shown = calls.take()
        # the system message is the harness's (built from src/starting_prompt.md), also when its text equals the task's own
        prompt["task_messages"] = [number for number, message in enumerate(prompt["messages"], 1)
                                   if message["role"] != "system" and calls.said(message)]
        prompt.update(not_shown)
    log = [prompt]
    for step in steps(requests, replies, conversation):
        model = None
        if step.reply is not None:
            model = model_event(step.reply)
            log += calls.starts() + [model]
        if step.history is not None:
            if model:
                log += calls.send(step.reply)
            log.append({"event": "harness", "history": step.history})
            continue
        log += about_the_reply(step, model)
        if model:
            log += calls.send(step.reply, step.kept_as)
        log += [{"event": "env", "message": message} if calls.said(message) else harness_message(message, files)
                for message in step.added]
    return complete(log + calls.starts(), end, conversation)
