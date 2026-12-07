"""The state of a graph and its main loop."""
import json
import os
import time

from nrhsi import ROOT
from nrhsi.bench import Bench
from nrhsi.git import git
from nrhsi.graph import sessions
from nrhsi.graph.expand import expand
from nrhsi.graph.measure import measure
from nrhsi.graph.merge import LEAVES_PER_MERGE, merge
from nrhsi.graph.repo import Repo


class Stop(Exception):
    pass


class Graph:
    def __init__(self, options):
        self.options = options
        self.out = os.path.realpath(options.out)
        self.name = os.path.basename(self.out)
        self.bench = Bench(options.bench)
        self.repo = Repo(f"{self.out}/repo")
        self.state_path = f"{self.out}/graph.json"
        os.makedirs(f"{self.out}/nodes", exist_ok=True)
        saved = os.path.exists(self.state_path)
        self.state = json.load(open(self.state_path)) if saved else {"nodes": {}, "tickets": 0, "merges": {}, "starts": []}
        self.nodes = self.state["nodes"]

    def save(self):
        with open(self.state_path + ".tmp", "w") as f:
            json.dump(self.state, f, indent=1, ensure_ascii=False)
        os.replace(self.state_path + ".tmp", self.state_path)

    def log(self, message):
        print(f"{time.strftime('%d.%m %H:%M:%S')} {message}", flush=True)

    def view(self, node_id):
        return f"{self.out}/nodes/{node_id}"

    def stop_if_asked(self):
        if os.path.exists(f"{self.out}/STOP"):
            raise Stop("the file STOP")

    def session(self, role, home, tag, arguments, attempt=1):
        seed_of_this_attempt = self.options.seed + attempt - 1
        of_every_session = ["--bench", self.bench.name, "--repo", self.repo.path, "--stand", self.options.stand,
                            "--seed", str(seed_of_this_attempt)]
        return sessions.run(role, home, tag, of_every_session + arguments, self.log, before_start=self.stop_if_asked)

    @staticmethod
    def root_id(cycle):
        return f"c{cycle}"

    def add_root(self, cycle, **more):
        self.nodes[self.root_id(cycle)] = {"parent": None, "branch": "develop", "level": 0, "cycle": cycle,
                                           "number": len(self.nodes), "score": None, **more}
        return self.root_id(cycle)

    def run(self):
        code = git(ROOT, "rev-parse", "--short", "HEAD", check=False).strip()
        self.state["starts"].append({"time": time.strftime("%Y-%m-%d %H:%M"), "code": code,
                                     "options": vars(self.options)})
        self.state["end"] = None
        self.repo.start(self.bench, self.options.harness)
        if not self.nodes:
            self.add_root(1)
        self.save()
        self.log(f"graph {self.name} on {self.bench.name}: start, code {code}")
        try:
            self.cycles()
        except Stop as stop:
            self.end(str(stop))
        except sessions.SessionKeepsFailing as error:
            self.end(f"a role failed: {error}; the state is untouched, a restart runs that session again")
            raise SystemExit(3)
        except BaseException as error:
            self.end(f"error: {type(error).__name__}: {error}"[:500])
            raise

    def end(self, reason):
        self.state["end"] = reason
        self.save()
        self.log(f"STOP: {reason}")

    def cycles(self):
        cycle = max(node["cycle"] for node in self.nodes.values())
        root = self.root_id(cycle)
        while True:
            measure(self, root)
            if cycle > self.options.cycles:
                raise Stop(f"cycles done: {self.options.cycles}")
            root = merge(self, self.expand_until_enough_leaves(root), cycle)
            cycle += 1

    def expand_until_enough_leaves(self, root):
        not_expanded_yet, childless = [root], []
        while not_expanded_yet and len(not_expanded_yet) + len(childless) < LEAVES_PER_MERGE:
            node_id = not_expanded_yet.pop(0)
            measure(self, node_id)
            children = expand(self, node_id)
            if children:
                not_expanded_yet += children
            else:
                childless.append(node_id)
                self.log(f"{node_id}: no accepted change — a leaf")
        leaves = childless + not_expanded_yet
        if leaves == [root]:
            raise Stop(f"{root} is left without an accepted change: there is nothing to merge")
        return leaves
