"""An agent that changes src/ of a git working copy."""
from nrhsi import prompts
from nrhsi.agents.shell import ShellAgent
from nrhsi.source import check, edit, lint

SESSION_SEEDS = 1000


def work_copy_path(home, tag):
    return f"{home}/work/{tag}"


class EditingAgent(ShellAgent):
    programs = ("git",)
    bash_limit = 80
    room_for_final_turns = 6000

    def __init__(self, seed, **session):
        super().__init__(seed=seed * SESSION_SEEDS + 11, **session)
        self.edits = []

    def src_before_session(self, name):
        raise NotImplementedError

    def edit_line(self, aside=""):
        return prompts.text("common/edit.md", aside=aside)

    def refuse_call(self, name, problems):
        if name != "edit":
            return super().refuse_call(name, problems)
        return "Error: edit not applied. " + "; ".join(problems)

    def tool_edit(self, arguments, call_record):
        shown, record = edit.apply(arguments, self.root)
        record.update(call=self.stats["tool_calls"], final=bool(self.final_turns_left))
        self.edits.append(record)
        call_record["edit"] = {key: record.get(key) for key in ("rel", "fail", "applied", "syntax", "noop", "loose")}
        if record.get("applied"):
            self.seen_commands.clear()
        return shown

    def final_note(self):
        warnings = lint.notes_on_new_warnings_in(self.root, self.src_before_session)
        note = prompts.fill(self.notes["final"], why=self.notes["final_because"][self.final_why], turns=self.final_turns)
        return note + (f"\n\n{warnings}" if warnings else "")

    def src_problems(self):
        return check.problems(self.root)

    def end_record(self):
        return {"edits": self.edits}
