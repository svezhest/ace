"""Дерево v3 — первый пробный уровень (03.12, docs/tree-v3.md). Оркестратор поверх веток ролей, без их слияния:
ревьювер (драфтер, фильтр) — рабочая копия nrhsi-reviewer (reviewer), писатель с оценщиком —
nrhsi-writer (writer), замер — раннер бенча в nrhsi (как nrhsi/tree.py v1).

Раскрытие узла:
  провалов F -> ceil(F / 5) драфтеров по очереди; каждому — 5 проваленных прогонов, на которых меньше всего тикетов
  (равные — случайно); драфтер -> не больше одного черновика «что в логе» -> фильтр (видит черновик и все прогоны,
  других тикетов нет) -> тикет = формулировка + прогоны; без единого прогона — отсев [моё];
  тикет -> цепочка писателей до 3 (писатель k+1 — по итогу k без Ok, CH1) -> ребёнок на каждую Ok-правку.
Круг: пока на уровне меньше 4 узлов — все меряются и раскрываются; уровень с ≥ 4 не меряется, 4 узла идут в слияние
(слияния в коде нет — компонент не выбран: GM1 / «честный git»). Скор внутри круга не используется.
--until: expand — остановиться после раскрытия корня, до замера детей (первый пробный запуск: прочитать тикеты и правки);
level — ещё замерить детей уровня 1, если их меньше 4.

  python3 probes/1203/tree3.py appworld --out runs/tree3_1203 --until expand [--dry]
Состояние — OUT/tree.json; возобновляем: законченные сессии (строка end / summary) не повторяются."""
import argparse, concurrent.futures as CF, glob, json, math, os, random, re, shutil, subprocess, sys, threading, time
from collections import Counter

M = "/Users/user/Projects/nrhsi"
R = "/Users/user/Projects/nrhsi-reviewer"
W = "/Users/user/Projects/nrhsi-writer"
sys.path.insert(0, M)
sys.path.insert(0, f"{M}/tools")
from nrhsi import tree as T1   # noqa: E402  замер узла: раннер бенча, узел без комментариев, минимальный README
import make_start              # noqa: E402

SHORT = {"alfworld": "alf", "appworld": "app"}
HEAD = "Observation from a study of the agent's failed runs (references to logs/ point to the runs in logs/):\n\n"
K = 5
CHAIN = 3
LOCK = threading.Lock()


def log(msg):
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def runs_of(evidence):
    return sorted({int(n) for e in evidence for n in re.findall(r"logs/run_(\d+)\.jsonl", str(e))})


def ended(home, tag):
    """лог сессии ревьювера с записью end -> её принятые report по порядку; оборванную — удалить (будет заново)."""
    for p in glob.glob(f"{home}/logs/*_{tag}.jsonl"):
        ends = [json.loads(x) for x in open(p) if '"type": "end"' in x]
        if ends:
            return ends[-1].get("reports") or []
        os.remove(p)
    return None


def reviewer_role(a, script, home, tag, args):
    rep = ended(home, tag)
    if rep is None:
        os.makedirs(home, exist_ok=True)
        with open(f"{home}/{tag}.out", "w") as out:
            subprocess.run([sys.executable, f"{M}/probes/1203/{script}", "--home", home, "--tag", tag,
                            "--stand", a.rstand, *args], cwd=R, stdout=out, stderr=subprocess.STDOUT, check=True)
        rep = ended(home, tag)
    return rep[-1] if rep else None      # последний принятый report: модель после report проверяет и исправляет себя (03.12: f3, ticket3)


def text_file(path, rep):
    """черновик / тикет файлом: наблюдение + где в логах (формат входа писателя, typed_1111/in)."""
    ev = "\n".join(f"- {e}" for e in rep.get("evidence") or [])
    with open(path, "w") as f:
        f.write(HEAD + "## Observation (problem)\n" + rep["observation"].strip() + ("\n\nLogs:\n" + ev if ev else "") + "\n")
    return path


