"""The git repository of a graph: src/ only; develop is the root of the cycle, a ticket has its branch."""
import os
import shutil
import subprocess

from nrhsi.git import archive, git, succeeds


class Repo:
    def __init__(self, path):
        self.path = path

    def git(self, *arguments, **options):
        return git(self.path, *arguments, **options)

    def start(self, bench, harness=None):
        if os.path.isdir(f"{self.path}/.git"):
            return
        shutil.rmtree(self.path, ignore_errors=True)
        os.makedirs(self.path)
        if harness:
            shutil.copytree(harness, f"{self.path}/src", ignore=shutil.ignore_patterns("__pycache__"))
        else:
            bench.start_harness(f"{self.path}/src")
        self.git("init", "-q", "-b", "develop")
        with open(f"{self.path}/.git/info/exclude", "a") as f:
            f.write("__pycache__/\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "The harness as it was")

    def head(self, branch="HEAD"):
        return self.git("rev-parse", branch).strip()

    def checkout(self, branch):
        self.git("checkout", "-q", "-f", branch)

    def put_branch(self, branch, commit):
        self.git("branch", "-f", branch, commit)

    def delete_branch(self, branch):
        self.git("branch", "-D", branch, check=False)

    def fast_forward(self, to):
        self.git("merge", "-q", "--ff-only", to)

    def take_develop_of(self, clone):
        self.git("fetch", "-q", clone, "develop")
        self.fast_forward("FETCH_HEAD")

    def commit_src(self, branch, src, message):
        self.checkout(branch)
        shutil.rmtree(f"{self.path}/src")
        shutil.copytree(src, f"{self.path}/src", ignore=shutil.ignore_patterns("__pycache__"))
        self.git("add", "-A")
        if not self.git("status", "--porcelain").strip():
            return False
        self.git("commit", "-q", "-F", "-", input=message)
        return True

    def export_src(self, revision, folder):
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        subprocess.run(["tar", "-x", "-C", folder], input=archive(self.path, revision, "src"), check=True)

    def is_ancestor(self, older, newer):
        return succeeds(self.path, "merge-base", "--is-ancestor", older, newer)


def same_files(a, b):
    done = subprocess.run(["diff", "-r", "-q", "-x", "__pycache__", a, b], capture_output=True, text=True)
    return done.returncode == 0, done.stdout.strip()
