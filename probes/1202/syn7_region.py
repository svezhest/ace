"""SYN7 (02.12): синтез без агентской сессии — эскиз и контрпримеры (CEGIS-ремонт, Orvalho et al., AAAI 2025).
Участок — функции файла, которые меняют и a, и b (ast по hunk'ам). Один вызов 9B (профиль стенда, как оценщик-9B:
ev_judge.call) получает оба наблюдения, функцию в исходнике, в a, в b и в механическом слиянии, заслонённые прогоны
(masked.py) и — по --verdict — ответ оценщика на слияние; пишет функцию целиком одним ```python блоком. Функция
вставляется в слияние, check — оценщик (Haiku, оба наблюдения). При Failed — следующий вызов: то же + своя прошлая
функция + ответ оценщика (только последний круг). Цепочек --chains, кругов --rounds.
Запуск из nrhsi-writer: python3 THIS --a TAG --b TAG --obs-a F --obs-b F --diffs DIR --bench app --view V --home H
    --stand think9c7 [--verdict mech.check.json] [--chains 8 --rounds 3 --par 2]."""
import argparse, ast, concurrent.futures as CF, json, os, re, shutil, subprocess, sys, tempfile, time
sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "probes", "1112"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nrhsi.editor import cfg as C, work as WK, review as RV   # noqa: E402
import ev_judge as EJ   # noqa: E402
import masked as MK   # noqa: E402

ap = argparse.ArgumentParser()
for k in ("--a", "--b", "--obs-a", "--obs-b", "--diffs", "--bench", "--view", "--home", "--stand"):
    ap.add_argument(k, required=True)
ap.add_argument("--verdict")
ap.add_argument("--masked", action="store_true")   # 02.12: текст детектора модели не даём (автор: ложная уверенность; толкал править a)
ap.add_argument("--chains", type=int, default=8)
ap.add_argument("--first-chain", type=int, default=1)
ap.add_argument("--rounds", type=int, default=3)
ap.add_argument("--par", type=int, default=2)
ap.add_argument("--tag", default="syn7")
S = ap.parse_args()
VIEW = os.path.realpath(S.view)
C.HERE, C.BENCH = os.path.abspath(S.home), S.bench
C.VIEWS[S.bench] = VIEW
os.makedirs(f"{C.HERE}/out", exist_ok=True)
PROF = json.load(open(f"stands/{S.stand}.json"))
PROF["agent"]["max_tokens"] = 16384   # 02.12: мысль всегда упирается в бюджет 4096 и продолжается в ответе; 8192 резал 3 из 11
DA, DB = (t if t.endswith(".diff") else f"{S.diffs}/{t}.diff" for t in (S.a, S.b))   # путь к .diff или тег в --diffs
HEAD_AB = ("Two observations. src/ as a whole is meant to fix both; one part of the change (the code or the prompt) "
           "may fix only one of them.")
SYSTEM = ("You change the harness of an LLM agent: the Python code that runs the agent's episodes and the prompt it "
          "gives the model. Answer with the code asked for.")


TAIL = "Change src/ with edit where the reviewer points, then call check again."


def plain(text):
    """ответ оценщика без последней строки для писателя-агента (здесь edit и check нет)."""
    return text.replace(TAIL, "").strip()


def obs_text(p):
    return RV._obs(p).strip()


def obs_file():
    p = f"{C.HERE}/obs_ab.txt"
    open(p, "w").write(HEAD_AB + "\n\n# Observation 1\n\n" + obs_text(S.obs_a) + "\n\n# Observation 2\n\n"
                       + obs_text(S.obs_b) + "\n")
    return p


def hunks(diff, fname):
    """строки нового файла, задетые diff'ом (по заголовкам @@)."""
    out, cur = set(), None
    for line in open(diff):
        if line.startswith("+++ "):
            cur = line.split()[1][2:]
        m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", line)
        if m and cur == f"src/{fname}":
            s, n = int(m.group(1)), int(m.group(2) or 1)
            out |= set(range(s, s + n))
    return out


def funcs(text, lines):
    """имена функций верхнего уровня, задетых строками lines."""
    return {n.name for n in ast.parse(text).body if isinstance(n, ast.FunctionDef)
            and lines & set(range(n.lineno, n.end_lineno + 1))}


MARK = ("<<<<<<<", "=======", ">>>>>>>", "|||||||")


def spans(text, name):
    """все определения name верхнего уровня (02.12 12:00, p11: чистое слияние git дало две def on_before_action —
    вторая заслоняет первую; показываем и заменяем все)."""
    ln = text.split("\n")
    return [sp for sp in (span(text, name, i) for i, l in enumerate(ln) if re.match(rf"def {name}\b", l)) if sp]


