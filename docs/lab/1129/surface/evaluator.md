# Оценщик правки: что видит модель

Опись собрана 29.11 только чтением. Ни модель, ни перепрогон не запускались.
Код: develop `/Users/user/Projects/nrhsi` (1af8594) и ветка писателя `/Users/user/Projects/nrhsi-wc` (feature/writer-think-history, 87118a4).
Числа посчитаны скриптами из `surface/evaluator_scripts/`:
- `scan_inputs.py` — разбор входов и счёт маркеров, результат в `surface/scan.txt` и `surface/scan.json`;
- `examples_claims.py` — скрытое по логам и сверка пометок, результат в `surface/examples.txt`;
- `answers.py` — разбор ответов, результат в `surface/answers.txt`;
- `subset26.py` — подмножество EV42, результат в `surface/subset26.txt`;
- `dump_prompts.py` — тексты промптов, результат в `surface/prompts/*.txt`.

Сокращения в ссылках:
- **D** — `/Users/user/Projects/nrhsi/probes/1112/ev_input.py` (develop).
- **W** — `/Users/user/Projects/nrhsi-wc/probes/1112/ev_input.py`, тот же файл в ветке писателя. В нём нет `FULL_LAST` (вход v3), поэтому начиная с `render_raw` номера строк на 5–6 меньше, чем в D. Вывод для v2 у D и W одинаковый.
- **R** — `editor/rerun.py`, в обоих репозиториях файл одинаковый.
- **J** — `probes/1112/ev_judge.py`.
- **RV** — `/Users/user/Projects/nrhsi-wc/nrhsi/editor/review.py`, действующий оценщик внутри сессии писателя.
- **RVd** — `/Users/user/Projects/nrhsi/nrhsi/editor/review.py` (develop).

Реальные входы:
- `runs/evw_1113/ev25_in/v2/*.txt`: 65 файлов, из них 53 непустых, 452 блока прогонов, 2,56 млн знаков.
  - Размер входа: от 2 196 до 153 316 знаков, медиана 24 000.
  - Наблюдение: 803–1 581 знак.
  - Diff правки: 607–7 352 знака.
  - Пустой файл означает, что часть логики пропущена (skip).
- EV42 читает 26 из них (теги из `ev28_v2_eval9tc_s1.jsonl`), все непустые, 263 блока.
- Входы check из сессий писателя: `/Users/user/Projects/nrhsi-wc/runs/review_in/<сессия>/<вызов>_{code,prompt}.txt`. Для q9c/q9h/p27h это 49 файлов code и 22 файла prompt. Блок наблюдения у них побайтно совпадает с ev25_in/v2 того же задания (проверены 00, 01, 03, 04, 06, 07, 14).

---

## 1. Промпты

### 1.0 Где какой вариант

| Где | Системный промпт | Вход (user) | Модель / вызов |
|---|---|---|---|
| Сессия писателя, ветка feature (действующий), часть «code» | `EI.PROMPTS["runs_v2"]` (D:67) | `EI.build_from(..., blocks=True, logic_only=True, win=(6,0), sparse=((15,10),(10,5),(7,3)), v2=True)` (RV:67-68) — та же сборка, что ev25_in/v2 | Haiku 5.5. Вызов: `claude -p --safe-mode --setting-sources "" --model haiku --effort high --tools "" --system-prompt <system> --output-format json --no-session-persistence --strict-mcp-config`, вход подаётся через stdin, рабочая папка пустая (RV:20-45) |
| Сессия писателя, часть «prompt» | `EI.PROMPTS["prompt_edit"]` (D:71-81) | `EI.build_prompt_from(final, full, bench, obs)` (D:449-460) | то же |
| EV42 `both` (по умолчанию) | `ev42.VARIANTS["both"]` (`probes/1121/ev42.py`:9-18) | файл `ev25_in/<v2\|v3>/<тег>.txt` целиком (ev42.py:25) | профиль стенда (eval9e_med: 9B, T=1.0, thinking, think_budget 4096, max_tokens 8192, без effort_phrase). Вызов через `ev38.chat` (ev38.py:51-66): одно системное и одно пользовательское сообщение |
| EV42 `base` | `ev38.BASE` = `EI.PROMPTS["runs_v2"]` (ev38.py:16). Проверено: `VARIANTS["base"] == PROMPTS["runs_v2"]` | то же | то же |
| develop, `RVd` (не действующий) | `EI.PROMPTS["runs"]` (D:58) | `build_from(..., blocks=True, logic_only=True)` → `run_blocks` (D:231-291), а не `run_blocks_v2` | plain27, `EJ.call` (J:21-42) |

Обёртки вокруг входа нет ни в одном варианте. Пользовательское сообщение — это собранный текст как есть. Системный промпт — текст из таблицы. `EJ.call` дописывает `effort_phrase` в начало системного сообщения только если она есть в профиле (J:26-27). У eval9e_med и plain27 её нет, а `ev38.chat` её не дописывает вообще.

### 1.1 `runs_v2`: системный промпт сессии писателя (часть «code») и EV42 base

