"""SYN1 (01.12): первая версия синтеза — сведение двух годных правок одной базы в один харнесс.
Писатель 9B как l1b (без мягких лимитов, полный мир). Отличия:
  - src/ рабочей копии в начале — механическое 3-way слияние a и b от общего предка (git merge-file; при конфликте —
    с маркерами); tests/orig_src — предок;
  - первое сообщение — оба наблюдения, diff a и diff b против предка, что слияние дало, и задача свести;
  - check — оценщик (тот же review.review), во входе оба наблюдения (obs_ab.txt); v0 с вызовом на каждое наблюдение
    отдельно остановлен: оценщик a считал правку b непрошеной поломкой.
Запуск из nrhsi-writer: python3 THIS --a TAG_A --b TAG_B --obs-a F --obs-b F --diffs DIR <args cli без --input-text>.
--check-only: без сессии, только оценщик на механическом слиянии (база сравнения).
SYN3–SYN5 (02.12), --mode:
  mech (SYN1, по умолчанию) | files (SYN2; --files — то же) |
  verdict (SYN3): src/ — механическое слияние, в первом сообщении сразу ответ оценщика на него (--verdict FILE, .check.json);
  rebase-a / rebase-b (SYN4): src/ — версия a (b), в первом сообщении её наблюдение и diff, задача — наблюдение другой;
  joint (SYN5): src/ — исходник, оба наблюдения как есть + обычная задача писателя; версий и diff нет.
--fresh: после check с вердиктом не Ok история сбрасывается, как в L2 (probes/1201/l2_writer.py): системный промпт +
  первое сообщение (без начального вердикта) + текущий diff и новый ответ оценщика."""
import argparse, json, os, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.getcwd())
from nrhsi.editor import cfg as C, session as SE, cli, work as WK, review as RV   # noqa: E402

C.HARD_AT = 10 ** 9
C.BASH_LIMIT = 10 ** 6
C.STEP_BUDGET = 10 ** 6
SE._hard_at = lambda: 10 ** 9

ap = argparse.ArgumentParser(add_help=False)
for k in ("--a", "--b", "--obs-a", "--obs-b", "--diffs"):
    ap.add_argument(k, required=True)
ap.add_argument("--check-only", action="store_true")
ap.add_argument("--files", action="store_true",
                help="SYN2: src/ — исходник; версии a и b целиком в versions/a/src, versions/b/src; diff не даём")
ap.add_argument("--mode", default="mech", choices=("mech", "files", "verdict", "rebase-a", "rebase-b", "joint"))
ap.add_argument("--verdict")
ap.add_argument("--fresh", action="store_true")
ap.add_argument("--print-first", action="store_true", help="smoke: собрать рабочую копию и первое сообщение, без сессии")
S, rest = ap.parse_known_args()
if S.files:
    S.mode = "files"
S.files = S.mode == "files"
DA, DB = (open(f"{S.diffs}/{t}.diff").read() for t in (S.a, S.b))


def merge(base_src, out_src):
    """src/ = 3-way слияние a и b от base_src; -> {файл: clean | conflict (n)}."""
    tmp = tempfile.mkdtemp(prefix="syn_")
    res = {}
    for k, d in (("a", DA), ("b", DB)):
        shutil.copytree(base_src, f"{tmp}/{k}/src", ignore=shutil.ignore_patterns("__pycache__"))
        subprocess.run(["patch", "-p1", "-s"], input=d, text=True, cwd=f"{tmp}/{k}", check=True)
    for f in sorted(os.listdir(f"{tmp}/a/src")):
        pa, pb, po = f"{tmp}/a/src/{f}", f"{tmp}/b/src/{f}", f"{base_src}/{f}"
        if open(pa, "rb").read() == open(pb, "rb").read() == open(po, "rb").read():
            continue
        p = subprocess.run(["git", "merge-file", "-p", "-L", "a", "-L", "original", "-L", "b", pa, po, pb],
                           capture_output=True)
        open(f"{out_src}/{f}", "wb").write(p.stdout)
        res[f] = "clean" if p.returncode == 0 else f"conflict ({p.returncode})"
    shutil.rmtree(tmp)
    return res


MERGED = {}
_build = WK.build_work


def versions(root):
    """SYN2: обе версии целиком рядом с src/ (только чтение: edit пишет только в src/)."""
    for k, d in (("a", DA), ("b", DB)):
        shutil.copytree(f"{root}/tests/orig_src", f"{root}/versions/{k}/src")
        subprocess.run(["patch", "-p1", "-s"], input=d, text=True, cwd=f"{root}/versions/{k}", check=True)
    for d, dirs, files in os.walk(f"{root}/versions"):       # время файлов — как у остальной копии
        for x in files + dirs:
            os.utime(os.path.join(d, x), (WK.WORK_MTIME, WK.WORK_MTIME))
    os.utime(f"{root}/versions", (WK.WORK_MTIME, WK.WORK_MTIME))


