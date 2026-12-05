"""Граф v3 (05.12, автор): писатель на ветке тикета. Та же постановка, что RN1/GW1 (probes/1203/rn_chain_writer.py —
его код исполняется здесь дословно: git в песочнице только на чтение, цепочка писателей с примечанием и последним
ответом оценщика), но рабочая копия — не свой репозиторий из одного коммита, а ветка графа: `feature/ticket-NN` из
репозитория графа со всеми предками («git thought the full graph»; «каждый писатель уже начинает с ветки, которая
пустая но по названию совпадает с тикетом»). Других веток в копии нет. Вершина ветки — src/ узла, на котором сняты логи.
Запуск из nrhsi-writer: python3 THIS --repo REPO --branch feature/ticket-NN [--prev-diff D --prev-log L] <args cli>."""
import argparse, os, shutil, subprocess, sys

ap = argparse.ArgumentParser(add_help=False)
ap.add_argument("--repo", required=True)
ap.add_argument("--branch", required=True)
G, rest = ap.parse_known_args()
sys.argv = [sys.argv[0]] + rest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, "..", "1203", "rn_chain_writer.py")).read()
TAIL = 'WK.build_work = build_work\n\nsys.argv = ["nrhsi.editor"] + rest\ncli.main()\n'
assert SRC.endswith(TAIL), "rn_chain_writer.py изменился: конец файла не тот"
ns = {"__name__": "rn_chain_writer", "__file__": os.path.join(HERE, "..", "1203", "rn_chain_writer.py")}
exec(compile(SRC[:-len(TAIL)], ns["__file__"], "exec"), ns)      # всё, кроме подмены build_work и запуска
WK, S, GIT, _build, _stamp, cli = ns["WK"], ns["S"], ns["GIT"], ns["_build"], ns["_stamp"], ns["cli"]


def build_work(bench, tag):
    root = _build(bench, tag)
    shutil.rmtree(f"{root}/tests")
    _stamp(root)
    env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}

    def g(*a, cwd=root):
        p = subprocess.run([GIT, *a], cwd=cwd, env=env, text=True, capture_output=True)
        assert p.returncode == 0, (a, p.stderr)
        return p.stdout
    tmp = root + ".clone"
    shutil.rmtree(tmp, ignore_errors=True)
    g("clone", "-q", "--no-checkout", "--no-hardlinks", "--single-branch", "--branch", G.branch, os.path.realpath(G.repo), tmp,
      cwd=os.path.dirname(root))
    os.rename(f"{tmp}/.git", f"{root}/.git")
    shutil.rmtree(tmp)
    g("remote", "remove", "origin")                      # в копии — только ветка тикета и её предки
    with open(f"{root}/.git/info/exclude", "a") as f:    # под git только src/: логи в git status не видны
        f.write("/*\n!/src/\n__pycache__/\n")
    g("reset", "-q")                                     # индекс = вершина ветки; файлы — src/ вида узла
    st = g("status", "--porcelain")
    assert st == "", f"src/ вида узла не совпадает с вершиной ветки {G.branch}:\n{st}"
    assert g("rev-parse", "--abbrev-ref", "HEAD").strip() == G.branch
    _stamp(f"{root}/.git")
    os.utime(root, (WK.WORK_MTIME, WK.WORK_MTIME))
    if S.prev_diff:
        diff = open(S.prev_diff).read()
        if diff.strip():
            subprocess.run(["patch", "-p1", "-s"], input=diff, text=True, cwd=root, check=True)
            assert g("status", "--porcelain").strip(), "правка писателя k не видна в git status"
            _stamp(f"{root}/.git")
            os.utime(root, (WK.WORK_MTIME, WK.WORK_MTIME))
    return root


WK.build_work = build_work
sys.argv = ["nrhsi.editor"] + ns["rest"]
cli.main()