Сборка: D:22-31 (SYSTEM) → D:33-35, D:43-54 → D:65-67.
```
You review an edit to the harness of an AI agent. The harness is the code and the prompts in src/ that run the agent (a language model) on tasks; the agent's runs on tasks are recorded in logs/. A colleague studied the failed runs and wrote an observation: what went wrong in a run and what in the harness should change. Another colleague then edited src/ to do that.

Your goal is to say whether the edit is right: whether, in the recorded runs, it changes what the harness does at the problem the observation describes, and leaves the harness as it was at the steps that were fine.

You get the observation; the edit as a diff against the original src/; and a replay of all recorded runs with the edited src/. The replay sends the model's recorded replies through the edited harness and stops each run at the first place where the harness does something different from the log; what the model would have done after that with the edited harness is not known. For each run that goes differently, you also get the steps of the log just before that place and just after it (after it, the log shows what the model did with the original harness).

Answer in this form. First, one line for each run that goes differently, in the order of the replay:
Run N, step K: what the step in the log was, and whether it is part of the problem the observation describes or a step that was fine.
Then:
Where: run N, step K: the place in the replay that decides your verdict.
Verdict: Ok or Failed
```

### 1.2 EV42 `both`

Сборка: ev42.py:9-14. Берутся абзацы `runs_v2`. К третьему абзацу дописывается `ev38.LAYOUT` (ev38.py:20-22). К четвёртому спереди добавляется фраза о правиле: `"First write, … Then a" + P[3][1:]`. Первый и второй абзацы те же, что в 1.1. Третий и четвёртый абзацы:
```
You get the observation; the edit as a diff against the original src/; and a replay of all recorded runs with the edited src/. The replay sends the model's recorded replies through the edited harness and stops each run at the first place where the harness does something different from the log; what the model would have done after that with the edited harness is not known. For each run that goes differently, you also get the steps of the log just before that place and just after it (after it, the log shows what the model did with the original harness). Each step shows the model's reply (Model) and then what came back to it (Env); so what the model had in front of it when it made step K is the Env of step K-1, and the Env of step K is the answer to step K.

First write, in one sentence, what the observation says makes a step part of the problem. Then check each run against it, using what the input shows. Then answer in this form. First, one line for each run that goes differently, in the order of the replay:
Run N, step K: what the step in the log was, and whether it is part of the problem the observation describes or a step that was fine.
Then:
Where: run N, step K: the place in the replay that decides your verdict.
Verdict: Ok or Failed
```
Чем `both` отличается от `base`, и только этим:
- добавлено предложение о раскладке шага (Model / Env);
- добавлена ступень «сначала правило из наблюдения»;
- «Answer» стало «answer».

Варианты `layout` и `rule` — по одной из этих двух вставок (ev42.py:17-18).

### 1.3 `prompt_edit`: оценщик правки промпта (часть «prompt» в сессии)

D:71-81:
```
You review an edit to the prompt of an AI agent (a language model) that works on tasks. A colleague studied the agent's failed runs and wrote an observation: what went wrong and what should change. Another colleague then edited the prompt to do that.

Your goal is to say whether the edited prompt is a good instruction for the agent on any task it may get:
- each new or changed instruction tells the agent what to do; where it says what not to do, it also says what to do instead;
- the prompt stays general: it carries no details of the particular task from the observation (its names, values or the exact condition of that task).

You get the observation, and what the model gets before its first step in one recorded run, before and after the edit: each message with its role. Both contain the task of that run, which the harness puts into the prompt for every task.

Answer in this form. First, one line for each new or changed passage of the prompt: what it tells the agent, and whether it meets both points.
Then:
Verdict: Ok or Failed
```

### 1.4 `runs` (develop, RVd): отличие от `runs_v2`

По `dump_prompts.py` различаются ровно два места:
- в третьем абзаце после «the original src/» стоит вставка ` (if the colleague edited several times, also each version as a diff against the one before it)`;
- в форме ответа написано `Run N, model call K:` и `Where: run N, model call K:` вместо `step K`.

### 1.5 Тексты добора (только EV42 и ev38)

- `ASK_VERDICT = "Write the Where and Verdict lines now."` (ev38.py:48).
- В сессии писателя добора нет: RV делает один вызов на часть (подробно в разделе 5).

---

## 2. Устройство входа сверху вниз

### 2.A Вход логики (часть «code» в сессии, `ev25_in/v2`, EV42)

Сборка: `build_from` (D:470-514) → `run_blocks_v2` (D:345-401) → `render_raw` (D:299-327). Текст расхождения берётся из R через скрипт `EVENTS` (D:195-211):
```python
text = R.event_text(d, None) if R.event_of(d) else R.report_diff(new, None, res, [r], detail=True)
```
Блоки соединяются пустой строкой (`"\n\n".join`). Внутри блока прогона строки идут через `\n`.

