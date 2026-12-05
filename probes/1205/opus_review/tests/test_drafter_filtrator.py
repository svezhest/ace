"""Драфтер и фильтратор графа без стенда: промпты против слов автора 04–05.12, форма тикета, сессии «не по форме»."""
import json
import os
import shutil
import unittest

from common import D, M, harness_json, mktmp

LIVE_VIEW = f"{M}/runs/graph_1205_app/nodes/c1"


def short_failed_run():
    rows = [json.loads(l) for l in open(f"{LIVE_VIEW}/logs/results.jsonl")]
    failed = [r["run"] for r in rows if not r["ok"]]
    return min(failed, key=lambda r: sum(1 for _ in open(f"{LIVE_VIEW}/logs/run_{r}.jsonl")))


def drafter_view(reasoning=False):
    d = mktmp("drafter_")
    v = f"{d}/view"
    os.makedirs(f"{v}/logs")
    r = short_failed_run()
    rows = [json.loads(l) for l in open(f"{LIVE_VIEW}/logs/results.jsonl")]
    open(f"{v}/logs/results.jsonl", "w").write("".join(json.dumps(x) + "\n" for x in rows if x["run"] == r))
    with open(f"{v}/logs/run_{r}.jsonl", "w") as f:
        for l in open(f"{LIVE_VIEW}/logs/run_{r}.jsonl"):
            o = json.loads(l)
            if reasoning and o.get("event") == "model" and isinstance(o.get("message"), dict):
                o["message"]["reasoning"] = "I should look at the API docs first."
                l = json.dumps(o, ensure_ascii=False) + "\n"
            f.write(l)
    shutil.copy(f"{LIVE_VIEW}/README.md", f"{v}/README.md")
    return d, v, r


@unittest.skipUnless(os.path.exists(f"{LIVE_VIEW}/summary.json"), "нет замеренного вида c1 (App)")
class Drafter(unittest.TestCase):
    def run_mode(self, mode):
        d, v, r = drafter_view()
        return harness_json("drafter_filtrator.py", "drafter", mode, v, r, f"{d}/home", pythonpath=D), r

    def test_d01_empty_replies_end_session_with_file(self):
        """Технический случай (пример автора 18:59: «пустой ответ модели?»): 9B отвечает пустым текстом без вызова.
        Ожидание: сессия кончается (три подряд), файл находок и запись end есть — граф видит конец сессии."""
        out, _ = self.run_mode("empty")
        self.assertIsNone(out["error"])
        self.assertIsNotNone(out["findings_file"])
        self.assertEqual(out["findings_file"]["findings"], [])
        self.assertIn("without a tool call", out["findings_file"]["reason"])
        self.assertEqual(out["log_types"][-1], "end")

    def test_d02_reasoning_loop_cut_by_length(self):
        """Технический случай (пример автора 18:59: «модель зацикливаться в мыслях и отдает текст под лимит»): ответ
        оборван лимитом генерации, вызова нет. Ожидание: как ответ без вызова — напоминание, после трёх — конец с файлом."""
        out, _ = self.run_mode("loop_cut")
        self.assertIsNone(out["error"])
        self.assertEqual(out["findings_file"]["findings"], [])
        self.assertEqual(out["log_types"][-1], "end")

    def test_d03_truncated_json_arguments(self):
        """Технический случай: аргументы submit оборваны по лимиту (битый JSON). Ожидание: находка не записана, модели —
        ошибка разбора, сессия идёт дальше; следующая правильная находка записывается."""
        out, _ = self.run_mode("trunc")
        self.assertIsNone(out["error"])
        self.assertEqual([f["event"] for f in out["findings_file"]["findings"]], [3])
        self.assertTrue(any(s and s.startswith("Error: could not parse the arguments as JSON") for s in out["shown"]))

    def test_d04_model_call_error_is_marked(self):
        """Технический случай: стенд не отвечает. drafter_multi2 кончает сессию с reason «forced: model call failed…» и
        пишет файл находок с пустым списком. Здесь проверяется только сама роль (верная запись причины); что граф
        принимает такой файл как «0 находок» и не перезапускает драфтер — test_graph_technical.test_x03."""
        out, _ = self.run_mode("error")
        self.assertTrue(out["findings_file"]["reason"].startswith("forced: model call failed"))

    def test_d05_drafter_reads_log_with_model_reasoning(self):
        """Технический случай: в логе прогона ответ модели несёт поле reasoning (рассуждение исполнителя). Программа runs
        печатает его отдельным событием think с тем же номером, а drafter_multi2.run_facts требует, чтобы строк вывода
        oneline было ровно столько, сколько строк в логе (assert k == len(kinds)), и роль падает до первого вызова модели.
        Итог для графа: «ОШИБКА драфтер … нет файла находок», прогон потерян. Сейчас в логах c1 App рассуждений нет
        (0 ответов с reasoning) — случай латентный: включится, если раннер начнёт писать рассуждение исполнителя."""
        d, v, r = drafter_view(reasoning=True)
        out = harness_json("drafter_filtrator.py", "drafter_dry", v, r, f"{d}/home", pythonpath=D)
        self.assertIsNone(out["error"], out["error"])

    def test_d06_drafter_prompt_no_code_one_run(self):
        """Цитата автора (tree-v3, «Предложение автора 04.12 (вечер)»): «каждый такой драфтер это смесь "решающего" и
        обычного нашего драфтера. ему даже не надо указывать номер задачи, у него ровно одна. пусть ищет несколько
        ошибок … сабмит — описание поломки, шаг лога. код не нужен»; «04.12, поздний вечер»: «У драфтера инструментов
        нет… Инструменты будут у фильтра». Только submit/finish, без кода, несколько находок, один прогон."""
        src = open(f"{M}/probes/1204/drafter_multi2.py").read()
        self.assertIn('"name": "submit"', src)
        self.assertIn('"name": "finish"', src)
        self.assertNotIn('"name": "bash"', src)
        self.assertIn("You have the log only, not the code of the harness", src)
        self.assertIn("record each failure you find", src)


