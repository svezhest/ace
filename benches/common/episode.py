"""Playing an episode, whatever the benchmark: the harness runs under the stand's guard, and the runner keeps how
it went."""
import sys
import time
import traceback

from benches.common.model import EpisodeEnd
from nrhsi.replay.recording import same


def harness_of(src):
    """-> (bridge, harness): the modules of src/, the harness that plays the episode."""
    sys.path.insert(0, src)
    import bridge
    import harness
    return bridge, harness


def run_harness(harness, bridge, episode, llm):
    """-> (the conversation, why the episode was cut short — None if it was not, the detail of that)"""
    conversation, reason, detail = None, None, ""
    try:
        conversation = harness.run(episode, bridge.guard(episode, llm))
    except bridge.Loop:
        pass
    except EpisodeEnd as end:
        reason, detail = end.reason, end.detail
    except Exception:
        reason, detail = "harness error", traceback.format_exc(limit=5)
    if not isinstance(conversation, list):
        conversation = llm.conversation or []
    return conversation, reason, detail


def how_it_ended(end):
    """The reason of a run that neither succeeded nor was cut short, from the bridge's record of the end."""
    if end is None:
        return "harness stopped early"
    if end.get("detail") in ("repeated action", "repeated reply"):
        return end["detail"]
    return end["reason"]


def result(job, started, llm, conversation, reason, detail, episode, events, **of_the_benchmark):
    """-> what the runner keeps of the episode: its line of results.jsonl, its events, its line of meta.jsonl."""
    ok = reason == "success"
    prompt_tokens = [call["prompt_tokens"] or 0 for call in llm.calls]
    append_only = all(same(request, conversation[:len(request)]) for request in llm.requests)
    return {"run": job["run"], "ok": ok, "reason": reason, "events": events,
            "meta": {"run": job["run"], "task": job["task"], "ok": ok, "reason": reason, "detail": detail,
                     "end": episode.end, "sec": round(time.time() - started, 1),
                     "model_calls": len(llm.calls), "steps": episode.steps, **of_the_benchmark,
                     "max_prompt_tokens": max(prompt_tokens, default=0),
                     "completion_tokens": sum(call["completion_tokens"] or 0 for call in llm.calls),
                     "append_only": append_only, "calls": llm.calls}}
