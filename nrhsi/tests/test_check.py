"""Разбор команды bash до запуска (nrhsi/researcher/check.py) и отказы инструментов: прежнее поведение и правки 01.12
(BR9: обратные кавычки, case, свои функции, < <(...), /scratch/, тексты отказов). Только разбор, без запуска bash;
запуск в песочнице — test_sandbox.py.

  python3 -m unittest discover -s nrhsi/tests -t .
"""
import unittest

from nrhsi import researcher as F
from nrhsi.researcher import cfg as C
from nrhsi.researcher import check as K

REVIEWER = ("final", {})                                        # ревьювер: python3, runs, scratch/
WRITER = ("final", {"RUNS_TOOL": False, "SCRATCH": False})      # писатель (nrhsi/editor/cfg.py)
BARE = ("final", {"PYTHON": False, "RUNS_TOOL": False, "SCRATCH": False})    # без python3, runs и scratch/


def use(policy):
    F.apply_policy(*policy)


def chk(cmd, pipeamp=None, abs_scratch=None, parsed=None):
    """Как run_bash до запуска: here-documents вынимаются, остаток проверяется. -> текст ошибки или None."""
    try:
        cmd, _ = K.lift_heredocs(cmd)
    except K._Deny as e:
        return str(e)
    return K.check_command(cmd, parsed, pipeamp, abs_scratch)


class Base(unittest.TestCase):
    policy = REVIEWER

    def setUp(self):
        use(self.policy)

    def ok(self, cmd):
        self.assertIsNone(chk(cmd), cmd)

    def no(self, cmd, start):
        err = chk(cmd)
        self.assertIsNotNone(err, cmd)
        self.assertTrue(err.startswith(start), f"{cmd!r}\n-> {err!r}\nwant start {start!r}")
        return err


class Allowed(Base):
    """Прежнее поведение: допустимые команды проходят."""

    def test_simple(self):
        for cmd in ["ls", "ls -la src/", "cat logs/run_1.jsonl | head -5", "grep -n foo src/*.py | wc -l",
                    "jq -r .event logs/run_1.jsonl | sort | uniq -c", "sed -n '1,5p' src/harness.py",
                    "awk '{print $1}' logs/results.jsonl", "awk -F, '$3 > 5 {print}' f", "cut -d: -f1 f | sort -u",
                    "od -c f | head", "xxd f | head", "nl -ba f", "column -t f", "rev f", "comm -12 a b",
                    "tr a-z A-Z < f", "printf '%s\\n' a b", "seq 1 5", "expr 1 + 2", "which jq", "pwd",
                    "basename src/a.py", "dirname src/a.py", "paste -sd, f", "echo 'it'\\''s'", "true", ":"]:
            self.ok(cmd)

    def test_control_flow(self):
        for cmd in ["for f in logs/*; do head -n 3 \"$f\"; done",
                    "if [ -f x ]; then echo y; elif [ -d x ]; then echo d; else echo n; fi",
                    "while read l; do echo \"$l\"; done < logs/results.jsonl",
                    "until false; do break; done", "! grep -q x f && echo none",
                    "for n in $(seq 1 3); do echo $n; done", "{ echo a; echo b; } | sort",
                    "(cd logs && ls) | wc -l", "cd logs && ls", "ls | while read f; do echo \"$f\"; done"]:
            self.ok(cmd)

    def test_substitutions_and_arith(self):
        for cmd in ["x=$(ls | wc -l); echo $x", "echo \"n=$(grep -c a f)\"", "echo `ls`", "echo \"$((1+2))\"",
                    "echo $((1+2))", "(( n > 3 )) && echo y", "[[ \"$a\" > \"$b\" ]] && echo y",
                    "[[ $a == x* || $b < c ]] && echo y", "echo ${x:-default}", "comm -3 <(sort a) <(sort b)",
                    "cat <(ls)", "v=$(echo $(echo hi)); echo $v"]:
            self.ok(cmd)

    def test_redirections(self):
        for cmd in ["ls 2>/dev/null", "ls 2>&1 | head", "ls >/dev/null 2>&1", "ls &>/dev/null", "ls >&2",
                    "grep x f < logs/results.jsonl", "echo hi > scratch/a.txt", "echo hi >> scratch/a.txt",
                    "cd logs; echo hi > ../scratch/a.txt", "echo hi > 'scratch/a.txt'"]:
            self.ok(cmd)

    def test_python_runs_heredoc(self):
        for cmd in ["python3 -c 'print(1)'", "python3 - <<'EOF'\nprint(1)\nEOF",
                    "python3 - <<\"EOF\"\nprint('$x')\nEOF", "python3 - <<EOF\nprint(1)\nEOF",
                    "cat <<-'EOF'\n\tx\n\tEOF", "runs show 1 1-5", "runs steps 6 1-12",
                    "python3 - <<'A' && python3 - <<'B'\nprint(1)\nA\nprint(2)\nB"]:
            self.ok(cmd)

    def test_xargs_find(self):
        for cmd in ["ls | xargs -n1 echo", "find . -name '*.py' | xargs grep -l foo", "ls | xargs",
                    "find src -type f -maxdepth 1", "ls | xargs -I {} head -n1 {}"]:
            self.ok(cmd)

    def test_comments(self):
        self.ok("ls # rm -rf /")
        self.ok("ls  # perl\necho hi")

    def test_pipe_amp_recorded(self):
        pa = []
        self.assertIsNone(chk("ls |& head", pipeamp=pa))
        self.assertEqual(pa, [3])

    def test_parsed_words(self):
        parsed = []
        self.assertIsNone(chk("ls -l | grep x", parsed=parsed))
        self.assertEqual([w for w, _ in parsed], [["ls", "-l"], ["grep", "x"]])
        self.assertTrue(parsed[1][1]["piped"])


