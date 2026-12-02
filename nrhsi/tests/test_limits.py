"""LIM (01.12): лимит bash ревьювера считает только исполненные команды; final — bash 40 (03.12; было 60), без числа
в промпте, порог контекста 90k.

  python3 -m unittest discover -s nrhsi/tests -t .
"""
import types
import unittest

from nrhsi import researcher as F
from nrhsi.researcher import cfg as C
from nrhsi.researcher import tools as TO
from nrhsi.researcher import nudge as NG
from nrhsi.researcher import sandbox as S


def fake_run():
    st = {k: 0 for k in ("bash_calls", "bash", "denied", "truncated", "repeats", "bash_over_limit", "bad_call",
                         "repeat_run_max", "tool_calls")}
    return types.SimpleNamespace(st=st, final_left=0, seen_cmds={}, cleared=set(), messages=[], root="/nonexistent",
                                 prof=None, repeat_run=0, loop_hit=False, drafts={}, reports=[], since_report=0,
                                 nudge_prev=False)


class Limits(unittest.TestCase):

    def setUp(self):
        F.apply_policy("final")
        self.saved = S.bash_output, TO.note_reads, TO.note_seen
        S.bash_output = lambda cmd, root, prof: self.fake_output(cmd)
        TO.note_reads = TO.note_seen = lambda *a, **k: None

    def tearDown(self):
        S.bash_output, TO.note_reads, TO.note_seen = self.saved

    @staticmethod
    def fake_output(cmd):
        """Как bash_output, но вместо запуска — только разбор (отказ) или «вывод»."""
        info = {}
        try:
            c, _ = F.lift_heredocs(cmd)
            err = F.check_command(c, [], [], [])
        except F._Deny as e:
            err = str(e)
        if err:
            info.update(not_run=True, capped=False, timed_out=False)
            return False, f"Error: {err}", f"Error: {err}", info, False
        info.update(capped=False, timed_out=False)
        return True, "out", "out", info, False

    def bash(self, run, cmd):
        run.st["tool_calls"] += 1
        return TO._bash(run, {"command": cmd}, {})[0]

    def test_policy(self):
        self.assertEqual((C.BASH_LIMIT, C.BASH_WARN_LEFT, C.HARD_AT, C.BOUNCE_CHARGE), (40, 3, 90000, "none"))

    def test_only_executed_commands_count(self):
        run = fake_run()
        self.bash(run, "ls")
        self.assertEqual(run.st["bash_calls"], 1)
        self.bash(run, "perl -e 1")                       # отказ разбора
        self.bash(run, "echo `whoami`")
        self.bash(run, "cat <<EOF\n$x\nEOF")              # отказ при выносе heredoc
        self.assertEqual(run.st["bash_calls"], 1)
        self.bash(run, "ls")                              # повтор: не исполняется
        self.assertEqual(run.st["bash_calls"], 1)
        self.assertEqual(run.st["repeats"], 1)
        TO._bash(run, {"command": " "}, {})               # пустая команда
        TO._bash(run, {}, {})
        self.assertEqual(run.st["bash_calls"], 1)
        self.bash(run, "ls -la")
        self.assertEqual(run.st["bash_calls"], 2)

    def test_limit_reached_by_executed_only(self):
        run = fake_run()
        for i in range(39):
            self.bash(run, f"echo {i}")
            self.bash(run, "perl -e 1")
        self.assertEqual(run.st["bash_calls"], 39)
        self.assertEqual(self.bash(run, "echo last"), "out")
        self.assertTrue(self.bash(run, "echo more").startswith("Error: all 40 bash calls are used"))
        self.assertEqual(run.st["bash_over_limit"], 1)

    def test_no_limit_in_prompt(self):
        """03.12 (автор): число лимита bash и бюджета вызовов в промпте не печатается — якорь."""
        self.assertNotIn("bash can be called", F.SYSTEM)
        self.assertNotIn(str(C.STEP_BUDGET), F.SYSTEM)
        self.assertNotIn(f" {C.BASH_LIMIT} ", F.SYSTEM)

    def test_bounce_free(self):
        run = fake_run()
        run.since_report = C.BOUNCE_AFTER
        for _ in range(3):
            msg = NG.gate(run, "bash", {})
            self.assertIn("This call does not count toward the bash calls.", msg)
        self.assertEqual(run.st["bash_calls"], 0)

    def test_bounce_charge_modes_kept(self):
        run = fake_run()
        run.since_report = C.BOUNCE_AFTER
        C.BOUNCE_CHARGE = "repeat"
        NG.gate(run, "bash", {})
        NG.gate(run, "bash", {})
        self.assertEqual(run.st["bash_calls"], 1)
        C.BOUNCE_CHARGE = "all"
        NG.gate(run, "bash", {})
        self.assertEqual(run.st["bash_calls"], 2)


if __name__ == "__main__":
    unittest.main()
