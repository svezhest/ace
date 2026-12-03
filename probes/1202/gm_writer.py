"""GM1 (02.12, автор): слияние в git-стиле. Слияние механическое (git merge), агент поверх сам ищет стыки — по своему
пониманию кода, не по прогонам. Рабочая копия — git-репозиторий: исходный коммит, ветки a и b (сообщение коммита —
наблюдение, под которое правка сделана), a слита с b (при текстовом конфликте — маркеры в src/, слияние не завершено).
Логов, replay, оценщика нет: finish кончает сессию. bash — только чтение, плюс git (чтение) и python3, писать можно
только в scratch/. Примеров синтетики не даём. Лимиты — как l1b.
Запуск из nrhsi-writer: python3 THIS --a A.diff --b B.diff --obs-a F --obs-b F --bench B --view V --tag T --home H --seed N
--stand think9c7 --lint L [--dry]."""
import argparse, os, re, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.getcwd())
from nrhsi import researcher as F   # noqa: E402
from nrhsi.editor import cfg as C, session as SE, cli, work as WK, gate as GA, tools as TO, schema as SC, prompt as P   # noqa: E402

ap = argparse.ArgumentParser(add_help=False)
for k in ("--a", "--b", "--obs-a", "--obs-b"):
    ap.add_argument(k, required=True)
S, rest = ap.parse_known_args()

C.HARD_AT = 10 ** 9
C.BASH_LIMIT = 10 ** 6
C.STEP_BUDGET = 10 ** 6
SE._hard_at = lambda: 10 ** 9
F.apply_policy("final", {"RUNS_TOOL": False, "SCRATCH": True})
F.ALLOWED = set(F.ALLOWED) | {"git"}   # фасад пишет в researcher.cfg
GIT = "/Library/Developer/CommandLineTools/usr/bin/git"   # /usr/bin/git — обёртка xcode-select, в песочнице не работает
CLT = "/Library/Developer/CommandLineTools"
_prelude, _profile = F.root_prelude, F.profile_text
F.root_prelude = lambda root: _prelude(root).replace(
    'command git "${__A[@]}"', f'GIT_CONFIG_NOSYSTEM=1 GIT_ATTR_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_OPTIONAL_LOCKS=0 GIT_PAGER=cat '
    f'{GIT} "${{__A[@]}}"')
F.profile_text = lambda root: _profile(root) + (f'(allow process-exec (subpath "{CLT}/usr"))\n'
                                                f'(allow file-read* (subpath "{CLT}"))\n')


def obs(path):
    """наблюдение без служебной шапки («Observation from a study…», «## Observation (problem)»), текст — как есть."""
    t = open(path).read().strip()
    t = re.sub(r"^Observation from a study[^\n]*\n+", "", t)
    return re.sub(r"^## Observation \(problem\)\n+", "", t).strip()


SYSTEM = """You are working in a git repository that holds the harness of an AI agent: the prompts and the code that run the agent on tasks. The harness is in src/ (src/bridge.py is the connection to the benchmark, not part of the harness).

Two colleagues changed the harness independently, each on their own branch from the same commit: branch a and branch b. Each commit message says what the change is for: an observation about the agent's failed runs. The runs it cites (logs/...) are not in this repository. The two branches have been merged with git into the current working tree.

Your goal: make the merged src/ do, for each change, what that change does on its own branch. Where the two changes meet — the same code, the same step of the agent, the same state, or one changing what the other relies on — find out whether they get in each other's way, and if they do, fix that place so that both work as intended. Keep everything else as git merged it: do not rewrite or improve either change beyond what their meeting requires.

# Tools
- bash(command): a shell in the repository. Programs: PROGRAMS. git can be used to read the history (git log, git show, git diff), not to change it. Pipes, ';', '&&', '||', $(...), for/while loops and if work. Long output is truncated, so read big files in parts (sed -n '40,90p' FILE, head, tail) and search with grep -n.
- The shell is bash 3.2 with macOS/BSD utilities: GNU-only options are missing (use grep -E, not grep -P; no find -printf).
- python3 is available (standard library; no network); files can be written only in scratch/.
- In python3, modules in src/ can be imported and their functions called: python3 -c 'import sys; sys.path.insert(0, "src"); import MODULE; print(MODULE.FUNCTION(...))'.
- edit(path, old_string, new_string): replace old_string with new_string in the file at path, a file in src/. old_string must be copied exactly from the file as it is now, spaces and line breaks included, and occur in it exactly once; include enough of the neighbouring lines to make it unique. To add text, put an existing neighbouring line in old_string and repeat it in new_string together with the addition. Each edit is applied at once and you see the changed lines; an edit that cannot be applied leaves the file as it was and tells you why.
- finish(): ends the session with src/ as it is."""

FIRST = """Branch a and branch b are merged into the working tree. {how}

The commit message of branch a:
{oa}

The commit message of branch b:
{ob}"""


def build_repo(view, v):
    if os.path.lexists(v):
        shutil.rmtree(v)
    os.makedirs(f"{v}/scratch")
    shutil.copytree(f"{view}/src", f"{v}/src", ignore=shutil.ignore_patterns("__pycache__"))
    env = {**os.environ, "GIT_AUTHOR_DATE": "2026-11-20T12:00:00", "GIT_COMMITTER_DATE": "2026-11-20T12:00:00"}

    def g(*a, inp=None, ok=True):
        p = subprocess.run(["git", "-c", "user.name=colleague", "-c", "user.email=colleague@example.org",
                            "-c", "commit.gpgsign=false", *a], cwd=v, env=env, input=inp, text=True, capture_output=True)
        assert p.returncode == 0 or not ok, (a, p.stderr)
        return p
    g("init", "-q", "-b", "main")
    open(f"{v}/.gitignore", "w").write("scratch/\n__pycache__/\n")
    g("add", "-A")
    g("commit", "-q", "-m", "The harness as it was")
    for br, d, o in (("a", S.a, S.obs_a), ("b", S.b, S.obs_b)):
        g("checkout", "-q", "-b", br, "main")
        g("apply", "-p1", "--whitespace=nowarn", inp=open(d).read())
        g("add", "-A")
        g("commit", "-q", "-F", "-", inp=obs(o) + "\n")
    g("checkout", "-q", "a")
    m = g("merge", "--no-ff", "-q", "-m", "Merge branch 'b' into a", "b", ok=False)
    conf = g("diff", "--name-only", "--diff-filter=U").stdout.split()
    return os.path.realpath(v), conf


def build_work(bench, tag):
    C.BENCH = bench
    return build_repo(C.VIEWS[bench], f"{C.HERE}/work/{tag}")[0]


def first_user(text_path=None, reports=None):
    view = os.path.realpath(rest[rest.index("--view") + 1])   # cli строит первое сообщение до рабочей копии
    tmp = tempfile.mkdtemp(prefix="gm_")
    conf = build_repo(view, f"{tmp}/r")[1]
    shutil.rmtree(tmp)
    how = ("git merged them without conflicts." if not conf else
           "git could not merge the lines both branches changed in " + ", ".join(conf) + ": they are between conflict "
           "markers (<<<<<<< HEAD for a, =======, >>>>>>> b), and the merge is not committed.")
    return FIRST.format(how=how, oa=obs(S.obs_a), ob=obs(S.obs_b))


P.SYSTEM = SYSTEM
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

sys.argv = ["nrhsi.editor"] + rest + ([] if "--input-text" in rest else ["--input-text", S.obs_a])   # cli требует; первое сообщение — своё
cli.main()