class Denied(Base):
    """Прежнее поведение: запрещённое отклоняется прежними текстами."""

    def test_programs(self):
        self.no("perl -e 1", "'perl' is not allowed. Allowed programs: ")
        self.no("ls | bash", "'bash' is not allowed")
        self.no("echo $(sh -c ls)", "'sh' is not allowed")
        self.no("cat <(perl x)", "'perl' is not allowed")
        self.no("eval ls", "'eval' is not allowed")
        self.no("source x", "'source' is not allowed")
        self.no("sleep 1", "'sleep' is not allowed")
        self.no("file x", "'file' is not allowed")
        self.no("timeout 5 ls", "'timeout' is not allowed")

    def test_write_programs(self):
        for p in ["rm x", "cp a b", "mv a b", "mkdir d", "touch f", "tee f", "ln -s a b", "chmod +x f"]:
            self.no(p, f"'{p.split()[0]}' writes files: only scratch/ can be written")
        self.no("ls | xargs rm", "'rm' writes files")

    def test_write_redirections(self):
        self.no("ls > out.txt", "'>out.txt': only scratch/ can be written")
        self.no("ls > /tmp/x", "'>/tmp/x': only scratch/ can be written")
        self.no("ls >> src/a.py", "'>>src/a.py': only scratch/ can be written")
        self.no("ls &> f", "'&>f': only scratch/ can be written")
        self.no("echo > scratch", "'>scratch':")
        self.no("echo > $HOME/x", "'>$HOME/x':")

    def test_option_rules(self):
        self.no("sed -i s/a/b/ f", "sed -i is not allowed: only scratch/ can be written")
        self.no("sed --in-place s/a/b/ f", "sed -i is not allowed")
        self.no("awk 'BEGIN{system(\"ls\")}'", "awk may only read and print")
        self.no("awk '{print > \"f\"}' x", "awk may only read and print")
        self.no("awk -f prog.awk x", "awk -f (program from a file) is not allowed")
        self.no("find . -exec rm {} \\;", "find actions like -exec/-delete are not allowed")
        self.no("find . -delete", "find actions like")
        self.no("sort -o x f", "sort -o is not allowed")
        self.no("diff <(ls) <(ls)", "diff can only compare two files here")
        self.no("ls | diff - f", "diff can only compare two files here")
        self.no("ls | xargs cd", "xargs can only run a program from the list, not 'cd'")
        self.no("command ls", "command works here only as command -v NAME")

    def test_shell_forms(self):
        self.no("ls &", "background jobs ('&') are not allowed")
        self.no("echo ${x:-$(rm a)}", "command substitution inside ${...} or $((...)) is not supported")
        self.no("echo $(( $(ls) ))", "command substitution inside ${...} or $((...))")
        self.no("echo 'abc", "unbalanced quotes")
        self.no('echo "abc', "unbalanced quotes")
        self.no("echo $(ls", "unbalanced '$('")
        self.no("echo $((1+2", "unbalanced $((")
        self.no("[[ a == b", "unbalanced '[['")
        self.no("echo a <<< b", "here-strings (<<<) are not supported")
        self.no("ls >(cat)", "output process substitution >(...) is not supported")
        self.no("cat <<EOF\n$x\nEOF", "the here-document delimiter EOF is unquoted")
        self.no("echo $(cat <<'E'\nx\nE\n)", "here-documents (<<) are not supported inside $(...) or `...`")
        self.no("for x y z", "loops must look like: for f in logs/*")
        self.no("report", "'report' is a separate tool, not a shell command")
        self.no("finish", "'finish' is a separate tool")
        self.no("ls \x00", "the command contains a NUL byte")
        self.no("echo " + "a" * (C.MAX_CMD + 1), f"the command is {C.MAX_CMD + 6} characters long")
        self.no("echo " + "$(" * (C.MAX_DEPTH + 2) + ")" * (C.MAX_DEPTH + 2), "command substitutions are nested")