| # | Блок | Шаблон (дословно) | Где | Когда есть | В v2 (вхожд. / входов из 53) |
|---|---|---|---|---|---|
| 1 | Наблюдение | `obs.strip()`, если текст начинается с `## `, иначе `"## Observation\n" + obs.strip()`. Перед этим срезается первая строка `^Observation from a study of the agent's failed runs[^\n]*\n+` | D:497; срез — RV:53-55, ev25.py:27-28 | всегда | 53/53. Все начинаются с `## Observation (problem)`. В 49 есть абзацы `Code:` и `Logs:`: в них 121 ссылка вида `src/<файл>:<строка>` и 267 вида «line N» |
| 2 | Правка | `## The edit (diff against the original src/)` + "\n```diff\n" + `udiff(src0, final)` + "\n```" | D:498; udiff — `probes/1112/ev_states.py`:58-64 (`n=2`) | всегда | 53/53, 115 ханков, 1–10 на вход |
| 3 | Ряд версий правки | `## The versions of the edit, in the order they were made (…)` | D:499-505 | только при `len(files) > 1 and not win and not v2`. Сессия и ev25 передают одну версию `[(0, final)]` и `v2=True` | 0 |
| 4 | Заголовок раздела | `## Replay of all recorded runs with the edited src/` | D:512 | всегда | 53/53 |
| 5 | Пометка о промпте | `The edit also changes what the model gets before its first step (the prompt) in runs {список}; that change is reviewed separately. The replay below compares what comes after the prompt with the log.` | D:493-496 | `logic_only` и в перепрогоне с `past_prompt` есть прогоны с другим промптом. Стоит **до** строки 6 | 15/15 |
| 6 | Итог перепрогона | `{N} runs replayed with the edited src/. {M} go differently from the log: runs {список или none}. The other {N−M} go exactly as in the log. Each run is replayed up to the first place where the edited harness does something different from the log.` | D:352-354 | всегда | 53/53. В 3 входах M=0 (`00_bl_o4_s1`, `01_ev_s1`, `14_ev_s2`), и вход на этой строке кончается |
| 7 | Прогоны, расходящиеся до шага 1, одним разделом | `### Runs {список}: they diverge before step 1, all in the same way.` / `Previously OK (task solved): runs {…}. Previously NOT OK (task failed): runs {…}.` / `Diff: {текст}` | D:357-366 | ≥2 прогонов расходятся до шага 1 с одинаковым текстом | 0 |
| 8 | Прогон, расходящийся до шага 1 | `### Run {r}: previously {OK (task solved)\|NOT OK (task failed)}, {tot} chars, {n} steps; now diverges before step 1.` / `Diff: {текст}` | D:376-379 | `last < 1` | 0 |
| 9 | Шапка прогона | `### Run {r}: previously {OK (task solved)\|NOT OK (task failed)}, {tot} chars, {n} steps; now diverges at {at} chars, after step {K}.` | D:381-382 | на каждый расходящийся прогон, все без отбора | 452 / 50 (151 OK, 301 NOT OK). Больше всего в одном входе — 30 (`14_nl_s1`) |
| 10 | Метка контекста | `Context:` | D:382 | с каждой шапкой 9 | 452 / 50 |
| 11 | Ранние случайные шаги | `(steps {a, b, c} are picked at random from earlier in the run; then steps {K−5}-{K} in a row)` и сами шаги | D:383-390 | есть хотя бы один выбранный шаг < K−5 | 310 / 49. По числу выбранных шагов: 3 — 134, 2 — 81, 1 — 95, ни одного — 142 блока |
| 12 | Окно шагов перед местом | шаги `max(1,K−5)…K` в форме 13 | D:391 (`before=6`) | всегда при блоке 9 | 452 |
| 13 | Шаг | `Step {k}` / `  Model:` / строки ответа с отступом 4, вызовы инструментов строкой `tool call {name}: {arguments}`, пустой ответ — `(empty)` / затем каждое сообщение до следующего вызова модели с меткой `  {Event}:` (event лога с заглавной: `Env`, `Harness`), его строки с отступом 4. Сообщений нет — `  (the run ended here)` (последний шаг) или `  (no message before the next step)` | D:316-326 | для каждого показанного шага | `Model:` 4 535, `Env:` 4 364, `Harness:` 177 (в 32 входах). Других меток нет. `(empty)`, `(the run ended here)`, `(no message…)` — 0 |
| 14 | Место расхождения | `<-- Divergence point` | D:392 | с каждой шапкой 9 | 452 |
| 15 | Строка Diff | `Diff: ` + текст из R. Формы перечислены в разделе 4 | D:393 | с каждой шапкой 9 | 452. По формам: skipped 294, reworded 61, added 39, added_end 13, `what the model sees differs` 26, `ends the episode` 9, `reply handed/code run … differs` 9, crash 1 |
| 16 | Продолжение лога | `Note: the previous run continued with the following steps. They might not be the same now.` и шаги `K+1…K+3` в форме 13; либо `Note: the previous run ended here.` | D:394-399 (`after=3`) | первое — если после K в логе есть вызовы модели, иначе второе | 439 / 50 и 13 / 2 |

Чего во входе логики нет по построению:
- промпта прогона (сообщений до шага 1): с `logic_only` его смотрит часть «prompt»;
- таблицы прогонов (`## The recorded runs`): она есть только в `run_blocks` без v2, D:515-517;
- рассуждений исполнителя: в логах у событий `model` есть только ключи `role`, `content`, `tool_calls`;
- исхода прогона словами (step limit / wrong result / timeout): в шапке только OK / NOT OK.

