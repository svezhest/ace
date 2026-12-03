"""L1 (29.11): писатель без мягких лимитов — обрыв только у края окна. Запуск из nrhsi-writer: cd W; python3 THIS <args cli>.
Снято: порог контекста (финальные ходы), лимит bash, бюджет вызовов. Остался физический предел отправки
(F.CTX - MAX_GEN - 1500) и предохранитель оценщика ROUNDS (писателю не печатается)."""
import os, sys
sys.path.insert(0, os.getcwd())
from nrhsi.editor import cfg as C, session as SE, cli   # noqa: E402
C.HARD_AT = 10 ** 9
C.BASH_LIMIT = 10 ** 6
C.STEP_BUDGET = 10 ** 6
SE._hard_at = lambda: 10 ** 9
sys.argv = ["nrhsi.editor"] + sys.argv[1:]
cli.main()
