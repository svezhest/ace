"""Граф v3 (docs/tree-v3.md; собран 05.12 по решениям автора 02–05.12). Прежний граф (v1, выбор узла по скору) — в
истории git до этого коммита; пробный первый уровень v3 — probes/1203/tree3.py.

Оркестратор поверх ролей, каждая роль — отдельный процесс из своей рабочей копии:
  драфтер, фильтратор — probes/1204/drafter_multi2.py, filtrator.py; писатель с оценщиком — probes/1205/graph_writer.py;
  слияние — probes/1205/graph_merge.py; замер — раннер бенча. Все — из этого репозитория (до слияния веток ролей 05.12
  драфтер и фильтратор шли из копии probe/1204-DF-drafter-filter, писатель и слияние — из ветки writer).

Репозиторий графа OUT/repo (под git только src/): ветка develop — корень круга; тикет NN — ветка feature/ticket-NN от
ветки узла-родителя (develop или feature/ticket-PP), писатель начинает на ней, пока она пуста; правку с Ok оценщика
граф коммитит сам (сообщение — текст тикета) — это узел-ребёнок.

Раскрытие узла (узел замерен):
  до 3 драфтеров, каждому — один случайный проваленный прогон -> находки (прогон, событие, описание);
  находки в случайном порядке по одной: находка, чьи прогон и событие уже названы в тикете узла, пропускается
  (покрытие вместо группировки); иначе фильтратор -> тикет {description, runs: [{run, steps, explanation}]} или отказ;
  тикет -> цепочка писателей до 3 -> Ok -> ребёнок; два Ok — раскрытие узла закончено (остальные находки не идут
  никуда); ноль Ok — узел остаётся листом («мёртвая ветка»), граф идёт дальше.
Круг (автор 05.12 19:40: «продолжаем раскрывать, несмотря на мертвую ветку (лист)… собираем просто 4 узла какие попало.
главное чтобы никто не был прямым предком другому… если уже все листы остановились, не набрав 4, мы выходим из
дерева»; 19:55: «листьев, кажется, не станет больше 4 по логике»): листья круга — узлы без детей (мёртвые) и ещё не
раскрытые дети. Узлы раскрываются по одному, в порядке уровней; узел меряется перед своим раскрытием. Как только
листьев стало 4 — они сливаются в develop (нераскрытые среди них не меряются): первая ветка как есть, три следующие —
git merge и сессия 9B (она видит develop и эти 4 ветки). Слитый develop меряется — корень следующего круга.
Нераскрытых не осталось, а листьев меньше 4 — граф останавливается.
Перед каждым замером — очистка комментариев и докстрингов (коммит на ветке узла). Скор внутри круга ни на что не влияет.
Сбой роли (процесс упал, стенд не ответил, ошибка харнесса роли) — не результат: одна повторная попытка, затем граф
встаёт с причиной «сбой роли», состояние находки/тикета не меняется, и возобновление начинает с этой же сессии.

  python3 nrhsi/tree.py appworld --out runs/graph_1205_app [--m 40] [--cycles N] [--dry-plumbing]
Состояние — OUT/tree.json; журнал — stdout. Возобновление: законченные сессии (строка end) не повторяются.
OUT/STOP — новая сессия не стартует, граф выходит на ближайшей границе."""
import argparse, glob, json, os, random, shutil, subprocess, sys, time

M = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = D = M      # 05.12: ветки writer и probe/1204-DF-drafter-filter слиты в develop — все роли идут из этого репозитория
sys.path.insert(0, M)
sys.path.insert(0, f"{M}/tools")
from nrhsi import plain          # noqa: E402
import make_start                # noqa: E402

SHORT = {"alfworld": "alf", "appworld": "app"}
DRAFTERS = 3      # автор 04.12: «пусть ~3 драфтера берут по одной задаче»
CHAIN = 3         # цепочка писателей на тикет (CH1)
OKS = 2           # автор 05.12: «запускаем тикеты по очереди писателям пока не наберем 2 ок»
WIDTH = 4         # узлов в слияние
STRIP_MSG = "Comments and docstrings removed; the behaviour is the same"     # тот же текст — в probes/1205/graph_merge.py
GIT = ["git", "-c", "user.name=colleague", "-c", "user.email=colleague@example.org", "-c", "commit.gpgsign=false"]
GENV = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}


class Stop(Exception):
    pass


class RoleError(Exception):
    """сбой роли после повторной попытки: граф встаёт, состояние не тронуто — возобновление повторит эту сессию."""


