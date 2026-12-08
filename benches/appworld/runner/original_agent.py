"""AppWorld's own ReAct agent on one task, the way its published experiment configs run it.

Runs in AppWorld's venv, like env_server.py, with the same parameters of the loop (env_server.AGENT_CONFIG) and
the agent's own: the prompt file and ignore_multiple_calls, max_prompt_length, max_output_length as every config
in experiments/configs/simplified_react_code_agent/ has them. Prints AppWorld's evaluation of the episode.

    APPWORLD_ROOT=... python original_agent.py --task-id ID --experiment NAME --model-url URL --generation JSON
"""
import argparse
import json
import os

from env_server import AGENT_CONFIG, evaluation

from appworld import AppWorld
from appworld.common.path_store import path_store
from appworld_agents.code.simplified.react_code_agent import SimplifiedReActCodeAgent

PROMPT = os.path.join("react_code_agent", "instructions.txt")
OF_THE_REACT_AGENT = {"ignore_multiple_calls": True, "max_prompt_length": None, "max_output_length": None}
OF_THE_MODEL_CLIENT = {"client_name": "openai", "api_type": "chat_completions", "use_cache": False,
                       "retry_after_n_seconds": 15, "max_retries": 3}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--model-url", required=True)
    parser.add_argument("--generation", required=True, help='{"model": ..., "temperature": ..., "seed": ...}')
    given = parser.parse_args()
    generation = json.loads(given.generation)
    model = {**AGENT_CONFIG["model_config"], **OF_THE_MODEL_CLIENT, "base_url": given.model_url,
             "name": generation.pop("model"), **generation}
    agent = SimplifiedReActCodeAgent(**{**AGENT_CONFIG, **OF_THE_REACT_AGENT, "model_config": model,
                                        "prompt_file_path": os.path.join(path_store.experiment_prompts, PROMPT)})
    with AppWorld.initializer(update_defaults=True, experiment_name=given.experiment, **AGENT_CONFIG["appworld_config"]):
        agent.solve_tasks([given.task_id], experiment_name=given.experiment)
        print("\n" + json.dumps({"evaluation": evaluation(given.task_id, given.experiment)}))


if __name__ == "__main__":
    main()
