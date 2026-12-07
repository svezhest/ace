"""What the evaluator reads about a change of src/: the replay of all recorded runs, and the prompt before and after."""
import difflib
import json
import os
import random
import subprocess
import sys
import tempfile

from nrhsi import ROOT, runs
from nrhsi.replay.recording import messages_of

REPLAY_SECONDS = 900
REPLIES_BEFORE, REPLIES_AFTER = 6, 3
EARLIER_REPLIES = ((15, 10), (10, 5), (7, 3))    # (replies back, spread): one reply is picked from each such stretch


def read_src(src):
    files = {}
    for folder, _, names in os.walk(src):
        if "__pycache__" in folder:
            continue
        for name in names:
            path = os.path.join(folder, name)
            name_from_src = os.path.relpath(path, os.path.dirname(src))
            files[name_from_src] = open(path).read()
    return files


def replay_in_own_process(protocol, files, logs):
    with tempfile.TemporaryDirectory() as folder:
        for name, text in files.items():
            path = os.path.join(folder, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "w").write(text)
        done = subprocess.run([sys.executable, "-m", "nrhsi.replay.play", protocol, os.path.join(folder, "src"), logs],
                              cwd=ROOT, capture_output=True, text=True, timeout=REPLAY_SECONDS)
    return json.loads(done.stdout.strip().splitlines()[-1])