class Backticks(Base):
    """01.12 (BR9): команда из `...`, которой нет в списке, — правило про обратные кавычки, а не «'pythonn' is not allowed»."""

    REGEX = "python3 -c \"import re; print(re.findall(r'```python\\n(.*?)```', s))\""

    def test_python_regex_in_double_quotes(self):
        err = self.no(self.REGEX, "bash runs the text between backticks as a command, also inside double quotes")
        self.assertIn("here `python\\n(.*?)` would run", err)
        self.assertIn("'pythonn' is not a program from the list", err)
        self.assertIn("python3 - <<'EOF'", err)
        self.assertNotIn("Allowed programs", err)

    def test_recorded_cases(self):
        # куски из логов RV2–RV5 и писателя (BR9): что разбор называл программой
        for cmd, p in [(self.REGEX, "pythonn"),
                       ("python3 -c \"c=m.split('```python')[1].strip() if '```' in m else m\"",
                        "python')[1].strip() if '"),
                       ("python3 -c \"FULL=re.compile(r'\\`\\`\\`python\\n(.*?)\\`\\`\\`')\"", None),
                       ("grep \"`whoami`\" f", "whoami")]:
            err = chk(cmd)
            if p is None:           # обратные кавычки экранированы: это обычные символы, команда допустима
                self.assertIsNone(err, cmd)
                continue
            self.assertTrue(err.startswith("bash runs the text between backticks"), (cmd, err))

    def test_bare_backticks(self):
        err = self.no("echo `whoami`", "bash runs the text between backticks")
        self.assertIn("'whoami' is not a program", err)

    def test_long_text_cut(self):
        err = self.no("echo \"`" + "zz " * 40 + "`\"", "bash runs the text between backticks")
        self.assertIn("...` would run", err)

    def test_allowed_inside_backticks(self):
        self.ok("echo \"n=`ls | wc -l`\"")
        self.ok("echo `ls`")

    def test_backticks_as_text(self):
        self.ok("grep '```python' f")
        self.ok("python3 -c 'import re; re.findall(r\"```python\\n(.*?)```\", s)'")
        self.ok("python3 - <<'EOF'\nimport re\nre.findall(r'```python\\n(.*?)```', s)\nEOF")
        self.ok("echo \"\\`ls\\`\"")

    def test_write_program_in_backticks_keeps_its_message(self):
        self.no("echo `rm x`", "'rm' writes files")

    def test_without_python(self):
        use(BARE)
        err = self.no("echo \"`whoami`\"", "bash runs the text between backticks")
        self.assertTrue(err.endswith("Backticks are plain characters inside single quotes."), err)

    def test_dollar_paren_not_backtick_message(self):
        self.no("echo \"$(whoami)\"", "'whoami' is not allowed")


