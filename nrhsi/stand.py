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

    def section(self, role):
        return self.profile.get(role) or self.profile["agent"]

    def url(self, gateway):
        return f"http://127.0.0.1:{self.profile['gateways'][gateway]['port']}/v1"

    def generation(self, role, bench=None):
        """What a request of the role is made with: its parameters, the address, the model.
        role: "executor" with its benchmark, or a role of the method."""
        section = self.section(role)
        parameters = dict(section[bench]) if bench else {k: v for k, v in section.items() if k != "gateway"}
        return {**parameters, "url": self.url(section["gateway"]), "model": self.profile["model"],
                "thinking": parameters.get("thinking", False)}

    def checked(self, roles):
        """The live stand against the profile, for the gateways of `roles` -> the record for a log.
        A mismatch ends the process: nothing is measured on a stand that is not the named one."""
        gateways = sorted({self.section(role)["gateway"] for role in roles})
        if self.profile.get("remote"):
            found, problems = {"worker": {"remote": self.profile["remote"]}, "gateways": {}}, []
        else:
            found, problems = self.worker()
        for gateway in gateways:
            listeners, wrong = self.listeners(gateway)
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

    def worker(self):
        """The local worker: as many processes on its port as the profile says, each with the profile's QWEN_*
        environment ("~" in a value of the profile is the home directory)."""
        spec, problems = self.profile["worker"], []
        expected = {name: os.path.expanduser(value) for name, value in spec["env"].items()}
        workers = {pid: environment(pid, "QWEN_") for pid in listening(spec["port"])}
        if len(workers) != spec["count"]:
            problems.append(f"worker: {len(workers)} listeners on :{spec['port']}, expected {spec['count']}")
        for pid, env in workers.items():
            if env != expected:
                problems.append(f"worker {pid}: QWEN_* env differs: {sorted(set(env.items()) ^ set(expected.items()))}")
        return {"worker": workers, "gateways": {}}, problems

    def listeners(self, gateway):
        """One process on the gateway's port; of a local stand — with the profile's command and GATEWAY_* environment."""
        spec, remote = self.profile["gateways"][gateway], self.profile.get("remote")
        found = [{"pid": pid, "cmd": run("ps", "-o", "command=", "-p", pid).strip(),
                  **({} if remote else {"env": environment(pid, "GATEWAY_")})} for pid in listening(spec["port"])]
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
        """One request: the model named in the answer, max_tokens kept, reasoning present exactly where the profile
        says. Of a remote model only the name is checked: the service keeps neither of the other two."""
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
        if profile.get("remote"):
            named = str(answer.get("model")).startswith(profile["served_model"])
            return seen, [] if named else [f"{gateway}: the reply names model {answer.get('model')!r}, "
                                           f"expected {profile['served_model']!r}..."]
        problems = []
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
    """One request to a gateway -> the response of the chat API."""
    request = urllib.request.Request(url + "/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer x"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def run(*command):
    return subprocess.run(command, capture_output=True, text=True).stdout


def listening(port):
    """-> the pids of the processes listening on the port."""
    return run("lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t").split()


def environment(pid, prefix):
    """-> the variables of the process whose names start with `prefix`."""
    words = run("ps", "eww", "-p", str(pid)).split()
    return {name: value for name, _, value in (word.partition("=") for word in words) if name.startswith(prefix)}