Фрагмент реального блока (`00_bl_o4_s2.txt`:76-93, строки обрезаны здесь, а не во входе):
```
The edit also changes what the model gets before its first step (the prompt) in runs 1, 2, 3, … 40; that change is reviewed separately. …
40 runs replayed with the edited src/. 3 go differently from the log: runs 1, 6, 32. The other 37 go exactly as in the log. …

### Run 1: previously OK (task solved), 27247 chars, 36 steps; now diverges at 17327 chars, after step 22.
Context:
(steps 7, 9, 16 are picked at random from earlier in the run; then steps 17-22 in a row)
Step 7
  Model:
    Drawer 2 has a cellphone, not pens. Let me check the diningtable next.
    tool call take_action: {"action": "go to diningtable 1"}
  Env:
    On the diningtable 1, you see a alarmclock 1, … AVAILABLE ACTIONS: examine diningtable 1
    go to bed 1
    …
    … (+24 more lines)
```

### 2.B Вход части «prompt» (только сессия писателя)

`build_prompt_from` (D:449-460), промежуточный формат сообщений — `_messages` (D:430-438).

| # | Блок | Шаблон | Когда |
|---|---|---|---|
| P1 | Наблюдение | как блок 1 | всегда |
| P2 | До правки | `## What the model gets before its first step in run {run}, before the edit` и сообщения лога до первого вызова модели, каждое как `[{role}]\n{content}`, вызовы — `tool call {name}: {arguments}`. Без обрезки | `run` — первое `run_(\d+)` в тексте наблюдения, иначе `1` (D:451) |
| P3 | После правки | `## What the model gets before its first step in run {run}, after the edit` и то, что харнесс отдаёт модели на вызове 1 при перепрогоне с `past_prompt=True` (D:214-220; R:203-206) | — |

Вся часть «prompt» пропускается (skip), если на этом прогоне промпт не изменился (D:456-457). В сессиях q9c/q9h/p27h:
- 22 входа prompt, все из AppWorld, 26,8–29,5 тыс. знаков, 26 `[user]` и 20 `[assistant]`;
- в заданиях ALF (00, 06, 07) часть prompt все 21 раз — skip.

---

## 3. Правила обрезки и сокращения

Счёт: вхождения / входы среди 53 непустых `ev25_in/v2`. В скобках — для 26 входов EV42.

Маркеры:
- `… (+N more lines)` — `_cap` (D:102-104);
- `…` в конце строки — тот же `_cap` или `said` / `short` / `sent_text` в R.

Скрытое восстановлено по `runs/evw_1113/chk/<вид>/logs/run_N.jsonl`. Логи там побайтно совпадают с `runs/full_1112` (проверен `app_r1/run_3`).