class SubstAsCommand(Base):
    def test_output_as_command(self):
        self.no("$(echo ls) -la", "the output of $(...) or `...` cannot be run as a command here")
        self.no("`echo ls`", "the output of $(...) or `...` cannot be run as a command here")


class ProcSubstInput(Base):
    """01.12 (BR9): done < <(cmd) — допустимый bash; был «'X' is not allowed»."""

    def test_read_loop(self):
        self.ok("while IFS= read -r l; do echo \"$l\"; done < <(jq -r .a logs/run_1.jsonl | head -56)")
        self.ok("cat < <(ls)")
        self.ok("while read a; do echo $a; done < <(ls) | sort")

    def test_command_inside_checked(self):
        self.no("while read l; do echo; done < <(rm x)", "'rm' writes files")
        self.no("while read l; do echo; done < <(perl x)", "'perl' is not allowed")

    def test_meta(self):
        parsed = []
        self.assertIsNone(chk("cat < <(ls)", parsed=parsed))
        cat = [m for w, m in parsed if w[0] == "cat"][0]
        self.assertTrue(cat["redir_in"])


class Case(Base):
    """01.12 (BR9): case … esac; был «'case' is not allowed». Шаблоны не исполняются, команды веток проверяются."""

    def test_forms(self):
        for cmd in ['case "$c" in *"look at"*) echo yes;; *) echo no;; esac',
                    "case $x in\n  a) echo a;;\n  b|c) echo bc;;\n  *) echo other;;\nesac",
                    "case $x in (a|b) echo ab;; esac",
                    "case $x in a) echo a; esac",
                    "case $x in a) echo a\nesac",
                    "case $x in a) echo a;& b) echo b;;& *) echo c;; esac",
                    "case $x in esac",
                    "case $x in 'a)b') echo q;; \"c d\") echo r;; esac",
                    "case $a in x) case $b in y) echo xy;; esac;; esac",
                    "for f in a b; do case \"$f\" in a) echo A;; esac; done",
                    "v=$(case $x in a) echo 1;; *) echo 2;; esac); echo $v",
                    "case $x in a) (echo sub);; esac",
                    "case $x in a) echo a | grep a;; esac | wc -l",
                    "case $(ls | head -1) in a*) echo a;; esac",
                    "echo case; echo esac; cases=1; echo $cases"]:
            self.ok(cmd)

    def test_branch_commands_checked(self):
        self.no("case $x in a) rm f;; esac", "'rm' writes files")
        self.no("case $x in a) echo;; b) perl -e 1;; esac", "'perl' is not allowed")
        self.no("case $x in a) ls > out;; esac", "'>out': only scratch/ can be written")
        self.no("case $(perl x) in a) echo;; esac", "'perl' is not allowed")

    def test_bad_forms(self):
        self.no("case $x in $(ls)) echo;; esac", "command substitution in a case pattern is not supported")
        self.no("case $x in `ls`) echo;; esac", "command substitution in a case pattern")
        self.no("case $x in \"$(ls)\") echo;; esac", "command substitution in a case pattern")
        self.no("case $x in a) echo a;;", "unbalanced 'case': it must end with esac")
        self.no("case $x", "unbalanced 'case'")
        self.no("case $x in a; esac", "a case pattern must end with ')'")
        self.no("case $x in 'a) echo;; esac", "unbalanced quotes")
        self.no("case a b in x) echo;; esac", "case must look like")