# причины конца сессии, которые значат сбой стенда или кода роли, а не исход работы модели
BROKEN = ("forced: model call failed", "forced: bad API response", "forced: harness error", "forced: interrupted")


def broken(reason):
    return isinstance(reason, str) and reason.startswith(BROKEN)


def end_reason(logp):
    """причина конца сессии из её лога; None — записи end нет."""
    if not os.path.exists(logp):
        return None
    ends = [json.loads(x) for x in open(logp) if '"type": "end"' in x]
    return (ends[-1].get("reason") or "") if ends else None


def shelve(paths, attempt):
    """файлы сорванной сессии — в сторону (остаются для разбора), чтобы сессия пошла заново."""
    for p in paths:
        if os.path.exists(p):
            os.replace(p, f"{p}.broken{attempt}")


def log(msg):
    print(f"{time.strftime('%d.%m %H:%M:%S')} {msg}", flush=True)


def g(repo, *a, inp=None, ok=True):
    p = subprocess.run(GIT + list(a), cwd=repo, env=GENV, input=inp, text=True, capture_output=True)
    if p.returncode and ok:
        raise RuntimeError(f"git {' '.join(a)}: {p.stderr.strip()[:500]}")
    return p.stdout


def check_stop(a):
    if os.path.exists(f"{a.out}/STOP"):
        raise Stop("файл STOP")


# ---------- репозиторий графа

def repo_init(a):
    r = f"{a.out}/repo"
    if os.path.isdir(f"{r}/.git"):
        return r
    start = f"{a.out}/start"
    if not os.path.isdir(start):
        make_start.make_view(a.bench, start)
    shutil.rmtree(r, ignore_errors=True)
    os.makedirs(r)
    shutil.copytree(f"{start}/src", f"{r}/src", ignore=shutil.ignore_patterns("__pycache__"))
    g(r, "init", "-q", "-b", "develop")
    with open(f"{r}/.git/info/exclude", "a") as f:
        f.write("__pycache__/\n")
    g(r, "add", "-A")
    g(r, "commit", "-q", "-m", "The harness as it was")
    return r


def put_src(repo, branch, src):
    """ветка branch репозитория графа <- каталог src (файлы целиком); -> есть ли отличия от вершины (до коммита)."""
    g(repo, "checkout", "-q", "-f", branch)
    shutil.rmtree(f"{repo}/src")
    shutil.copytree(src, f"{repo}/src", ignore=shutil.ignore_patterns("__pycache__"))
    g(repo, "add", "-A")
    return bool(g(repo, "status", "--porcelain").strip())


