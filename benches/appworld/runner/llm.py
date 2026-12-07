"""The model client of AppWorld.

Mirrors AppWorld's LanguageModel as configured for its ReAct agent: no tools; connection errors, 429 and 5xx are
tried again 15 s apart, any other 4xx ends the episode; a reply wrapped in <think>...</think> is split into
reasoning_content and content. One call may take CALL_SECONDS at most."""
import re
import time

import requests

from benches.common import model
from benches.common.model import EpisodeEnd

CALL_SECONDS = 600
THINK = re.compile(r"<(?:think|thinking)>(.*?)</(?:think|thinking)>(.*)", re.DOTALL)


def clean(message):
    """-> the reply as the harness gets it: the content, and the reasoning apart from it."""
    reply = {"role": "assistant", "content": message.get("content")}
    reasoning = None
    if "reasoning_content" in message:
        reasoning = message["reasoning_content"]
    elif "reasoning" in message:
        reasoning = message["reasoning"]
    elif reply["content"]:
        wrapped = THINK.match(reply["content"])
        if wrapped:
            reasoning, reply["content"] = wrapped.group(1), wrapped.group(2)
    if reasoning is not None:
        reply["reasoning_content"] = reasoning
    return reply


class Client(model.Client):
    timeout = (5, CALL_SECONDS)

    def body(self, messages, tools):
        body = {"model": self.generation["model"], "messages": messages, "temperature": self.generation["temperature"],
                "seed": self.generation["seed"]}
        if self.generation["max_tokens"] is not None:
            body["max_tokens"] = self.generation["max_tokens"]
        return body

    def message(self, raw, tools):
        return clean(raw)

    def on_failure(self, failure):
        if isinstance(failure, requests.ReadTimeout):
            raise EpisodeEnd("timeout", f"model call over {CALL_SECONDS} s")

    def on_refusal(self, status, error):
        if 400 <= status < 500 and status != 429:
            raise EpisodeEnd("model error", error)

    def wait(self, attempt):
        if attempt < model.ATTEMPTS - 1:
            time.sleep(15)
