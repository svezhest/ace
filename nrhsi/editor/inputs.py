"""Вход сессии: наблюдения ревьювера (принятые report его сессии или готовый текст) и первое сообщение писателя."""
import glob
import json

from . import cfg as C

CHECK_OUT_CHARS = 2400   # символов вывода команды-проверки наблюдения
TASK = "\n\nChange src/ so that the agent fails fewer tasks."


def input_log(tag):
    ps = [p for p in glob.glob(f"{C.RLOGS}/*_{tag}.jsonl")]
    assert len(ps) == 1, (tag, ps)
    return ps[0]


def load_reports(tag):
    """Принятые report сессии исследователя как есть: kind, observation, evidence (то, что написала модель)."""
    recs = [json.loads(l) for l in open(input_log(tag))]
    end = [r for r in recs if r.get("type") == "end"][-1]
    out = []
    for r in end["reports"]:
        ev = r.get("evidence_raw")
        if not isinstance(ev, list):
            ev = r.get("evidence") or []
        out.append({"kind": r["kind"], "observation": r["observation"], "evidence": [str(x) for x in ev]})
        if r.get("check"):                   # 3.11, исследователь EVIDENCE_MODE=check: команда и её вывод
            out[-1].update(check=r["check"], check_out=r.get("check_out", ""))
    return out


def observations_text(reports):
    parts = ["Observations from a study of the agent's failed runs (references to logs/ point to the runs, which "
             "are not in this copy):"]
    for i, r in enumerate(reports, 1):
        ev = "\n".join(f"- {x}" for x in r["evidence"]) or "- (none)"
        part = f"## Observation {i} ({r['kind']})\n{r['observation']}\nEvidence:\n{ev}"
        if "check" in r:
            o = r["check_out"]
            part = (f"## Observation {i} ({r['kind']})\n{r['observation']}\nCheck: {r['check']}\nIt printed:\n"
                    + (o if len(o) <= CHECK_OUT_CHARS else o[:CHECK_OUT_CHARS] + f"\n[... {len(o)} characters in all]"))
        parts.append(part)
    return "\n\n".join(parts)


def _runs_phrase(rs):
    rs = [str(r) for r in rs]
    return f"run {rs[0]}" if len(rs) == 1 else "runs " + ", ".join(rs[:-1]) + f" and {rs[-1]}"


def ticket_runs(t):
    return [x["run"] for x in t["runs"]]


def ticket_text(t):
    """Тикет фильтратора {description, runs: [{run, steps, explanation}]} -> текст наблюдения. Этот же текст, без
    изменений, получают писатель (первое сообщение) и оценщик (автор 05.12: «у оценщика и писателя должен быть
    унифицированный вид»). Последняя строка — его же: «дифф ожидать и в failed и в ok, и только в тех что в тикете»;
    исход прогона не называется. Числа в steps — те, что печатает runs (номера событий)."""
    rs = sorted(ticket_runs(t))
    where = "\n".join(f"- run {x['run']}, events {', '.join(map(str, x['steps']))}: {x['explanation'].strip()}" for x in t["runs"])
    return (f"## Observation\n{t['description'].strip()}\n\nWhere it shows:\n{where}\n\n"
            f"The change is expected to make a difference in {_runs_phrase(rs)}, and only in "
            f"{'it' if len(rs) == 1 else 'them'}: every other run should go exactly as in the log.")


def first_user(reports=None, text_path=None):
    """Первое сообщение: наблюдение (тикет фильтратора — ticket_text; иначе report сессии ревьювера или готовый текст из файла, как есть) и задача."""
    obs = ticket_text(C.TICKET) if C.TICKET else open(text_path).read().rstrip() if text_path else observations_text(reports)
    return obs + TASK
