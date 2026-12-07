"""Turns one finding of a drafter into a ticket: the failure, described exactly, and every run where it shows."""
import json
import os
import shutil

from nrhsi import prompts, runs
from nrhsi.agents.multistep import is_integer
from nrhsi.agents.shell import ShellAgent

MISSING = "Missing required argument: "
LOG_LINE = "- `run_N.jsonl` — "


class Filtrator(ShellAgent):
    """Sees the logs of all runs of the node, not the code. Ends with a ticket (report) or a rejection (reject).

    A ticket rejected for its form in the final turns gets extra turns to be fixed."""

    role = "filtrator"
    tools = ("bash", "runs", "report", "reject", "finish")
    final_tools = ("report", "reject", "finish")
    final_turns = 4
    extra_turns = 2
    programs = ("runs",)
    scratch = True
    bash_limit = 40
    refused_commands_count = False
    repeats_in_a_row_limit = 3
    call_budget = 300
    final_context_limit = 90000
    final_context_reserve = 6000
    finish_refusals = 2

    def __init__(self, view, finding, **session):
        super().__init__(**session)
        self.view, self.finding = os.path.realpath(view), finding
        self.tool_examples = {"report": self.notes["report_example"]}
        self.open_sandbox(self.build_directory(f"{self.home}/views/{self.tag}"))
        self.recorded = []
        self.recorded_this_turn = self.rejected_this_turn = 0
        self.fixing_rejected, self.extra_turns_left = False, self.extra_turns
        self.repeats_in_a_row, self.last_repeat, self.looping = 0, None, False
        self.finish_refused = 0

    @staticmethod
    def add_arguments(parser):
        parser.add_argument("--view", required=True, help="the node: README.md, src/, logs/")
        parser.add_argument("--finding", required=True, type=lambda path: json.load(open(path)),
                            help="a JSON file: {run, event, description}")

    def build_directory(self, path):
        """README.md and logs/ of the node (hard links), no src/."""
        shutil.rmtree(path, ignore_errors=True)
        os.makedirs(f"{path}/logs")
        with open(f"{path}/README.md", "w") as f:
            f.write(prompts.text("filtrator/readme.md", log_line=self.log_line(), runs=runs.readme()))
        for name in ["results.jsonl"] + [f"run_{row['run']}.jsonl" for row in runs.results(self.view)]:
            os.link(f"{self.view}/logs/{name}", f"{path}/logs/{name}")
        return os.path.realpath(path)

    def log_line(self):
        """How the README of the node describes a line of a run's log; the node has src/, this directory does not."""
        lines = [line.lstrip() for line in open(f"{self.view}/README.md") if line.lstrip().startswith(LOG_LINE)]
        about = lines[0][len(LOG_LINE):].rstrip("\n") if lines else "one run: a stream of events, one per line."
        return "- `logs/run_N.jsonl` — " + about.replace("in `src/`", "in the harness's `src/`")

    def system_prompt(self):
        examples = {f"example_{number}": runs.tool_call(call)
                    for number, call in enumerate(prompts.data("filtrator/examples.json"), 1)}
        return prompts.text("filtrator/system.md", programs=self.programs_line(), runs=runs.prompt_line(), **examples)

    def first_message(self):
        return prompts.text("filtrator/first.md", run=self.finding["run"], event=self.finding["event"],
                            text=self.finding["description"])

    def result(self):
        return {"reports": self.recorded}

    # ---- limits

    def limit_reached(self):
        if self.looping:
            self.looping = False
            return "loop"
        return super().limit_reached()

    def after_turn(self):
        recorded, rejected = self.recorded_this_turn, self.rejected_this_turn
        self.recorded_this_turn = self.rejected_this_turn = 0
        if self.final_left and not self.end:
            if recorded and not rejected:
                self.fixing_rejected = False
            if self.fixing_rejected and self.extra_turns_left > 0:
                self.extra_turns_left -= 1
                return None
        return super().after_turn()

    def too_many_replies_without_call(self):
        return not self.final_left and super().too_many_replies_without_call()

    def no_call_note(self, reply):
        note = super().no_call_note(reply)
        return self.notes["no_call_final"] if self.final_left and note == self.notes["no_call"] else note

    # ---- the shell

    def repeated(self, key):
        """A command already run is not run again; several in a row end the exploring."""
        call = self.stats["tool_calls"]
        self.repeats_in_a_row = self.repeats_in_a_row + 1 if self.last_repeat == call - 1 else 1
        self.last_repeat = call
        if self.repeats_in_a_row >= self.repeats_in_a_row_limit:
            self.looping = True
        return "Don't repeat yourself."

    def shell_closed(self, called_as):
        if self.final_left:
            return f"Error: {called_as} is no longer available. Record your findings with report, then call finish."
        return (f"Error: all {self.bash_limit} bash calls are used; this command was not run. Record your findings "
                "with report, then call finish.")

    # ---- the ticket

    def tool_report(self, arguments, result):
        problems = self.ticket_problems(arguments)
        if problems:
            result["rejected"] = problems
            self.rejected_this_turn += 1
            self.fixing_rejected = self.fixing_rejected or bool(self.final_left)
            return ("Error: the ticket was not recorded.\n- " + "\n- ".join(problems[:8])
                    + "\nExample: " + self.notes["report_example"])
        replaces = any("runs" in earlier for earlier in self.recorded)
        self.recorded.append({
            "description": arguments["description"].strip(),
            "runs": [{"run": item["run"], "steps": item["steps"], "explanation": item["explanation"].strip()}
                     for item in arguments["runs"]]})
        self.recorded_this_turn += 1
        return (f"Recorded the ticket: {len(arguments['runs'])} run(s)."
                + (" It replaces the ticket recorded before." if replaces else ""))

    def tool_reject(self, arguments, result):
        reason = arguments.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            return "Error: " + (MISSING + "reason" if "reason" not in arguments else
                                f"reason: expected a non-empty string, got: {described(reason)}")
        self.recorded.append({"reject": reason.strip()})
        self.recorded_this_turn += 1
        return "Recorded: the note is rejected."

    def tool_finish(self, arguments, result):
        if not self.recorded and self.finish_refused < self.finish_refusals:
            self.finish_refused += 1
            return ("Not finished: nothing is recorded yet. Call report with the ticket, or reject the note; "
                    "then call finish.")
        if self.final_left and self.fixing_rejected and self.extra_turns_left > 0:
            return ("Not finished yet: a report call was not recorded (the reason is in its result). Fix it "
                    "and call report again, then call finish.")
        self.stop()
        return "Finished."

    def ticket_problems(self, arguments):
        """What is wrong with the form of the ticket -> [one line per problem]."""
        runs_of_node = {row["run"] for row in runs.results(self.view)}
        problems = []
        description, items = arguments.get("description"), arguments.get("runs")
        if "description" not in arguments:
            problems.append(MISSING + "description")
        elif not isinstance(description, str) or not description.strip():
            problems.append(f"description: expected a non-empty string, got: {described(description)}")
        if "runs" not in arguments:
            return problems + [MISSING + "runs"]
        if not isinstance(items, list) or not items:
            return problems + [f"runs: expected a non-empty array of objects, got: {described(items)}"]
        listed = set()
        for at, item in enumerate(items):
            if not isinstance(item, dict):
                problems.append(f"runs[{at}]: expected an object with run, steps, explanation, got: {described(item)}")
                continue
            run, steps, explanation = item.get("run"), item.get("steps"), item.get("explanation")
            if "run" not in item:
                problems.append(f"{MISSING}runs[{at}].run")
            elif not is_integer(run):
                problems.append(f"runs[{at}].run: expected an integer, got: {described(run)}")
            elif run not in runs_of_node:
                problems.append(f"runs[{at}].run: no run {run} in logs/ (runs: {', '.join(map(str, sorted(runs_of_node)))})")
            elif run in listed:
                problems.append(f"runs[{at}].run: run {run} is listed twice; one item for a run")
            else:
                listed.add(run)
                events = runs.events_in(self.view, run)
                if "steps" not in item:
                    problems.append(f"{MISSING}runs[{at}].steps")
                elif not isinstance(steps, list) or not steps or not all(is_integer(step) for step in steps):
                    problems.append(f"runs[{at}].steps: expected a non-empty array of integers, got: {described(steps)}")
                elif any(not 1 <= step <= events for step in steps):
                    outside = [step for step in steps if not 1 <= step <= events]
                    problems.append(f"runs[{at}].steps: run {run} has events 1-{events}, got: {outside[:5]}")
            if "explanation" not in item:
                problems.append(f"{MISSING}runs[{at}].explanation")
            elif not isinstance(explanation, str) or not explanation.strip():
                problems.append(f"runs[{at}].explanation: expected a non-empty string, got: {described(explanation)}")
        return problems


def described(value):
    """A wrong value as the model is told about it: its type and its beginning."""
    if value is None:
        return "null"
    kinds = {str: "str", int: "int", float: "float", list: "array", dict: "object", bool: "bool"}
    kind = kinds.get(type(value), type(value).__name__)
    return f"{kind} {json.dumps(value, ensure_ascii=False)[:60]}"


if __name__ == "__main__":
    Filtrator.main(__doc__)
