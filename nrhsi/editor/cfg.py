"""Настройки писателя: пути, виды бенчмарков, лимиты сессии; механика bash — исследователя (F = nrhsi.researcher).
Функции других модулей читают значения как C.ИМЯ в момент вызова (editor.ИМЯ = ... меняет их здесь)."""
import os

from .. import researcher as F

# 30.10: механика bash — исследователя (политика final: python3, heredoc), «/» = корень копии.
F.apply_policy("final", {"RUNS_TOOL": True, "SCRATCH": False})   # 03.12 (RN): runs — программа песочницы (bin/runs)
#   # 31.10: scratch/ — только у исследователя

HERE = None              # каталог сессий: logs/, out/, work/ (--home)
BENCHES = ("alf", "app")
VIEWS = {}               # бенч -> вид узла: README.md, src/, logs/ (--view)
RLOGS = None             # логи сессий исследователя, --input — тег оттуда (--rlogs)
LINT = None              # каталог с pyflakes (pip install --target), первым в sys.path; None — pyflakes окружения
SMOKE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "smoke")   # smoke/<бенч>.py -> tests/smoke.py копии
BENCH = None             # --bench (work.build_work)
REVIEW_OBS = None        # файл наблюдения (--input-text): его же получает оценщик на finish
FULL_VIEW = None         # --full-view: вид со всеми прогонами узла — на нём оценщик перепрогоняет правку (путь даёт
                         # вызывающий: граф — вид узла; пробы до 03.12 — runs/full_1112/<вид>)
TICKET = None            # --ticket: тикет фильтратора {description, runs: [{run, steps, explanation}]} — наблюдение писателя и оценщика

BASH_LIMIT = 100         # вызовов bash; потом — финальные ходы. 14.11: предохранитель, писателю не называется (было 25 в промпте — якорь)
STEP_BUDGET = 200        # всех вызовов инструментов; предохранитель
FINAL_TURNS = 3          # ходов без bash: правки применяются и проверяются
HARD_AT = 55000          # 17.11 (EV27, автор: «55к в целом норм»): у 27B выше 55k шли 6 сессий из 50, годная — одна;
                         # память на поток 9B меньше на четверть. Было 75000 — 15.11: оценка prompt -> финальные ходы. Одна и та же у базы и у EV21/EV23 (иначе разница серий
                         # отчасти от момента обрыва); ниже предела окна (F.CTX - MAX_GEN - 1500 = 88612 при 98304) с запасом
                         # на финальные ходы. ~80 тыс. токенов промпта держатся по замеру llm.
MAX_NO_CALL = 6
SHOW_CONTEXT = 2         # строк вокруг изменённого места в ответе edit
SHOW_MAX = 80
RERUN_CHARS = 5000       # символов вывода rerun в ответе на правку (11.11: 2500 -> 5000, сообщение хука показывается до 2000)
