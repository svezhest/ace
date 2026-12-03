"""Оценщик правки на finish писателя (автор 13.11): вместо проверок после правки (smoke, rerun, тикет) писатель получает
вердикт оценщика. Две части, каждая своим вызовом (EV14): логика — подача автора (EV12: заголовок блока
«previously OK / NOT OK», окно до места, редкие шаги раньше; промпт `runs_v2`; выбрана 17.11 по EV26), перепрогон после промпта; промпт — всё, что модель получает до шага 1, до и после правки (`prompt_edit`).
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

STAND = "haiku"          # оценщик: Haiku 5.5 через `claude -p` (автор 18.11: исключить влияние оценщика; EV29 — 20 из 25,
                         # 27B — 19); 17.11 — eval9t (9B с рассуждением, бюджет 2048 резал), до 17.11 — plain27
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


FULL = os.path.join(ROOT, "runs", "full_1112")        # полные виды проб до 03.12: все прогоны (src тот же, что у видов писателя)
WORK = os.path.join(ROOT, "runs", "evw_1113", "chk")  # их копии с tests/runs.py — для шагов прогонов


def full_and_work():
    """-> (полный вид узла, его копия с tests/runs.py). С C.FULL_VIEW (узел графа) копия собирается в C.HERE/chk один раз;
    без — виды проб до 03.12 по имени вида писателя. Нет вида — исключение (03.12: в графе оценщик молча падал на каждом check)."""
    name = os.path.basename(C.VIEWS[C.BENCH])
    if not C.FULL_VIEW:
        full, work = os.path.join(FULL, name), os.path.join(WORK, name)
    else:
        from . import work as WK
        full = C.FULL_VIEW
        if not os.path.isfile(os.path.join(full, "logs", "results.jsonl")):
            raise FileNotFoundError(f"оценщик: нет прогонов узла в {full}/logs (--full-view)")
        work = os.path.join(C.HERE, "chk", WK.tree_hash(f"{full}/src")[:12] + "_" + os.path.basename(full))
        if not os.path.isdir(work):
            import shutil
            tmp = f"{work}.tmp{os.getpid()}"
            os.makedirs(f"{tmp}/tests")
            shutil.copytree(f"{full}/logs", f"{tmp}/logs")
            open(f"{tmp}/tests/runs.py", "w").write(WK.runs_py())
            try:
                os.rename(tmp, work)
            except OSError:          # другой писатель успел первым
                shutil.rmtree(tmp)
    for d in (full, work):
        if not os.path.isfile(os.path.join(d, "logs", "results.jsonl")):
            raise FileNotFoundError(f"оценщик: нет прогонов узла в {d}/logs (нужен --full-view)")
    return full, work
ROUNDS = 30              # предохранитель: после стольких вердиктов check завершает как есть (писателю не печатается; 15.11 — check зовут чаще)


def _obs(path):
    t = open(path).read()
    return re.sub(r"^Observation from a study of the agent's failed runs[^\n]*\n+", "", t)


def review(run):
    """-> (ok, текст для писателя, запись для лога)."""
    (full, work), obs = full_and_work(), _obs(C.REVIEW_OBS)
    final = EI.ES.read_src(os.path.join(run.root, "src"))
    prof = None if STAND == "haiku" else json.load(open(os.path.join(ROOT, "stands", STAND + ".json")))
    tag = f"{os.path.basename(run.root)}_{run.st['tool_calls']}"
    rec, bad = {"type": "review", "call": run.st["tool_calls"], "stand": STAND, "parts": []}, []
    try:
        parts = [("code", EI.build_from([(0, final)], full, C.BENCH, obs, work, tag, blocks=True, logic_only=True,
                                         win=(6, 0), sparse=((15, 10), (10, 5), (7, 3)), v2=True), "runs_v2"),
                 ("prompt", EI.build_prompt_from(final, full, C.BENCH, obs), "prompt_edit")]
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
        r = _haiku(EI.PROMPTS[prompt], user) if STAND == "haiku" else EJ.call(prof, EI.PROMPTS[prompt], user, 1)
        content = r["choices"][0]["message"].get("content") or ""
        v = EJ.parse(content)[0]
        rec["parts"].append({"part": name, "verdict": v, "sec": round(time.time() - t0, 1), "chars_in": len(user),
                             "content": content, "usage": r.get("usage"), "models": r.get("models")})
        if v != "Ok":
            bad.append((name, content))
    if not bad:
        return True, "Finished.", rec
    what = {"code": "the change to the code of the harness, with the recorded runs replayed on it",
            "prompt": "the change to what the model gets before its first step (the prompt)"}
    text = ["The reviewer checked your change against the observation. It does not accept it yet."]
    for name, content in bad:
        text.append(f"The reviewer's answer on {what[name]}:\n{content.strip()}")
    ok_parts = [p["part"] for p in rec["parts"] if p["verdict"] == "Ok"]
    if ok_parts:
        text.append("The reviewer accepted " + " and ".join(what[p] for p in ok_parts) + ".")
    text.append("Change src/ with edit where the reviewer points, then call check again.")
    return False, "\n\n".join(text), rec
