"""Measuring a node: its src/ runs the tasks of the benchmark; the logs of the runs make the node's view."""
import json
import os
import shutil

from nrhsi.graph.repo import same_files
from nrhsi.source import strip

SEEDS_PER_GRAPH = 100_000


def measure(graph, node_id):
    """Fills OUT/nodes/ID (README.md, src/, logs/, summary.json) and the node's score, unless that is done.

    Comments and docstrings are stripped first, as a commit on the node's branch: the roles read the code that ran.
    Every measurement takes fresh tasks: its seed is made of the graph's seed and the node's number."""
    node, view = graph.nodes[node_id], graph.view(node_id)
    if not os.path.exists(f"{view}/summary.json"):
        graph.check_stop()
        graph.repo.export_src(node["branch"], f"{view}.pre")
        left = strip.strip_folder(f"{view}.pre/src")
        if left:
            graph.log(f"{node_id}: ERROR comments not stripped, files left as they were: {left}")
        if graph.repo.commit_src(node["branch"], f"{view}.pre/src", strip.COMMIT_MESSAGE):
            graph.log(f"{node_id}: comments and docstrings stripped — a commit on {node['branch']}")
        node["commit"] = graph.repo.head()
        graph.save()
        shutil.rmtree(view, ignore_errors=True)
        seed = graph.options.seed * SEEDS_PER_GRAPH + node["number"]
        graph.log(f"{node_id}: measuring on {graph.options.tasks} tasks, seed {seed}")
        with open(f"{view}.measure.out", "w") as output:
            graph.bench.run(f"{view}.pre", view, f"{graph.name}_{node_id}", graph.options.tasks, seed,
                            graph.options.workers, graph.options.stand, output)
        with open(f"{view}/README.md", "w") as f:
            f.write(graph.bench.readme)
    graph.repo.export_src(node["commit"], f"{view}.check")
    same, difference = same_files(f"{view}/src", f"{view}.check/src")
    shutil.rmtree(f"{view}.check")
    if not same:
        raise RuntimeError(f"{node_id}: src/ of the view is not the node's commit {node['commit'][:8]}: {difference[:300]}")
    summary = json.load(open(f"{view}/summary.json"))
    node["passed"], node["tasks"], node["score"] = summary["ok"], summary["n"], summary["ok"] / summary["n"]
    graph.save()
    graph.log(f"{node_id}: score {summary['ok']}/{summary['n']}")
