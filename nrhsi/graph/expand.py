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
    node = graph.nodes[node_id]
    progress = node.setdefault("expand", {"drafters": [], "findings": None, "done": False})
    children = [child for child, other in graph.nodes.items() if other.get("parent") == node_id]
    if progress["done"]:
        return children
    if progress["findings"] is None:
        progress["findings"] = draft_findings(graph, node_id, progress)
        graph.save()
    for finding in progress["findings"]:
        if len(children) >= CHILDREN_PER_NODE:
            break
        if finding["state"] is not None:
            continue
        has_ticket = "ticket" in finding or make_ticket(graph, node_id, finding, progress["findings"])
        if not has_ticket:
            continue
        accepted_src = write_until_accepted(graph, node_id, finding)
        if accepted_src is None:
            drop_ticket(graph, node_id, finding)
        else:
            children.append(add_child(graph, node_id, finding, accepted_src))
        graph.save()
    progress["done"] = True
    progress["left"] = sum(1 for finding in progress["findings"] if finding["state"] is None)
    graph.save()
    graph.log(f"{node_id}: expanded — {len(children)} children, {progress['left']} of "
              f"{len(progress['findings'])} findings not used")
    return children


def drop_ticket(graph, node_id, finding):
    finding["state"] = "no ok"
    graph.repo.checkout(graph.nodes[node_id]["branch"])
    graph.repo.delete_branch(finding["branch"])
    graph.log(f"{node_id} ticket {finding['ticket_number']:02d}: no writer was accepted — branch {finding['branch']} deleted")


def draft_findings(graph, node_id, progress):
    view, home, seed = graph.view(node_id), f"{graph.view(node_id)}.review", graph.options.seed
    results = runs.results(view)
    failed = sorted(result["run"] for result in results if not result["ok"])
    picked_at_random = random.Random(f"{seed}/{node_id}/drafters").sample(failed, min(DRAFTERS_PER_NODE, len(failed)))
    graph.log(f"{node_id}: {len(failed)} of {len(results)} runs failed; drafters read runs {sorted(picked_at_random)}")
    findings, progress["drafters"] = [], []
    for run in sorted(picked_at_random):
        end = graph.session("drafter", home, f"d_{run}", ["--view", view, "--run", str(run)])
        progress["drafters"].append({"run": run, "findings": len(end["findings"]), "reason": end["reason"]})
        findings += [{"run": run, "index": index, "event": found["event"], "description": found["description"],
                      "state": None} for index, found in enumerate(end["findings"], 1)]
        graph.log(f"  drafter d_{run}: {len(end['findings'])} findings ({end['reason']})")
    random.Random(f"{seed}/{node_id}/order").shuffle(findings)
    return findings


def make_ticket(graph, node_id, finding, findings):
    name = f"{finding['run']}#{finding['index']}"
    covered_by = covering_ticket(finding, findings, graph.view(node_id))
    if covered_by is not None:
        finding.update(state="covered", covered_by=covered_by)
        graph.log(f"{node_id} finding {name} (event {finding['event']}): covered by ticket {covered_by:02d}")
    else:
        kind, value = filtrator_result(filtrate(graph, node_id, finding))
        if kind == "ticket":
            open_ticket(graph, node_id, finding, ticket=value)
        else:
            finding.update(state=kind, why=value[:2000])
            graph.log(f"{node_id} finding {name}: the filtrator — "
                      f"{'rejected' if kind == 'reject' else 'ERROR: ' + value[:200]}")
    graph.save()
    return "ticket" in finding


def filtrate(graph, node_id, finding):
    view, home = graph.view(node_id), f"{graph.view(node_id)}.review"
    os.makedirs(f"{home}/findings", exist_ok=True)
    finding_file = f"{home}/findings/{finding['run']}_{finding['index']}.json"
    with open(finding_file, "w") as f:
        json.dump({key: finding[key] for key in ("run", "event", "description")}, f, ensure_ascii=False, indent=1)
    return graph.session("filtrator", home, f"f_{finding['run']}_{finding['index']}", [
        "--view", view, "--finding", finding_file])


def open_ticket(graph, node_id, finding, ticket):
    graph.state["tickets"] += 1
    number = graph.state["tickets"]
    branch = f"feature/ticket-{number:02d}"
    os.makedirs(f"{graph.out}/tickets", exist_ok=True)
    with open(ticket_file(graph, number), "w") as f:
        json.dump(ticket, f, ensure_ascii=False, indent=1)
    graph.repo.put_branch(branch, graph.nodes[node_id]["commit"])
    finding.update(ticket=ticket, ticket_number=number, branch=branch)
    graph.log(f"{node_id} finding {finding['run']}#{finding['index']}: ticket {number:02d}, "
              f"runs {tickets.runs(ticket)}, branch {branch}")


def ticket_file(graph, number):
    return f"{graph.out}/tickets/ticket-{number:02d}.json"


def covering_ticket(finding, findings, view):
    first_event = json.loads(open(f"{view}/logs/run_{finding['run']}.jsonl").readline())
    is_about_the_prompt = first_event.get("event") == "prompt" and finding["event"] == first_event["n"]
    if is_about_the_prompt:
        return None    # the prompt is one event: two findings there need not be the same failure
    return next((other["ticket_number"] for other in findings
                 if "ticket" in other and names_event(other["ticket"], finding["run"], finding["event"])), None)


def names_event(ticket, run, event):
    return any(item["run"] == run and event in item["steps"] for item in ticket["runs"])


def filtrator_result(end):
    recorded = end.get("reports") or []
    if not recorded:
        return "error", f"the filtrator ended with neither a ticket nor a rejection ({end['reason']})"
    last = recorded[-1]
    return ("reject", last["reject"]) if "reject" in last else ("ticket", last)


def write_until_accepted(graph, node_id, finding):
    view, home = graph.view(node_id), f"{graph.view(node_id)}.write"
    log_of_previous_writer, finding["errors"] = None, []
    for link in range(1, WRITERS_PER_TICKET + 1):
        finding["writers"] = link
        tag = f"{graph.name}_t{finding['ticket_number']:02d}_w{link}"
        graph.log(f"  writer {tag} on {finding['branch']}: start")
        end = graph.session("writer", home, tag, attempt=link, arguments=[
            "--view", view, "--ticket", ticket_file(graph, finding["ticket_number"]), "--branch", finding["branch"],
            *(["--previous", log_of_previous_writer] if log_of_previous_writer else [])])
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
                log_of_previous_writer = log_path(home, tag)
    return None


def add_child(graph, node_id, finding, src):
    node, branch = graph.nodes[node_id], finding["branch"]
    committed = graph.repo.commit_src(branch, src, tickets.commit_message(finding["ticket"]))
    committed_before_a_restart = not committed and graph.repo.head(branch) != node["commit"]
    if not committed and not committed_before_a_restart:
        raise RuntimeError(f"ticket {finding['ticket_number']:02d}: the evaluator accepted src/ that is the same as the parent's")
    child = f"n{finding['ticket_number']:02d}"
    graph.nodes[child] = {"parent": node_id, "branch": branch, "level": node["level"] + 1, "cycle": node["cycle"],
                          "ticket_number": finding["ticket_number"], "number": len(graph.nodes), "score": None,
                          "commit": graph.repo.head()}
    finding["state"] = "ok"
    graph.log(f"{node_id} ticket {finding['ticket_number']:02d}: change accepted, a commit on {branch} — node {child}")
    return child
