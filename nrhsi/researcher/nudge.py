"""Дневник report (31.10): подталкивание записывать находки по ходу, а не в финале. Ступени, от мягкой к жёсткой:
- REMIND_EVERY = n — приписка к выводу каждые n вызовов без report;
- BOUNCE_AFTER = k — после k вызовов без report bash не исполняется, пока не будет report;
- DRAFT_AT = [b, ...] — предотчёт: на b-м bash команды не исполняются, пока не будет report.
Отказ тратит вызов bash (иначе петля без конца, как у SAY_FIRST); BOUNCE_CHARGE = "repeat" — только повторный отказ подряд."""
from . import cfg as C


def note(run):
    """Приписка к выводу (REMIND_EVERY) или ''."""
    st = run.st
    if not (C.REMIND_EVERY and run.since_report and run.since_report % C.REMIND_EVERY == 0):
        return ""
    st["reminders"] += 1
    left = C.STEP_BUDGET - st["tool_calls"]
    bl = (f"{C.BASH_LIMIT - st['bash_calls']} of {C.BASH_LIMIT} bash calls" if C.BASH_LIMIT
          else f"{left} of {C.STEP_BUDGET} calls")
    return (f"\n\n[note: {run.since_report} calls since your last report; {bl} left. Record with report "
            "what these outputs have shown about why runs fail, or a sharper version of an earlier "
            "finding, together with your next command.]")


def gate(run, name_, res):
    """Перед bash/runs: текст отказа или None (команда исполняется)."""
    if run.final_left or name_ not in ("bash", "runs"):
        return None
    st = run.st
    for b in C.DRAFT_AT or ():
        if st["bash_calls"] >= b and b not in run.drafts:
            run.drafts[b] = len(run.reports)
    due = [b for b, n in run.drafts.items() if n == len(run.reports)]
    if due:
        kind, msg = "draft", (f"Not run: {st['bash_calls']} of {C.BASH_LIMIT} bash calls are used. Before going on, "
                              "record with report each finding you have so far (partial ones count; later reports "
                              "can sharpen them), then run the command again.")
    elif C.BOUNCE_AFTER and run.since_report >= C.BOUNCE_AFTER:
        kind, msg = "bounce", None
    else:
        run.nudge_prev = False
        return None
    st["nudge_rejected"] = st.get("nudge_rejected", 0) + 1
    charged = C.BOUNCE_CHARGE == "all" or (C.BOUNCE_CHARGE == "repeat" and run.nudge_prev)   # "repeat": первый бесплатен; "none" — ни один
    if charged:
        st["bash_calls"] += 1
    if kind == "bounce":
        # 29.11 (BR1, BR1b): правило + состояние + действие в самом ответе инструмента. Прежнее «Not run: N calls since
        # your last report…» на сериях 9B читал как rate limit (3 из 24) и снова слал bash (13 из 24); это — 0 и 3.
        msg = (f"Not run: {run.since_report} calls since your last report." if C.BOUNCE_TEXT == "terse" else
               f"Error: not run. bash is paused after {run.since_report} tool calls in a row without a report call. "
               "Call report with what the outputs so far show about why the run failed (a partial finding counts), "
               "then send this command again: it will run. " +
               (f"This call still counts toward the {C.BASH_LIMIT} bash calls ({st['bash_calls']} used)."
                if charged and C.BASH_LIMIT else "This call does not count toward the bash calls."))
    run.nudge_prev = True
    res["nudge_rejected"] = kind
    return msg
