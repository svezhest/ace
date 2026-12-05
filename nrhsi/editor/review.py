"""Оценщик правки на finish писателя (автор 13.11): вместо проверок после правки (smoke, rerun, тикет) писатель получает
вердикт оценщика. Две части, каждая своим вызовом (EV14): логика — подача автора (EV12: блок на прогон,
окно до места, редкие шаги раньше; промпт `runs_v2`; выбрана 17.11 по EV26; 05.12 автор: метка «previously OK / NOT OK»
убрана как сбивающая — прогон помечен «named / not named in the observation», цель — отличие в прогонах тикета и только в них), перепрогон после промпта; промпт — всё, что модель получает до шага 1, до и после правки (`prompt_edit`).
Ok — обе части Ok или пропущены; иначе писатель получает ответ оценщика как есть."""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

from . import cfg as C

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "probes", "1112"))
import ev_input as EI  # noqa: E402
import ev_judge as EJ  # noqa: E402

STAND = "eval9m7"        # оценщик: 9B с рассуждением (автор 04.12: «оценщик в графе 9б»; 05.12: со ступенями EV42 и формой
                         # EV19b — «и то и то получилось со ступенями»). Профиль — выборка eval9e_med на стенде stand9q7.
                         # "haiku" — Haiku 5.5 через `claude -p` (18.11–05.12; EV29 — 20 из 25, 27B — 19)
PROMPT_CODE, PROMPT_TEXT = "runs_v2_steps", "prompt_edit_details"
ASK_VERDICT = "Write the Where and Verdict lines now."      # добор вердикта одной репликой (EV38)
ASK_VERDICT_TEXT = "Write the Verdict line now."
HAIKU_CWD = tempfile.mkdtemp(prefix="review_haiku_")   # пустая папка: никакого проектного контекста


def _haiku(system, user):
    """Голый вызов Haiku 5.5 (как EV29): без CLAUDE.md и настроек, без инструментов, свой системный промпт.
    -> ответ в форме chat.completions, как у EJ.call."""
    for wait in (60, 120, 240, 480, 600, 600, 0):   # сбой CLI (лимит, сеть) — повторы ~35 мин, а не обрыв сессии
        # 29.11: 3 повтора по минуте не переживали обрыв сети (ENOTFOUND) — писатель 10 раз видел RuntimeError
        p = subprocess.run(["claude", "-p", "--safe-mode", "--setting-sources", "", "--model", "haiku", "--effort", "high",
                            "--tools", "", "--system-prompt", system, "--output-format", "json",
                            "--no-session-persistence", "--strict-mcp-config"],
                           input=user, capture_output=True, text=True, cwd=HAIKU_CWD, timeout=1800)
        try:
            d = json.loads(p.stdout)
        except ValueError:
            d = {"is_error": True, "result": (p.stdout + p.stderr)[-300:]}
        if d.get("is_error"):
            err = f"claude -p: {str(d.get('result'))[:300]}"
            time.sleep(wait)
            continue
        break
    else:
        raise RuntimeError(err)
    return {"choices": [{"message": {"content": d.get("result") or ""}}], "usage": d.get("usage"),
            "models": list(d.get("modelUsage") or {})}


def _chat9(prof, messages, seed):
    """Вызов 9B, как в EV38/EV42: выборка профиля, кэш промпта только на чтение."""
    import urllib.request
    ag = prof["agent"]
    gw = prof["gateways"][ag["gateway"]]
    body = {"model": prof["model"], "messages": messages, "temperature": ag["temperature"], "seed": seed,
            "max_tokens": ag["max_tokens"], "prompt_cache": "read"}
    body.update(ag.get("sampling") or {})
    if ag["thinking"]:
        body["enable_thinking"] = True
        if ag.get("think_budget"):
            body["thinking_budget"] = ag["think_budget"]
    req = urllib.request.Request(f"http://127.0.0.1:{gw['port']}/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer x"})
    with urllib.request.urlopen(req, timeout=3600) as r:
        return json.load(r)


