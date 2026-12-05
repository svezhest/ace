"""EV2: вход оценщика правки — промпт и сообщение по одному состоянию src из ev_states.py.

  python3 probes/1112/ev_input.py STATES.jsonl STATE_ID [--view runs/full_1112/app_r1 --bench app --obs IN.txt]

Сообщение: наблюдение; итоговый diff против исходного src; если правок в сессии было больше одной — ряд diff, каждая
против предыдущей версии; перепрогон всех прогонов полного вида (тот же отчёт, что видит писатель от tests/rerun.py,
ядро editor/rerun.py); по каждому прогону, который идёт иначе, — шаги перед местом расхождения (tests/runs.py steps).
Ответа проверки на промежуточные версии нет (автор: только на итоговое состояние); слов писателя нет."""
import argparse
import difflib
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ev_states as ES  # noqa: E402

SYSTEM = """You review an edit to the harness of an AI agent. The harness is the code and the prompts in src/ that run the agent (a language model) on tasks; the agent's runs on tasks are recorded in logs/. A colleague studied the failed runs and wrote an observation: what went wrong in a run and what in the harness should change. Another colleague then edited src/ to do that.

Your goal is to say whether the edit is right: whether, in the recorded runs, it changes what the harness does at the problem the observation describes, and leaves the harness as it was at the steps that were fine.

You get the observation; the edit as a diff against the original src/ (if the colleague edited several times, also each version as a diff against the one before it); and a replay of all recorded runs with the edited src/. The replay sends the model's recorded replies through the edited harness and stops each run at the first place where the harness does something different from the log; what the model would have done after that is not known. For each run that goes differently, you also get the steps of the log just before that place.

Answer in three lines:
Where: run N, model call K: the place in the replay that decides your verdict.
What happens there: one sentence: what the step in the log was, and what the edited harness does at it.
Verdict: Ok or Failed"""

_INTRO = SYSTEM.split("\n\nYour goal")[0]
_GIVEN = SYSTEM.split("\n\nYou get ")[1].split("\n\nAnswer in")[0]
_GOAL_V1 = "Your goal is to say whether the edit is right: whether, in the recorded runs, it changes what the harness does at the problem the observation describes, and leaves the harness as it was at the steps that were fine."
# EV6b (идея 2 сабагента 13.11): цель — двойное условие; «место, решающее вердикт» следует из него
_GOAL_AND = ("Your goal is to say whether the edit is right. It is right when, in the recorded runs, it changes what "
             "the harness does at the problem the observation describes, and every step where the edited harness acts "
             "differently from the log is part of that problem. A step that was fine in the log and is now handled "
             "differently makes the edit wrong.")
# EV6a (идея 1 сабагента и моя): по строке на каждый задетый прогон до вердикта — перебор, который рассуждение T
# делает молча, переносится в ответ NT
_FORM_RUNS = """Answer in this form. First, one line for each run that goes differently, in the order of the replay:
Run N, model call K: what the step in the log was, and whether it is part of the problem the observation describes or a step that was fine.
Then:
Where: run N, model call K: the place in the replay that decides your verdict.
Verdict: Ok or Failed"""
# описание входа по блокам (run_blocks): шаги лога до места и после него — после уже с прежним харнессом
_GIVEN_BLOCKS = _GIVEN.replace(
    "what the model would have done after that is not known. For each run that goes differently, you also get the "
    "steps of the log just before that place.",
    "what the model would have done after that with the edited harness is not known. For each run that goes "
    "differently, you also get the steps of the log just before that place and just after it (after it, the log "
    "shows what the model did with the original harness).")
assert _GIVEN_BLOCKS != _GIVEN
PROMPTS = {
    "v1": SYSTEM,
    "runs": f"{_INTRO}\n\n{_GOAL_V1}\n\nYou get {_GIVEN_BLOCKS}\n\n{_FORM_RUNS}",
    "runs_and": f"{_INTRO}\n\n{_GOAL_AND}\n\nYou get {_GIVEN_BLOCKS}\n\n{_FORM_RUNS}",
}
# EV10 (автор 13.11): во входе нет ряда версий правки — из описания входа убрана и его строка
_VERS = " (if the colleague edited several times, also each version as a diff against the one before it)"
assert _VERS in _GIVEN_BLOCKS
# EV12 (автор 13.11): шаги зовутся Step, без таблицы прогонов; форма ответа — «step K»
_FORM_RUNS_STEP = _FORM_RUNS.replace("Run N, model call K:", "Run N, step K:").replace("Where: run N, model call K:", "Where: run N, step K:")
assert _FORM_RUNS_STEP.count("step K") == 2
# 05.12 (автор): «дифф ожидать и в failed и в ok, и только в тех что в тикете» — цель по прогонам наблюдения, не по исходу
_GOAL_V2 = ("Your goal is to say whether the edit is right: whether, in the recorded runs, it changes what the harness "
            "does at the problem the observation describes, in the runs the observation names, and leaves every other "
            "run exactly as in the log.")