def span(text, name, s=None):
    """строки [s, e) функции верхнего уровня name — по тексту (слияние с маркерами конфликта не разбирается ast)."""
    ln = text.split("\n")
    if s is None:
        s = next((i for i, l in enumerate(ln) if re.match(rf"def {name}\b", l)), None)
    if s is None:
        return None
    while s > 0 and ln[s - 1].startswith("@"):
        s -= 1
    e = s + 1
    while e < len(ln) and not (ln[e] and not ln[e][0].isspace() and not ln[e].startswith(MARK)
                               and not ln[e].startswith(")")):
        e += 1
    while e > s + 1 and not ln[e - 1].strip():
        e -= 1
    return s, e


def func_src(text, name):
    ln = text.split("\n")
    sps = spans(text, name)
    return None if not sps else "\n\n".join("\n".join(ln[a:b]) for a, b in sps)


def splice(text, names, block):
    """заменить функции names в text на block (первая по порядку — на месте, остальные убрать)."""
    ln = text.split("\n")
    names = set(names) | set(re.findall(r"^def (\w+)", block, flags=re.M))   # 12:41, p11 c3: помощник из блока
    sps = sorted({sp for n in names for sp in spans(text, n)})                # с именем старого — заменить, не дублировать
    for i, (s, e) in enumerate(reversed(sps)):
        ln[s:e] = block.rstrip("\n").split("\n") if i == len(sps) - 1 else []
    return "\n".join(ln)


# версии: o, a, b, m
TMP = tempfile.mkdtemp(prefix="syn7_")
SRC, CONF = MK.versions(VIEW, DA, DB, TMP)
FILES = {}
for f in sorted(os.listdir(SRC["o"])):
    if not f.endswith(".py"):
        continue
    t = {k: open(f"{SRC[k]}/{f}").read() for k in "oabm"}
    if t["a"] == t["o"] or t["b"] == t["o"]:
        continue
    fa, fb = funcs(t["a"], hunks(DA, f)), funcs(t["b"], hunks(DB, f))
    names = sorted(fa & fb) or sorted(fa | fb)
    FILES[f] = (names, t)
assert FILES, "нет файла .py, который меняют обе версии"
MASK = MK.analyse(S.bench, VIEW, DA, DB)
MASK_TEXT = MK.text(MASK)
VERDICT = plain(json.load(open(S.verdict))["text"]) if S.verdict else None


def show(name, t, k):
    return f"```python\n{func_src(t[k], name)}\n```"


def first():
    parts = ["Two colleagues each studied one failed run of the agent and each changed the harness for their "
             "observation, independently, starting from the same original src/. Both changes were accepted by the "
             "reviewer on their own observation.",
             f"## Observation for version a\n{obs_text(S.obs_a)}", f"## Observation for version b\n{obs_text(S.obs_b)}"]
    for f, (names, t) in FILES.items():
        for n in names:
            parts += [f"## `{n}` in src/{f}: the original\n" + show(n, t, "o"),
                      f"## `{n}` in version a\n" + show(n, t, "a"), f"## `{n}` in version b\n" + show(n, t, "b"),
                      (f"## `{n}` with a and b merged line by line" + (" (git could not merge the lines both changed: they are "
                       "between conflict markers <<<<<<< a, =======, >>>>>>> b)" if f in CONF else "")
                       + (f" (here src/{f} defines `{n}` {len(spans(t['m'], n))} times; Python uses the last definition)"
                          if len(spans(t["m"], n)) > 1 else "") + "\n" + show(n, t, "m"))]
    if S.masked:
        parts.append("## Where the two versions meet in the recorded runs\n" + MASK_TEXT)
    if VERDICT:
        parts.append("## The reviewer's answer on the merged src/\n" + VERDICT)
    what = " and ".join(f"`{n}`" for f, (ns, _) in FILES.items() for n in ns)
    f0 = next(iter(FILES))
    parts.append(f"Write {what} of src/{f0} in full, in one ```python block (new helper functions, if you need them, "
                 "go in the same block before it), so that the harness does, for each observation, what its version "
                 "does: where a and b get in each other's way, keep one way that works for both. The reviewer will "
                 "check src/ against both observations.")
    return "\n\n".join(parts)


FIRST = first()


def block(content):
    """последний блок ```python … ``` по строкам-заборам (``` внутри строк кода харнесса — не забор)."""
    t = re.sub(r"<think>.*?</think>", "", content or "", flags=re.S)
    blocks, cur = [], None
    for line in t.split("\n"):
        if cur is None and line.strip() == "```python":
            cur = []
        elif cur is not None and line.strip() == "```":
            blocks.append("\n".join(cur) + "\n")
            cur = None
        elif cur is not None:
            cur.append(line)
    names = [n for _, (ns, _) in FILES.items() for n in ns]
    full = [b for b in blocks if all(re.search(rf"^def {n}\(", b, flags=re.M) for n in names)]
    return full[-1] if full else None            # блок без нужной функции целиком (набросок, помощник) — не ответ


