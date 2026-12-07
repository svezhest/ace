"""One episode of a harness on a task that takes the model's reply as it is."""
import time

from benches.common.episode import harness_of, how_it_ended, result, run_harness
from benches.common.reply.events import Recorder, events, honest
from benches.common.reply.llm import Client


def play(job, task):
    """`task` is the benchmark's side of the episode: start(), interact(reply), end_of(status), won(), close()."""
    bridge, harness = harness_of(job["src"])
    started = time.time()
    recorder = Recorder(task)
    episode = bridge.Episode(recorder)
    llm = Client(job["gen"], job["wall_limit"])
    conversation, reason, detail = run_harness(harness, bridge, episode, llm)
    is_honest = honest(recorder.sent(), llm.outputs)
    if not is_honest:
        reason, detail = "harness error", "a message handed to the task is not a model reply"
    elif task.won():
        reason = "success"
    elif reason is None:
        reason = how_it_ended(episode.end)
    task.close()
    return result(job, started, llm, conversation, reason, detail, episode, is_honest,
                  events(conversation, recorder, episode.end, job["src"], llm.outputs, llm.requests, llm.tools),
                  env_steps=recorder.env_steps())
