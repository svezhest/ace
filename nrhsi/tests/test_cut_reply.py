"""06.12 (автор, на отбивку «bash needs a 'command' string» после обрыва ответа по длине: «Сказать про обрезку? --- даа
конечно»; «which runs -- пусть будет ответ как и прочего в нашем баше»).

  python3 -m unittest nrhsi.tests.test_cut_reply
"""
import os
import shutil
import tempfile
import unittest

from nrhsi import researcher as F
from nrhsi.researcher import cfg as C
from nrhsi.researcher import sandbox as S
from nrhsi.tests.test_runs_edit import make_logs


class CutReply(unittest.TestCase):
    def calls(self, n):
        return {"role": "assistant", "content": "", "tool_calls": [
            {"id": str(j), "type": "function", "function": {"name": "bash", "arguments": '{"command": "echo %d"}' % j}} for j in range(n)]}

    def test_writer_does_not_run_the_last_call_of_a_cut_reply(self):
        from nrhsi.editor import turn as T, tools as TO
        ran, do = [], TO.do_call
        TO.do_call = lambda run, name, raw, res: (ran.append(raw) or "out", False)

        class Run:
            st = {"tool_calls": 0, "bad_call": 0}
            messages, final_left, pending = [], 0, 0
        try:
            rec = {"finish_reason": "length", "results": []}
            T.run_calls(Run, self.calls(2), rec)
            self.assertEqual(ran, ['{"command": "echo 0"}'])
            self.assertEqual([m["content"] for m in Run.messages], ["out", F.CUT_CALL])
            self.assertEqual(rec["results"][1]["format_fail"], "cut")
            ran.clear(); Run.messages.clear()
            T.run_calls(Run, self.calls(2), {"finish_reason": "stop", "results": []})
            self.assertEqual(len(ran), 2)
        finally:
            TO.do_call = do

    def test_texts_say_the_reply_was_cut(self):
        self.assertIn("cut off at the output length limit", F.CUT_CALL)
        self.assertIn("was not run", F.CUT_CALL)
        self.assertIn("cut off at the output length limit", F.CUT_REPLY)
        self.assertNotRegex(F.CUT_CALL + F.CUT_REPLY, r"\d")           # число лимита не печатается


@unittest.skipUnless(shutil.which("sandbox-exec") and os.path.exists(C.PY_LINK), "нужны sandbox-exec и cfg.PY_LINK")
class Which(unittest.TestCase):
    def test_runs_is_where_the_other_programs_are(self):
        from nrhsi.editor import cfg as EC  # noqa: F401
        F.apply_policy("final", {"RUNS_TOOL": True, "SCRATCH": False})
        home = os.path.realpath(tempfile.mkdtemp())
        root = os.path.join(home, "view")
        os.makedirs(os.path.join(root, "src"))
        make_logs(os.path.join(root, "logs"))
        here, C.HERE = C.HERE, home
        try:
            ok, shown, *_ = F.bash_output("which grep runs python3", root, S.sandbox_profile(root))
            self.assertEqual((ok, shown), (True, "/usr/bin/grep\n/usr/bin/runs\n/usr/bin/python3\n"))
        finally:
            C.HERE = here
            shutil.rmtree(home)
