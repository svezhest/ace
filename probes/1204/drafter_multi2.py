"""DR2 (05.12): копия drafter_multi.py с ответом на повтор: submit с текстом уже записанной находки не записывается; на занятом событии ответ называет записанное там. Ниже — шапка DF1.
«берут по одной задаче… смесь "решающего" и обычного нашего драфтера. ему даже не надо указывать номер задачи, у него
ровно одна. пусть ищет несколько ошибок… на вход сразу ~medium лог, как у оценщика, пишет так: рассуждение, сабмит,
рассуждение, сабмит, ... finish. сабмит — описание поломки, шаг лога. код не нужен». Инструментов, кроме submit и finish,
нет (автор: «у драфтера инструментов нет… инструменты будут у фильтра»). Длинный прогон — в форме oneline (автор: «если
так много, то в онлайн давай ему, не думая»).
Вход — прогон, как его печатает программа runs (ветка probe/1204-DF-drafter-filter): номера — номера событий.
Запуск из ветки пробы: python3 THIS --view V --run N --tag T --home H --seed S --stand think9c7 [--dry]"""
import argparse, json, os, subprocess, sys, time
import difflib
sys.path.insert(0, os.getcwd())
from nrhsi.researcher import cfg as C, model as M, policy as PO   # noqa: E402

ap = argparse.ArgumentParser()
for k in ("--view", "--tag", "--home"):
    ap.add_argument(k, required=True)
ap.add_argument("--run", type=int, required=True)
ap.add_argument("--seed", type=int, default=1)
ap.add_argument("--stand", default="think9c7")
ap.add_argument("--dry", action="store_true")
a = ap.parse_args()
VIEW = os.path.realpath(a.view)

MAX_TURNS = 30           # предохранитель, модели не называется (мой выбор; автор числа не называл)
NO_CALL_MAX = 3          # ответов подряд без вызова — конец
REPEAT_RATIO = 0.9       # DR2: submit, текст которого совпадает с уже записанной находкой (difflib ratio), не записывается
REPEAT_MAX = 3           # DR2: отказов за повтор подряд — конец (предохранитель)
ROOM = 6000              # токенов запаса в окне на ходы после первого (ответы, вызовы, результаты)
MEDIUM_MAX = 40000       # оценка токенов (знаков / 3): прогон в форме medium длиннее — «много», идёт в oneline. Автор назвал
                         # «много» про прогон в 239 тыс. знаков (≈ 80 тыс.); обычные — до 60 тыс. знаков (≈ 20 тыс.). Число моё

FORM = {
    "medium": "Each event starts with a line `==> NUMBER KIND ROLE <==`, then its text. A long text is shortened: a "
              "line that is too long ends with `… (+N chars)`, and when there are many lines, the middle ones are "
              "replaced by `… (+N lines)`. The prompt is one event, number 1, printed in parts: each of its messages "
              "starts with a line `==> 1 prompt, message K of N: ROLE <==`.",
    "oneline": "Each event is one line: `NUMBER KIND ROLE | text`. `⏎` stands for a line break inside the event. This "
               "run is long, so only the beginning of each event is printed: `… (+N chars)` says how much was left out. "
               "The prompt is one event, number 1, printed in parts: each of its messages is a line `1 prompt ROLE | text`.",
}

SYSTEM = """You are reading the log of one run of an AI agent: a language model that works on a task inside a harness — the program that builds its prompt, passes what the model does to the environment and brings the answers back. This run failed: the task was not done.

Your job: find what went wrong in this run. A failed run usually has several things that went wrong. The one that decided the outcome is not always the last one or the most visible one: after some of them the run could still have succeeded, after others it no longer could. Go through the run from its start and record each failure you find: where it happens and what happens there.

# The log
The run is a list of events, numbered from 1. FORM
The kind says who produced the event:
- prompt — event 1: everything the model was given before its first reply — the instructions, the examples, the task. Before its messages come the fields of the event and the tools given to the model, if there are any;
- model — a reply of the model;
- env — the environment's answer, as the model received it;
- harness — a message that the harness itself added to the conversation;
- bridge — a record of a call between the harness and the environment; the model does not see it. The last one says how the run ended.
You have the log only, not the code of the harness: describe what the log shows.

# Tools
- submit(description, event): record one failure. description — what happens there and why it is a failure, written so that someone who has not read this run can look for the same thing in other runs: say what the model, the environment or the harness did, in the words of the log where they matter. Describe what happened, not how to repair it. event — the number of the event where it happens (where it starts, if it goes on).
- finish(): end the work.

# How to work
Think about what you have read, then call submit for one failure. Think further, call submit for the next one. When the failures you found are recorded, call finish."""

