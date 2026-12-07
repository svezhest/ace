"""Merging the leaves of a cycle into develop."""
import os
import random

from nrhsi.agents.editing import work_copy_path
from nrhsi.git import git
from nrhsi.source import check

LEAVES_PER_MERGE = 4
MERGE_ATTEMPTS = 3


def merge(graph, leaves, cycle):
    nodes, repo = graph.nodes, graph.repo
    progress = graph.state["merges"].setdefault(str(cycle), {"picked": None, "done": [], "sessions": []})
    if progress["picked"] is None:
        picked_at_random = random.Random(f"{graph.options.seed}/merge/{cycle}").sample(
            sorted(leaves), min(LEAVES_PER_MERGE, len(leaves)))
        progress["picked"] = sorted(picked_at_random, key=lambda leaf: best_first(nodes, leaf))
        graph.save()
    picked = progress["picked"]
    branches = [nodes[node_id]["branch"] for node_id in picked]
    if not progress["done"]:
        check_no_branch_holds_another(repo, branches)
    graph.log(f"cycle {cycle}: merging {picked} (branches {branches}); "
              f"leaves dropped: {[leaf for leaf in leaves if leaf not in picked]}")
    for position, (node_id, branch) in enumerate(zip(picked, branches)):
        if node_id in progress["done"]:
            continue
        repo.checkout("develop")
        is_the_best = position == 0
        if is_the_best:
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


def check_no_branch_holds_another(repo, branches):
    for older in branches:
        for newer in branches:
            if older != newer and repo.is_ancestor(older, newer):
                raise RuntimeError(f"merge: {older} is an ancestor of {newer}")


def best_first(nodes, node_id):
    node = nodes[node_id]
    was_measured = node["score"] is not None
    score = node["score"] if was_measured else nodes[node["parent"]]["score"]
    return -score, -node["level"], node["ticket_number"]


def merge_branch(graph, cycle, position, branch, branches, progress):
    home = f"{graph.out}/merge/c{cycle}"
    for attempt in range(1, MERGE_ATTEMPTS + 1):
        tag = f"{graph.name}_m{cycle}_{position}" + (f"_k{attempt}" if attempt > 1 else "")
        is_the_last_attempt = attempt == MERGE_ATTEMPTS
        graph.log(f"  merger {tag}: {branch} -> develop, attempt {attempt}")
        graph.session("merger", home, tag, attempt=attempt, arguments=[
            "--branch", branch, "--visible", ",".join(branches), *(["--soft"] if is_the_last_attempt else [])])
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
