"""Граф v3 (nrhsi/tree.py) на заглушках ролей: утверждения спецификации tree-v3.md со словами автора."""
import re
import unittest
from collections import Counter

from common import Graph, git

ALL_OK = dict(findings=lambda nid, run: [{"event": 5, "description": "a"}, {"event": 9, "description": "b"}])


def kids_of(t, nid):
    return [c for c, v in t["nodes"].items() if v.get("parent") == nid]


class TwoOk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = Graph(**ALL_OK)
        cls.log, cls.err = cls.g.run(cycles=1)

    def test_s01_two_ok_ends_expansion(self):
        """Цитата автора (tree-v3, «Автор 05.12, вечер (05.12 17:07)» и «(05.12 17:08) — «до 2 Ok» решено»):
        «запускаем тикеты пока по очереди писателям пока не наберем 2 ок. дальше замеряем 2 полученных узла»;
        «2 да, я так и думал». Узел с шестью находками, всё Ok: ровно два ребёнка, фильтратор позван два раза."""
        self.assertIsNone(self.err)
        t = self.g.tree()
        self.assertEqual(len(kids_of(t, "c1")), 2)
        self.assertEqual(len(self.g.of("filtrator", "c1")), 2)
        self.assertEqual(len(self.g.of("writer", "c1")), 2)

    def test_s02_level_of_four_not_measured(self):
        """Цитата автора (tree-v3, «Круг», п. 3, разбор 02.12): «Узлы уровня, где их стало ≥ 4, не меряются («мы их все
        равно сливаем»)»; п. 5: «Слитый узел меряется — «чтобы было от чего править»». Меряются c1, два ребёнка и
        слитый c2 — и только они."""
        measured = [c[1] for c in self.g.of("measure")]
        self.assertEqual(measured, ["c1", "n01", "n02", "c2"])

    def test_s03_merge_always_with_session_three_merges(self):
        """Цитата автора (tree-v3, «Автор 05.12, вечер (05.12 16:50)», п. 4): «слияние всегда с сессией 9б, не только
        при конфликте»; «Круг», п. 5: «4 узла сливаются за 3 слияния». Ветки без конфликтов — всё равно три сессии."""
        merges = self.g.of("merge")
        self.assertEqual(len(merges), 3)
        self.assertEqual(len({m[2] for m in merges}), 3)

    def test_s04_merge_into_develop_contains_four_branches(self):
        """Цитата автора (16:50, п. 2): «мерж в develop … при слиянии сливаем 4 ветки итоговые, остальные выбрасываем».
        develop после круга содержит вершины четырёх выбранных веток; выброшенных веток нет."""
        t = self.g.tree()
        picked = t["merges"]["1"]["picked"]
        self.assertEqual(len(picked), 4)
        for c in picked:
            b = t["nodes"][c]["branch"]
            self.assertEqual(git(self.g.repo, "merge-base", "--is-ancestor", b, "develop", ok=False), "")
        heads = git(self.g.repo, "branch", "--format=%(refname:short)").split()
        for c, v in t["nodes"].items():
            if v.get("dropped"):
                self.assertNotIn(v["branch"], heads)

    def test_s05_ticket_branch_name_and_base(self):
        """Цитата автора (16:50, п. 2): «ветки называй шаблонно feature/ticket-xx … каждый писатель уже начинает с
        ветки, которая пустая но по названию совпадает с тикетом, ветка идет либо от девелопа если первые узлы, либо
        от предыдущей feature/ticket-xx». У каждого писателя ветка тикета указывает ровно на замеренный коммит узла-
        родителя (ни одного своего коммита), и этот коммит — вершина ветки родителя (develop у корня)."""
        t = self.g.tree()
        for _, nid, n, k, st in self.g.of("writer"):
            node = t["nodes"][nid]
            self.assertEqual(st["branch_rev"], node["commit"], f"тикет {n}: ветка не пустая")
            exp_parent_branch = "develop" if nid == "c1" else f"feature/ticket-{node['ticket']:02d}"
            self.assertEqual(node["branch"], exp_parent_branch)
        for c, v in t["nodes"].items():
            if v.get("ticket"):
                self.assertRegex(v["branch"], r"^feature/ticket-\d\d$")
                self.assertEqual(v["branch"], f"feature/ticket-{v['ticket']:02d}")

    def test_s06_auto_commit_on_ok(self):
        """Цитата автора (tree-v3, «(05.12 16:54)»): «за писателя делать автоматический коммит кстати надо». На Ok — один
        коммит на ветке тикета поверх коммита родителя, в нём правка писателя (у заглушки — файл change_NN.py)."""
        t = self.g.tree()
        for c, v in t["nodes"].items():
            if not v.get("ticket"):
                continue
            n = v["ticket"]
            parent = t["nodes"][v["parent"]]
            log = git(self.g.repo, "rev-list", f"{parent['commit']}..{v['branch']}").split()
            self.assertGreaterEqual(len(log), 1)
            first = log[-1]
            self.assertEqual(git(self.g.repo, "rev-parse", f"{first}^").strip(), parent["commit"])
            files = git(self.g.repo, "show", "--name-only", "--format=", first).split()
            self.assertIn(f"src/change_{n:02d}.py", files)


