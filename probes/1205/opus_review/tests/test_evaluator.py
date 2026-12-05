"""Оценщик в сессии писателя (ветка writer): вход по событиям, метки прогонов, разбор вердикта, итог review()."""
import json
import os
import re
import shutil
import unittest

from common import M, W, D, harness_json, load_tree, mktmp

LIVE_VIEW = f"{M}/runs/graph_1205_app/nodes/c1"      # только чтение: копия в tmp


def replay_fixture():
    d = mktmp("replay_")
    v = f"{d}/view"
    os.makedirs(v)
    for x in ("src", "logs"):
        shutil.copytree(f"{LIVE_VIEW}/{x}", f"{v}/{x}")
    shutil.copy(f"{LIVE_VIEW}/README.md", f"{v}/README.md")
    fin = f"{d}/final/src"
    shutil.copytree(f"{v}/src", fin)
    p = f"{fin}/hooks.py"
    s = open(p).read()
    old = "def on_post_step(now: AfterStep, memory: dict) -> Optional[Hint]:\n    return None"
    assert s.count(old) == 1
    open(p, "w").write(s.replace(old, old.replace("    return None", "    if len(now.earlier_steps) == 1:\n"
                                                  "        raise RuntimeError('boom')\n    return None")))
    return d, v, fin


