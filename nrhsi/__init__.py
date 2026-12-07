"""NRHSI: a harness of an LLM agent improved by the model itself.

agents/   the roles: who reads the runs, who writes the change, who accepts it
graph/    the loop over harness versions: measure, expand, merge
replay/   recorded runs replayed on a changed harness — what the evaluator's answer stands on
sandbox/  the shell the roles explore a node with
source/   src/ of a harness: edit, check, strip
prompts/  everything a role is told"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))    # the repository: benches/, stands/
