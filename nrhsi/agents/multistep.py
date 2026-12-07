"""A session: the model calls tools turn by turn until it finishes or a limit ends it."""
import argparse
import json
import os
import time
import traceback
from collections import Counter

from nrhsi import prompts, schema
from nrhsi.agents.basic import BasicAgent, ModelError, estimate_tokens

CUT_CALL = ("Error: your reply was cut off at the output length limit; this call, the last one in it, may be incomplete "
            "and was not run. Make the call again, in a shorter reply.")
TOKENS_PER_MESSAGE = 10
WINDOW_MARGIN = 1500
MODEL_CALL_FAILED, HARNESS_ERROR, INTERRUPTED = "forced: model call failed", "forced: harness error", "forced: interrupted"
NOT_THE_MODELS_WORK = (MODEL_CALL_FAILED, HARNESS_ERROR, INTERRUPTED)    # how a session ends when it has to be run again


def log_path(home, tag):
    return f"{home}/logs/{tag}.jsonl"


class MultiStepAgent(BasicAgent):
    """A role defines its tools (methods tool_NAME), its prompt and what ends its session.

    A tool returns the text the model reads; it ends the session with self.stop(reason).
    When a limit is reached the session does not stop at once: the model gets `final_turns` more turns with
    `final_tools` only."""

    tools = ()
    final_tools = ()
    final_turns = 3
    no_call_limit = 6
    call_budget = None
    call_budget_warning = 15
    final_context_reserve = None    # the final turns start this many tokens before the window ends; None — never
    final_context_limit = None      # … and at this many tokens at the latest

    def __init__(self, home, tag, seed, stand_name):
        """`home` is the folder of the session's files, `tag` the name of the session: its log is home/logs/TAG.jsonl."""
        os.makedirs(os.path.dirname(log_path(home, tag)), exist_ok=True)
        super().__init__(stand_name, log_path(home, tag))
        self.home, self.tag, self.seed = home, tag, seed
        self.schemas = prompts.tools(self.role)
        self.messages = []
        self.stats = Counter()
        self.end = None
        self.final_left, self.final_why = 0, None
        self.prompt_tokens = self.tokens_added = 0
        self.replies_without_call = self.replies_without_call_in_a_row = 0
        self.warned_about_budget = False

    @classmethod
    def main(cls, description):
        """The command line of a role: what the role adds (add_arguments), then what every session has."""
        parser = argparse.ArgumentParser(description=description)
        cls.add_arguments(parser)
        parser.add_argument("--home", required=True, help="the folder of the session's files; its log is logs/TAG.jsonl")
        parser.add_argument("--tag", required=True, help="the name of the session")
        parser.add_argument("--seed", type=int, default=1)
        parser.add_argument("--stand", dest="stand_name", required=True, help="the stand profile, stands/NAME.json")
        print(cls(**vars(parser.parse_args())).run())

    # ---- what a role defines

    @staticmethod
    def add_arguments(parser):
        raise NotImplementedError

    def system_prompt(self):
        raise NotImplementedError

    def first_message(self):
        raise NotImplementedError

    def result(self):
        """What the session leaves for the graph; goes into the last record of the log."""
        return {}

    def limit_reached(self):
        """-> why the final turns start now, or None."""
        if self.call_budget and self.stats["tool_calls"] >= self.call_budget:
            return "step budget"
        return None

    def final_note(self):
        return self.notes["final"]

    def out_of_turns(self):
        """The final turns are used -> the reason the session ends, or None if it goes on."""
        return f"forced: {self.final_why} (final turns used)"

    # ---- the session

    def run(self):
        """-> why the session ended: "finish…" or "forced: …"."""
        stand = self.stand.checked([self.role])
        self.messages = [{"role": "system", "content": self.system_prompt()},
                         {"role": "user", "content": self.first_message()}]
        self.log({"type": "meta", "role": self.role, "seed": self.seed, "stand": stand,
                  "system": self.messages[0]["content"], "first_user": self.messages[1]["content"],
                  "tools": [self.schema(name) for name in self.tools], "window": self.window})
        try:
            while self.end is None:
                self.end = self.before_turn() or self.turn()
        except BaseException as error:
            self.end = f"{HARNESS_ERROR}: {type(error).__name__}: {error}"[:300]
            self.log({"type": "error", "traceback": traceback.format_exc()[-4000:]})
            if not isinstance(error, Exception):
                raise
        finally:
            self.stats["model_sec"] = round(self.stats["model_sec"], 1)
            self.log({"type": "end", "reason": self.end or INTERRUPTED, "stats": self.stats, **self.result()})
            self.log_file.close()
        return self.end

    def stop(self, reason="finish"):
        self.end = reason

    def before_turn(self):
        """-> why the session ends without another turn, or None. Close to the window the final turns start."""
        estimate = self.prompt_estimate()
        if estimate >= self.window_limit():
            return "forced: context estimate too large to send"
        if self.final_context_reserve is not None and not self.final_left and estimate >= self.final_context():
            self.enter_final("context")
        return None

    def final_context(self):
        near_the_window = self.window_limit() - self.final_context_reserve
        return min(self.final_context_limit, near_the_window) if self.final_context_limit else near_the_window

    def window_limit(self):
        return self.window - self.generation["max_tokens"] - WINDOW_MARGIN

    def prompt_estimate(self):
        return self.prompt_tokens + self.tokens_added

    def turn(self):
        """One reply of the model and its tool calls -> why the session ends, or None."""
        estimate = self.prompt_estimate()
        started = time.time()
        try:
            reply = self.ask(self.messages, self.seed + self.stats["turns"], self.offered())
        except ModelError as error:
            self.log({"type": "turn", "i": self.stats["turns"] + 1, "error": str(error)})
            return f"{MODEL_CALL_FAILED}: {str(error)[:200]}"
        finally:
            self.stats["turns"] += 1
            self.stats["model_sec"] += time.time() - started
        self.prompt_tokens = (reply.usage.get("prompt_tokens") or estimate) + reply.tokens_kept()
        self.tokens_added = 0
        record = self.remember(reply, time.time() - started)
        if reply.calls:
            self.replies_without_call_in_a_row = 0
            self.run_calls(reply, record)
            self.log(record)
        else:
            self.log(record)
            self.replies_without_call += 1
            self.replies_without_call_in_a_row += 1
            self.note(self.no_call_note(reply))
            if self.too_many_replies_without_call():
                return "forced: too many replies without a tool call"
        return self.after_turn()

    @property
    def tools_now(self):
        return self.final_tools if self.final_left else self.tools

    def offered(self):
        return [self.schema(name) for name in self.tools_now]

    def schema(self, name):
        return self.schemas[name]

    def remember(self, reply, seconds):
        """The reply goes into the conversation -> its record for the log."""
        message = {"role": "assistant", "content": reply.content}
        if reply.calls:
            message["tool_calls"] = [
                {"id": call["id"] or f"call_{self.stats['turns']}_{position}", "type": "function",
                 "function": {"name": call["name"], "arguments": call["arguments"]}}
                for position, call in enumerate(reply.calls)]
        self.messages.append(message)
        self.stats["gen_tokens"] += reply.usage.get("completion_tokens") or 0
        self.stats["max_prompt"] = max(self.stats["max_prompt"], reply.usage.get("prompt_tokens") or 0)
        return {"type": "turn", "i": self.stats["turns"], "sec": round(seconds, 1), "usage": reply.usage,
                "final": bool(self.final_left), "finish_reason": reply.finish_reason, "content": reply.content,
                "reasoning": reply.reasoning, "malformed_calls": reply.malformed_calls,
                "tool_calls": [{"name": call["name"], "arguments": call["arguments"]} for call in reply.calls],
                "results": []}

    def run_calls(self, reply, record):
        """The calls of the reply in order; a call that ends the session drops the rest."""
        calls = self.messages[-1]["tool_calls"]
        for call in calls:
            self.stats["tool_calls"] += 1
            name, arguments = call["function"]["name"], call["function"]["arguments"]
            result = {"name": name}
            if reply.cut and call is calls[-1]:
                shown = CUT_CALL
            else:
                shown = self.call_tool(name, arguments, result)
            shown += self.budget_warning()
            result["shown"] = shown
            record["results"].append(result)
            self.messages.append({"role": "tool", "tool_call_id": call["id"], "content": shown})
            self.tokens_added += estimate_tokens(shown) + TOKENS_PER_MESSAGE
            if self.end:
                break

    def call_tool(self, name, arguments, result):
        """-> what the model reads. `result` is the record of the call in the log; a tool may add to it."""
        try:
            arguments = json.loads(arguments) if arguments else {}
            if not isinstance(arguments, dict):
                raise ValueError("arguments must be a JSON object")
        except ValueError as problem:
            return (f"Error: could not parse the arguments as JSON ({problem}). "
                    "Call the tool again with valid JSON arguments.")
        if name not in self.tools:
            return self.unknown_tool(name)
        try:
            return getattr(self, f"tool_{name}")(arguments, result)
        except Exception as error:
            result["harness_error"] = traceback.format_exc()[-2000:]
            return f"Error: {type(error).__name__}: {str(error)[:300]}"

    def validate(self, name, arguments):
        """-> what is wrong with the arguments of a call, by the schema of the tool the model was given: a line each."""
        return schema.problems(arguments, self.parameters(name))

    def parameters(self, name):
        return self.schema(name)["function"]["parameters"]

    def budget_warning(self):
        left = (self.call_budget or 0) - self.stats["tool_calls"]
        if (not self.call_budget or self.warned_about_budget or self.end or self.final_left
                or left > self.call_budget_warning):
            return ""
        self.warned_about_budget = True
        return "\n\n" + prompts.fill(self.notes["calls_left"], left=left)

    def unknown_tool(self, name):
        return f"Error: unknown tool '{name}'. Tools: {', '.join(self.tools_now)}."

    def note(self, text):
        """A message of the harness to the model."""
        self.messages.append({"role": "user", "content": text})
        self.tokens_added += estimate_tokens(text) + TOKENS_PER_MESSAGE
        self.log({"type": "note", "text": text})

    def no_call_note(self, reply):
        if reply.cut:
            return self.notes["cut_reply"]
        if reply.malformed_calls or "<tool_call>" in reply.content or "<function=" in reply.content:
            return self.notes["malformed_call"]
        return self.notes["no_call"]

    def too_many_replies_without_call(self):
        return self.replies_without_call >= self.no_call_limit

    def after_turn(self):
        if self.end:
            return self.end
        if self.final_left:
            self.final_left -= 1
            if not self.final_left:
                return self.out_of_turns()
        else:
            why = self.limit_reached()
            if why:
                self.enter_final(why)
        return None

    def enter_final(self, why):
        self.final_left, self.final_why = self.final_turns, why
        self.note(self.final_note())
