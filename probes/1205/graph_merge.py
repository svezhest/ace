"""Граф v3 (05.12, автор): слияние ветки в develop с сессией 9B. Основа — GM1 (probes/1202/gm_writer.py): слияние
механическое (git merge), агент поверх ищет стыки по своему пониманию кода. Отличия по словам автора 04–05.12:
- «слияние через гит, runs должно быть недоступно. edit как у писателя, апгрейднутый»: логов и программы runs нет,
  описание edit берётся из нынешнего промпта писателя;
- «слияние всегда с сессией 9б, не только при конфликте»;
- «слияние видет 4 ветки своих и предки их»: рабочая копия — отдельный клон, в нём develop и четыре ветки слияния;
- лимит как у писателя: 80 вызовов bash, предупреждение за 3, число не печатается.
Оценщика нет: finish кончает сессию. Коммит слияния делает граф после сессии.
Запуск из nrhsi-writer: python3 THIS --repo REPO --branch feature/ticket-NN --visible b1,b2,b3,b4 --bench B --view V
--full-view V --tag T --home H --seed N --stand think9c7 --lint L [--dry]. --view / --full-view — вид корня круга (нужен
cli; сессия его не видит)."""
import argparse, os, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.getcwd())
from nrhsi import researcher as F   # noqa: E402
from nrhsi.editor import cfg as C, session as SE, cli, work as WK, gate as GA, tools as TO, schema as SC, prompt as P, phase as PH, lint as LI   # noqa: E402

ap = argparse.ArgumentParser(add_help=False)
for k in ("--repo", "--branch", "--visible"):
    ap.add_argument(k, required=True)
S, rest = ap.parse_known_args()
VISIBLE = [b for b in S.visible.split(",") if b]
assert S.branch in VISIBLE and len(VISIBLE) == len(set(VISIBLE))
STRIP_MSG = "Comments and docstrings removed; the behaviour is the same"     # коммит графа перед замером узла

C.HARD_AT = 10 ** 9
C.STEP_BUDGET = 10 ** 6
SE._hard_at = lambda: 10 ** 9
C.BASH_LIMIT, WARN_LEFT = 80, 3
F.apply_policy("final", {"RUNS_TOOL": False, "SCRATCH": True})
F.ALLOWED = (set(F.ALLOWED) | {"git"}) - {"runs"}          # фасад пишет в researcher.cfg; runs недоступна
GIT = "/Library/Developer/CommandLineTools/usr/bin/git"   # /usr/bin/git — обёртка xcode-select, в песочнице не работает
CLT = "/Library/Developer/CommandLineTools"
_prelude, _profile = F.root_prelude, F.profile_text
F.root_prelude = lambda root: _prelude(root).replace(
    'command git "${__A[@]}"', f'GIT_CONFIG_NOSYSTEM=1 GIT_ATTR_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_OPTIONAL_LOCKS=0 GIT_PAGER=cat '
    f'{GIT} "${{__A[@]}}"')
F.profile_text = lambda root: _profile(root) + (f'(allow process-exec (subpath "{CLT}/usr"))\n'
                                                f'(allow file-read* (subpath "{CLT}"))\n')

# описание edit — из нынешнего промпта писателя (без отсылки к README: его в этой копии нет)
EDIT_LINE = next(l for l in P.SYSTEM.split("\n") if l.startswith("- edit(path, old_string, new_string):"))
_README = " (src/bridge.py is not part of the harness, see README.md)"
assert EDIT_LINE.count(_README) == 1
EDIT_LINE = EDIT_LINE.replace(_README, "")

SYSTEM = """You are working in a git repository that holds the harness of an AI agent: the prompts and the code that run the agent on tasks. The harness is in src/ (src/bridge.py is the connection to the benchmark, not part of the harness).

Colleagues changed the harness independently, each on their own branch. Each commit message says what the change is for: an observation about the agent's failed runs. The runs it cites are not in this repository. The branches are merged into the branch develop one by one. One more branch has now been merged with git into the working tree; the merge is not committed yet, it will be committed when you finish.

Your goal: make the merged src/ do, for each change, what that change does on its own branch. Where the changes meet — the same code, the same step of the agent, the same state, or one changing what the other relies on — find out whether they get in each other's way, and if they do, fix that place so that both work as intended. Keep everything else as git merged it: do not rewrite or improve any change beyond what their meeting requires.

# Tools
- bash(command): a shell in the repository. Programs: PROGRAMS. git can be used to read the history (git log, git show, git diff), not to change it. Pipes, ';', '&&', '||', $(...), for/while loops and if work. Long output is truncated, so read big files in parts (sed -n '40,90p' FILE, head, tail) and search with grep -n.
- The shell is bash 3.2 with macOS/BSD utilities: GNU-only options are missing (use grep -E, not grep -P; no find -printf).
- python3 is available (standard library; no network); files can be written only in scratch/.
- In python3, modules in src/ can be imported and their functions called: python3 -c 'import sys; sys.path.insert(0, "src"); import MODULE; print(MODULE.FUNCTION(...))'.
""" + EDIT_LINE + """
- finish(): ends the session with src/ as it is."""

