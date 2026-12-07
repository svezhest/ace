"""git as a colleague would run it, whatever the configuration of this machine: the one of the Command Line Tools,
the same the roles get in their shell."""
import os
import subprocess

GIT_HOME = "/Library/Developer/CommandLineTools"
GIT = f"{GIT_HOME}/usr/bin/git"
COLLEAGUE = ["-c", "user.name=colleague", "-c", "user.email=colleague@example.org", "-c", "commit.gpgsign=false"]
NO_CONFIGURATION = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}


def run(folder, arguments, **options):
    return subprocess.run([GIT, *COLLEAGUE, *arguments], cwd=folder, env={**os.environ, **NO_CONFIGURATION},
                          capture_output=True, **options)


def git(folder, *arguments, input=None, check=True):
    """-> what the command printed; RuntimeError if it failed and `check` is set."""
    done = run(folder, arguments, input=input, text=True)
    if done.returncode and check:
        raise RuntimeError(f"git {' '.join(arguments)}: {done.stderr.strip()[:500]}")
    return done.stdout


def succeeds(folder, *arguments):
    return run(folder, arguments).returncode == 0


def archive(folder, revision, path):
    """-> `path` as it is at `revision`, a tar."""
    return run(folder, ["archive", revision, path], check=True).stdout