def ok_last(logp):
    rv = [json.loads(x) for x in open(logp) if '"type": "review"' in x]
    return bool(rv) and all(p.get("verdict") in ("Ok", "skip") for p in rv[-1]["parts"])


def chain(a, view, home, j, ticket):
    """цепочка писателей на тикет j -> diff последнего писателя с Ok или None."""
    prev = None
    os.makedirs(home, exist_ok=True)     # 03.12: без этого поток падал молча на open(.out) — исключение ждало в future
    for k in range(1, CHAIN + 1):
        tag = f"t{j}_w{k}"
        logp, diff = f"{home}/logs/{tag}.jsonl", f"{home}/out/{tag}.diff"
        if not (os.path.exists(logp) and '"type": "end"' in open(logp).read()):
            cmd = [sys.executable, f"{M}/probes/1202/chain_writer.py"]
            if prev:
                cmd += ["--prev-diff", prev[0], "--prev-log", prev[1]]
            cmd += ["--bench", SHORT[a.bench], "--view", view, "--input-text", ticket, "--tag", tag, "--home", home,
                    "--seed", "1", "--stand", a.wstand, "--lint", f"{M}/editor/lint", "--full-view", view]
            log(f"{tag} start")
            with open(f"{home}/{tag}.out", "w") as out:
                subprocess.run(cmd, cwd=W, stdout=out, stderr=subprocess.STDOUT)
        if not os.path.exists(logp) or '"type": "review"' not in open(logp).read():
            log(f"{tag}: нет вердикта — цепочка кончена")
            return None, k
        if ok_last(logp):
            log(f"{tag}: Ok")
            return diff, k
        log(f"{tag}: без Ok")
        prev = (diff, logp)
    return None, CHAIN


def make_child(view, diff, dest):
    if not os.path.isdir(f"{dest}/src"):
        tmp = dest + ".tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)
        shutil.copytree(f"{view}/src", f"{tmp}/src", ignore=shutil.ignore_patterns("__pycache__"))
        subprocess.run(["patch", "-p1", "-s"], input=open(diff).read(), text=True, cwd=tmp, check=True)
        os.replace(tmp, dest)
    return dest


