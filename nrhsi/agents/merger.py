"""Joins the branch of an accepted change into develop: git merges the text, the agent sees to where the changes meet."""
import os
import shutil

from nrhsi import prompts
from nrhsi.agents.editing import EditingAgent, work_copy_path
from nrhsi.git import git
from nrhsi.source import strip


class Merger(EditingAgent):
    """Works in a clone that holds develop and the branches of this merge, with the branch already merged into the
    working tree and not committed. Has no logs of the runs: only the code and the commit messages.

    finish ends the session when src/ can be committed; the graph makes the commit."""

    role = "merger"
    tools = ("bash", "edit", "finish")
    final_tools = ("edit", "finish")
    scratch = True

    def __init__(self, repo, branch, visible, soft, **session):
        super().__init__(**session)
        assert branch in visible and len(visible) == len(set(visible))
        self.repo, self.branch, self.visible, self.soft = os.path.realpath(repo), branch, visible, soft
        self.open_sandbox(self.build_work_copy(work_copy_path(self.home, self.tag)))
        self.parted_at = git(self.root, "merge-base", "develop", self.branch).strip()
        self.in_develop = self.changes(f"{self.parted_at}..develop")
        self.in_branch = self.changes(f"develop..{self.branch}")
        self.conflicts = git(self.root, "diff", "--name-only", "--diff-filter=U").split()

    @staticmethod
    def add_arguments(parser):
        parser.add_argument("--repo", required=True, help="the git repository of the graph")
        parser.add_argument("--branch", required=True, help="the branch to merge into develop")
        parser.add_argument("--visible", required=True, type=lambda names: [name for name in names.split(",") if name],
                            help="the branches of this merge, comma-separated")
        parser.add_argument("--soft", action="store_true", help="the goal of the last attempt: bring in as much as fits")

    def build_work_copy(self, path):
        """A clone with develop and the branches of this merge, the branch merged by git and not committed."""
        shutil.rmtree(path, ignore_errors=True)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        git(os.path.dirname(path), "clone", "-q", "--no-hardlinks", "--no-tags", "--single-branch",
            "--branch", "develop", self.repo, path)
        git(path, "fetch", "-q", "--no-tags", "origin", *[f"{branch}:{branch}" for branch in self.visible])
        git(path, "remote", "remove", "origin")
        os.makedirs(f"{path}/scratch")
        with open(f"{path}/.git/info/exclude", "a") as f:
            f.write("scratch/\n__pycache__/\n")
        git(path, "merge", "--no-ff", "--no-commit", self.branch, check=False)
        return os.path.realpath(path)

    def changes(self, commits):
        """The commit messages of the changes in `commits`, oldest first, as the first message lists them."""
        hashes = git(self.root, "log", "--reverse", "--no-merges", "--format=%H", commits).split()
        messages = [git(self.root, "log", "-1", "--format=%B", commit).strip() for commit in hashes]
        messages = [message for message in messages if message and message != strip.COMMIT_MESSAGE]
        return "\n\n".join(prompts.fill(self.notes["change"], number=number, message=message)
                           for number, message in enumerate(messages, 1)) or self.notes["no_changes"]

    def original_src(self, name):
        return git(self.root, "show", f"HEAD:src/{name}", check=False)

    def system_prompt(self):
        return prompts.text("merger/system.md", programs=self.programs_line(), edit=self.edit_line(),
                            goal=prompts.text("merger/goal_soft.md" if self.soft else "merger/goal.md"))

    def first_message(self):
        how = (prompts.fill(self.notes["merged_with_conflicts"], files=", ".join(self.conflicts), branch=self.branch)
               if self.conflicts else self.notes["merged_clean"])
        return prompts.text("merger/first.md", branch=self.branch, how=how, base=self.parted_at[:7],
                            into=self.in_develop, mine=self.in_branch)

    def tool_finish(self, arguments, result):
        problems = self.src_problems()
        if problems:
            return "Error: the session is not finished: src/ cannot be committed as it is.\n" + "\n".join(problems)
        self.stop()
        return "Finished."


if __name__ == "__main__":
    Merger.main(__doc__)
