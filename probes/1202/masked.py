"""SYN6 (02.12): заслонённые прогоны пары правок — без модели.
Replay записанных прогонов (как у оценщика: EI.events, после промпта) на трёх версиях: a, b и механическом слиянии.
Общий прогон — где от лога расходятся и a, и b. В нём слияние идёт как одна из них (первое расхождение раньше),
правка другой в этом прогоне не наступает — по определению SafeMerge (Sousa et al., 2018) это конфликт.
Запуск из nrhsi-writer: python3 THIS --view runs/full_1112/app_r1 --bench app --a DIFF --b DIFF [--json OUT]."""
import argparse, json, os, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.getcwd(), "probes", "1112"))
import ev_input as EI  # noqa: E402


def versions(view, da, db, tmp):
    """-> {"a": src, "b": src, "m": src, "o": src}: пути к копиям src/; m — git merge-file по файлам."""
    out = {"o": f"{view}/src"}
    for k, d in (("a", da), ("b", db)):
        shutil.copytree(f"{view}/src", f"{tmp}/{k}/src", ignore=shutil.ignore_patterns("__pycache__"))
        subprocess.run(["patch", "-p1", "-s"], input=open(d).read(), text=True, cwd=f"{tmp}/{k}", check=True)
        out[k] = f"{tmp}/{k}/src"
    shutil.copytree(f"{tmp}/a/src", f"{tmp}/m/src")
    conf = {}
    for f in sorted(os.listdir(f"{tmp}/a/src")):
        if f == "__pycache__":
            continue
        p = subprocess.run(["git", "merge-file", "-p", "-L", "a", "-L", "original", "-L", "b", f"{tmp}/a/src/{f}",
                            f"{view}/src/{f}", f"{tmp}/b/src/{f}"], capture_output=True)
        open(f"{tmp}/m/src/{f}", "wb").write(p.stdout)
        if p.returncode:
            conf[f] = p.returncode
    out["m"] = f"{tmp}/m/src"
    return out, conf


def step(d):
    """место расхождения -> номер шага, после которого (как в «diverges … after step K» у оценщика)."""
    return (d["call"] - 1) if d["kind"] == "model" else (d["call"] or 0)


def analyse(bench, view, da, db, extra=None):
    """-> dict: div по версиям, общие прогоны и чья правка в них наступает в слиянии. extra = {имя: src} — ещё версии."""
    tmp = tempfile.mkdtemp(prefix="masked_")
    try:
        src, conf = versions(view, da, db, tmp)
        src.update(extra or {})
        if conf:                                     # слияние с маркерами конфликта git — не исполняется
            del src["m"]
        ev = {k: EI.events(bench, s, f"{view}/logs", past_prompt=True) for k, s in src.items() if k != "o"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    div = {k: {r: d for r, d in e["div"].items() if d} for k, e in ev.items()}
    common = sorted(set(div["a"]) & set(div["b"]), key=int)
    rows = []
    for r in common:
        sa, sb = step(div["a"][r]), step(div["b"][r])
        row = {"run": r, "a": sa, "b": sb, "a_text": div["a"][r]["text"], "b_text": div["b"][r]["text"]}
        for k in div:
            if k in ("a", "b"):
                continue
            d = div[k].get(r)
            row[k] = None if d is None else step(d)
            row[k + "_as"] = ("a" if d and d["text"] == div["a"][r]["text"] and step(d) == sa else
                              "b" if d and d["text"] == div["b"][r]["text"] and step(d) == sb else
                              "log" if d is None else "own")
        rows.append(row)
    only = {k: sorted(set(div[k]) - set(common), key=int) for k in ("a", "b")}
    return {"conflict_files": conf, "only_a": only["a"], "only_b": only["b"], "common": rows,
            "div": {k: {r: {"step": step(d), "text": d["text"]} for r, d in v.items()} for k, v in div.items()},
            "ok": {r: v for r, v in ev["a"]["ok"].items()}}


def text(res):
    """Описание для писателя: что видно буквально, без толкования."""
    if not res["common"]:
        return "No recorded run is changed by both a and b."
    if res["conflict_files"]:
        return "\n".join(f"Run {c['run']} is changed by both versions: version a goes differently from the log after "
                         f"step {c['a']}, version b after step {c['b']}." for c in res["common"])
    out = []
    for c in res["common"]:
        first = "a" if c["a"] < c["b"] else "b" if c["b"] < c["a"] else None
        s = (f"Run {c['run']} is changed by both versions: version a goes differently from the log after step {c['a']}, "
             f"version b after step {c['b']}.")
        if first and c.get("m_as") == first:
            other = "b" if first == "a" else "a"
            s += (f" The merged src/ goes like version {first} after step {c[first]}, so in this run the change of "
                  f"version {other} (after step {c[other]}) is never reached.")
        out.append(s)
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--view", required=True)
    ap.add_argument("--bench", required=True)
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--json")
    S = ap.parse_args()
    res = analyse(S.bench, os.path.realpath(S.view), os.path.abspath(S.a), os.path.abspath(S.b))
    if S.json:
        json.dump(res, open(S.json, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: res[k] for k in ("conflict_files", "only_a", "only_b")}))
    for c in res["common"]:
        print(json.dumps(c, ensure_ascii=False)[:400])
    print(text(res))
