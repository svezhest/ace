"""Тикет фильтратора -> текст наблюдения (inputs.ticket_text): один текст писателю и оценщику; исход прогона не называется."""
import unittest

from nrhsi.editor import cfg as C, inputs as IN

T = {"description": "The model uses a variable it never defined.",
     "runs": [{"run": 8, "steps": [43, 45], "explanation": "NameError at 45."},
              {"run": 4, "steps": [40], "explanation": "NameError at 42."}]}


class TicketText(unittest.TestCase):
    def test_text(self):
        t = IN.ticket_text(T)
        self.assertTrue(t.startswith("## Observation\nThe model uses a variable it never defined.\n\nWhere it shows:\n"
                                     "- run 8, events 43, 45: NameError at 45.\n- run 4, events 40: NameError at 42.\n\n"))
        self.assertTrue(t.endswith("The change is expected to make a difference in runs 4 and 8, and only in them: "
                                   "every other run should go exactly as in the log."))
        for w in ("passed", "failed", "OK"):
            self.assertNotIn(w, t.split("Where it shows:")[0] + t.split("\n\n")[-1])

    def test_one_run(self):
        t = IN.ticket_text({"description": "d", "runs": [T["runs"][0]]})
        self.assertIn("a difference in run 8, and only in it:", t)

    def test_writer_gets_the_same_text(self):
        old, C.TICKET = C.TICKET, T
        try:
            self.assertEqual(IN.first_user(), IN.ticket_text(T) + IN.TASK)
        finally:
            C.TICKET = old


if __name__ == "__main__":
    unittest.main()
