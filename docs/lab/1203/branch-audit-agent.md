# Аудит веток nrhsi: что принято, но не вошло в живые ветки (03.12)

Живые ветки: `develop` (9da71b9), `feature/writer-think-history` (W, aabe3f8), `feature/researcher-no-anchor` (R, 35ea0e7).
Метод: `git rev-list <ветка> --not <три живые>` по всем 31 локальной ветке → 56 обычных коммитов и 6 слияний. По каждому
проверено, нет ли того же изменения под другим хешем: `git cherry`, patch-id, построчное сравнение строк diff. Судьба
изменения взята из записей в develop. Ветки `origin/*` ничего сверх локальных не содержат. Деревья не менялись.
Python запускался один раз, на копии R из `git archive` в scratchpad: собрать системный промпт ревьювера, без модели.

## Итог одной фразой

Настоящая потеря одна: 22eb845. Вернули её не целиком. В системном промпте ревьювера (R) по-прежнему стоит
«Output longer than 8000 characters is truncated», а в цикле остался счётчик «N tool calls left». Остальные невлитые
коммиты либо уже лежат в живых ветках под другим хешем, либо относятся к пробам, которые записи закрыли как «не влито».

## 1. ПОТЕРЯ и «неясно»

| хеш | ветка | дата | суть | решение (файл) | куда | конфликт |
|---|---|---|---|---|---|---|
| 22eb845 (не вернулся остаток) | feature/no-printed-limits | 15.11 | Ревьювер не печатает лимиты до того, как они наступили | автор 12.11 «в любом виде: промпт, счётчик…» — `docs/lab/1112/BL-bash-limit-anchor.md`; автор 15.11 «не печатать лимит надо бы везде» — `docs/lab/1115/EV21-writer-check.md`; потеря названа в `docs/lab/1201/RV6-reviewer-live.md` | R | `git merge-tree --merge-base=22eb845^ R 22eb845`: `prompt.py` сливается чисто; `nudge.py` конфликтует только комментарием (код уже совпадает с 35ea0e7); `turn.py` конфликтует с новым блоком BASH_WARN_LEFT, нужна ручная сборка |
| 5aeb5ff, 7cd3c74 | feature/asm-1112 (5aeb5ff ещё в check-keep-passed, failed-line-any, passed-fact) | 12.11 | `editor/roll.py --replayed`: история до развилки проигрывается нынешним харнессом | решения нет. Флаг используют скрипты develop `probes/1112/{ck,fa,ab,pf,ht}_roll.sh`, запуская его из worktree проб | неясно: это инструмент проб, модель его не видит. Нужен в develop, только если докаты будут снова | develop и W не меняли `editor/roll.py` после 10.11, перенос, по-видимому, чистый (merge-tree не делал) |

Что именно из 22eb845 не вернулось в R. Проверено по diff и по системному промпту, собранному из копии R:
- **Промпт (модель видит в каждой сессии):** строка bash в R: «…Output longer than 8000 characters is truncated, so read
  big files in parts…». В 22eb845 вместо неё «Long output is truncated». У писателя (W) такая правка уже есть (422aa93).
- **`turn._notes`:** приписка «[note: {left} tool calls left. Report what you have found, then call finish.]» на 285-м
  вызове из 300 (политика final). Срабатывает редко. Но после LIM (a94f3b4) отказы не тратят bash, и упереться в
  STEP_BUDGET теперь проще. 22eb845 эту приписку убирал.
- **`turn._notes`:** «[note: about {est} of {CTX} context tokens used…]». В политике final приписка выключена
  (WARN_AT None), модель её не видит. 22eb845 заменял её на «the context is almost full».
- Уже сделано в 35ea0e7: «N of M bash calls left» в напоминании и в отбивке draft убраны, «the session ends after
  STEP_BUDGET tool calls» убрано из всех вариантов CTX_LINE (через `.replace`), число bash из промпта убрано.

## 2. Остальные невлитые коммиты: судьба

**Уже в живых ветках под другим хешем (не потеря):**

| коммиты (ветка) | где есть | примечание |
|---|---|---|
| 50d64f3, 9cd4656 (writer-evaluator-nolimit, 14.11) | W: 7b7d7e8, 21dd679 | Строки правки те же, отличается только контекст. Слияния 054fbca и 2166482 в этой ветке сливают чисто (remerge-diff пуст) коммиты develop 86890a0 и 7d7ee1d, а оба есть в W |
| f9b0dde (base-o4), cc02b27 (writer-check-noex), prompt_cache=read, 16.11 | W: a64d97a; develop и R: 5d1ca8c | patch-id совпадает |
| a76e75d (base-o4), feafa5a (writer-check-noex), мягкий обрыв от окна, 15.11 | W: 7e20422; develop: 591e919 (код тот же) | |
| 77d511e (base-o4), dc52129 (writer-check-noex), профили oQ4e, HARD_AT 75000, 15.11 | W: 609a705; develop: 1da922c, a41eff4 | 77d511e отличается только строкой контекста (база HARD_AT 54000). base-o4 — плечо-база замера O4, а не линия кода |
| 9fbb4bb, bbd4325 (writer-check-noex, 15.11) | W: 302ab4b, 4c7a375 | 75000 потом заменено в W на 55000 (e7713f3, EV27) |
| 0c3a2e8 (researcher-per-run-src и др., 24.11), шебанг `bin/runs` | develop: ddc0df2; R: bac3bd3 | В W шебанга нет (там старый путь CLT), но писатель копирует `runs` в `tests/runs.py` без строки запуска (`work.runs_py`), так что на писателя это не влияет |
| feature/writer-check, writer-check-v2, writer-evaluator, writer-prompt-rules, researcher-per-run, sandbox-py311, rerun-log-line, lab-split, master | целиком в живых ветках (предки) | |

