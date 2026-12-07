"""The model client of the tasks that take a reply with tool calls.

Mirrors the Harness-R1 rollout client (AgentBench HTTPAgent.inference_openai): the tools are passed as they are,
transport errors are tried again, and a tool call written as text in `content` is moved into `tool_calls`."""
import json
import re
import time
import uuid

from benches.common import model

TOOL_CALL_BLOCK = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.S | re.I)


def without_fence(text):
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.I)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def calls_in(payload, allowed):
    """-> the tool calls a parsed JSON value holds: an object with a name and arguments, or a list of such."""
    calls = []
    for item in payload if isinstance(payload, list) else [payload]:
        if not isinstance(item, dict):
            continue
        name = item.get("name") or item.get("tool_name")
        arguments = item.get("arguments", item.get("parameters", {}))
        if isinstance(item.get("function"), dict):
            name = item["function"].get("name", name)
            arguments = item["function"].get("arguments", arguments)
        if not isinstance(name, str) or (allowed and name not in allowed):
            continue
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except Exception:
                arguments = {"value": arguments}
        calls.append({"id": "call_" + uuid.uuid4().hex[:24], "type": "function",
                      "function": {"name": name, "arguments": json.dumps(arguments, ensure_ascii=False)}})
    return calls


def rescue_tool_calls(message, tools):
    """A reply without tool calls whose text is one: in <tool_call> blocks, or as the whole content."""
    if message.get("tool_calls") or not isinstance(message.get("content"), str):
        return message
    allowed = {tool["function"]["name"] for tool in tools or []}
    calls = []
    for block in TOOL_CALL_BLOCK.findall(message["content"]):
        try:
            calls += calls_in(json.loads(without_fence(block)), allowed)
        except Exception:
            pass
    if not calls:
        try:
            calls = calls_in(json.loads(without_fence(message["content"])), allowed)
        except Exception:
            calls = []
    return dict(message, tool_calls=calls) if calls else message


def clean(message):
    """-> the reply as the harness gets it: the role, the content and the tool calls, nothing else."""
    reply = {"role": "assistant", "content": message.get("content")}
    if message.get("tool_calls"):
        reply["tool_calls"] = [{"id": call.get("id"), "type": call.get("type", "function"),
                                "function": {"name": call["function"].get("name"),
                                             "arguments": call["function"].get("arguments")}}
                               for call in message["tool_calls"]]
    return reply


class Client(model.Client):
    timeout = 900

    def body(self, messages, tools):
        body = {"model": self.generation["model"], "messages": messages, "max_tokens": self.generation["max_tokens"],
                "temperature": self.generation["temperature"]}
        if tools:
            body["tools"] = tools
        return body

    def message(self, raw, tools):
        return clean(rescue_tool_calls(raw, tools))

    def wait(self, attempt):
        time.sleep(attempt + 2)