class ZeroOk(unittest.TestCase):
    def test_s07_zero_ok_at_root_stops(self):
        """Цитата автора (tree-v3, «(05.12 17:08)»): «если 0 -- просто остановимся и смотрим». Корень без единого Ok:
        граф останавливается, ни одного замера кроме корня, слияния нет."""
        g = Graph(writer=lambda nid, n, k: "fail", **ALL_OK)
        log, err = g.run()
        self.assertIsNone(err)
        t = g.tree()
        self.assertIsNotNone(t["end"])
        self.assertEqual([c[1] for c in g.of("measure")], ["c1"])
        self.assertEqual(g.of("merge"), [])

    def test_s08_dead_leaf_does_not_stop_the_graph(self):
        """Цитата автора (tree-v3, 05.12 19:40, перекрывает «если 0 -- просто остановимся» от 17:08): «продолжаем
        раскрывать, несмотря на мертвую ветку (лист) … собираем просто 4 узла какие попало. главное чтобы никто не был
        прямым предком другому». Первый ребёнок корня не дал ни одного Ok — он лист; второй раскрывается, граф доходит
        до слияния четырёх листьев, среди которых нет предка другого. (Прежний тест s08 ждал остановки сразу.)"""
        def writer(nid, n, k):
            return "fail" if nid == "n01" else "ok"
        g = Graph(writer=writer, **ALL_OK)
        log, err = g.run()
        self.assertIsNone(err, log[-2000:])
        t = g.tree()
        self.assertEqual(kids_of(t, "n01"), [])
        self.assertTrue(g.of("drafter", "n02"), "после мёртвого листа n01 узел n02 не раскрыт")
        picked = t["merges"]["1"]["picked"]
        self.assertEqual(len(picked), 4)
        for c in picked:
            self.assertEqual(kids_of(t, c), [], f"{c} в слиянии, а у него есть дети")
        anc = lambda c: [] if t["nodes"][c]["parent"] is None else [t["nodes"][c]["parent"]] + anc(t["nodes"][c]["parent"])
        for c in picked:
            self.assertFalse(set(anc(c)) & set(picked), f"в слиянии предок узла {c}")

    def test_s08b_all_leaves_dead_below_four_exits(self):
        """Цитата автора (tree-v3, 05.12 19:40): «если уже все листы остановились, не набрав 4, мы выходим из дерева».
        У корня два ребёнка, оба без единого Ok: два листа, раскрывать нечего — граф встаёт без слияния."""
        g = Graph(writer=lambda nid, n, k: "ok" if nid == "c1" else "fail", **ALL_OK)
        log, err = g.run()
        self.assertIsNone(err, log[-2000:])
        t = g.tree()
        self.assertIn("листья остановились", t["end"] or "")
        self.assertEqual(g.of("merge"), [])
        self.assertEqual(t["merges"], {})


class OneOk(unittest.TestCase):
    def test_s09_one_ok_gives_one_child_and_goes_on(self):
        """Сводка «Раскрытие узла, как решено за 05.12», п. 5, по ответу автора 17:08 («2 да, я так и думал» на «тикеты
        кончились при одном Ok — узел идёт с одним ребёнком»). Один Ok у корня — один ребёнок, он меряется и раскрывается."""
        state = {"ok": 0}

        def writer(nid, n, k):
            if nid == "c1":
                state["ok"] += 1
                return "ok" if state["ok"] == 1 else "fail"
            return "fail"
        g = Graph(writer=writer, **ALL_OK)
        g.run()
        t = g.tree()
        kids = kids_of(t, "c1")
        self.assertEqual(len(kids), 1)
        self.assertIn(kids[0], [c[1] for c in g.of("measure")])
        self.assertTrue(g.of("drafter", kids[0]))


