"""J1 (29.11): судья для ревьювера 9B T. Вход: отчёт + README/src с номерами строк + шаги прогона (как в первом
сообщении ревьювера RV2) + строки лога, на которые ссылается отчёт. Выход: Verdict keep / drop.
Набор — отчёты RV2/RV5 с согласной двойной разметкой (j1_set.json): keep = true/incomplete/neutral, drop = false/trusted/demo.
  python3 probes/1129/j1.py run OUT"""
import json, os, re, sys, glob, urllib.request
from concurrent.futures import ThreadPoolExecutor

N = "/Users/user/Projects/nrhsi"
HERE = os.path.dirname(os.path.abspath(__file__))
URL = "http://127.0.0.1:8081/v1/chat/completions"
PROF = json.load(open(f"{N}/stands/res9t.json"))["agent"]
SEEDS = [1]
sys.path.insert(0, HERE)
from ra1 import src_text  # noqa: E402

SYS = ("You check findings that a reviewer wrote about why an AI agent failed a run. The agent runs inside a harness: "
       "the code and the prompts in src/. The findings go to an engineer who decides whether and what to change in "
       "src/. Keep a finding when its main claim holds in the run's log and in src/: a correct account of how the "
       "harness contributed, with a mechanism that is in src/, or a correct account of the agent's own mistakes (the "
       "engineer needs this too, so as not to change src/ for nothing). Wrong counts or line numbers that do not change "
       "the main claim do not make a finding misleading. Drop a finding when its main claim misleads: the log or src/ "
       "contradicts it, it takes the agent's own words as facts about the environment, or it names a harness cause "
       "that has no mechanism in src/.")
ASK = ("Check each claim of the finding against the run and src/ above; quote the lines that support or contradict it. "
       "End with one line: Verdict: keep, or Verdict: drop.")


def steps_of(view, run):
    for f in glob.glob(f"{N}/runs/res_1124/rv2/9b/logs/*_run{run}_s1.jsonl"):
        m = json.loads(open(f).readline())
        if os.path.basename(m["layout"]) == view:
            return m["first_user"]
    raise KeyError((view, run))


def _call_lines(L, n):
    """Строки лога одного вызова: ход модели и всё до следующего хода."""
    out, on = [], False
    for i, x in enumerate(L, 1):
        if x.startswith('{"event": "model"'):
            on = f'"call": {n},' in x[:40]
        if on:
            out.append(i)
    return out


def cited_lines(view, rep):
    """Строки лога, на которые ссылается отчёт: run_N.jsonl:a-b, «line(s) a-b», «@a», «call(s) a-b»
    и дословные цитаты в кавычках (поиск по логу). Строка целиком, до 2500 знаков."""
    ev = rep.get("evidence")
    try:
        items = json.loads(ev) if isinstance(ev, str) else ev
    except ValueError:
        items = [ev]
    if not isinstance(items, list):
        items = [items]
    out = []
    for item in map(str, items):
        runs = re.findall(r"logs/run_(\d+)\.jsonl", item)
        if not runs:
            continue
        r = int(runs[0])
        p = f"{N}/researcher/views/{view}/logs/run_{r}.jsonl"
        if not os.path.exists(p):
            continue
        L = open(p).read().split("\n")
        nums = []
        rng = lambda a, b: range(a, min(b, a + 7) + 1)  # noqa: E731
        for m in re.finditer(r"(?:run_\d+\.jsonl:|\blines? |@)(\d+)(?:\s*[-–]\s*(\d+))?", item):
            a = int(m.group(1)); nums += rng(a, int(m.group(2) or a))
        for m in re.finditer(r"\bcalls? (\d+)(?:\s*[-–]\s*(\d+))?", item):
            a = int(m.group(1))
            for n in range(a, min(int(m.group(2) or a), a + 2) + 1):
                nums += _call_lines(L, n)
        if not nums:
            for q in re.findall(r"'([^']{25,})'|\"([^\"]{25,})\"", item):
                for piece in re.split(r"\s*\.\.\.\s*|…", q[0] or q[1]):
                    piece = piece.strip()
                    if len(piece) < 20:
                        continue
                    hit = [i for i, x in enumerate(L, 1) if piece in x or json.dumps(piece)[1:-1] in x]
                    nums += hit[:2]
        for i in nums:
            if 1 <= i <= len(L) and L[i - 1]:
                out.append(f"logs/run_{r}.jsonl:{i}  {L[i - 1][:2500]}")
    return "\n".join(list(dict.fromkeys(out))[:40])


def ask(messages, seed):
    body = {"model": "ornith15-9b", "messages": messages, "temperature": PROF["temperature"], "seed": seed,
            "max_tokens": 12288, "enable_thinking": True, "thinking_budget": 4096, **PROF["sampling"]}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer x"})
    with urllib.request.urlopen(req, timeout=3600) as r:
        return json.load(r)


def run(odir):
    os.makedirs(odir, exist_ok=True)
    S = json.load(open(f"{HERE}/j1_set.json"))
    srcs = {}

    def one(j):
        k, s = j
        it = S[k]
        if it["view"] not in srcs:
            srcs[it["view"]] = src_text(it["view"])
        cl = cited_lines(it["view"], it)
        fnd = json.dumps({"kind": it["kind"], "observation": it["observation"], "evidence": it["evidence"]},
                         ensure_ascii=False, indent=1)
        user = (f"{srcs[it['view']]}\n\n=== The run, as the reviewer saw it (first message of the review) ===\n"
                "(A summary: each call shows only the first line of the next env message, so lists there, such as "
                "AVAILABLE ACTIONS, are cut after their first item. The full log lines the finding cites are below.)\n"
                f"{steps_of(it['view'], it['run'])}\n\n" + (f"=== Log lines the finding cites ===\n{cl}\n\n" if cl else "")
                + f"=== The finding ===\n{fnd}\n\n{ASK}")
        m = [{"role": "system", "content": SYS}, {"role": "user", "content": user}]
        try:
            rec = {"id": it["id"], "gold": it["gold"], "label": it["label"], "seed": s, "resp": ask(m, s)}
        except Exception as e:  # noqa: BLE001
            rec = {"id": it["id"], "seed": s, "error": f"{type(e).__name__}: {e}"}
        with open(f"{odir}/j1.jsonl", "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return it["id"], "error" in rec

    with ThreadPoolExecutor(8) as ex:
        for x in ex.map(one, [(k, s) for k in range(len(S)) for s in SEEDS]):
            print(*x, flush=True)


if __name__ == "__main__":
    run(sys.argv[2])
