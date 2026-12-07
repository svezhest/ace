"""The model as a harness calls it: llm(messages, tools) -> the assistant's message. One Client per episode.

It is outside src/, so no change of the harness can touch it: it keeps the episode's wall clock and records
what the event log and the runner's checks are made of."""
import copy
import time

import requests

ATTEMPTS = 3
CONTEXT_WORDS = (("prompt", "context", "tokens"),
                 ("limit", "exceed", "max", "long", "much", "many", "reach", "over", "up", "beyond"))


class EpisodeEnd(Exception):
    def __init__(self, reason, detail=""):
        super().__init__(reason)
        self.reason, self.detail = reason, detail


def is_context_error(text):
    text = text.lower()
    return all(any(word in text for word in group) for group in CONTEXT_WORDS)


class Client:
    """A benchmark's client says what a request holds (body) and how long it may take (timeout), what of the answer
    is the reply (message), which failures end the episode at once (on_failure, on_refusal) and how long to wait
    before the next attempt."""

    def __init__(self, generation, wall_limit):
        self.url, self.generation = generation["url"].rstrip("/") + "/chat/completions", generation
        self.deadline = time.time() + wall_limit
        self.conversation = None  # the harness's own list of messages, as of the last call
        self.requests = []        # the messages of every call, copied
        self.tools = None         # the tools of the first call
        self.calls = []           # per call: seconds, prompt and completion tokens, finish reason
        self.outputs = []         # the replies, as they were returned to the harness

    def __call__(self, messages, tools=None):
        self.conversation = messages
        if time.time() > self.deadline:
            raise EpisodeEnd("timeout")
        if not self.requests:
            self.tools = copy.deepcopy(tools)
        self.requests.append(copy.deepcopy(messages))
        error = ""
        for attempt in range(ATTEMPTS):
            started = time.time()
            try:
                response = requests.post(self.url, json=self.body(messages, tools), timeout=self.timeout,
                                         headers={"Authorization": "Bearer x"})
            except Exception as failure:
                self.on_failure(failure)
                error = repr(failure)
            else:
                if response.status_code == 200:
                    return self.reply(response.json(), started, tools)
                if is_context_error(response.text):
                    raise EpisodeEnd("context exhausted", response.text[:300])
                error = f"HTTP {response.status_code}: {response.text[:300]}"
                self.on_refusal(response.status_code, error)
            self.wait(attempt)
        raise EpisodeEnd("model error", error)

    def reply(self, answer, started, tools):
        choice, usage = answer["choices"][0], answer.get("usage") or {}
        message = self.message(choice["message"], tools)
        self.calls.append({"sec": round(time.time() - started, 2), "prompt_tokens": usage.get("prompt_tokens"),
                           "completion_tokens": usage.get("completion_tokens"),
                           "finish_reason": choice.get("finish_reason")})
        self.outputs.append(copy.deepcopy(message))
        return message

    def body(self, messages, tools):
        raise NotImplementedError

    def message(self, raw, tools):
        raise NotImplementedError

    def on_failure(self, failure):
        pass

    def on_refusal(self, status, error):
        pass

    def wait(self, attempt):
        raise NotImplementedError
