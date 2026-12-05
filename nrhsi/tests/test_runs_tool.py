"""06.12 (автор: «дать runs как tool calling везде, где мы его даем… сам код был в одном месте, и из этого же места
генерировалась спека для help и для тул коллов»): инструмент runs — та же программа, описание одно.

  python3 -m unittest nrhsi.tests.test_runs_tool
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from nrhsi import researcher as F
from nrhsi import runs_spec as RS
from nrhsi.researcher import cfg as C
from nrhsi.researcher import sandbox as S
from nrhsi.tests.test_runs_edit import make_logs, numbered

RUNS = os.path.join(C.BIN, "runs")
P = RS._prog


def sample_log():
    """Лог под образцы README: прогон 6, событие 1 — промпт с инструментом, события 40-42 — как в образцах."""
    ls = "\n".join(f"{c}.csv" for c in "abcdefghijklmn") + "\n"
    ls += "x" * (P.ONE_W + 3911 - len(ls))            # в образце: первые ONE_W знаков и «(+3911 chars)»
    call = {"role": "assistant", "content": P.SAMPLES[2][2][1], "tool_calls": [{"id": "1", "type": "function", "function": {
        "name": "run_tool", "arguments": '{"name": "ls", "args": {"path": "/data"}}'}}]}
    recs = [{"event": "prompt", "tools": [P._TOOL], "messages": [
        {"role": "system", "content": "You work with the files in /data. Use the tool run_tool."},
        {"role": "user", "content": "How many csv files are there?"}]}, {"event": "model", "message": call}]
    recs += [{"event": "bridge", "call": "send"} for _ in range(37)]
    recs += [{"event": "model", "message": call}, {"event": "env", "message": {"role": "tool", "content": ls}},
             {"event": "harness", "message": {"role": "user", "content": "You have 5 steps left."}},
             {"event": "bridge", "call": "end", "reason": "finished"}]
    return numbered(recs)


class Spec(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp())
        make_logs(os.path.join(self.d, "logs"))
        open(os.path.join(self.d, "logs", "run_6.jsonl"), "w").write("".join(json.dumps(r) + "\n" for r in sample_log()))
        open(os.path.join(self.d, "logs", "results.jsonl"), "a").write('{"run": 6, "ok": true, "reason": "success"}\n')

    def tearDown(self):
        shutil.rmtree(self.d)

    def run_(self, *args):
        """-> (rc, stdout, stderr): вывод читает модель (stdout — канал из RUNS_STDOUT)."""
        r, w = os.pipe()
        st = os.fstat(w)
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "RUNS_STDOUT": f"{st.st_dev}:{st.st_ino}"}
        p = subprocess.Popen([sys.executable, RUNS, *args], cwd=self.d, env=env, stdout=w, stderr=subprocess.PIPE)
        os.close(w)
        out = os.fdopen(r, "rb").read().decode()
        err = p.stderr.read().decode()
        p.stderr.close()
        return p.wait(), out, err

    def call(self, args):
        return self.run_("--call", json.dumps(args))

    def test_schema_help_readme_come_from_one_list(self):
        """Параметры схемы, строки справки, строка промпта и README названы одним списком PARAMS / EXAMPLES."""
        props = RS.tool_schema()["function"]["parameters"]["properties"]
        self.assertEqual(list(props), [k for k, *_ in P.PARAMS])
        rc, helped, _ = self.run_("--help")
        self.assertEqual(helped, RS.help_text())
        for k, t, c, d in P.PARAMS:
            self.assertEqual(props[k]["description"], d)
            self.assertIn(d, helped)
            self.assertIn(f"    {k} — {d[0].lower() + d[1:]}\n", RS.prompt_line())
        for a, note in P.EXAMPLES:
            self.assertIn(RS.cli_line(a), helped)
            self.assertIn(RS.cli_line(a), RS.readme())
            self.assertIn(RS.call_line(a), RS.tool_schema()["function"]["description"])
        self.assertEqual(RS.call_line(P.EXAMPLES[3][0]), 'runs {"run": [6], "from": 40, "to": 45, "format": "full"}')

    def test_every_example_runs_and_the_call_prints_what_the_command_prints(self):
        """Каждый пример исполняется; вызов инструмента печатает то же, что команда (с точностью до вида подсказок)."""
        import shlex
        for a, _ in P.EXAMPLES:
            if "lines" in a:                    # строк 61-120 у события образца нет: пример проверен разбором и тестом lines
                self.assertEqual(self.call(a)[2].splitlines()[0], "runs: lines 61-120: the output has 4 lines")
                continue
            rc1, out1, err1 = self.call(a)
            rc2, out2, err2 = self.run_(*shlex.split(RS.cli_line(a))[1:])
            self.assertIn(rc1, (0, 1), (a, err1))                                  # 1 — у grep нет совпадений
            self.assertEqual((rc1, [l for l in out1.splitlines() if not l.startswith("[")]),
                             (rc2, [l for l in out2.splitlines() if not l.startswith("[")]), a)

    def test_readme_samples_are_what_the_program_prints(self):
        """Образцы вывода в README — настоящий вывод программы на логе с такими событиями."""
        for _, a, lines in P.SAMPLES:
            rc, out, err = self.call(a)
            got = [l for l in out.rstrip("\n").splitlines() if not l.startswith("[")]      # пустая строка после события — разделитель
            self.assertEqual(got, lines, (a, err))

    def test_hints_speak_the_form_of_the_call(self):
        rc, out, _ = self.call({"run": [6], "from": 40, "to": 42})
        self.assertEqual(out.splitlines()[-1], '[one line per event; the whole text of an event: runs {"run": [6], "from": 40, "to": 40, "format": "full"}]')
        rc, out, _ = self.run_("6", "--from", "40", "--to", "42")
        self.assertEqual(out.splitlines()[-1], "[one line per event; the whole text of an event: runs 6 --from 40 --to 40 --format full]")

    def test_errors_of_a_call(self):
        ex = 'examples: runs {}    runs {"run": [6], "from": 40, "to": 45, "format": "full"}    runs {"run": [6], "grep": ["-i", "error"]}\n'
        for a, text in (({"runs": [6]}, "runs: Unknown argument: runs. Arguments: run, outcome, from, to, event, format, grep, lines\n"),
                        ({"run": [6], "to": "45"}, 'runs: to: Expected type: int, got: str. Example: runs {"run": [6], "from": 40, "to": 45, "format": "full"}\n'),
                        ({"run": "6"}, 'runs: run: Expected type: array[int], got: str. Example: runs {"run": [6]}\n'),
                        ({"run": [6], "grep": []}, 'runs: grep: Missing pattern. Example: runs {"run": [6], "grep": ["-i", "error"]}\n'),
                        ({"run": [6], "format": "long"}, "runs: format long: the formats are oneline, medium, full, json\n"),
                        ({"run": [99]}, "runs: there is no run 99; the runs are 1, 2, 6\n")):
            rc, out, err = self.call(a)
            self.assertEqual((rc, out, err), (2, "", text + ex), a)
        rc, out, err = self.run_("--call", "{not json")
        self.assertEqual(rc, 2)
        self.assertTrue(err.startswith("runs: Expected type: object, got: "), err)

    def test_lines_read_on_inside_the_call(self):
        """06.12 (автор: «он не умеет пагинировать. надо научить прямо внутри тулл колл»): что не влезло — тем же вызовом
        с lines; строки — те же, что у команды в конвейер."""
        d = os.path.join(self.d, "logs")
        recs = numbered([{"event": "prompt", "messages": [{"role": "user", "content": "\n".join(f"line {i} " + "p" * 50 for i in range(400))}]},
                         {"event": "model", "message": {"role": "assistant", "content": "a"}},
                         {"event": "bridge", "call": "end", "reason": "finished"}])
        open(os.path.join(d, "run_7.jsonl"), "w").write("".join(json.dumps(r) + "\n" for r in recs))
        open(os.path.join(d, "results.jsonl"), "a").write('{"run": 7, "ok": true, "reason": "success"}\n')
        whole = subprocess.run([sys.executable, RUNS, "7", "--from", "1", "--to", "1", "--format", "full"], cwd=self.d, capture_output=True,
                               text=True, env={**os.environ, "RUNS_STDOUT": "0:0"}).stdout.splitlines()
        got, nxt, calls = [], {"run": [7], "from": 1, "to": 1, "format": "full"}, 0
        while nxt:
            rc, out, err = self.call(nxt)
            self.assertEqual((rc, err), (0, ""))
            self.assertLess(len(out), 8000)
            ls = out.splitlines()
            got += [l for l in ls if not l.startswith("[")]
            m = __import__("re").search(r"the (?:rest|next): runs (\{.*?\})[;\]]", ls[-1])
            nxt, calls = (json.loads(m.group(1)) if m else None), calls + 1
            self.assertLess(calls, 9)
        self.assertEqual(got, whole)
        self.assertGreater(calls, 2)
        rc, out, err = self.call({"run": [7], "event": "prompt", "grep": ["line"]})
        self.assertRegex(out.splitlines()[-1], r'^\[lines 1-\d+ of 400 are shown; the next: runs \{"run": \[7\], "event": "prompt", "grep": \["line"\], "lines": \[\d+, 400\]\}; or narrow')
        rc, out, err = self.call({"run": [7], "lines": [5]})
        self.assertEqual((rc, err.splitlines()[0]), (2, 'runs: lines: Expected the first and the last line. Example: runs {"run": [6], "from": 40, "to": 40, "format": "full", "lines": [61, 120]}'))
        rc, out, err = self.call({"run": [7], "lines": [50, 60]})
        self.assertEqual((rc, err.splitlines()[0]), (2, "runs: lines 50-60: the output has 3 lines"))

    def test_one_run_as_a_number_and_one_pattern_as_a_string(self):
        self.assertEqual(self.call({"run": 6, "from": 40, "to": 40}), self.call({"run": [6], "from": 40, "to": 40}))
        self.assertEqual(self.call({"run": [6], "grep": "csv"}), self.call({"run": [6], "grep": ["csv"]}))


@unittest.skipUnless(shutil.which("sandbox-exec") and os.path.exists(C.PY_LINK), "нужны sandbox-exec и cfg.PY_LINK")
class ToolInSandbox(unittest.TestCase):
    """Через харнесс: вызов инструмента — команда песочницы runs --call '{...}', вывод читает модель."""

    def setUp(self):
        from nrhsi.editor import cfg as EC  # noqa: F401
        F.apply_policy("final", {"RUNS_TOOL": True, "SCRATCH": False})
        self.home = os.path.realpath(tempfile.mkdtemp())
        self.root = os.path.join(self.home, "view")
        os.makedirs(os.path.join(self.root, "src"))
        make_logs(os.path.join(self.root, "logs"))
        self.here, C.HERE = C.HERE, self.home
        self.prof = S.sandbox_profile(self.root)

    def tearDown(self):
        C.HERE = self.here
        shutil.rmtree(self.home)

    def out(self, cmd):
        ok, shown, full, info, tr = F.bash_output(cmd, self.root, self.prof)
        self.assertTrue(ok, f"{cmd!r} -> {shown!r}")
        return shown

    def test_call_equals_command(self):
        self.assertEqual(self.out(RS.command({"run": [1], "from": 2, "to": 4})), self.out("runs 1 --from 2 --to 4").replace(
            "runs 1 --from 2 --to 2 --format full", 'runs {"run": [1], "from": 2, "to": 2, "format": "full"}'))
        self.assertEqual(self.out(RS.command({"grep": ["-c", "look"]})), self.out("runs grep -c look"))
        self.assertEqual(self.out(RS.command({"run": [1], "grep": ['"box"']})), '1 prompt user | Your task is to: find the "box".\n')
        self.assertEqual(self.out(RS.command({"run": [1], "grep": ["it's"]})), self.out("runs 1 grep \"it's\""))
        self.assertIn("runs: Unknown argument: path.", self.out(RS.command({"path": "logs"})))

    def test_writer_and_researcher_route_the_tool_to_the_program(self):
        from nrhsi.editor import tools as ET, schema as SC
        from nrhsi.researcher import tools as RT, prompt as RP
        self.assertEqual([t["function"]["name"] for t in SC.TOOLS], ["bash", "runs", "edit", "check"])
        self.assertEqual(SC.RUNS_SCHEMA, RS.tool_schema())
        seen = []

        class Run:
            st = {"bash_calls": 0, "bad_call": 0, "tool_calls": 1, "denied": 0, "truncated": 0, "repeats": 0}
            final_left, seen, root, prof = 0, {}, self.root, self.prof
        res = {}
        out, fin = ET.do_call(Run, "runs", json.dumps({"run": [1], "from": -1}), res)
        self.assertEqual(out, "[run 1: failed: step limit, 7 events; event 1 is the prompt]\n7 bridge | end, reason: step limit\n")
        self.assertEqual((res["via_runs_tool"], Run.st["bash_calls"]), (True, 1))
        Run.final_left = 2
        out, fin = ET.do_call(Run, "runs", json.dumps({"run": [1]}), {})
        self.assertEqual(out, "Error: runs is no longer available; this command was not run.")
        tools, RP.TOOLS = RP.TOOLS, [RP.TOOLS[0], RS.tool_schema()]
        try:
            self.assertEqual(RT._runs_as_bash({"run": [1]}, {})["command"], RS.command({"run": [1]}))
        finally:
            RP.TOOLS = tools
