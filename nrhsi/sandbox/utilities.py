"""What the sandbox knows about the programs of the shell: which there are, which write, how they take their arguments."""

BASE_PROGRAMS = frozenset({
    "ls", "cat", "head", "tail", "grep", "wc", "find", "sed", "sort", "uniq", "cut", "echo", "awk", "tr", "basename",
    "dirname", "printf", "nl", "paste", "comm", "diff", "seq", "cd", "test", "[", "[[", ":", "read", "true", "false",
    "break", "continue", "expr", "rev", "column", "xargs", "xxd", "od", "jq", "pwd", "which", "command", "python3"})
WRITING_PROGRAMS = {"tee", "cp", "mv", "rm", "rmdir", "mkdir", "touch", "ln", "dd", "install", "truncate", "chmod", "chown"}
FIND_ACTIONS = {"-exec", "-execdir", "-ok", "-okdir", "-delete", "-fprint", "-fprint0", "-fprintf", "-fls"}

BUILTINS = {"cd", "read", "break", "continue", ":", "[[", "pwd", "command"}
KEYWORDS = {"if", "then", "else", "elif", "fi", "while", "until", "do", "done", "!", "{", "}"}
FUNCTION_BUILTINS = {"local", "shift", "return"}
SHELL_NAMES = set("""alias bg bind break builtin caller case cd command compgen complete continue declare dirs disown do
done echo elif else enable esac eval exec exit export false fc fg fi for function getopts hash help history if in jobs
kill let local logout popd printf pushd pwd read readonly return select set shift shopt source suspend test then time
times trap true type typeset ulimit umask unalias unset until wait while""".split()) | {".", ":", "[", "[[", "]]", "{", "}", "!"}

OPTIONS_WITH_VALUE = {
    "cut": "-d -f -c -b", "sort": "-t -k -T -S", "paste": "-d", "column": "-s -c", "awk": "-F -v",
    "xargs": "-d -I -E -n -P -L -s", "grep": "-A -B -C -m -d -D --include --exclude --exclude-dir --context",
    "find": "-name -iname -regex -iregex -type -maxdepth -mindepth -size -perm -user -group -mtime -mmin",
    "python3": "-c -m -W -X", "jq": "--arg --argjson --indent", "od": "-A -j -N -t", "xxd": "-c -g -l -s -o",
    "nl": "-b -d -f -h -i -l -n -s -v -w", "uniq": "-f -s", "head": "-n -c", "tail": "-n -c"}
OPTIONS_WITH_PATH = {"find": "-path -ipath -newer"}
JQ_OPTIONS_WITH_FILE = "--rawfile --slurpfile -f"
XARGS_OPTIONS_WITH_VALUE = set("EIJLnPRsS")

NO_PATH_ARGUMENTS = BUILTINS | {"[", "test", "echo", "printf", "true", "false", "basename", "dirname", "expr", "seq",
                                "tr", "runs", "which"}
PATTERN_FIRST = {"grep", "sed", "awk", "jq"}
READ_STDIN_WITHOUT_FILE = {"cat", "head", "tail", "wc", "sort", "uniq", "cut", "nl", "rev", "column", "paste", "od", "xxd",
                           "grep", "sed", "awk", "tr", "jq"}
