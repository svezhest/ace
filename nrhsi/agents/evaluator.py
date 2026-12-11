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
NOTHING_TO_REVIEW = "skip"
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
        return [part for part in self.parts if part["verdict"] not in ("Ok", NOTHING_TO_REVIEW)]

    def accepted_line(self):
        accepted = [WHAT[part["part"]] for part in self.parts if part["verdict"] == "Ok"]
        return ["The reviewer accepted " + " and ".join(accepted) + "."] if accepted else []

    def for_writer(self):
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
        answers = [answer_on(part) for part in self.not_accepted() if part.get("content")]
        return "\n\n".join(answers + self.accepted_line())


def answer_on(part):
    return f"The reviewer's answer on {WHAT[part['part']]}:\n{part['content'].strip()}"


class Evaluator(BasicAgent):
    role = "evaluator"
    request_extra = {"prompt_cache": "read"}
    request_timeout_seconds = 3600
    seeds = (1, 2)
    follow_up_seed = 100

    def __init__(self, stand_name, task_protocol, view, inputs_dir):
        super().__init__(stand_name)
        self.task_protocol, self.view, self.inputs_dir = task_protocol, view, inputs_dir

    def review(self, src, ticket, label, call):
        record = {"type": "review", "call": call, "stand": self.stand.name, "parts": []}
        observation, named_runs = tickets.text(ticket), tickets.runs(ticket)
        try:
            change = Change(self.task_protocol, self.view, src)
            inputs = {"code": change.code_part(observation, named_runs, seed=label),
                      "prompt": change.prompt_part(observation, named_runs)}
        except subprocess.TimeoutExpired as replay:
            content = REPLAY_DID_NOT_END.format(minutes=int(replay.timeout) // 60)
            record["parts"] = [{"part": "replay", "verdict": "Failed", "content": content}]
            return Review(record)
        if not any(inputs.values()):
            content = NO_DIFFERENCE.format(s="" if len(named_runs) == 1 else "s",
                                           runs=", ".join(map(str, sorted(named_runs))))
            record["parts"] = [{"part": "code", "verdict": "Failed", "content": content, "no_difference": True}]
            return Review(record)
        for part, text in inputs.items():
            record["parts"].append(self.verdict_on(part, text, label) if text
                                   else {"part": part, "verdict": NOTHING_TO_REVIEW})
        asked = Review(record).not_accepted()
        if asked and not any(part["content"].strip() or part["verdict"] == "Failed" for part in asked):
            record["no_answer"] = True
        return Review(record)

    def verdict_on(self, part, text, label):
        os.makedirs(self.inputs_dir, exist_ok=True)
        open(os.path.join(self.inputs_dir, f"{label}_{part}.txt"), "w").write(text)
        started, calls = time.time(), 0
        for seed in self.seeds:
            content, usage, requests_made = self.answer(prompts.text(f"evaluator/{part}.md"), text,
                                                        self.notes[f"ask_verdict_{part}"], seed)
            calls += requests_made
            if verdict_in(content):
                break
        return {"part": part, "verdict": verdict_in(content), "sec": round(time.time() - started, 1),
                "chars_in": len(text), "content": content, "usage": usage, "calls": calls}

    def answer(self, system, text, request_for_verdict, seed):
        messages = [{"role": "system", "content": system}, {"role": "user", "content": text}]
        reply = self.ask(messages, seed)
        first = without_thinking(reply.content)
        if verdict_in(first):
            return first, reply.usage, 1
        messages += [{"role": "assistant", "content": first}, {"role": "user", "content": request_for_verdict}]
        reply = self.ask(messages, seed + self.follow_up_seed)
        second = without_thinking(reply.content)
        both = (first.rstrip() + "\n" + second.lstrip()) if first.strip() else second
        return both, reply.usage, 2


INNERMOST_CLOSED_THINKING = re.compile(r"<think>(?:(?!<think>).)*?</think>", re.S)
VERDICT_WORD = r"(?:Ok|OK|Failed|FAILED)"
CHOICE_OF_THE_ANSWER_FORM = rf"\**\s*(?:or|/)\s*\**{VERDICT_WORD}"
VERDICT = re.compile(rf"Verdict\**\s*:?\s*\**\s*({VERDICT_WORD})\b(?!{CHOICE_OF_THE_ANSWER_FORM})")


def without_thinking(text):
    text = text or ""
    while INNERMOST_CLOSED_THINKING.search(text):
        text = INNERMOST_CLOSED_THINKING.sub("", text)
    return text


def verdict_in(answer):
    verdicts = VERDICT.findall(without_thinking(answer))
    return verdicts[-1].capitalize() if verdicts else None