class Functions(Base):
    """01.12 (BR9): своя функция (show() { … }); был «'show' is not allowed». Тело проверяется; имя не может
    подменять программу или команду оболочки."""

    def test_define_and_call(self):
        for cmd in ['show() { echo "$1"; }; for n in 1 2; do show $n; done',
                    "function show { echo hi; }; show",
                    "function show() { echo hi; }; show",
                    "f() ( echo sub ); f",
                    "f ()\n{\n  grep -c x \"$1\"\n}\nf logs/run_1.jsonl",
                    "show_line() { sed -n \"$1p\" logs/run_6.jsonl; }; show_line 3 | jq .event",
                    "f() { echo hi; }; echo $(f)"]:
            self.ok(cmd)

    def test_body_checked(self):
        self.no("f() { rm x; }; f", "'rm' writes files")
        self.no("f() { perl -e 1; }; f", "'perl' is not allowed")
        self.no("f() { ls > out; }", "'>out': only scratch/ can be written")

    def test_names(self):
        for name in ["perl", "cat", "eval", "rm", "python3", "runs", "bash", "exec", "source", "cd", "echo"]:
            self.no(f"{name}() {{ :; }}", f"a function cannot be named '{name}' here")
        self.no("function sh { :; }", "a function cannot be named 'sh' here")

    def test_function_builtins(self):
        self.ok('show() { local n="$1" f="x $2"; shift 2; echo "$n $f"; return 0; }; show a b')
        self.no("local x=1", "'local' is not allowed")                  # вне своей функции — как раньше
        self.no('f() { local x=$(perl -e 1); }; f', "'perl' is not allowed")

    def test_tool_names(self):
        self.no("report() { :; }", "'report' is a separate tool, not a shell command")
        self.no("finish() { :; }", "'finish' is a separate tool")

    def test_call_without_definition(self):
        self.no("show 1", "'show' is not allowed")

    def test_conditional_definition_cannot_unlock_a_program(self):
        self.no("if false; then perl() { :; }; fi; perl -e 1", "a function cannot be named 'perl'")

    def test_xargs_cannot_call_function(self):
        self.no("f() { echo; }; ls | xargs f", "'f' is not allowed")

    def test_not_a_definition(self):
        self.ok("echo 'show()'")
        self.ok("echo show")


class ScratchAbsolute(Base):
    """01.12 (BR9): «/» — корень вида, > /scratch/x — тот же scratch/x (был отказ, 3 из 9 отказов записи)."""

    def test_allowed_and_recorded(self):
        for cmd, pos in [("echo hi > /scratch/a.txt", 10), ("echo hi > \"/scratch/a.txt\"", 10),
                         ("echo hi >>/scratch/a.txt", 10), ("ls 2> /scratch/err.txt", 6),
                         ("cat > /scratch/d.py <<'PY'\nprint(1)\nPY", 6),
                         ("echo $(echo hi > /scratch/x)", 17)]:
            got = []
            self.assertIsNone(chk(cmd, abs_scratch=got), cmd)
            lifted, _ = K.lift_heredocs(cmd)
            self.assertEqual(len(got), 1, cmd)
            self.assertIn(lifted[got[0]], "/\"", cmd)
            self.assertEqual(got[0], pos, cmd)

    def test_relative_not_recorded(self):
        got = []
        self.assertIsNone(chk("echo hi > scratch/a.txt", abs_scratch=got))
        self.assertEqual(got, [])

    def test_outside_denied(self):
        self.no("echo > /scratch/../etc/x", "'>/scratch/../etc/x': only scratch/ can be written")
        self.no("echo > /scratchy/a", "'>/scratchy/a':")
        self.no("echo > /scratch", "'>/scratch':")
        self.no("echo > /scratch/", "'>/scratch/':")
        self.no("echo > /tmp/x", "'>/tmp/x':")

    def test_writer_has_no_scratch(self):
        use(WRITER)
        self.no("echo hi > /scratch/a.txt", "'>/scratch/a.txt': nothing can be written anywhere here")


