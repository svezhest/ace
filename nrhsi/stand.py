"""A stand: the model a graph runs on and how it is called — one profile, stands/NAME.json.

A profile names the model, the gateways it is served through (those of the local worker, or a proxy to a remote
service), and the generation parameters: of the harness being improved (`executor`, per benchmark) and of the
roles (`agent`; a role with a section of its own — `filtrator`, `evaluator` — uses that one).

Every run and every session names its profile, checks the live stand against it before the first call and writes
both into its log. Another mode — other sampling, thinking on or off — is another profile in git, never a flag.
The check only reads (lsof, ps) and sends one short request per gateway."""
import hashlib
import json
import os
import subprocess
import urllib.request

from nrhsi import ROOT

DIR = os.path.join(ROOT, "stands")
PROBE = "Write the numbers from 1 to 40, separated by spaces."


class Stand:
    def __init__(self, name):
        self.name, self.path = name, os.path.join(DIR, f"{name}.json")
        raw = open(self.path, "rb").read()
        self.sha, self.profile = hashlib.sha256(raw).hexdigest()[:16], json.loads(raw)
        assert self.profile["name"] == name, f"{self.path}: name {self.profile['name']!r} != {name!r}"
        self.context_window = self.profile["context_window"]
        self.counts_tokens = self.profile.get("counts_tokens", False)

    def section(self, role):
        return self.profile.get(role) or self.profile["agent"]

    def url(self, gateway):
        return f"http://127.0.0.1:{self.profile['gateways'][gateway]['port']}/v1"

    def generation(self, role, bench=None):
        section = self.section(role)
        parameters = dict(section[bench]) if bench else {name: value for name, value in section.items() if name != "gateway"}
        return {**parameters, "url": self.url(section["gateway"]), "model": self.profile["model"],
                "thinking": parameters.get("thinking", False)}

    def check_against_profile(self, roles):
        gateways = sorted({self.section(role)["gateway"] for role in roles})
        if self.profile.get("remote"):
            found, problems = {"worker": {"remote": self.profile["remote"]}, "gateways": {}}, []
        else:
            found, problems = self.check_worker()
        for gateway in gateways:
            listeners, wrong = self.check_listener(gateway)
            found["gateways"][gateway] = listeners
            problems += wrong
            if not problems:
                try:
                    found[f"probe_{gateway}"], wrong = self.probe(gateway)
                    problems += wrong
                except Exception as error:
                    problems.append(f"{gateway}: probe failed: {error!r}")
        if problems:
            raise SystemExit(f"stand does not match profile {self.name!r} ({self.path}):\n  - "
                             + "\n  - ".join(problems))
        return {"name": self.name, "sha": self.sha, "profile": self.profile, "check": found}

    def check_worker(self):
        spec, problems = self.profile["worker"], []
        expected = {name: os.path.expanduser(value) for name, value in spec["env"].items()}
        workers = {pid: environment_of(pid, "QWEN_") for pid in pids_listening_on(spec["port"])}
        if len(workers) != spec["count"]:
            problems.append(f"worker: {len(workers)} listeners on :{spec['port']}, expected {spec['count']}")
        for pid, env in workers.items():
            if env != expected:
                problems.append(f"worker {pid}: QWEN_* env differs: {sorted(set(env.items()) ^ set(expected.items()))}")
        return {"worker": workers, "gateways": {}}, problems

    def check_listener(self, gateway):
        spec, remote = self.profile["gateways"][gateway], self.profile.get("remote")
        found = [{"pid": pid, "cmd": run("ps", "-o", "command=", "-p", pid).strip(),
                  **({} if remote else {"env": environment_of(pid, "GATEWAY_")})} for pid in pids_listening_on(spec["port"])]
        if len(found) != 1:
            return found, [f"{gateway}: {len(found)} listeners on :{spec['port']}, expected 1"]
        problems = []
        if not remote and found[0]["cmd"] != spec["cmd"]:
            problems.append(f"{gateway}: :{spec['port']} is served by {found[0]['cmd']!r}, expected {spec['cmd']!r}")
        if not remote and found[0]["env"] != spec["env"]:
            differs = sorted(set(found[0]["env"].items()) ^ set(spec["env"].items()))
            problems.append(f"{gateway}: GATEWAY_* env differs: {differs}")
        return found, problems

    def probe(self, gateway):
        spec, profile = self.profile["gateways"][gateway], self.profile
        body = {"model": profile["model"], "temperature": 0.0, "max_tokens": 6,
                "messages": [{"role": "user", "content": PROBE}]}
        if spec["thinking"]:
            body.update(max_tokens=80, enable_thinking=True, thinking_budget=16)
        answer = chat(self.url(gateway), body, timeout=300)
        choice, usage = answer["choices"][0], answer.get("usage") or {}
        reasoning = choice["message"].get("reasoning") or choice["message"].get("reasoning_content") or ""
        seen = {"model": answer.get("model"), "finish_reason": choice.get("finish_reason"), "usage": usage,
                "reasoning_chars": len(reasoning)}
        if profile.get("remote"):    # a remote service keeps neither max_tokens nor the switch of thinking
            named = str(answer.get("model")).startswith(profile["served_model"])
            return seen, [] if named else [f"{gateway}: the reply names model {answer.get('model')!r}, "
                                           f"expected {profile['served_model']!r}..."]
        problems = []
        if self.counts_tokens:
            seen["prompt_tokens_counted"] = tokens_of_prompt(self.url(gateway), body, timeout=300)
            if seen["prompt_tokens_counted"] != usage.get("prompt_tokens"):
                problems.append(f"{gateway}: /tokenize counts {seen['prompt_tokens_counted']} tokens of the prompt, "
                                f"the reply to the same request says {usage.get('prompt_tokens')}")
        if answer.get("model") != profile["served_model"]:
            problems.append(f"{gateway}: the reply names model {answer.get('model')!r}, "
                            f"expected {profile['served_model']!r}")
        if (usage.get("completion_tokens") or 0) > body["max_tokens"]:
            problems.append(f"{gateway}: max_tokens {body['max_tokens']} not kept "
                            f"({usage.get('completion_tokens')} tokens)")
        if bool(reasoning) != spec["thinking"]:
            problems.append(f"{gateway}: reasoning {'present' if reasoning else 'absent'}, "
                            f"profile thinking={spec['thinking']}")
        return seen, problems


def chat(url, body, timeout):
    return post(url + "/chat/completions", body, timeout)


def tokens_of_prompt(url, chat_body, timeout):    # what usage.prompt_tokens of the reply to this body would be
    return post(url.removesuffix("/v1") + "/tokenize", chat_body, timeout)["count"]


def post(url, body, timeout):
    request = urllib.request.Request(url, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer x"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def run(*command):
    return subprocess.run(command, capture_output=True, text=True).stdout


def pids_listening_on(port):
    return run("lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t").split()


def environment_of(pid, prefix):
    words = run("ps", "eww", "-p", str(pid)).split()
    return {name: value for name, _, value in (word.partition("=") for word in words) if name.startswith(prefix)}
