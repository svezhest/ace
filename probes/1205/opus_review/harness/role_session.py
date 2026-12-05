"""Обёртка писателя или слияния графа (probes/1205/graph_writer.py | graph_merge.py) без модели: запуск с --dry
(печать системного промпта и первого сообщения), затем проверки на объектах той же сессии.

  python3 role_session.py writer|merge OUT_JSON_UNUSED REPO BRANCH VISIBLE VIEW HOME TAG TICKET
Запускается с PYTHONPATH=<nrhsi-writer>, cwd — временный каталог; пишет только в HOME и TMPDIR."""
import contextlib, io, json, os, runpy, subprocess, sys

sys.dont_write_bytecode = True
kind, _, repo, branch, visible, view, home, tag, ticket = sys.argv[1:10]
M = "/Users/user/Projects/nrhsi"
script = f"{M}/probes/1205/graph_writer.py" if kind == "writer" else f"{M}/probes/1205/graph_merge.py"
argv = [script, "--repo", repo, "--branch", branch, "--bench", "app", "--view", view, "--full-view", view,
        "--tag", tag, "--home", home, "--seed", "1", "--stand", "think9c7", "--lint", f"{M}/editor/lint", "--dry"]
if kind == "writer":
    argv += ["--ticket", ticket]
else:
    argv += ["--visible", visible]
sys.argv = argv
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    G = runpy.run_path(script, run_name="__main__")
system, first = buf.getvalue().split("\n-----\n", 1)

from nrhsi.editor import cfg as C, tools as TO, phase as PH, inputs as IN   # noqa: E402
from nrhsi.editor.cfg import F                                             # noqa: E402

res = {"system": system, "first": first.strip(), "bash_limit": C.BASH_LIMIT, "allowed": sorted(F.ALLOWED)}
if kind == "writer":
    res["ticket_text"] = IN.ticket_text(json.load(open(ticket)))


# --- лимит bash: предупреждение и конец (без модели: F.bash_output подменён)
class R:
    def __init__(self):
        self.st = {"bash_calls": 0, "tool_calls": 0, "bad_call": 0, "repeats": 0, "denied": 0, "truncated": 0}
        self.final_left, self.seen, self.root, self.prof, self.notes = 0, {}, home, None, []

    def note_user(self, t):
        self.notes.append(t)


F.bash_output = lambda cmd, root, prof: (True, "out", "out", {}, False)
r = R()
outs = []
for i in range(1, 82):
    out, _ = TO.bash_call(r, {"command": f"echo {i}"}, {})
    outs.append(out)
    if PH.after_turn(r, False):
        break
res["warn_at"] = [i + 1 for i, o in enumerate(outs) if "left" in o]
res["warn_text"] = [o for o in outs if "left" in o]
res["unavailable_at"] = [i + 1 for i, o in enumerate(outs) if "no longer available" in o]
res["final_notes"] = r.notes

# --- рабочая копия
C.HERE = home
C.VIEWS["app"] = view
root = G["build_work"]("app", tag) if kind == "writer" else G["build_repo"](f"{home}/work/{tag}")[0]
gitb = "/Library/Developer/CommandLineTools/usr/bin/git"
env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
q = lambda *a: subprocess.run([gitb, *a], cwd=root, env=env, capture_output=True, text=True).stdout
res["head"] = q("rev-parse", "--abbrev-ref", "HEAD").strip()
res["branches"] = sorted(q("for-each-ref", "--format=%(refname)").split())
res["log"] = q("log", "--format=%s", "HEAD").splitlines()
res["status"] = q("status", "--porcelain")
res["root_listing"] = sorted(os.listdir(root))
print("RESULT " + json.dumps(res, ensure_ascii=False))
