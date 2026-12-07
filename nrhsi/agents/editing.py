"""An agent that changes src/ of a git working copy."""
from nrhsi import prompts
from nrhsi.agents.shell import ShellAgent
from nrhsi.source import check, edit, lint

SESSION_SEEDS = 1000


def work_copy_path(home, tag):
    return f"{home}/work/{tag}"


class EditingAgent(ShellAgent):
    """Reads with bash (git can read the history), writes with edit only, and only into src/.

    A role builds the working copy at work_copy_path, opens the sandbox in it and names the tool that ends its session."""

    programs = ("git",)
    bash_limit = 80
    final_context_reserve = 6000

    def __init__(self, seed, **session):
        super().__init__(seed=seed * SESSION_SEEDS + 11, **session)
        self.edits = []

    def original_src(self, name):
        """The text of src/NAME before this session's changes ("" if there was no such file)."""
        raise NotImplementedError

    def edit_line(self, aside=""):
        return prompts.text("common/edit.md", aside=aside)

    def tool_edit(self, arguments, result):
        shown, record = edit.apply(arguments, self.root, self.parameters("edit"))
        record.update(call=self.stats["tool_calls"], final=bool(self.final_left))
        self.edits.append(record)
        result["edit"] = {key: record.get(key) for key in ("rel", "fail", "applied", "syntax", "noop", "loose")}
        if record.get("applied"):
            self.seen_commands.clear()
        return shown

    def final_note(self):
        warnings = lint.new_warnings_in(self.root, self.original_src)
        note = prompts.fill(self.notes["final"], why=self.notes["final_because"][self.final_why], turns=self.final_turns)
        return note + (f"\n\n{warnings}" if warnings else "")

    def src_problems(self):
        return check.problems(self.root)

    def result(self):
        return {"edits": self.edits}
