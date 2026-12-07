"""The transport from the roles and the runners to GigaChat at cloud.ru Foundation Models.

    python3 stands/giga_proxy.py --port 8190 --log runs/proxy.jsonl [--par 2]
    the key is read from ~/.config/nrhsi/cloudru.key

The roles and the runners call http://127.0.0.1:PORT/v1/chat/completions, as they call a gateway of the local
stand; the proxy adds the key and the name of the model, sends the request on and returns the answer. What it
changes on the way is only what the service would otherwise refuse or break on:
  - the history of tool calls (one_call_per_message): one call per message of the model, a result for every call,
    no empty result;
  - the limit of a reply (forward): max_tokens is repeated as max_completion_tokens;
  - array parameters of tools (arrays_as_strings, with_arrays_back): declared to the service as strings, returned
    as arrays.
No more than PAR requests are out at a time. 429, 5xx and a broken connection are tried again after a pause; a
refusal of payment or access (401, 402, 403) is returned at once — except a 403 that is the bot-protection page
(HTML, not JSON), which passes by itself and is tried again. Every call is a line of the log: time, status,
seconds, tokens, attempts."""
import argparse
import copy
import json
import os
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

URL = "https://foundation-models.api.cloud.ru/v1/chat/completions"
MODEL = "GigaChat/GigaChat-4-708B-A41"
PROVIDER = {"sort": "price"}
KEY_FILE = "~/.config/nrhsi/cloudru.key"
ANSWER_SECONDS = 900
WAITS = (10, 30, 60, 120, 300, 300)      # seconds to wait before each further attempt
BOT_WAIT = 120                           # the shortest wait after the bot-protection page, seconds
CONNECTION_BROKEN = 599                  # stands for the status of an answer that never came
NO_RESULT, EMPTY = "(no result)", "(empty)"


# ---- the history of tool calls

def one_call_per_message(messages):
    """The history as GigaChat takes it. The service refuses (422) a call without a result and an empty result, and after
    a message of the model with two calls its next reply is 40,000 tokens with neither text nor calls. So a message
    with N calls goes as N messages with one call each, every one followed by its result; a call without a result
    gets NO_RESULT, an empty result becomes EMPTY. The texts of the messages are not changed.
    -> (messages, how many messages were split, how many results were written in)."""
    taken, split, written_in, at = [], 0, 0, 0
    while at < len(messages):
        message = messages[at]
        at += 1
        calls = message.get("tool_calls") if message.get("role") == "assistant" else None
        if not calls:
            if message.get("role") == "tool" and not message.get("content"):
                message, written_in = {**message, "content": EMPTY}, written_in + 1
            taken.append(message)
            continue
        results = {}
        while at < len(messages) and messages[at].get("role") == "tool":
            results.setdefault(messages[at].get("tool_call_id"), messages[at])
            at += 1
        split += len(calls) > 1
        for position, call in enumerate(calls):
            taken.append({**message, "content": message.get("content") if position == 0 else "", "tool_calls": [call]})
            result = results.get(call.get("id"))
            if result is None or not result.get("content"):
                written_in += 1
                result = {"role": "tool", "tool_call_id": call.get("id"), "content": NO_RESULT if result is None else EMPTY}
            taken.append(result)
    return taken, split, written_in


# ---- array parameters of tools

def arrays_as_strings(tools):
    """With an array parameter in a tool's schema GigaChat writes the argument without an end (18 replies of 18 cut by
    length); with the same parameter declared as a string — none of 6 (the model writes "[14]"). So the top-level
    array parameters are declared to the service as strings, their descriptions unchanged.
    -> (the tools for the service, {tool: [its array parameters]})."""
    declared, arrays = [], {}
    for tool in tools or []:
        function = (tool or {}).get("function") or {}
        parameters = (function.get("parameters") or {}).get("properties") or {}
        of_tool = [name for name, schema in parameters.items() if isinstance(schema, dict) and schema.get("type") == "array"]
        if of_tool:
            tool = copy.deepcopy(tool)
            for name in of_tool:
                schema = tool["function"]["parameters"]["properties"][name]
                schema.pop("items", None)
                schema["type"] = "string"
            arrays[function.get("name")] = of_tool
        declared.append(tool)
    return declared, arrays


def with_array_arguments(call, arrays, convert):
    """The call with its array arguments passed through `convert`; arguments that do not parse stay as they are."""
    function = call.get("function") or {}
    try:
        arguments = json.loads(function.get("arguments") or "")
    except ValueError:
        return call
    of_tool = arrays.get(function.get("name")) or []
    if not isinstance(arguments, dict) or not any(name in arguments for name in of_tool):
        return call
    arguments = {name: convert(value) if name in of_tool else value for name, value in arguments.items()}
    return {**call, "function": {**function, "arguments": json.dumps(arguments, ensure_ascii=False)}}


def as_string(value):
    return json.dumps(value, ensure_ascii=False) if isinstance(value, list) else value


def as_array(value):
    """"[14]" -> [14]; "14" -> [14]; "14, 15" -> [14, 15]; anything else stays (the tool answers with its own refusal)."""
    if not isinstance(value, str):
        return value
    try:
        parsed = json.loads(value)
    except ValueError:
        parts = [part.strip() for part in value.split(",")]
        return [int(part) for part in parts] if parts and all(part.lstrip("-").isdigit() for part in parts) else value
    if isinstance(parsed, list):
        return parsed
    return [parsed] if isinstance(parsed, (int, str)) and not isinstance(parsed, bool) else value