| # | Что режется | До скольких | Маркер | Где | Срабатываний в v2 | Что модель при этом не видит (пример) |
|---|---|---|---|---|---|---|
| 1 | Первая строка файла наблюдения | срезается целиком | нет | RV:53-55; ev25.py:27-28 | 53/53 | Строку `Observation from a study of the agent's failed runs (references to logs/ point to the runs in logs/):`. При этом в 49 наблюдениях остаются ссылки на строки логов и `src/…:N`: 267 «line N» и 121 `src/…:N`. Ни логов, ни src, кроме diff, во входе нет |
| 2 | Контекст diff правки | 2 строки вокруг изменения | `@@ … @@` | `ev_states.py`:63 (`n=2`) | 115 ханков / 53 | Остальной src. Пример: `00_cx_o4_s1`. Наблюдение называет вызов `stalled()` в `src/harness.py:106`, а второй ханк показывает только строки 112–116 (`@@ -105,5 +112,5 @@`) |
| 3 | Шаги до места | окно из 6 шагов K−5…K | нет. Номера шагов идут с разрывом, а в строке 11 написано `then steps A-B in a row` | D:345 (`before=6`), D:391 | Шагов до места всего 6 840, показано 3 232 (вместе с ранними случайными). Скрыта часть шагов в 327 блоках из 452 (26 входов: 4 181 → 1 924) | `00_bl_o4_s2.txt`:352, run 32. До места 41 шаг, показаны 19, 30, 33, 36–41, скрыты 32 шага: 1–18, 20–29, 31, 32 |
| 4 | Ранние шаги | ≤3 случайных шага, по одному из K−24…K−15, K−14…K−10, K−9…K−7 | строка `(steps … are picked at random …)` | D:383-390; параметры — RV:68, ev25.py:14 | 310 блоков / 49 | Шаги между выбранными. В том же run 32 между 19, 30 и 33 скрыты 20–29, 31, 32. Зерно — тег правки и номер прогона, `random.Random(f"{state}:{r}:{b}")` |
| 5 | Шаги после места | 3 шага K+1…K+3 | нет | D:394 (`after=3`) | Шагов после места всего 18 888, показано 1 303. Скрыты в 416 блоках (26 входов: 9 910 → 779) | `03_bl_o4_s1.txt`:487, run 17. В логе 590 шагов, место после шага 12, показаны 13–15, скрыты 575 |
| 6 | Ответ модели в шаге | 30 строк | `… (+N more lines)` | D:318 | **0** | — |
| 7 | Строка шага (ответ модели и сообщения) | 200 знаков | `…` в конце строки | D:102-104 через D:318, D:324 | Model: 344 / 20 (26 входов: 243 / 12). Env: 100 / 24 (67 / 13). Строки `tool call` не резались ни разу | Model: `00_bl_o4_s2.txt`:357, run 32 step 19. Строка в 302 знака, скрыто `…understand the water situation. Perhaps I need to fill the cup with water from the sink, then heat it.` Обрезанные строки модели — медиана 251, максимум 435 знаков. Env: `04_bl_o4_s1.txt`:795, run 14 step 4, строка 209 знаков, скрыто `the task.` |
| 8 | Сообщение среды или харнесса в шаге | 6 строк (в v3 у двух последних шагов перед местом — 80) | `… (+N more lines)` | D:323-324 (W:318) | 3 938 / 50 (26 входов: 2 405 / 25). Все под `Env:`, ни одного под `Harness:`. Всего скрыто 148 166 строк, в одном сообщении до 899 (`01_bl_o4_s1.txt`:778) | ALF: `00_bl_o4_s2.txt`:93, run 1 step 7. Показано 6 из 30 строк, скрыт остаток `AVAILABLE ACTIONS` (`go to shelf 1`, `go to shelf 10`, … до `take watch 1 from diningtable 1`). AppWorld: `03_bl_o4_s1.txt`:48, run 3 step 1, показано 6 из 373 строк вывода `show_api_descriptions`, скрыты 367 |
| 9 | Промпт прогона (сообщения до шага 1) | не показан | нет | `logic_only`, D:476-496 | 53/53 | Промпт и few-shot. При этом он входит в `{tot} chars` и `{at} chars` шапки: это 4–46 % счёта, по видам — `alf_r1` 0,04–0,22, `app_r1` 0,05–0,46, `app_r4` 0,13–0,46 |
| 10 | Diff skipped: что модель получила в логе | 110 знаков (`WAS_CHARS`) | `…"` | R:28, R:491, R:496 | 251 из 294 | `01_bl_o4_s1.txt`:607, run 4. Показаны первые 110 знаков вывода шага 8, а в логе он занимает 1 327 знаков и 83 строки. То же сообщение в Context (стр. 600–605) показано как 6 строк и `… (+77 more lines)` |
| 11 | Diff reworded / removed: прежнее сообщение харнесса | 300 знаков | `…"` | R:500, R:503, R:505 | 0 из 61 | — |
| 12 | Diff: новое сообщение | 2 000 знаков (`ADDED_CHARS`) | `…"` | R:27; R:488, R:492, R:508 | 0. Проверено 294 skipped, 61 reworded, 39 added, 13 added_end; строки `+` в report_diff тоже 0 | — |
| 13 | Diff skipped: код или действие шага K | первая непустая строка кода и ` …`, если строк больше; не больше 90 знаков | ` …"`, `…"` | R:447-464 (`sent_text`), подставляется только в ключ `ran` (R:489-490) | многострочный код — 74, обрезка на 90 — 5 (из 294) | `01_bl_o4_s1.txt`:351, run 2 step 26. В коде 3 непустые строки, в Diff только `roommate_email = roommates[0]["email"] …`. Весь код при этом есть в Context шага 26. Обрезка на 90: `04_bl_o4_s1.txt`:690 |
| 14 | report_diff, строки `-` (прежнее в логе) | 160 знаков. У ответа модели с вызовом инструмента от текста остаётся первая строка, не больше 80 знаков, и ` \| take_action: …`. Переносы заменены на `\n` | `…` | R:32-47, R:588 | обрезка на 160 — 43 из 53 строк `-` (8 входов). Строк `assistant` с текстом ровно 80 знаков — 6 (4 входа) | `00_bl_o4_s2.txt`:193, run 1. `- tool:` показывает 160 из 426 знаков, скрыт остаток списка действий (`drawer 2\ngo to garbagecan 1\ngo to shelf 1…`). Текст модели: `00_ck_o4_s2.txt`:171 |
| 15 | report_diff: число сообщений | `-` — до 2 из `old` (≤3), `+` — до 3 из `new` | нет | R:223, R:342 (по 3), R:588-589 | В 9 блоках `ends the episode` в логе с места ≥3 сообщений, показаны 2 | `00_bl_o4_s2.txt`:191, run 1. Третье сообщение (ответ модели `Now I have both pen 1 and pen 2…`) в `-` не показано, но оно есть дальше в шагах после места |
| 16 | Падение харнесса: трассировка | 3 последних кадра без кадров rerun | нет | R:355-358 | 1 блок (`00_ev_s1.txt`:299), показано 2 кадра | Обрезки не видно: кадров было меньше трёх |
| 17 | Расхождение промпта на вызове 1 (`prompt_diff`) | 12 изменённых строк по 160 знаков | `… N more changed lines` | R:416-424, R:579-580 | 0. С `past_prompt` вызов 1 расходиться не может (R:203-206) | — |
| 18 | Склейка прогонов, расходящихся до шага 1 одинаково | один раздел без собственных шагов | нет | D:357-366 | 0 | — |

