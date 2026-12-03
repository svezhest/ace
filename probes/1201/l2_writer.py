"""L2 (01.12): писатель как l1b (без мягких лимитов, полный мир) + свежий контекст после каждого Failed.
После check с вердиктом не Ok история сбрасывается: системный промпт + первое сообщение (наблюдение) + абзац
«где ты сейчас»: текущий diff src/ и ответ оценщика. Рассуждения, чтения и прошлые правки в истории не остаются.
Запуск из nrhsi-writer: cd W; python3 THIS <args cli>. Круги — без потолка, кроме предохранителя оценщика RV.ROUNDS = 30."""
import os, sys
sys.path.insert(0, os.getcwd())
from nrhsi.editor import cfg as C, session as SE, cli, gate as GA, phase as PH, work as WK   # noqa: E402
from nrhsi.editor.cfg import F   # noqa: E402

C.HARD_AT = 10 ** 9
C.BASH_LIMIT = 10 ** 6
C.STEP_BUDGET = 10 ** 6
SE._hard_at = lambda: 10 ** 9

FRESH = ("You already worked on this observation in an earlier part of this session; its history is not shown "
         "here. The changes you made to src/ there are applied in your working copy now (the original src/ is in "
         "tests/orig_src/). This is your change so far, as diff -ruN of the original src/ (a/) and the current "
         "src/ (b/):\n\n{diff}\n\nYou called check, and the reviewer did not accept the change yet. Its answer:\n\n"
         "{verdict}")

_finish = GA.finish


def finish(run):
    text, ok = _finish(run)
    if not ok and text != "Finished.":
        run.fresh = text                     # вердикт не Ok: сброс истории в конце этого хода
    return text, ok


_after = PH.after_turn


def after_turn(run, finished):
    end = _after(run, finished)
    if end is None and getattr(run, "fresh", None):
        verdict, run.fresh = run.fresh, None
        if not hasattr(run, "first0"):
            run.first0 = run.messages[1]["content"]
        msg = run.first0 + "\n\n" + FRESH.format(diff=WK.diff_src(C.BENCH, run.root).rstrip(), verdict=verdict)
        run.messages = [run.messages[0], {"role": "user", "content": msg}]
        run.seen.clear()
        run.last_prompt, run.pending = 0, F.est_tokens(run.messages[0]["content"]) + F.est_tokens(msg) + 20
        run.st["fresh"] = run.st.get("fresh", 0) + 1
        run.w({"type": "fresh", "n": run.st["fresh"], "user": msg})
    return end


GA.finish = finish
PH.after_turn = after_turn
sys.argv = ["nrhsi.editor"] + sys.argv[1:]
cli.main()
