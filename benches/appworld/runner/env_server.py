"""One AppWorld task as a local HTTP service: the black box behind src/bridge.py.

Runs in AppWorld's own venv, one process per episode. The episode is AppWorld's own agent loop as
published (appworld repo, experiments/code/simplified/agent.py: Agent.solve_tasks for this one task),
with the harness as the agent. Fixture, and nothing else: HarnessAgent(Agent) —
  next_execution_inputs_usage_and_status  hands the last output to the harness, returns the code the
                                          harness sends (one ExecutionIO; no usage); a stop of the harness
                                          is Status(failed=True);
  log_usage                               also keeps world.task_completed(), the loop's own check right after;
parameters as in the experiment config (experiments/configs/ornith9b_react_dev.jsonnet): max_steps 50,
appworld_config {random_seed 100, raise_on_extra_parameters true}, usage limits, logger.
  /start     solve_tasks([task_id]) (in the main thread: AppWorld's timeouts use SIGALRM); returns when the
             loop asks for the first step
  /fill      jinja2 Template(text).render(instruction, main_user=task.supervisor, app_descriptions)
             (SimplifiedReActCodeAgent.initialize)
  /execute   {"code"} -> {"output", "finish", "end"}: the loop runs the code and asks for the next step,
             or ends the episode ("output" is then the last output, from world.environment_io)
  /finish    evaluate_task(...) as evaluate_tasks does; returns TestTracker.to_dict(). Runner only.

  APPWORLD_ROOT=... python env_server.py --task-id ID --experiment NAME --port N
"""
import argparse
import json
import os
import queue
import threading
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer

from jinja2 import Template

os.environ.setdefault("OPENAI_API_KEY", "unused")  # Agent builds a LanguageModel; the harness is the model here

from appworld import AppWorld  # noqa: E402
from appworld.apps.lib.models.db import CachedDBHandler  # noqa: E402
from appworld.evaluator import evaluate_task  # noqa: E402
from appworld_agents.code.common.usage_tracker import Usage  # noqa: E402
from appworld_agents.code.simplified.agent import Agent, ExecutionIO, Status  # noqa: E402

AGENT_CONFIG = {  # experiments/configs/ornith9b_react_dev.jsonnet, without the model (the harness is the agent)
    "model_config": {"name": "harness", "client_name": "openai", "api_type": "chat_completions",
                     "cost_per_token": {"input_cache_hit": 0.0, "input_cache_miss": 0.0,
                                        "input_cache_write": 0.0, "output": 0.0}},
    "appworld_config": {"random_seed": 100, "raise_on_extra_parameters": True},
    "logger_config": {"color": False, "verbose": True},
    "usage_tracker_config": {"max_cost_overall": 1000, "max_cost_per_task": 10, "max_output_tokens_per_task": 100000},
    "max_steps": 50,
}
STOP = object()


class HarnessAgent(Agent):
    def __init__(self):
        super().__init__(**AGENT_CONFIG)
        self.to_harness, self.to_loop = queue.Queue(), queue.Queue()
        self.completed = False

    def next_execution_inputs_usage_and_status(self, last_execution_outputs):
        self.to_harness.put(("step", last_execution_outputs[0].content if last_execution_outputs else None))
        code = self.to_loop.get()
        if code is STOP:
            return [], Usage(), Status(failed=True, message="the harness stopped")
        return [ExecutionIO(content=code)], Usage(), Status(failed=False)

    def log_usage(self):
        super().log_usage()
        self.completed = self.world.task_completed()


class Episode:
    def __init__(self, task_id, experiment):
        self.task_id, self.experiment = task_id, experiment
        self.agent = HarnessAgent()
        self.started = self.over = False

    def loop(self):
        """AppWorld's agent loop on the task, to its end; runs in the main thread."""
        agent = self.agent
        try:
            agent.solve_tasks([self.task_id], experiment_name=self.experiment)
            if agent.completed:
                end = {"reason": "finished"}
            elif agent.step_number >= agent.max_steps:
                end = {"reason": "step limit"}
            else:
                end = {"reason": "stopped"}
        except Exception:  # noqa: BLE001
            end = {"reason": "error", "detail": traceback.format_exc(limit=5)}
        executed = agent.world.environment_io if agent.world else []
        agent.to_harness.put(("end", {**end, "steps": agent.step_number, "last": executed[-1] if executed else None}))

    def next_from_loop(self, code=None):
        """Waits until the loop asks for the next step or ends -> what /start and /execute answer."""
        kind, value = self.agent.to_harness.get()
        if kind == "step":
            return {"output": value, "finish": False}
        self.over = True
        last = value.pop("last")
        output = last["output"] if last and code is not None and last["input"] == code else None
        return {"output": output, "finish": True, "end": value}

    def start(self, main_thread):
        assert not self.started
        self.started = True
        main_thread.put(self.loop)
        return self.next_from_loop()

    def fill(self, text):
        task = self.agent.world.task
        app_descriptions = json.dumps([{"name": name, "description": description}
                                       for name, description in task.app_descriptions.items()], indent=1)
        return Template(text).render({"instruction": task.instruction, "main_user": task.supervisor,
                                      "app_descriptions": app_descriptions})

    def execute(self, code):
        if self.over:
            raise RuntimeError("episode is over")
        self.agent.to_loop.put(code)
        return self.next_from_loop(code)

    def stop(self):
        if self.started and not self.over:
            self.agent.to_loop.put(STOP)
            self.next_from_loop()
        return True

    def finish(self):
        if not CachedDBHandler.is_empty():
            raise RuntimeError("cached DB handler is not empty after close")
        CachedDBHandler.reset()
        tracker = evaluate_task(task_id=self.task_id, experiment_name=self.experiment,
                                suppress_errors=True, save_report=True)
        CachedDBHandler.reset()
        return tracker.to_dict()


def in_main_thread(main_thread, function):
    """Runs the function in the main thread -> its result, or raises what it raised."""
    done = queue.Queue()

    def job():
        try:
            done.put((True, function()))
        except Exception as error:  # noqa: BLE001
            done.put((False, error))
    main_thread.put(job)
    ok, value = done.get()
    if not ok:
        raise value
    return value


def handler_of(episode, main_thread):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *arguments):
            pass

        def reply(self, status, value):
            data = json.dumps(value, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/ready":
                return self.reply(200, True)
            self.reply(404, {"error": self.path})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            try:
                if self.path == "/start":
                    answer = episode.start(main_thread)
                elif self.path == "/fill":
                    answer = episode.fill(body["text"])
                elif self.path == "/execute":
                    answer = episode.execute(body["code"])
                elif self.path == "/finish":
                    episode.stop()
                    answer = in_main_thread(main_thread, episode.finish)
                    main_thread.put(None)
                else:
                    return self.reply(404, {"error": self.path})
            except Exception as error:
                return self.reply(500, {"error": repr(error)})
            self.reply(200, answer)

    return Handler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--port", type=int, required=True)
    arguments = parser.parse_args()
    with AppWorld.initializer(update_defaults=True, experiment_name=arguments.experiment,
                              **AGENT_CONFIG["appworld_config"]):
        episode, main_thread = Episode(arguments.task_id, arguments.experiment), queue.Queue()
        server = HTTPServer(("127.0.0.1", arguments.port), handler_of(episode, main_thread))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        while (job := main_thread.get()) is not None:    # AppWorld's timeouts use SIGALRM: its code runs here
            job()
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
