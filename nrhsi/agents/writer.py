"""Fixes one ticket in src/; the evaluator accepts the change or answers what is wrong with it."""
import hashlib
import json
import os
import re
import shutil
import subprocess

from nrhsi import prompts, runs, tickets
from nrhsi.agents.editing import EditingAgent, work_copy_path
from nrhsi.agents.evaluator import Evaluator, Review
from nrhsi.bench import Bench
from nrhsi.git import git

WORK_COPY_TIME = 1793491200
NOT_READY = "src/ does not parse as Python.\n"


class Writer(EditingAgent):
    """Works on the branch of the ticket: the last commit is src/ of the node, the runs of the node are in logs/.

    check sends the change to the evaluator; Ok ends the session. A change the evaluator has not seen when the
    turns run out goes to it too. A writer that follows another in the chain starts from the change of that one
    (not committed) and is told what the evaluator answered on it."""

    role = "writer"
    tools = ("bash", "runs", "edit", "check")
    final_tools = ("edit", "check")
    programs = ("git", "runs")
    review_limit = 30
    not_ready_notes = 3

    def __init__(self, bench, view, ticket, repo, branch, previous, **session):
        super().__init__(**session)
        self.view, self.ticket = os.path.realpath(view), ticket
        self.repo, self.branch, self.previous = os.path.realpath(repo), branch, previous
        self.open_sandbox(self.build_work_copy(work_copy_path(self.home, self.tag)))
        self.evaluator = Evaluator(self.stand.name, Bench(bench).task_protocol, self.view, f"{self.home}/reviews")
        self.node_src = tree_hash(f"{self.view}/src")
        self.reviews, self.accepted, self.reviewed_src = 0, False, None
        self.not_ready_src, self.not_ready_noted = None, 0

    @staticmethod
    def add_arguments(parser):
        parser.add_argument("--bench", required=True, help="the benchmark of the node")
        parser.add_argument("--view", required=True, help="the node: README.md, src/, logs/")
        parser.add_argument("--ticket", required=True, type=tickets.load, help="a JSON file, see nrhsi/tickets.py")
        parser.add_argument("--repo", required=True, help="the git repository of the graph")
        parser.add_argument("--branch", required=True, help="the branch of the ticket; its head is src/ of the node")
        parser.add_argument("--previous", type=previous_writer, help="the log of the writer before this one in the chain")

    # ---- the working copy

    def build_work_copy(self, path):
        """README.md, src/ and logs/ of the node; .git holds the branch of the ticket and nothing else.

        Every file has the same time, so that neither ls nor git tells one session from another."""
        self.copy_node(path)
        self.attach_history_of_branch(path)
        if self.previous and self.previous["diff"].strip():
            self.apply_change_of_previous_writer(path)
        for folder in (path, os.path.dirname(path)):
            os.utime(folder, (WORK_COPY_TIME, WORK_COPY_TIME))
        return os.path.realpath(path)

    def copy_node(self, path):
        shutil.rmtree(path, ignore_errors=True)
        os.makedirs(path)
        with open(f"{path}/README.md", "w") as f:
            f.write(open(f"{self.view}/README.md").read() + runs.readme())
        shutil.copytree(f"{self.view}/src", f"{path}/src", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(f"{self.view}/logs", f"{path}/logs")
        set_time(path)

    def attach_history_of_branch(self, path):
        """.git of a clone that has the branch alone; src/ is the only folder git looks at."""
        clone = path + ".clone"
        shutil.rmtree(clone, ignore_errors=True)
        git(os.path.dirname(path), "clone", "-q", "--no-checkout", "--no-hardlinks", "--single-branch",
            "--branch", self.branch, self.repo, clone)
        os.rename(f"{clone}/.git", f"{path}/.git")
        shutil.rmtree(clone)
        git(path, "remote", "remove", "origin")
        with open(f"{path}/.git/info/exclude", "a") as f:
            f.write("/*\n!/src/\n__pycache__/\n")
        git(path, "reset", "-q")
        assert git(path, "status", "--porcelain") == "", f"src/ of the node is not the head of {self.branch}"
        set_time(f"{path}/.git")

    def apply_change_of_previous_writer(self, path):
        subprocess.run(["patch", "-p1", "-s"], input=self.previous["diff"], text=True, cwd=path, check=True)
        assert git(path, "status", "--porcelain").strip()
        set_time(f"{path}/.git")

    def original_src(self, name):
        path = f"{self.view}/src/{name}"
        return open(path).read() if os.path.exists(path) else ""

    def diff(self):
        """The change as a patch for `patch -p1` in a working copy of the same node."""
        done = subprocess.run(["diff", "-ruN", "-x", "__pycache__", f"{self.view}/src", f"{self.root}/src"],
                              capture_output=True, text=True)
        patch = done.stdout.replace(self.view + "/", "a/").replace(self.root + "/", "b/")
        return re.sub(r"(?m)^((?:---|\+\+\+) [ab]/\S+)\t.*$", r"\1", patch)

    # ---- the prompt

    def system_prompt(self):
        return prompts.text("writer/system.md", programs=self.programs_line(), runs=runs.prompt_line(),
                            edit=self.edit_line(self.notes["edit_aside"]))

    def first_message(self):
        first = prompts.text("writer/first.md", observation=tickets.text(self.ticket))
        if self.previous:
            first += "\n\n" + prompts.text("writer/retry.md", verdict=Review(self.previous["review"]).for_next_writer())
        return first

    # ---- the evaluator

    def src_hash(self):
        return tree_hash(f"{self.root}/src")

    def nothing_new_to_review(self, src):
        return src in (self.node_src, self.reviewed_src) or self.reviews >= self.review_limit

    def tool_check(self, arguments, result):
        src = self.src_hash()
        if self.nothing_new_to_review(src):
            self.stop()
            return "Finished."
        problems = self.src_problems()
        if problems:
            return "Error: check did not go to the reviewer: " + NOT_READY + "\n".join(problems)
        review = self.review()
        self.reviewed_src = None if review.no_answer else src
        if review.accepted:
            self.stop()
        return review.for_writer()

    def before_turn(self):
        end = super().before_turn()
        if end:
            self.answer_at_the_end()    # no room left to tell the writer, but the change still gets its verdict
        return end

    def out_of_turns(self):
        answer = self.answer_at_the_end()
        if answer is None:
            return super().out_of_turns()
        if self.accepted:
            return f"finish: reviewer Ok at the end ({self.final_why})"
        self.final_left = self.final_turns
        self.note(f"{answer}\n\n" + prompts.fill(self.notes["final_again"], turns=self.final_turns))
        return None

    def answer_at_the_end(self):
        """A change the evaluator has not seen goes to it -> what the writer is told: the answer, or why the change
        could not go; None — there is nothing to tell."""
        src = self.src_hash()
        if self.accepted or self.nothing_new_to_review(src):
            return None
        problems = self.src_problems()
        if problems:
            if src == self.not_ready_src or self.not_ready_noted >= self.not_ready_notes:
                return None
            self.not_ready_src, self.not_ready_noted = src, self.not_ready_noted + 1
            return ("Error: the turns ran out, and the change did not go to the reviewer: " + NOT_READY
                    + "\n".join(problems))
        review = self.review(at_end=True)
        self.reviewed_src = src
        return self.notes["turns_ran_out"] + review.for_writer()

    def review(self, at_end=False):
        self.reviews += 1
        call = self.stats["tool_calls"]
        review = self.evaluator.review(f"{self.root}/src", self.ticket, f"{self.tag}_{call}", call)
        if at_end:
            review.record["at_end"] = True
        self.log(review.record)
        self.accepted = review.accepted
        return review

    def result(self):
        return {**super().result(), "reviews": self.reviews, "accepted": self.accepted, "diff": self.diff()}


def tree_hash(folder):
    digest = hashlib.sha256()
    paths = [os.path.join(base, name) for base, _, names in os.walk(folder) for name in names]
    for path in sorted(path for path in paths if "__pycache__" not in path):
        digest.update(os.path.relpath(path, folder).encode() + b"\0" + open(path, "rb").read() + b"\0")
    return digest.hexdigest()[:16]


def set_time(top):
    for folder, folders, files in os.walk(top, topdown=False):
        for name in files + folders:
            os.utime(os.path.join(folder, name), (WORK_COPY_TIME, WORK_COPY_TIME), follow_symlinks=False)
    os.utime(top, (WORK_COPY_TIME, WORK_COPY_TIME))


def previous_writer(log_path):
    """What a writer leaves to the next one of the chain: its change and the evaluator's last answer on it."""
    records = [json.loads(line) for line in open(log_path)]
    reviews = [record for record in records if record["type"] == "review"]
    return {"diff": records[-1]["diff"], "review": reviews[-1]}


if __name__ == "__main__":
    Writer.main(__doc__)
