"""CH1 (02.12, задумка автора): цепочка писателей. Писатель k+1 — новая сессия со своим полным бюджетом; стартует, только
если писатель k кончил свой цикл без Ok оценщика. Получает: задачу (наблюдение) как обычно; src/ — харнесс после
писателя k; примечание, что эта попытка исправить сработала неверно; выход последнего оценщика (по последнему харнессу).
Истории писателя k нет. Лимиты — как l1b/L2 (без мягких лимитов), без сброса внутри сессии.
Запуск из nrhsi-writer: python3 THIS --prev-diff D --prev-log L <args cli>; без --prev-* — первый писатель (= l1b)."""
import argparse, json, os, subprocess, sys
sys.path.insert(0, os.getcwd())
from nrhsi.editor import cfg as C, session as SE, cli, work as WK   # noqa: E402

C.HARD_AT = 10 ** 9
C.BASH_LIMIT = 10 ** 6
C.STEP_BUDGET = 10 ** 6
SE._hard_at = lambda: 10 ** 9

ap = argparse.ArgumentParser(add_help=False)
ap.add_argument("--prev-diff")
ap.add_argument("--prev-log")
S, rest = ap.parse_known_args()


WHAT = {"code": "the change to the code of the harness, with the recorded runs replayed on it",
        "prompt": "the change to what the model gets before its first step (the prompt)"}


def last_verdict(log):
    """ответ оценщика на последнюю версию писателя k — как он его получил, без обращённых к писателю строк."""
    rv = [r for r in map(json.loads, open(log)) if r.get("type") == "review"]
    parts = rv[-1]["parts"]
    out = [f"The reviewer's answer on {WHAT[p['part']]}:\n{p['content'].strip()}" for p in parts
           if p.get("verdict") not in ("Ok", "skip") and p.get("content")]
    ok = [p["part"] for p in parts if p.get("verdict") == "Ok"]
    if ok:
        out.append("The reviewer accepted " + " and ".join(WHAT[p] for p in ok) + ".")
    return "\n\n".join(out)


if S.prev_diff:
    NOTE = ("src/ here is not the original: an earlier attempt to fix this observation already changed it (the "
            "original src/ is in tests/orig_src/). That attempt does not work correctly: the reviewer did not accept "
            "it. The reviewer's answer on src/ as it is now:\n\n" + last_verdict(S.prev_log))
    _first = cli.IN.first_user
    cli.IN.first_user = lambda *a, **k: _first(*a, **k) + "\n\n" + NOTE
    _build = WK.build_work

    def build_work(bench, tag):
        root = _build(bench, tag)
        diff = open(S.prev_diff).read()
        if diff.strip():
            subprocess.run(["patch", "-p1", "-s"], input=diff, text=True, cwd=root, check=True)
        return root
    WK.build_work = build_work

sys.argv = ["nrhsi.editor"] + rest
cli.main()
