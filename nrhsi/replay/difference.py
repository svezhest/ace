"""What the harness does differently from the log at the place where a replayed run stops, as text for the evaluator."""
import json
import re

from nrhsi.replay.tasks import bare_answer

NEW_MESSAGE_CHARS = 2000
OLD_MESSAGE_CHARS = 300
OLD_ANSWER_CHARS = 110
STEP_WORDS_BY_PROTOCOL = {
    "reply": {"ran": "sent the model's action{sent} to the task", "got": "the answer",
              "norun": "does not send this action", "done": "The action is sent"},
    "code": {"ran": "ran the model's code{sent}", "got": "the output",
             "norun": "does not run this code", "done": "The code is run"},
    "action": {"ran": "took the model's action{sent} in the task", "got": "the answer",
               "norun": "does not take this action", "done": "The action is taken"}}


def summary(difference):
    if difference is None:
        return None
    text = in_sentences(difference) if kind_of_change(difference) else as_diff(difference)
    return {"call": difference.get("call"), "kind": difference.get("kind"), "text": text}


def kind_of_change(difference):
    kind, new, old = difference["kind"], difference["new"], difference["old"]
    if kind == "end" and difference["text"].startswith("the harness adds messages after") and new:
        return "added at the end"
    if kind != "model" or difference["call"] == 1 or "event_in_log" not in difference or not old:
        return None
    event_in_log = difference["event_in_log"]
    if not new:
        return "removed" if event_in_log == "harness" else None
    if difference["task_steps_in_log"] > difference["task_steps_now"] and event_in_log == "env":
        return "step skipped"
    if event_in_log == "harness":
        return "reworded" if difference["event_before"] == "model" else "reworded after the step"
    return "added" if event_in_log == "model" else None


def in_sentences(difference):
    kind = kind_of_change(difference)
    protocol = difference["protocol"]
    new = quoted(difference["new"][0], NEW_MESSAGE_CHARS, protocol) if difference["new"] else ""
    if kind == "added at the end":
        return f"After the last message of the log the harness now gives the model one more message: {new}"
    words = STEP_WORDS_BY_PROTOCOL[protocol]
    if kind == "step skipped":
        ran = words["ran"].replace("{sent}", sent_by_model(difference))
        answer = quoted(difference["old"][0], OLD_ANSWER_CHARS, protocol)
        return (f"In the log the harness {ran} and the model got {words['got']}: {answer}. "
                f"Now the harness {words['norun']}. The model gets this message instead: {new}")
    old = quoted(difference["old"][0], OLD_MESSAGE_CHARS, protocol)
    if kind == "reworded":
        return f"Here only the text of the harness's message to the model is different. In the log: {old} Now: {new}"
    if kind == "reworded after the step":
        return (f"{words['done']} as in the log. The message the harness gives the model after it is different. "
                f"In the log: {old} Now: {new}")
    if kind == "removed":
        return f"In the log the harness gave the model this message here: {old} Now it does not."
    return f"Now the harness gives the model a message that the log does not have here: {new}"


def as_diff(difference):
    if difference["kind"] == "crash":
        return f"the harness crashes at model call {difference['call']}: {difference['text'].strip()}"
    event = f" (event {difference['line']})" if difference.get("line") else ""
    return (f"diverges at model call {difference['call']}{event}: {difference['text']}"
            + "".join(f"\n  - {one_line(message)}" for message in difference["old"][:2])
            + "".join(f"\n  + {one_line(message, NEW_MESSAGE_CHARS)}" for message in difference["new"][:3]))


def quoted(message, limit, protocol):
    text = bare_answer(protocol, message.get("content") or "").strip().replace("\n", "\\n")
    return '"' + text[:limit] + ("…" if len(text) > limit else "") + '"'


def one_line(message, limit=160):
    if message.get("tool_calls"):
        text = f"take_action: {first_action(message)}"
        if (message.get("content") or "").strip():
            text = (message["content"].strip().splitlines() or [""])[0][:80] + " | " + text
    else:
        text = (message.get("content") or "").strip()
    text = text.replace("\n", "\\n")
    return f'{message["role"]}: {text[:limit]}{"…" if len(text) > limit else ""}'


def sent_by_model(difference, limit=90):
    last_reply = difference.get("last_reply")
    if not last_reply:
        return ""
    if last_reply.get("tool_calls"):
        text = str(first_action(last_reply))
    else:
        block = re.search(r"```python\n(.*?)(```|$)", last_reply.get("content") or "", re.S)
        code = block.group(1) if block else last_reply.get("content") or ""
        lines = [line for line in code.strip().splitlines() if line.strip()]
        text = (lines[0] if lines else "") + (" …" if len(lines) > 1 else "")
    return ' "' + text[:limit] + ("…" if len(text) > limit else "") + '"'


def first_action(message):
    arguments = message["tool_calls"][0]["function"]["arguments"]
    try:
        return json.loads(arguments).get("action", arguments)
    except Exception:
        return arguments
