"""LE (03.12): КПД лимита задним числом по сессиям писателя / слияния без лимита.
По каждой сессии: длина (bash-вызовы, минуты модели), момент итога (последняя применённая правка src/), последний Ok
оценщика, петли (одна и та же команда подряд), конец. Сетка L: экономия = минуты после L-го bash; «поздний итог» —
последняя правка после L-го bash. Годность итогов — отдельно (метки из документов), здесь только механика.
  python3 probes/1203/limit_economy.py runs/l1_1129 runs/l2_1201 ... > out.json"""
import glob, json, os, sys


def session(path):
    rows = [json.loads(l) for l in open(path)]
    t = [r for r in rows if r.get("type") == "turn"]
    mins, bash, edit_at, ok_at, loops, prev = 0.0, 0, None, None, 0.0, None
    marks = []                                  # (bash до хода включительно, минуты до хода включительно)
    review_calls = {}
    for r in rows:
        if r.get("type") == "review":
            ok = all(p.get("verdict") in ("Ok", "skip") for p in r.get("parts", []))
            review_calls[r.get("call")] = ok
    calls = 0
    for r in t:
        sec = float(r.get("sec") or 0) / 60
        mins += sec
        for c, res in zip(r.get("tool_calls") or [], r.get("results") or [{}] * 99):
            calls += 1
            n = c.get("name")
            if n == "bash":
                bash += 1
                try:
                    cmd = json.loads(c.get("arguments") or "{}").get("command", "")
                except Exception:  # noqa: BLE001
                    cmd = ""
                if cmd and cmd == prev:
                    loops += sec
                prev = cmd
            if n == "edit" and (res.get("edit") or {}).get("applied"):
                edit_at = (bash, mins)
            if calls in review_calls and review_calls[calls]:
                ok_at = (bash, mins)
        marks.append((bash, mins))
    end = next((r for r in rows if r.get("type") == "end"), None)
    return {"session": os.path.relpath(path, os.getcwd()), "bash": bash, "min": round(mins, 1), "edit_at": edit_at,
            "ok_at": ok_at, "loop_min": round(loops, 1), "marks": marks, "ended": end is not None,
            "turns": len(t)}


# метки итога (моя разметка против входа / независимое чтение): Ok, спорно, F; источники — в LE-limit-economy.md
LABELS = {
    # l1b — L1-writer-no-soft-limits.md
    "00_l1b_s1": "F", "01_l1b_s1": "Ok", "03_l1b_s1": "Ok", "04_l1b_s1": "спорно", "05_l1b_s1": "Ok", "06_l1b_s1": "Ok",
    "07_l1b_s1": "спорно", "09_l1b_s1": "Ok", "14_l1b_s1": "F", "t4_l1b_s1": "спорно",
    # L2 — L2-writer-fresh-context.md
    "00_l2_s1": "F", "01_l2_s1": "Ok", "03_l2_s1": "Ok", "04_l2_s1": "F", "05_l2_s1": "Ok", "06_l2_s1": "Ok",
    "07_l2_s1": "спорно", "09_l2_s1": "Ok", "14_l2_s1": "спорно", "t4_l2_s1": "Ok",
    # SYN3–5 — SYN3-variants.md (независимое чтение: обе SYN3 правят саму a; 4b s1 теряет замысел b; 4a, 4b s2 — край
    # окна без Ok; SYN5 s1 плохая)
    "syn3_s1": "F", "syn3_s2": "F", "syn4a_s1": "F", "syn4a_s2": "F", "syn4b_s1": "F", "syn4b_s2": "F", "syn5_s1": "F",
    "syn5_s2": "F",                                    # SYN3-variants.md, итог SYN5: s2 неверна
    # CH1 — CH1-writer-chain.md (итог цепочек: годных 0 из 3; 04_ch2 — без изменений)
    "00_ch2_s1": "F", "04_ch2_s1": "F", "04_ch3_s1": "F", "14_ch2_s1": "F", "14_ch3_s1": "F",
    # GM1 — GM1-git-merge.md (моё чтение + read/gm1_agent.md): p04, p05, p06 верно; p02 неверно; 0103 — у меня «стык не
    # найден», у агента «спорно» -> спорно
    "0103_s1": "спорно", "0103_s2": "спорно", "p02_s1": "F", "p04_s1": "Ok", "p05_s1": "Ok", "p06_s1": "Ok",
}


def main(dirs):
    S = []
    for d in dirs:
        for p in sorted(glob.glob(f"{d}/logs/*.jsonl")):
            if "_l1a_" in p:             # l1a — с мягкими лимитами
                continue
            s = session(p)
            s["label"] = LABELS.get(os.path.basename(p)[:-6], "—")
            if s["turns"]:
                S.append(s)
    tot = sum(s["min"] for s in S)
    tail = sum(s["min"] - (s["edit_at"][1] if s["edit_at"] else 0) for s in S)
    print(f"сессий {len(S)}, минут модели {tot:.0f}, хвост после последней правки {tail:.0f} ({tail / tot:.0%}), "
          f"петли {sum(s['loop_min'] for s in S):.0f} мин в {sum(1 for s in S if s['loop_min'] > 0)} сессиях")
    print("L(bash)  экономия мин (доля)  сессий отрезано  поздних правок (после L): метка")
    for L in (20, 30, 40, 50, 60, 80, 100, 120, 150):
        saved, cut, late = 0.0, 0, []
        for s in S:
            at = next((m for b, m in s["marks"] if b >= L), None)
            if at is not None and s["bash"] > L:
                saved += s["min"] - at
                cut += 1
            if s["edit_at"] and s["edit_at"][0] > L:
                late.append(s["session"].split("/")[-1].replace(".jsonl", "") + ":" + s["label"])
        print(f"{L:6d}  {saved:8.0f} ({saved / tot:4.0%})  {cut:10d}  {len(late):3d} {' '.join(late)}")
    json.dump(S, open(os.environ.get("LE_OUT", "/dev/null"), "w"))
    print()
    for s in sorted(S, key=lambda s: -s["min"]):
        print(f"{s['session']:45s} bash {s['bash']:4d} мин {s['min']:6.1f} правка@{s['edit_at'] and s['edit_at'][0]} "
              f"ok@{s['ok_at'] and s['ok_at'][0]} петли {s['loop_min']:5.1f} {s['label']:6s} {'' if s['ended'] else 'ИДЁТ'}")


if __name__ == "__main__":
    main(sys.argv[1:])
