"""Merging the leaves of a cycle into develop."""
import os
import random

from nrhsi.agents.editing import work_copy_path
from nrhsi.git import git
from nrhsi.source import check

LEAVES_PER_MERGE = 4
MERGE_ATTEMPTS = 3


def merge(graph, leaves, cycle):
    """LEAVES_PER_MERGE leaves, picked at random, go into develop; the other leaves are dropped
    -> the id of the next cycle's root, the merged develop.

    The best branch goes first and is taken as it is (develop is its ancestor); every next one is merged by git
    and a merger session. Best: by its own score if it was measured, else its parent's; then the deeper one."""
    nodes, repo = graph.nodes, graph.repo
    progress = graph.state["merges"].setdefault(str(cycle), {"picked": None, "done": [], "sessions": []})
    if progress["picked"] is None:
        picked = random.Random(f"{graph.options.seed}/merge/{cycle}").sample(sorted(leaves), LEAVES_PER_MERGE)
        progress["picked"] = sorted(picked, key=lambda leaf: best_first(nodes, leaf))
        graph.save()
    picked = progress["picked"]
    branches = [nodes[node_id]["branch"] for node_id in picked]
    if not progress["done"]:
        for older in branches:
            for newer in branches:
                if older != newer and repo.is_ancestor(older, newer):
                    raise RuntimeError(f"merge: {older} is an ancestor of {newer}")
    graph.log(f"cycle {cycle}: merging {picked} (branches {branches}); "
              f"leaves dropped: {[leaf for leaf in leaves if leaf not in picked]}")
    for position, (node_id, branch) in enumerate(zip(picked, branches)):
        if node_id in progress["done"]:
            continue
        repo.checkout("develop")
        if position == 0:
            repo.fast_forward(branch)
            graph.log(f"  {branch} -> develop: fast-forward (the first branch)")
        elif not merge_branch(graph, cycle, position, branch, branches, progress):
            nodes[node_id]["not_merged"] = True
            graph.log(f"  {branch}: src/ not ready after {MERGE_ATTEMPTS} attempts — the branch is left out of the merge")
        progress["done"].append(node_id)
        graph.save()
    for leaf in leaves:
        if leaf not in picked:
            repo.delete_branch(nodes[leaf]["branch"])
            nodes[leaf]["not_picked"] = True
    root = graph.add_root(cycle + 1, merged=picked)
    graph.save()
    return root


def best_first(nodes, node_id):
    node = nodes[node_id]
    score = node["score"] if node["score"] is not None else nodes[node["parent"]]["score"]
    return -score, -node["level"], node["ticket_number"]


def merge_branch(graph, cycle, position, branch, branches, progress):
    """Independent merger sessions, each from a clean git merge and with its own seed, until one leaves src/ that
    can be committed; the last attempt has the softer goal -> whether the branch is now in develop."""
    home = f"{graph.out}/merge/c{cycle}"
    for attempt in range(1, MERGE_ATTEMPTS + 1):
        tag = f"{graph.name}_m{cycle}_{position}" + (f"_k{attempt}" if attempt > 1 else "")
        graph.log(f"  merger {tag}: {branch} -> develop, attempt {attempt}")
        graph.session("merger", home, tag, [
            "--repo", graph.repo.path, "--branch", branch, "--visible", ",".join(branches),
            "--seed", str(graph.options.seed + attempt - 1), "--stand", graph.options.stand,
            *(["--soft"] if attempt == MERGE_ATTEMPTS else [])])
        work = work_copy_path(home, tag)
        problems = check.problems(work)
        progress["sessions"].append({"tag": tag, "branch": branch, "attempt": attempt, "problems": problems})
        if problems:
            graph.log(f"  merger {tag}: src/ is not ready — {'; '.join(problems)}")
            graph.save()
            continue
        if os.path.exists(f"{work}/.git/MERGE_HEAD"):
            git(work, "add", "-A", "src")
            git(work, "commit", "-q", "-m", f"Merge branch '{branch}' into develop")
        graph.repo.take_develop_of(work)
        graph.log(f"  merger {tag}: committed")
        return True
    return False