def chain(i):
    try:
        return _chain(i)
    except Exception as e:                       # одна цепочка не роняет остальные
        return i, 0, f"error {type(e).__name__}: {e}"


def _chain(i):
    tag = f"{S.tag}_c{i}"
    root = WK.build_work(S.bench, tag)
    for f in os.listdir(SRC["m"]):
        if f != "__pycache__":
            shutil.copy(f"{SRC['m']}/{f}", f"{root}/src/{f}")
    log = open(f"{C.HERE}/logs/{tag}.jsonl", "a")
    w = lambda r: (log.write(json.dumps(r, ensure_ascii=False) + "\n"), log.flush())
    prev, ok = None, False
    for k in range(1, S.rounds + 1):
        user = FIRST if prev is None else FIRST + "\n\n## Your previous answer\n```python\n" + prev[0] + "\n```\n\n" + prev[1]
        t0 = time.time()
        r = EJ.call(PROF, SYSTEM, user, 1000 * i + k)
        msg = r["choices"][0]["message"]
        code = block(msg.get("content"))
        rec = {"type": "call", "chain": i, "round": k, "sec": round(time.time() - t0, 1), "usage": r.get("usage"),
               "user": user, "content": msg.get("content"), "reasoning": msg.get("reasoning_content")}
        if code is None:
            rec["result"] = "no block"
            w(rec)
            want = " and ".join(f"`def {n}(`" for _, (ns, _) in FILES.items() for n in ns)
            prev = ("# (no complete function)", f"Your answer had no ```python block with {want} in full. Write it in "
                    "full in one ```python block.")
            continue
        f0, (names, t) = next(iter(FILES.items()))
        try:
            ast.parse(code)
            new = splice(open(f"{root}/src/{f0}").read() if k > 1 else t["m"], names, code)
            ast.parse(new)
        except SyntaxError as e:
            rec["result"] = f"syntax: {e}"
            w(rec)
            where = f'  File "<your block>", line {e.lineno}\n    {(e.text or "").strip()}\n' if e.text else ""
            prev = (code, f"This code does not parse:\n```\n{where}{type(e).__name__}: {e.msg}\n```\n"  # 13:22, p11b c1
                    "Write it again in full.")
            continue
        open(f"{root}/src/{f0}", "w").write(new)
        C.REVIEW_OBS = obs_file()

        class Run:
            pass
        run = Run(); run.root, run.st = root, {"tool_calls": 100 * i + k}
        try:
            ok, text, rv = RV.review(run)
        except IndexError:                       # replay упал на этом src/: вывода нет — показать модели конец трассировки
            p = subprocess.run([sys.executable, "-c", MK.EI.EVENTS, os.path.join(MK.EI.ROOT, "editor"), S.bench,
                                f"{root}/src", f"{VIEW}/logs", "1"], capture_output=True, text=True, timeout=900)
            tail = "\n".join(p.stderr.strip().splitlines()[-8:])
            ok, rv = False, {"parts": [{"part": "replay", "verdict": "crash", "content": tail}]}
            text = ("Replaying the recorded runs on src/ with this answer crashed: the harness raised an error. The "
                    f"end of the traceback:\n```\n{tail}\n```")
        rec.update(result="ok" if ok else "failed", verdict_text=text, review=rv, diff=WK.diff_src(S.bench, root))
        w(rec)
        if ok:
            break
        prev = (code, "The reviewer did not accept src/ with this answer. Its answer:\n\n" + plain(text))
    open(f"{C.HERE}/out/{tag}.diff", "w").write(WK.diff_src(S.bench, root))
    return i, k, ok


if __name__ == "__main__":
    os.makedirs(f"{C.HERE}/logs", exist_ok=True)
    open(f"{C.HERE}/out/{S.tag}.first.txt", "w").write(SYSTEM + "\n\n=====\n\n" + FIRST)
    json.dump(MASK, open(f"{C.HERE}/out/{S.tag}.masked.json", "w"), ensure_ascii=False, indent=1)
    if os.environ.get("SYN7_DRY"):
        print(FIRST)
        sys.exit(0)
    with CF.ThreadPoolExecutor(S.par) as ex:
        for res in ex.map(chain, range(S.first_chain, S.first_chain + S.chains)):
            print(time.strftime("%H:%M:%S"), "chain", res, flush=True)
    shutil.rmtree(TMP, ignore_errors=True)
