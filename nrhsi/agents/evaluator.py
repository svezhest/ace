"""Says whether a change of src/ is right: one answer on the code, one on the prompt."""
import os
import re
import subprocess
import time
from dataclasses import dataclass

from nrhsi import prompts, tickets
from nrhsi.agents.basic import BasicAgent
from nrhsi.replay.report import Change

WHAT = {"code": "the change to the code of the harness, with the recorded runs replayed on it",
        "prompt": "the change to what the model gets before its first step (the prompt)",
        "replay": "the change, with the recorded runs replayed on it"}
NOT_ACCEPTED = "The reviewer checked your change against the observation. It does not accept it yet."
REPLAY_DID_NOT_END = (
    "Replaying the recorded runs on the changed src/ did not finish within {minutes} minutes. The replay only takes "
    "the model's replies from the logs, so the time goes to the harness itself: on some recorded run the changed "
    "harness seems to loop without ever asking the model again.")
NO_DIFFERENCE = (
    "Replaying the recorded runs on the changed src/ shows no difference: every run goes exactly as in the log, and "
    "what the model gets before its first step is the same as before the change. The observation names "
    "run{s} {runs}: the change is expected to make a difference there.")


@dataclass
class Review:
    """The evaluator's answers on one state of src/, as they are kept in the writer's log.

    A part is {part, verdict, content}: the code or the prompt, Ok / Failed / None (no verdict in the answer) /
    skip (nothing to review in this part)."""

    record: dict

    @property
    def parts(self):
        return self.record["parts"]

    @property
    def accepted(self):
        return not self.not_accepted()

    @property
    def no_answer(self):
        return bool(self.record.get("no_answer"))

    def not_accepted(self):
        return [part for part in self.parts if part["verdict"] not in ("Ok", "skip")]

    def accepted_line(self):
        accepted = [WHAT[part["part"]] for part in self.parts if part["verdict"] == "Ok"]
        return ["The reviewer accepted " + " and ".join(accepted) + "."] if accepted else []

    def for_writer(self):
        """The result of the writer's check."""
        if self.accepted:
            return "Finished."
        if self.no_answer:
            silent = " and on ".join(WHAT[part["part"]] for part in self.not_accepted())
            return f"The reviewer gave no answer on {silent} this time. Call check again."
        first = self.parts[0]
        if first["part"] == "replay":
            return first["content"] + "\n\nChange src/ with edit, then call check again."
        if first.get("no_difference"):
            return f"{NOT_ACCEPTED}\n\n{first['content']}\n\nChange src/ with edit, then call check again."
        answers = [answer_on(part) if part["content"].strip()
                   else f"The reviewer gave no answer on {WHAT[part['part']]} this time." for part in self.not_accepted()]
        return "\n\n".join([NOT_ACCEPTED, *answers, *self.accepted_line(),
                            "Change src/ with edit where the reviewer points, then call check again."])

    def for_next_writer(self):
        """What the next writer of the chain is told about the change it inherits."""
        answers = [answer_on(part) for part in self.not_accepted() if part.get("content")]
        return "\n\n".join(answers + self.accepted_line())


def answer_on(part):
    return f"The reviewer's answer on {WHAT[part['part']]}:\n{part['content'].strip()}"


class Evaluator(BasicAgent):
    """Reads the replay of the node's recorded runs on the changed src/ (the code part) and what the model gets
    before its first step, before and after (the prompt part)."""

    role = "evaluator"
    request_extra = {"prompt_cache": "read"}
    request_timeout_seconds = 3600
    seeds = (1, 2)
    follow_up_seed = 100

    def __init__(self, stand_name, task_protocol, view, inputs_dir):
        super().__init__(stand_name)
        self.task_protocol, self.view, self.inputs_dir = task_protocol, view, inputs_dir

    def review(self, src, ticket, label, call):
        """-> Review of src/ against the ticket. `label` names the files with what the evaluator read, and by it
        the earlier events shown in the code part are picked: the same label shows the same events."""
        record = {"type": "review", "call": call, "stand": self.stand.name, "parts": []}
        observation, named = tickets.text(ticket), tickets.runs(ticket)
        try:
            change = Change(self.task_protocol, self.view, src)
            inputs = {"code": change.code_part(observation, named, seed=label),
                      "prompt": change.prompt_part(observation, named[0])}
        except subprocess.TimeoutExpired as replay:
            content = REPLAY_DID_NOT_END.format(minutes=int(replay.timeout) // 60)
            record["parts"] = [{"part": "replay", "verdict": "Failed", "content": content}]
            return Review(record)
        if not any(inputs.values()):
            content = NO_DIFFERENCE.format(s="" if len(named) == 1 else "s", runs=", ".join(map(str, sorted(named))))
            record["parts"] = [{"part": "code", "verdict": "Failed", "content": content, "no_difference": True}]
            return Review(record)
        for part, text in inputs.items():
            record["parts"].append(self.verdict_on(part, text, label) if text else {"part": part, "verdict": "skip"})
        asked = Review(record).not_accepted()
        if asked and not any(part["content"].strip() or part["verdict"] == "Failed" for part in asked):
            record["no_answer"] = True
        return Review(record)

    def verdict_on(self, part, text, label):
        os.makedirs(self.inputs_dir, exist_ok=True)
        open(os.path.join(self.inputs_dir, f"{label}_{part}.txt"), "w").write(text)
        started, calls = time.time(), 0
        for seed in self.seeds:
            content, usage, asked = self.answer(prompts.text(f"evaluator/{part}.md"), text,
                                                self.notes[f"ask_verdict_{part}"], seed)
            calls += asked
            if verdict_in(content):
                break
        return {"part": part, "verdict": verdict_in(content), "sec": round(time.time() - started, 1),
                "chars_in": len(text), "content": content, "usage": usage, "calls": calls}

    def answer(self, system, text, ask_verdict, seed):
        """-> (answer, usage, requests made). An answer without a verdict is asked to end with one."""
        messages = [{"role": "system", "content": system}, {"role": "user", "content": text}]
        reply = self.ask(messages, seed)
        first = without_thinking(reply.content)
        if verdict_in(first):
            return first, reply.usage, 1
        messages += [{"role": "assistant", "content": first}, {"role": "user", "content": ask_verdict}]
        reply = self.ask(messages, seed + self.follow_up_seed)
        second = without_thinking(reply.content)
        return (first.rstrip() + "\n" + second.lstrip()) if first.strip() else second, reply.usage, 2


def without_thinking(text):
    """An answer may begin with reasoning in <think>…</think>, closed or cut off."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    return re.sub(r"<think>.*\Z", "", text, flags=re.S)


def verdict_in(answer):
    """-> "Ok", "Failed", or None: the last "Verdict: …" of the answer that is not the form's own "Ok or Failed"."""
    verdicts = re.findall(
        r"Verdict\**\s*:?\s*\**\s*(Ok|OK|Failed|FAILED)\b(?!\**\s*(?:or|/)\s*\**(?:Ok|OK|Failed|FAILED))",
        without_thinking(answer))
    return verdicts[-1].capitalize() if verdicts else None
