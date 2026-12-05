"""Общее для тестов графа v3: пути, временные каталоги, загрузка nrhsi/tree.py, программируемые заглушки ролей.

Ничего не пишет в три каталога кода и в runs/: всё — в opus_review/tmp. Байткод не пишется (PYTHONDONTWRITEBYTECODE
и sys.dont_write_bytecode выставляются здесь же, до первого импорта кода под проверкой; подпроцессы наследуют env)."""
import contextlib
import glob
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
import warnings
warnings.simplefilter("ignore", ResourceWarning)

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))      # opus_review
TMP = os.path.join(HERE, "tmp")
HARNESS = os.path.join(HERE, "harness")
M = os.path.abspath(os.path.join(HERE, "..", "..", ".."))                # репозиторий, в котором лежат тесты
W = D = M                                                               # 05.12: все роли идут из одного дерева (nrhsi/tree.py)
os.makedirs(TMP, exist_ok=True)


def mktmp(prefix):
    return tempfile.mkdtemp(prefix=prefix, dir=TMP)


def run_harness(script, *args, cwd=None, pythonpath=None, timeout=900):
    """harness/<script> в отдельном процессе (пакет nrhsi писателя/драфтера не смешивается с nrhsi оркестратора)."""
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": TMP + "/"}
    if pythonpath:
        env["PYTHONPATH"] = pythonpath
    p = subprocess.run([sys.executable, os.path.join(HARNESS, script), *map(str, args)], cwd=cwd or TMP, env=env,
                       capture_output=True, text=True, timeout=timeout)
    return p


def harness_json(script, *args, **kw):
    p = run_harness(script, *args, **kw)
    last = [l for l in p.stdout.splitlines() if l.startswith("RESULT ")]
    if not last:
        raise AssertionError(f"{script}: нет строки RESULT; rc={p.returncode}\nstdout:\n{p.stdout[-3000:]}\nstderr:\n{p.stderr[-3000:]}")
    return json.loads(last[-1][len("RESULT "):])


