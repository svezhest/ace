"""A session: the model calls tools turn by turn until it finishes or a limit ends it."""
import argparse
import json
import os
import time
import traceback
from collections import Counter

from nrhsi import prompts, schema
from nrhsi.agents.basic import BasicAgent, ModelError, estimate_tokens
from nrhsi.bench import Bench

CUT_CALL = ("Error: your reply was cut off at the output length limit; this call, the last one in it, may be incomplete "
            "and was not run. Make the call again, in a shorter reply.")
TOKENS_PER_MESSAGE = 10
WINDOW_MARGIN = 1500
MODEL_CALL_FAILED, HARNESS_ERROR, INTERRUPTED = "forced: model call failed", "forced: harness error", "forced: interrupted"
NOT_THE_MODELS_WORK = (MODEL_CALL_FAILED, HARNESS_ERROR, INTERRUPTED)


def log_path(home, tag):
    return f"{home}/logs/{tag}.jsonl"


class MultiStepAgent(BasicAgent):
    tools = ()
    final_tools = ()
    final_turns = 3
    no_call_limit = 6
    call_budget = None
    warn_at_calls_left = 15
    room_for_final_turns = None
    context_cap = None

    def __init__(self, home, tag, seed, stand_name, bench, repo):
        os.makedirs(os.path.dirname(log_path(home, tag)), exist_ok=True)
        super().__init__(stand_name, log_path(home, tag))
        self.home, self.tag, self.seed = home, tag, seed
        self.bench, self.repo = Bench(bench), os.path.realpath(repo)
        self.schemas = prompts.tools(self.role)
        self.messages = []
        self.stats = Counter()
        self.end = None
        self.final_turns_left, self.final_why = 0, None
        self.counted_at_last_reply = self.estimated_since_reply = self.context_before_turn = 0
        self.replies_without_call = self.replies_without_call_in_a_row = 0
        self.warned_about_budget = False

    @classmethod
    def main(cls, description):
        parser = argparse.ArgumentParser(description=description)
        cls.add_arguments(parser)
        parser.add_argument("--home", required=True, help="the folder of the session's files; its log is logs/TAG.jsonl")
        parser.add_argument("--tag", required=True, help="the name of the session")
        parser.add_argument("--seed", type=int, default=1)
        parser.add_argument("--stand", dest="stand_name", required=True, help="the stand profile, stands/NAME.json")
        parser.add_argument("--bench", required=True, help="the benchmark of the graph")
        parser.add_argument("--repo", required=True, help="the git repository of the graph")
        print(cls(**vars(parser.parse_args())).run())

    # ---- what a role defines

    @staticmethod
    def add_arguments(parser):
        raise NotImplementedError

    def system_prompt(self):
        raise NotImplementedError

    def first_message(self):
        raise NotImplementedError

    def end_record(self):
        return {}

    def reached_limit(self):
        if self.call_budget and self.stats["tool_calls"] >= self.call_budget:
            return "step budget"
        return None

    def final_note(self):
        return self.notes["final"]

    def after_final_turns(self):
        self.stop(f"forced: {self.final_why} (final turns used)")

    # ---- the session

    def run(self):
        stand = self.stand.check_against_profile([self.role])
        self.messages = self.first_messages()
        self.log({"type": "meta", "role": self.role, "seed": self.seed, "stand": stand,
                  "system": self.messages[0]["content"], "first_user": self.messages[1]["content"],
                  "tools": [self.schema(name) for name in self.tools], "window": self.window})
        try:
            while self.end is None:
                self.before_turn()
                if self.end is None:
                    self.turn()
        except BaseException as error:
            self.end = f"{HARNESS_ERROR}: {type(error).__name__}: {error}"[:300]
            self.log({"type": "error", "traceback": traceback.format_exc()[-4000:]})
            if not isinstance(error, Exception):
                raise
        finally:
            self.stats["model_sec"] = round(self.stats["model_sec"], 1)
            self.log({"type": "end", "reason": self.end or INTERRUPTED, "stats": self.stats, **self.end_record()})
            self.log_file.close()
        return self.end

    def first_messages(self):
        return [{"role": "system", "content": self.system_prompt()}, {"role": "user", "content": self.first_message()}]

    def stop(self, reason="finish"):
        self.end = reason

    def before_turn(self):
        self.context_before_turn = self.context_size()
        if self.context_is_full():
            self.stop("forced: context estimate too large to send")
        elif self.context_is_almost_full() and not self.final_turns_left:
            self.start_final_turns("context")

    def context_is_full(self):
        return self.context_before_turn >= self.largest_context()

    def context_is_almost_full(self):
        if self.room_for_final_turns is None:
            return False
        almost_full_at = self.largest_context() - self.room_for_final_turns
        return self.context_before_turn >= min(almost_full_at, self.context_cap or almost_full_at)

    def largest_context(self):
        return self.window - self.generation["max_tokens"] - WINDOW_MARGIN

    def context_size(self):
        if self.stand.counts_tokens:
            return self.tokens_in_request(self.messages, self.tools_offered())
        return self.counted_at_last_reply + self.estimated_since_reply

    def turn(self):
        size_sent = self.context_before_turn
        started = time.time()
        try:
            reply = self.ask(self.messages, self.seed + self.stats["turns"], self.tools_offered())
        except ModelError as error:
            self.log({"type": "turn", "i": self.stats["turns"] + 1, "error": str(error)})
            self.stop(f"{MODEL_CALL_FAILED}: {str(error)[:200]}")
            return
        finally:
            self.stats["turns"] += 1
            self.stats["model_sec"] += time.time() - started
        self.count_tokens(reply, size_sent)
        self.messages.append(self.as_message(reply))
        turn_record = self.turn_record(reply, time.time() - started)
        if reply.calls:
            self.replies_without_call_in_a_row = 0
            self.run_calls(reply, turn_record)
            self.log(turn_record)
        else:
            self.log(turn_record)
            self.answer_reply_without_call(reply)
        if self.end is None:
            self.after_turn()

    @property
    def tools_now(self):
        return self.final_tools if self.final_turns_left else self.tools

    def tools_offered(self):
        return [self.schema(name) for name in self.tools_now]

    def schema(self, name):
        return self.schemas[name]

    def parameters(self, name):
        return self.schema(name)["function"]["parameters"]

    def count_tokens(self, reply, size_sent):
        self.counted_at_last_reply = (reply.usage.get("prompt_tokens") or size_sent) + reply.tokens_staying_in_context()
        self.estimated_since_reply = 0
        self.stats["gen_tokens"] += reply.usage.get("completion_tokens") or 0
        self.stats["max_prompt"] = max(self.stats["max_prompt"], reply.usage.get("prompt_tokens") or 0)

    def as_message(self, reply):
        message = {"role": "assistant", "content": reply.content}
        if reply.calls:
            message["tool_calls"] = [
                {"id": call["id"] or f"call_{self.stats['turns']}_{position}", "type": "function",
                 "function": {"name": call["name"], "arguments": call["arguments"]}}
                for position, call in enumerate(reply.calls)]
        return message

    def turn_record(self, reply, seconds):
        return {"type": "turn", "i": self.stats["turns"], "sec": round(seconds, 1), "usage": reply.usage,
                "final": bool(self.final_turns_left), "finish_reason": reply.finish_reason, "content": reply.content,
                "reasoning": reply.reasoning, "malformed_calls": reply.malformed_calls,
                "tool_calls": [{"name": call["name"], "arguments": call["arguments"]} for call in reply.calls],
                "results": []}

    def run_calls(self, reply, turn_record):
        calls = self.messages[-1]["tool_calls"]
        for call in calls:
            self.stats["tool_calls"] += 1
            name, arguments_json = call["function"]["name"], call["function"]["arguments"]
            call_record = {"name": name}
            cut_off = reply.cut and call is calls[-1]
            shown = CUT_CALL if cut_off else self.call_tool(name, arguments_json, call_record)
            shown += self.budget_warning()
            call_record["shown"] = shown
            turn_record["results"].append(call_record)
            self.messages.append({"role": "tool", "tool_call_id": call["id"], "content": shown})
            self.estimated_since_reply += estimate_tokens(shown) + TOKENS_PER_MESSAGE
            if self.end:
                break

    def call_tool(self, name, arguments_json, call_record):
        try:
            arguments = json.loads(arguments_json) if arguments_json else {}
        except ValueError as problem:
            return (f"Error: could not parse the arguments as JSON ({problem}). "
                    "Call the tool again with valid JSON arguments.")
        if name not in self.tools:
            return self.unknown_tool(name)
        problems = self.validate(name, arguments)
        if problems:
            call_record["rejected"] = problems
            return self.refuse_call(name, problems)
        try:
            return getattr(self, f"tool_{name}")(arguments, call_record)
        except Exception as error:
            call_record["harness_error"] = traceback.format_exc()[-2000:]
            return f"Error: {type(error).__name__}: {str(error)[:300]}"

    def validate(self, name, arguments):
        return schema.problems(arguments, self.parameters(name))

    def refuse_call(self, name, problems):
        return "Error: " + "; ".join(problems)

    def budget_warning(self):
        left = (self.call_budget or 0) - self.stats["tool_calls"]
        if (not self.call_budget or self.warned_about_budget or self.end or self.final_turns_left
                or left > self.warn_at_calls_left):
            return ""
        self.warned_about_budget = True
        return "\n\n" + prompts.fill(self.notes["calls_left"], left=left)

    def unknown_tool(self, name):
        return f"Error: unknown tool '{name}'. Tools: {', '.join(self.tools_now)}."

    def note(self, text):
        self.messages.append({"role": "user", "content": text})
        self.estimated_since_reply += estimate_tokens(text) + TOKENS_PER_MESSAGE
        self.log({"type": "note", "text": text})

    def answer_reply_without_call(self, reply):
        self.replies_without_call += 1
        self.replies_without_call_in_a_row += 1
        self.note(self.no_call_note(reply))
        if self.too_many_replies_without_call():
            self.stop("forced: too many replies without a tool call")

    def no_call_note(self, reply):
        if reply.cut:
            return self.notes["cut_reply"]
        if reply.malformed_calls or "<tool_call>" in reply.content or "<function=" in reply.content:
            return self.notes["malformed_call"]
        return self.notes["no_call"]

    def too_many_replies_without_call(self):
        return self.replies_without_call >= self.no_call_limit

    def after_turn(self):
        if self.final_turns_left:
            self.final_turns_left -= 1
            if not self.final_turns_left:
                self.after_final_turns()
        else:
            why = self.reached_limit()
            if why:
                self.start_final_turns(why)

    def start_final_turns(self, why):
        self.final_turns_left, self.final_why = self.final_turns, why
        self.note(self.final_note())
