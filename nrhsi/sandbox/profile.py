"""The sandbox-exec profile of a session: deny by default; run the listed programs, read the directory, write scratch/."""
import atexit
import os
import tempfile

from nrhsi.git import GIT_HOME
from nrhsi.sandbox.paths import BIN, PYTHON, RUNS, SITE, interpreter
from nrhsi.sandbox.utilities import BUILTINS

written = []


@atexit.register
def remove_written():
    for path in written:
        try:
            os.unlink(path)
        except OSError:
            pass


def write(root, scratch, programs):
    """-> the path of the profile for a session in `root`; the file is removed when this process ends."""
    handle, path = tempfile.mkstemp(prefix="nrhsi_", suffix=".sb")
    with os.fdopen(handle, "w") as file:
        file.write(text(root, scratch, programs))
    written.append(path)
    return path


def text(root, scratch, programs):
    python = interpreter()
    executables = literals(executables_of(programs, python))
    reads = [BIN, PYTHON, python["launcher"], os.path.dirname(python["launcher"])]
    metadata = ["/"] + sorted({folder for path in (BIN, python["launcher"]) for folder in ancestors(os.path.dirname(path))})
    profile = f"""(version 1)
(deny default)
(allow process-fork)
(allow process-exec {executables})
(allow file-read* {executables})
(allow file-read-data (literal "/"))
(allow file-read* (subpath "/usr/share/locale"))
(allow sysctl-read)
(allow file-read* (literal "/dev/null") (literal "/dev/urandom") (regex #"^/dev/fd/[0-9]+$"))
(allow file-write-data (literal "/dev/null"))
(allow file-read* (subpath "{root}"))
(allow file-read-metadata (literal "{os.path.dirname(root)}"))
(allow file-read* {literals(reads)} (subpath "{python["home"]}") (subpath "{SITE}"))
(allow file-read-metadata {literals(metadata)})
"""
    if scratch:
        profile += f'(allow file-write* (subpath "{scratch}"))\n(deny file-write-create (vnode-type SYMLINK))\n'
    if "git" in programs:
        profile += f'(allow process-exec (subpath "{GIT_HOME}/usr"))\n(allow file-read* (subpath "{GIT_HOME}"))\n'
    return profile


def executables_of(programs, python):
    found = {"/bin/bash", python["launcher"], python["app"]}
    for program in programs - BUILTINS - {"python3", "runs"}:
        for folder in ("/usr/bin", "/bin"):
            path = f"{folder}/{program}"
            if os.path.isfile(path) and os.access(path, os.X_OK):
                found.add(path)
    if "runs" in programs:
        found.add(RUNS)
    return sorted(found)


def literals(paths):
    return " ".join(f'(literal "{path}")' for path in paths)


def ancestors(path):
    found = []
    while path not in ("/", ""):
        found.append(path)
        path = os.path.dirname(path)
    return found