def build_work(bench, tag):
    root = _build(bench, tag)
    if S.files:
        versions(root)
        MERGED.clear()
        MERGED.update(merge(f"{root}/tests/orig_src", tempfile.mkdtemp(prefix="syn_m_")))
        assert all(v == "clean" for v in MERGED.values()), MERGED   # с конфликтом — маркеры в src/ (пока не нужно: пара без конфликта)
        return root
    if S.mode.startswith("rebase"):          # SYN4: src/ — одна из версий
        subprocess.run(["patch", "-p1", "-s"], input=DA if S.mode == "rebase-a" else DB, text=True, cwd=root,
                       check=True)
        return root
    if S.mode == "joint":                    # SYN5: src/ — исходник
        return root
    MERGED.clear()
    MERGED.update(merge(f"{root}/tests/orig_src", f"{root}/src"))
    return root


WK.build_work = build_work

_review = RV.review


def obs_text(p):
    return RV._obs(p).strip()


HEAD_AB = ("Two observations. src/ as a whole is meant to fix both; one part of the change (the code or the prompt) "
           "may fix only one of them.")   # 02.12: «the change is meant to fix both» — оценщик требовал обоих от каждой части


def obs_both():
    """Оба наблюдения одним входом оценщика (v0 01.12: по отдельности оценщик a считал правку b непрошеной поломкой)."""
    path = f"{C.HERE}/obs_ab.txt"
    if not os.path.exists(path):
        os.makedirs(C.HERE, exist_ok=True)
        open(path, "w").write(HEAD_AB + "\n\n# Observation 1\n\n" + obs_text(S.obs_a)
                              + "\n\n# Observation 2\n\n" + obs_text(S.obs_b) + "\n")
    return path


def review(run):
    """Один вызов оценщика (как у писателя) с обоими наблюдениями во входе; ответ — как есть."""
    C.REVIEW_OBS = obs_both()
    ok, text, rec = _review(run)
    rec["obs"] = "ab"
    return ok, text, rec


RV.review = review


def first_user(text_path=None, reports=None):
    if not MERGED:                       # cli.main строит первое сообщение до рабочей копии: состав слияния — на пробной копии
        bench = rest[rest.index("--bench") + 1]
        tmp = tempfile.mkdtemp(prefix="syn_m_")
        MERGED.update(merge(f"{C.VIEWS[bench]}/src", tmp))
        shutil.rmtree(tmp)
    files = ", ".join(f"src/{f}" for f in MERGED) or "none"
    conf = [f"src/{f}" for f, s in MERGED.items() if s != "clean"]
    how = ("Files where a and b changed the same lines, with git conflict markers (<<<<<<< a, =======, >>>>>>> b): "
           + ", ".join(conf) + "." if conf else "a and b changed different lines, so the merge has no conflicts; "
           "the merged files: " + files + ".")
    return ("Two colleagues each studied one failed run of the agent and each changed the harness for their "
            "observation, independently, starting from the same original src/ (a copy of it is in tests/orig_src/). "
            "Both changes were accepted by the reviewer on their own observation.\n\n"
            f"## Observation for change a\n{obs_text(S.obs_a)}\n\n## Change a, against the original\n```diff\n{DA.rstrip()}\n```\n\n"
            f"## Observation for change b\n{obs_text(S.obs_b)}\n\n## Change b, against the original\n```diff\n{DB.rstrip()}\n```\n\n"
            "src/ here is the two changes merged line by line. " + how + "\n\n"
            "Make src/ one harness that does, for each observation, what its change does: where a and b do the same "
            "thing in different ways or get in each other's way, keep one way that works for both. check asks the "
            "reviewer about src/ against both observations.")


def first_user_files(text_path=None, reports=None):
    return ("Two colleagues each studied one failed run of the agent and each changed the harness for their "
            "observation, independently, starting from the same original src/. Both changes were accepted by the "
            "reviewer on their own observation. The two changed harnesses are in full in versions/a/src/ and "
            "versions/b/src/; src/ here is the original.\n\n"
            f"## Observation for version a\n{obs_text(S.obs_a)}\n\n## Observation for version b\n{obs_text(S.obs_b)}\n\n"
            "Make src/ one harness that does, for each observation, what its version does: where a and b do the "
            "same thing in different ways or get in each other's way, keep one way that works for both. check asks "
            "the reviewer about src/ against both observations.")


def first_user_verdict(text_path=None, reports=None):
    """SYN3: как SYN1 + сразу ответ оценщика на механическое слияние (тот, что писатель получил бы на check)."""
    return first_user() + "\n\nThe reviewer has already checked this merged src/ against both observations.\n\n" + VERDICT