class Change:
    def __init__(self, protocol, view, changed_src):
        self.protocol, self.logs = protocol, os.path.join(view, "logs")
        self.original, self.changed = read_src(os.path.join(view, "src")), read_src(changed_src)
        self.replays = replay_in_own_process(protocol, self.changed, self.logs)
        self.replayed = sorted(self.replays, key=int)
        self.runs_going_differently = [run for run in self.replayed if self.replays[run]["difference"]]
        self.prompt_changed_in = [run for run in self.replayed if self.replays[run]["prompt"]]

    def diff(self):
        lines = []
        for name in sorted(set(self.original) | set(self.changed)):
            before, after = self.original.get(name, ""), self.changed.get(name, "")
            if before != after:
                lines += difflib.unified_diff(before.splitlines(True), after.splitlines(True), f"a/{name}", f"b/{name}", n=2)
        return "".join(lines)

    def only_prompt_changes(self):
        if not self.prompt_changed_in or self.runs_going_differently:
            return False
        code_change_alone = ({name: text for name, text in self.changed.items() if not name.endswith(".md")}
                             | {name: text for name, text in self.original.items() if name.endswith(".md")})
        if code_change_alone == self.original:
            return True
        replays_of_code_change_alone = replay_in_own_process(self.protocol, code_change_alone, self.logs)
        return any(run["prompt"] for run in replays_of_code_change_alone.values())

    def code_part(self, observation, named_runs, seed):
        if self.only_prompt_changes():
            return None
        note = ""
        if self.prompt_changed_in:
            note = (f"The edit also changes what the model gets before its first step (the prompt) in runs "
                    f"{', '.join(self.prompt_changed_in)}; that change is reviewed separately. The replay below "
                    "compares what comes after the prompt with the log.\n")
        return "\n\n".join([
            observation.strip(),
            "## The edit (diff against the original src/)\n```diff\n" + self.diff().rstrip() + "\n```",
            "## Replay of all recorded runs with the edited src/\n" + note + self.replay_section(named_runs, seed)])

    def prompt_part(self, observation, named_runs):
        if not self.prompt_changed_in:
            return None
        changed_and_named = [str(run) for run in named_runs if str(run) in self.prompt_changed_in]
        run = (changed_and_named or self.prompt_changed_in)[0]
        prompt = self.replays[run]["prompt"]
        return "\n\n".join([
            observation.strip(),
            f"## What the model gets before its first step in run {run}, before the edit\n"
            + tools_text(prompt.get("old_tools")) + messages_text(prompt["old_all"]),
            f"## What the model gets before its first step in run {run}, after the edit\n"
            + tools_text(prompt.get("new_tools")) + messages_text(prompt["new_all"])])

    def replay_section(self, named, seed):
        named = {str(run) for run in named}
        moved = list(self.runs_going_differently)
        head = (f"{len(self.replayed)} runs replayed with the edited src/. {len(moved)} go differently from the log: runs "
                f"{', '.join(moved) or 'none'}. The other {len(self.replayed) - len(moved)} go exactly as in the log. Each "
                "run is replayed up to the first place where the edited harness does something different from the log.")
        inside, outside = [run for run in moved if run in named], [run for run in moved if run not in named]
        if inside and outside:
            head += (f" Of the runs that go differently, the observation names runs {', '.join(inside)}; it does not "
                     f"name runs {', '.join(outside)}.")
        elif inside:
            head += " The observation names all of the runs that go differently."
        elif moved:
            head += " The observation names none of the runs that go differently."
        unmoved = sorted(named - set(moved), key=int)
        if unmoved:
            head += f" Runs {', '.join(unmoved)}, which the observation names, go exactly as in the log."
        blocks = [head]
        early = [run for run in moved if self.replies_before_difference(run) < 1]
        texts = {self.replays[run]["difference"]["text"] for run in early}
        if len(early) > 1 and len(texts) == 1:
            blocks.append(
                f"### Runs {', '.join(early)}: they diverge before the model's first reply, all in the same way.\n"
                f"Named in the observation: runs {', '.join(run for run in early if run in named) or 'none'}. Not named "
                f"in the observation: runs {', '.join(run for run in early if run not in named) or 'none'}.\n"
                f"Diff: {texts.pop()}")
            moved = [run for run in moved if run not in early]
        return "\n\n".join(blocks + [self.run_block(run, run in named, seed) for run in moved])

    def replies_before_difference(self, run):
        difference = self.replays[run]["difference"]
        is_in_what_the_model_sees_at_this_call = difference["kind"] == "model"
        return difference["call"] - 1 if is_in_what_the_model_sees_at_this_call else difference["call"] or 0

    def run_block(self, run, is_named, seed):
        text = self.replays[run]["difference"]["text"]
        events, total, _ = runs.program.read_events(self.logs, run)
        replies = [event.number for event in events if event.kind == "model"]
        chars, chars_before_reply = conversation_chars(os.path.join(self.logs, f"run_{run}.jsonl"))

        def event_of_reply(reply):
            return replies[reply - 1] if reply <= len(replies) else total + 1

        def shown(first, last):
            return "\n".join(line for event in events if first <= event.number <= last
                             for line in runs.program.printed(event, "medium")).rstrip("\n")

        name = f"### Run {run} ({'' if is_named else 'not '}named in the observation): {chars} chars, {total} events"
        next_reply = self.replies_before_difference(run) + 1    # the reply the model would give after the difference
        if next_reply == 1:
            return f"{name}; now diverges before the model's first reply (event {event_of_reply(1)}).\nDiff: {text}"
        at_chars = chars_before_reply[next_reply - 1] if next_reply - 1 < len(chars_before_reply) else chars
        last_event = event_of_reply(next_reply) - 1
        first_event = event_of_reply(max(1, next_reply - REPLIES_BEFORE))
        block = [f"{name}; now diverges at {at_chars} chars, after event {last_event}.", "Context:"]
        earlier = sorted({next_reply - back - random.Random(f"{seed}:{run}:{back}").randrange(spread)
                          for back, spread in EARLIER_REPLIES})
        ranges = [(event_of_reply(reply), event_of_reply(reply + 1) - 1)
                  for reply in earlier if 1 <= reply < next_reply - REPLIES_BEFORE]
        if ranges:
            listed = ", ".join(f"{first}-{last}" if first != last else str(first) for first, last in ranges)
            block.append(f"(events {listed} are picked at random from earlier in the run; then events "
                         f"{first_event}-{last_event} in a row)")
            block.append("\n\n".join(shown(first, last) for first, last in ranges) + "\n")
        block += [shown(first_event, last_event), "<-- Divergence point", "Diff: " + text]
        after = shown(last_event + 1, event_of_reply(next_reply + REPLIES_AFTER) - 1)
        if after:
            block += ["Note: the previous run continued with the following events. They might not be the same now.", after]
        else:
            block.append("Note: the previous run ended here.")
        return "\n".join(block)


def conversation_chars(log_path):
    total, before_reply = 0, []
    for line in open(log_path):
        event = json.loads(line)
        messages = messages_of(event)
        if messages and event.get("event") == "model":
            before_reply.append(total)
        for message in messages:
            content = message.get("content")
            text = content if isinstance(content, str) else "" if content is None else json.dumps(content, ensure_ascii=False)
            total += len(text) + sum(len(json.dumps(call, ensure_ascii=False)) for call in message.get("tool_calls") or [])
    return total, before_reply


def messages_text(messages):
    shown = []
    for message in messages:
        body = (message.get("content") or "").rstrip()
        for call in message.get("tool_calls") or []:
            body += ("\n" if body else "") + f"tool call {call['function']['name']}: {call['function']['arguments']}"
        shown.append(f"[{message['role']}]\n{body}")
    return "\n\n".join(shown)


def tools_text(tools):
    return "[tools]\n" + "\n".join(json.dumps(tool, ensure_ascii=False) for tool in tools) + "\n\n" if tools else ""
