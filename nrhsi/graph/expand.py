"""Expanding a measured node: failed runs -> findings -> tickets -> accepted changes, the node's children."""
import json
import os
import random

from nrhsi import runs, tickets
from nrhsi.agents.editing import work_copy_path
from nrhsi.agents.multistep import log_path
from nrhsi.source import check

DRAFTERS_PER_NODE = 3
WRITERS_PER_TICKET = 3
CHILDREN_PER_NODE = 2


def expand(graph, node_id):
    """-> the ids of the node's children, at most CHILDREN_PER_NODE.

    The findings go one by one, in random order; the node is done when it has enough children or no finding is
    left. A finding ends as: covered (a ticket of the node already names its run and event), reject, error,
    no ok (no writer of the chain was accepted), ok."""
    node = graph.nodes[node_id]
    progress = node.setdefault("expand", {"drafters": [], "findings": None, "done": False})
    children = [child for child, other in graph.nodes.items() if other.get("parent") == node_id]
    if progress["done"]:
        return children
    if progress["findings"] is None:
        progress["findings"] = draft(graph, node_id, progress)
        graph.save()
    for finding in progress["findings"]:
        if len(children) >= CHILDREN_PER_NODE:
            break
        if finding["state"] is not None:
            continue
        if not finding.get("ticket") and not make_ticket(graph, node_id, finding, progress["findings"]):
            continue
        src = write(graph, node_id, finding)
        if src is None:
            finding["state"] = "no ok"
            graph.repo.checkout(node["branch"])
            graph.repo.delete_branch(finding["branch"])
            graph.log(f"{node_id} ticket {finding['ticket_number']:02d}: no writer was accepted — branch {finding['branch']} deleted")
        else:
            children.append(add_child(graph, node_id, finding, src))
        graph.save()
    progress["done"] = True
    progress["left"] = sum(1 for finding in progress["findings"] if finding["state"] is None)
    graph.save()
    graph.log(f"{node_id}: expanded — {len(children)} children, {progress['left']} of "
              f"{len(progress['findings'])} findings not used")
    return children


def draft(graph, node_id, progress):
    """Each drafter reads one failed run, picked at random -> the findings of all of them, shuffled."""
    view, home, seed = graph.view(node_id), f"{graph.view(node_id)}.review", graph.options.seed
    results = runs.results(view)
    failed = sorted(result["run"] for result in results if not result["ok"])
    read = sorted(random.Random(f"{seed}/{node_id}/drafters").sample(failed, min(DRAFTERS_PER_NODE, len(failed))))
    graph.log(f"{node_id}: {len(failed)} of {len(results)} runs failed; drafters read runs {read}")
    findings, progress["drafters"] = [], []
    for run in read:
        end = graph.session("drafter", home, f"d_{run}", [
            "--view", view, "--run", str(run), "--seed", str(seed), "--stand", graph.options.stand])
        progress["drafters"].append({"run": run, "findings": len(end["findings"]), "reason": end["reason"]})
        findings += [{"run": run, "index": index, "event": found["event"], "description": found["description"],
                      "state": None} for index, found in enumerate(end["findings"], 1)]
        graph.log(f"  drafter d_{run}: {len(end['findings'])} findings ({end['reason']})")
    random.Random(f"{seed}/{node_id}/order").shuffle(findings)
    return findings


def make_ticket(graph, node_id, finding, findings):
    """The filtrator turns the finding into a ticket with its branch -> whether there is a ticket now."""
    node, view, home = graph.nodes[node_id], graph.view(node_id), f"{graph.view(node_id)}.review"
    name = f"{finding['run']}#{finding['index']}"
    by = covering_ticket(finding, findings, view)
    if by is not None:
        finding.update(state="covered", covered_by=by)
        graph.log(f"{node_id} finding {name} (event {finding['event']}): covered by ticket {by:02d}")
        graph.save()
        return False
    os.makedirs(f"{home}/findings", exist_ok=True)
    finding_file = f"{home}/findings/{finding['run']}_{finding['index']}.json"
    with open(finding_file, "w") as f:
        json.dump({key: finding[key] for key in ("run", "event", "description")}, f, ensure_ascii=False, indent=1)
    end = graph.session("filtrator", home, f"f_{finding['run']}_{finding['index']}", [
        "--view", view, "--finding", finding_file, "--seed", str(graph.options.seed),
        "--stand", graph.options.stand])
    kind, value = filtrator_result(end)
    if kind != "ticket":
        finding.update(state=kind, why=value[:2000])
        graph.log(f"{node_id} finding {name}: the filtrator — {'rejected' if kind == 'reject' else 'ERROR: ' + value[:200]}")
        graph.save()
        return False
    graph.state["tickets"] += 1
    number = graph.state["tickets"]
    branch = f"feature/ticket-{number:02d}"
    os.makedirs(f"{graph.out}/tickets", exist_ok=True)
    with open(ticket_file(graph, number), "w") as f:
        json.dump(value, f, ensure_ascii=False, indent=1)
    graph.repo.put_branch(branch, node["commit"])
    finding.update(ticket=value, ticket_number=number, branch=branch)
    graph.log(f"{node_id} finding {name}: ticket {number:02d}, runs {tickets.runs(value)}, branch {branch}")
    graph.save()
    return True


