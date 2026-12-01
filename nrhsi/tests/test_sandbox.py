"""Запуск в песочнице (sandbox-exec, настоящий bash) того, что разбор 01.12 (BR9) стал пропускать: работает ли оно
так, как модель ждёт, и не открыло ли записи вне scratch/. macOS; python3 песочницы — cfg.PY_LINK.

  python3 -m unittest discover -s nrhsi/tests -t .
"""
import os
import shutil
import tempfile
import unittest

from nrhsi import researcher as F
from nrhsi.researcher import cfg as C
from nrhsi.researcher import sandbox as S


@unittest.skipUnless(shutil.which("sandbox-exec") and os.path.exists(C.PY_LINK), "нужны sandbox-exec и cfg.PY_LINK")
class Sandbox(unittest.TestCase):

    def setUp(self):
        F.apply_policy("final")
        self.home = os.path.realpath(tempfile.mkdtemp())
        self.root = os.path.join(self.home, "view")
        for d in ("src", "logs", "scratch"):
            os.makedirs(os.path.join(self.root, d))
        with open(os.path.join(self.root, "logs", "results.jsonl"), "w") as f:
            f.write('{"run": 1, "ok": false}\n{"run": 2, "ok": true}\n')
        self.here, C.HERE = C.HERE, self.home
        self.timeout = C.CMD_TIMEOUT
        self.prof = S.sandbox_profile(self.root)

    def tearDown(self):
        C.HERE, C.CMD_TIMEOUT = self.here, self.timeout
        shutil.rmtree(self.home)

    def run_ok(self, cmd):
        ok, text = S.run_bash(cmd, self.root, self.prof)
        self.assertTrue(ok, f"{cmd!r} -> {text!r}")
        return text

    def scratch(self, name):
        p = os.path.join(self.root, "scratch", name)
        if not os.path.exists(p):
            return None
        with open(p) as f:
            return f.read()

    def test_scratch_absolute_write(self):
        self.run_ok("echo hi > /scratch/a.txt")
        self.assertEqual(self.scratch("a.txt"), "hi\n")
        self.run_ok("cd logs; echo there >> /scratch/a.txt")
        self.assertEqual(self.scratch("a.txt"), "hi\nthere\n")
        self.run_ok('echo q > "/scratch/q.txt"')
        self.assertEqual(self.scratch("q.txt"), "q\n")
        self.assertEqual(self.run_ok("cat /scratch/a.txt").strip(), "hi\nthere")

    def test_scratch_absolute_heredoc_then_python(self):
        out = self.run_ok("cat > /scratch/d.py <<'PY'\nprint(41 + 1)\nPY\npython3 /scratch/d.py")
        self.assertEqual(out.strip(), "42")

    def test_scratch_absolute_with_pipe_amp(self):
        self.run_ok("ls nothing |& head -1 > /scratch/e.txt")
        self.assertIn("nothing", self.scratch("e.txt"))

    def test_no_write_outside_scratch(self):
        ok, text = S.run_bash("python3 -c \"open('/tmp/nrhsi_x', 'w')\"", self.root, self.prof)
        self.assertFalse(os.path.exists("/tmp/nrhsi_x"))
        ok, text = S.run_bash("python3 -c \"open('src/x.py', 'w')\"", self.root, self.prof)
        self.assertFalse(os.path.exists(os.path.join(self.root, "src", "x.py")))
        ok, text = S.run_bash("echo > /scratch/../src/y.py", self.root, self.prof)
        self.assertFalse(ok)
        self.assertFalse(os.path.exists(os.path.join(self.root, "src", "y.py")))

    def test_case(self):
        out = self.run_ok('for x in abc xyz; do case "$x" in a*) echo A;; *) echo "other $x";; esac; done')
        self.assertEqual(out.strip().splitlines(), ["A", "other xyz"])
        # bash 3.2 не разбирает case с шаблоном без «(» внутри $(...) — ошибку модели скажет сам bash; с «(» — работает
        out = self.run_ok("v=$(case 2 in (1) echo one;; (2) echo two;; esac); echo $v")
        self.assertEqual(out.strip(), "two")
        out = self.run_ok("v=$(case 2 in 1) echo one;; 2) echo two;; esac); echo $v")
        self.assertIn("syntax error", out)

    def test_function(self):
        out = self.run_ok('show() { echo "[$1]"; }; for n in 1 2; do show $n; done')
        self.assertEqual(out.strip().splitlines(), ["[1]", "[2]"])
        out = self.run_ok("ok() { jq -r .ok \"$1\"; }; ok logs/results.jsonl")
        self.assertEqual(out.strip().splitlines(), ["false", "true"])

    def test_procsub_input(self):
        out = self.run_ok("while read l; do echo \"<$l>\"; done < <(jq -c .run logs/results.jsonl)")
        self.assertEqual(out.strip().splitlines(), ["<1>", "<2>"])

    def test_backtick_refusal_text(self):
        ok, text = S.run_bash("python3 -c \"import re; print(re.findall(r'```python\\n(.*?)```', 'x'))\"",
                              self.root, self.prof)
        self.assertFalse(ok)
        self.assertTrue(text.startswith("Error: bash runs the text between backticks as a command"), text)

    def test_quoted_heredoc_with_backticks_runs(self):
        out = self.run_ok("python3 - <<'EOF'\nimport re\nprint(re.findall(r'```python\\n(.*?)```', '```python\\nx=1```'))\nEOF")
        self.assertEqual(out.strip(), "['x=1']")

    def test_timeout_text(self):
        C.CMD_TIMEOUT = 2
        ok, text = S.run_bash("python3 -c 'while True: pass'", self.root, self.prof)
        self.assertFalse(ok)
        self.assertEqual(text, "Error: the command did not end within 2s and was stopped (a search over many files, "
                               "or a program that does not end). There is no timeout program here: every command is "
                               "stopped after 2s.")


if __name__ == "__main__":
    unittest.main()
