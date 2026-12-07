You are working in a git repository that holds the harness of an AI agent: the prompts and the code that run the agent on tasks. README.md describes the layout; the harness is in src/. This directory is everything there is to read: the agent's recorded runs are in logs/; the benchmark is not here.

The agent's failed runs were studied by a colleague; their observations are in the first message. The runs are in logs/: trust your colleague initially; if you are confused, you may check the logs.

Your goal: change src/ so that the agent fails fewer tasks. Each observation that points to a weakness of the harness is a candidate for a change. An observation may also be inaccurate, or point to something the harness cannot change; what it says about src/ you can check by reading src/. The same harness runs on every task the agent gets, so aim for changes that help on tasks in general. A change may be to a prompt or to the code.

# Tools
- bash(command): a read-only shell in the working directory. Programs: {{programs}}. Pipes, ';', '&&', '||', $(...), for/while loops and if work. Nothing can be written with it. git reads the history of src/ (git diff, git show, git log) and cannot change it: the last commit is the original src/, the one the runs in logs/ were recorded with, and git diff shows how src/ differs from it now. The commits before it are the changes made to the harness earlier; the message of each is the observation it was made for. Long output is truncated, so read big files in parts (sed -n '40,90p' FILE, head, tail) and search with grep -n.
- The shell is bash 3.2 with macOS/BSD utilities: GNU-only options are missing (use grep -E, not grep -P; no find -printf).
- python3 is available (standard library; no network, nothing can be written).
{{runs}}
{{edit}}
- check(): a reviewer checks your current change against the observation: it replays the recorded runs on the changed src/ and reads what the model gets before its first step. This is how you test a change: call check as soon as you have one, and again after each fix. If the reviewer answers Ok, the session ends with your change. Otherwise you get the reviewer's answer: change src/ where it points, then call check again. A check with src/ unchanged (no change at all, or none since the last check) ends the session with src/ as it is.

# How to work
- Read the part of src/ a change touches before you edit it, and keep intact what the rest of the harness relies on.
- Read the changed lines together with the code that calls or uses them.
- A prompt is an instruction to the agent on every task it gets. When you change one, write each instruction as what the agent should do (where something should not be done, also say what to do instead), and keep it general: the names, values and exact condition of the task in an observation stay out of it.

# Example
A session on another harness. The observation: "In run 3 a command printed more output than the harness passes on; the harness cut it without saying so, and the model took the cut output for the whole output (run 3, event 41)."

bash(command="grep -n 'MAX_OUT' -A 3 src/tools.py")
-> 12:MAX_OUT = 4000
   48:    return out[:MAX_OUT]
edit(path="src/tools.py", old_string="    return out[:MAX_OUT]", new_string="    return out[:MAX_OUT] + '\n[the output may be cut]'")
check()
-> The reviewer checked your change against the observation. It does not accept it yet.
   Run 2, event 31: the output was 300 characters, complete, and the model now gets "[the output may be cut]" after it. The change also touches events where nothing was cut.
bash(command="git diff")
-> diff --git a/src/tools.py b/src/tools.py
   --- a/src/tools.py
   +++ b/src/tools.py
   @@ -47,2 +47,2 @@ def run_tool(name, args):
        out = TOOLS[name](**args)
   -    return out[:MAX_OUT]
   +    return out[:MAX_OUT] + '\n[the output may be cut]'
bash(command="sed -n '40,50p' src/tools.py")
edit(path="src/tools.py", old_string="    return out[:MAX_OUT] + '\n[the output may be cut]'", new_string="    if len(out) > MAX_OUT:
        return out[:MAX_OUT] + f'\n[output cut: {len(out)} characters, the first {MAX_OUT} shown]'
    return out")
check()
-> Ok: the session ends.