def expand(a, tree, save, nid):
    """раскрытие узла: драфтеры -> фильтр -> тикеты -> цепочки писателей -> виды детей (не меряются здесь)."""
    node = tree["nodes"][nid]
    view = f"{a.out}/{nid}"
    ex = node.setdefault("expand", {"drafts": [], "tickets": [], "chains": {}})
    results = [json.loads(x) for x in open(f"{view}/logs/results.jsonl")]
    failed = [r["run"] for r in results if not r["ok"]]
    n_dr = math.ceil(len(failed) / K)
    log(f"{nid}: провалов {len(failed)} из {len(results)}, драфтеров {n_dr}")
    if a.dry:
        return []
    cover = Counter(n for t in ex["tickets"] for n in t["runs"])
    rh, wh = f"{a.out}/{nid}.review", f"{a.out}/{nid}.write"
    pool = CF.ThreadPoolExecutor(max_workers=a.writers)
    futs = {}

    def start_chain(j, t):
        futs[j] = pool.submit(chain, a, view, wh, j, t["file"])

    for j, t in enumerate(ex["tickets"]):                          # возобновление: цепочки уже найденных тикетов
        start_chain(j, t)
    for i in range(len(ex["drafts"]), n_dr):
        rng = random.Random(f"{a.seed}/{nid}/draft/{i}")
        pick = sorted(failed, key=lambda n: (cover[n], rng.random()))[:K]
        seed = a.seed * 1000 + i
        rep = reviewer_role(a, "drafter.py", rh, f"d{i}", ["--view", view, "--runs", ",".join(map(str, pick)),
                                                             "--seed", str(seed)])
        d = {"i": i, "runs": pick, "draft": None, "ticket": None}
        if rep:
            d["draft"] = text_file(f"{rh}/d{i}.txt", rep)
            frep = reviewer_role(a, "filter.py", rh, f"f{i}", ["--view", view, "--draft", d["draft"], "--seed", str(seed)])
            truns = runs_of(frep.get("evidence") or []) if frep else []
            if truns:
                t = {"draft": i, "runs": truns, "file": text_file(f"{rh}/ticket{len(ex['tickets'])}.txt", frep)}
                d["ticket"] = len(ex["tickets"])
                with LOCK:
                    ex["tickets"].append(t)
                cover.update(truns)
                start_chain(d["ticket"], t)
        log(f"{nid} d{i} {pick}: черновик {'есть' if d['draft'] else 'нет'}, тикет {d['ticket']}")
        with LOCK:
            ex["drafts"].append(d)
            save()
    kids = []
    for j in sorted(futs):
        diff, k = futs[j].result()
        with LOCK:
            ex["chains"][str(j)] = {"ok_diff": diff, "writers": k}
            save()
        if diff:
            kids.append((j, diff))
    pool.shutdown()
    children = []
    for j, diff in kids:
        cid = f"{nid}.{len(children)}"
        make_child(view, diff, f"{a.out}/{cid}.view")
        tree["nodes"][cid] = {"parent": nid, "level": node["level"] + 1, "ticket": j, "score": None}
        children.append(cid)
    save()
    return children


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bench", choices=sorted(SHORT))
    ap.add_argument("--out", required=True)
    ap.add_argument("--m", type=int, default=40)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--until", choices=["expand", "level"], default="expand")
    ap.add_argument("--stand", default="think9c7", help="профиль стенда для замера (исполнитель)")
    ap.add_argument("--rstand", default="res9t7", help="профиль ревьювера (драфтер, фильтр)")
    ap.add_argument("--wstand", default="think9c7", help="профиль писателя и оценщика")
    ap.add_argument("--workers", type=int, default=2, help="эпизодов замера параллельно")
    ap.add_argument("--writers", type=int, default=2, help="цепочек писателей параллельно")
    ap.add_argument("--root-view", help="готовый замеренный вид вместо замера корня (только для --dry)")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    a.out = os.path.realpath(a.out)
    a.bench_py = f"{M}/{a.bench}/.venv/bin/python"
    os.makedirs(a.out, exist_ok=True)
    path = f"{a.out}/tree.json"
    tree = json.load(open(path)) if os.path.exists(path) else {"nodes": {}}

    def save():
        json.dump(tree, open(path + ".tmp", "w"), indent=1)
        os.replace(path + ".tmp", path)

    gits = {d: subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=d, capture_output=True, text=True).stdout.strip()
            for d in (M, R, W)}
    tree.setdefault("starts", []).append({"time": time.strftime("%Y-%m-%d %H:%M"), "git": gits, "args": vars(a)})
    nodes = tree["nodes"]
    if "n0" not in nodes:
        if a.root_view:
            assert a.dry, "--root-view только для --dry: корень меряется на M свежих задачах"
            os.symlink(os.path.realpath(a.root_view), f"{a.out}/n0")
        else:
            if not os.path.isdir(f"{a.out}/start"):
                make_start.make_view(a.bench, f"{a.out}/start")
            log(f"n0: замер M={a.m}")
            nodes["n0"] = {"parent": None, "level": 0, "score": T1.measure(a, f"{a.out}/start", f"{a.out}/n0", a.seed * 100_000)}
        nodes.setdefault("n0", {"parent": None, "level": 0, "score": None})
        save()
    log(f"n0: скор {nodes['n0']['score']}")
    kids = [c for c, v in nodes.items() if v.get("parent") == "n0"] or expand(a, tree, save, "n0")
    log(f"n0: детей {len(kids)}")
    if a.until == "expand" or a.dry:
        return
    if len(kids) >= 4:
        log("уровень 1: ≥ 4 узлов — не меряются, нужно слияние (в коде нет) — стоп")
        return
    for c in kids:
        if nodes[c]["score"] is None:
            nodes[c]["score"] = T1.measure(a, f"{a.out}/{c}.view", f"{a.out}/{c}", a.seed * 100_000 + len(nodes) + int(c.split('.')[-1]))
            save()
            log(f"{c}: скор {nodes[c]['score']}")


if __name__ == "__main__":
    main()
