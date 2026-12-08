"""The model client of ScienceWorld.

Mirrors the `llm` library's OpenAI client as TALES's zero-shot agent calls it: no tools, the reply's text as the
model wrote it. A refused call is tried again unless the request itself is at fault (4xx other than 429)."""
import time

from benches.common import model
from benches.common.model import EpisodeEnd

CALL_SECONDS = 600


class Client(model.Client):
    timeout = (5, CALL_SECONDS)

    def body(self, messages, tools):
        return {"model": self.generation["model"], "messages": messages, "stream": False,
                "max_tokens": self.generation["max_tokens"], "seed": self.generation["seed"],
                "temperature": self.generation["temperature"]}

    def message(self, raw, tools):
        reply = {"role": "assistant", "content": raw.get("content")}
        if raw.get("reasoning_content") is not None:
            reply["reasoning_content"] = raw["reasoning_content"]
        return reply

    def on_refusal(self, status, error):
        if 400 <= status < 500 and status != 429:
            raise EpisodeEnd("model error", error)

    def wait(self, attempt):
        time.sleep(2 ** attempt)
