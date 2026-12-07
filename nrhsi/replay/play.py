"""Plays recorded runs on another src/: the model's replies and the task's answers come from the log.

While the harness gives the model and the task exactly what the log holds, the log is a true record of this src/
too. At the first difference the run stops: what the model would have done next is not known.
What the model gets before its first reply (the prompt) is compared apart from the rest of the run.

    python3 -m nrhsi.replay.play PROTOCOL SRC LOGS    prints, for every run, the difference and the prompt as JSON"""
import copy
import json
import sys
import traceback
from pathlib import Path

from nrhsi.replay import difference
from nrhsi.replay.recording import Recording, canonical, same
from nrhsi.replay.tasks import recorded_task


class Stop(Exception):
    """The replay of the run ends here."""


class Replay:
    """One run on one src/. `difference` — what the harness did that the log does not have (None: nothing);
    `prompt` — the prompt of the log and the prompt now, if they are not the same."""

    def __init__(self, protocol, log_path):
        self.protocol, self.log = protocol, Recording.read(log_path)
        self.model_calls = self.task_steps = 0
        self.prompt_length_now = self.prompt_length_in_log = 0
        self.difference = self.prompt = None

    def stop(self, **found):
        self.difference = found
        raise Stop()

    def run(self):
        """The harness and its bridge are imported from the src/ that is first on sys.path."""
        try:
            import bridge
            import harness
            task = recorded_task(self.protocol, bridge, self)
            model = bridge.guard(task, self.model) if self.log.ended_by_guard else self.model
            self.compare_end(harness.run(task, model))
        except Stop:
            pass
        except Exception as error:
            if isinstance(error, getattr(sys.modules.get("bridge"), "Loop", ())):
                self.guard_ended_the_run()
            else:
                self.difference = {"kind": "crash", "call": self.model_calls, "new": [], "old": [],
                                   "text": f"{type(error).__name__}: {error}\n{where_in_src(error)}"}
        if self.difference is not None:
            at = self.difference.get("at")
            self.difference["line"] = self.log.sources[at] if at is not None and at < len(self.log.sources) else None
        return self

    def model(self, messages, tools=None):
        """Stands for the model: checks that the harness asks what the log has, and gives the recorded reply."""
        log, number = self.log, self.model_calls + 1
        self.model_calls = number
        call = log.calls[number - 1] if number <= len(log.calls) else None
        expected = call.conversation if call else log.conversation
        if number == 1:
            self.compare_prompt(messages, tools, expected)
        now, in_log = messages[self.prompt_length_now:], expected[self.prompt_length_in_log:]
        if call is None:
            if log.stopped_by_stand and same(now, in_log):
                raise Stop()
            self.stop(kind="model", call=number, at=len(log.conversation), old=[],
                      new=messages[len(log.conversation) - self.prompt_length_in_log + self.prompt_length_now:] or messages[-1:],
                      text="the harness asks the model once more; the log has no reply here")
        if not same(now, in_log):
            self.stop(**self.where_the_model_sees_another_thing(messages, expected, call, first_difference(now, in_log)))
        reply = copy.deepcopy(call.reply)
        if not log.harness_events_recorded and self.protocol == "code" and (reply.get("content") or "").endswith("\n\n"):
            reply["content"] = reply["content"][:-2]
        return reply

    def where_the_model_sees_another_thing(self, messages, expected, call, at):
        """-> the difference at message `at` after the prompt, with what tells the kind of the change: which event the
        message of the log came from, which came before it, how many steps the task had made, the model's last reply."""
        log, number = self.log, self.model_calls
        at_now, at_log = at + self.prompt_length_now, at + self.prompt_length_in_log
        said_before = expected[:at_log] + [log.calls[number - 2].reply] if number > 1 else []

        def event_of(position):
            return log.events[call.sources[position] - 1]["event"]
        return {"kind": "model", "call": number, "at": at_log, "text": "what the model sees differs from the log",
                "new": messages[at_now:at_now + 3], "old": expected[at_log:at_log + 3] or [call.reply],
                "protocol": self.protocol,
                "event_in_log": event_of(at_log) if at_log < len(expected) else "model",
                "event_before": event_of(at_log - 1) if at_log else None,
                "task_steps_in_log": log.task_steps_before(call), "task_steps_now": self.task_steps,
                "last_reply": next((message for message in reversed(said_before) if message["role"] == "assistant"), None)}

    def compare_prompt(self, messages, tools, expected):
        tools_in_log = self.log.prompt.get("tools") or []
        if same(messages, expected) and canonical(tools or []) == canonical(tools_in_log):
            return
        self.prompt = {"new_all": [dict(message) for message in messages], "old_all": expected}
        if tools or tools_in_log:
            self.prompt.update(new_tools=copy.deepcopy(tools or []), old_tools=tools_in_log)
        self.prompt_length_now, self.prompt_length_in_log = len(messages), len(expected)

    def compare_end(self, conversation):
        log = self.log
        now, in_log = conversation[self.prompt_length_now:], log.conversation[self.prompt_length_in_log:]
        if same(now, in_log):
            return
        at = first_difference(now, in_log)
        at_now, at_log = at + self.prompt_length_now, at + self.prompt_length_in_log
        text = ("the harness ends the episode here; the log goes on" if len(now) < len(in_log) else
                "the harness adds messages after the log's last one" if at_log == len(log.conversation) else
                "the conversation at the end differs from the log")
        self.stop(kind="end", call=self.model_calls, text=text, at=at_log,
                  new=conversation[at_now:at_now + 3], old=log.conversation[at_log:at_log + 3])

    def guard_ended_the_run(self):
        if self.model_calls < len(self.log.calls):
            self.difference = {"kind": "end", "call": self.model_calls, "new": [],
                               "old": [self.log.calls[self.model_calls].reply],
                               "text": "the stand's guard ends the episode here; the log goes on"}


def first_difference(messages, expected):
    return next((at for at, (now, in_log) in enumerate(zip(messages, expected)) if canonical(now) != canonical(in_log)),
                min(len(messages), len(expected)))


def where_in_src(error):
    """-> the last lines of src/ the error passed through, a line each."""
    here = Path(__file__).parent
    frames = [frame for frame in traceback.extract_tb(error.__traceback__) if Path(frame.filename).parent != here]
    return "\n".join(f"  src/{Path(frame.filename).name}:{frame.lineno} {frame.name}: {(frame.line or '').strip()}"
                     for frame in frames[-3:])


def replay_all(protocol, src, logs):
    """-> {run: Replay}, the runs in the order of their numbers; src/ is imported anew for every run."""
    sys.dont_write_bytecode = True
    replays = {}
    for run, path in sorted((int(path.stem.split("_")[1]), path) for path in Path(logs).glob("run_*.jsonl")):
        path_before = list(sys.path)
        sys.path[:0] = [src]
        try:
            replays[str(run)] = Replay(protocol, str(path)).run()
        finally:
            sys.path[:] = path_before
            forget_modules_of(src)
    return replays


def forget_modules_of(src):
    """No module of src/ outlives a replay: whatever a module keeps would otherwise leak into the next run."""
    src = Path(src).resolve()
    for name, module in list(sys.modules.items()):
        if getattr(module, "__file__", None) and src in Path(module.__file__).resolve().parents:
            del sys.modules[name]


def main():
    protocol, src, logs = sys.argv[1:]
    print(json.dumps({run: {"difference": difference.summary(replay.difference), "prompt": replay.prompt}
                      for run, replay in replay_all(protocol, src, logs).items()}))


if __name__ == "__main__":
    main()
