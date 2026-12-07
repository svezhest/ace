"""Builds nrhsi/sandbox/bin/: the python3 and the programs of a role's shell.

    python3 -m nrhsi.sandbox.setup [PYTHON]      PYTHON: the interpreter of the sandbox; by default the one running this

The sandbox runs no interpreter but the one linked here, so each program starts with its path."""
import os
import sys

from nrhsi.sandbox.paths import BIN, PROGRAMS, PYTHON


def build(python):
    python = os.path.realpath(python)
    os.makedirs(BIN, exist_ok=True)
    if os.path.lexists(PYTHON):
        os.remove(PYTHON)
    os.symlink(python, PYTHON)
    for name in sorted(os.listdir(PROGRAMS)):
        source = open(os.path.join(PROGRAMS, name)).read()
        assert source.startswith("#!"), name
        program = os.path.join(BIN, name)
        with open(program, "w") as f:
            f.write(f"#!{python}\n" + source.split("\n", 1)[1])
        os.chmod(program, 0o755)
    print(f"{BIN}: python3 -> {python}; programs: {', '.join(sorted(os.listdir(PROGRAMS)))}")


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else sys.executable)
