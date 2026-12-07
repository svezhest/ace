"""Where the sandbox keeps its programs and its python."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PROGRAMS = os.path.join(HERE, "programs")    # the sources of the programs
BIN = os.path.join(HERE, "bin")              # built by nrhsi.sandbox.setup: python3 and the programs
SITE = os.path.join(HERE, "site")            # what python3 imports at its start
PYTHON = os.path.join(BIN, "python3")
RUNS = os.path.join(BIN, "runs")
SEARCH_PATH = f"{BIN}:/usr/bin:/bin"         # where the shell of the sandbox finds a program


def interpreter():
    """bin/python3 is a link to the interpreter of the sandbox (nrhsi.sandbox.setup makes it): `launcher` is the file
    it leads to, `app` the binary a framework build starts from it, `home` where the standard library is."""
    if not os.path.islink(PYTHON):
        raise SystemExit(f"{BIN} is not built: run python3 -m nrhsi.sandbox.setup")
    launcher = os.path.realpath(PYTHON)
    if ".framework/" not in launcher:
        assert os.path.isfile(launcher), launcher
        return {"launcher": launcher, "app": launcher, "home": os.path.dirname(os.path.dirname(launcher))}
    version = os.path.dirname(os.path.dirname(launcher))
    framework = os.path.dirname(os.path.dirname(version))
    app = os.path.join(version, "Resources/Python.app/Contents/MacOS/Python")
    assert framework.endswith(".framework") and os.path.isfile(app), (launcher, app)
    return {"launcher": launcher, "app": app, "home": framework}