class WriterMessages(Base):
    policy = WRITER

    def test_readonly_text(self):
        err = self.no("cat > /tmp/sim.py <<'EOF'\nx\nEOF", "'>/tmp/sim.py': nothing can be written anywhere here, "
                      "neither in the working directory nor in /tmp; print results to stdout")
        self.assertNotIn("the directory is read-only", err)
        self.no("cat > analyze.py <<'EOF'\nx\nEOF", "'>analyze.py': nothing can be written anywhere here")
        self.no("rm x", "'rm' writes files: nothing can be written anywhere here")
        self.no("sed -i s/a/b/ f", "sed -i is not allowed: nothing can be written anywhere here")

    def test_writer_still_has_python(self):
        self.ok("python3 - <<'EOF'\nprint(1)\nEOF")
        self.no("runs show 1", "'runs' is not allowed")


class UnknownTool(unittest.TestCase):
    """01.12 (BR9): программа белого списка, вызванная как инструмент, — подсказка, если bash предложен."""

    def setUp(self):
        use(REVIEWER)

    def test_hint(self):
        h = F.program_hint
        self.assertEqual(h("runs", ["bash", "report", "finish"]), " runs is a program: run it with the bash tool.")
        self.assertEqual(h("python3 -c \"print(1)\"", ["bash", "edit", "check"]),
                         " python3 is a program: run it with the bash tool.")
        self.assertEqual(h("cat", ["bash", "edit", "check"]), " cat is a program: run it with the bash tool.")
        self.assertEqual(h("runs", ["report", "finish"]), "")         # финал: bash нет — подсказка была бы неверна
        self.assertEqual(h("read", ["edit", "check"]), "")
        self.assertEqual(h("show", ["bash", "report", "finish"]), "")   # не программа
        self.assertEqual(h("", ["bash"]), "")
        self.assertEqual(h(None, ["bash"]), "")
        self.assertEqual(h("bash", ["bash", "report"]), "")            # имя уже инструмент

    def test_writer_without_runs(self):
        use(WRITER)
        self.assertEqual(F.program_hint("runs", ["bash", "edit", "check"]), "")


class EditArgs(unittest.TestCase):
    """01.12 (BR9): нет аргумента edit — «Missing required argument», не «must all be strings»."""

    def setUp(self):
        import tempfile
        import os
        from nrhsi.editor import edit as ED
        from nrhsi.editor import lint as LI
        self.lint, LI.lint_note = LI.lint_note, lambda old, new, rel: ""   # pyflakes здесь ни при чём (и есть не везде)
        self.LI = LI
        self.ED = ED
        self.root = os.path.realpath(tempfile.mkdtemp())
        os.makedirs(os.path.join(self.root, "src"))
        with open(os.path.join(self.root, "src", "a.py"), "w") as f:
            f.write("x = 1\n")

    def tearDown(self):
        import shutil
        self.LI.lint_note = self.lint
        shutil.rmtree(self.root)

    def refused(self, args):
        text, rec = self.ED.do_edit(args, self.root, {"edit_fail": {}, "edits_applied": 0})
        return text

    def test_missing(self):
        self.assertIn("Missing required argument: path.", self.refused({"old_string": "x = 1", "new_string": "x = 2"}))
        self.assertIn("Missing required argument: old_string.", self.refused({"path": "src/a.py", "new_string": "y"}))
        self.assertIn("Missing required argument: new_string.", self.refused({"path": "src/a.py", "old_string": "x"}))

    def test_wrong_type(self):
        self.assertIn("path: Expected type: string, got: int.",
                      self.refused({"path": 3, "old_string": "x = 1", "new_string": "x = 2"}))
        self.assertIn("new_string: Expected type: string, got: list.",
                      self.refused({"path": "src/a.py", "old_string": "x = 1", "new_string": ["x"]}))

    def test_unexpected(self):
        self.assertIn("Unexpected argument: command. edit takes path, old_string and new_string.",
                      self.refused({"command": "echo", "path": "src/a.py", "old_string": "", "new_string": ""}))

    def test_good_edit_still_applies(self):
        text = self.refused({"path": "src/a.py", "old_string": "x = 1", "new_string": "x = 2"})
        self.assertNotIn("Error", text)
        with open(f"{self.root}/src/a.py") as f:
            self.assertEqual(f.read(), "x = 2\n")


if __name__ == "__main__":
    unittest.main()
