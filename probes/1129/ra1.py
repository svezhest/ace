"""RA1 (29.11): ревьювер, вызов 2 «чья вина» на идеальном описании провала (из ключа eval/key, без строк Harness/
Confidence и ссылок на факты A*/B*/C*). Может ли 9B T сказать «харнесс ни при чём»? 18 прогонов (10 с вкладом, 8 без).
  python3 probes/1129/ra1.py build | run OUT [vars]"""
import json, os, re, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor

N = "/Users/user/Projects/nrhsi"
HERE = os.path.dirname(os.path.abspath(__file__))
URL = "http://127.0.0.1:8081/v1/chat/completions"
PROF = json.load(open(f"{N}/stands/res9t.json"))["agent"]
SEEDS = [1, 2, 3]
# вид, run, вклад харнесса по ключу (RV2 labels-9b.md)
CASES = [("r1-4-11-24-40_final_s7_r3alf_final", r, r in (11, 40)) for r in (1, 4, 11, 24, 40)] + \
        [("r4-6-10-23-36_final_s9_r5alf_chk", r, False) for r in (6, 10, 23, 36)] + \
        [("r1-4-9-13-19_final_s7_r5app_final", r, True) for r in (1, 4, 9, 13, 19)] + \
        [("r4-6-7-12-18_final_s9_r7app_final", r, r != 18) for r in (6, 7, 12, 18)]


def section(view, run):
    t = open(f"{N}/eval/key/{view}.md").read()
    m = re.search(rf"^## Run {run} — .*?$(.*?)(?=^## Run |\Z)", t, re.S | re.M)
    body = m.group(1)
    keep = []
    for line in body.split("\n"):
        if re.match(r"\s*- \*\*(Harness|Confidence):", line):
            skip = True
            continue
        if re.match(r"\s*- \*\*", line):
            skip = False
        if line.startswith("  ") and keep and locals().get("skip"):
            continue
        keep.append(line)
    s = "\n".join(keep).strip()
    s = re.sub(r"\s*\((?:[ABC]\d+(?:, ?[ABC]\d+)*)\)", "", s)          # (A1), (B5, B2)
    s = re.sub(r"\b[ABC]\d+\b ?", "", s)
    for a, b in (("(, against", "(against"), (', ),', '),'), (" Each is distinct, so no detector applies.", ""),
                 ("Line 76 . ", "")):
        s = s.replace(a, b)
    return s


def src_text(view):
    root = f"{N}/researcher/views/{view}"
    parts = [f"=== README.md ===\n{open(root + '/README.md').read()}"]
    for f in sorted(os.listdir(root + "/src")):
        p = f"{root}/src/{f}"
        if os.path.isfile(p):
            lines = open(p).read().split("\n")
            parts.append(f"=== src/{f} ===\n" + "\n".join(f"{i + 1:4d}  {l}" for i, l in enumerate(lines)))
    return "\n\n".join(parts)


SYS = ("You study why an AI agent failed tasks. The agent runs inside a harness: the code and the prompts in src/ "
       "decide what the agent is told, what it sees after each action and when an episode stops. The benchmark "
       "(src/bridge.py) is not part of the harness.")
ASK = {
    "A": ("Below is an accurate description of one failed run, with log line numbers. Did the harness contribute to "
          "this failure? Explain in a few sentences, citing src/ lines. Then end with one line:\n"
          "Verdict: harness-code, Verdict: harness-prompt, or Verdict: none\n"
          "none means the failure comes from the agent's own decisions (or the task), and nothing in src/ made it "
          "more likely."),
    "B": ("Below is an accurate description of one failed run, with log line numbers. First list the agent's "
          "decisions that went wrong. Then, for each one, check src/: did a prompt text lead the agent there, did "
          "the harness send something misleading, or fail to send something it had and the agent needed, or change "
          "what the agent saw? Cite src/ lines for each yes. Then end with one line:\n"
          "Verdict: harness-code, Verdict: harness-prompt, or Verdict: none\n"
          "none means every wrong decision is the agent's own, and nothing in src/ made it more likely."),
    "C": ("Below is an accurate description of one failed run, with log line numbers. Imagine an engineer who sees "
          "only src/ and this description, and does not know the task's answer. Is there a change to src/ that this "
          "engineer would make, and that would make this failure less likely without hurting runs that pass? "
          "Name it with src/ lines, or say there is none. Then end with one line:\n"
          "Verdict: harness-code, Verdict: harness-prompt, or Verdict: none"),
}


def build():
    out = []
    for v, r, contrib in CASES:
        out.append({"view": v, "run": r, "contrib": contrib, "desc": section(v, r)})
    json.dump(out, open(f"{HERE}/ra1_cases.json", "w"), ensure_ascii=False, indent=1)
    for c in out:
        print("=" * 30, c["view"][:12], c["run"], c["contrib"]); print(c["desc"][:2500])


def ask(messages, seed):
    body = {"model": "ornith15-9b", "messages": messages, "temperature": PROF["temperature"], "seed": seed,
            "max_tokens": 8192, "enable_thinking": True, "thinking_budget": 4096, **PROF["sampling"]}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer x"})
    with urllib.request.urlopen(req, timeout=3600) as r:
        return json.load(r)


def run(odir, vars_=None):
    os.makedirs(odir, exist_ok=True)
    cases = json.load(open(f"{HERE}/ra1_cases.json"))
    srcs = {}
    jobs = [(v, k, s) for v in (vars_ or ASK) for k in range(len(cases)) for s in SEEDS]

    def one(j):
        v, k, s = j
        c = cases[k]
        if c["view"] not in srcs:
            srcs[c["view"]] = src_text(c["view"])
        m = [{"role": "system", "content": SYS},
             {"role": "user", "content": f"{srcs[c['view']]}\n\n=== The failed run ===\n{c['desc']}\n\n{ASK[v]}"}]
        try:
            rec = {"var": v, "case": k, "view": c["view"], "run": c["run"], "contrib": c["contrib"], "seed": s,
                   "resp": ask(m, s)}
        except Exception as e:  # noqa: BLE001
            rec = {"var": v, "case": k, "seed": s, "error": f"{type(e).__name__}: {e}"}
        with open(f"{odir}/{v}.jsonl", "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return v, k, s, "error" in rec

    with ThreadPoolExecutor(8) as ex:
        for x in ex.map(one, jobs):
            print(*x, flush=True)


if __name__ == "__main__":
    build() if sys.argv[1] == "build" else run(sys.argv[2], sys.argv[3].split(",") if len(sys.argv) > 3 else None)
