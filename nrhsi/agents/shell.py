"""An agent that explores a directory with a sandboxed shell."""
from nrhsi import runs
from nrhsi.agents.multistep import MultiStepAgent
from nrhsi.sandbox import Sandbox

SHELL_TOOLS = ("bash", "runs")


class ShellAgent(MultiStepAgent):
    programs = ()
    scratch = False
    bash_limit = None
    warn_at_bash_calls_left = 3
    count_refused_commands = True
    tool_examples = {}

    def open_sandbox(self, root):
        own_tools = {name: self.tool_examples.get(name) for name in self.tools if name not in SHELL_TOOLS}
        self.root = root
        self.sandbox = Sandbox(root, self.programs, self.scratch, own_tools)
        self.seen_commands = {}
        self.warned_about_limit = False

    def schema(self, name):
        return runs.tool_schema() if name == "runs" else super().schema(name)

    def programs_line(self):
        return ", ".join(sorted(self.sandbox.programs))

    def validate(self, name, arguments):
        if name == "runs" and isinstance(arguments, dict):
            arguments = runs.single_values_as_lists(arguments)
        return super().validate(name, arguments)

    def refuse_call(self, name, problems):
        text = super().refuse_call(name, problems)
        return self.refused(text) if name in SHELL_TOOLS else text

    def tool_bash(self, arguments, call_record, called_as="bash"):
        if self.final_turns_left or self.stats["bash_calls"] >= self.bash_limit:
            return self.shell_closed(called_as)
        return self.with_limit_warning(self.run_command(arguments["command"], call_record))

    def tool_runs(self, arguments, call_record):
        return self.tool_bash({"command": runs.as_command_line(arguments)}, call_record, called_as="runs")

    def run_command(self, command, call_record):
        if not command.strip():
            return self.refused("Error: bash needs a 'command' string.")
        key = " ".join(command.split())
        if key in self.seen_commands:
            return self.refused(self.repeated(key))
        output = self.sandbox.run(command)
        if output.ran or self.count_refused_commands:
            self.stats["bash_calls"] += 1
        self.seen_commands[key] = (self.stats["tool_calls"], output.shown)
        call_record.update(ok=output.ok, full_chars=len(output.full), truncated=output.truncated)
        return output.shown

    def refused(self, text):
        if self.count_refused_commands:
            self.stats["bash_calls"] += 1
        return text

    def repeated(self, key):
        call, shown = self.seen_commands[key]
        return (f"This command was already run at tool call {call}, and no file has changed since, so it prints the "
                "same as there (repeated below). Running it again tells you nothing new: change the command, or go on "
                f"from this output.\n{shown}")

    def shell_closed(self, called_as):
        return f"Error: {called_as} is no longer available; this command was not run."

    def with_limit_warning(self, shown):
        if (not self.warned_about_limit and not self.final_turns_left
                and self.stats["bash_calls"] == self.bash_limit - self.warn_at_bash_calls_left):
            self.warned_about_limit = True
            shown += f"\n\n[note: {self.warn_at_bash_calls_left} bash calls left.]"
        return shown

    def reached_limit(self):
        return super().reached_limit() or ("bash limit" if self.stats["bash_calls"] >= self.bash_limit else None)

    def unknown_tool(self, name):
        program = name.split()[0] if name.split() else ""
        hint = (f" {program} is a program: run it with the bash tool."
                if "bash" in self.tools_now and program in self.sandbox.programs and program not in self.tools_now else "")
        return super().unknown_tool(name) + hint
