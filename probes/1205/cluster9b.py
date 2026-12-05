"""CL1 (05.12, автор: «ты не пробовал натравить 9б на кластеризацию»): один вызов 9B — список находок драфтеров -> группы.
Запуск из ветки пробы: python3 THIS --notes N.json --tag T --home H --seed S --stand think9c7 [--dry]
N.json: {"notes": [{"id": "6#1", "run": 6, "event": 49, "description": "..."}, ...]}"""
import argparse, json, os, sys, time
sys.path.insert(0, os.getcwd())
from nrhsi.researcher import cfg as C, model as M, policy as PO   # noqa: E402
ap = argparse.ArgumentParser()
for k in ("--notes", "--tag", "--home"): ap.add_argument(k, required=True)
ap.add_argument("--seed", type=int, default=1); ap.add_argument("--stand", default="think9c7"); ap.add_argument("--dry", action="store_true")
a = ap.parse_args()
NOTES = json.load(open(a.notes))["notes"]; N = len(NOTES)
MAX_TURNS = 6            # предохранитель, модели не называется

SYSTEM = """Colleagues each read the log of one failed run of an AI agent — a language model working on a task inside a harness — and wrote notes about what went wrong in it. One note describes one thing. You get the notes from several runs.

Several notes can describe the same failure: the same thing going wrong for the same reason. They can come from one run (the colleague wrote the same failure twice, in other words) or from different runs (different tasks, different names and numbers, the same failure). Your job is to sort the notes into groups: one group — one failure.

Each group will next be checked against the logs by one colleague, who will then describe the failure for the person who repairs the harness. So notes about one failure belong in one group, however differently they are worded: otherwise the same check is done twice. And notes about different failures belong in different groups, even when they are about the same place in a run or share words: one repair would not fix both.

A note that matches no other note is a group of one.

# Tool
- groups(groups): record the result. groups — a list; each item is {"failure": "the failure in one sentence", "notes": [the numbers of the notes]}. Every note must be in exactly one group.

# How to work
Think about what each note says went wrong and why, then call groups once with all the groups."""
TOOLS = [{"type": "function", "function": {
    "name": "groups", "description": "Record the groups of notes.",
    "parameters": {"type": "object", "properties": {"groups": {"type": "array", "items": {"type": "object", "properties": {
        "failure": {"type": "string", "description": "The failure in one sentence"},
        "notes": {"type": "array", "items": {"type": "integer"}, "description": "The numbers of the notes in this group"}},
        "required": ["failure", "notes"]}}}, "required": ["groups"]}}}]
EXAMPLE = 'groups(groups=[{"failure": "…", "notes": [1, 4]}, {"failure": "…", "notes": [2]}, {"failure": "…", "notes": [3]}])'
first = "The notes:\n\n" + "\n\n".join((f"[{i}] run {n['run']}, event {n['event']}:\n{n['description']}" if n.get('event') is not None else f"[{i}] runs {n['run']}:\n{n['description']}") for i, n in enumerate(NOTES, 1))


def errors(args):
    g = args.get("groups")
    if not isinstance(g, list) or not g:
        return [f"groups: expected a non-empty array of objects, got: {type(g).__name__}"]
    errs, seen = [], {}
    for j, x in enumerate(g):
        if not isinstance(x, dict) or not isinstance(x.get("notes"), list) or not x["notes"] or not all(isinstance(v, int) and not isinstance(v, bool) for v in x["notes"]):
            errs.append(f"groups[{j}].notes: expected a non-empty array of integers, got: {json.dumps(x.get('notes') if isinstance(x, dict) else x)[:80]}")
            continue
        if not isinstance(x.get("failure"), str) or not x["failure"].strip():
            errs.append(f"groups[{j}].failure: expected a non-empty string, got: {json.dumps(x.get('failure'))[:60]}")
        for v in x["notes"]: seen[v] = seen.get(v, 0) + 1
    if errs: return errs
    bad = sorted(v for v in seen if not 1 <= v <= N); miss = [v for v in range(1, N + 1) if v not in seen]; twice = sorted(v for v, c in seen.items() if c > 1)
    if bad: errs.append(f"notes: the notes are numbered from 1 to {N}, got: {bad}")
    if miss: errs.append(f"notes: every note must be in a group; not in any group: {miss}")
    if twice: errs.append(f"notes: every note must be in exactly one group; in more than one: {twice}")
    return errs