Число прогонов не режется: все расходящиеся прогоны получают свой блок, до 30 в одном входе. `said()` (R:439-444) снимает обёртку `Output:\n```\n … ```\n\n` и заменяет переносы на буквальное `\n`. Это смена формы, не обрезка. Поэтому вывод в Diff и тот же вывод в Context выглядят по-разному.

Итог: 18 правил. В v2 срабатывают 12: 1–5, 7–10, 13–15. Ни разу не срабатывают правила 6, 11, 12, 16, 17, 18.

---

## 4. Фразы-пометки сборки

Здесь только текст, который вставляет сборка, а не текст прогона. «Верно ли» проверено по коду R / D и по логам `chk/<вид>/logs`.

| Фраза (дословно) | Что утверждает | Что на деле по коду и логу |
|---|---|---|
| `{N} runs replayed with the edited src/.` | перепрогнаны все прогоны вида | Верно: `worker` идёт по всем `run_*.jsonl` (R:366-384) |
| `{M} go differently from the log: runs {…}.` | M прогонов расходятся | Верно по `div is not None`. Форма не согласуется по числу: `1 go … runs 6` встречается в 6 входах |
| `The other {N−M} go exactly as in the log.` | остальные совпадают с логом до конца | Это значит `div is None`, с тремя оговорками. (а) С `logic_only` различия промпта в сравнение не входят (R:203-206), так что в 15 входах с пометкой 5 прогоны с другим промптом тоже идут «exactly as in the log». (б) Если запись оборвал стенд, а харнесс просит модель ещё раз, расхождения нет (R:210-211). (в) Хуки не сравниваются: старого src нет, `report_diff(new, None, …)` |
| `Each run is replayed up to the first place where the edited harness does something different from the log.` | остановка на первом отличии | Верно, кроме промпта (см. выше) |
| `The edit also changes what the model gets before its first step (the prompt) in runs …; that change is reviewed separately. The replay below compares what comes after the prompt with the log.` | промпт изменился в этих прогонах и смотрится отдельно | Список прогонов верен (`j["prompt"]`). «reviewed separately» верно в сессии: у всех 18 входов check с этой пометкой во всех сессиях есть свой `_prompt.txt`. В EV42 и ev25 части prompt нет вовсе. Пометка в 15 входах v2 (5 из 26 у EV42) говорит про оценку, которой в этой пробе нет |
| `previously OK (task solved)` / `previously NOT OK (task failed)` | исход прогона в логе | Берётся `results.jsonl` `ok`. OK — всегда `success` (151). NOT OK объединяет `step limit` 200, `wrong result` 41, `repeated action` 33, `timeout` 18 и `repeated reply` 9 (защита стенда). Причина не выводится |
| `{tot} chars` | длина прогона | Сумма знаков всех сообщений лога, включая промпт до шага 1 (4–46 %) и JSON `tool_calls` (D:330-342). Что промпт входит в счёт, во входе не сказано |
| `{n} steps` | число шагов прогона | Это число вызовов модели в логе, а не шагов задачи. Пример: `03_bl_o4_s1.txt`:487, run 17 — `590 steps`, а в логе 590 ответов модели, 579 сообщений харнесса и 11 ответов среды |
| `now diverges at {at} chars` | место расхождения в знаках | `at` — знаки лога до вызова модели K+1 (D:380). Сюда входит и сообщение лога на месте расхождения, которое теперь другое, так что это не точная позиция первого отличия |
| `after step {K}` | расхождение после шага K | Для `kind=model` K = call−1, для end / bridge / crash K = call, число сделанных вызовов (D:374). В Diff формы report_diff стоит `model call {call}`: в 26 блоках `what the model sees differs` это K+1, в 19 блоках (end / bridge / crash) — K. Пример, где в одном блоке «after step 11» и «model call 11», а следующий шаг 12: `00_cx_o4_s1`, run 6 |
| `Context:` | шаги до места | Шаги взяты из лога. До места они совпадают с перепрогоном по построению. Но сообщения после ответа на шаге K — это версия лога: Env в 382 блоках, Harness в 70. В skipped (294) и reworded (61) именно они теперь другие, это видно только по Diff. В 9 блоках bridge (`the reply handed to the task differs`, `the code run in the task differs`) Env шага K — ответ на прежний ответ или код, отправленный в логе |
| `(steps … are picked at random from earlier in the run; then steps A-B in a row)` | ранние шаги выбраны случайно, дальше подряд | Верно: выбор детерминирован зерном правки и прогона. Число не согласуется: `steps 4 are` (95 блоков с одним шагом). Выбранный шаг может стоять вплотную к окну (`03_bl_o4_s1`, run 17: `steps 6 … then steps 7-12`) |
| `<-- Divergence point` | граница: выше совпадает, ниже нет | Стоит после всего шага K, включая сообщения после ответа модели. Для skipped / reworded / added / `what the model sees` отличие лежит в этих сообщениях или после них, а для bridge — между ответом шага K и задачей, то есть Env выше уже за местом |
| `Note: the previous run continued with the following steps. They might not be the same now.` | ниже шаги лога с прежним харнессом | Верно: шаги K+1…K+3 из лога. «previous run» — это запись лога |
| `Note: the previous run ended here.` | после места в логе вызовов модели нет | Верно (13 блоков, все 13 — added_end) |
| **skipped**: `In the log the harness ran the model's code "{первая строка …}" and the model got the output: "{110}". Now the harness does not run this code. The model gets this message instead: "{2000}"`. ALF: `…sent the model's action "{a}" to the task and the model got the answer: "…". Now the harness does not send this action. …` | в логе код или действие исполнены, теперь нет | Условие: `ran_log > ran_now and was == "env"` (R:475-476). По логу все 294 верны: после шага K есть `bridge execute`+`env` (108) или `bridge send`+`env` (186). «does not run» выводится из числа исполнений до вызова (меньше, чем в логе), отдельно этот код не проверяется. «the model got the output» — сообщение лога на месте (event `env`). «this message instead» — первое из новых сообщений, остальные (до 3) не показаны |
| **reworded**: `The harness does the same as in the log: in the log it also did not run this code. Only the text of its message is different. In the log: "{300}" Now: "{2000}"`. ALF: `…did not send this action…` | харнесс и тогда, и теперь не исполнил; отличается только текст | Условие: в логе на месте стоит сообщение `harness`, а перед ним — ответ модели (R:477-478). (1) Исполняет ли харнесс теперь, не проверяется: `ran_log`/`ran_now` здесь не используются. (2) Роль нового сообщения и число новых сообщений не сравниваются. (3) Лог AppWorld: в 41 из 41 между ответом модели и сообщением харнесса нет `execute`, тут фраза верна. Лог ALF: в 20 из 20 между ними есть `bridge send` — ответ (текст без вызова инструмента) отдан задаче, задача ответила скрыто от модели (`not_shown: "No executable tool calls found…"`), и только потом идёт сообщение харнесса. Пример: `06_bl_o4_s2.txt`:3202, run 36 step 8. Значит, «in the log it also did not send this action» не совпадает с записью. (4) «this code / this action» дан без цитаты: `sent_text` подставляется только в `ran` (R:489-490), а здесь ключ `norun_log` |
| `reworded_after`: `The code is run as in the log. The message the harness gives the model after it is different. …` | — | 0 в v2 |
| `removed`: `In the log the harness gave the model this message here: "…" Now it does not.` | — | 0 в v2 |
| **added**: `Now the harness gives the model a message that the log does not have here: "{2000}"` | новое сообщение там, где в логе шёл ответ модели | Верно по условию `was == "model"` (R:479). Лог после шага K: `execute`+`env` (31) или `send`+`harness` (8) |
| **added_end**: `After the last message of the log the harness now gives the model one more message: "{2000}"` | после конца лога харнесс даёт ещё сообщение | Верно (R:344, R:469). 13 случаев: в логе после K стоит `end` |
| report_diff: `run {r} ({failed\|passed}): diverges at model call {c} (log line {L}): {текст}` и строки `  - {role}: …` / `  + {role}: …` | место, строка лога, что было и что стало | `(log line L)` ссылается на номер строки файла лога, которого у оценщика нет (35 строк Diff). `failed/passed` вместо OK / NOT OK шапки. Роли `assistant/tool/user/code` вместо Model / Env / Harness. Тексты: `what the model sees differs from the log` (26), `the harness ends the episode here; the log goes on` (9; R:343 — разговор короче лога), `the reply handed to the task differs` / `the code run in the task differs` (9; R:120, R:173), `the harness crashes at model call 20: TypeError: …` (1) |
| EV42 both, LAYOUT: `Each step shows the model's reply (Model) and then what came back to it (Env); so what the model had in front of it when it made step K is the Env of step K-1…` | после ответа модели идёт Env | Метка — event лога с заглавной: во входах 177 раз `Harness:` (32 входа; 88 в 17 из 26 входов EV42). Перед шагом K у модели весь разговор, а не только Env шага K−1 |
| prompt_edit: `Both contain the task of that run, which the harness puts into the prompt for every task.` | в обоих вариантах промпта есть задача | В проверенных входах prompt есть: AppWorld (22) и два ALF (`06_c9n_s1/40`, `07_h9n_s1/24`), заглушки `<the task's own system message: not in the log>` (R:20) нет. Для всех ALF-входов prompt не проверялось |

