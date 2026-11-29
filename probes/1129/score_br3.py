"""Счёт BR3: следующий ход писателя после сообщения о повторе. python3 probes/1129/score_br3.py runs/br3_1129 [--show VAR]"""
import json, glob, re, sys, collections
HERE = "/Users/user/Projects/nrhsi/probes/1129"
MIS = re.compile(r"cach|not (actually )?(been )?(re-?)?(run|execut)|didn'?t (actually )?(re-?)?run|wasn'?t (re-?)?run|skipp|"
                 r"stale|old output|previous output|blocked|refus", re.I)
pre = json.load(open(f"{HERE}/ar_prefixes.json"))
d = sys.argv[1]
show = sys.argv[3] if len(sys.argv) > 3 else None
for f in sorted(glob.glob(f"{d}/W*.jsonl")):
    v = f.split("/")[-1][:-6]
    C = collections.Counter(); n = 0
    for r in map(json.loads, open(f)):
        if "error" in r:
            C["error"] += 1; continue
        m = r["resp"]["choices"][0]["message"]; n += 1
        rep = pre[r["prefix"]]["info"]["repeated_cmds"]
        cmds = [json.loads(c["function"]["arguments"]).get("command") if c["function"]["name"] == "bash" else
                c["function"]["name"] for c in (m.get("tool_calls") or [])]
        same = any(c in rep for c in cmds)
        C["same"] += same
        t = (m.get("reasoning_content") or "") + " " + (m.get("content") or "")
        mis = MIS.search(t)
        C["mis_word"] += bool(mis)
        if v == show:
            print("-" * 70, r["prefix"], r["seed"], "SAME" if same else "", "MIS:" + mis.group(0) if mis else "")
            if mis:
                i = mis.start(); print("  ...", t[max(0, i - 300):i + 200].replace("\n", " "))
            print("  CALLS:", [str(c)[:120] for c in cmds])
    print(f"{v}: n={n} same_cmd={C['same']} mis_word={C['mis_word']} err={C['error']}")