def main():
    if a.dry:
        print(SYSTEM); print("-----"); print(first[:2500]); print("notes:", N, "est tokens:", (len(SYSTEM) + len(first)) // 3); return
    PO.apply_stand(a.stand)
    os.makedirs(f"{a.home}/logs", exist_ok=True); os.makedirs(f"{a.home}/out", exist_ok=True)
    logp = f"{a.home}/logs/{a.tag}.jsonl"; log = open(logp, "w")
    def w(rec): log.write(json.dumps(rec, ensure_ascii=False) + "\n"); log.flush()
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": first}]
    w({"type": "meta", "probe": "CL1", "notes": [n["id"] for n in NOTES], "seed": a.seed, "stand": C.STAND, "temperature": C.TEMP,
       "limits": {"max_gen": C.MAX_GEN, "think_budget": C.THINK_BUDGET, "max_turns": MAX_TURNS}, "tools": TOOLS, "system": SYSTEM, "first_user": first})
    st = {"turns": 0, "rejected": 0, "no_call": 0, "model_sec": 0.0, "gen_tokens": 0, "max_prompt": 0}; end = None; result = None
    while end is None:
        if st["turns"] >= MAX_TURNS: end = "forced: turn limit"; break
        t0 = time.time(); r = err = perr = None
        for _ in range(M.API_RETRIES + 1):
            resp, err = M.chat(messages, C.TEMP, a.seed + st["turns"], TOOLS)
            if err: break
            r, perr = M.parse_response(resp)
            if r: break
            time.sleep(M.API_RETRY_SEC)
        dt = time.time() - t0; st["turns"] += 1; st["model_sec"] += dt
        if err or not r:
            w({"type": "turn", "i": st["turns"], "error": err or f"bad response: {perr}"}); end = f"forced: model call failed: {(err or perr)[:200]}"; break
        u = r["usage"]; st["gen_tokens"] += u.get("completion_tokens") or 0; st["max_prompt"] = max(st["max_prompt"], u.get("prompt_tokens") or 0)
        calls = r["calls"]
        rec = {"type": "turn", "i": st["turns"], "sec": round(dt, 1), "usage": u, "finish_reason": r["finish_reason"], "content": r["content"],
               "reasoning": r.get("reasoning"), "tool_calls": [{"name": c["function"]["name"], "arguments": c["function"]["arguments"]} for c in calls], "results": []}
        amsg = {"role": "assistant", "content": r["content"] or ""}
        if calls:
            amsg["tool_calls"] = [{"id": c["id"] or f"call_{st['turns']}_{j}", "type": "function",
                                   "function": {"name": c["function"]["name"], "arguments": c["function"]["arguments"]}} for j, c in enumerate(calls)]
        messages.append(amsg)
        if not calls:
            st["no_call"] += 1; note = "Your reply contained no tool call. Call groups with all the groups."
            rec["note"] = note; messages.append({"role": "user", "content": note}); w(rec); continue
        for c in amsg["tool_calls"]:
            name, raw = c["function"]["name"], c["function"]["arguments"]
            try:
                args = json.loads(raw) if raw else {}
                assert isinstance(args, dict)
            except Exception as e:  # noqa: BLE001
                out = f"Error: could not parse the arguments as JSON ({e}). Call the tool again with valid JSON arguments."
            else:
                if name != "groups": out = f"Error: unknown tool '{name}'. Tools: groups."
                else:
                    errs = errors(args)
                    if errs:
                        st["rejected"] += 1; out = "Error: the groups were not recorded.\n- " + "\n- ".join(errs) + "\nExample: " + EXAMPLE
                    else:
                        result = args["groups"]; out = f"Recorded {len(result)} groups."; end = "recorded"
            rec["results"].append({"name": name, "shown": out}); messages.append({"role": "tool", "tool_call_id": c["id"], "content": out})
            if end: break
        w(rec)
    st["model_sec"] = round(st["model_sec"], 1)
    out = [{"failure": g["failure"], "notes": [NOTES[v - 1]["id"] for v in g["notes"]]} for g in (result or [])]
    w({"type": "end", "reason": end, "stats": st, "groups": out}); log.close()
    json.dump({"notes": [n["id"] for n in NOTES], "reason": end, "groups": out}, open(f"{a.home}/out/{a.tag}.groups.json", "w"), ensure_ascii=False, indent=1)
    print(json.dumps({"log": logp, "reason": end, "notes": N, "groups": len(out), **st}, ensure_ascii=False))


main()