def load_tree():
    """Свежий экземпляр модуля nrhsi/tree.py (свои глобальные: заглушки подменяются без следа для других тестов)."""
    spec = importlib.util.spec_from_file_location("tree_v3_under_test", os.path.join(M, "nrhsi", "tree.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git(repo, *a, ok=True):
    p = subprocess.run(["git", *a], cwd=repo, capture_output=True, text=True,
                       env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"})
    if ok and p.returncode:
        raise RuntimeError(f"git {a}: {p.stderr}")
    return p.stdout


START_SRC = {
    "harness.py": '"""The agent loop."""\nimport hooks  # the hooks\n\n\ndef run(x):\n    """Run once."""\n    # step\n    return hooks.f(x)\n',
    "hooks.py": 'def f(x):\n    # identity\n    return x\n',
    "bridge.py": '"""Bridge."""\nSTEP_LIMIT = 30\n',
    "starting_prompt.md": "You are an agent. # not a comment\n",
}


class Killed(BaseException):
    """Имитация kill -9: процесс графа умирает, несохранённое в tree.json теряется."""


class Graph:
    """Граф на заглушках: замер, драфтер, фильтратор, писатель программируются функциями сценария; слияние —
    заглушка самого tree.py (fake_merge), обёрнутая для учёта вызовов.

    failed(nid) -> номера проваленных прогонов (всего m);
    findings(nid, run) -> [{event, description}];
    filt(nid, run, index, event) -> ("ticket", [{run, steps, explanation}]) | ("reject", text) | ("crash",);
    writer(nid, n, k) -> "ok" | "fail" | "crash" | ("ok", {файл: текст}) — правка в src;
    drafter_reason(nid, run) -> причина конца сессии драфтера (по умолчанию finish)."""

    def __init__(self, m=10, failed=None, findings=None, filt=None, writer=None, drafter_reason=None):
        self.m = m
        self.failed = failed or (lambda nid: list(range(1, m + 1)))
        self.findings = findings or (lambda nid, run: [{"event": 5, "description": f"A in {run}"}])
        self.filt = filt or (lambda nid, run, index, event: ("ticket", [{"run": run, "steps": [event], "explanation": "x"}]))
        self.writer = writer or (lambda nid, n, k: "ok")
        self.drafter_reason = drafter_reason or (lambda nid, run: "finish")
        self.calls = []
        self.out = os.path.join(mktmp("graph_"), "graph_t")
        os.makedirs(f"{self.out}/start/src")
        for f, t in START_SRC.items():
            open(f"{self.out}/start/src/{f}", "w").write(t)
        open(f"{self.out}/start/README.md", "w").write("# start\n")
        self.crash_at = None       # номер сохранения tree.json, на котором граф «убит»
        self.saves = 0
        self.dead = False

    # --- заглушки
    def _install(self, T):
        g = self

        def measure(a, pre, view, seed):
            nid = os.path.basename(view)
            src = {os.path.relpath(p, f"{pre}/src"): open(p).read() for p in glob.glob(f"{pre}/src/**/*", recursive=True)
                   if os.path.isfile(p)}
            g.calls.append(("measure", nid, src))
            os.makedirs(f"{view}/logs")
            shutil.copytree(f"{pre}/src", f"{view}/src")
            bad = set(g.failed(nid))
            rows = [{"run": i, "ok": i not in bad, "reason": "x"} for i in range(1, a.m + 1)]
            open(f"{view}/logs/results.jsonl", "w").write("".join(json.dumps(r) + "\n" for r in rows))
            for r in rows:                                   # журнал в форме раннера: событие 1 — промпт
                open(f"{view}/logs/run_{r['run']}.jsonl", "w").write(
                    json.dumps({"n": 1, "event": "prompt", "messages": []}) + "\n"
                    + json.dumps({"n": 2, "event": "bridge", "call": "end", "reason": "x"}) + "\n")
            json.dump({"ok": sum(r["ok"] for r in rows), "n": len(rows)}, open(f"{view}/summary.json", "w"))

        def drafter(view, home, tag, run):
            nid = os.path.basename(view)
            g.calls.append(("drafter", nid, run))
            os.makedirs(f"{home}/out", exist_ok=True)
            os.makedirs(f"{home}/logs", exist_ok=True)
            fs = g.findings(nid, run)
            if fs is None:                         # процесс упал до файла находок
                return
            json.dump({"run": run, "reason": g.drafter_reason(nid, run), "findings": fs},
                      open(f"{home}/out/{tag}.findings.json", "w"))
            open(f"{home}/logs/{tag}.jsonl", "w").write('{"type": "end"}\n')

        def filtrator(view, home, tag, finding_file, index):
            nid = os.path.basename(view)
            d = json.load(open(finding_file))
            f = d["findings"][index - 1]
            g.calls.append(("filtrator", nid, d["run"], index, f["event"]))
            os.makedirs(f"{home}/logs", exist_ok=True)
            dec = g.filt(nid, d["run"], index, f["event"])
            if dec[0] == "crash":
                open(f"{home}/logs/x_{tag}.jsonl", "w").write('{"type": "meta"}\n')   # нет записи end
                return
            rep = {"reject": dec[1]} if dec[0] == "reject" else {"description": f"problem at {f['event']}", "runs": dec[1]}
            open(f"{home}/logs/x_{tag}.jsonl", "w").write(json.dumps({"type": "end", "reason": "finish", "reports": [rep]}) + "\n")

        def writer(a, view, home, tag, n, k, seed):
            nid = os.path.basename(view)
            repo = f"{a.out}/repo"
            branch = f"feature/ticket-{n:02d}"
            g.calls.append(("writer", nid, n, k, {
                "branch_rev": git(repo, "rev-parse", branch).strip(),
                "node_commit": T_nodes(a)[nid]["commit"],
                "seed": seed,
            }))
            dec = g.writer(nid, n, k)
            for d in ("logs", "out", "work"):
                os.makedirs(f"{home}/{d}", exist_ok=True)
            if dec == "crash":
                return
            work = f"{home}/work/{tag}"
            shutil.rmtree(work, ignore_errors=True)
            shutil.copytree(f"{view}/src", f"{work}/src")
            files = dec[1] if isinstance(dec, tuple) else {f"change_{n:02d}.py": f"def change_{n}_{k}():\n    return {n}\n"}
            for rel, text in files.items():
                os.makedirs(os.path.dirname(f"{work}/src/{rel}"), exist_ok=True)
                open(f"{work}/src/{rel}", "w").write(text)
            verdict = "Ok" if (dec == "ok" or isinstance(dec, tuple)) else "Failed"
            open(f"{home}/out/{tag}.diff", "w").write("diff\n")
            open(f"{home}/out/{tag}.summary.json", "w").write("{}")
            open(f"{home}/logs/{tag}.jsonl", "w").write(
                json.dumps({"type": "review", "parts": [{"part": "code", "verdict": verdict, "content": "c"},
                                                         {"part": "prompt", "verdict": "skip"}]}) + "\n" + '{"type": "end"}\n')

        real_merge = T.fake_merge

        def merge(a, home, tag, b, branches):
            g.calls.append(("merge", tag, b, tuple(branches)))
            real_merge(a, home, tag, b, branches)

        def T_nodes(a):
            return json.load(open(f"{a.out}/tree.json"))["nodes"]

        T.fake_measure, T.fake_drafter, T.fake_filtrator, T.fake_writer, T.fake_merge = measure, drafter, filtrator, writer, merge

        real_json = T.json

        class J:          # json с учётом сохранений tree.json (точка «убийства» процесса)
            load, loads, dumps = real_json.load, real_json.loads, real_json.dumps

            @staticmethod
            def dump(obj, fp, **kw):
                if getattr(fp, "name", "").endswith("tree.json.tmp"):
                    if g.dead:          # процесс уже мёртв: обработчик except в main ничего не сохраняет
                        raise Killed()
                    g.saves += 1
                    if g.crash_at is not None and g.saves == g.crash_at:
                        g.dead = True
                        raise Killed()
                return real_json.dump(obj, fp, **kw)
        T.json = J

    def run(self, cycles=1):
        """-> (журнал stdout, исключение или None). Новый экземпляр tree.py на каждый запуск (как новый процесс)."""
        T = load_tree()
        self._install(T)
        self.dead = False
        sys_argv = sys.argv
        sys.argv = ["tree.py", "appworld", "--out", self.out, "--dry-plumbing", "--cycles", str(cycles), "--m", str(self.m)]
        buf = io.StringIO()
        err = None
        try:
            with contextlib.redirect_stdout(buf):
                T.main()
        except BaseException as e:  # noqa: BLE001
            err = e
        finally:
            sys.argv = sys_argv
        return buf.getvalue(), err

    # --- чтение итога
    def tree(self):
        return json.load(open(f"{self.out}/tree.json"))

    @property
    def repo(self):
        return f"{self.out}/repo"

    def of(self, kind, nid=None):
        return [c for c in self.calls if c[0] == kind and (nid is None or c[1] == nid)]