# 05.12 (автор): «тикет и оценщик и писатель должны оперировать в одном поле событий/шагов; для этого унифицированный
# ран» — место называется номером события, события печатает программа runs (как у писателя и в тикете)
_STEPS_GIVEN = ("you also get the steps of the log just before that place and just after it (after it, the log shows "
                "what the model did with the original harness).")
assert _STEPS_GIVEN in _GIVEN_BLOCKS
_GIVEN_EVENTS = _GIVEN_BLOCKS.replace(_VERS, "").replace(_STEPS_GIVEN, (
    "you also get the events of the log just before that place and just after it (after it, the log shows what the "
    "model did with the original harness). The events are printed by the program runs, which the colleagues also "
    "use: every line of a run's log is an event, numbered in the order of time. The kind of an event says who produced "
    "it: prompt — event 1: everything the model was given before its first reply, printed in parts under the number "
    "1; model — a reply of the model; env — "
    "the environment's answer, as the model received it; harness — a message the harness added; bridge — a record "
    "of a call between the harness and the environment, which the model does not see."))
_FORM_RUNS_EVENT = """Answer in this form. First, one line for each run that goes differently, in the order of the replay:
Run N, event K: what happened at this place in the log, and whether it is part of the problem the observation describes or a place that was fine.
Then:
Where: run N, event K: the place in the replay that decides your verdict.
Verdict: Ok or Failed"""
# 05.12 (пробел из разбора тестов агента): прежнее вступление говорит, что наблюдение называет «what in the harness should
# change», а писатель правил, «to do that». В тикете фильтратора починки нет — только что видно в логе и где.
_OLD_OBS = ("A colleague studied the failed runs and wrote an observation: what went wrong in a run and what in the harness "
            "should change. Another colleague then edited src/ to do that.")
assert _INTRO.count(_OLD_OBS) == 1
_INTRO_V2 = _INTRO.replace(_OLD_OBS, "A colleague studied the runs and wrote an observation: a problem that shows in the "
                           "recorded runs, with the runs and events where it shows. Another colleague then edited src/ "
                           "to fix it.")
PROMPTS["runs_v2"] = f"{_INTRO_V2}\n\n{_GOAL_V2}\n\nYou get {_GIVEN_EVENTS}\n\n{_FORM_RUNS_EVENT}"
# 05.12 (автор: «и то и то получилось со ступенями»): оценщик 9B — со ступенями EV42. Обе переписаны под события
# (в EV42 они были в словах «step»; с входом в событиях не мерены):
# EV39 — как читать события вокруг ответа модели; EV41 — сначала правило из наблюдения, потом сверка прогонов.
_LAYOUT_EVENTS = (" The events of a run go in the order of the log: a reply of the model (model) is followed by the "
                  "call it led to (bridge) and by what came back to the model (env, harness); so what the model had "
                  "in front of it when it wrote a reply is the events before that reply, and the events after it, up "
                  "to the next reply of the model, are the answer to it.")
_RULE_FIRST = ("First write, in one sentence, what the observation says makes a place in a run part of the problem. "
               "Then check each run against it, using what the input shows. Then a")
assert _FORM_RUNS_EVENT.startswith("Answer in this form.")
PROMPTS["runs_v2_steps"] = (f"{_INTRO_V2}\n\n{_GOAL_V2}\n\nYou get {_GIVEN_EVENTS}{_LAYOUT_EVENTS}\n\n"
                            f"{_RULE_FIRST}{_FORM_RUNS_EVENT[1:]}")
PROMPTS["runs_w"] = f"{_INTRO}\n\n{_GOAL_V1}\n\nYou get {_GIVEN_BLOCKS.replace(_VERS, '')}\n\n{_FORM_RUNS}"
# EV13 (автор 13.11): правку промпта смотрит отдельный оценщик — задача, промпт до и после; цель вместо запретов,
# без условия конкретной задачи
PROMPTS["prompt_edit"] = """You review an edit to the prompt of an AI agent (a language model) that works on tasks. A colleague studied the agent's failed runs and wrote an observation: what went wrong and what should change. Another colleague then edited the prompt to do that.

Your goal is to say whether the edited prompt is a good instruction for the agent on any task it may get:
- each new or changed instruction tells the agent what to do; where it says what not to do, it also says what to do instead;
- the prompt stays general: it carries no details of the particular task from the observation (its names, values or the exact condition of that task).

You get the observation, and what the model gets before its first step in one recorded run, before and after the edit: each message with its role. Both contain the task of that run, which the harness puts into the prompt for every task.

Answer in this form. First, one line for each new or changed passage of the prompt: what it tells the agent, and whether it meets both points.
Then:
Verdict: Ok or Failed"""
assert _GOAL_V1 in SYSTEM
# 05.12 (автор: «на промпт думаю взять ев19б»): форма EV19b — сначала выписать детали задачи из наблюдения
_FORM_PROMPT = "Answer in this form. First, one line for each new or changed passage"
assert PROMPTS["prompt_edit"].count(_FORM_PROMPT) == 1
PROMPTS["prompt_edit_details"] = PROMPTS["prompt_edit"].replace(
    _FORM_PROMPT, "Answer in this form. First, the details of the particular task from the observation: its names, "
    "values and condition, one line each. Then one line for each new or changed passage")


