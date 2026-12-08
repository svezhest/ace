"""The files of a benchmark as they were published: a repository at a fixed commit, fetched from where it is."""
import subprocess
import tempfile


class Original:
    def __init__(self, repository, commit):
        self.repository, self.commit = repository, commit
        self.folder = tempfile.TemporaryDirectory()
        self.git("init", "-q")
        self.git("remote", "add", "origin", repository)
        self.git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", commit)

    def git(self, *command):
        return subprocess.run(["git", "-C", self.folder.name, *command], capture_output=True, check=True).stdout

    def file(self, path):
        return self.git("show", f"{self.commit}:{path}")

    def checked_out(self):
        self.git("checkout", "-q", self.commit)
        return self.folder.name

    def __str__(self):
        return f"{self.repository} at {self.commit[:7]}"