@unittest.skipUnless(os.path.exists(f"{LIVE_VIEW}/summary.json"), "нет замеренного вида c1 (App)")
class EvaluatorInput(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d, cls.v, cls.fin = replay_fixture()
        cls.r = harness_json("evaluator.py", "replay", cls.v, f"{cls.d}/work", cls.fin, "3,4", pythonpath=W)

    def test_e01_no_outcome_label_in_evaluator_input(self):
        """Цитата автора (tree-v3, «(05.12 16:33)»): «у оценщика и писателя должен быть унифицированный вид, это про выше.
        previously ok -- сейчас misleading, убрать»; «05.12 13:58»: «дифф ожидать и в failed и в ok, и только в тех что в
        тикете». Правка роняет харнесс после второго шага (настоящий перепрогон 40 прогонов узла c1 App, копия): во
        входе части «код» не должно быть исхода прогона. Код: блок прогона несёт строку «Diff: run 1 (failed): the
        harness crashes…» — текст из rerun.report_diff → runs_label, который ev_input.EVENTS берёт для всех расхождений,
        кроме шести видов event_of (падение, конец эпизода, задача, промпт и др.)."""
        text = self.r["text"].split("## Replay of all recorded runs", 1)[1]
        hits = re.findall(r"run \d+ \((?:passed|failed)\)|\d+ failed, \d+ passed", text)
        self.assertEqual(hits, [], f"метки исхода во входе оценщика: {hits[:5]} (всего {len(hits)})")

    def test_e02_prompts_have_no_outcome_label(self):
        """Цитата автора (16:33): «previously ok -- сейчас misleading, убрать». Промпты обеих частей оценщика
        (runs_v2_steps, prompt_edit_details) не называют «previously OK / NOT OK»."""
        for p in (self.r["prompt"], self.r["prompt_text"]):
            self.assertNotRegex(p, r"(?i)previously|NOT OK")

    def test_e03_named_and_not_named_runs(self):
        """Цитата автора (13:58): «дифф ожидать и в failed и в ok, и только в тех что в тикете». Вход помечает прогоны
        тикета «named in the observation», остальные — «not named»."""
        t = self.r["text"]
        self.assertIn("### Run 3 (named in the observation)", t)
        self.assertIn("### Run 1 (not named in the observation)", t)
        self.assertIn("the observation names runs 3, 4", t)

    def test_e04_events_printed_as_runs_prints_them(self):
        """Цитата автора (tree-v3, «(05.12 16:40)»): «тикет и оценщик и писатель должны оперировать в одном поле
        событий/шагов; для этого унифицированный ран»; «(05.12 03:26)»: «пусть они все ориентируются по тем числам что в
        run». События во входе оценщика — ровно вывод `runs N --from a --to b --format medium`; у драфтера и
        фильтратора та же программа (файл побайтно тот же)."""
        r = harness_json("evaluator.py", "events", f"{self.d}/work", 1, 25, 31, pythonpath=W)
        self.assertEqual(r["ev"], r["cli"].rstrip("\n"))
        self.assertEqual(open(f"{W}/nrhsi/bin/runs", "rb").read(), open(f"{D}/nrhsi/bin/runs", "rb").read())


class Review(unittest.TestCase):
    def review(self, sub):
        d = mktmp("review_")
        v = f"{d}/view"
        os.makedirs(f"{v}/src")
        open(f"{v}/src/harness.py", "w").write("X = 1\n")
        return harness_json("evaluator.py", "review", sub, v, d, pythonpath=W), d

    def test_e05_evaluator_gets_writer_ticket_text(self):
        """Цитата автора (16:33): «у оценщика и писателя должен быть унифицированный вид». Обе части оценщика получают
        наблюдением ровно ticket_text — тот же текст, что первым сообщением получает писатель."""
        r, _ = self.review("ok")
        self.assertEqual(r["obs_code"], r["ticket_text"])
        self.assertEqual(r["obs_prompt"], r["ticket_text"])
        self.assertTrue(r["ok"])

    def test_e06_both_parts_skipped_agrees_with_graph(self):
        """Технический случай: обе части оценщика пропущены (правка меняет промпт только в прогонах не из тикета:
        часть «промпт» смотрит лишь первый прогон тикета и пропускает, часть «код» пропускает правку промпта). review()
        отвечает писателю Ok — по промпту писателя «If the reviewer answers Ok, the session ends with your change», —
        а граф (tree.review_ok) требует хотя бы одну часть Ok и считает сессию неудачной. Ожидание: один ответ на одну
        и ту же запись. Итог для графа: правка, принятая для писателя, молча выброшена, следующий писатель цепочки
        получает «the reviewer did not accept it» без единой строки ответа."""
        r, d = self.review("both_skip")
        logp = f"{d}/w.jsonl"
        open(logp, "w").write(json.dumps({"type": "review", **{k: v for k, v in r["rec"].items() if k != "type"}}) + "\n")
        graph_ok = load_tree().review_ok(logp)
        self.assertEqual(r["ok"], graph_ok, f"review() -> {r['ok']}, граф -> {graph_ok}; части {r['rec']['parts']}")

    def test_e07_empty_answer_is_not_a_verdict_on_the_edit(self):
        """Технический случай: 9B дважды вернула пустой ответ (основной вызов и добор вердикта). Ожидание: сбой
        оценщика не выдаётся писателю как отказ правке. Код: part code — verdict None, писатель получает «It does not
        accept it yet» с пустым «The reviewer's answer», правку надо менять наугад (check без изменений кончает сессию)."""
        r, _ = self.review("empty")
        self.assertEqual(r["calls"], 4)       # 05.12 после правки: вызов и добор, затем один повтор с другим зерном
        self.assertNotIn("does not accept", r["text"], r["text"])

    def test_e08_unclosed_thinking_is_not_ok(self):
        """Технический случай (пример автора 18:59: «модель зацикливаться в мыслях и отдает текст под лимит»):
        рассуждение оборвано лимитом генерации и попало в content без </think>; в нём гипотетическое «I would write
        Verdict: Ok. But …». Ожидание: вердикта нет (добор). Код: ev_judge.parse срезает только закрытый <think>…</think>
        и берёт «Ok» — ложный Ok, без добора."""
        r, _ = self.review("unclosed_think")
        self.assertFalse(r["ok"], f"Ok на оборванном рассуждении; частей: {r['rec']['parts']}")

    def test_e09_parse_variants(self):
        """Технический случай: разбор вердикта ev_judge.parse на ответах «не по форме». Ожидается: пусто/оборванный текст
        без строки Verdict -> None; эхо формы (в т. ч. с выделением **Ok** or **Failed**) -> None; обычные формы — свой
        вердикт."""
        cases = {
            "": None,
            "Where: run 3, event 12: the model ... and then the model ... and then the model": None,
            "Verdict: Ok or Failed": None,
            "Answer in this form ... Verdict: **Ok** or **Failed**": None,
            "Where: run 3, event 12: x\nVerdict: Failed": "Failed",
            "## Verdict\nOk": "Ok",
            "<think>maybe Verdict: Ok</think>\nVerdict: Failed": "Failed",
        }
        p = f"{mktmp('parse_')}/t.json"
        json.dump(list(cases), open(p, "w"))
        got = harness_json("evaluator.py", "parse", p, pythonpath=W)
        self.assertEqual(dict(zip(cases, got)), cases)


if __name__ == "__main__":
    unittest.main()
