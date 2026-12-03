"""SYN9 (02.12): итоговая версия src/ — оценщику N раз (Haiku, оба наблюдения одним входом), вердикт большинством.
Вход — diff против src/ вида (как out/<tag>.diff сессий) или готовый файл harness.py (--file ИМЯ=ПУТЬ, можно несколько).
Запуск из nrhsi-writer: python3 THIS --view V --bench app --obs-a F --obs-b F --home H --tag T (--diff D | --file harness.py=P)
    [--n 3]. Пишет H/out/T.check3.json и печатает строку итога."""
import argparse, concurrent.futures as CF, json, os, shutil, subprocess, sys
sys.path.insert(0, os.getcwd())
from nrhsi.editor import cfg as C, work as WK, review as RV   # noqa: E402

HEAD_AB = ("Two observations. src/ as a whole is meant to fix both; one part of the change (the code or the prompt) "
           "may fix only one of them.")

ap = argparse.ArgumentParser()
for k in ("--view", "--bench", "--obs-a", "--home", "--tag"):
    ap.add_argument(k, required=True)
ap.add_argument("--obs-b")   # без него — одна правка по своему наблюдению, как оценщик писателя (pred(in))
ap.add_argument("--diff")
ap.add_argument("--file", action="append", default=[])
ap.add_argument("--n", type=int, default=3)
S = ap.parse_args()
C.HERE, C.BENCH = os.path.abspath(S.home), S.bench
C.VIEWS[S.bench] = os.path.realpath(S.view)
os.makedirs(f"{C.HERE}/out", exist_ok=True)
if S.obs_b:
    obs = f"{C.HERE}/obs_ab_{S.tag}.txt"
    open(obs, "w").write(HEAD_AB + "\n\n# Observation 1\n\n" + RV._obs(S.obs_a).strip() + "\n\n# Observation 2\n\n"
                         + RV._obs(S.obs_b).strip() + "\n")
    C.REVIEW_OBS = obs
else:
    C.REVIEW_OBS = S.obs_a


def one(i):
    root = WK.build_work(S.bench, f"{S.tag}_k{i}")
    if S.diff and open(S.diff).read().strip():
        subprocess.run(["patch", "-p1", "-s"], input=open(S.diff).read(), text=True, cwd=root, check=True)
    for fp in S.file:
        name, path = fp.split("=", 1)
        shutil.copy(path, f"{root}/src/{name}")

    class Run:
        pass
    r = Run(); r.root, r.st = root, {"tool_calls": 900 + i}
    ok, text, rec = RV.review(r)
    return {"k": i, "ok": ok, "verdicts": [p["verdict"] for p in rec["parts"]], "text": text,
            "parts": [{k: p.get(k) for k in ("part", "verdict", "content")} for p in rec["parts"]]}


with CF.ThreadPoolExecutor(S.n) as ex:
    res = list(ex.map(one, range(1, S.n + 1)))
diff = WK.diff_src(S.bench, f"{C.HERE}/work/{S.tag}_k1")
nok = sum(r["ok"] for r in res)
json.dump({"tag": S.tag, "ok_votes": nok, "n": S.n, "majority_ok": nok * 2 > S.n, "diff": diff, "checks": res},
          open(f"{C.HERE}/out/{S.tag}.check3.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps({"tag": S.tag, "ok_votes": f"{nok}/{S.n}", "verdicts": [r["verdicts"] for r in res]}))
