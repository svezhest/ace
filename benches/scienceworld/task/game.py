"""One ScienceWorld game the way TALES plays it (microsoft/tale-suite): the simulator as its
tales/scienceworld/scienceworld_env.py loads it, and the rules of the loop of its benchmark.py.

  - The simulator has no limit of moves of its own, no simplifications, and the first observation is its
    description of the task, an empty line and what it shows first. Before the game is loaded the simulator is
    asked for the variations of the game's split, as TALES asks it: what happens in the game later depends on it.
  - An action of several lines is not taken: the answer is ONE_ACTION.
  - When the simulator ends the game below the full score — the task is failed — the game starts again inside the
    same steps, and the answer is the last observation, RESTARTING and the first observation again. TALES keeps
    "the simulator ended the game" until the next action the simulator takes, so an action that is not taken
    right after a restart starts the game once more; this does too.
  - The game is over at the full score or after MAX_STEP actions, taken or not.
Success is the full score."""
import json
import math
from pathlib import Path

from scienceworld import ScienceWorldEnv

SPLITS = Path(__file__).resolve().parent.parent / "splits.json"
VARIATIONS_OF_SPLIT = {"train": "get_variations_train", "val": "get_variations_dev", "test": "get_variations_test"}

MAX_STEP = 100
FULL_SCORE = 100
ONE_ACTION = "The game only allows one action per step."
RESTARTING = "\n\n-= Restarting =-\n"


def split_of(task):
    return next(split for split, tasks in json.loads(SPLITS.read_text()).items() if split in VARIATIONS_OF_SPLIT and task in tasks)


class Game:
    def __init__(self, task):
        self.name, variation = task.rsplit(":", 1)
        self.variation = int(variation)
        self.simulator = ScienceWorldEnv(self.name, envStepLimit=math.inf)
        getattr(self.simulator, VARIATIONS_OF_SPLIT[split_of(task)])()
        self.steps = self.score = self.highscore = self.restarts = 0
        self.simulator_ended_the_game = False
        self.end = None

    def start(self):
        return self.first_observation()

    def first_observation(self):
        self.simulator.load(self.name, self.variation, simplificationStr="", generateGoldPath=True)
        observation, about = self.simulator.reset()
        self.score = about["score"]
        return about["taskDesc"] + "\n\n" + observation

    def act(self, action):
        assert self.end is None, "the game is over"
        self.steps += 1
        if "\n" in action.strip():
            observation = ONE_ACTION
        else:
            observation, _, self.simulator_ended_the_game, about = self.simulator.step(action)
            self.score = about["score"]
        self.highscore = max(self.score, self.highscore)
        if self.simulator_ended_the_game and self.score == FULL_SCORE:
            self.end = {"reason": "finished"}
        elif self.simulator_ended_the_game:
            self.restarts += 1
            observation += RESTARTING + self.first_observation()
        if self.end is None and self.steps >= MAX_STEP:
            self.end = {"reason": "step limit"}
        return observation

    @property
    def won(self):
        return self.highscore == FULL_SCORE

    def close(self):
        self.simulator.close()
