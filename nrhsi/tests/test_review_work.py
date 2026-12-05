"""Рабочая копия оценщика (review.full_and_work): ключ от содержимого вида — перемер узла не берёт старую копию."""
import os, shutil, tempfile, unittest

from nrhsi.editor import cfg as C, review as RV


class WorkCopy(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.view = os.path.join(self.d, "n0")
        os.makedirs(f"{self.view}/src"); os.makedirs(f"{self.view}/logs")
        open(f"{self.view}/src/harness.py", "w").write("x = 1\n")
        open(f"{self.view}/logs/results.jsonl", "w").write('{"run": 1, "ok": false, "reason": "step limit"}\n')
        open(f"{self.view}/logs/run_1.jsonl", "w").write('{"event": "bridge", "call": "end", "reason": "step limit"}\n')
        self.old = (C.HERE, C.FULL_VIEW)
        C.HERE, C.FULL_VIEW = os.path.join(self.d, "home"), self.view

    def tearDown(self):
        C.HERE, C.FULL_VIEW = self.old
        shutil.rmtree(self.d)

    def test_same_view_same_copy(self):
        a, b = RV.full_and_work()[1], RV.full_and_work()[1]
        self.assertEqual(a, b)
        self.assertTrue(os.path.isfile(f"{a}/tests/runs.py"))
        self.assertEqual(len(os.listdir(f"{C.HERE}/chk")), 1)

    def test_remeasured_logs_new_copy(self):
        a = RV.full_and_work()[1]
        open(f"{self.view}/logs/run_1.jsonl", "w").write('{"event": "bridge", "call": "end", "reason": "finished"}\n')
        b = RV.full_and_work()[1]
        self.assertNotEqual(a, b)
        self.assertIn("finished", open(f"{b}/logs/run_1.jsonl").read())
        self.assertIn("step limit", open(f"{a}/logs/run_1.jsonl").read())

    def test_changed_src_new_copy(self):
        a = RV.full_and_work()[1]
        open(f"{self.view}/src/harness.py", "w").write("x = 2\n")
        self.assertNotEqual(a, RV.full_and_work()[1])

    def test_no_runs_fails(self):
        os.remove(f"{self.view}/logs/results.jsonl")
        with self.assertRaises(FileNotFoundError):
            RV.full_and_work()


if __name__ == "__main__":
    unittest.main()
