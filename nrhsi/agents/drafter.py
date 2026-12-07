"""Reads the log of one failed run and records what went wrong in it."""
import difflib
import json
import os

from nrhsi import prompts, runs
from nrhsi.agents.basic import estimate_tokens
from nrhsi.agents.multistep import MultiStepAgent, is_integer

EXAMPLE = 'submit(description="…", event=41)'


class Drafter(MultiStepAgent):
    """Has the log only: no code, no shell. The whole run is in the first message, as the program runs prints it.

    A run too long to read with the text of every event is given one line per event."""

    role = "drafter"
    tools = ("submit", "finish")
    turn_limit = 30
    no_call_limit = 3
    same_text_ratio = 0.9
    repeats_in_a_row_limit = 3
    room_for_turns = 6000
    medium_form_limit = 40000

    def __init__(self, view, run, **session):
        super().__init__(**session)
        self.view, self.run_number = os.path.realpath(view), run
        outcome = next(row for row in runs.results(self.view) if row["run"] == run)
        assert not outcome["ok"], f"run {run} passed"
        self.reason = outcome.get("reason")
        self.events = runs.events_in(self.view, run)
        self.form, self.fits = self.choose_form()
        self.findings = []
        self.repeats_in_a_row = 0

    @staticmethod
    def add_arguments(parser):
        parser.add_argument("--view", required=True, help="the node: README.md, src/, logs/")
        parser.add_argument("--run", type=int, required=True, help="the number of a failed run")

    def choose_form(self):
        """-> (form, whether the run fits the window in it).
        medium — the text of every event; oneline — a line per event."""
        for form in ("medium", "oneline"):
            self.form = form
            size = estimate_tokens(self.system_prompt()) + estimate_tokens(self.first_message())
            fits = size <= self.window_limit() - self.room_for_turns
            if fits and (form == "oneline" or size <= self.medium_form_limit):
                return form, True
        return "oneline", False

    def system_prompt(self):
        return prompts.text("drafter/system.md", form=self.notes[f"form_{self.form}"])

    def first_message(self):
        return prompts.text("drafter/first.md", reason=self.reason, events=self.events,
                            log=runs.printed(self.view, str(self.run_number), "--format", self.form))

    def result(self):
        return {"run": self.run_number, "form": self.form, "findings": self.findings}

    def before_turn(self):
        if not self.fits:
            return "forced: the run does not fit the window even one line per event"
        if self.stats["turns"] >= self.turn_limit:
            return "forced: turn limit"
        return super().before_turn()

    def too_many_replies_without_call(self):
        return self.replies_without_call_in_a_row >= self.no_call_limit

    def tool_submit(self, arguments, result):
        problems = self.finding_problems(arguments)
        if problems:
            result["rejected"] = problems
            return "Error: the failure was not recorded.\n- " + "\n- ".join(problems) + "\nExample: " + EXAMPLE
        description, event = arguments["description"].strip(), arguments["event"]
        same = [number for number, finding in enumerate(self.findings, 1)
                if difflib.SequenceMatcher(None, finding["description"], description).ratio() >= self.same_text_ratio]
        if same:
            self.repeats_in_a_row += 1
            if self.repeats_in_a_row >= self.repeats_in_a_row_limit:
                self.stop("forced: repeated submits")
            return ("Error: the failure was not recorded.\n"
                    f"- description: the same text is already recorded as failure #{same[0]}")
        self.repeats_in_a_row = 0
        at_same_event = [number for number, finding in enumerate(self.findings, 1) if finding["event"] == event]
        self.findings.append({"description": description, "event": event})
        recorded = f"Recorded failure #{len(self.findings)}."
        if at_same_event:
            one = len(at_same_event) == 1
            recorded += (f" At event {event} there {'is' if one else 'are'} also failure{'' if one else 's'} "
                         + ", ".join(f"#{number}" for number in at_same_event) + " recorded.")
        return recorded

    def tool_finish(self, arguments, result):
        self.stop()
        return "Finished."

    def finding_problems(self, arguments):
        problems = []
        description, event = arguments.get("description"), arguments.get("event")
        if "description" not in arguments:
            problems.append("Missing required argument: description")
        elif not isinstance(description, str) or not description.strip():
            problems.append("description: expected a non-empty string, got: "
                            + json.dumps(description, ensure_ascii=False)[:80])
        if "event" not in arguments:
            problems.append("Missing required argument: event")
        elif not is_integer(event) or not 1 <= event <= self.events:
            problems.append(f"event: expected an integer from 1 to {self.events}, got: "
                            + json.dumps(event, ensure_ascii=False)[:80])
        return problems


if __name__ == "__main__":
    Drafter.main(__doc__)