TOOLS = [
    {"type": "function", "function": {
        "name": "submit", "description": "Record one failure found in the run.",
        "parameters": {"type": "object", "properties": {
            "description": {"type": "string", "description": "What happens and why it is a failure, as the log shows it"},
            "event": {"type": "integer", "description": "The number of the event where it happens"}},
            "required": ["description", "event"]}}},
    {"type": "function", "function": {
        "name": "finish", "description": "End the work.", "parameters": {"type": "object", "properties": {}}}},
]
EXAMPLE = 'submit(description="…", event=41)'


def runs_text(n, form):
    """прогон, как его печатает runs в конвейер: весь текст, без шапки и страниц."""
    env = {"PATH": "/usr/bin:/bin", "LANG": "en_US.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"}
    p = subprocess.run([C.PY_LINK, os.path.join(C.BIN, "runs"), str(n), "--format", form], cwd=VIEW, env=env,
                       capture_output=True, text=True, check=True)
    return p.stdout.rstrip("\n")


def run_facts(n):
    """-> (событий, есть ли событие-промпт (1 / 0), причина провала). Номер события — поле n записи (05.12)."""
    row = next(r for r in map(json.loads, open(f"{VIEW}/logs/results.jsonl")) if r["run"] == n)
    assert not row["ok"], f"run {n} passed"
    recs = [json.loads(l) for l in open(f"{VIEW}/logs/run_{n}.jsonl")]
    assert [r.get("n") for r in recs] == list(range(1, len(recs) + 1)), f"run {n}: the log has no event numbers"
    shown = {int(l.split(" ", 1)[0]) for l in runs_text(n, "oneline").split("\n")}
    assert shown == set(range(1, len(recs) + 1)), (len(recs), sorted(shown)[-3:])
    return len(recs), int(recs[0].get("event") == "prompt" and "messages" in recs[0]), row.get("reason")


def first_user(n, form, k, p, reason):
    head = f"[the run failed: {reason}; {k} events" + ("; event 1 is the prompt]" if p else "]")
    return f"The log of the run:\n\n{head}\n{runs_text(n, form)}"


def pick_form(n, k, p, reason, ctx, max_gen):
    """medium, если влезает в окно с запасом на ходы; иначе oneline (автор); не влезает и он — None."""
    for form in ("medium", "oneline"):
        est = M.est_tokens(SYSTEM.replace("FORM", FORM[form])) + M.est_tokens(first_user(n, form, k, p, reason))
        if est <= ctx - max_gen - 1500 - ROOM and (form == "oneline" or est <= MEDIUM_MAX):
            return form, est
    return None, est


def submit_errors(args, k):
    errs = []
    d, e = args.get("description"), args.get("event")
    if "description" not in args:       # автор 05.12: о пропущенном аргументе — прямо, не «got: null»
        errs.append("Missing required argument: description")
    elif not isinstance(d, str) or not d.strip():
        errs.append(f"description: expected a non-empty string, got: {json.dumps(d, ensure_ascii=False)[:80]}")
    if "event" not in args:
        errs.append("Missing required argument: event")
    elif isinstance(e, bool) or not isinstance(e, int) or not 1 <= e <= k:
        errs.append(f"event: expected an integer from 1 to {k}, got: {json.dumps(e, ensure_ascii=False)[:80]}")
    return errs