def steps_text(work, run, call, before=6):
    a = max(1, call - before)
    b = max(a, call - 1)
    p = subprocess.run([sys.executable, "tests/runs.py", "steps", str(run), f"{a}-{b}"], cwd=work, capture_output=True,
                       text=True, timeout=60)
    lines = [l[:220] + ("…" if len(l) > 220 else "") for l in p.stdout.rstrip().splitlines()]
    return "\n".join(lines)


def _runs_mod(work):
    import importlib.util
    spec = importlib.util.spec_from_file_location("writer_runs", os.path.join(work, "tests", "runs.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _cap(lines, n, w):
    lines = [l.rstrip()[:w] + ("…" if len(l.rstrip()) > w else "") for l in lines]
    return lines[:n] + ([f"… (+{len(lines) - n} more lines)"] if len(lines) > n else [])


def steps_full(work, run, call, before=6):
    """Шаги K-before..K-1 с кодом целиком (runs.py steps показывает только первую строку кода — разные шаги выглядят
    одинаковыми, EV3 c6957a) и первыми строками ответа среды."""
    a, b = max(1, call - before), call - 1
    return (f"Run {run}: what the model sees at model call {call} differs from the log, so the edited harness acts "
            f"differently right after model call {call - 1} (the last step below). Steps {a}-{b} of the log:\n"
            + render_steps(work, run, a, b))


def _step_code(R, m):
    """Код шага: аргументы вызова инструмента или блоки ``` из текста ответа модели."""
    code = []
    for tc in m.get("tool_calls") or []:
        f = tc.get("function") or {}
        arg = f.get("arguments")
        try:
            arg = json.loads(arg) if isinstance(arg, str) else arg
        except ValueError:
            pass
        if isinstance(arg, dict) and len(arg) == 1 and isinstance(list(arg.values())[0], str):
            arg = list(arg.values())[0]
        code += (arg if isinstance(arg, str) else json.dumps(arg, ensure_ascii=False)).splitlines()
    if not code:
        t = R._text(m)
        blocks = re.findall(r"```[^\n]*\n(.*?)(?:```|$)", t, re.S)
        code = "\n".join(blocks).splitlines() if blocks else ["text: " + t.strip()]
    return [l for l in code if l.strip()]


def earlier_same(work, run, k):
    """EV8: на каких вызовах раньше в этом прогоне модель прислала тот же код, что на вызове k. Окно блока — 6 шагов;
    в run 9 (t1) прежние такие же шаги (9, 11, 12) вне окна, и шаг 19 выглядит первым — ложные «Failed» T и NT."""
    R = _runs_mod(work)
    objs = [R._obj(x) for x in open(os.path.join(work, "logs", f"run_{run}.jsonl"))]
    calls = [i for i, o in enumerate(objs) if R._is_model(o)]
    if not 1 <= k <= len(calls):
        return None, []
    codes = [_step_code(R, R._msg(objs[i])) for i in calls[:k]]
    kind = "action" if R._msg(objs[calls[k - 1]]).get("tool_calls") else "code"
    return kind, [j + 1 for j in range(k - 1) if codes[j] == codes[k - 1]]


def render_brief(work, run, a, b):
    """EV9: шаги a..b по строке — код шага в одну строку (строки через « ; ») и первая строка ответа. Окно в 6 шагов
    прячет начало прогона (run 9 t1: прогон начат заново после отказа прежнего харнесса на вызове 12); весь прогон
    до окна — без отбора, какие шаги показать (EV8: отбор «тот же код раньше» — наводка на цикл)."""
    R = _runs_mod(work)
    objs = [R._obj(x) for x in open(os.path.join(work, "logs", f"run_{run}.jsonl"))]
    calls = [i for i, o in enumerate(objs) if R._is_model(o)]
    a, b = max(1, a), min(b, len(calls))
    out = []
    for k in range(a, b + 1):
        i = calls[k - 1]
        code = " ; ".join(l.strip() for l in _step_code(R, R._msg(objs[i])))
        nxt = calls[k] if k < len(calls) else len(objs)
        env = next((objs[x] for x in range(i + 1, nxt) if objs[x] and objs[x].get("event") in ("env", "harness")
                    and isinstance(objs[x].get("message"), dict)), None)
        resp = [l.strip() for l in R._text(R._msg(env)).splitlines() if l.strip() and not l.strip().startswith("```")
                and l.strip() != "Output:" and re.search(r"\w", l)] if env else []
        who = "the harness did not run it and said" if env and env.get("event") == "harness" else "got"
        out.append(f"model call {k}: {_cap([code], 1, 160)[0]} → {who}: {_cap(resp[:1] or ['(nothing)'], 1, 100)[0]}")
    return "\n".join(out)


def render_steps(work, run, a, b, lab="model call"):
    R = _runs_mod(work)
    objs = [R._obj(x) for x in open(os.path.join(work, "logs", f"run_{run}.jsonl"))]
    calls = [i for i, o in enumerate(objs) if R._is_model(o)]
    a, b = max(1, a), min(b, len(calls))
    out = []
    for k in range(a, b + 1):
        i = calls[k - 1]
        m = R._msg(objs[i])
        code = _step_code(R, m)
        nxt = calls[k] if k < len(calls) else len(objs)
        # EV5b: первое сообщение модели после шага — от среды (env) или от харнесса (harness: прежняя защита не
        # исполнила код). В EV5 бралась только среда, и блок прежней защиты выглядел как «(no env message)».
        env = next((objs[x] for x in range(i + 1, nxt) if objs[x] and objs[x].get("event") in ("env", "harness")
                    and isinstance(objs[x].get("message"), dict)), None)
        resp = ([l for l in R._text(R._msg(env)).splitlines() if l.strip() and not l.strip().startswith("```")]
                if env else ["(no message)"])
        out.append(f"{lab} {k}, the model's {'action' if m.get('tool_calls') else 'code'}:")
        out += ["    " + l for l in _cap(code, 30, 200)]
        out.append("  the harness did not run it and said:" if env and env.get("event") == "harness" else "  the model got:")
        out += ["    " + l for l in _cap(resp, 4, 200)]
    return "\n".join(out)


EVENTS = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import rerun as R
new = R.worker(sys.argv[2], sys.argv[3], sys.argv[4], past_prompt=sys.argv[5] == "1")
res = R.results(sys.argv[4])
div = {}
for r, t in new.items():
    d = t["div"]
    if d is None:
        div[r] = None
        continue
    text = R.event_text(d, None) if R.event_of(d) else R.report_diff(new, None, res, [r], detail=True)
    div[r] = {"call": d.get("call"), "kind": d.get("kind"), "text": text}
print(json.dumps({"ok": {r: bool(res.get(r, {}).get("ok")) for r in new}, "div": div,
                  "prompt": [r for r, t in new.items() if t.get("prompt")]}))
"""

# 13.11: то, что модель получает до шага 1, в одном прогоне — до правки и после (перепрогон с past_prompt)
PROMPT0 = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import rerun as R
t = R.worker(sys.argv[2], sys.argv[3], sys.argv[4], runs=[sys.argv[5]], past_prompt=True)[sys.argv[5]]
print(json.dumps(t.get("prompt")))
"""


def events(bench, src, logs, past_prompt=False):
    """Перепрогон всех прогонов: исход в логе, место расхождения; past_prompt — сравнивать то, что идёт после промпта
    (сообщений до шага 1), и перечислить прогоны, где промпт стал другим."""
    p = subprocess.run([sys.executable, "-c", EVENTS, os.path.join(ROOT, "editor"), bench, src, logs, "1" if past_prompt else "0"],
                       capture_output=True, text=True, timeout=900)
    return json.loads(p.stdout.strip().splitlines()[-1])


def run_blocks(bench, src, logs, work, before=6, after=3, earlier=False, brief=False, win=None, state="", sparse=None, j=None):
    """EV5: свой блок на каждый задетый прогон вместо отчёта rerun.py. Отчёт склеивает прогоны с похожим действием
    харнесса («The same as run 14») — у склеенного прогона нет ни своего кода, ни сообщения (ревью сабагента 13.11);
    вызов «model call K» в строке отчёта показывает код ответа K−1; деление на passed / failed читается как
    «безопасно». Здесь: предложение rerun.event_text по этому прогону (без склейки), шаги лога до места и после."""
    j = j or events(bench, src, logs)
    runs = sorted(j["div"], key=int)
    moved = [r for r in runs if j["div"][r]]
    same = [r for r in runs if not j["div"][r]]
    head = (f"{len(runs)} runs replayed with the edited src/. {len(moved)} go differently from the log: runs "
            f"{', '.join(moved) or 'none'}. The other {len(same)} go exactly as in the log. Each run is replayed up to "
            "the first place where the edited harness does something different from the log; from there on, what the "
            "model would do with the edited harness is not known. What the model did there with the original harness "
            "is in the log; for each run that goes differently, the steps of the log before and after that place are "
            "below.")
    out = [head]
    for r in moved:
        d = j["div"][r]
        k = d["call"]
        if win:
            # EV10 (автор 13.11): окно до места K−b−rand(n), rand(n) ∈ 0..n−1 — начала окон 6; 7..9; 10..14; 15..24 не пересекаются, у каждого прогона своё (зерно — правка и прогон);
            # заголовок без «in the log the task was solved / failed» (неясная строка; исход есть в таблице прогонов)
            import random
            before = win[0] + (random.Random(f"{state}:{r}").randrange(win[1]) if win[1] else 0)
            blk = [f"### Run {r}"]
        else:
            blk = [f"### Run {r} (in the log the task {'was solved' if j['ok'][r] else 'failed'})"]
        if d["kind"] == "model" and k and k > 1:
            blk.append(f"The edited harness acts differently right after model call {k - 1}. {d['text']}")
            if brief and k - before > 1:
                blk.append(f"The log from the start of the run, model calls 1-{k - before - 1}, one line per call "
                           "(the code on one line, and the first line of what came back):")
                blk.append(render_brief(work, r, 1, k - before - 1))
            if sparse:
                # EV11 (автор 13.11): к окну K−6…K+2 — по одному шагу из интервалов K−b−rand(n), b,n = 15,10; 10,5; 7,3
                # (начала K−24…K−15, K−14…K−10, K−9…K−7: растут и не пересекаются), каждый случайно, своё зерно
                import random
                picks = sorted({k - b - random.Random(f"{state}:{r}:{b}").randrange(n) for b, n in sparse})
                picks = [p for p in picks if 1 <= p < k - before]
                if picks:
                    blk.append(f"A few earlier steps of the log, picked at random, one at a time: model calls "
                               f"{', '.join(map(str, picks))}:")
                    blk.append("\n".join(render_steps(work, r, p, p) for p in picks))
            blk.append(f"The log before it, model calls {max(1, k - before)}-{k - 1} (the last one is the step the "
                       "edited harness handles differently):")
            blk.append(render_steps(work, r, k - before, k - 1))
            if earlier:
                kind, same_k = earlier_same(work, r, k - 1)
                blk.append(f"Earlier in this run, the model sent the same {kind} as at model call {k - 1} at model calls "
                           f"{', '.join(map(str, same_k))}." if same_k else
                           f"Earlier in this run, the model never sent the same {kind} as at model call {k - 1}.")
            aft = render_steps(work, r, k, k + after - 1)
            if aft:
                blk.append(f"The log after it, with the original harness, model calls {k}-{k + after - 1}:")
                blk.append(aft)
            else:
                blk.append("The log has no model calls after it.")
        else:
            blk.append(d["text"])
        out.append("\n".join(blk))
    return "\n\n".join(out)


# 22.11 (EV43, вход v3): последние FULL_LAST шагов перед местом расхождения — сообщения харнесса и среды без обрезки
# до 6 строк (до FULL_LINES строк): то, что модель видела, когда делала шаг, и ответ на него. 0 — как в v2.
FULL_LAST, FULL_LINES = 0, 80


def render_raw(work, run, a, b, full_from=None):
    """EV12 (автор 13.11: «правильнее вообще не толковать ответ и показывать его как есть»): шаг k — ответ модели как
    есть (текст и вызовы инструментов), затем каждое сообщение, пришедшее модели до следующего вызова, с источником из
    лога (env → Env, harness → Harness). Обрезка: ответ — 30 строк, сообщение — 6 строк, строка — 200 знаков."""
    R = _runs_mod(work)
    objs = [R._obj(x) for x in open(os.path.join(work, "logs", f"run_{run}.jsonl"))]
    calls = [i for i, o in enumerate(objs) if R._is_model(o)]
    a, b = max(1, a), min(b, len(calls))
    out = []
    for k in range(a, b + 1):
        i = calls[k - 1]
        m = R._msg(objs[i])
        lines = R._text(m).strip("\n").splitlines()
        for tc in m.get("tool_calls") or []:
            f = tc.get("function") or {}
            args = f.get("arguments")
            lines.append(f"tool call {f.get('name')}: " + (args if isinstance(args, str) else json.dumps(args, ensure_ascii=False)))
        out.append(f"Step {k}")
        out.append("  Model:")
        out += ["    " + l for l in _cap(lines or ["(empty)"], 30, 200)]
        nxt = calls[k] if k < len(calls) else len(objs)
        got = [o for o in objs[i + 1:nxt] if o and isinstance(o.get("message"), dict)]
        for o in got:
            out.append(f"  {o.get('event', '?').capitalize()}:")
            cap = FULL_LINES if full_from is not None and k >= full_from else 6
            out += ["    " + l for l in _cap(R._text(R._msg(o)).strip("\n").splitlines() or ["(empty)"], cap, 200)]
        if not got:
            out.append("  (the run ended here)" if k == len(calls) else "  (no message before the next step)")
    return "\n".join(out)


RUNS_BIN = os.path.join(ROOT, "nrhsi", "bin", "runs")


def _runs_bin():
    """Программа runs (события) как модуль: та же нумерация и тот же вид события, что у писателя и фильтратора."""
    import importlib.machinery, importlib.util
    ld = importlib.machinery.SourceFileLoader("runs_events", RUNS_BIN)
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("runs_events", ld))
    ld.exec_module(m)
    return m


def _model_events(work, run):
    """-> (номера событий-ответов модели по порядку, всего событий в прогоне)."""
    evs, total, _ = _runs_bin().events(os.path.join(work, "logs"), run)
    return [e[0] for e in evs if e[1] == "model"], total


def render_events(work, run, a, b):
    """События a..b прогона — ровно как их печатает `runs N --from a --to b --format medium`."""
    if a > b:
        return ""
    R = _runs_bin()
    evs, total, _ = R.events(os.path.join(work, "logs"), run)
    evs = R.select(evs, total, {"--from": str(a), "--to": str(b)})
    return "\n".join(l for e in evs for l in R.fmt(run, e, "medium", False)).rstrip("\n")


def _chars(work, run):
    """Знаков в сообщениях прогона: всего и до каждого вызова модели (список, индекс k−1 — до вызова k)."""
    R = _runs_mod(work)
    objs = [R._obj(x) for x in open(os.path.join(work, "logs", f"run_{run}.jsonl"))]
    tot, before = 0, []
    for o in objs:
        ms = o.get("messages") if o and isinstance(o.get("messages"), list) else [o["message"]] if o and isinstance(o.get("message"), dict) else []
        if ms and R._is_model(o):
            before.append(tot)
        for m in ms:                                 # событие 1 (промпт) — все его сообщения
            tot += len(R._text(m)) + sum(len(json.dumps(tc, ensure_ascii=False)) for tc in m.get("tool_calls") or [])
    return tot, before


def _no_outcome(text):
    """05.12 (автор: «previously ok -- сейчас misleading, убрать»; тест e01): текст расхождения от rerun.report_diff
    начинается с «run N (failed): » — исход прогона во вход оценщика не идёт, номер прогона уже в заголовке блока."""
    return re.sub(r"^run \d+ \([a-z]+\): ", "", text)


def run_blocks_v2(bench, src, logs, work, state, sparse=None, before=6, after=3, j=None, named=None):
    """EV12 (автор 13.11): без таблицы прогонов; заголовок прогона — длина и место расхождения в знаках и шагах
    (исход «previously OK / NOT OK» убран 05.12: автор — «сейчас misleading»; с 05.12 место — номер события, события
    печатает программа runs в режиме medium — одно поле с писателем и тикетом); named — прогоны тикета: заголовок
    помечает прогон «named in the observation» / «not named in the observation», сводка называет те и другие;
    «Context:» — шаги до места; «<-- Divergence point»; «Diff:» — что харнесс делал в логе и что делает теперь;
    шаги лога после места с оговоркой, что теперь они могут быть другими."""
    j = j or events(bench, src, logs)
    runs = sorted(j["div"], key=int)
    moved = [r for r in runs if j["div"][r]]
    out = [f"{len(runs)} runs replayed with the edited src/. {len(moved)} go differently from the log: runs "
           f"{', '.join(moved) or 'none'}. The other {len(runs) - len(moved)} go exactly as in the log. Each run is "
           "replayed up to the first place where the edited harness does something different from the log."]
    lab = lambda r: ""
    if named is not None:
        nm = {str(x) for x in named}
        lab = lambda r: " (named in the observation)" if r in nm else " (not named in the observation)"
        ins, outs = [r for r in moved if r in nm], [r for r in moved if r not in nm]
        same_ = sorted(nm - set(moved), key=int)
        if moved:
            out[0] += (f" Of the runs that go differently, the observation names runs {', '.join(ins)}; it does not "
                       f"name runs {', '.join(outs)}." if ins and outs else
                       " The observation names all of the runs that go differently." if ins else
                       " The observation names none of the runs that go differently.")
        if same_:
            out[0] += f" Runs {', '.join(same_)}, which the observation names, go exactly as in the log."
    # EV13: прогоны, расходящиеся до шага 1 (правка промпта), — одним разделом, если текст расхождения у всех один
    # (без «run N (…):»); иначе — по блоку, как раньше. 20–30 одинаковых блоков нового не дают.
    lst = lambda d: (d["call"] - 1) if d["kind"] == "model" else (d["call"] or 0)
    first = [r for r in moved if lst(j["div"][r]) < 1]
    same = {_no_outcome(j["div"][r]["text"]) for r in first}
    if len(first) > 1 and len(same) == 1:
        out.append(f"### Runs {', '.join(first)}: they diverge before the model's first reply, all in the same way.\n"
                   + (f"Named in the observation: runs {', '.join(r for r in first if r in nm) or 'none'}. Not named "
                      f"in the observation: runs {', '.join(r for r in first if r not in nm) or 'none'}.\n"
                      if named is not None else "") + f"Diff: {same.pop()}")
        moved = [r for r in moved if r not in first]
    for r in moved:
        d = j["div"][r]
        k = d["call"]
        tot, bef = _chars(work, r)
        mods, total = _model_events(work, r)
        ev = lambda c: mods[c - 1] if c <= len(mods) else total + 1      # событие ответа модели № c (после конца — total + 1)
        # место — после шага last: для «what the model sees differs» call = K (расходится вход вызова K), для конца
        # эпизода, падения и задачи (end / crash / bridge) call = число сделанных вызовов
        last = (k - 1) if d["kind"] == "model" else (k or 0)
        k = last + 1
        if last < 1:
            out.append(f"### Run {r}{lab(r)}: {tot} chars, {total} events; now diverges before the model's first reply "
                       f"(event {ev(1)}).\nDiff: {_no_outcome(d['text'])}")
            continue
        at = bef[k - 1] if k - 1 < len(bef) else tot
        e_last = ev(k) - 1                                               # последнее событие до места
        e_from = ev(max(1, k - before))
        blk = [f"### Run {r}{lab(r)}: {tot} chars, {total} events; now diverges at {at} chars, after event {e_last}.",
               "Context:"]
        if sparse:
            import random
            picks = sorted({k - b - random.Random(f"{state}:{r}:{b}").randrange(n) for b, n in sparse})
            picks = [x for x in picks if 1 <= x < k - before]
            if picks:
                rng = [(ev(x), ev(x + 1) - 1) for x in picks]
                blk.append(f"(events {', '.join(f'{a}-{b}' if a != b else str(a) for a, b in rng)} are picked at random "
                           f"from earlier in the run; then events {e_from}-{e_last} in a row)")
                blk.append("\n\n".join(render_events(work, r, a, b) for a, b in rng) + "\n")
        blk.append(render_events(work, r, e_from, e_last))
        blk.append("<-- Divergence point")
        blk.append("Diff: " + _no_outcome(d["text"]))
        aft = render_events(work, r, e_last + 1, ev(k + after) - 1)
        if aft:
            blk.append("Note: the previous run continued with the following events. They might not be the same now.")
            blk.append(aft)
        else:
            blk.append("Note: the previous run ended here.")
        out.append("\n".join(blk))
    return "\n\n".join(out)


def shuffle_report(report, rnd):
    """Задетые прогоны в отчёте перепрогона — в случайном порядке внутри своего раздела (строки «- run N, model call»)."""
    lines, out, i = report.split("\n"), [], 0
    while i < len(lines):
        if re.match(r"- run \d+, ", lines[i]):
            j = i
            while j < len(lines) and re.match(r"- run \d+, ", lines[j]):
                j += 1
            blk = lines[i:j]
            rnd.shuffle(blk)
            out += blk
            i = j
        else:
            out.append(lines[i])
            i += 1
    return "\n".join(out)


def _write(files, tmp):
    for rel, text in files.items():
        p = os.path.join(tmp, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w").write(text)
    return os.path.join(tmp, "src")


def _messages(ms):
    """Сообщения как есть: роль и текст, вызов инструмента — как в шагах."""
    out = []
    for m in ms:
        body = (m.get("content") or "").rstrip()
        for tc in m.get("tool_calls") or []:
            body += ("\n" if body else "") + f"tool call {tc['function']['name']}: {tc['function']['arguments']}"
        out.append(f"[{m['role']}]\n{body}")
    return "\n\n".join(out)


def _tools(ts):
    """Инструменты первого запроса — по строке на инструмент, как их печатает runs; нет инструментов — пусто."""
    return "[tools]\n" + "\n".join(json.dumps(t, ensure_ascii=False) for t in ts) + "\n\n" if ts else ""


def build_prompt(row, view, bench, obs):
    """Оценщик промпта (автор 13.11): задача (наблюдение), промпт до и после. Промпт — всё, что модель получает до
    шага 1, чем бы правка его ни меняла (файл промпта или код харнесса); показан на прогоне наблюдения (первый
    run_N в нём). None — промпт не менялся."""
    src0 = ES.read_src(os.path.join(view, "src"))
    return build_prompt_from(ES.chain(os.path.join(ROOT, row["log"]), src0)[: row["n"]][-1][1], view, bench, obs)


def build_prompt_from(final, view, bench, obs, run=None):
    """build_prompt по готовым файлам правки (rel -> текст, как ES.read_src). run — прогон, на котором показать промпт:
    05.12 — первый прогон тикета (в тексте тикета нет «run_N», прежний поиск по тексту давал бы прогон 1)."""
    run = str(run) if run is not None else (re.findall(r"run_(\d+)", obs) or ["1"])[0]
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", PROMPT0, os.path.join(ROOT, "editor"), bench, _write(final, tmp),
                            os.path.join(view, "logs"), run], capture_output=True, text=True, timeout=900)
    if p.returncode or not p.stdout.strip():
        raise RuntimeError(f"оценщик промпта: перепрогон начала прогона {run} не дал вывода: {p.stderr[-600:]}")
    pr = json.loads(p.stdout.strip().splitlines()[-1])
    if not pr:
        return None
    return "\n\n".join([(obs.strip() if obs.lstrip().startswith("## ") else "## Observation\n" + obs.strip()),
                        f"## What the model gets before its first step in run {run}, before the edit\n" + _tools(pr.get("old_tools")) + _messages(pr["old_all"]),
                        f"## What the model gets before its first step in run {run}, after the edit\n" + _tools(pr.get("new_tools")) + _messages(pr["new_all"])])


