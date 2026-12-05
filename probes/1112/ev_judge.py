"""EV3: оценщик правки на наборе — по одному вызову на правку, ответ в три строки (Where / What happens there / Verdict).

  python3 probes/1112/ev_judge.py ITEMS.json --stand think27 --out OUT.jsonl --work WORK [--only ID…] [--limit N]

Вход — probes/1112/ev_input.py (кэш в runs/ev_1112/inputs/). Профиль стенда — stands/<имя>.json (адрес шлюза,
рассуждение, температура, бюджет). Строка OUT: {state, label, cls, verdict, where_run, where_call, place_ok, sec,
content, reasoning, usage}. place_ok — названное место есть среди мест расхождения перепрогона (вызов K или K-1)."""
import argparse
import json
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ev_input as EI  # noqa: E402


def call(prof, system, user, seed):
    ag = prof["agent"]
    gw = prof["gateways"][ag["gateway"]]
    # 19.11 (EV34): фраза уровня effort (родная Qwen, ветка llm-81 effort-levels) — в начало системного сообщения,
    # затем пустая строка и сам промпт: та же форма, что ставит воркер llm (у оценщика нет инструментов)
    if ag.get("effort_phrase"):
        system = ag["effort_phrase"] + "\n\n" + system
    body = {"model": prof["model"], "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": ag["temperature"], "seed": seed, "max_tokens": ag["max_tokens"],
            # 16.11 (llm-81): оценщик кэш только читает — его запись вытесняла из кэша длинную беседу писателя,
            # и следующий ход писателя шёл холодным префиллом (78k — 19 мин); у оценщика кэш и так всегда промах
            "prompt_cache": "read"}
    # 19.11: выборка из профиля (top_p, top_k, min_p, presence_penalty); нет ключа — значение стенда по умолчанию
    body.update(ag.get("sampling") or {})
    if ag["thinking"]:
        body["enable_thinking"] = True
        if ag.get("think_budget"):
            body["thinking_budget"] = ag["think_budget"]
    req = urllib.request.Request(f"http://127.0.0.1:{gw['port']}/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer x"})
    with urllib.request.urlopen(req, timeout=3600) as r:
        return json.load(r)


def strip_think(text):
    """Текст без рассуждения. 05.12 (тест e08): рассуждение, оборванное лимитом, приходит без «</think>» — его хвост не
    ответ (в EV42 такой ответ 1 из 624); раньше срезался только закрытый блок, и «Verdict: Ok» брался из рассуждения."""
    t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    return re.sub(r"<think>.*\Z", "", t, flags=re.S)


