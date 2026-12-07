"""The transport from the roles and the runners to GigaChat at cloud.ru Foundation Models.

    python3 stands/giga_proxy.py --port 8190 --log runs/proxy.jsonl [--par 2]
    the key is read from ~/.config/nrhsi/cloudru.key

The roles and the runners call http://127.0.0.1:PORT/v1/chat/completions, as they call a gateway of the local
stand; the proxy adds the key and the name of the model, sends the request on and returns the answer. The messages
and the tools go as they came. The limit of a reply is repeated in the service's own field (forward).
No more than PAR requests are out at a time. 429, 5xx and a broken connection are tried again after a pause; a
refusal of payment or access (401, 402, 403) is returned at once — except a 403 that is the bot-protection page
(HTML, not JSON), which passes by itself and is tried again. Every call is a line of the log: time, status,
seconds, tokens, attempts."""
import argparse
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
        arrived = time.time()
        with self.out_at_a_time:
            in_queue = time.time() - arrived
            status, answer, attempts = self.forward(body)
        usage = None
        if status == 200:
            try:
                usage = json.loads(answer).get("usage")
            except ValueError:
                pass
        self.note(event="call", code=status, sec=round(time.time() - received, 1), queue_sec=round(in_queue, 1),
                  tries=attempts, usage=usage, messages=len(body.get("messages") or []), tools=len(body.get("tools") or []),
                  **({"text": answer.decode(errors="replace")[:500]} if status != 200 else {}))
        return status, answer

    def forward(self, body):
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
