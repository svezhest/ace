"""Обёртки ролей графа: писатель (probes/1205/graph_writer.py) и слияние (probes/1205/graph_merge.py), без модели —
системный промпт, первое сообщение, лимит bash, рабочая копия git."""
import json
import os
import re
import shutil
import sys
import unittest

from common import M, W, git, harness_json, mktmp

sys.path.insert(0, M)
from nrhsi import plain   # noqa: E402  (README вида узла — тот же, что пишет граф)

TICKET = {"description": "The model answers with a sentence where a value is expected.",
          "runs": [{"run": 3, "steps": [12, 14], "explanation": "answers 'The total is 5'"},
                   {"run": 7, "steps": [20], "explanation": "answers 'It is done'"}]}


def commit_file(repo, branch, base, rel, text, msg):
    git(repo, "checkout", "-q", "-B", branch, base)
    p = os.path.join(repo, "src", rel)
    open(p, "w").write(text)
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", msg)
    return git(repo, "rev-parse", "HEAD").strip()


def build_fixture():
    """Репозиторий графа: develop (исходник + коммит очистки), ветки тикетов 01 (от develop), 02 (от develop),
    03 (от 01, пустая — на неё идёт писатель), 04, 05 (от 02), 06 (от develop)."""
    d = mktmp("roles_")
    repo = f"{d}/repo"
    os.makedirs(f"{repo}/src")
    open(f"{repo}/src/harness.py", "w").write("def run():\n    return 1\n")
    open(f"{repo}/src/bridge.py", "w").write("X = 1\n")
    git(repo, "init", "-q", "-b", "develop")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "The harness as it was")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m",
        "Comments and docstrings removed; the behaviour is the same")
    dev = git(repo, "rev-parse", "develop").strip()
    t1 = commit_file(repo, "feature/ticket-01", dev, "a.py", "A = 1\n", "Observation of ticket 01")
    t2 = commit_file(repo, "feature/ticket-02", dev, "b.py", "B = 1\n", "Observation of ticket 02")
    git(repo, "branch", "-f", "feature/ticket-03", t1)
    commit_file(repo, "feature/ticket-04", t2, "c.py", "C = 1\n", "Observation of ticket 04")
    commit_file(repo, "feature/ticket-05", t2, "e.py", "E = 1\n", "Observation of ticket 05")
    commit_file(repo, "feature/ticket-06", dev, "f.py", "F = 1\n", "Observation of ticket 06")
    git(repo, "checkout", "-q", "develop")
    view = f"{d}/view"
    os.makedirs(f"{view}/logs")
    git(repo, "--work-tree", view, "checkout", "feature/ticket-03", "--", "src")
    git(repo, "checkout", "-q", "-f", "develop")
    open(f"{view}/README.md", "w").write(plain.README["app"])
    open(f"{view}/logs/results.jsonl", "w").write('{"run": 3, "ok": false, "reason": "x"}\n{"run": 7, "ok": true, "reason": "x"}\n')
    for r in (3, 7):
        open(f"{view}/logs/run_{r}.jsonl", "w").write('{"event": "prompt", "message": {"role": "user", "content": "task"}}\n')
    tf = f"{d}/ticket.json"
    json.dump(TICKET, open(tf, "w"))
    return d, repo, view, tf