def earlier_calls_as_declared(messages, arrays):
    """The model sees its earlier calls as it wrote them: the array arguments as strings."""
    return [{**message, "tool_calls": [with_array_arguments(call, arrays, as_string) for call in message["tool_calls"]]}
            if message.get("role") == "assistant" and message.get("tool_calls") else message for message in messages]


def with_arrays_back(answer, arrays):
    """The answer of the service (bytes): the array arguments of the model's calls are arrays again."""
    try:
        parsed = json.loads(answer)
        message = parsed["choices"][0]["message"]
        if not message.get("tool_calls"):
            return answer
        message["tool_calls"] = [with_array_arguments(call, arrays, as_array) for call in message["tool_calls"]]
        return json.dumps(parsed, ensure_ascii=False).encode()
    except (ValueError, KeyError, IndexError, TypeError):
        return answer


# ---- the way to the service

class Proxy:
    def __init__(self, key, parallel, log_path):
        self.key, self.log_path = key, log_path
        self.out_at_a_time, self.log_lock = threading.Semaphore(parallel), threading.Lock()
        os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)

    def note(self, **fields):
        with self.log_lock, open(self.log_path, "a") as log:
            log.write(json.dumps({"t": time.strftime("%Y-%m-%d %H:%M:%S"), **fields}, ensure_ascii=False) + "\n")

    def answer(self, body, received):
        """A request of a role or a runner -> (status, the body of the answer in bytes)."""
        arrived = time.time()
        split = written_in = 0
        if isinstance(body.get("messages"), list):
            body["messages"], split, written_in = one_call_per_message(body["messages"])
        arrays = {}
        if body.get("tools"):
            body["tools"], arrays = arrays_as_strings(body["tools"])
        if arrays and isinstance(body.get("messages"), list):
            body["messages"] = earlier_calls_as_declared(body["messages"], arrays)
        with self.out_at_a_time:
            in_queue = time.time() - arrived
            status, answer, attempts = self.forward(body)
        if status == 200 and arrays:
            answer = with_arrays_back(answer, arrays)
        usage = None
        if status == 200:
            try:
                usage = json.loads(answer).get("usage")
            except ValueError:
                pass
        self.note(event="call", code=status, sec=round(time.time() - received, 1), queue_sec=round(in_queue, 1),
                  tries=attempts, usage=usage, messages=len(body.get("messages") or []), tools=len(body.get("tools") or []),
                  **({"split": split, "added": written_in} if split or written_in else {}),
                  **({"text": answer.decode(errors="replace")[:500]} if status != 200 else {}))
        return status, answer

    def forward(self, body):
        """-> (status, the body of the answer in bytes, the number of attempts)."""
        body = {**body, "model": MODEL, "provider": PROVIDER}
        # max_tokens does not limit a tool call here (a call of 17,000 tokens at max_tokens 200); max_completion_tokens
        # does, and it counts the reasoning too — so the limit is the profile's max_tokens plus its thinking budget
        if isinstance(body.get("max_tokens"), int) and "max_completion_tokens" not in body:
            body["max_completion_tokens"] = body["max_tokens"] + (body.get("thinking_budget") or 0)
        data = json.dumps(body).encode()
        headers = {"Authorization": "Bearer " + self.key, "Content-Type": "application/json"}
        for attempt in range(1, len(WAITS) + 2):
            try:
                with urllib.request.urlopen(urllib.request.Request(URL, data=data, headers=headers),
                                            timeout=ANSWER_SECONDS) as response:
                    return response.status, response.read(), attempt
            except urllib.error.HTTPError as refusal:
                status, text = refusal.code, refusal.read()
            except Exception as failure:  # noqa: BLE001
                status, text = CONNECTION_BROKEN, json.dumps({"error": f"{type(failure).__name__}: {failure}"}).encode()
            bot_page = status == 403 and b"not a bot" in text
            passes_by_itself = status in (429, CONNECTION_BROKEN) or status >= 500 or bot_page
            if not passes_by_itself or attempt > len(WAITS):
                return status, text, attempt
            wait = max(WAITS[attempt - 1], BOT_WAIT) if bot_page else WAITS[attempt - 1]
            self.note(event="retry", code=status, wait=wait, text=text.decode(errors="replace")[:300])
            time.sleep(wait)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *arguments):
        pass

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        received = time.time()
        try:
            body = json.loads(raw)
        except ValueError:
            body = None
        if isinstance(body, dict) and self.path.endswith("/chat/completions"):
            status, answer = self.server.proxy.answer(body, received)
        else:
            status, answer = 400, b'{"error": "expected a JSON object at /v1/chat/completions"}'
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--log", required=True)
    parser.add_argument("--par", type=int, default=2, help="requests out at a time")
    arguments = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", arguments.port), Handler)
    server.proxy = Proxy(open(os.path.expanduser(KEY_FILE)).read().strip(), arguments.par, arguments.log)
    server.proxy.note(event="start", port=arguments.port, par=arguments.par, model=MODEL)
    server.serve_forever()


if __name__ == "__main__":
    main()