class Coverage(unittest.TestCase):
    def test_s10_covered_finding_not_sent_to_filtrator(self):
        """Цитата автора (tree-v3, «(05.12 17:07)»): «ну ок пусть так будет» — на правило «фильтр гонять на все находки,
        кроме уже покрытых готовым тикетом (тот же прогон и то же событие)». Три прогона, у каждого находки на
        событиях 5 и 9; тикет первой же находки «событие 5» называет все три прогона с событием 5 — остальные две
        такие находки фильтратору не идут, находки «событие 9» (отказ) идут все."""
        def filt(nid, run, index, event):
            if event == 5:
                return ("ticket", [{"run": r, "steps": [5], "explanation": "x"} for r in (1, 2, 3)])
            return ("reject", "not in the log")
        g = Graph(failed=lambda nid: [1, 2, 3], filt=filt, writer=lambda nid, n, k: "fail", **ALL_OK)
        g.run()
        calls = g.of("filtrator", "c1")
        self.assertEqual(Counter(c[4] for c in calls), Counter({5: 1, 9: 3}))
        states = Counter(f["state"] for f in g.tree()["nodes"]["c1"]["expand"]["findings"])
        self.assertEqual(states["covered"], 2)

    def test_s11_findings_in_random_order_one_by_one(self):
        """Цитата автора (tree-v3, «(05.12 17:08)»): «порядок случаный да». Находки трёх драфтеров идут фильтратору
        не подряд по драфтерам, а перемешанными; каждая — отдельным вызовом."""
        fs = lambda nid, run: [{"event": e, "description": f"{run}/{e}"} for e in (3, 4, 6, 7)]
        g = Graph(findings=fs, filt=lambda *a: ("reject", "no"), writer=lambda nid, n, k: "fail")
        g.run()
        order = [(c[2], c[3]) for c in g.of("filtrator", "c1")]
        self.assertEqual(len(order), 12)
        self.assertEqual(len(set(order)), 12)
        self.assertNotEqual(order, sorted(order))


class MergePick(unittest.TestCase):
    def test_s12_any_four_leaves_none_an_ancestor(self):
        """Цитата автора (tree-v3, 05.12 19:40): «собираем просто 4 узла какие попало. главное чтобы никто не был прямым
        предком другому» — перекрывает «по одному ребёнку от каждого родителя» (Круг, 02.12; прежний тест s12).
        Три родителя на уровне, шесть листьев: в слиянии четыре листа, ни один не предок другого, остальные выброшены."""
        cnt = Counter()

        def writer(nid, n, k):
            cnt[nid] += 1
            if nid == "n01":                      # первый ребёнок корня даёт одного внука
                return "ok" if cnt[nid] == 1 else "fail"
            return "ok"
        g = Graph(writer=writer, **ALL_OK)
        log, err = g.run()
        self.assertIsNone(err, log[-2000:])
        t = g.tree()
        picked = t["merges"]["1"]["picked"]
        self.assertEqual(len(picked), 4)
        anc = lambda c: [] if t["nodes"][c]["parent"] is None else [t["nodes"][c]["parent"]] + anc(t["nodes"][c]["parent"])
        for c in picked:
            self.assertEqual(kids_of(t, c), [])
            self.assertFalse(set(anc(c)) & set(picked))
        leaves = [c for c in t["nodes"] if t["nodes"][c]["cycle"] == 1 and not kids_of(t, c)]
        for c in leaves:
            if c not in picked:
                self.assertTrue(t["nodes"][c].get("dropped"), f"лист {c} не в слиянии и не выброшен")


class Drafters(unittest.TestCase):
    def test_s15_three_drafters_on_distinct_failed_runs(self):
        """Цитата автора (tree-v3, «Предложение автора 04.12 (вечер)»): «пусть ~3 драфтера берут по одной задече»;
        «04.12, поздний вечер»: «Проваленных берет, да, конечно. А случайные, просто так, чтобы не повторялись». Пять
        проваленных из десяти: три драфтера, каждый на своём проваленном прогоне."""
        g = Graph(failed=lambda nid: [2, 4, 5, 7, 9], writer=lambda nid, n, k: "fail", **ALL_OK)
        g.run()
        runs = [c[2] for c in g.of("drafter", "c1")]
        self.assertEqual(len(runs), 3)
        self.assertEqual(len(set(runs)), 3)
        self.assertTrue(set(runs) <= {2, 4, 5, 7, 9})