def build(row, rows, view, bench, obs, work, full_steps=False, shuffle=None, blocks=False, earlier=False, brief=False, win=None, sparse=None, v2=False, logic_only=False):
    src0 = ES.read_src(os.path.join(view, "src"))
    files = ES.chain(os.path.join(ROOT, row["log"]), src0)[: row["n"]]
    return build_from(files, view, bench, obs, work, row["state"], full_steps, shuffle, blocks, earlier, brief, win, sparse,
                      v2, logic_only, row.get("div"))


def build_from(files, view, bench, obs, work, state, full_steps=False, shuffle=None, blocks=False, earlier=False, brief=False,
               win=None, sparse=None, v2=False, logic_only=False, div_row=None, named=None):
    """build по готовому ряду версий правки files = [(ход, {rel: текст})], последняя — итог; state — зерно случайных шагов."""
    src0 = ES.read_src(os.path.join(view, "src"))
    final = files[-1][1]
    j, note = None, ""
    if logic_only:
        # 13.11 (автор): промпт — всё, что модель получает до шага 1, его смотрит оценщик промпта; здесь перепрогон
        # сравнивает то, что идёт после промпта. Если после него ни один прогон не идёт иначе, а промпт изменился, —
        # правка целиком правка промпта, пропуск
        with tempfile.TemporaryDirectory() as tmp:
            j = events(bench, _write(final, tmp), os.path.join(view, "logs"), past_prompt=True)
        moved = [r for r in j["div"] if j["div"][r]]
        if j["prompt"] and not moved:
            # 14.11 (EV15 14 s2): пропуск, только если и сам код правки (файлы промпта — как в исходном src) меняет промпт
            # или кода нет; код, который не меняет ни промпт, ни прогоны, смотрит оценщик логики
            code_only = {r: t for r, t in final.items() if not r.endswith(".md")} | {r: t for r, t in src0.items() if r.endswith(".md")}
            if code_only == src0:
                return None
            with tempfile.TemporaryDirectory() as tmp:
                jc = events(bench, _write(code_only, tmp), os.path.join(view, "logs"), past_prompt=True)
            if jc["prompt"]:
                return None
        if j["prompt"]:
            note = (f"The edit also changes what the model gets before its first step (the prompt) in runs "
                    f"{', '.join(sorted(j['prompt'], key=int))}; that change is reviewed separately. The replay below "
                    "compares what comes after the prompt with the log.\n")
    parts = [(obs.strip() if obs.lstrip().startswith("## ") else "## Observation\n" + obs.strip()),
             "## The edit (diff against the original src/)\n```diff\n" + ES.udiff(src0, final).rstrip() + "\n```"]
    if len(files) > 1 and not win and not v2:
        prev, ds = src0, []
        for k, (_, f) in enumerate(files, 1):
            ds.append(f"Version {k}:\n```diff\n" + ES.udiff(prev, f).rstrip() + "\n```")
            prev = f
        parts.append(f"## The versions of the edit, in the order they were made ({len(files)}; each diff is against the "
                     "version before it, the last one is the edit above)\n" + "\n\n".join(ds))
    with tempfile.TemporaryDirectory() as tmp:
        for rel, text in final.items():
            p = os.path.join(tmp, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "w").write(text)
        if v2:
            parts.append("## Replay of all recorded runs with the edited src/\n"
                         + note + run_blocks_v2(bench, os.path.join(tmp, "src"), os.path.join(view, "logs"), work, state, sparse, j=j, named=named))
            return "\n\n".join(parts)
        if blocks:
            table = subprocess.run([sys.executable, "tests/runs.py"], cwd=work, capture_output=True, text=True).stdout.strip()
            parts.append("## The recorded runs\n" + table)
            parts.append("## Replay of all recorded runs with the edited src/\n"
                         + note + run_blocks(bench, os.path.join(tmp, "src"), os.path.join(view, "logs"), work, earlier=earlier, brief=brief, win=win, state=state, sparse=sparse, j=j))
            return "\n\n".join(parts)
        rep = subprocess.run([sys.executable, ES.CORE, "--bench", bench, "--src", os.path.join(tmp, "src"),
                              "--logs", os.path.join(view, "logs")], capture_output=True, text=True, timeout=900)
    report = (rep.stdout or rep.stderr).strip().replace("on your src/", "on the edited src/")
    rnd = None
    if shuffle is not None:
        import random
        rnd = random.Random(f"{shuffle}:{state}")
        report = shuffle_report(report, rnd)
    table = subprocess.run([sys.executable, "tests/runs.py"], cwd=work, capture_output=True, text=True).stdout.strip()
    parts.append("## The recorded runs\n" + table)
    parts.append("## Replay of all recorded runs with the edited src/\n" + report)
    sl = []
    div = sorted((div_row or {}).items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0)
    if rnd:
        rnd.shuffle(div)
    for r, d in div:
        if d and r.isdigit() and d.get("call"):
            if full_steps:
                sl.append(steps_full(work, r, d["call"]))
            else:
                sl.append(f"Run {r}, before model call {d['call']}:\n" + steps_text(work, r, d["call"]))
    if sl:
        parts.append("## The steps of the log before each place where a run goes differently\n" + "\n\n".join(sl))
    return "\n\n".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("states")
    ap.add_argument("state")
    ap.add_argument("--view", default=os.path.join(ROOT, "runs/full_1112/app_r1"))
    ap.add_argument("--bench", default="app")
    ap.add_argument("--obs", default=os.path.join(ROOT, "runs/typed_1111/in/t1.txt"))
    ap.add_argument("--work", required=True, help="копия писателя с полными логами вида (для tests/runs.py)")
    ap.add_argument("--full-steps", action="store_true", help="шаги с кодом целиком (иначе runs.py steps)")
    ap.add_argument("--shuffle", help="зерно: задетые прогоны в отчёте и в шагах в случайном порядке")
    ap.add_argument("--blocks", action="store_true", help="EV5: блок на каждый задетый прогон (run_blocks)")
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.states)]
    row = next(r for r in rows if r["state"].startswith(a.state))
    obs = open(a.obs).read()
    obs = re.sub(r"^Observation from a study of the agent's failed runs[^\n]*\n+", "", obs)
    print(build(row, rows, a.view, a.bench, obs, a.work, a.full_steps, a.shuffle, a.blocks))


if __name__ == "__main__":
    main()