def export_src(repo, rev, dest):
    """src/ коммита или ветки -> dest/src."""
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest)
    tar = subprocess.run(GIT + ["archive", rev, "src"], cwd=repo, env=GENV, capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", dest], input=tar, check=True)


def same_src(a_dir, b_dir):
    p = subprocess.run(["diff", "-r", "-q", "-x", "__pycache__", a_dir, b_dir], capture_output=True, text=True)
    return p.returncode == 0, p.stdout.strip()


# ---------- замер узла

def measure(a, tree, save, nid):
    """Очистка комментариев и докстрингов (коммит на ветке узла), замер M задач -> вид узла OUT/nodes/<nid>."""
    node = tree["nodes"][nid]
    view, pre = f"{a.out}/nodes/{nid}", f"{a.out}/nodes/{nid}.pre"
    repo = f"{a.out}/repo"
    if not os.path.exists(f"{view}/summary.json"):
        check_stop(a)
        export_src(repo, node["branch"], pre)
        left = plain.strip_dir(f"{pre}/src")
        if left:
            log(f"{nid}: ОШИБКА очистки комментариев — файлы оставлены как были: {left}")
        if put_src(repo, node["branch"], f"{pre}/src"):
            g(repo, "commit", "-q", "-m", STRIP_MSG)
            log(f"{nid}: комментарии и докстринги убраны — коммит на {node['branch']}")
        node["commit"] = g(repo, "rev-parse", "HEAD").strip()
        save()
        shutil.copy(f"{a.out}/start/README.md", f"{pre}/README.md")
        shutil.rmtree(view, ignore_errors=True)           # оборванный замер — заново (раннер не пишет в существующий)
        seed = a.seed * 100_000 + node["n"]               # свежие задачи на каждый замер
        log(f"{nid}: замер M={a.m}, seed {seed}")
        if a.dry_plumbing:
            fake_measure(a, pre, view, seed)
        else:
            with open(f"{a.out}/nodes/{nid}.measure.out", "w") as out:
                subprocess.run([f"{M}/{a.bench}/.venv/bin/python", f"{M}/{a.bench}/runner/run.py", "--view", pre, "--out", view,
                                "--tag", f"{a.name}_{nid}", "--split", "train", "--n", str(a.m),
                                "--seed", str(seed), "--workers", str(a.workers), "--stand", a.stand, "--no-publish"],
                               stdout=out, stderr=subprocess.STDOUT, check=True)
        with open(f"{view}/README.md", "w") as f:        # минимальный README: структура и формат логов
            f.write(plain.README[SHORT[a.bench]])
    s = json.load(open(f"{view}/summary.json"))
    export_src(repo, node["commit"], pre + ".check")
    same, diff = same_src(f"{view}/src", f"{pre}.check/src")
    shutil.rmtree(pre + ".check")
    if not same:
        raise RuntimeError(f"{nid}: src/ вида узла не совпадает с коммитом узла {node['commit'][:8]}: {diff[:300]}")
    node["score"], node["ok"], node["m"] = s["ok"] / s["n"], s["ok"], s["n"]
    save()
    log(f"{nid}: скор {s['ok']}/{s['n']}")
    return view


# ---------- роли

def session_done(logp):
    return os.path.exists(logp) and '"type": "end"' in open(logp).read()


def role(a, cwd, script, args, outp):
    check_stop(a)
    os.makedirs(os.path.dirname(outp), exist_ok=True)
    with open(outp, "w") as out:
        return subprocess.run([sys.executable, script, *args], cwd=cwd, stdout=out, stderr=subprocess.STDOUT).returncode


def drafter(a, view, home, tag, run, seed):
    """-> (находки [{event, description}], причина конца). Сессия не дала файла находок или сорвалась — RoleError."""
    outp, logp = f"{home}/out/{tag}.findings.json", f"{home}/logs/{tag}.jsonl"
    for attempt in (1, 2):
        if not (session_done(logp) and os.path.exists(outp)):
            if a.dry_plumbing:
                fake_drafter(view, home, tag, run)
            else:
                role(a, D, f"{M}/probes/1204/drafter_multi2.py", ["--view", view, "--run", str(run), "--tag", tag, "--home", home,
                                                                   "--seed", str(seed), "--stand", a.dstand], f"{home}/{tag}.out")
        d = json.load(open(outp)) if os.path.exists(outp) else None
        if d is not None and not broken(d.get("reason")):
            return d["findings"], d.get("reason")
        why = "нет файла находок" if d is None else d.get("reason")
        log(f"  ОШИБКА драфтер {tag}, попытка {attempt}: {why} — см. {home}/{tag}.out")
        shelve((outp, logp), attempt)
    raise RoleError(f"драфтер {tag}: {why}")


def filtrator(a, view, home, tag, finding_file, index, seed):
    """-> ("ticket", {description, runs}) | ("reject", текст) | ("error", причина)."""
    def end():
        for p in glob.glob(f"{home}/logs/*_{tag}.jsonl"):
            ends = [json.loads(x) for x in open(p) if '"type": "end"' in x]
            if ends:
                return ends[-1]
            os.remove(p)                                   # оборванная сессия — заново
        return None
    for attempt in (1, 2):
        e = end()
        if e is None:
            if a.dry_plumbing:
                fake_filtrator(view, home, tag, finding_file, index)
            else:
                role(a, D, f"{M}/probes/1204/filtrator.py", ["--view", view, "--finding", finding_file, "--index", str(index),
                                                              "--tag", tag, "--home", home, "--seed", str(seed),
                                                              "--stand", a.fstand], f"{home}/{tag}.out")
            e = end()
        if e is not None and not broken(e.get("reason")):
            break
        why = "нет записи end в логе" if e is None else e.get("reason")
        log(f"  ОШИБКА фильтратор {tag}, попытка {attempt}: {why} — см. {home}/{tag}.out")
        shelve(glob.glob(f"{home}/logs/*_{tag}.jsonl"), attempt)
    else:
        raise RoleError(f"фильтратор {tag}: {why}")
    reps = e.get("reports") or []
    if not reps:
        return "error", f"фильтратор кончил без тикета и без отказа ({e.get('reason')})"
    r = reps[-1]                                           # последний report заменяет прежние
    if "reject" in r:
        return "reject", r["reject"]
    try:
        t = {"description": r["description"].strip(),
             "runs": [{"run": int(x["run"]), "steps": [int(s) for s in x["steps"]], "explanation": x["explanation"].strip()}
                      for x in r["runs"]]}
        assert t["description"] and t["runs"] and all(x["steps"] and x["explanation"] for x in t["runs"])
    except Exception as ex:  # noqa: BLE001
        return "error", f"тикет не по форме: {type(ex).__name__} {ex}"
    return "ticket", t


def prompt_event(view, run):
    """номер события-промпта в прогоне (1) или None: промпт — одно событие на всё, что модель получила до первого ответа."""
    first = json.loads(open(f"{view}/logs/run_{run}.jsonl").readline())
    return first["n"] if first.get("event") == "prompt" else None


def covered(finding, tickets, view):
    """находка покрыта: в готовом тикете узла назван её прогон с её событием -> номер тикета или None.
    Находка в событии-промпте покрытой не считается [моё, 05.12]: промпт стал одним событием, и совпадение номера
    уже не значит «то же место» — две разные находки о промпте одного прогона иначе глушили бы друг друга."""
    if finding["event"] == prompt_event(view, finding["run"]):
        return None
    return next((t["n"] for t in tickets for x in t["ticket"]["runs"]
                 if x["run"] == finding["run"] and finding["event"] in x["steps"]), None)


def review_ok(logp):
    """последний вердикт оценщика: все части Ok или skip (как probes/1203/tree3.py: ok_last)."""
    rv = [json.loads(x) for x in open(logp) if '"type": "review"' in x]
    return bool(rv) and all(p.get("verdict") in ("Ok", "skip") for p in rv[-1]["parts"]) and \
        any(p.get("verdict") == "Ok" for p in rv[-1]["parts"])


def writers(a, view, home, n, ticket_file, branch):
    """цепочка писателей на тикет n -> (каталог src с правкой, принятой оценщиком, или None; сколько писателей; ошибки).
    Зерно звена k — seed + k − 1 (05.12, GR1: звено 2 после звена без правки получало тот же вход и то же зерно и
    повторяло первую сессию ход в ход — 20 ходов из 20 у graph_1205_app_t01_w2)."""
    prev, errs = None, []
    for k in range(1, CHAIN + 1):
        tag = f"{a.name}_t{n:02d}_w{k}"                     # имя графа в теге: оценщик кладёт свои файлы по тегу сессии
        logp, diff, summ = f"{home}/logs/{tag}.jsonl", f"{home}/out/{tag}.diff", f"{home}/out/{tag}.summary.json"
        seed = a.seed + k - 1                               # своё зерно у каждого звена цепочки
        for attempt in (1, 2):
            if not os.path.exists(summ):                    # сводка пишется последней: без неё сессия — заново
                shutil.rmtree(f"{home}/work/{tag}", ignore_errors=True)
                cmd = ["--repo", f"{a.out}/repo", "--branch", branch]
                if prev:
                    cmd += ["--prev-diff", prev[0], "--prev-log", prev[1]]
                cmd += ["--bench", SHORT[a.bench], "--view", view, "--full-view", view, "--ticket", ticket_file, "--tag", tag,
                        "--home", home, "--seed", str(seed), "--stand", a.wstand, "--lint", f"{M}/editor/lint"]
                log(f"  писатель {tag} на {branch}: старт")
                if a.dry_plumbing:
                    fake_writer(a, view, home, tag, n, k, seed)
                else:
                    role(a, W, f"{M}/probes/1205/graph_writer.py", cmd, f"{home}/{tag}.out")
            why = end_reason(logp) if os.path.exists(summ) else None
            if why is not None and not broken(why):
                break
            why = "нет сводки сессии" if why is None else why
            log(f"  ОШИБКА писатель {tag}, попытка {attempt}: {why} — см. {home}/{tag}.out")
            shelve((summ, logp, diff), attempt)
        else:
            raise RoleError(f"писатель {tag}: {why}")
        if '"type": "review"' not in open(logp).read():
            errs.append(f"{tag}: сессия кончилась без единого вердикта оценщика")
            log(f"  ОШИБКА {errs[-1]}")
            continue
        changed = bool(open(diff).read().strip())
        if review_ok(logp) and changed:
            log(f"  писатель {tag}: Ok оценщика")
            return f"{home}/work/{tag}/src", k, errs
        log(f"  писатель {tag}: без Ok" + ("" if changed else " (src/ без изменений)"))
        if changed:
            prev = (diff, logp)
    return None, CHAIN, errs


def ticket_message(ticket_file):
    """сообщение коммита — текст тикета, как его видели писатель и оценщик (код ветки writer), без заголовка раздела."""
    text = subprocess.run([sys.executable, "-c", "import json, sys\nfrom nrhsi.editor import inputs as IN\n"
                           "sys.stdout.write(IN.ticket_text(json.load(open(sys.argv[1]))))", ticket_file],
                          cwd=W, capture_output=True, text=True, check=True).stdout
    head = "## Observation\n"
    assert text.startswith(head), text[:80]
    return text[len(head):].strip() + "\n"


# ---------- раскрытие узла

def expand(a, tree, save, nid):
    """-> дети узла (id), не больше OKS."""
    node = tree["nodes"][nid]
    view = f"{a.out}/nodes/{nid}"
    repo = f"{a.out}/repo"
    ex = node.setdefault("expand", {"drafters": [], "findings": None, "done": False})
    kids = [c for c, v in tree["nodes"].items() if v.get("parent") == nid]
    if ex["done"]:
        return kids
    results = [json.loads(x) for x in open(f"{view}/logs/results.jsonl")]
    failed = sorted(r["run"] for r in results if not r["ok"])
    rh, wh = f"{a.out}/nodes/{nid}.review", f"{a.out}/nodes/{nid}.write"
    if ex["findings"] is None:
        runs = sorted(random.Random(f"{a.seed}/{nid}/drafters").sample(failed, min(DRAFTERS, len(failed))))
        log(f"{nid}: провалов {len(failed)} из {len(results)}; драфтеры на прогонах {runs}")
        fs, ex["drafters"] = [], []
        for r in runs:
            found, why = drafter(a, view, rh, f"d_{r}", r, a.seed)
            ex["drafters"].append({"run": r, "findings": len(found), "reason": why})
            fs += [{"run": r, "index": i, "event": f["event"], "description": f["description"], "state": None}
                   for i, f in enumerate(found, 1)]
            log(f"  драфтер d_{r}: находок {len(found)} ({why})")
        random.Random(f"{a.seed}/{nid}/order").shuffle(fs)       # автор 05.12: «порядок случаный да»
        ex["findings"] = fs
        save()
    tickets = [f for f in ex["findings"] if f.get("ticket")]     # тикеты узла
    for f in ex["findings"]:
        if len(kids) >= OKS:
            break
        if f["state"] is not None:
            continue
        name = f"{f['run']}#{f['index']}"
        if not f.get("ticket"):
            cov = covered(f, tickets, view)
            if cov is not None:
                f["state"], f["covered_by"] = "covered", cov
                log(f"{nid} находка {name} (событие {f['event']}): покрыта тикетом {cov:02d} — фильтратору не идёт")
                save()
                continue
            kind, val = filtrator(a, view, rh, f"f_{f['run']}_{f['index']}", f"{rh}/out/d_{f['run']}.findings.json",
                                  f["index"], a.seed)
            if kind != "ticket":
                f["state"], f["why"] = kind, val[:2000]
                log(f"{nid} находка {name}: фильтратор — {'отказ' if kind == 'reject' else 'ОШИБКА: ' + val[:200]}")
                save()
                continue
            tree["tickets"] += 1
            n = tree["tickets"]
            branch = f"feature/ticket-{n:02d}"
            os.makedirs(f"{a.out}/tickets", exist_ok=True)
            json.dump(val, open(f"{a.out}/tickets/ticket-{n:02d}.json", "w"), ensure_ascii=False, indent=1)
            g(repo, "branch", "-f", branch, node["commit"])      # ветка тикета: пока пустая, от замеренного коммита узла
            f["ticket"], f["n"], f["branch"] = val, n, branch
            tickets.append(f)
            log(f"{nid} находка {name}: тикет {n:02d}, прогоны {[x['run'] for x in val['runs']]}, ветка {branch}")
            save()
        n, branch = f["n"], f["branch"]
        tfile = f"{a.out}/tickets/ticket-{n:02d}.json"
        src, k, errs = writers(a, view, wh, n, tfile, branch)
        f["writers"], f["errors"] = k, errs
        if src is None:
            f["state"] = "no ok"
            g(repo, "checkout", "-q", "-f", node["branch"])
            g(repo, "branch", "-D", branch, ok=False)            # ветка без принятой правки — не узел (повтор при возобновлении — не ошибка)
            log(f"{nid} тикет {n:02d}: Ok нет после {k} писателей — ветка {branch} удалена")
            save()
            continue
        if put_src(repo, branch, src):
            g(repo, "commit", "-q", "-F", "-", inp=ticket_message(tfile))   # автор 05.12: коммит за писателя — автоматический
        elif g(repo, "rev-parse", branch).strip() == node["commit"]:
            raise RuntimeError(f"тикет {n:02d}: оценщик дал Ok, а src/ не отличается от родителя")
        cid = f"n{n:02d}"
        tree["nodes"][cid] = {"parent": nid, "branch": branch, "level": node["level"] + 1, "cycle": node["cycle"],
                              "ticket": n, "n": len(tree["nodes"]), "score": None,
                              "commit": g(repo, "rev-parse", "HEAD").strip()}
        f["state"] = "ok"
        kids.append(cid)
        log(f"{nid} тикет {n:02d}: правка принята, коммит на {branch} — узел {cid}")
        save()
    ex["done"] = True
    ex["left"] = sum(1 for f in ex["findings"] if f["state"] is None)
    save()
    log(f"{nid}: раскрыт — детей {len(kids)}, находок без движения {ex['left']} из {len(ex['findings'])}")
    return kids


# ---------- слияние

def merge(a, tree, save, level, cycle):
    """4 листа круга (level — все листья) -> develop: первая ветка как есть, остальные — git merge и сессия 9B.
    -> узел-корень следующего круга."""
    repo, nodes = f"{a.out}/repo", tree["nodes"]
    mg = tree["merges"].setdefault(str(cycle), {"picked": None, "done": [], "sessions": []})
    if mg["picked"] is None:
        rng = random.Random(f"{a.seed}/merge/{cycle}")                 # автор 05.12: «4 узла какие попало»
        pick = sorted(rng.sample(sorted(level), WIDTH), key=lambda c: nodes[c]["ticket"])
        mg["picked"] = pick
        save()
    pick = mg["picked"]
    branches = [nodes[c]["branch"] for c in pick]
    for x in branches:                                                 # «главное чтобы никто не был прямым предком другому»
        for y in branches:
            if x != y and subprocess.run(GIT + ["merge-base", "--is-ancestor", x, y], cwd=repo, env=GENV).returncode == 0 \
                    and not mg["done"]:
                raise RuntimeError(f"слияние: {x} — предок {y}")
    log(f"круг {cycle}: слияние {pick} (ветки {branches}); остальные листья выбрасываются: {[c for c in level if c not in pick]}")
    home = f"{a.out}/merge/c{cycle}"
    root_view = f"{a.out}/nodes/c{cycle}"
    for i, (c, b) in enumerate(zip(pick, branches)):
        if c in mg["done"]:
            continue
        g(repo, "checkout", "-q", "-f", "develop")
        if i == 0:
            g(repo, "merge", "-q", "--ff-only", b)                     # develop — предок ветки: слияния нет
            log(f"  {b} -> develop: перемотка (первая ветка)")
        else:
            tag = f"{a.name}_m{cycle}_{i}"
            logp, work = f"{home}/logs/{tag}.jsonl", f"{home}/work/{tag}"
            for attempt in (1, 2):
                if not session_done(logp):
                    shutil.rmtree(work, ignore_errors=True)
                    log(f"  слияние {tag}: {b} -> develop, сессия 9B")
                    args = ["--repo", repo, "--branch", b, "--visible", ",".join(branches), "--bench", SHORT[a.bench],
                            "--view", root_view, "--full-view", root_view, "--tag", tag, "--home", home, "--seed", str(a.seed),
                            "--stand", a.wstand, "--lint", f"{M}/editor/lint"]
                    if a.dry_plumbing:
                        fake_merge(a, home, tag, b, branches)
                    else:
                        role(a, W, f"{M}/probes/1205/graph_merge.py", args, f"{home}/{tag}.out")
                why = end_reason(logp)
                if why is not None and not broken(why):
                    break
                why = "нет записи end в логе" if why is None else why
                log(f"  ОШИБКА слияние {tag}, попытка {attempt}: {why} — см. {home}/{tag}.out")
                shelve((logp,), attempt)
            else:
                raise RoleError(f"слияние {tag}: {why}")
            marks = subprocess.run(["grep", "-rlE", "^(<<<<<<<|>>>>>>>) ", f"{work}/src"], capture_output=True, text=True).stdout.split()
            if os.path.exists(f"{work}/.git/MERGE_HEAD"):              # возобновление после коммита: коммитить уже нечего
                g(work, "add", "-A", "src")
                g(work, "commit", "-q", "-m", f"Merge branch '{b}' into develop")
            g(repo, "fetch", "-q", work, "develop")
            g(repo, "merge", "-q", "--ff-only", "FETCH_HEAD")
            mg["sessions"].append({"tag": tag, "branch": b, "conflict_markers_left": [os.path.relpath(m, work) for m in marks]})
            log(f"  слияние {tag}: закоммичено" + (f"; ОСТАЛИСЬ маркеры конфликта в {marks}" if marks else ""))
        mg["done"].append(c)
        save()
    for c in level:
        if c not in pick:                                              # автор 05.12: «остальные выбрасываем»
            g(repo, "branch", "-D", nodes[c]["branch"], ok=False)
            nodes[c]["dropped"] = True
    rid = f"c{cycle + 1}"
    nodes[rid] = {"parent": None, "merged": pick, "branch": "develop", "level": 0, "cycle": cycle + 1, "n": len(nodes),
                  "score": None}
    save()
    return rid


# ---------- заглушки ролей: проверка проводки и git без модели (--dry-plumbing)

def fake_measure(a, pre, view, seed):
    os.makedirs(f"{view}/logs")
    shutil.copytree(f"{pre}/src", f"{view}/src")
    rng = random.Random(seed)
    rows = [{"run": i, "ok": rng.random() < 0.5, "reason": "x"} for i in range(1, a.m + 1)]
    with open(f"{view}/logs/results.jsonl", "w") as f:
        f.write("".join(json.dumps(r) + "\n" for r in rows))
    for r in rows:                                       # журнал в форме раннера: событие 1 — промпт, последнее — конец
        with open(f"{view}/logs/run_{r['run']}.jsonl", "w") as f:
            f.write(json.dumps({"n": 1, "event": "prompt", "messages": []}) + "\n"
                    + json.dumps({"n": 2, "event": "bridge", "call": "end", "reason": "x"}) + "\n")
    json.dump({"ok": sum(r["ok"] for r in rows), "n": len(rows)}, open(f"{view}/summary.json", "w"))


def fake_drafter(view, home, tag, run):
    os.makedirs(f"{home}/out", exist_ok=True)
    os.makedirs(f"{home}/logs", exist_ok=True)
    json.dump({"run": run, "reason": "finish",
               "findings": [{"event": 4, "description": f"A in run {run}"}, {"event": 4, "description": "same place"},
                            {"event": 8, "description": "B"}, {"event": 9, "description": "C"}]},
              open(f"{home}/out/{tag}.findings.json", "w"))
    open(f"{home}/logs/{tag}.jsonl", "w").write('{"type": "end"}\n')


def fake_filtrator(view, home, tag, finding_file, index):
    os.makedirs(f"{home}/logs", exist_ok=True)
    d = json.load(open(finding_file))
    f = d["findings"][index - 1]
    rep = ({"reject": "not in the log"} if f["event"] == 9 else
           {"description": f"problem at {f['event']}", "runs": [{"run": d["run"], "steps": [f["event"]], "explanation": "shows here"}]})
    open(f"{home}/logs/x_{tag}.jsonl", "w").write(json.dumps({"type": "end", "reason": "finish", "reports": [rep]}) + "\n")


def fake_writer(a, view, home, tag, n, k, seed):
    for d in ("logs", "out", f"work/{tag}"):
        os.makedirs(f"{home}/{d}", exist_ok=True)
    shutil.rmtree(f"{home}/work/{tag}")
    shutil.copytree(f"{view}/src", f"{home}/work/{tag}/src")
    ok = (n + k) % 3 != 0
    p = sorted(x for x in glob.glob(f"{home}/work/{tag}/src/*.py") if not x.endswith("bridge.py"))[n % 2]
    open(p, "a").write(f"\n\ndef change_{n}_{k}():\n    # note\n    return {n}\n")
    open(f"{home}/out/{tag}.diff", "w").write("x\n")
    open(f"{home}/out/{tag}.summary.json", "w").write('{"editor": {"end": "finish"}}')
    open(f"{home}/logs/{tag}.jsonl", "w").write(
        json.dumps({"type": "review", "parts": [{"part": "code", "verdict": "Ok" if ok else "Failed"}]}) + "\n" + '{"type": "end"}\n')


def fake_merge(a, home, tag, b, branches):
    work = f"{home}/work/{tag}"
    os.makedirs(f"{home}/logs", exist_ok=True)
    os.makedirs(f"{home}/work", exist_ok=True)
    shutil.rmtree(work, ignore_errors=True)
    g(f"{home}/work", "clone", "-q", "--single-branch", "--branch", "develop", f"{a.out}/repo", work)
    g(work, "fetch", "-q", "origin", *[f"{x}:{x}" for x in branches])
    g(work, "merge", "--no-ff", "--no-commit", b, ok=False)
    for f in g(work, "diff", "--name-only", "--diff-filter=U").split():      # заглушка «разрешает» конфликт: обе стороны
        t = open(f"{work}/{f}").read()
        open(f"{work}/{f}", "w").write("\n".join(x for x in t.split("\n") if not x.startswith(("<<<<<<< ", "=======", ">>>>>>> "))))
    open(f"{home}/logs/{tag}.jsonl", "w").write('{"type": "end"}\n')


# ---------- граф

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bench", choices=sorted(SHORT))
    ap.add_argument("--out", required=True)
    ap.add_argument("--m", type=int, default=40)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--cycles", type=int, default=99, help="сколько кругов пройти (автор 05.12: «идти пока идется»)")
    ap.add_argument("--stand", default="think9c7", help="профиль стенда для замера (исполнитель)")
    ap.add_argument("--dstand", default="think9c7", help="профиль драфтера")
    ap.add_argument("--fstand", default="res9t7", help="профиль фильтратора")
    ap.add_argument("--wstand", default="think9c7", help="профиль писателя и слияния (оценщик — eval9m7, в коде писателя)")
    ap.add_argument("--workers", type=int, default=2, help="эпизодов замера параллельно")
    ap.add_argument("--dry-plumbing", action="store_true", help="роли и замер — заглушки: проверка проводки и git без модели")
    a = ap.parse_args()
    a.out = os.path.realpath(a.out)
    a.name = os.path.basename(a.out)
    os.makedirs(f"{a.out}/nodes", exist_ok=True)
    path = f"{a.out}/tree.json"
    tree = json.load(open(path)) if os.path.exists(path) else {"nodes": {}, "tickets": 0, "merges": {}, "end": None}

    def save():
        json.dump(tree, open(path + ".tmp", "w"), indent=1, ensure_ascii=False)
        os.replace(path + ".tmp", path)

    gits = {d: subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=d, capture_output=True, text=True).stdout.strip()
            for d in (M, W, D)}
    tree.setdefault("starts", []).append({"time": time.strftime("%Y-%m-%d %H:%M"), "git": gits, "args": vars(a)})
    tree["end"] = None
    nodes = tree["nodes"]
    repo_init(a)
    if "c1" not in nodes:
        nodes["c1"] = {"parent": None, "branch": "develop", "level": 0, "cycle": 1, "n": 0, "score": None}
    save()
    log(f"граф {a.bench}: старт, коды ролей {gits}")
    try:
        cycle = max(v["cycle"] for v in nodes.values())
        while True:
            root = f"c{cycle}"
            measure(a, tree, save, root)
            if cycle > a.cycles:
                raise Stop(f"пройдено кругов: {a.cycles}")
            # листья круга: нераскрытые узлы (live, очередь по уровням) и узлы без детей (dead, «мёртвые ветки»).
            # Автор 05.12 19:55: «листьев, кажется, не станет больше 4 по логике» — проверка после каждого узла, а не
            # после уровня: раскрытие узла меняет число листьев не больше чем на +1, так что их становится ровно 4,
            # лишних узлов нет. Узел меряется прямо перед своим раскрытием.
            live, dead = [root], []
            while len(dead) + len(live) < WIDTH:
                if not live:
                    raise Stop(f"все листья остановились, не набрав {WIDTH}: {dead} — выходим из графа")
                n = live.pop(0)
                measure(a, tree, save, n)
                ks = expand(a, tree, save, n)
                if ks:
                    live += ks
                else:
                    dead.append(n)
                    log(f"{n}: ни одной правки с Ok — лист")
            merge(a, tree, save, dead + live, cycle)
            cycle += 1
    except Stop as e:
        tree["end"] = str(e)
        save()
        log(f"СТОП: {e}")
    except RoleError as e:
        tree["end"] = f"сбой роли: {e}"
        save()
        log(f"СТОП: сбой роли — {e}; состояние не тронуто, возобновление повторит эту сессию")
        sys.exit(3)
    except BaseException as e:
        tree["end"] = f"ошибка: {type(e).__name__}: {e}"[:500]
        save()
        log(f"ОШИБКА графа: {type(e).__name__}: {e}")
        raise


if __name__ == "__main__":
    main()
