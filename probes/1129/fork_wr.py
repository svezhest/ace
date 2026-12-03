"""BR3+ (29.11): развилка писателя 9B T на настоящих префиксах (runs/evw_1113, нить nrhsi-writer 87118a4): префикс до
конца хода, где модель впервые увидела отбивку с маркером; меняется только этот текст; один ход модели.
  python3 probes/1129/fork_wr.py build NAME        -> probes/1129/NAME_prefixes.json
  python3 probes/1129/fork_wr.py run NAME OUT [vars]"""
import json, glob, os, re, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
LOGS = "/Users/user/Projects/nrhsi/runs/evw_1113/logs"
URL = "http://127.0.0.1:8081/v1/chat/completions"
TAGS = ("q9c", "q9h", "h9t", "c9t")          # 9B T
SEEDS = [1, 2]


# ------------------------------------------------------------------ BR3: «already run»
def _ar_split(t):
    m = re.match(r"This command was already run at tool call (\d+), and no file has changed since, so it prints the "
                 r"same as there \(repeated below\)\. Running it again tells you nothing new: change the command, or go "
                 r"on from this output\.\n(.*)", t, re.S)
    return int(m.group(1)), m.group(2)


PROBES = {
    "ar": {"marker": "already run at tool call", "vars": {
        "W0": lambda t: t,
        "W1": lambda t: _ar_split(t)[1],                                                   # как будто исполнено снова
        "W2": lambda t: "Same output as tool call {} (no file has changed since):\n{}".format(*_ar_split(t)),
        "W3": lambda t: ("[the same command as tool call {}; no file has changed, so the output is the same]\n{}"
                         .format(*_ar_split(t))),
    }},
}


def rebuild(path, marker):
    rows = [json.loads(x) for x in open(path)]
    meta = rows[0]
    if meta.get("type") != "meta" or "system" not in meta:
        return None
    msgs = [{"role": "system", "content": meta["system"]}, {"role": "user", "content": meta["first_user"]}]
    for r in rows[1:]:
        if r["type"] == "note":
            msgs.append({"role": "user", "content": r["text"]})
            continue
        if r["type"] != "turn":
            continue
        calls = [{"id": f"call_{r['i']}_{j}", "type": "function",
                  "function": {"name": c["name"], "arguments": c["arguments"]}} for j, c in enumerate(r["tool_calls"])]
        a = {"role": "assistant", "content": r.get("content") or ""}
        if meta.get("think_history") and r.get("reasoning"):   # как turn.record: рассуждение — в историю
            a["reasoning_content"] = r["reasoning"]
        if calls:
            a["tool_calls"] = calls
        msgs.append(a)
        idx = []
        for c, res in zip(calls, r["results"]):
            if marker in str(res.get("shown", "")):
                idx.append(len(msgs))
            msgs.append({"role": "tool", "tool_call_id": c["id"], "content": res.get("shown", "")})
        if idx:
            nxt = next((x for x in rows if x.get("type") == "turn" and x["i"] > r["i"]), None)
            return msgs, idx, {"log": os.path.basename(path), "turn": r["i"],
                               "next_prompt_tokens": (nxt or {}).get("usage", {}).get("prompt_tokens"),
                               "next_calls": [(c["name"], c["arguments"][:200]) for c in (nxt or {}).get("tool_calls", [])],
                               "repeated_cmds": [json.loads(c["function"]["arguments"]).get("command") for c, res in
                                                 zip(calls, r["results"]) if marker in str(res.get("shown", ""))]}, meta
    return None


def samp(meta):
    ag = ((meta.get("stand") or {}).get("profile") or {}).get("agent") or {}
    return {"temperature": meta.get("temperature", ag.get("temperature")), **(meta.get("sampling") or ag.get("sampling") or {}),
            "thinking_budget": meta.get("think_budget") or ag.get("think_budget"),
            "max_tokens": (meta.get("limits") or {}).get("max_gen") or ag.get("max_tokens")}


def build(name):
    out = []
    for f in sorted(glob.glob(f"{LOGS}/*.jsonl")):
        if f.split("/")[-1].split("_")[1] not in TAGS:
            continue
        rb = rebuild(f, PROBES[name]["marker"])
        if rb:
            msgs, idx, info, meta = rb
            out.append({"info": info, "messages": msgs, "idx": idx, "tools": meta["tool_schemas"],
                        "sampling": samp(meta)})
    json.dump(out, open(f"{HERE}/{name}_prefixes.json", "w"), ensure_ascii=False)
    for p in out:
        print(p["info"]["log"], p["info"]["turn"], p["info"]["next_prompt_tokens"], p["info"]["repeated_cmds"],
              "| next:", p["info"]["next_calls"][:2])
    print(len(out), "prefixes")


def ask(messages, tools, sp, seed):
    body = {"model": "ornith15-9b", "messages": messages, "seed": seed, "tools": tools, "enable_thinking": True, **sp}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer x"})
    with urllib.request.urlopen(req, timeout=3600) as r:
        return json.load(r)


def run(name, odir, vars_=None):
    os.makedirs(odir, exist_ok=True)
    pre = json.load(open(f"{HERE}/{name}_prefixes.json"))
    V = PROBES[name]["vars"]
    jobs = [(v, k, s) for v in (vars_ or V) for k in range(len(pre)) for s in SEEDS]

    def one(j):
        v, k, s = j
        p = pre[k]
        m = [dict(x) for x in p["messages"]]
        for i in p["idx"]:
            m[i]["content"] = V[v](m[i]["content"])
        try:
            rec = {"var": v, "prefix": k, "seed": s, "log": p["info"]["log"], "resp": ask(m, p["tools"], p["sampling"], s)}
        except Exception as e:  # noqa: BLE001
            rec = {"var": v, "prefix": k, "seed": s, "error": f"{type(e).__name__}: {e}"}
        with open(f"{odir}/{v}.jsonl", "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return v, k, s, "error" in rec

    with ThreadPoolExecutor(6) as ex:
        for x in ex.map(one, jobs):
            print(*x, flush=True)


if __name__ == "__main__" and sys.argv[1] != "check":
    if sys.argv[1] == "build":
        build(sys.argv[2])
    else:
        run(sys.argv[2], sys.argv[3], sys.argv[4].split(",") if len(sys.argv) > 4 else None)


def check(name):
    pre = json.load(open(f"{HERE}/{name}_prefixes.json"))
    bad = 0
    for p in pre:
        sp = dict(p["sampling"], max_tokens=1)
        r = ask(p["messages"], p["tools"], sp, 1)
        ok = r["usage"]["prompt_tokens"] == p["info"]["next_prompt_tokens"]
        bad += not ok
        print(p["info"]["log"], r["usage"]["prompt_tokens"], p["info"]["next_prompt_tokens"], "ok" if ok else "MISMATCH", flush=True)
    return bad


if __name__ == "__main__" and sys.argv[1] == "check":
    sys.exit(1 if check(sys.argv[2]) else 0)
