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
    if not os.path.islink(PYTHON):
        raise SystemExit(f"{BIN} is not built: run python3 -m nrhsi.sandbox.setup")
    launcher = os.path.realpath(PYTHON)
    if ".framework/" in launcher:
        version = os.path.dirname(os.path.dirname(launcher))
        home = os.path.dirname(os.path.dirname(version))
        app = os.path.join(version, "Resources/Python.app/Contents/MacOS/Python")
        assert home.endswith(".framework") and os.path.isfile(app), (launcher, app)
    else:
        assert os.path.isfile(launcher), launcher
        app, home = launcher, os.path.dirname(os.path.dirname(launcher))
    return {"launcher": launcher,    # the file bin/python3 leads to
            "app": app,              # the binary a framework build starts from the launcher
            "home": home}            # where the standard library is