class Filtrator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = mktmp("filt_")
        v = f"{d}/view"
        os.makedirs(f"{v}/logs")
        os.makedirs(f"{v}/src")
        open(f"{v}/src/harness.py", "w").write("X = 1\n")
        open(f"{v}/logs/results.jsonl", "w").write('{"run": 1, "ok": false, "reason": "x"}\n{"run": 2, "ok": true, "reason": "success"}\n')
        for r in (1, 2):
            open(f"{v}/logs/run_{r}.jsonl", "w").write(
                '{"event": "prompt", "message": {"role": "user", "content": "task"}}\n'
                '{"event": "model", "message": {"role": "assistant", "content": "x"}}\n'
                '{"event": "env", "message": {"role": "user", "content": "y"}}\n')
        fp = f"{d}/f.json"
        json.dump({"run": 1, "findings": [{"event": 2, "description": "The model says x."}]}, open(fp, "w"))
        cls.r = harness_json("drafter_filtrator.py", "filtrator", v, fp, f"{d}/home", pythonpath=D)

    def test_f01_reject_available(self):
        """Цитата автора (tree-v3, «04.12, поздний вечер»): «пусть фильтр будет иметь возможность просто отказать,
        типа, ложный»; «(05.12 16:16)»: «задача фильтратора найти ровно один сигнал по группе и зарефайнить его, либо
        отказ». Инструменты: bash, report, reject, finish."""
        self.assertEqual(self.r["tools"], ["bash", "report", "reject", "finish"])

    def test_f02_no_reject_rule_for_passed_runs(self):
        """Цитата автора (tree-v3, «05.12 13:50»): «конечно же удали этот неадекват по отказу если ошибка есть в
        удачных»; «13:55»: «какие еще удачные в report?». В промпте нет отказа «as often in passed runs» и требования
        перечислять удачные прогоны в report."""
        s = self.r["system"]
        for bad in ("as often", "does no harm", "list them too", "what went differently", "passed runs as often"):
            self.assertNotIn(bad, s)

    def test_f03_author_words_1627_1633_1638_1654(self):
        """Цитаты автора (tree-v3, 05.12 16:27, 16:27–16:33, 16:38, 16:54): «you should inspect the runs rather than believing
        it blindly», «if fixing the issue surely makes the succeded run fail, you should reject such issue», «can succed
        despite... that means that issue still needs to be fixed», «полнота и точность критична… внести прогон, где
        проблемы нет, в тикет, строго недопустимо; пропустить ран также крайне нежелательно», «видна в одном прогоне --
        тикет на один прогон». Все пять мыслей — в промпте."""
        s = self.r["system"]
        self.assertIn("inspect the runs rather than believing it blindly", s)
        self.assertIn("if fixing the problem would surely make a run that succeeded fail, reject the note", s)
        self.assertIn("A run can succeed despite the problem; that means the problem still needs to be fixed.", s)
        self.assertIn("The list of runs must be complete and exact; this is critical.", s)
        self.assertIn("a run where the problem is absent must not be in the ticket", s)
        self.assertIn("A problem that shows in one run only is still a ticket", s)
        self.assertIn("judge by meaning and logic", s)

    def test_f04_ticket_form(self):
        """Цитата автора (tree-v3, «Предложение автора 04.12»): «точное описание поломки, [{run:N1, steps:[...]
        explanation:str}, ...]»; «04.12, поздний вечер»: «мы дадим ему отбивку»; «(05.12 03:26)»: «пусть они все
        ориентируются по тем числам что в run»; «(16:54)»: «тикет на один прогон». Тикет на один прогон (и на удачный
        прогон) проходит; номера вне событий прогона, повтор прогона, строки вместо чисел, пустой список — отбивка."""
        c = self.r["checks"]
        self.assertEqual(c["one_run"], [])
        self.assertEqual(c["passed_run"], [])
        for k in ("out_of_range", "dup_run", "str_steps", "no_runs"):
            self.assertTrue(c[k], k)

    def test_f05_no_code_in_filtrator_view(self):
        """Цитата автора (tree-v3, «Предложение автора 04.12 (вечер)»): «Фильтраторы: на вход одна находка от драфтера
        …, снова без кода, ищет подходящие раны». Вид фильтратора — README и logs, без src/; первое сообщение — одна
        находка."""
        self.assertNotIn("src", self.r["view_listing"])
        self.assertIn("logs", self.r["view_listing"])
        self.assertIn("at event 2", self.r["first"])
        self.assertIn("The model says x.", self.r["first"])


if __name__ == "__main__":
    unittest.main()
