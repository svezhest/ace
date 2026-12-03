"""Слияние двух принятых правок одной базы (02.12) — конвейер из проб SYN6, SYN7, SYN9.
  1. git merge-file по файлам src/ от общего предка + заслонённые прогоны (masked.py, без модели).
  2. Нет текстового конфликта и общих прогонов — механическое слияние; проверка: оценщик 3 раза (check3.py), Ok большинством.
     Общий прогон есть — сначала синтез; механическое — запасной итог, если его оценщик принял, а синтез нет.
  3. Иначе (или механическое не принято) — синтез участка одним вызовом 9B с контрпримерами (syn7_region.py), цепочка
     до 3 кругов; кандидат с Ok — снова оценщику 3 раза; до --chains цепочек, первая принятая — итог.
  4. Ничего не принято — слияния нет (итог «none»), правки остаются на своих ветках.
Запуск из nrhsi-writer: python3 THIS --a DIFF --b DIFF --obs-a F --obs-b F --bench app --view V --home H --stand think9c7
    [--chains 4]. Итог — H/merge.json и H/merged.diff."""
import argparse, json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.getcwd(), "probes", "1112"))
sys.path.insert(0, HERE)
import masked as MK   # noqa: E402

ap = argparse.ArgumentParser()
for k in ("--a", "--b", "--obs-a", "--obs-b", "--bench", "--view", "--home", "--stand"):
    ap.add_argument(k, required=True)
ap.add_argument("--chains", type=int, default=4)
ap.add_argument("--rounds", type=int, default=3)
S = ap.parse_args()
H = os.path.abspath(S.home)
os.makedirs(H, exist_ok=True)
VIEW = os.path.realpath(S.view)
LOG = open(f"{H}/merge.log", "a")


def say(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(map(str, a))
    print(line, flush=True)
    LOG.write(line + "\n"); LOG.flush()


def check3(tag, diff=None, file=None):
    args = [sys.executable, f"{HERE}/check3.py", "--view", VIEW, "--bench", S.bench, "--obs-a", S.obs_a, "--obs-b",
            S.obs_b, "--home", H, "--tag", tag, "--n", "3"]
    args += ["--diff", diff] if diff else ["--file", file]
    subprocess.run(args, check=True, capture_output=True, text=True)
    return json.load(open(f"{H}/out/{tag}.check3.json"))


def done(how, diff, extra):
    open(f"{H}/merged.diff", "w").write(diff)
    json.dump({"how": how, **extra}, open(f"{H}/merge.json", "w"), ensure_ascii=False, indent=1)
    say("итог:", how)
    sys.exit(0)


m = MK.analyse(S.bench, VIEW, S.a, S.b)
json.dump(m, open(f"{H}/masked.json", "w"), ensure_ascii=False, indent=1)
say("слияние git: конфликт", m["conflict_files"] or "нет", "| общие прогоны", [c["run"] for c in m["common"]] or "нет")
verdict, fallback = None, None
if not m["conflict_files"]:
    # механическое слияние как diff против вида: тот же merge, что в masked.versions
    import tempfile, shutil
    tmp = tempfile.mkdtemp(prefix="merge_")
    src, _ = MK.versions(VIEW, S.a, S.b, tmp)
    mdiff = subprocess.run(["diff", "-ruN", "-x", "__pycache__", f"{VIEW}/src", src["m"]], capture_output=True,
                           text=True).stdout.replace(f"{VIEW}/src", "a/src").replace(src["m"], "b/src")
    shutil.rmtree(tmp, ignore_errors=True)
    open(f"{H}/mech.diff", "w").write(mdiff)
    if not m["common"]:
        c = check3("mech", diff=f"{H}/mech.diff")
        say("механическое слияние: Ok", c["ok_votes"], "из 3")
        if c["majority_ok"]:
            done("mech", mdiff, {"votes": c["ok_votes"], "masked": m})
        verdict = next(x["text"] for x in c["checks"] if not x["ok"])
    else:
        c = check3("mech", diff=f"{H}/mech.diff")
        say("механическое слияние при общих прогонах: Ok", c["ok_votes"], "из 3")
        bad = [x["text"] for x in c["checks"] if not x["ok"]]
        # общий прогон = в нём правка одной версии не наступает (SafeMerge: конфликт) — сначала синтез;
        # механическое слияние — запасной итог, если синтез не принят, а его оценщик принял большинством
        if c["ok_votes"] == c["n"]:                 # 02.12 08:20 (p02): единогласно принятое — итог без синтеза
            done("mech", mdiff, {"votes": c["ok_votes"], "masked": m, "common_accepted": True})
        fallback = (mdiff, c["ok_votes"]) if c["majority_ok"] else None
        verdict = bad[0] if bad else None
if verdict:
    json.dump({"text": verdict}, open(f"{H}/mech_verdict.json", "w"), ensure_ascii=False)
for i in range(1, S.chains + 1):
    args = [sys.executable, f"{HERE}/syn7_region.py", "--a", S.a, "--b", S.b, "--obs-a", S.obs_a, "--obs-b", S.obs_b,
            "--diffs", "-", "--bench", S.bench, "--view", VIEW, "--home", H, "--stand", S.stand, "--chains", "1",
            "--first-chain", str(i), "--rounds", str(S.rounds), "--par", "1", "--tag", "syn"]
    if verdict:
        args += ["--verdict", f"{H}/mech_verdict.json"]
    p = subprocess.run(args, capture_output=True, text=True)
    last = [json.loads(l) for l in open(f"{H}/logs/syn_c{i}.jsonl")] if os.path.exists(f"{H}/logs/syn_c{i}.jsonl") else []
    ok = bool(last) and last[-1].get("result") == "ok"
    say(f"синтез, цепочка {i}: кругов {len(last)}, check", last[-1].get("result") if last else p.stderr[-300:])
    if not ok:
        continue
    c = check3(f"syn_c{i}_3", diff=f"{H}/out/syn_c{i}.diff")
    say(f"синтез, цепочка {i}: Ok", c["ok_votes"], "из 3")
    if c["majority_ok"]:
        done("syn7", open(f"{H}/out/syn_c{i}.diff").read(), {"chain": i, "rounds": len(last), "votes": c["ok_votes"],
                                                            "masked": m})
if fallback:
    done("mech-fallback", fallback[0], {"votes": fallback[1], "masked": m})
done("none", "", {"masked": m})
