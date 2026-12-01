"""BR9: старый (git REV) и новый разбор на всех командах bash из логов писателя и ревьювера.
Печатает каждое изменение: было отклонено -> пропущено, было пропущено -> отклонено, другой текст отказа.
  python3 probes/1201/replay_check.py [REV=HEAD]"""
import collections, glob, importlib.util, json, subprocess, sys

from nrhsi import researcher as F
from nrhsi.researcher import check as NEW

REV = sys.argv[1] if len(sys.argv) > 1 else "HEAD"
src = subprocess.run(["git", "show", f"{REV}:nrhsi/researcher/check.py"], capture_output=True, text=True, check=True).stdout
spec = importlib.util.spec_from_loader("nrhsi.researcher._check_old", loader=None)
OLD = importlib.util.module_from_spec(spec)
OLD.__package__ = "nrhsi.researcher"
exec(compile(src, f"{REV}:check.py", "exec"), OLD.__dict__)


def verdict(K, cmd):
    try:
        cmd, _ = K.lift_heredocs(cmd)
    except K._Deny as e:
        return str(e)
    try:
        return K.check_command(cmd, None, [])
    except Exception as e:                                  # падение разбора — тоже результат
        return f"CRASH {type(e).__name__}: {e}"


def commands():
    roles = [("writer", "runs/evw_1113/logs/*.jsonl"), ("writer", "runs/l1_1129/logs/*.jsonl"),
             ("reviewer", "runs/res_1124/*/*/logs/*.jsonl")]
    for role, pat in roles:
        for f in sorted(glob.glob(pat)):
            for line in open(f):
                r = json.loads(line)
                if r.get("type") != "turn":
                    continue
                for t in r.get("tool_calls") or []:
                    name = t.get("name") or t.get("function", {}).get("name")
                    raw = t.get("arguments") if "arguments" in t else t.get("function", {}).get("arguments")
                    if name != "bash":
                        continue
                    try:
                        cmd = json.loads(raw or "{}").get("command")
                    except Exception:
                        continue
                    if isinstance(cmd, str):
                        yield role, f, cmd


POL = {"writer": ("final", {"RUNS_TOOL": False, "SCRATCH": False}), "reviewer": ("final", {})}
c = collections.Counter()
seen = set()
for role, f, cmd in commands():
    if (role, cmd) in seen:
        continue
    seen.add((role, cmd))
    F.apply_policy(*POL[role])
    a, b = verdict(OLD, cmd), verdict(NEW, cmd)
    c[role, "total"] += 1
    if a == b:
        c[role, "same"] += 1
        continue
    kind = "denied->allowed" if b is None else "allowed->denied" if a is None else "text"
    c[role, kind] += 1
    print(f"### {role} {kind} {f.split('/')[-1]}\nCMD: {cmd[:400]!r}\nOLD: {str(a)[:200]}\nNEW: {str(b)[:300]}\n")
print(dict(sorted(c.items())))
