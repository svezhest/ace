"""A ticket: one failure of the harness, described, with the runs and the events where it shows.

{"description": …, "runs": [{"run": N, "steps": [event, …], "explanation": …}, …]}"""
import json

from nrhsi import prompts


def load(path):
    return json.load(open(path))


def runs(ticket):
    return [item["run"] for item in ticket["runs"]]


def text(ticket):
    """The ticket as the writer and the evaluator read it."""
    named = [str(run) for run in sorted(runs(ticket))]
    where = "\n".join(f"- run {item['run']}, events {', '.join(map(str, item['steps']))}: {item['explanation'].strip()}"
                      for item in ticket["runs"])
    return prompts.text(
        "common/ticket.md", description=ticket["description"].strip(), where=where,
        runs=f"run {named[0]}" if len(named) == 1 else "runs " + ", ".join(named[:-1]) + f" and {named[-1]}",
        them="it" if len(named) == 1 else "them")


def commit_message(ticket):
    """The ticket without its heading line: what the commit of the change says it is for."""
    heading, body = text(ticket).split("\n", 1)
    return body.strip() + "\n"
