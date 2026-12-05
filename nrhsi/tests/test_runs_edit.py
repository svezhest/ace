"""03.12 (RN): программа runs (bin/runs) и edit с сопоставлением по пробелам.

  python3 -m unittest nrhsi.tests.test_runs_edit
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from nrhsi import researcher as F
from nrhsi.researcher import cfg as C
from nrhsi.researcher import sandbox as S
from nrhsi.editor import edit as ED

RUNS = os.path.join(C.BIN, "runs")
ENV_TEXT = "\n".join(f"line {i}" for i in range(1, 41))


TOOL = {"type": "function", "function": {"name": "act"}}


def numbered(recs):
    return [{"n": n, **{k: v for k, v in r.items() if k != "n"}} for n, r in enumerate(recs, 1)]


def log_run1():
    """Форма раннера (05.12): номер в каждой записи, событие 1 — промпт (все сообщения до первого ответа модели)."""
    return numbered([
        {"event": "prompt", "messages": [{"role": "system", "content": "You are an agent.\nBe brief."},
                                         {"role": "user", "content": "Your task is to: find the \"box\"."}],
         "tools": [TOOL], "task_messages": [2]},
        {"event": "model", "message": {"role": "assistant", "content": "Let me look.", "reasoning": "The box may be on the table.\nI look first.",
                                       "tool_calls": [{"function": {"name": "act", "arguments": "{\"action\": \"look\"}"}}]}},
        {"event": "bridge", "call": "send"},
        {"event": "env", "message": {"role": "tool", "content": ENV_TEXT}},
        {"event": "harness", "from": "src/step_budget.md", "message": {"role": "user", "content": "You have 1 step(s) left."}},
        {"event": "model", "message": {"role": "assistant", "content": "done\\n" + "x" * 200}},
        {"event": "bridge", "call": "end", "reason": "step limit"},
    ])


def make_logs(d):
    os.makedirs(d)
    with open(os.path.join(d, "results.jsonl"), "w") as f:
        f.write('{"run": 1, "ok": false, "reason": "step limit"}\n{"run": 2, "ok": true, "reason": "success"}\n')
    with open(os.path.join(d, "run_1.jsonl"), "w") as f:
        f.write("".join(json.dumps(r) + "\n" for r in log_run1()))
    with open(os.path.join(d, "run_2.jsonl"), "w") as f:
        f.write("".join(json.dumps(r) + "\n" for r in numbered(log_run1()[:3] + [{"event": "bridge", "call": "end", "reason": "finished"}])))


class RunsProgram(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp())
        make_logs(os.path.join(self.d, "logs"))

    def tearDown(self):
        shutil.rmtree(self.d)

    def run_(self, *args, direct=False):
        """-> (rc, stdout, stderr); direct — stdout программы и есть канал, названный в RUNS_STDOUT."""
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        r, w = os.pipe()
        if direct:
            st = os.fstat(w)
            env["RUNS_STDOUT"] = f"{st.st_dev}:{st.st_ino}"
        else:
            env["RUNS_STDOUT"] = "0:0"
        p = subprocess.Popen([sys.executable, RUNS, *args], cwd=self.d, env=env, stdout=w, stderr=subprocess.PIPE)
        os.close(w)
        out = os.fdopen(r, "rb").read().decode()
        err = p.stderr.read().decode()
        p.stderr.close()
        return p.wait(), out, err

    def test_pipe_default_is_full_with_headers(self):
        rc, out, _ = self.run_("1", "--from", "2", "--to", "3")
        self.assertEqual(rc, 0)
        self.assertEqual(out, "==> 2 think <==\nThe box may be on the table.\nI look first.\n\n"
                              "==> 2 model assistant <==\nLet me look.\ntool call act: {\"action\": \"look\"}\n\n"
                              "==> 3 bridge <==\nsend\n\n")

    def test_prompt_is_one_event_in_parts(self):
        """Промпт — событие 1: поля записи, инструменты, затем каждое сообщение — под одним номером."""
        rc, out, _ = self.run_("1", "--to", "1")
        self.assertEqual(out, "==> 1 prompt <==\ntask_messages: [2]\n\n"
                              "==> 1 prompt, tools <==\n" + json.dumps(TOOL) + "\n\n"
                              "==> 1 prompt, message 1 of 2: system <==\nYou are an agent.\nBe brief.\n\n"
                              "==> 1 prompt, message 2 of 2: user <==\nYour task is to: find the \"box\".\n\n")
        self.assertEqual(self.run_("1", "--event", "prompt")[1], out)
        rc, out, _ = self.run_("1", "--event", "prompt", "--format", "json")
        self.assertEqual(out, open(os.path.join(self.d, "logs", "run_1.jsonl")).readline())    # строка лога — один раз
        rc, out, _ = self.run_("1", "grep", "brief", "--format", "json", "-i")
        self.assertEqual(json.loads(out)["n"], 1)

    def test_prompt_without_fields_and_tools(self):
        """Бенч без инструментов и без своих полей: у промпта только сообщения; сколько их и чьи — из записи."""
        d = os.path.join(self.d, "logs")
        recs = numbered([{"event": "prompt", "messages": [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"},
                                                          {"role": "user", "content": "c"}]},
                         {"event": "model", "message": {"role": "assistant", "content": "d"}},
                         {"event": "bridge", "call": "send", "sent": "print(1)\nprint(2)"},
                         {"event": "bridge", "call": "end", "reason": "finished"}])
        open(os.path.join(d, "run_2.jsonl"), "w").write("".join(json.dumps(r) + "\n" for r in recs))
        rc, out, _ = self.run_("2", direct=True)
        self.assertEqual(out.splitlines(), ["[run 2: ok, 4 events; event 1 is the prompt]", "1 prompt user | a", "1 prompt assistant | b",
                                            "1 prompt user | c", "2 model assistant | d", "3 bridge | send⏎sent:⏎print(1)⏎print(2)",
                                            "4 bridge | end, reason: finished",
                                            "[one line per event; the whole text of an event: runs 2 --from 3 --to 3 --format full]"])
        rc, out, _ = self.run_("2", "--event", "model", "--format", "oneline")
        self.assertEqual(out, "2 model assistant | d\n")       # ответ в промпте (пример) — не событие model

    def test_json_is_the_log_verbatim(self):
        rc, out, _ = self.run_("1", "--format", "json")
        self.assertEqual(out, open(os.path.join(self.d, "logs", "run_1.jsonl")).read())
        rc, out, _ = self.run_("1", "--format", "json", "--event", "env")
        self.assertEqual(json.loads(out)["n"], 4)   # задача до первого ответа модели — в промпте, не env

    def test_direct_is_oneline_with_header_and_hint(self):
        rc, out, _ = self.run_("1", direct=True)
        ls = out.splitlines()
        self.assertEqual(ls[0], "[run 1: failed: step limit, 7 events; event 1 is the prompt]")
        self.assertEqual(ls[1:5], ["1 prompt | task_messages: [2]", "1 prompt tools | " + json.dumps(TOOL),
                                   "1 prompt system | You are an agent.⏎Be brief.", '1 prompt user | Your task is to: find the "box".'])
        self.assertEqual(ls[5], "2 think | The box may be on the table.⏎I look first.")
        self.assertEqual(ls[6], '2 model assistant | Let me look.⏎tool call act: {"action": "look"}')
        self.assertEqual(ls[7], "3 bridge | send")
        self.assertTrue(ls[8].startswith("4 env tool | line 1⏎line 2⏎") and ls[8].endswith("chars)"), ls[8])
        self.assertIn("\\n", ls[10])                # буквальный \n из текста модели остался как был
        self.assertEqual(ls[-1], "[one line per event; the whole text of an event: runs 1 --from 1 --to 1 --format full]")
        rc, out, _ = self.run_("1", "--from", "-1", direct=True)       # всё событие на строке — подсказка не нужна
        self.assertEqual(out.splitlines()[1:], ["7 bridge | end, reason: step limit"])
        self.assertTrue(all(len(l) < 130 for l in ls[1:-1]))

    def test_event_selection(self):
        _, out, _ = self.run_("1", "--event", "prompt", "--format", "oneline")
        self.assertEqual([l.split(" ")[0] for l in out.splitlines()], ["1", "1", "1", "1"])
        _, out, _ = self.run_("1", "--event", "-think,-bridge", "--format", "oneline")
        self.assertEqual([" ".join(l.split(" ")[:2]) for l in out.splitlines()],
                         ["1 prompt"] * 4 + ["2 model", "4 env", "5 harness", "6 model"])
        _, out, _ = self.run_("1", "--event", "think", "--format", "oneline")
        self.assertEqual(len(out.splitlines()), 1)
        _, out, _ = self.run_("1", "--from", "-1", "--format", "oneline")
        self.assertEqual(out, "7 bridge | end, reason: step limit\n")

    def test_medium_cuts_the_middle(self):
        _, out, _ = self.run_("1", "--from", "4", "--to", "4", "--format", "medium")
        ls = out.splitlines()
        self.assertEqual(ls[0], "==> 4 env tool <==")
        self.assertEqual(ls[1:16], [f"line {i}" for i in range(1, 16)])
        self.assertEqual(ls[16], "… (+10 lines)")
        self.assertEqual(ls[17:32], [f"line {i}" for i in range(26, 41)])
        _, full, _ = self.run_("1", "--from", "4", "--to", "4", "--format", "full")
        self.assertEqual(full.splitlines()[1:41], [f"line {i}" for i in range(1, 41)])

    def test_list_and_outcome(self):
        _, out, _ = self.run_()
        self.assertEqual(out, "1 failed: step limit, 7 events\n2 ok, 4 events\n")
        _, out, _ = self.run_(direct=True)
        self.assertEqual(out.splitlines()[0], "[2 runs: 1 failed: step limit, 1 ok]")
        for w in ("failed", "step limit", "failed: step limit"):
            self.assertEqual(self.run_("--outcome", w)[1], "1 failed: step limit, 7 events\n")
        rc, _, err = self.run_("--outcome", "broken")
        self.assertEqual(rc, 2)
        self.assertIn("the outcomes here are failed: step limit, ok", err)

    def test_grep(self):
        rc, out, _ = self.run_("1", "grep", '"box"')
        self.assertEqual((rc, out), (0, '1 prompt user | Your task is to: find the "box".\n'))
        rc, out, _ = self.run_("grep", "-c", "look")
        self.assertEqual((rc, out), (0, "1:3\n2:3\n"))
        rc, out, _ = self.run_("grep", "-c", "look", "--event", "model")
        self.assertEqual(out, "1:2\n2:2\n")
        rc, out, _ = self.run_("grep", "-l", "line 40")
        self.assertEqual((rc, out), (0, "1\n"))
        rc, out, _ = self.run_("grep", "-n", "-A", "1", "line 39", "1")
        self.assertEqual(out, "4 env tool | line 39\n4 env tool | line 40\n")
        rc, out, _ = self.run_("grep", "left", "logs/run_1.jsonl")
        self.assertEqual(out, "5 harness user | You have 1 step(s) left.\n")
        rc, out, err = self.run_("1", "grep", "nothing-like-this", direct=True)
        self.assertEqual((rc, out), (1, ""))
        self.assertEqual(err, "[no matches; searched 1 run]\n")
        rc, out, err = self.run_("1", "grep", "line 40", "--format", "json")
        self.assertEqual(json.loads(out)["message"]["role"], "tool")
        rc, out, _ = self.run_("2", "1", "grep", "step limit", "--from", "-1")
        self.assertEqual(out, "1:7 bridge | end, reason: step limit\n")

    def test_errors(self):
        for args, part in ((("7",), "there is no run 7; the runs are 1, 2"), (("1", "--format", "short"), "the formats are"),
                           (("1", "--event", "step"), "the kinds of events are"), (("show", "1"), "Unknown argument: show"),
                           (("1", "--from"), "--from: Missing value"), (("1", "--from", "x"), "Expected an event number")):
            rc, out, err = self.run_(*args)
            self.assertEqual((rc, out), (2, ""), args)
            self.assertIn(part, err)
            self.assertIn("examples: runs", err)

    def test_page_and_long_event(self):
        d = os.path.join(self.d, "logs")
        big = numbered([{"event": "model", "message": {"role": "assistant", "content": "a"}}] +
                       [{"event": "env", "message": {"role": "user", "content": "\n".join(f"row {i} " + "y" * 60 for i in range(400))}}] +
                       [{"event": "model", "message": {"role": "assistant", "content": f"reply {k} " + "z" * 90}} for k in range(2, 200)])
        open(os.path.join(d, "run_2.jsonl"), "w").write("".join(json.dumps(r) + "\n" for r in big))
        rc, out, _ = self.run_("2", direct=True)
        ls = out.splitlines()
        self.assertLess(len(out), 8000)
        self.assertRegex(ls[-1], r"^\[events 1-\d+ of run 2 are shown; next: runs 2 --from \d+\]$")
        nxt = int(ls[-1].split("--from ")[1].rstrip("]"))
        self.assertEqual(ls[-3].split(" ")[0], str(nxt - 1))
        rc, out, _ = self.run_("2", "--from", "2", "--to", "2", "--format", "full", direct=True)
        ls = out.splitlines()
        self.assertLess(len(out), 8000)
        m = __import__("re").search(r"lines 1-(\d+) of (\d+) are shown; the rest: (runs 2 --from 2 --to 2 --format full) \| sed -n '(\d+),(\d+)p'", ls[-1])
        self.assertTrue(m, ls[-1])
        rc, pipe, _ = self.run_("2", "--from", "2", "--to", "2", "--format", "full")
        self.assertEqual(len(pipe.splitlines()), int(m.group(2)))
        self.assertEqual(pipe.splitlines()[:int(m.group(1))], ls[1:-1])
        rc, med, _ = self.run_("2", "--from", "2", "--to", "2", "--format", "medium", direct=True)
        self.assertEqual(len(med.splitlines()), 1 + 1 + 31 + 1)

    def test_long_prompt_is_paged_as_one_event(self):
        """Промпт длиннее страницы: показано начало, остаток — тем же sed, что у длинного события; дальше — с события 2."""
        d = os.path.join(self.d, "logs")
        recs = numbered([{"event": "prompt", "messages": [{"role": "user" if i % 2 else "assistant", "content": f"message {i} " + "p" * 300}
                                                          for i in range(60)]},
                         {"event": "model", "message": {"role": "assistant", "content": "a"}},
                         {"event": "bridge", "call": "end", "reason": "finished"}])
        open(os.path.join(d, "run_2.jsonl"), "w").write("".join(json.dumps(r) + "\n" for r in recs))
        rc, out, _ = self.run_("2", "--format", "full", direct=True)
        ls = out.splitlines()
        self.assertLess(len(out), 8000)
        m = __import__("re").fullmatch(r"\[event 1 of run 2: lines 1-(\d+) of 180 are shown; the rest: runs 2 --from 1 --to 1 --format full "
                                       r"\| sed -n '(\d+),180p'; a shorter view: --format medium; the events after it: runs 2 --from 2 "
                                       r"--format full\]", ls[-1])
        self.assertTrue(m, ls[-1])
        rc, pipe, _ = self.run_("2", "--from", "1", "--to", "1", "--format", "full")
        self.assertEqual(pipe.splitlines()[:int(m.group(1))], ls[1:-1])
        rc, out, _ = self.run_("2", direct=True)                    # по строке на сообщение: 60 строк по 80 знаков — влезает
        self.assertEqual(len(out.splitlines()), 1 + 60 + 2 + 1)

    def test_json_line_longer_than_page(self):
        """06.12 (ревью): в json событие — одна строка лога; длиннее страницы — показано начало и путь к событию по частям."""
        d = os.path.join(self.d, "logs")
        recs = numbered([{"event": "prompt", "messages": [{"role": "user", "content": "p" * 9000}]},
                         {"event": "model", "message": {"role": "assistant", "content": "a"}},
                         {"event": "bridge", "call": "end", "reason": "finished"}])
        open(os.path.join(d, "run_2.jsonl"), "w").write("".join(json.dumps(r) + "\n" for r in recs))
        rc, out, _ = self.run_("2", "--format", "json", direct=True)
        ls = out.splitlines()
        self.assertLess(len(out), 8000)
        self.assertEqual(len(ls), 3)
        self.assertTrue(json.dumps(recs[0]).startswith(ls[1]) and len(ls[1]) == 7600, len(ls[1]))
        self.assertEqual(ls[2], f"[event 1 of run 2: one line of {len(json.dumps(recs[0]))} characters, the first 7600 are shown; "
                                "the event in parts: runs 2 --from 1 --to 1 --format full; the events after it: runs 2 --from 2 "
                                "--format json]")

    def test_next_run_that_does_not_fit_is_not_started(self):
        """06.12 (ревью): первое событие следующего прогона не влезло — его шапки нет, подсказка зовёт с него же."""
        d = os.path.join(self.d, "logs")
        for n in (2, 3):
            recs = numbered([{"event": "prompt", "messages": [{"role": "user", "content": "\n".join(f"line {i} " + "p" * 50 for i in range(70))}]},
                             {"event": "model", "message": {"role": "assistant", "content": "a"}},
                             {"event": "bridge", "call": "end", "reason": "finished"}])
            open(os.path.join(d, f"run_{n}.jsonl"), "w").write("".join(json.dumps(r) + "\n" for r in recs))
        open(os.path.join(d, "results.jsonl"), "a").write('{"run": 2, "ok": true, "reason": "success"}\n{"run": 3, "ok": true, "reason": "success"}\n')
        rc, out, _ = self.run_("2", "3", "--to", "2", "--format", "full", direct=True)
        ls = out.splitlines()
        self.assertLess(len(out), 8000)
        self.assertEqual([l for l in ls if l.startswith("[run ")], ["[run 2: ok, 3 events; event 1 is the prompt]"])
        self.assertEqual(ls[-1], "[runs not shown yet: 3; next: runs 3 --to 2 --format full]")


@unittest.skipUnless(shutil.which("sandbox-exec") and os.path.exists(C.PY_LINK), "нужны sandbox-exec и cfg.PY_LINK")
class RunsInSandbox(unittest.TestCase):
    """Через харнесс писателя: `runs` — программа песочницы; «вывод читает модель» и «в конвейер» различаются."""

    def setUp(self):
        from nrhsi.editor import cfg as EC  # noqa: F401  (политика писателя: runs в белом списке)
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

    def test_direct_and_pipe(self):
        direct = self.out("runs 1")
        self.assertTrue(direct.startswith("[run 1: failed: step limit, 7 events; event 1 is the prompt]\n1 prompt | task_messages: [2]\n"), direct)
        self.assertIn("[one line per event;", direct)
        piped = self.out("runs 1 | head -2")
        self.assertEqual(piped, "==> 1 prompt <==\ntask_messages: [2]\n")
        self.assertEqual(self.out("runs 1 | wc -l").strip(), str(len(self.out("runs 1 --format full | cat").splitlines())))
        self.assertEqual(self.out("cd src; runs 1 --from -1"), self.out("runs 1 --from -1"))
        self.assertEqual(self.out("X=$(runs 1 --from 3 --to 3); echo \"$X\""), "==> 3 bridge <==\nsend\n")

    def test_list_grep_json(self):
        self.assertEqual(self.out("runs").splitlines()[1:], ["1 failed: step limit, 7 events", "2 ok, 4 events"])
        self.assertEqual(self.out("runs grep -c look"), "1:3\n2:3\n")
        self.assertEqual(self.out("runs 1 grep -c look"), "3\n")
        self.assertEqual(self.out("echo 2 | xargs -n1 runs --from -1"), "[run 2: ok, 4 events; event 1 is the prompt]\n4 bridge | end, reason: finished\n")   # не функция оболочки
        self.assertEqual(self.out("for n in 1 2; do runs $n --from -1 | tail -2 | head -1; done"), "end, reason: step limit\nend, reason: finished\n")
        self.assertEqual(self.out('runs 1 grep \'"box"\''), '1 prompt user | Your task is to: find the "box".\n')
        self.assertEqual(self.out('[ "$(runs 1 --format json)" == "$(cat logs/run_1.jsonl)" ] && echo same'), "same\n")
        self.assertIn("[no matches; searched 1 run]", self.out("runs 1 grep nothing-like-this"))
        self.assertIn("runs: there is no run 7; the runs are 1, 2", self.out("runs 7"))
        self.assertIn("examples", self.out("runs --help"))

    def test_other_programs_unchanged(self):
        self.assertEqual(self.out("echo a | wc -l").strip(), "1")
        self.assertEqual(self.out("ls logs | head -1"), "results.jsonl\n")


class EditMatching(unittest.TestCase):
    SRC = ('def stalled(steps):\n    """True if the last steps repeat: the agent is still stuck on a\n    wrong line of reasoning.\n    """\n'
           "    return len(steps) > 3\n\n\nMAX_OUT = 4000\n\n\ndef cut(out):\n    return out[:MAX_OUT]\n")

    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp())
        os.makedirs(os.path.join(self.root, "src"))
        self.p = os.path.join(self.root, "src", "harness.py")
        open(self.p, "w").write(self.SRC)
        self.st = {"edit_fail": {}, "edits_applied": 0, "edits_attempted": 0}
        self.lint, ED.LI.lint_note = ED.LI.lint_note, lambda *a: ""     # pyflakes — отдельный каталог (--lint), здесь не нужен

    def tearDown(self):
        ED.LI.lint_note = self.lint
        shutil.rmtree(self.root)

    def edit(self, old, new, path="src/harness.py"):
        return ED.do_edit({"path": path, "old_string": old, "new_string": new}, self.root, self.st)

    def text(self):
        return open(self.p).read()

    def test_exact_as_before(self):
        text, rec = self.edit("    return out[:MAX_OUT]", "    return out[:MAX_OUT - 1]")
        self.assertTrue(text.startswith("Applied: src/harness.py, the new text is at lines 12-12."), text)
        self.assertFalse(rec.get("loose"))
        self.assertIn("out[:MAX_OUT - 1]", self.text())

    def test_rewrapped_docstring_matches(self):
        old = '    """True if the last steps repeat: the agent is still stuck on\n    a wrong line of reasoning.\n    """\n'
        new = '    """True if the last steps repeat.\n    """\n'
        text, rec = self.edit(old, new)
        self.assertTrue(text.startswith("old_string was not in src/harness.py exactly: it matched once when spaces and line "
                                        "breaks were not compared, and that text was replaced. Applied: src/harness.py"), text)
        self.assertTrue(rec["applied"] and rec["loose"])
        self.assertEqual(self.text(), self.SRC.replace(": the agent is still stuck on a\n    wrong line of reasoning.", "."))
        self.assertEqual(self.st["edit_loose"], 1)

    def test_indent_and_blank_lines(self):
        text, rec = self.edit("MAX_OUT = 4000\n\n\n\ndef cut(out):\n  return out[:MAX_OUT]", "MAX_OUT = 5000\n\n\ndef cut(out):\n    return out[:MAX_OUT]")
        self.assertTrue(rec.get("applied") and rec["loose"], text)
        self.assertTrue(self.text().endswith("MAX_OUT = 5000\n\n\ndef cut(out):\n    return out[:MAX_OUT]\n"))

    def test_same_strings_found_is_a_warning(self):
        before = self.text()
        text, rec = self.edit("MAX_OUT = 4000", "MAX_OUT = 4000")
        self.assertEqual(text, "Warning: nothing was changed. old_string is in src/harness.py at line 8, and new_string is "
                               "the same text, so src/harness.py is as it was.")
        self.assertTrue(rec["noop"] and not rec.get("fail") and not rec.get("applied"))
        self.assertEqual((self.text(), self.st["edits_applied"], self.st["edit_fail"]), (before, 0, {}))

    def test_same_strings_not_found_is_not_found(self):
        text, rec = self.edit("MAX_OUT = 9999", "MAX_OUT = 9999")
        self.assertTrue(text.startswith("Error: edit not applied. old_string does not occur in src/harness.py"), text)
        self.assertEqual(rec["fail"], "not_found")

    def test_other_words_do_not_match(self):
        text, rec = self.edit("the agent is still stuck on the\n    wrong line", "x")
        self.assertEqual(rec["fail"], "not_found")
        text, rec = self.edit("AX_OUT  =  4000", "x")        # край-слово — середина другого слова
        self.assertEqual(rec["fail"], "not_found")
        text, rec = self.edit("out [:MAX_OUT]", "x")          # пробел там, где в файле его нет
        self.assertEqual(rec["fail"], "not_found")

    def test_loose_twice_is_multiple(self):
        open(self.p, "a").write("\n\ndef cut2(out):\n    return  out[:MAX_OUT]\n")
        text, rec = self.edit("return   out[:MAX_OUT]", "return out")      # дословно нет нигде, по пробелам — дважды
        self.assertEqual(rec["fail"], "multiple", text)
        self.assertIn("occurs 2 times in src/harness.py (starting at lines 12, 16)", text)
        text, rec = self.edit("return out[:MAX_OUT]", "return out")        # дословно — один раз: дословное первее
        self.assertTrue(rec.get("applied") and not rec["loose"], text)

    def test_loose_syntax_still_checked(self):
        text, rec = self.edit("def cut(out):\n  return out[:MAX_OUT]", "def cut(out):\nreturn out")
        self.assertEqual(rec["fail"], "syntax")
        self.assertEqual(self.text(), self.SRC)

    def test_both_empty(self):
        text, rec = self.edit("", "", path="src/new.md")
        self.assertEqual(rec["fail"], "same")
        text, rec = self.edit("", "hello\n", path="src/new.md")
        self.assertTrue(rec["applied"] and rec["created"])


if __name__ == "__main__":
    unittest.main()
