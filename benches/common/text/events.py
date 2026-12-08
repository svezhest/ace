"""The event log of an episode whose task is sent a text and answers with a text (benches/common/events.py says
what an event is). The harness takes the text out of the model's reply — code to run, an action to take — and
gives the model the task's answer inside a message of its own.

What the bridge adds to the events: a send has "sent", the text handed to the task; an env message is the answer
to a send, as the model received it. What a start adds is the benchmark's to say (`start_in_log`)."""
from benches.common.events import (complete, harness_event_about_reply, harness_message, model_event,
                                   names_of_prompt_files_by_text, prompt_event, steps)


class Recorder:
    def __init__(self, episode, llm):
        self.calls = []
        start, send = episode.start, episode.send

        def recorded_start(*asked):
            answer = start(*asked)
            self.calls.append({"call": "start", "asked": asked, "out": answer, "after_model": len(llm.calls)})
            return answer

        def recorded_send(text):
            answer = send(text)
            self.calls.append({"call": "send", "sent": text, "out": answer, "after_model": len(llm.calls)})
            return answer
        episode.start, episode.send = recorded_start, recorded_send


class Calls:
    def __init__(self, calls, start_in_log):
        self.waiting, self.start_in_log = list(calls), start_in_log

    def first_start(self):
        first = next((call for call in self.waiting if call["call"] == "start"), None)
        if first is None:
            return {}
        self.waiting.remove(first)
        return self.start_in_log(first)

    def made_by(self, model_calls):
        made = [call for call in self.waiting if call["after_model"] <= model_calls]
        self.waiting = [call for call in self.waiting if call["after_model"] > model_calls]
        return made

    def events(self, calls):
        return [{"event": "bridge", "call": "start", **self.start_in_log(call)} if call["call"] == "start" else
                {"event": "bridge", "call": "send", "sent": call["sent"]} for call in calls]


def behind(message, made):
    send = next((call for call in made if call["call"] == "send"), None)
    if send is None or message["role"] != "user" or (send["out"] or "") not in (message.get("content") or ""):
        return None
    count = made.index(send) + 1
    while count < len(made) and made[count]["call"] == "start":
        count += 1
    taken, made[:] = made[:count], made[count:]
    return taken


def nothing_about_a_start(start):
    return {}


def events(conversation, recorder, end, src, replies, requests, start_in_log=nothing_about_a_start):
    files, calls = names_of_prompt_files_by_text(src), Calls(recorder.calls, start_in_log)
    log = [{**prompt_event(requests, conversation), **calls.first_start()}]
    log += calls.events(calls.made_by(0))
    for number, step in enumerate(steps(requests, replies, conversation), 1):
        model = model_event(step.reply) if step.reply is not None else None
        log += [model] if model else []
        made = calls.made_by(number)
        if step.history is not None:
            log += calls.events(made) + [{"event": "harness", "history": step.history}]
            continue
        log += harness_event_about_reply(step, model)
        for message in step.added:
            calls_behind = behind(message, made)
            if calls_behind is None:
                log.append(harness_message(message, files))
            else:
                log += calls.events(calls_behind) + [{"event": "env", "message": message}]
        log += calls.events(made)
    return complete(log + calls.events(calls.waiting), end, conversation)
