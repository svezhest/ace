"""A model on a stand: a conversation in, a parsed reply out, a log."""
import json
import time
import urllib.error
from dataclasses import dataclass

from nrhsi import prompts
from nrhsi.stand import Stand, chat


class ModelError(Exception):
    """The model did not give a usable reply."""


@dataclass
class Reply:
    content: str
    reasoning: str | None
    calls: list
    malformed_calls: int
    finish_reason: str | None
    usage: dict

    @property
    def cut(self):
        return self.finish_reason == "length"

    @classmethod
    def parse(cls, response):
        """The response of the chat API -> Reply; ValueError says what is wrong with it."""
        try:
            choice = response["choices"][0]
            message = choice["message"]
            assert isinstance(message, dict)
        except (KeyError, IndexError, TypeError, AssertionError):
            raise ValueError("no message in the response") from None
        raw_calls = message.get("tool_calls") or []
        if not isinstance(raw_calls, list):
            raw_calls, malformed = [], 1
        else:
            malformed = 0
        calls = []
        for raw in raw_calls:
            function = raw.get("function") if isinstance(raw, dict) else None
            name = function.get("name") if isinstance(function, dict) else None
            if not isinstance(name, str) or not name:
                malformed += 1
                continue
            arguments = function.get("arguments")
            if not isinstance(arguments, str):
                arguments = "" if arguments is None else json.dumps(arguments, ensure_ascii=False)
            call_id = raw.get("id")
            calls.append({"id": call_id if isinstance(call_id, str) and call_id else None,
                          "name": name, "arguments": arguments})
        content = message.get("content")
        if content is not None and not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False)
        reasoning = message.get("reasoning") or message.get("reasoning_content")
        usage = response.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        finish_reason = choice.get("finish_reason")
        return cls(content or "", reasoning if isinstance(reasoning, str) else None, calls, malformed,
                   finish_reason if isinstance(finish_reason, str) else None, usage)

    def tokens_kept(self):
        """Tokens of the reply that stay in the conversation: the reasoning is not sent back."""
        generated = self.usage.get("completion_tokens") or 0
        if not self.reasoning:
            return generated
        counted = (self.usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
        return max(0, generated - (counted if isinstance(counted, int) else estimate_tokens(self.reasoning)))


def estimate_tokens(text):
    return int(len(text) / 3.0) + 8


class BasicAgent:
    role = None
    bad_response_retries = 2
    retry_pause_seconds = 5
    request_timeout_seconds = 1800
    request_extra = {}

    def __init__(self, stand_name, log_path=None):
        self.stand = Stand(stand_name)
        self.generation = self.stand.generation(self.role)
        self.window = self.stand.context_window
        self.notes = {**prompts.notes("common"), **prompts.notes(self.role)}
        self.log_file = open(log_path, "w", encoding="utf-8", errors="backslashreplace") if log_path else None

    def log(self, record):
        self.log_file.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.log_file.flush()

    def ask(self, messages, seed, tools=None):
        """-> Reply. A response that cannot be parsed is asked for again; ModelError if the model cannot be reached."""
        for attempt in range(self.bad_response_retries + 1):
            response = self.send(messages, seed, tools)
            try:
                return Reply.parse(response)
            except ValueError as problem:
                if attempt == self.bad_response_retries:
                    raise ModelError(f"bad response: {problem}") from None
                time.sleep(self.retry_pause_seconds)

    def send(self, messages, seed, tools):
        generation = self.generation
        body = {"model": generation["model"], "messages": messages, "temperature": generation["temperature"],
                "seed": seed, "max_tokens": generation["max_tokens"], **self.request_extra,
                **(generation.get("sampling") or {})}
        if generation["thinking"]:
            body["enable_thinking"] = True
            if generation.get("think_budget"):
                body["thinking_budget"] = generation["think_budget"]
        if tools:
            body["tools"] = tools
        try:
            return chat(generation["url"], body, self.request_timeout_seconds)
        except urllib.error.HTTPError as refusal:
            raise ModelError(f"HTTP {refusal.code}: {refusal.read().decode(errors='replace')[:500]}") from None
        except Exception as error:
            raise ModelError(f"{type(error).__name__}: {error}") from None