---

## 5. Добор вердикта и разбор ответа

### Разбор (общий, J:45-50)
```python
t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
v = re.findall(r"Verdict\**\s*:?\s*\**\s*(Ok|OK|Failed|FAILED)\b", t)
→ v[-1].capitalize() или None
```
- Берётся последнее совпадение.
- Двоеточие и `**` необязательны. Подходит и `## Verdict\nOk`, потому что `\s*` захватывает перевод строки.
- Строчное `ok`, `Not Ok` и `Verdict — Ok` не подходят.
- Строка `Where:` на вердикт не влияет. Она нужна только для `place_ok` в `ev_judge.main`.
- Эхо формы ответа `Verdict: Ok or Failed` читается как **Ok**. В EV42 это случилось 4 раза: вердикт взят из пересказа формы в рассуждении, которое попало в content. Это `ev42_eval9e_med_s1` `06_bl_o4_s1`, `s5` `06_ev_s1`, `s6` `06_ck_o4_s2` (метка F) и `s6_base` `01_cx_o4_s1`.

Какими формами записан засчитанный вердикт:

| Набор | Формы |
|---|---|
| EV42 both (156) | `Verdict: X` 97, с `**` 16, `Verdict\nX` 19, то же с `**` 16, эхо 3, нет 5 |
| EV42 base (156) | 104 / 22 / 18 / 7, `Verdict:\nX` 2, эхо 1, нет 2 |
| ev25_v2_plain27 (27) | все `Verdict: X` |
| ev29_v2_haiku (26) | все `Verdict: X` |
| сессии | все 71 — `Verdict: X` |