def main():
    k, p, reason = run_facts(a.run)
    if a.dry:
        import stand as ST
        prof = ST.load(a.stand)
        ctx = int(prof["profile"]["worker"]["env"]["QWEN_MAX_CONTEXT"])
        max_gen = ST.gen(prof, "agent")["max_tokens"]
    else:
        PO.apply_stand(a.stand)
        ctx, max_gen = C.CTX, C.MAX_GEN
    form, est = pick_form(a.run, k, p, reason, ctx, max_gen)
    if a.dry:
        print(json.dumps({"run": a.run, "events": k, "prompt_events": p, "reason": reason, "form": form,
                          "est_tokens": est, "ctx": ctx, "max_gen": max_gen}))
        if form and os.environ.get("DRY_TEXT"):
            print(SYSTEM.replace("FORM", FORM[form])); print("-----"); print(first_user(a.run, form, k, p, reason)[:3000])
        return
    os.makedirs(f"{a.home}/logs", exist_ok=True)
    os.makedirs(f"{a.home}/out", exist_ok=True)
    logp = f"{a.home}/logs/{a.tag}.jsonl"
    log = open(logp, "w", encoding="utf-8", errors="backslashreplace")

    def w(rec):
        log.write(json.dumps(rec, ensure_ascii=False) + "\n")
        log.flush()

    st = {"turns": 0, "submits_ok": 0, "submits_rejected": 0, "no_call": 0, "bad_call": 0, "gen_tokens": 0,
          "max_prompt": 0, "model_sec": 0.0, "length_stops": 0}
    findings, end = [], None
    if form is None:
        w({"type": "meta", "run": a.run, "view": VIEW, "events": k, "form": None, "est_tokens": est})
        end = "forced: the run does not fit the window even one line per event"
    else:
        system = SYSTEM.replace("FORM", FORM[form])
        messages = [{"role": "system", "content": system},
                    {"role": "user", "content": first_user(a.run, form, k, p, reason)}]
        w({"type": "meta", "probe": "DF1 drafter", "run": a.run, "view": VIEW, "events": k, "prompt_events": p,
           "reason": reason, "form": form, "est_tokens": est, "seed": a.seed, "stand": C.STAND, "temperature": C.TEMP,
           "limits": {"ctx": ctx, "max_gen": max_gen, "max_turns": MAX_TURNS, "think_budget": C.THINK_BUDGET},
           "tools": TOOLS, "system": system, "first_user": messages[1]["content"]})
        no_call_run = 0; repeat_run = 0
        while end is None:
            if st["turns"] >= MAX_TURNS:
                end = "forced: turn limit"
                break
            est_now = sum(M.est_tokens(json.dumps(m, ensure_ascii=False)) for m in messages)
            if est_now >= ctx - max_gen - 1500:
                end = "forced: context estimate too large to send"
                break
            t0 = time.time()
            r = err = perr = None
            for attempt in range(M.API_RETRIES + 1):
                resp, err = M.chat(messages, C.TEMP, a.seed + st["turns"], TOOLS)
                if err:
                    break
                r, perr = M.parse_response(resp)
                if r:
                    break
                time.sleep(M.API_RETRY_SEC)
            dt = time.time() - t0
            st["turns"] += 1
            st["model_sec"] += dt
            if err or not r:
                w({"type": "turn", "i": st["turns"], "sec": round(dt, 1), "error": err or f"bad response: {perr}"})
                end = f"forced: model call failed: {(err or perr)[:200]}"
                break
            u = r["usage"]
            st["gen_tokens"] += u.get("completion_tokens") or 0
            st["max_prompt"] = max(st["max_prompt"], u.get("prompt_tokens") or 0)
            st["length_stops"] += r["finish_reason"] == "length"
            st["bad_call"] += r["bad"]
            calls = r["calls"]
            rec = {"type": "turn", "i": st["turns"], "sec": round(dt, 1), "usage": u, "finish_reason": r["finish_reason"],
                   "content": r["content"], "reasoning": r.get("reasoning"),
                   "tool_calls": [{"name": c["function"]["name"], "arguments": c["function"]["arguments"]} for c in calls],
                   "results": []}
            amsg = {"role": "assistant", "content": r["content"] or ""}
            if calls:
                amsg["tool_calls"] = [{"id": c["id"] or f"call_{st['turns']}_{j}", "type": "function",
                                       "function": {"name": c["function"]["name"],
                                                    "arguments": c["function"]["arguments"]}}
                                      for j, c in enumerate(calls)]
            messages.append(amsg)
            if not calls:
                st["no_call"] += 1
                no_call_run += 1
                cut = r["finish_reason"] == "length"
                note = M.CUT_REPLY if cut else "Your reply contained no tool call. Call submit for a failure you found, or call finish."
                rec["format_fail"] = "cut" if cut else "none"
                rec["note"] = note
                messages.append({"role": "user", "content": note})
                w(rec)
                if no_call_run >= NO_CALL_MAX:
                    end = "forced: too many replies without a tool call"
                continue
            no_call_run = 0
            for c in amsg["tool_calls"]:
                name, raw = c["function"]["name"], c["function"]["arguments"]
                res = {"name": name, "arguments": raw}
                finished = False
                try:
                    if r["finish_reason"] == "length" and c is amsg["tool_calls"][-1]:
                        raise EOFError          # ответ оборван по длине: вызов не исполняется
                    args = json.loads(raw) if raw else {}
                    if not isinstance(args, dict):
                        raise ValueError("arguments must be a JSON object")
                except EOFError:
                    st["bad_call"] += 1
                    res["format_fail"] = "cut"
                    out = M.CUT_CALL
                except Exception as e:  # noqa: BLE001
                    st["bad_call"] += 1
                    res["format_fail"] = "bad_json"
                    out = f"Error: could not parse the arguments as JSON ({e}). Call the tool again with valid JSON arguments."
                else:
                    if name == "submit":
                        errs = submit_errors(args, k)
                        if not errs:
                            d = args["description"].strip()
                            same = [i + 1 for i, f in enumerate(findings)
                                    if difflib.SequenceMatcher(None, f["description"], d).ratio() >= REPEAT_RATIO]
                            if same:
                                st["repeats"] = st.get("repeats", 0) + 1
                                repeat_run += 1
                                res["repeat_of"] = same[0]
                                out = ("Error: the failure was not recorded.\n"
                                       f"- description: the same text is already recorded as failure #{same[0]}")
                                res["rejected"] = [out]
                                res["shown"] = out
                                rec["results"].append(res)
                                messages.append({"role": "tool", "tool_call_id": c["id"], "content": out})
                                if repeat_run >= REPEAT_MAX:
                                    end = "forced: repeated submits"
                                    break
                                continue
                        if errs:
                            st["submits_rejected"] += 1
                            res["rejected"] = errs
                            out = "Error: the failure was not recorded.\n- " + "\n- ".join(errs) + "\nExample: " + EXAMPLE
                        else:
                            st["submits_ok"] += 1
                            findings.append({"description": args["description"].strip(), "event": args["event"],
                                             "turn": st["turns"]})
                            res["recorded"] = len(findings)
                            repeat_run = 0
                            others = [i + 1 for i, f in enumerate(findings[:-1]) if f["event"] == args["event"]]
                            out = f"Recorded failure #{len(findings)}."
                            if others:
                                res["same_event"] = others
                                out += (f" At event {args['event']} there " + ("is" if len(others) == 1 else "are") + " also failure"
                                        + ("" if len(others) == 1 else "s") + " " + ", ".join(f"#{i}" for i in others) + " recorded.")
                    elif name == "finish":
                        out, finished = "Finished.", True
                    else:
                        st["bad_call"] += 1
                        res["format_fail"] = "unknown_tool"
                        out = f"Error: unknown tool '{name}'. Tools: submit, finish."
                res["shown"] = out
                rec["results"].append(res)
                messages.append({"role": "tool", "tool_call_id": c["id"], "content": out})
                if finished:
                    end = "finish"
                    break
            w(rec)
    st["model_sec"] = round(st["model_sec"], 1)
    w({"type": "end", "reason": end, "stats": st, "findings": findings})
    log.close()
    json.dump({"view": VIEW, "run": a.run, "form": form, "reason": end, "findings": findings},
              open(f"{a.home}/out/{a.tag}.findings.json", "w"), ensure_ascii=False, indent=1)
    print(json.dumps({"log": logp, "reason": end, "findings": len(findings), **st}, ensure_ascii=False))


main()