def ticket_file(graph, number):
    return f"{graph.out}/tickets/ticket-{number:02d}.json"


def covering_ticket(finding, findings, view):
    """-> the number of a ticket of this node that names the finding's run with its event, or None.

    A finding in the prompt is never covered: the prompt is one event, and two findings there need not be one."""
    first = json.loads(open(f"{view}/logs/run_{finding['run']}.jsonl").readline())
    if first.get("event") == "prompt" and finding["event"] == first["n"]:
        return None
    return next((other["ticket_number"] for other in findings if other.get("ticket") for item in other["ticket"]["runs"]
                 if item["run"] == finding["run"] and finding["event"] in item["steps"]), None)


def filtrator_result(end):
    """-> ("ticket", ticket) | ("reject", reason) | ("error", what went wrong); the last record of a session counts."""
    recorded = end.get("reports") or []
    if not recorded:
        return "error", f"the filtrator ended with neither a ticket nor a rejection ({end['reason']})"
    last = recorded[-1]
    return ("reject", last["reject"]) if "reject" in last else ("ticket", last)


def write(graph, node_id, finding):
    """A chain of writers on the ticket's branch -> src/ with the change the evaluator accepted, or None.

    A writer that was not accepted hands its change to the next one, unless src/ is left unparsable.
    Every writer of the chain has a seed of its own: the same input with the same seed would repeat the session."""
    view, home = graph.view(node_id), f"{graph.view(node_id)}.write"
    previous, finding["errors"] = None, []
    for link in range(1, WRITERS_PER_TICKET + 1):
        finding["writers"] = link
        tag = f"{graph.name}_t{finding['ticket_number']:02d}_w{link}"
        graph.log(f"  writer {tag} on {finding['branch']}: start")
        end = graph.session("writer", home, tag, [
            "--bench", graph.bench.name, "--view", view, "--ticket", ticket_file(graph, finding["ticket_number"]),
            "--repo", graph.repo.path, "--branch", finding["branch"], "--seed", str(graph.options.seed + link - 1),
            "--stand", graph.options.stand,
            *(["--previous", previous] if previous else [])])
        work, changed = work_copy_path(home, tag), bool(end["diff"].strip())
        if not end["reviews"]:
            finding["errors"].append(f"{tag}: the session ended without a single answer of the evaluator")
            graph.log(f"  ERROR {finding['errors'][-1]}")
        elif end["accepted"] and changed:
            graph.log(f"  writer {tag}: accepted")
            return f"{work}/src"
        else:
            problems = check.problems(work) if changed else []
            graph.log(f"  writer {tag}: not accepted" + ("" if changed else " (src/ not changed)")
                      + (f"; src/ is left unparsable ({'; '.join(problems)}), the next writer starts from the branch"
                         if problems else ""))
            if changed and not problems:
                previous = log_path(home, tag)
    return None


def add_child(graph, node_id, finding, src):
    """The accepted change becomes a commit on the ticket's branch, its message the ticket -> the id of the new node.
    (After a restart the commit may be there already.)"""
    node, branch = graph.nodes[node_id], finding["branch"]
    committed = graph.repo.commit_src(branch, src, tickets.commit_message(finding["ticket"]))
    if not committed and graph.repo.head(branch) == node["commit"]:
        raise RuntimeError(f"ticket {finding['ticket_number']:02d}: the evaluator accepted src/ that is the same as the parent's")
    child = f"n{finding['ticket_number']:02d}"
    graph.nodes[child] = {"parent": node_id, "branch": branch, "level": node["level"] + 1, "cycle": node["cycle"],
                          "ticket_number": finding["ticket_number"], "number": len(graph.nodes), "score": None,
                          "commit": graph.repo.head()}
    finding["state"] = "ok"
    graph.log(f"{node_id} ticket {finding['ticket_number']:02d}: change accepted, a commit on {branch} — node {child}")
    return child