class Writer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d, cls.repo, cls.view, cls.tf = build_fixture()
        cls.r = harness_json("role_session.py", "writer", "-", cls.repo, "feature/ticket-03", "-", cls.view,
                             f"{cls.d}/home_w", "graph_t_t03_w1", cls.tf, pythonpath=W)

    def test_w01_limit_80_not_printed(self):
        """Цитата автора (tree-v3, «Решения автора 04.12», п. 5): «80 и предупреждение за 3 шага»; «Предложение автора
        04.12 (вечер)»: «пусть у слияния такой же, наобум ставлю. число в промпте не пишем». Писатель: лимит 80, числа
        80 нет ни в системном промпте, ни в первом сообщении, ни в сообщении о конце лимита."""
        self.assertEqual(self.r["bash_limit"], 80)
        for t in [self.r["system"], self.r["first"]] + self.r["final_notes"]:
            self.assertNotRegex(t, r"\b80\b")

    def test_w02_warning_three_before_end(self):
        """Цитата автора (04.12, п. 5): «80 и предупреждение за 3 шага». Предупреждение — один раз, после 77-го вызова;
        ровно три вызова после него исполняются, 81-й — нет."""
        self.assertEqual(self.r["warn_at"], [77])
        self.assertEqual(self.r["unavailable_at"], [81])      # после 80-го — финальные ходы (after_turn), bash снят
        self.assertTrue(self.r["final_notes"])
        self.assertIn("bash is no longer available", self.r["final_notes"][0])

    def test_w03_writer_starts_on_ticket_branch_with_ancestors_only(self):
        """Цитата автора (tree-v3, «(05.12 16:50)», п. 2): «каждый писатель уже начинает с ветки, которая пустая но по
        названию совпадает с тикетом, ветка идет … от предыдущей feature/ticket-xx»; 16:40: «git thought the full graph».
        Копия писателя: HEAD — feature/ticket-03, история — коммиты предков (01, очистка, исходник), чужих веток нет,
        рабочее дерево совпадает с вершиной."""
        r = self.r
        self.assertEqual(r["head"], "feature/ticket-03")
        self.assertEqual(r["branches"], ["refs/heads/feature/ticket-03"])
        self.assertEqual(r["log"], ["Observation of ticket 01", "Comments and docstrings removed; the behaviour is the same",
                                    "The harness as it was"])
        self.assertEqual(r["status"], "")

    def test_w04_writer_and_evaluator_see_one_ticket_text(self):
        """Цитата автора (tree-v3, «(05.12 16:33)»): «у оценщика и писателя должен быть унифицированный вид … previously
        ok -- сейчас misleading, убрать». Первое сообщение писателя начинается ровно с текста тикета (того же, что
        review.py отдаёт оценщику — IN.ticket_text) и не называет исход прогонов."""
        self.assertTrue(self.r["first"].startswith(self.r["ticket_text"]))
        self.assertNotRegex(self.r["ticket_text"], r"(?i)previously|NOT OK|passed|failed|succeeded")

    def test_w05_ticket_text_expects_diff_only_in_ticket_runs(self):
        """Цитата автора (tree-v3, «05.12 13:58»): «дифф ожидать и в failed и в ok, и только в тех что в тикете»; «(05.12
        16:40)»: «тикет и оценщик и писатель должны оперировать в одном поле событий/шагов». Текст тикета называет
        прогоны 3 и 7 с их событиями и ожидание «только в них»."""
        t = self.r["ticket_text"]
        self.assertIn("run 3, events 12, 14", t)
        self.assertIn("run 7, events 20", t)
        self.assertRegex(t, r"difference in runs 3 and 7, and only in them")


class Merge(unittest.TestCase):
    VIS = ["feature/ticket-01", "feature/ticket-04", "feature/ticket-05", "feature/ticket-06"]

    @classmethod
    def setUpClass(cls):
        cls.d, cls.repo, cls.view, cls.tf = build_fixture()
        git(cls.repo, "-c", "user.name=t", "-c", "user.email=t@t", "merge", "-q", "--ff-only", "feature/ticket-01")
        cls.r = harness_json("role_session.py", "merge", "-", cls.repo, "feature/ticket-04", ",".join(cls.VIS), cls.view,
                             f"{cls.d}/home_m", "graph_t_m1_1", "-", pythonpath=W)

    def test_m01_merge_sees_only_its_four_branches(self):
        """Цитата автора (tree-v3, «(05.12 16:50)», п. 3): «слияние видет 4 ветки своих и предки их»; п. 2: «при
        слиянии сливаем 4 ветки итоговые, остальные выбрасываем». Клон слияния: develop и четыре ветки слияния, без
        feature/ticket-02/03 (ticket-02 остаётся видна только как предок 04 и 05)."""
        want = sorted(["refs/heads/develop"] + [f"refs/heads/{b}" for b in self.VIS])
        self.assertEqual(self.r["branches"], want)

    def test_m02_no_runs_no_logs(self):
        """Цитата автора (tree-v3, «Предложение автора 04.12 (вечер)»): «слияние через гит, runs должно быть
        недоступно». runs нет в списке программ, промпт её не называет, логов в копии нет."""
        self.assertNotIn("runs", self.r["allowed"])
        progs = re.search(r"Programs: ([^\n]*?)\. git", self.r["system"]).group(1).split(", ")
        self.assertNotIn("runs", progs)
        self.assertNotRegex(self.r["system"] + self.r["first"], r"`runs`|runs prints|runs --")
        self.assertNotIn("logs", self.r["root_listing"])

    def test_m03_limit_80_warning_3_not_printed(self):
        """Цитата автора (04.12 вечер): «пусть у слияния такой же, наобум ставлю. число в промпте не пишем»."""
        self.assertEqual(self.r["bash_limit"], 80)
        self.assertEqual(self.r["warn_at"], [77])
        for t in [self.r["system"], self.r["first"]] + self.r["final_notes"]:
            self.assertNotRegex(t, r"\b80\b")


if __name__ == "__main__":
    unittest.main()