**Правильно не влиты (б):**

| коммиты (ветка, дата) | что | решение (файл) |
|---|---|---|
| 1097447 (bash-unnamed), 1b64477 (bash-60), 12.11 | лимит 60/100; лимит назван или не назван | «Ветки … не вливаю» — `docs/lab/1112/BL-bash-limit-anchor.md`. Сама идея «не называть» позже вошла в W через 7b7d7e8 (100/200, не печатается); строка «(they use no bash calls)» в W — мёртвый код (`edit_checks` возвращает "") |
| f92b7da (check-keep-passed, 12.11) | Failed по задетому удачному прогону | «Ветка не влита» — `docs/lab/1112/CK-check-keep-passed.md`; `docs/writer.check.md` |
| 1a0ccf5, 6fb922a (failed-line-any, 12.11) | строка Failed для `any(...)` | «Не влито» — `docs/lab/1112/FA-failed-line-any.md` |
| e22e308 и др. (asm-1112, 12.11) | FA + bash-unnamed вместе | «Ветка feature/asm-1112 не влита» — `docs/lab/1112/AB-bash-after-check.md` |
| eb115d9 (passed-fact, 12.11) | лог удачного прогона в строке Failed | «не влита» — `docs/lab/1112/PF-passed-fact.md` |
| 088aa45 (core-compiled, 12.11) | ядро перепрогона в .pyc | «Ветка не влита» — `docs/lab/1112/RC-core-compiled.md` |
| c777342, 621bf30 (failed-line-parts, 11.11) | ложная часть условия в Failed | «в develop не влито» — `docs/lab/1111/FL-failed-line-parts.md` (запись в develop та же) |
| c30f174 (rerun-go-on, 14.11) | go_on в перепрогоне | автор 14.11: «это уже нечестно» — `docs/lab/1114/EV18-replay-go-on.md`, `docs/TASKS.md` |
| c17f61b (writer-check-noex, 15.11) | абляция EV23: check без примера хода | решения убрать пример нет, 7 против 7 на s1 — `docs/lab/1116/O4-writer-labels.md`, `docs/lab/1115/Q4-night.md`; пример в W на месте |
| bb64b03 (per-run-src), b4a767d (per-run-contrast), b984ed4 (contrast-nosrc), 24.11 | RV3, RV4, RV4b | «не сбылось» / «снят» — `docs/lab/1124/RV2-per-run-steps.md` |
| c153b5a (per-run-nobounce, 24.11) | RV5 без отбивки | ложная вина 6 из 8 против 2 из 8; «RV5 не доснимаем (автор 29.11)» — `docs/PLAN-1129.md`, `docs/lab/1129/VER-numbers.md` |
| 18 коммитов feature/thin-writer (4–6.11) | `--contrast`, `--triz`, `--replay`, judge2 | `docs/lab/1104/THIN-thin-writer.md`, `docs/lab/1105/JV2-reading-judge.md` («чтение не помогает»), `docs/lab/1106/JGP-judge-polarity.md`, `docs/CODE-MAP-1110.md` |
| 9 коммитов feature/verifier-r2 (30.10) | проверяльщик report | «Проверяльщик в цикл не берём» — `docs/DIARY-1030.md` |

## 3. W против R по общим модулям

Писатель берёт у ревьювера: `chat`, `apply_stand`, `apply_policy`, `bash_output` (песочница), `parse_response`,
`est_tokens`, `program_hint`, `profile_text`, `PYTHON_LINE`, `ALLOWED`, `OUT_CHARS`, `CTX`, `MAX_GEN`, `TEMP`,
`SAMPLING`, `THINK_HISTORY` (из `nrhsi/editor/*.py`). `check.py`, `shell.py`, `plain.py`, `tools/`,
`nrhsi/stands.py` совпадают в W, R и develop. Починка разбора bash BR9 есть в обеих ветках.