class Chain(unittest.TestCase):
    def test_s16_writer_chain_up_to_three(self):
        """Цитата автора по сводке tree-v3 («Воронка и числа», 03.12): «Вместо этого — цепочка писателей; длина цепочки 3 —
        эвристика для экспериментов»; «Дерево v3 в коде»: «писатель на тикет, цепочка до 3». Тикет 1: Ok у третьего
        писателя — ребёнок; тикет 2: три отказа — четвёртого писателя нет, ветка тикета удалена (16:40: «close the
        dead branches asap»)."""
        def writer(nid, n, k):
            if nid != "c1":
                return "fail"
            return "ok" if (n == 1 and k == 3) else "fail"
        g = Graph(**ALL_OK, writer=writer)
        g.run()
        ks = {}
        for _, nid, n, k, _st in g.of("writer", "c1"):
            ks.setdefault(n, []).append(k)
        self.assertEqual(ks[1], [1, 2, 3])
        self.assertTrue(all(v == [1, 2, 3] for n, v in ks.items() if n != 1))

        t = g.tree()
        self.assertEqual([v["ticket"] for c, v in t["nodes"].items() if v.get("parent") == "c1"], [1])
        heads = git(g.repo, "branch", "--format=%(refname:short)").split()
        for n in ks:
            if n != 1:
                self.assertNotIn(f"feature/ticket-{n:02d}", heads)

    def test_s16b_each_link_of_the_chain_has_its_own_seed(self):
        """GR1, 05.12: звено 2 после звена без правки получало тот же вход и то же зерно, что звено 1, и повторяло его
        сессию ход в ход (graph_1205_app_t01_w2: 20 ходов из 20). У звеньев одной цепочки зерно разное; у первого
        звена — зерно графа. Сессия, начатая заново после сбоя или остановки, — то же звено и то же зерно."""
        g = Graph(**ALL_OK, writer=lambda nid, n, k: "fail" if nid == "c1" else "ok")
        g.run()
        seeds = {}
        for _, nid, n, k, st in g.of("writer", "c1"):
            seeds.setdefault(n, {}).setdefault(k, set()).add(st["seed"])
        self.assertTrue(seeds)
        for n, by_k in seeds.items():
            self.assertEqual(sorted(by_k), [1, 2, 3], n)
            self.assertTrue(all(len(v) == 1 for v in by_k.values()), by_k)          # звено всегда с одним зерном
            self.assertEqual(len({next(iter(v)) for v in by_k.values()}), 3, by_k)   # три звена — три разных зерна
            self.assertEqual(by_k[1], {1})                                           # зерно графа по умолчанию — 1


class Strip(unittest.TestCase):
    def test_s13_strip_before_each_measurement(self):
        """Цитата автора (tree-v3, «(05.12 16:40)»): «and dont forget to auto-strip comments and docstrings before each
        node measurement». Правки писателей с комментариями и докстрингами: ни один замер (корень, дети, слитый узел) не
        видит в .py ни комментария, ни докстринга."""
        def writer(nid, n, k):
            return ("ok", {f"change_{n:02d}.py": f'def change_{n}():\n    """Doc {n}."""\n    # comment {n}\n    return {n}  # tail\n'})
        g = Graph(writer=writer, **ALL_OK)
        g.run()
        self.assertEqual(len(g.of("measure")), 4)
        for _, nid, src in g.of("measure"):
            for rel, text in src.items():
                if rel.endswith(".py"):
                    self.assertNotRegex(text, r"#|\"\"\"", f"{nid}: {rel} не очищен:\n{text}")

    def test_s14_strip_file_with_comment_after_docstring(self):
        """Цитата автора (tree-v3, «(05.12 16:40)»): «dont forget to auto-strip comments and docstrings before each node
        measurement». Писатель добавил функцию, у которой за докстрингом на той же строке стоит комментарий
        (`\"\"\"Doc.\"\"\"  # why`) — обычный Python. Ребёнок должен замеряться без комментариев и докстрингов во всём
        файле, а plain.strip падает на своём assert, и strip_dir оставляет файл целиком как был (с комментариями и
        докстрингами и этой, и любой прежней правки)."""
        def writer(nid, n, k):
            return ("ok", {"hooks.py": 'def f(x):\n    """Doc."""  # why\n    # identity\n    return x\n'})
        g = Graph(writer=writer, **ALL_OK)
        g.run()
        kid = [c for c in g.of("measure") if c[1] == "n01"]
        self.assertTrue(kid)
        self.assertNotRegex(kid[0][2]["hooks.py"], r"#|\"\"\"", "hooks.py ребёнка замерен с комментарием/докстрингом")


if __name__ == "__main__":
    unittest.main()
