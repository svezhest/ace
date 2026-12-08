"""A model that says what it is told to: a local chat-completions server for comparing two agents.

Each agent gets a URL of its own, `url_for(agent, lines)`, and is answered with `lines` in order — the same lines
for both agents of a comparison. The server keeps every request body, so afterwards `requests_of(agent)` is what
that agent asked the model, call by call."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

USAGE = {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}


class Refusal:
    """A line the server answers with an HTTP error instead of a reply."""

    def __init__(self, status, text):
        self.status, self.text = status, text


class ScriptedModel:
    def __init__(self):
        self.lines, self.requests = {}, {}
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self.handler())
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def url_for(self, agent, lines, repeat=False):
        self.lines[agent], self.requests[agent] = {"lines": list(lines), "repeat": repeat}, []
        return f"http://127.0.0.1:{self.server.server_port}/{agent}/v1"

    def requests_of(self, agent):
        return self.requests[agent]

    def next_line(self, agent):
        script, said = self.lines[agent], len(self.requests[agent]) - 1
        if script["repeat"]:
            return script["lines"][said % len(script["lines"])]
        return script["lines"][said] if said < len(script["lines"]) else Refusal(500, "the script has no more lines")

    def handler(model):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *arguments):
                pass

            def do_POST(self):
                agent = self.path.strip("/").split("/")[0]
                model.requests[agent].append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                line = model.next_line(agent)
                if isinstance(line, Refusal):
                    return self.answer(line.status, {"error": {"message": line.text, "type": "invalid_request_error"}})
                message = line if isinstance(line, dict) else {"role": "assistant", "content": line}
                self.answer(200, {"id": "scripted", "object": "chat.completion", "created": 0, "model": "scripted",
                                  "choices": [{"index": 0, "message": message, "finish_reason": "stop"}], "usage": USAGE})

            def answer(self, status, value):
                data = json.dumps(value, ensure_ascii=False).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        return Handler