FIRST = """Branch {b} is merged into develop in the working tree. {how}

The changes that develop already holds since the branches parted (git log {base}..develop), their commit messages:

{into}

The changes of branch {b} (git log develop..{b}), their commit messages:

{mine}"""


def _git(v, *a, inp=None, ok=True):
    env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
    p = subprocess.run([GIT, "-c", "user.name=colleague", "-c", "user.email=colleague@example.org",
                        "-c", "commit.gpgsign=false", *a], cwd=v, env=env, input=inp, text=True, capture_output=True)
    assert p.returncode == 0 or not ok, (a, p.stderr)
    return p


def _messages(v, rng):
    out = _git(v, "log", "--reverse", "--no-merges", "--format=%H", rng).stdout.split()
    ms = [_git(v, "log", "-1", "--format=%B", h).stdout.strip() for h in out]
    ms = [m for m in ms if m and m != STRIP_MSG]
    return "\n\n".join(f"Change {i}:\n{m}" for i, m in enumerate(ms, 1)) or "(none)"


def build_repo(v):
    """клон графа: develop и четыре ветки слияния; ветка S.branch слита в develop без коммита -> (путь, конфликтные файлы, тексты)."""
    if os.path.lexists(v):
        shutil.rmtree(v)
    os.makedirs(os.path.dirname(v), exist_ok=True)
    _git(os.path.dirname(v), "clone", "-q", "--no-hardlinks", "--single-branch", "--branch", "develop", os.path.realpath(S.repo), v)
    _git(v, "fetch", "-q", "origin", *[f"{b}:{b}" for b in VISIBLE])
    _git(v, "remote", "remove", "origin")
    os.makedirs(f"{v}/scratch")
    with open(f"{v}/.git/info/exclude", "a") as f:
        f.write("scratch/\n__pycache__/\n")
    base = _git(v, "merge-base", "develop", S.branch).stdout.strip()
    texts = {"base": base[:7], "into": _messages(v, f"{base}..develop"), "mine": _messages(v, f"develop..{S.branch}")}
    _git(v, "merge", "--no-ff", "--no-commit", S.branch, ok=False)
    conf = _git(v, "diff", "--name-only", "--diff-filter=U").stdout.split()
    return os.path.realpath(v), conf, texts


def build_work(bench, tag):
    C.BENCH = bench
    return build_repo(f"{C.HERE}/work/{tag}")[0]


def first_user(text_path=None, reports=None):
    tmp = tempfile.mkdtemp(prefix="gm_")       # cli строит первое сообщение до рабочей копии
    _, conf, texts = build_repo(f"{tmp}/r")
    shutil.rmtree(tmp)
    how = ("git merged it without conflicts." if not conf else
           "git could not merge the lines both sides changed in " + ", ".join(conf) + ": they are between conflict "
           f"markers (<<<<<<< HEAD for develop, =======, >>>>>>> {S.branch}).")
    return FIRST.format(b=S.branch, how=how, **texts)


_bash = TO.bash_call


def bash_call(run, args, res):
    out, fin = _bash(run, args, res)
    if run.st["bash_calls"] == C.BASH_LIMIT - WARN_LEFT and not run.final_left and not getattr(run, "warned_bash", False):
        run.warned_bash = True
        out += f"\n\n[note: {WARN_LEFT} bash calls left.]"
    return out, fin


def enter_final(run, why):
    run.final_left, run.final_why = C.FINAL_TURNS, why
    head = ("You have used all your bash calls." if why == "bash limit" else
            "You have used all your tool calls." if why == "step budget" else "The context is almost full.")
    lint_ = LI.lint_changed(run.root)
    run.note_user(f"{head} bash is no longer available. Edits are still applied; {C.FINAL_TURNS} turns remain, then "
                  "the session ends with src/ as it is." + (f"\n\n{lint_}" if lint_ else ""))


TO.bash_call, PH.enter_final = bash_call, enter_final
P.SYSTEM = SYSTEM
SC.TOOLS = [t for t in SC.TOOLS if t["function"]["name"] != "runs"]      # 06.12: инструмента runs у слияния нет, как и программы
cli.IN.first_user = first_user
WK.build_work = build_work
GA.finish = lambda run: ("Finished.", True)
GA.review_at_end = lambda run: (None, "")
SC.BASH_SCHEMA["function"]["description"] = (
    "Run a shell command in the repository. git reads the history; python3 can write only in scratch/. Pipes, ';', "
    "'&&', '||', $(...), for/while loops and if work. Long output is truncated: use grep -n, sed -n 'a,bp', head, tail.")
SC.FINISH_SCHEMA["function"].update(name="finish", description="Ends the session with src/ as it is.")
_do = TO.do_call
TO.do_call = lambda run, name, *a, **k: _do(run, "check" if name == "finish" else name, *a, **k)

view = rest[rest.index("--view") + 1]
sys.argv = ["nrhsi.editor"] + rest + ["--input-text", os.path.join(view, "README.md")]   # cli требует источник; первое сообщение — своё
cli.main()