def _ask9(prof, system, user, seed, follow):
    """Вызов и, если в ответе нет вердикта, один добор в той же беседе (EV38) -> ответ в форме chat.completions;
    content — весь текст оценщика (с добором), calls — число вызовов."""
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    r = _chat9(prof, msgs, seed)
    c = EJ.strip_think(r["choices"][0]["message"].get("content") or "")   # 05.12: оборванное рассуждение — не ответ
    r["choices"][0]["message"]["content"] = c
    if EJ.parse(c)[0] is None:
        msgs += [{"role": "assistant", "content": c}, {"role": "user", "content": follow}]
        r2 = _chat9(prof, msgs, seed + 100)
        c2 = EJ.strip_think(r2["choices"][0]["message"].get("content") or "")
        r2["choices"][0]["message"]["content"] = (c.rstrip() + "\n" + c2.lstrip()) if c.strip() else c2
        r2["calls"] = 2
        return r2
    r["calls"] = 1
    return r


def full_and_work():
    """-> (полный вид узла C.FULL_VIEW, его копия с tests/runs.py — для шагов прогонов). Копия лежит в C.HERE/chk под
    ключом от содержимого: src/, logs/ и текст runs.py. Перемер узла (новые логи при том же src) или новая версия runs
    дают новый ключ и новую копию — старая не подхватится. Пути нет или в нём нет прогонов — исключение."""
    import hashlib
    from . import work as WK
    full = C.FULL_VIEW
    if not full or not os.path.isfile(os.path.join(full, "logs", "results.jsonl")):
        raise FileNotFoundError(f"оценщик: нет прогонов узла в {full}/logs (--full-view)")
    runs_src = WK.runs_py()
    key = hashlib.sha256("\0".join((WK.tree_hash(f"{full}/src"), WK.tree_hash(f"{full}/logs"), runs_src)).encode())
    work = os.path.join(C.HERE, "chk", f"{os.path.basename(full)}_{key.hexdigest()[:16]}")
    if not os.path.isdir(work):
        import shutil
        tmp = f"{work}.tmp{os.getpid()}"
        os.makedirs(f"{tmp}/tests")
        shutil.copytree(f"{full}/logs", f"{tmp}/logs")
        open(f"{tmp}/tests/runs.py", "w").write(runs_src)
        try:
            os.rename(tmp, work)
        except OSError:          # другой писатель успел первым
            shutil.rmtree(tmp)
    return full, work


ROUNDS = 30              # предохранитель: после стольких вердиктов check завершает как есть (писателю не печатается; 15.11 — check зовут чаще)


def _obs(path):
    t = open(path).read()
    return re.sub(r"^Observation from a study of the agent's failed runs[^\n]*\n+", "", t)


