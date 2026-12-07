"""Measuring a node: its src/ runs the tasks of the benchmark; the logs of the runs make the node's view."""
import json
import os
import shutil

from nrhsi.graph.repo import same_files
from nrhsi.source import strip

SEEDS_PER_GRAPH = 100_000


def measure(graph, node_id):
    node, view = graph.nodes[node_id], graph.view(node_id)
    already_measured = os.path.exists(f"{view}/summary.json")
    if not already_measured:
        graph.stop_if_asked()
        commit_without_comments(graph, node_id)    # the roles read the code that ran
        run_fresh_tasks(graph, node_id)
    check_view_is_the_commit(graph, node_id)
    summary = json.load(open(f"{view}/summary.json"))
    node["passed"], node["tasks"], node["score"] = summary["ok"], summary["n"], summary["ok"] / summary["n"]
    graph.save()
    graph.log(f"{node_id}: score {summary['ok']}/{summary['n']}")


def commit_without_comments(graph, node_id):
    node, stripped = graph.nodes[node_id], f"{graph.view(node_id)}.pre"
    graph.repo.export_src(node["branch"], stripped)
    not_stripped = strip.strip_folder(f"{stripped}/src")
    if not_stripped:
        graph.log(f"{node_id}: ERROR comments not stripped, files left as they were: {not_stripped}")
    if graph.repo.commit_src(node["branch"], f"{stripped}/src", strip.COMMIT_MESSAGE):
        graph.log(f"{node_id}: comments and docstrings stripped — a commit on {node['branch']}")
    node["commit"] = graph.repo.head()
    graph.save()


def run_fresh_tasks(graph, node_id):
    node, view = graph.nodes[node_id], graph.view(node_id)
    shutil.rmtree(view, ignore_errors=True)
    seed_of_this_node = graph.options.seed * SEEDS_PER_GRAPH + node["number"]
    graph.log(f"{node_id}: measuring on {graph.options.tasks} tasks, seed {seed_of_this_node}")
    with open(f"{view}.measure.out", "w") as output:
        graph.bench.run(f"{view}.pre", view, f"{graph.name}_{node_id}", graph.options.tasks, seed_of_this_node,
                        graph.options.workers, graph.options.stand, output)
    with open(f"{view}/README.md", "w") as f:
        f.write(graph.bench.readme)


def check_view_is_the_commit(graph, node_id):
    node, view = graph.nodes[node_id], graph.view(node_id)
    graph.repo.export_src(node["commit"], f"{view}.check")
    same, difference = same_files(f"{view}/src", f"{view}.check/src")
    shutil.rmtree(f"{view}.check")
    if not same:
        raise RuntimeError(f"{node_id}: src/ of the view is not the node's commit {node['commit'][:8]}: {difference[:300]}")