def parse(text):
    t = strip_think(text)
    # 17.11 (EV28): 9B T пишет и «## Verdict\nOk» — двоеточие необязательно, значение может стоять со следующей строки
    # 29.11 (BR8): эхо формы ответа «Verdict: Ok or Failed» — не вердикт (на EV42 так взяты 2 ответа без вердикта)
    v = re.findall(r"Verdict\**\s*:?\s*\**\s*(Ok|OK|Failed|FAILED)\b(?!\**\s*(?:or|/)\s*\**(?:Ok|OK|Failed|FAILED))", t)
    w = re.search(r"Where:\s*\**\s*run\s*(\d+)[^\n]*?(?:call|step|event)\s*(\d+)", t, flags=re.I)
    return (v[-1].capitalize() if v else None), (w.group(1) if w else None), (int(w.group(2)) if w else None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("items")
    ap.add_argument("--stand", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--states", default=os.path.join(ROOT, "runs/ev_1112/t1_states.jsonl"))
    ap.add_argument("--obs", default=os.path.join(ROOT, "runs/typed_1111/in/t1.txt"))
    ap.add_argument("--view", default=os.path.join(ROOT, "runs/full_1112/app_r1"))
    ap.add_argument("--bench", default="app")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--full-steps", action="store_true", help="шаги с кодом целиком (ev_input.steps_full)")
    ap.add_argument("--shuffle", help="зерно порядка задетых прогонов во входе")
    ap.add_argument("--prompt", default="v1", help="ev_input.PROMPTS: v1 | runs | runs_and")
    ap.add_argument("--blocks", action="store_true", help="EV5: блок на каждый задетый прогон (ev_input.run_blocks)")
    ap.add_argument("--earlier", action="store_true", help="EV8: в блоке — на каких вызовах раньше был тот же код")
    ap.add_argument("--brief", action="store_true", help="EV9: в блоке — весь прогон до окна, по строке на шаг")
    ap.add_argument("--v2", action="store_true", help="EV12: без таблицы прогонов, заголовок/Context/Divergence/Diff/Note")
    ap.add_argument("--sparse", action="store_true", help="EV11: к окну — по случайному шагу из K−24…K−15, K−14…K−10, K−9…K−7")
    ap.add_argument("--part", choices=["logic", "prompt"], help="logic — перепрогон после промпта, prompt — то, что модель получает до шага 1, до и после правки; нечего смотреть — verdict skip")
    ap.add_argument("--win", help="EV10: окно до места «B,N» — шаги с K−B−rand(0..N); без ряда версий и исхода в заголовке")
    a = ap.parse_args()
    win = tuple(int(x) for x in a.win.split(",")) if a.win else None
    sparse = ((15, 10), (10, 5), (7, 3)) if a.sparse else None
    prof = json.load(open(os.path.join(ROOT, "stands", a.stand + ".json")))
    items = json.load(open(a.items))
    if a.only:
        items = [i for i in items if any(i["state"].startswith(o) for o in a.only)]
    if a.limit:
        items = items[: a.limit]
    rows = [json.loads(l) for l in open(a.states)]
    obs = re.sub(r"^Observation from a study of the agent's failed runs[^\n]*\n+", "", open(a.obs).read())
    variant = ("_blocks" if a.blocks else "") + ("_earlier" if a.earlier else "") + ("_brief" if a.brief else "") + (f"_w{win[0]}r{win[1]}" if win else "") + ("_sparse" if a.sparse else "") + ("_v2" if a.v2 else "") + ("_full" if a.full_steps else "") + (f"_sh{a.shuffle}" if a.shuffle is not None else "") + (f"_{a.part}_fact" if a.part else "")
    cache = os.path.join(ROOT, "runs/ev_1112/inputs" + variant)
    os.makedirs(cache, exist_ok=True)
    done = {json.loads(l)["state"] for l in open(a.out)} if os.path.exists(a.out) else set()
    for it in items:
        if it["state"] in done:
            continue
        p = os.path.join(cache, it["state"] + ".txt")
        if not os.path.exists(p):
            row = next(r for r in rows if r["state"] == it["state"] and r["log"] == it["log"] and r["n"] == it["n"])
            u = (EI.build_prompt(row, a.view, a.bench, obs) if a.part == "prompt" else
                 EI.build(row, rows, a.view, a.bench, obs, a.work, a.full_steps, a.shuffle, a.blocks, a.earlier, a.brief, win, sparse, a.v2, a.part == "logic"))
            open(p, "w").write(u or "")
        user = open(p).read()
        if not user:
            with open(a.out, "a") as f:
                f.write(json.dumps({"state": it["state"], "label": it["label"], "cls": it["cls"], "verdict": "skip", "where_run": None,
                                    "where_call": None, "place_ok": False, "sec": 0, "chars_in": 0, "content": "", "stand": a.stand,
                                    "prompt": a.prompt, "part": a.part}, ensure_ascii=False) + "\n")
            continue
        t0 = time.time()
        r = call(prof, EI.PROMPTS[a.prompt], user, a.seed)
        msg = r["choices"][0]["message"]
        content, reasoning = msg.get("content") or "", msg.get("reasoning_content") or msg.get("reasoning") or ""
        v, wr, wc = parse(content)
        div = next(x for x in rows if x["state"] == it["state"])["div"]
        d = div.get(wr) if wr else None
        place_ok = bool(d and d.get("call") and wc in (d["call"], d["call"] - 1))
        out = {"state": it["state"], "label": it["label"], "cls": it["cls"], "verdict": v, "where_run": wr,
               "where_call": wc, "place_ok": place_ok, "sec": round(time.time() - t0, 1), "chars_in": len(user),
               "content": content, "reasoning": reasoning, "usage": r.get("usage"), "stand": a.stand, "seed": a.seed, "prompt": a.prompt}
        with open(a.out, "a") as f:
            f.write(json.dumps(out, ensure_ascii=False) + "\n")
        print(f"{time.strftime('%H:%M:%S')} {it['state'][:6]} {it['cls']:8} label={it['label']:6} verdict={v} "
              f"where=run {wr} call {wc} place_ok={place_ok} {out['sec']}s", flush=True)


if __name__ == "__main__":
    main()