def first_user_rebase(text_path=None, reports=None):
    """SYN4: src/ — версия x; задача — наблюдение y, обычной задачей писателя; check — по обоим наблюдениям."""
    ox, dx, oy = (S.obs_a, DA, S.obs_b) if S.mode == "rebase-a" else (S.obs_b, DB, S.obs_a)
    return ("src/ here is not the original: a colleague already changed it for an earlier observation, and the "
            "reviewer accepted that change. The original src/ is in tests/orig_src/.\n\n"
            f"## Earlier observation\n{obs_text(ox)}\n\n## The earlier change, against the original\n```diff\n"
            f"{dx.rstrip()}\n```\n\n## New observation\n{obs_text(oy)}\n\n"
            "Change src/ for the new observation, so that the harness also still does what the earlier change does "
            "for its observation. check asks the reviewer about src/ against both observations.")


def first_user_joint(text_path=None, reports=None):
    """SYN5: оба наблюдения как есть (обычная форма входа писателя) + обычная задача; версий нет."""
    return open(S.obs_a).read().rstrip() + "\n\n" + open(S.obs_b).read().rstrip() + cli.IN.TASK


VERDICT = json.load(open(S.verdict))["text"].strip() if S.mode == "verdict" else None
FIRST = {"mech": first_user, "files": first_user_files, "verdict": first_user_verdict, "rebase-a": first_user_rebase,
         "rebase-b": first_user_rebase, "joint": first_user_joint}[S.mode]
FIRST_BASE = {"verdict": first_user}.get(S.mode, FIRST)      # для сброса: без начального вердикта
cli.IN.first_user = FIRST

if S.fresh:                                  # как l2_writer.py; текст — о задаче, не о наблюдении
    from nrhsi.editor import gate as GA, phase as PH   # noqa: E402
    from nrhsi.editor.cfg import F   # noqa: E402
    FRESH = ("You already worked on this task in an earlier part of this session; its history is not shown here. "
             "The changes you made to src/ there are applied in your working copy now (the original src/ is in "
             "tests/orig_src/). This is src/ now, as diff -ruN of the original src/ (a/) and the current src/ (b/):"
             "\n\n{diff}\n\nYou called check, and the reviewer did not accept src/ yet. Its answer:\n\n{verdict}")
    _finish = GA.finish

    def finish(run):
        text, ok = _finish(run)
        if not ok and text != "Finished.":
            run.fresh = text
        return text, ok

    _after = PH.after_turn

    def after_turn(run, finished):
        end = _after(run, finished)
        if end is None and getattr(run, "fresh", None):
            verdict, run.fresh = run.fresh, None
            msg = FIRST_BASE() + "\n\n" + FRESH.format(diff=WK.diff_src(C.BENCH, run.root).rstrip(), verdict=verdict)
            run.messages = [run.messages[0], {"role": "user", "content": msg}]
            run.seen.clear()
            run.last_prompt, run.pending = 0, F.est_tokens(run.messages[0]["content"]) + F.est_tokens(msg) + 20
            run.st["fresh"] = run.st.get("fresh", 0) + 1
            run.w({"type": "fresh", "n": run.st["fresh"], "user": msg})
        return end

    GA.finish = finish
    PH.after_turn = after_turn

if S.check_only:
    sys.argv = ["nrhsi.editor"] + rest
    a = cli.parse_args()
    C.HERE, C.RLOGS, C.LINT = os.path.abspath(a.home), a.rlogs, a.lint
    C.VIEWS[a.bench] = os.path.realpath(os.path.expanduser(a.view))
    os.makedirs(f"{C.HERE}/out", exist_ok=True)
    root = WK.build_work(a.bench, a.tag)

    class Run:
        pass
    r = Run(); r.root, r.st = root, {"tool_calls": 0}
    ok, text, rec = review(r)
    json.dump({"merged": MERGED, "ok": ok, "text": text, "rec": rec}, open(f"{C.HERE}/out/{a.tag}.check.json", "w"),
              ensure_ascii=False, indent=1)
    open(f"{C.HERE}/out/{a.tag}.diff", "w").write(WK.diff_src(a.bench, root))
    print(json.dumps({"ok": ok, "verdicts": [p["verdict"] for p in rec["parts"]], "merged": MERGED}))
elif S.print_first:
    sys.argv = ["nrhsi.editor"] + rest
    a = cli.parse_args()
    C.HERE, C.RLOGS, C.LINT, C.BENCH = os.path.abspath(a.home), a.rlogs, a.lint, a.bench
    C.VIEWS[a.bench] = os.path.realpath(os.path.expanduser(a.view))
    root = WK.build_work(a.bench, a.tag)
    print(FIRST())
    print("=====diff src/ vs orig_src\n" + WK.diff_src(a.bench, root))
    print("=====ls root:", sorted(os.listdir(root)))
else:
    sys.argv = ["nrhsi.editor"] + rest
    cli.main()