| правка | есть в | нет в | видит ли модель |
|---|---|---|---|
| Отбивка «Error: not run. bash is paused…» (BR1, 3b9f742) | R | W, develop | да, ревьювер; писатель `nudge` не использует |
| Отказ report с заменой пути (BR2, 73a94e4); отказанный report сбрасывает отбивку (fdd6463) | R | W, develop | да, ревьювер; писателю не нужно |
| LIM (a94f3b4): bash считается по исполненным командам, final — HARD_AT 90k, BOUNCE_CHARGE none; отказ из-за say не тратит bash | R | W, develop | да, ревьювер (лимиты, финал). Писатель применяет `apply_policy("final")`, но из F берёт только CTX, OUT_CHARS, MAX_GEN, а их LIM не меняет |
| 35ea0e7: лимит не печатается, BASH_LIMIT 40, предупреждение за 3 команды | R | W, develop | да, ревьювер |
| per-run: первое сообщение с `runs steps N` (`prompt.first_user`, `views.steps_text`, `session`) | R, develop | W | да, ревьювер |
| `session`: финал по min(HARD_AT, окно−6000) | R | W, develop | ревьювер (момент финала) |
| `sandbox`: флаг `info["not_run"]` | R | W | нет, внутренний учёт |
| шебанг `bin/runs` на PY_LINK | R, develop | W | в W `runs` ревьювера в песочнице не запустится; писатель шебанг отрезает, его это не задевает |
| `cfg/policy`: THINK_HISTORY, SAMPLING как dict (2c4c93f) | W | R, develop | да, писатель (рассуждение в истории). R читает выборку из профиля своим кодом (db0d530), эффект тот же |
| Оценка контекста без токенов рассуждения, которое в историю не идёт (f6ec1d3, `editor/turn.py`) | W | R (у ревьювера своя `researcher/turn.py`) | неясно. Ревьювер тоже не кладёт рассуждение в историю, но считает его в оценке: переоценка до think_budget (2048 у res9t) на один ход, финал по контексту может прийти чуть раньше. Решения о ревьювере нет |
| Профили с общими именами `default`, `eval9`, `eval9t`, `thinking` | разные | | W: q8 KV, wired 21, без драфтеров; `thinking` и `eval9t` — бюджет 16384, max 20480. R и develop: KV 0, batch-invariant, бюджет 2048, max 4096. Текущие серии идут на других профилях (W — think9c/think9c7, R — res9t/res9t7), поэтому сейчас модель это не задевает. Опасно при слиянии и при запуске с этими именами |
| `probes/1112/ev_judge.py`: effort_phrase, sampling (25fc591, ea330dc) | develop, R | W | нет: оценщик писателя в W — Haiku через `claude -p`, `EJ.call` не вызывается |
| `ev_input.FULL_LAST` (EV43) | develop, R | W | нет: по умолчанию 0, вход v3 «не беру» (`docs/lab/1121/EV43-…`) |

`git merge-tree W R` даёт конфликты в `nrhsi/editor/{cfg,session}.py`, `nrhsi/researcher/{cfg,policy}.py`,
`probes/1112/ev_judge.py` и в четырёх профилях. `model.py`, `sandbox.py` и `tools.py` сливаются автоматически.

## Что не проверял

- 22 недостижимых коммита (`git fsck --no-reflogs --unreachable`), в основном сброшенные stash от 30.10 до 11.11.
  Проверил только наличием добавленных строк в вершинах веток. 770cfd2, 7cf20e9, e921f1a, 1bd1f75, c9bb036, ce9f39c —
  содержимое почти целиком есть в ветках. 1b06489 и 536dae8 — флаги проб от 5.11 (`--tools-dir`, `--hide-tools`,
  `--intent-opt`, `--ask-changed`), их убрали намеренно (a13b543, «флаги проб убраны»). 3c9198a, dcb6ac3, 8e2df40 —
  код до переноса `researcher/fsrlib` в `nrhsi/researcher` и R2. Построчно с историей не сверял.
- Тег `pre-rewrite` (23.09) и `docs/docs-restructured.zip`.
- Скрипты запуска в `runs/` (их нет в git). Решение L1 «полный мир писателя оставляем всегда»
  (`docs/lab/1129/L1-writer-no-soft-limits.md`) задаётся аргументом `--view runs/full_1112/<вид>` при запуске, а не
  кодом W. Есть ли этот аргумент в текущих очередях, не проверял.
- Правки после 29.11, у которых в записях пока нет итога (CH1, GM1, SYN3–5, L2): их код лежит в `probes/` develop,
  веток нет.
- Непокоммиченное в `docs/` и `runs/` рабочих деревьев. Отслеживаемый код во всех 25 существующих worktree чистый;
  worktree verifier-r2 в /private/tmp пропал (prunable).
- Как сработает перенос остатка 22eb845 на деле — тесты `nrhsi/tests` не запускал.

## Сверка 03.12, 14:00 (после аудита)

Повтор по тем же веткам (patch-id + наличие добавленных строк в любом файле кода и docs живых веток, без привязки к
пути): список невлитых коммитов тот же. Остаток 22eb845 с тех пор вернулся в R: 6838788 (без размера обрезки и без
счётчика оставшихся вызовов), затем 343acde вернул предупреждение у конца бюджета вызовов по слову автора («не якорь, как
«3 left»»). Сейчас в R: «Long output is truncated» (без 8000), «[note: N tool calls left…]» — по решению автора;
«[note: about … context tokens used…]» — политика final его не показывает (WARN_AT None). Потерь нет: всё невлитое — либо
под другим хешем в живых ветках, либо пробы, закрытые записями как «не влито» (таблица раздела 2). Открыт раздел 3 —
расхождения W и R перед их слиянием (пункт плана, решение автора).
