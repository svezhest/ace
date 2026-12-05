"""Граф v3 (nrhsi/tree.py) на заглушках: технические краевые случаи — упавшие роли, сессии не по форме, прерванный и
возобновлённый граф. Опора — дополнение автора (tree-v3, 05.12 18:59): «чисто технические корнер кейсы тоже
уместны, без моих слов»."""
import unittest

from common import Graph, Killed, git

TWO = lambda nid, run: [{"event": 5, "description": "a"}, {"event": 9, "description": "b"}]


def kids_of(t, nid):
    return [c for c, v in t["nodes"].items() if v.get("parent") == nid]


class RoleFailures(unittest.TestCase):
    def test_x01_filtrator_crash_is_retried_on_resume(self):
        """Технический случай: процесс фильтратора упал (в логе нет записи end — например, стенд не отвечает).
        Ожидание: сбой роли — не результат; после возобновления находка снова идёт фильтратору. Код: находка
        помечается state="error" навсегда, узел — раскрытым без детей, граф пишет «ни одной правки с Ok» и при
        возобновлении сразу останавливается снова — находки потеряны молча."""
        mode = {"crash": True}
        g = Graph(findings=TWO, filt=lambda *a: ("crash",) if mode["crash"] else ("ticket", [{"run": a[1], "steps": [a[3]], "explanation": "x"}]))
        log1, _ = g.run()
        n1 = len(g.of("filtrator", "c1"))
        mode["crash"] = False
        log2, _ = g.run()
        self.assertGreater(len(g.of("filtrator", "c1")), n1,
                           f"после возобновления фильтратор не позван; конец: {g.tree()['end']}")

    def test_x02_writer_crash_is_retried_on_resume(self):
        """Технический случай: все три сессии писателя тикета упали (нет сводки — например, оценщик не достучался до
        стенда и сессия кончилась исключением). Ожидание: тикет не объявляется «Ok нет»; после возобновления писатели
        идут снова. Код: тикет — state="no ok", его ветка удалена, при возобновлении писатели не зовутся."""
        mode = {"crash": True}
        g = Graph(findings=TWO, writer=lambda nid, n, k: "crash" if mode["crash"] else "ok")
        g.run()
        n1 = len(g.of("writer", "c1"))
        mode["crash"] = False
        g.run()
        self.assertGreater(len(g.of("writer", "c1")), n1, f"конец: {g.tree()['end']}")

    def test_x03_drafter_model_failure_is_not_zero_findings(self):
        """Технический случай: у драфтера упал вызов модели (drafter_multi2 пишет файл находок с reason
        «forced: model call failed: …» и пустым списком). Ожидание: это ошибка компонента (как отсутствие файла), а не
        «находок 0»; после возобновления драфтер идёт снова. Код: принимает как ноль находок, узел без детей, граф
        «ни одной правки с Ok», при возобновлении драфтер не перезапускается."""
        mode = {"fail": True}
        g = Graph(findings=lambda nid, run: [] if mode["fail"] else TWO(nid, run),
                  drafter_reason=lambda nid, run: "forced: model call failed: URLError: Connection refused" if mode["fail"] else "finish")
        g.run()
        n1 = len(g.of("drafter", "c1"))
        mode["fail"] = False
        g.run()
        self.assertGreater(len(g.of("drafter", "c1")), n1, f"конец: {g.tree()['end']}")

    def test_x04_drafter_process_crash_is_retried_on_resume(self):
        """Технический случай: процесс драфтера упал до файла находок. Код это видит («ОШИБКА драфтер»), но список
        находок узла уже записан без него, и при возобновлении драфтер не перезапускается: его прогон потерян."""
        mode = {"crash": True}
        g = Graph(findings=lambda nid, run: None if mode["crash"] else TWO(nid, run))
        g.run()
        n1 = len(g.of("drafter", "c1"))
        mode["crash"] = False
        g.run()
        self.assertGreater(len(g.of("drafter", "c1")), n1, f"конец: {g.tree()['end']}")

    def test_x05_stop_reason_distinguishes_role_errors(self):
        """Технический случай: все фильтраторы упали. Ожидание: причина остановки в tree.json говорит об ошибках ролей,
        а не о «ни одной правки с Ok» (автор велел при нуле Ok «остановиться и смотреть» — смотреть будут не туда).
        Код: end = «ни одной правки с Ok у узлов ['c1'] — смотреть»."""
        g = Graph(findings=TWO, filt=lambda *a: ("crash",))
        g.run()
        end = g.tree()["end"]
        self.assertNotIn("ни одной правки с Ok", end)

    def test_x06_filtrator_last_report_wins_and_reject(self):
        """Технический случай: разбор итога фильтратора графом. Отказ — отказ (находка без тикета), фильтратор
        позван ровно раз на находку; узел без тикетов — без детей. Ожидается верная обработка."""
        g = Graph(findings=TWO, filt=lambda *a: ("reject", "not in the log"))
        g.run()
        fs = g.tree()["nodes"]["c1"]["expand"]["findings"]
        self.assertTrue(fs and all(f["state"] == "reject" for f in fs))
        self.assertEqual(len(g.of("filtrator", "c1")), len(fs))


def scenario():
    def filt(nid, run, index, event):
        return ("reject", "no") if event == 9 else ("ticket", [{"run": run, "steps": [event], "explanation": "x"}])

    def writer(nid, n, k):
        if n % 3 == 0:
            return "fail"
        return "ok" if k == 2 else "fail"
    return Graph(findings=TWO, filt=filt, writer=writer)


def signature(g):
    t = g.tree()
    nodes = {k: (v.get("parent"), v["branch"], v["level"], v.get("ticket"), bool(v.get("dropped")), v.get("score"))
             for k, v in t["nodes"].items()}
    finds = {k: [(f["run"], f["index"], f["state"], f.get("n")) for f in v["expand"]["findings"]]
             for k, v in t["nodes"].items() if v.get("expand")}
    branches = {b: git(g.repo, "rev-parse", f"{b}^{{tree}}").strip()
                for b in git(g.repo, "branch", "--format=%(refname:short)").split()}
    return {"nodes": nodes, "findings": finds, "tickets": t["tickets"],
            "merges": {c: m["picked"] for c, m in t["merges"].items()}, "end": t["end"], "branches": branches}


class Resume(unittest.TestCase):
    def test_x07_kill_at_any_save_and_resume(self):
        """Технический случай: граф убит (kill -9) между двумя сохранениями tree.json — всё несохранённое потеряно, а
        git и файлы сессий уже изменены — и запущен снова. Ожидание: возобновление доходит до того же итога, что и
        непрерванный граф (узлы, тикеты, состояния находок, выбор слияния, деревья веток). Перебираются все точки
        сохранения одного круга на заглушках."""
        ref = scenario()
        log, err = ref.run()
        self.assertIsNone(err, log[-1500:])
        want = signature(ref)
        bad = []
        for i in range(1, ref.saves + 1):
            g = scenario()
            g.crash_at = i
            _, e1 = g.run()
            if not isinstance(e1, Killed):
                continue
            g.crash_at = None
            log2, e2 = g.run()
            if e2 is not None:
                bad.append(f"сохранение {i}: возобновление упало: {type(e2).__name__}: {str(e2)[:200]}")
                continue
            got = signature(g)
            if got != want:
                diff = [k for k in want if want[k] != got[k]]
                bad.append(f"сохранение {i}: итог другой в {diff}")
        self.assertEqual(bad, [], f"точек сохранения {ref.saves}, не возобновились {len(bad)}:\n" + "\n".join(bad))


if __name__ == "__main__":
    unittest.main()
