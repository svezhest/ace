"""One ScienceWorld episode on the scienceworld package as published (the simulator and its scoring, unchanged).

ScienceWorld has no chat task of its own, so this file is the task side that the bridge talks to, with the same
interface as the ALFWorld task (benches/alfworld/task/fixture.py): start() and interact(reply) return
{"messages": new chat messages, "status": the task's status, "finish": bool}. What it adds to the simulator, and
nothing else:
  - the opening message: the simulator's task description, its first observation and its list of action templates;
  - the tool take_action: the first call of a reply is the action, the simulator's answer is its result (role "tool");
    every further call of the same reply gets ONLY_FIRST; a reply with no usable call gets NO_ACTION (role "user");
  - MAX_STEP replies per episode (every reply counts, also one with no action), as in the ALFWorld task;
  - the simulator's own limit of moves (envStepLimit, the package's default): when it ends the episode, the end is
    the step limit, not "finished".
Success is the simulator's score of 100; -100 is its own verdict that the task is failed (a wrong object was
focused on).
"""
import json

from scienceworld import ScienceWorldEnv

MAX_STEP = 100
ACTIONS = "\n\nACTIONS (OBJ is an object you name):\n"
NO_ACTION = "No action was taken: the reply has no call of take_action with an action."
ONLY_FIRST = "Not taken: only the first action of a reply is taken."
RUNNING, COMPLETED, LIMIT = "running", "completed", "task limit reached"


def action_of(reply):
    try:
        action = json.loads(reply["tool_calls"][0]["function"]["arguments"])["action"]
        return action if isinstance(action, str) and action.strip() else None
    except Exception:  # noqa: BLE001
        return None


class Task:
    """Bench side of one episode. `task` is "<task name>:<variation>"."""

    def __init__(self, task):
        name, variation = task.rsplit(":", 1)
        self.env = ScienceWorldEnv("")
        self.env.load(name, int(variation), "")
        self.rounds = self.score = 0
        self.status, self.by_env_limit = RUNNING, False

    def says(self, messages):
        return {"messages": messages, "status": self.status, "finish": self.status != RUNNING}

    def start(self):
        observation, _ = self.env.reset()
        opening = (self.env.get_task_description() + "\n\n" + observation + ACTIONS
                   + "\n".join(self.env.get_possible_actions()))
        return self.says([{"role": "user", "content": opening}])

    def interact(self, reply):
        assert self.status == RUNNING, "the episode is over"
        self.rounds += 1
        action, calls = action_of(reply), reply.get("tool_calls") or []
        if action is None:
            messages = [{"role": "user", "content": NO_ACTION}]
        else:
            observation, _, done, info = self.env.step(action)
            self.score = info["score"]
            messages = [{"role": "tool", "tool_call_id": calls[0].get("id"), "content": observation}]
            messages += [{"role": "tool", "tool_call_id": call.get("id"), "content": ONLY_FIRST} for call in calls[1:]]
            if done:
                self.status, self.by_env_limit = COMPLETED, abs(self.score) != 100
        if self.status == RUNNING and self.rounds >= MAX_STEP:
            self.status = LIMIT
        return self.says(messages)

    def end_of(self, status):
        """How the task ended the episode; no evaluation."""
        if status == LIMIT:
            return {"reason": "step limit", "status": status}
        if self.by_env_limit:
            return {"reason": "step limit", "status": status, "detail": "the simulator's limit of moves"}
        return {"reason": "finished", "status": status}

    def won(self):
        """The simulator's score — for results.jsonl only, never for the agent."""
        return self.score == 100

    def close(self):
        try:
            self.env.close()
        except Exception:  # noqa: BLE001
            pass
