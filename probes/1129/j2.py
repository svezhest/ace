"""J2 (29.11): может ли 9B T из двух находок об одном прогоне выбрать более точную. Пары из j2_pairs.json
(согласная двойная разметка J1): true против false/trusted/demo (30) и true против incomplete (10).
Каждая пара — в двух порядках (смещение к позиции). Вход как у J1: src + шаги прогона + строки лога, на которые
ссылаются находки. python3 probes/1129/j2.py run OUT"""
import json, os, sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from j1 import ask, steps_of, cited_lines  # noqa: E402
from ra1 import src_text  # noqa: E402

SYS = ("You compare two findings that reviewers wrote about why an AI agent failed one run. The agent runs inside a "
       "harness: the code and the prompts in src/. An engineer will change src/ based on the finding you pick. The "
       "more accurate finding is the one whose statements hold in the run's log and in src/; a finding misleads when "
       "the log or src/ contradicts it, when it takes the agent's own words as facts about the environment, or when it "
       "names a harness mechanism that is not in src/.")
ASK = ("Check the claims of both findings against the run and src/ above; quote the lines that support or contradict "
       "them. End with one line: Better: A, or Better: B.")


def fnd(it):
    return json.dumps({"kind": it["kind"], "observation": it["observation"], "evidence": it["evidence"]},
                      ensure_ascii=False, indent=1)


def run(odir):
    os.makedirs(odir, exist_ok=True)
    items = {i["id"]: i for i in json.load(open(f"{HERE}/j1_all_reports.json"))}
    P = json.load(open(f"{HERE}/j2_pairs.json"))
    srcs = {}

    def one(j):
        k, order = j
        p = P[k]
        g, b = items[p["better"]], items[p["worse"]]
        A, B = (g, b) if order == "gb" else (b, g)
        v = p["view"]
        if v not in srcs:
            srcs[v] = src_text(v)
        cl = "\n".join(x for x in (cited_lines(v, A), cited_lines(v, B)) if x)
        user = (f"{srcs[v]}\n\n=== The run, as the reviewers saw it ===\n{steps_of(v, p['run'])}\n\n"
                + (f"=== Log lines the findings cite ===\n{cl}\n\n" if cl else "")
                + f"=== Finding A ===\n{fnd(A)}\n\n=== Finding B ===\n{fnd(B)}\n\n{ASK}")
        m = [{"role": "system", "content": SYS}, {"role": "user", "content": user}]
        rec = {"pair": k, "type": p["type"], "order": order, "gold": "A" if order == "gb" else "B"}
        try:
            rec["resp"] = ask(m, 1)
        except Exception as e:  # noqa: BLE001
            rec["error"] = f"{type(e).__name__}: {e}"
        with open(f"{odir}/j2.jsonl", "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return k, order, "error" in rec

    with ThreadPoolExecutor(8) as ex:
        for x in ex.map(one, [(k, o) for k in range(len(P)) for o in ("gb", "bg")]):
            print(*x, flush=True)


if __name__ == "__main__":
    run(sys.argv[2])
