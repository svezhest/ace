"""What a command line may do in the sandbox, and the refusal the model reads when it may not."""
from dataclasses import dataclass

SCRATCH = "scratch"


@dataclass(frozen=True)
class Rules:
    """Only the listed programs run; only scratch/ is written, if the role has one. `tools` are the role's other
    tools with an example of a call each: the model sometimes types their names as commands."""
    programs: frozenset
    scratch: bool
    tools: dict


class Denied(Exception):
    """The command line does not run; the message is what the model reads."""


def read_only(rules):
    if rules.scratch:
        return (f"only {SCRATCH}/ can be written (> {SCRATCH}/NAME, or from python3); everything else is "
                "read-only and there is no /tmp")
    return ("nothing can be written anywhere here, neither in the working directory nor in /tmp; "
            "print results to stdout instead and narrow them with grep, head or sed -n")


def a_tool_not_a_program(name, rules):
    example = rules.tools[name]
    return (f"'{name}' is a separate tool, not a shell command: call the {name} tool directly instead of bash"
            + (f", e.g. {example}" if example else "") + ".")
