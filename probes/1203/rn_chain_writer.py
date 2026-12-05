"""RN1 (03.12, автор): постановка GW1 (цепочка писателей с git в рабочей копии) на ветке probe/1203-RN-runs-edit: программа
runs по наброску автора и edit с сопоставлением по пробелам — в коде ветки; здесь — только git, как в GW1.
GW1 (03.12, автор): цепочка писателей (CH1) с git в рабочей копии. Исходный src/ вида — коммит; правка писателя k
лежит в рабочей копии писателя k+1 незакоммиченной (её показывает git diff), потому что оценщик её не принял. Копии
tests/orig_src/ нет: исходник — это коммит. В примере системного промпта есть ход с git diff. Остальное — как CH1
(probes/1202/chain_writer.py): новая сессия со своим бюджетом, лимиты как l1b, истории писателя k нет, в первом
сообщении — примечание и последний ответ оценщика. git в песочнице — как в GM1 (probes/1202/gm_writer.py): только чтение.
Запуск из nrhsi-writer: python3 THIS [--prev-diff D --prev-log L] <args cli>; без --prev-* — первый писатель."""
import argparse, json, os, shutil, subprocess, sys
sys.path.insert(0, os.getcwd())
from nrhsi import researcher as F   # noqa: E402
from nrhsi.editor import cfg as C, session as SE, cli, work as WK, prompt as P, schema as SC   # noqa: E402

C.HARD_AT = 10 ** 9
C.BASH_LIMIT = 10 ** 6
C.STEP_BUDGET = 10 ** 6
SE._hard_at = lambda: 10 ** 9

ap = argparse.ArgumentParser(add_help=False)
ap.add_argument("--prev-diff")
ap.add_argument("--prev-log")
S, rest = ap.parse_known_args()

# --- git в песочнице: как в GM1 ---
F.ALLOWED = set(F.ALLOWED) | {"git"}
GIT = "/Library/Developer/CommandLineTools/usr/bin/git"   # /usr/bin/git — обёртка xcode-select, в песочнице не работает
CLT = "/Library/Developer/CommandLineTools"
_prelude, _profile = F.root_prelude, F.profile_text
F.root_prelude = lambda root: _prelude(root).replace(
    'command git "${__A[@]}"', f'GIT_CONFIG_NOSYSTEM=1 GIT_ATTR_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_OPTIONAL_LOCKS=0 GIT_PAGER=cat '
    f'{GIT} "${{__A[@]}}"')
F.profile_text = lambda root: _profile(root) + (f'(allow process-exec (subpath "{CLT}/usr"))\n'
                                                f'(allow file-read* (subpath "{CLT}"))\n')


def _swap(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


# --- системный промпт: репозиторий git; git в описании bash; ход с git diff в примере ---
SYSTEM = _swap(P.SYSTEM, "You are working in a copy of a repository that holds the harness",
               "You are working in a git repository that holds the harness")
SYSTEM = _swap(SYSTEM, "Nothing can be written with it. Long output",
               "Nothing can be written with it. git reads the history of src/ (git diff, git show, git log) and cannot "
               "change it: the last commit is the original src/, the one the runs in logs/ were recorded with, and "
               "git diff shows how src/ differs from it now. Long output")
SYSTEM = _swap(SYSTEM, """bash(command="sed -n '40,50p' src/tools.py")\n""",
               """bash(command="git diff")
-> diff --git a/src/tools.py b/src/tools.py
   --- a/src/tools.py
   +++ b/src/tools.py
   @@ -47,2 +47,2 @@ def run_tool(name, args):
        out = TOOLS[name](**args)
   -    return out[:MAX_OUT]
   +    return out[:MAX_OUT] + '\\n[the output may be cut]'
bash(command="sed -n '40,50p' src/tools.py")\n""")
P.SYSTEM = SYSTEM
SC.BASH_SCHEMA["function"]["description"] = _swap(
    SC.BASH_SCHEMA["function"]["description"], "nothing can be written.",
    "nothing can be written. git diff, git show and git log read the history of src/.")

WHAT = {"code": "the change to the code of the harness, with the recorded runs replayed on it",
        "prompt": "the change to what the model gets before its first step (the prompt)",
        "replay": "the change, with the recorded runs replayed on it"}   # 05.12: часть «replay» (перепрогон не кончился) роняла старт писателя k+1


def last_verdict(log):
    """ответ оценщика на последнюю версию писателя k — как он его получил, без обращённых к писателю строк (как CH1)."""
    rv = [r for r in map(json.loads, open(log)) if r.get("type") == "review"]
    parts = rv[-1]["parts"]
    out = [f"The reviewer's answer on {WHAT[p['part']]}:\n{p['content'].strip()}" for p in parts
           if p.get("verdict") not in ("Ok", "skip") and p.get("content")]
    ok = [p["part"] for p in parts if p.get("verdict") == "Ok"]
    if ok:
        out.append("The reviewer accepted " + " and ".join(WHAT[p] for p in ok) + ".")
    return "\n\n".join(out)


if S.prev_diff:
    NOTE = ("src/ here is not the original: an earlier attempt to fix this observation already changed it. Its changes "
            "are not committed: git diff shows them. That attempt does not work correctly: the reviewer did not accept "
            "it. The reviewer's answer on src/ as it is now:\n\n" + last_verdict(S.prev_log))
    _first = cli.IN.first_user
    cli.IN.first_user = lambda *a, **k: _first(*a, **k) + "\n\n" + NOTE

_build = WK.build_work


def _stamp(top):
    for d, dirs, files in os.walk(top, topdown=False):
        for x in files + dirs:
            os.utime(os.path.join(d, x), (WK.WORK_MTIME, WK.WORK_MTIME), follow_symlinks=False)
    os.utime(top, (WK.WORK_MTIME, WK.WORK_MTIME))


def build_work(bench, tag):
    root = _build(bench, tag)
    shutil.rmtree(f"{root}/tests")                    # исходник — коммит; runs — программа: tests/ больше нет
    _stamp(root)                                      # время файлов прежнее и до git add: индекс совпадает с файлами
    env = {**os.environ, "GIT_AUTHOR_DATE": "2026-11-01T00:00:00", "GIT_COMMITTER_DATE": "2026-11-01T00:00:00",
           "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}

    def g(*a):
        p = subprocess.run([GIT, "-c", "user.name=colleague", "-c", "user.email=colleague@example.org",
                            "-c", "commit.gpgsign=false", *a], cwd=root, env=env, text=True, capture_output=True)
        assert p.returncode == 0, (a, p.stderr)
        return p.stdout
    g("init", "-q", "-b", "main")
    with open(f"{root}/.git/info/exclude", "a") as f:    # под git только src/: логи и tests/ в git status не видны
        f.write("/*\n!/src/\n__pycache__/\n")
    g("add", "-A")
    g("commit", "-q", "-m", "The harness as it was")
    assert g("status", "--porcelain") == "" and g("ls-files").split("\n")[0].startswith("src/")
    _stamp(f"{root}/.git")
    os.utime(root, (WK.WORK_MTIME, WK.WORK_MTIME))
    if S.prev_diff:
        diff = open(S.prev_diff).read()
        if diff.strip():
            subprocess.run(["patch", "-p1", "-s"], input=diff, text=True, cwd=root, check=True)
            assert g("status", "--porcelain").strip(), "правка писателя k не видна в git status"
            _stamp(f"{root}/.git")                    # git status обновил индекс: время .git — как у остального
            os.utime(root, (WK.WORK_MTIME, WK.WORK_MTIME))
    return root


WK.build_work = build_work

sys.argv = ["nrhsi.editor"] + rest
cli.main()