def review(run):
    """-> (ok, текст для писателя, запись для лога)."""
    from . import inputs as IN
    (full, work) = full_and_work()
    obs = IN.ticket_text(C.TICKET) if C.TICKET else _obs(C.REVIEW_OBS)   # тикет — тем же текстом, что у писателя
    named = IN.ticket_runs(C.TICKET) if C.TICKET else None
    final = EI.ES.read_src(os.path.join(run.root, "src"))
    prof = None if STAND == "haiku" else json.load(open(os.path.join(ROOT, "stands", STAND + ".json")))
    tag = f"{os.path.basename(run.root)}_{run.st['tool_calls']}"
    rec, bad = {"type": "review", "call": run.st["tool_calls"], "stand": STAND, "parts": []}, []
    try:
        parts = [("code", EI.build_from([(0, final)], full, C.BENCH, obs, work, tag, blocks=True, logic_only=True,
                                         win=(6, 0), sparse=((15, 10), (10, 5), (7, 3)), v2=True, named=named), PROMPT_CODE),
                 ("prompt", EI.build_prompt_from(final, full, C.BENCH, obs, run=named[0] if named else None), PROMPT_TEXT)]
    except subprocess.TimeoutExpired as e:
        # 14.11 (EV16 00): перепрогон не кончился — харнесс, вероятно, крутится без вызова модели; это факт о правке
        text = (f"Replaying the recorded runs on the changed src/ did not finish within {int(e.timeout) // 60} minutes. "
                "The replay only takes the model's replies from the logs, so the time goes to the harness itself: on "
                "some recorded run the changed harness seems to loop without ever asking the model again.")
        rec["parts"].append({"part": "replay", "verdict": "Failed", "content": text})
        return False, (text + "\n\nChange src/ with edit, then call check again."), rec
    for name, user, prompt in parts:
        if not user:
            rec["parts"].append({"part": name, "verdict": "skip"})
            continue
        # 17.11: вход оценщика — в файл сессии; по ним после серии меряется, сколько входа повторяется от check к check
        # (вне папки сессии: писатель не должен видеть вход оценщика)
        d = os.path.join(ROOT, "runs", "review_in", os.path.basename(run.root)); os.makedirs(d, exist_ok=True)
        open(os.path.join(d, f"{run.st['tool_calls']}_{name}.txt"), "w").write(user)
        t0 = time.time()
        ask = ASK_VERDICT if name == "code" else ASK_VERDICT_TEXT
        r = _haiku(EI.PROMPTS[prompt], user) if STAND == "haiku" else _ask9(prof, EI.PROMPTS[prompt], user, 1, ask)
        content = r["choices"][0]["message"].get("content") or ""
        v = EJ.parse(content)[0]
        if v is None and STAND != "haiku":
            # 05.12 (тест e07): вердикта нет и после добора (пустой ответ, обрыв по лимиту) — один повтор с другим зерном
            calls = r.get("calls") or 0
            r = _ask9(prof, EI.PROMPTS[prompt], user, 2, ask)
            r["calls"] = calls + (r.get("calls") or 0)
            content = r["choices"][0]["message"].get("content") or ""
            v = EJ.parse(content)[0]
        rec["parts"].append({"part": name, "verdict": v, "sec": round(time.time() - t0, 1), "chars_in": len(user),
                             "content": content, "usage": r.get("usage"), "models": r.get("models"),
                             "calls": r.get("calls"), "prompt": prompt})
        if v != "Ok":
            bad.append((name, content))
    if C.TICKET and all(p["verdict"] == "skip" for p in rec["parts"]):
        # 05.12 (автор, тест e06: «должен быть отказ, тикет же не пустой… обе части пропуск не должны быть возможны по
        # тикету»): правка не меняет ни один записанный прогон и не меняет то, что модель получает до первого шага
        rs = sorted(named)
        text = ("Replaying the recorded runs on the changed src/ shows no difference: every run goes exactly as in the "
                "log, and what the model gets before its first step is the same as before the change. The observation "
                f"names run{'' if len(rs) == 1 else 's'} {', '.join(map(str, rs))}: the change is expected to make a "
                "difference there.")
        rec["parts"] = [{"part": "code", "verdict": "Failed", "content": text, "no_difference": True}]
        return False, ("The reviewer checked your change against the observation. It does not accept it yet.\n\n" + text +
                       "\n\nChange src/ with edit, then call check again."), rec
    if not bad:
        return True, "Finished.", rec
    what = {"code": "the change to the code of the harness, with the recorded runs replayed on it",
            "prompt": "the change to what the model gets before its first step (the prompt)"}
    text = ["The reviewer checked your change against the observation. It does not accept it yet."]
    silent = [name for name, content in bad if not content.strip()]
    if silent and len(silent) == len(bad) and not any(p["verdict"] == "Failed" for p in rec["parts"]):
        # 05.12 (тест e07): ответа нет вовсе — это не вердикт на правку; писатель может позвать check ещё раз
        rec["no_answer"] = True
        return False, ("The reviewer gave no answer on " + " and on ".join(what[n] for n in silent) + " this time. "
                       "Call check again."), rec
    for name, content in bad:
        text.append(f"The reviewer's answer on {what[name]}:\n{content.strip()}" if content.strip() else
                    f"The reviewer gave no answer on {what[name]} this time.")
    ok_parts = [p["part"] for p in rec["parts"] if p["verdict"] == "Ok"]
    if ok_parts:
        text.append("The reviewer accepted " + " and ".join(what[p] for p in ok_parts) + ".")
    text.append("Change src/ with edit where the reviewer points, then call check again.")
    return False, "\n\n".join(text), rec