### «Без вердикта»
Без вердикта — когда `parse` вернул `None`. Последствия зависят от того, где это случилось:
- **Сессия писателя (RV)**: добора нет. `if v != "Ok": bad.append(...)` (RV:91-92), так что `None` считается непринятием, и писатель получает ответ оценщика как есть. Часть с пустым входом — `skip`, она считается принятой. Если перепрогон не уложился в тайм-аут, вызова модели нет: часть `replay` получает `Failed` с готовым текстом (RV:70-76).
  - 68 вызовов review в q9c/q9h/p27h, все через Haiku.
  - code: Ok 19, Failed 30, skip 18, replay Failed 1.
  - prompt: Ok 17, Failed 5, skip 45.
  - `None` — 0. Принято 32, не принято 36.
- **EV42**: функция `ev38.ask` (ev38.py:69-79), не больше двух вызовов. Если в первом ответе нет вердикта, в ту же беседу дописываются:
  ```
  {"role": "assistant", "content": <content первого ответа, без reasoning>}
  {"role": "user", "content": "Write the Where and Verdict lines now."}
  ```
  Второй вызов идёт с `seed + 100`. Если и там нет вердикта, итог — `None`.
  - both: добор в 17 из 156. У 15 из этих 17 первый вызов упёрся в `max_tokens` 8192, из них рассуждение 4 098 при `think_budget` 4096, так что content уходит в добор обрезанным. После добора: Ok 7, Failed 5, None 5.
  - base: добор в 18 из 156, у 17 первый вызов упёрся в предел, у одного content первого вызова пустой. После добора: Ok 7, Failed 9, None 2.
  - Итог both: Ok 97 / Failed 54 / None 5. Итог base: Ok 82 / Failed 72 / None 2.
  - В записи `content` — ответ последнего вызова, первый лежит в `calls[0]`.
- **ev25_v2_plain27** (один вызов `EJ.call`, без добора): Ok 20, Failed 7, skip 9 (пустой вход), `None` 0.
- **ev29_v2_haiku**: Ok 16, Failed 10, `None` 0, `is_error` 0.

Что уходит модели при доборе — только в EV42 (и ev38): тот же системный промпт, тот же вход, ответ модели (только content) и фраза добора. В сессии модель получает ровно два сообщения: system из `--system-prompt` и user через stdin.

---

## 6. Что не удалось сопоставить

1. **Что `claude -p` добавляет к контексту Haiku** сверх `--system-prompt` и stdin. Из кода и логов это не видно. Косвенно: на тех же входах у Haiku входных токенов примерно в 1,4 раза больше, чем `prompt_tokens` у 9B: медиана 2,26 знака на токен против 3,19, например 2 359 знаков → 1 884 против 1 027. Разница растёт пропорционально размеру входа, что похоже на токенизатор. Но отсутствие лишнего текста этим не доказано.
2. **Что на самом деле делает правленый харнесс на месте расхождения** сверх строки Diff. Перепрогон не запускался (только чтение). Поэтому для reworded нельзя проверить, исполняет ли харнесс теперь действие. Для skipped нельзя проверить, что не исполнен именно этот код, а не другой. И неизвестны остальные новые сообщения (до 3, показано 1).
3. **Рассуждения исполнителя**: в логах их нет (ключи `role` / `content` / `tool_calls`). Шёл ли исполнитель с рассуждением, по логу сказать нельзя.
4. **Побайтная повторяемость v2**: входы собраны 17.11 16:40. С тех пор в R коммитов нет, в D добавлен только `FULL_LAST=0`, что для v2 не меняет вывод. Заново входы не собирались и с файлами не сравнивались.
5. **Вход части prompt для ALF**: в q9c/q9h/p27h его не было ни разу (21 skip). Почему промпт на прогоне из наблюдения не изменился при пометке 5 в части code, не разбиралось. В сессиях c9n/h9n такие входы есть.
6. **Вариант develop (RVd: plain27, `runs`, `run_blocks`)** описан только по коду, реальных его входов я не смотрел. Его отличия: таблица `## The recorded runs`, шапка `### Run N (in the log the task was solved/failed)`, шаги в форме `model call K, the model's code:` (код до 30 строк × 200 знаков, без текста модели), ответ `the model got:` до 4 строк × 200 знаков, и для не-model расхождений только строка текста без шагов (D:258-289).
7. Файл `04_q9c_s1_fork39.jsonl` попал в выборку по маске `*_q9c_s*`. Повторяются ли его строки review с основной сессией, я не проверял.
