"""For python3 in the sandbox "/" is the directory of the session, as it is for the shell: a path "/..." outside the
directory (NRHSI_ROOT) is opened inside it, unless it is a path of the interpreter itself. Nothing more is
allowed than before: the sandbox profile is the same."""
import builtins
import io
import os

ROOT = os.environ.get("NRHSI_ROOT")
if ROOT:
    import sys
    prefix = sys.base_prefix                                        # the interpreter's own files: its framework or its prefix
    interpreter = prefix.split(".framework/")[0] + ".framework/" if ".framework/" in prefix else prefix.rstrip("/") + "/"
    programs = tuple(folder.rstrip("/") + "/" for folder in os.environ.get("NRHSI_SYS", "").split(":") if folder)
    NOT_MAPPED = (interpreter, "/dev/", "/usr/share/", "/usr/lib/", "/System/", "/Library/Developer/",
                  os.path.dirname(os.path.abspath(__file__)) + "/") + programs

    def _m(path):
        """An absolute path outside the directory -> the same path inside it; the interpreter's own paths stay."""
        if hasattr(path, "__fspath__"):
            path = os.fspath(path)
        if not isinstance(path, str) or not path.startswith("/") or path == ROOT or path.startswith(ROOT + "/"):
            return path
        if path in ("/", "/."):
            return ROOT
        if path.startswith(NOT_MAPPED) or path + "/" in NOT_MAPPED:
            return path
        return ROOT + path

    class _W:
        """A function of the library whose first argument, a path, is taken inside the directory.
        A callable object, not a function: stored in a class (pathlib keeps os.stat that way) it does not bind self.

        The model reads two things of this class, so they stay as they are: its name, if the model prints such a
        function, and the width of the call in __call__ — a traceback through it keeps a row of ^ that wide."""

        def __init__(self, f):
            self.f, self.__name__, self.__doc__ = f, f.__name__, f.__doc__

        def __call__(self, path=None, *a, **k):
            return self.f(*((() if path is None else (_m(path),)) + a), **k)

    import _io
    import posix
    for name in ("stat", "lstat", "listdir", "scandir", "chdir", "access", "open"):
        mapped = _W(getattr(os, name))
        setattr(os, name, mapped)
        setattr(posix, name, mapped)                 # importlib calls posix.stat and posix.listdir directly
    builtins.open = io.open = _W(builtins.open)
    _io.open_code = io.open_code = _W(_io.open_code)  # how import reads the source of a module
