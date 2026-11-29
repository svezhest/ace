# Писатель: всё, что обвязка показывает модели

Опись для ревью глазами. Код — `nrhsi-wc/nrhsi/editor/` (ветка feature/writer-think-history, 87118a4) плюс общие части `nrhsi-wc/nrhsi/researcher/` (sandbox.py, check.py, notes.py, model.py, policy.py, cfg.py). Все ссылки «файл:строка» ниже даны от `nrhsi-wc/nrhsi/`. Логи — `nrhsi/runs/evw_1113/logs/*_{q9c,q9h,h9t,h9n,p27h}_s*.jsonl` без `fork`: **60 сессий** (q9c 10, q9h 10, h9t 10, h9n 10, p27h 20). Все числа посчитаны скриптами из `surface/writer_scripts/` (`count.py` → `count.json`, `gen_table.py`, `review_refs.py`, `reviews.py`, `extra.py`, `obs_refs.py`, `meta_survey.py`).

**Версия кода у серий.** q9c, q9h, p27h шли 19–21.11 на коде, где тексты для модели совпадают с HEAD 87118a4. h9t, h9n шли 18.11 на 472973a: между ним и HEAD изменились только учёт токенов (`editor/turn.py:35-48`), история рассуждения (`turn.py:59-61`), поля meta и выборка (`researcher/model.py:14`, `policy.py:64`). Тексты для модели в этих коммитах не менялись. Системный промпт и схемы инструментов во всех 60 meta побайтно одни и те же, и они равны рендеру `prompt.system()` и `schema.TOOLS` на HEAD (сверено импортом).

## 1. Действующие числа

| Параметр | q9c | q9h | h9t | h9n | p27h | Откуда |
|---|---|---|---|---|---|---|
| профиль стенда | think9c | think9h | thinking | default | plain27tc ×17, plain27ta ×2, plain27t ×1 | `--stand`; stands/*.json → `researcher/policy.py:49-66` |
| модель | ornith15-9b (mlx 8bit) | то же | то же | то же | qwen38-27b (oQ4e) | профиль |
| окно `ctx` | 131 072 | 131 072 | 131 072 | 131 072 | 98 304 | QWEN_MAX_CONTEXT живого воркера → `F.CTX` (`policy.py:58-60`) |
| `max_gen` (max_tokens) | 8192 | 8192 | 20 480 | 4096 | 8192 | профиль agent.max_tokens (`policy.py:63`) |
| рассуждение | вкл. (шлюз 8081) | вкл. | вкл. | выкл. | выкл. | профиль agent.thinking → `enable_thinking` (`researcher/model.py:16-17`) |
| бюджет рассуждения на ход | 4096 | 4096 | 16 384 (из профиля; в meta ключа нет — старый код) | — | — | профиль → `thinking_budget` (`model.py:18-19`) |
| прошлое рассуждение в истории | нет | **да** (`reasoning_content`) | нет (кода ещё не было) | — | нет | профиль think_history → `turn.py:59-61` |
| temperature | 0.6 | 0.6 | 0.6 | 0.6 | 0.6 | профиль |
| top_p / top_k / min_p / presence | 0.95 / 20 / 0 / 0 | 0.95 / 20 / 0 / 0 | не передаются | не передаются | не передаются (`{}`) | профиль sampling (`model.py:14`) |
| `hard_at` (вход в финальные ходы по оценке промпта) | 55 000 | 55 000 | 55 000 | 55 000 | 55 000 | `min(HARD_AT=55000, ctx − max_gen − 7500)` — `editor/session.py:12-16`, `editor/cfg.py:23`; второй член: 115 380 / 115 380 / 103 092 / 119 476 / 82 612 |
| физический предел (обрыв без финальных ходов) | 121 380 | 121 380 | 109 092 | 125 476 | 88 612 | `ctx − max_gen − 1500`, `session.py:33` |
| наибольший промпт в серии (доля окна) | 46 % | 49 % | 45 % | 50 % | 63 % | `count.json: max_prompt` |
| `bash_limit` | 100 | 100 | 100 | 100 | 100 | `editor/cfg.py:20`; модели не называется |
| `step_budget` (все вызовы) | 200 | 200 | 200 | 200 | 200 | `editor/cfg.py:21` |
| `final_turns` | 3 | 3 | 3 | 3 | 3 | `editor/cfg.py:22` |
| ответов без вызова до обрыва | 6 | 6 | 6 | 6 | 6 | `MAX_NO_CALL`, `editor/cfg.py:27` |
| `out_chars` (обрезка вывода bash) | 8000 | 8000 | 8000 | 8000 | 8000 | `researcher/cfg.py:44` |
| таймаут команды / длина команды / потолок stdout | 20 с / 8000 симв. / 200 000 байт | то же | то же | то же | то же | `researcher/cfg.py:45, 58, 46` |
| показ правки: контекст / максимум строк | 2 / 80 | то же | то же | то же | то же | `editor/cfg.py:28-29` |
| оценщик на check | Haiku 5.5, `claude -p --effort high`, две части: `runs_v2` (код), `prompt_edit` (промпт) | то же | то же | то же | то же | `editor/review.py:20, 29, 67-69`; промпты — `probes/1112/ev_input.py` |
| предел вердиктов `ROUNDS` | 30 | 30 | 30 | 30 | 30 | `editor/review.py:50`; модели не называется; наибольшее число вердиктов за сессию — 13 (h9t) |
| оценка токенов текста | `len/3 + 8` (+10 на сообщение) | | | | | `researcher/model.py:35-36`, `editor/state.py:34`, `turn.py:96` |

Набор инструментов: bash, edit, check. В финальных ходах в запрос идёт только edit и check: bash убран из списка (`editor/state.py:37-39`). Политика песочницы: `final`, плюс RUNS_TOOL=False и SCRATCH=False (`editor/cfg.py:8`). Отсюда PYTHON=True, в белом списке 43 программы с python3 и без runs, и писать нельзя никуда.

## 2. Системный промпт и описания инструментов (как в meta)

Где собирается: текст — `editor/prompt.py:5-36`, подстановки — `editor/prompt.py:39-42`. `PROGRAMS` заменяется на `sorted(F.ALLOWED)`, это 43 программы. `PYTHON_LINE` берётся из `researcher/prompt.py:126`. Замены `OUT_CHARS`, `BASH_LIMIT` и `FINAL_TURNS` холостые: в тексте этих слов больше нет. Схемы — `editor/schema.py:3-20`, в финальных ходах `TOOLS[1:]`. В meta записан полный список.

### 2.1 system (дословно)

```text
You are working in a copy of a repository that holds the harness of an AI agent: the prompts and the code that run the agent on tasks. README.md describes the layout; the harness is in src/. This directory is everything there is to read: the agent's recorded runs are in logs/; the benchmark is not here.

The agent's failed runs were studied by a colleague; their observations are in the first message. The runs are in logs/: trust your colleague initially; if you are confused, you may check the logs.

Your goal: change src/ so that the agent fails fewer tasks. Each observation that points to a weakness of the harness is a candidate for a change. An observation may also be inaccurate, or point to something the harness cannot change; what it says about src/ you can check by reading src/. The same harness runs on every task the agent gets, so aim for changes that help on tasks in general. A change may be to a prompt or to the code.

# Tools
- bash(command): a read-only shell in the working directory. Programs: :, [, [[, awk, basename, break, cat, cd, column, comm, command, continue, cut, diff, dirname, echo, expr, false, find, grep, head, jq, ls, nl, od, paste, printf, pwd, python3, read, rev, sed, seq, sort, tail, test, tr, true, uniq, wc, which, xargs, xxd. Pipes, ';', '&&', '||', $(...), for/while loops and if work. Nothing can be written with it. Long output is truncated, so read big files in parts (sed -n '40,90p' FILE, head, tail) and search with grep -n.
- The shell is bash 3.2 with macOS/BSD utilities: GNU-only options are missing (use grep -E, not grep -P; no find -printf).
- python3 is available (standard library; no network, nothing can be written).
- edit(path, old_string, new_string): replace old_string with new_string in the file at path, a file in src/ (src/bridge.py is not part of the harness, see README.md). old_string must be copied exactly from the file as it is now, spaces and line breaks included, and occur in it exactly once; include enough of the neighbouring lines to make it unique. To add text, put an existing neighbouring line in old_string and repeat it in new_string together with the addition. To write into an empty file or to create a new file in src/, give an empty old_string. Each edit is applied at once and you see the changed lines; an edit that cannot be applied leaves the file as it was and tells you why.
- check(): a reviewer checks your current change against the observation: it replays the recorded runs on the changed src/ and reads what the model gets before its first step. This is how you test a change: call check as soon as you have one, and again after each fix. If the reviewer answers Ok, the session ends with your change. Otherwise you get the reviewer's answer: change src/ where it points, then call check again. A check with src/ unchanged (no change at all, or none since the last check) ends the session with src/ as it is.

# How to work
- Read the part of src/ a change touches before you edit it, and keep intact what the rest of the harness relies on.
- Read the changed lines together with the code that calls or uses them.
- A prompt is an instruction to the agent on every task it gets. When you change one, write each instruction as what the agent should do (where something should not be done, also say what to do instead), and keep it general: the names, values and exact condition of the task in an observation stay out of it.

# Example
A session on another harness. The observation: "In run 3 a command printed more output than the harness passes on; the harness cut it without saying so, and the model took the cut output for the whole output (logs/run_3.jsonl:41)."

bash(command="grep -n 'MAX_OUT' -A 3 src/tools.py")
-> 12:MAX_OUT = 4000
   48:    return out[:MAX_OUT]
edit(path="src/tools.py", old_string="    return out[:MAX_OUT]", new_string="    return out[:MAX_OUT] + '\n[the output may be cut]'")
check()
-> The reviewer checked your change against the observation. It does not accept it yet.
   Run 2, step 4: the output was 300 characters, complete, and the model now gets "[the output may be cut]" after it. The change also touches steps where nothing was cut.
bash(command="sed -n '40,50p' src/tools.py")
edit(path="src/tools.py", old_string="    return out[:MAX_OUT] + '\n[the output may be cut]'", new_string="    if len(out) > MAX_OUT:
        return out[:MAX_OUT] + f'\n[output cut: {len(out)} characters, the first {MAX_OUT} shown]'
    return out")
check()
-> Ok: the session ends.
```

### 2.2 tool_schemas (дословно)

```json
[
 {
  "type": "function",
  "function": {
   "name": "bash",
   "description": "Run a read-only shell command in the working directory. Pipes, ';', '&&', '||', $(...), for/while loops and if work; nothing can be written. Long output is truncated: use grep -n, sed -n 'a,bp', head, tail.",
   "parameters": {
    "type": "object",
    "properties": {
     "command": {
      "type": "string",
      "description": "The command line"
     }
    },
    "required": [
     "command"
    ]
   }
  }
 },
 {
  "type": "function",
  "function": {
   "name": "edit",
   "description": "Replace old_string with new_string in a file in src/. old_string must match the file's current text exactly (spaces, line breaks) and occur in it exactly once; an empty old_string writes into an empty file or creates a new one.",
   "parameters": {
    "type": "object",
    "properties": {
     "path": {
      "type": "string",
      "description": "The file to change, e.g. src/FILE"
     },
     "old_string": {
      "type": "string",
      "description": "Exact text from the file to replace"
     },
     "new_string": {
      "type": "string",
      "description": "The text to put in its place"
     }
    },
    "required": [
     "path",
     "old_string",
     "new_string"
    ]
   }
  }
 },
 {
  "type": "function",
  "function": {
   "name": "check",
   "description": "The reviewer checks your current change: Ok ends the session; otherwise you get the reviewer's answer.",
   "parameters": {
    "type": "object",
    "properties": {}
   }
  }
 }
]
```

### 2.3 Что промпт утверждает и как это соотносится с кодом при нынешних числах

- «Long output is truncated». Порог 8000 символов не назван. Обрезка сопровождается пометкой, где сказано, сколько показано (B8–B11).
- «Programs: …». Перечислены 43 программы, ровно белый список (`researcher/cfg.py:49-53` + python3).
- «python3 is available (standard library; no network, nothing can be written)». Верно: запись и сеть закрыты песочницей (`researcher/sandbox.py:71-89`).
- «This directory is everything there is to read: the agent's recorded runs are in logs/». В logs/ копии лежит подмножество прогонов вида: alf_r1 и alf_r4chk — 29 из 40, app_r1 — 8 из 19, app_r4 — 9 из 20. alf_n4 и app_n2 полные. Оценщик перепроигрывает полный вид (`runs/full_1112`), поэтому 36 из 81 показанных отказов называют прогоны, которых у писателя нет (C3, `review_refs.py`).
- «check(): … it replays the recorded runs on the changed src/ and reads what the model gets before its first step». Это соответствует двум частям оценки (`editor/review.py:67-69`). Части, которую правка не задевает, нет: ей ставится `skip`.
- «If the reviewer answers Ok, the session ends with your change». Верно: 41 раз. В ответ приходит «Finished.» (C1).
- «A check with src/ unchanged (no change at all, or none since the last check) ends the session with src/ as it is». Верно, но «since the last check» на деле означает «с последнего вердикта». В 3 из 4 таких концов последним был вердикт, пришедший сам в «The turns ran out…» (F5), а не вызов check.
- Пример в конце промпта: на Ok показан ответ `-> Ok: the session ends.`, а настоящий ответ на Ok — `Finished.` (`editor/review.py:94`). Показанный отказ начинается настоящей первой строкой C2, но сразу за ней идёт текст оценщика. В настоящем ответе между ними стоит строка «The reviewer's answer on the change to the code of the harness, with the recorded runs replayed on it:» (C3), а в конце — «Change src/ with edit where the reviewer points, then call check again.» (C6).
- Лимиты (100 bash, 200 вызовов, контекст, 3 финальных хода) в промпте не названы. Модель узнаёт о них только из заметок F1, F2 и F5.
- «edit(…): Each edit is applied at once and you see the changed lines; an edit that cannot be applied leaves the file as it was and tells you why». Верно (E1–E18). Проверок после правки нет: `edit_checks` возвращает пустую строку (E19).
- Описание check в схеме: «Ok ends the session; otherwise you get the reviewer's answer». Кроме этих двух исходов есть ещё два. На check без изменений приходит «Finished.», и сессия кончается. При сбое CLI оценщика приходит «Error: RuntimeError: …» (T5, 10 раз).

## 3. Все тексты, которые обвязка может вставить в разговор

Порядок — по ходу сессии: начало → ход → bash → edit → check → финальные ходы. Столбец «Пришло» показывает, сколько раз текст попал модели (сообщений или ответов) и в скольких сессиях, всего и по сериям. Регулярные выражения для поиска — в `templates.py`. Статус «действует» стоит только при ненулевом счёте в логах. Ответ check, вложенный в заметку F5, засчитан как F5, а не как C2–C6.

| № | Текст (шаблон, дословно) | Когда появляется | Где в коде | Пришло: вхожд./сессий | Статус | Что утверждает модели, верно ли |
|---|---|---|---|---|---|---|
| S1 | `(системный промпт целиком — раздел 2)` | всегда, первое сообщение system | editor/prompt.py:5-36; подстановки editor/prompt.py:39-42 | **60/60** (q9c 10/10, q9h 10/10, h9t 10/10, h9n 10/10, p27h 20/20) | действует | Разбор по фразам — раздел 2. |
| S2 | `(описания инструментов bash, edit, check — раздел 2)` | всегда; в финальных ходах — без bash | editor/schema.py:3-20; выбор editor/state.py:37-39 | **60/60** (q9c 10/10, q9h 10/10, h9t 10/10, h9n 10/10, p27h 20/20) | действует | «Ok ends the session; otherwise you get the reviewer's answer» — не единственные исходы: check без изменений тоже кончает сессию (ответ «Finished.», см. C1), а при сбое CLI оценщика приходит «Error: RuntimeError: …» (T5). |
| S3 | `{текст файла наблюдения --input-text, как есть}\n\nChange src/ so that the agent fails fewer tasks.` | всегда, первое сообщение user (наблюдение — файл runs/typed_1111/in/<вход>.txt) | editor/inputs.py:8, editor/inputs.py:62-65 | **60/60** (q9c 10/10, q9h 10/10, h9t 10/10, h9n 10/10, p27h 20/20) | действует | Наблюдение — текст файла как есть (первая строка «Observation from a study of the agent's failed runs (references to logs/ point to the runs in logs/):» — из файла, не из кода). Все прогоны, названные в наблюдениях, в logs/ копии есть (10 входов из 10, obs_refs.py). |
| S4 | `\n\nChange expected: {control\|prompt\|any} — … {runs} … [Run {k} passed without this change: …]` | только с --ticket | editor/inputs.py:46-59 | 0 | мёртвая (раздел 4) | — |
| S5 | `Observations from a study of the agent's failed runs (references to logs/ point to the runs, which are not in this copy):\n\n## Observation {i} ({kind})\n{observation}\nEvidence:\n- {…}` | только с --input (report сессии исследователя) | editor/inputs.py:32-43 | 0 | мёртвая (раздел 4) | — |
| T1 | `Your reply contained no tool call. Continue with the tools; call check when you have a change.` | ответ модели без вызова инструмента (и без признаков битого вызова); 6-й такой ответ (MAX_NO_CALL=6) молча завершает сессию | editor/turn.py:78 | **1/1** (q9c 1/1) | действует | Верно. |
| T2 | `Your reply contained a tool call the system could not parse. Call a tool again using the tool-calling format.` | ответ без разобранного вызова, но в тексте есть <tool_call> / <function= или API отбросило вызов без имени | editor/turn.py:76 | 0 | достижима, в логах 0 | — |
| T3 | `Error: could not parse the arguments as JSON ({ошибка json}). Call the tool again with valid JSON arguments.` | arguments вызова — не JSON-объект | editor/tools.py:65 | 0 | достижима, в логах 0 | — |
| T4 | `Error: unknown tool '{name}'. Tools: {инструменты этого хода через запятую}.` | имя вызова не bash/edit/check | editor/tools.py:75 | **3/2** (h9t 2/1, h9n 1/1) | действует | Список «Tools: edit, check.» верен для финальных ходов, где все 3 случая и были (имена: `read`, `cat`, целая команда `python3 -c "…"` как имя). |
| T5 | `Error: {ИмяИсключения}: {сообщение, до 300 символов}` | исключение внутри обработки вызова (в логах — только сбой claude -p оценщика на check) | editor/turn.py:92 | **10/2** (h9t 10/2) | действует | Текст — сбой инфраструктуры оценщика (нет сети у `claude -p`), не о правке; что проверка не состоялась и что check можно позвать снова, не сказано. В коде счётчик вердиктов уже увеличен, хэш не сохранён — следующий check оценивается заново. Перед текстом обвязка ждёт 3×60 с. |
| B0 | `{вывод команды как есть, после обрезки и заметок}` | команда прошла разбор и исполнилась в песочнице | researcher/sandbox.py:235-299, 323-330 | **1936/60** (q9c 370/10, q9h 223/10, h9t 317/10, h9n 382/10, p27h 644/20) | действует | Вывод программы как есть; пути копии переписаны так, что корень копии = «/», `/bin/bash: line N:` → `bash:` (sandbox.py:228-232). |
| B1 | `Error: bash is no longer available; this command was not run.` | вызов bash в финальных ходах (bash уже нет в списке инструментов) или после BASH_LIMIT=100 | editor/tools.py:23 | **47/16** (q9c 11/4, q9h 5/3, h9t 20/4, h9n 9/4, p27h 2/1) | действует | Верно. Все 47 случаев — в финальных ходах, где bash уже нет в списке инструментов. |
| B2 | `Error: bash needs a 'command' string.` | нет command или пустая строка | editor/tools.py:28 | 0 | достижима, в логах 0 | — |
| B3 | `This command was already run at tool call {N}, and no file has changed since, so it prints the same as there (repeated below). Running it again tells you nothing new: change the command, or go on from this output.\n{прежний вывод}` | та же команда (пробелы схлопнуты) уже выполнялась и с тех пор не было применённой правки; команда не исполняется, вызов bash считается | editor/tools.py:33-35 | **21/10** (q9c 10/3, q9h 3/1, h9t 4/2, h9n 1/1, p27h 3/3) | действует | «tool call N» — номер прежнего вызова среди всех вызовов сессии (bash, edit, check); сверено: 21 из 21 совпадают с номером той же команды. Нигде больше модели номера вызовов не показываются. «no file has changed since» верно: кэш сбрасывается применённой правкой, bash писать не может. |
| B4 | `{stdout}[\n[stderr]\n{stderr}]` | команда исполнена; stderr — только если непустой | researcher/sandbox.py:287 | **180/38** (q9c 55/8, q9h 38/8, h9t 33/6, h9n 41/8, p27h 13/8) | действует | Верно (метка `[stderr]` перед stderr). |
| B5 | `(no output)` | пустой вывод, код 0 | researcher/sandbox.py:291 | **22/10** (q9h 3/2, h9t 7/3, h9n 9/4, p27h 3/1) | действует | Верно. |
| B6 | `(no output, exit code {rc})` | пустой вывод, код ≠ 0 | researcher/sandbox.py:289 | **5/5** (q9c 1/1, h9n 2/2, p27h 2/2) | действует | Верно. |
| B7 | `Error: the command did not end within 20s and was stopped (a search over many files, or a program that does not end).` | команда дольше CMD_TIMEOUT=20 с | researcher/sandbox.py:282-283 | **4/2** (q9h 1/1, h9n 3/1) | действует | Верно: предел CMD_TIMEOUT = 20 с. |
| B8 | `` \n\n[output truncated: showing the first 8000 of {N} characters, {M} lines; shown: lines 1-{k} of the output. To read on: `{команда} \| sed -n '{k+1},{k+150}p'`. Or narrow it with grep -n.] `` | вывод > OUT_CHARS=8000 символов, команда — не чтение одного файла; команда короткая (≤200 симв., одна строка) | researcher/notes.py:213, researcher/notes.py:215-216 | **51/25** (q9c 6/5, q9h 14/5, h9t 10/4, h9n 9/5, p27h 12/6) | действует | Числа (8000, всего символов и строк, показанные строки) верны по построению; предложенная команда дочитывает следующие 150 строк того же вывода. |
| B9 | `` … To read on: run the same command again with `\| sed -n '{k+1},{k+150}p'` added at the end (wrap it as { ...; } if it has several parts). Or narrow it with grep -n.] `` | то же, но команда многострочная, с #, или длиннее 200 символов | researcher/notes.py:183 | **50/21** (q9c 8/5, q9h 4/3, h9t 3/2, h9n 10/5, p27h 25/6) | действует | Верно (тот же расчёт, команда не цитируется). |
| B10 | `` … shown: lines {a}-{b} of {файл}, which has {N} lines. To read on: `sed -n '{b+1},{b+150}p' {файл}`. Or narrow it with grep -n.] `` | вывод > 8000, команда — cat/sed -n/head/tail одного файла | researcher/notes.py:210 | **37/26** (q9c 11/6, q9h 7/5, h9t 6/4, h9n 5/4, p27h 8/7) | действует | Верно: номера строк — строки самого файла. |
| B11 | `` … the first line alone is longer than 8000 characters. To read on: `… \| cut -c 8001-16000`. Or narrow it with grep -n.] `` | в первых 8000 символах нет перевода строки | researcher/notes.py:203 | **1/1** (p27h 1/1) | действует | Верно. |
| B12 | `[output truncated: showing the first 8000 of more than 200000 bytes (the command was stopped there); …]` | stdout > MAX_CAPTURE=200000 байт | researcher/notes.py:197 | 0 | достижима, в логах 0 | — |
| N1 | `` [note: `read` got no input: nothing is piped into it and there is no other input here. Pipe a list into the loop, e.g. ls logs \| while read f; do ...; done] `` | read без пайпа и без < | researcher/notes.py:63 | 0 | достижима, в логах 0 | — |
| N2 | `` [note: `{prog}` was given no file and nothing was piped into it, so it read nothing (input comes only from files and pipes here). Name the file, e.g. {пример}] `` | фильтр (cat/grep/sed/…) без файла и без пайпа | researcher/notes.py:70 | 0 | достижима, в логах 0 | — |
| N3 | `` [note: if {$var \| the $(...) result} was empty, `{prog}` got no file name and read nothing (there is no input here except files and pipes); check it, e.g. echo "[{$var}]"] `` | файловый аргумент — только переменная/$(...), вывод пуст | researcher/notes.py:79 | 0 | достижима, в логах 0 | — |
| N4 | `[note: logs/results.jsonl lists the runs in this directory.]` | в stderr «No such file» на logs/run_N.jsonl, которого нет | researcher/notes.py:93 | **2/1** (h9t 2/1) | действует | Верно: в обоих случаях (01_h9t) модель искала run_7.jsonl, которого в копии нет; results.jsonl в logs/ есть. |
| N5 | `[note: BSD grep has no -P; use grep -E (write [0-9] for \d).]` | stderr grep про -P | researcher/notes.py:98 | **2/2** (q9h 1/1, h9t 1/1) | действует | Верно. |
| N6 | `[note: BSD find has no -printf; print the paths and shorten them with basename, dirname or sed.]` | stderr find -printf | researcher/notes.py:99 | 0 | достижима, в логах 0 | — |
| N7 | `[note: BSD head needs a count of at least 1.]` | stderr head -n 0 | researcher/notes.py:101 | 0 | достижима, в логах 0 | — |
| N8 | `[note: these are macOS/BSD utilities; GNU-only options do not exist here.]` | stderr «illegal/invalid/unrecognized option», «unknown primary» | researcher/notes.py:103 | **5/5** (q9c 1/1, q9h 2/2, h9t 1/1, h9n 1/1) | действует | Верно. |
| N9 | `[note: scratch/ held {N} MB, over the 64 MB limit, and was emptied]` | только при SCRATCH | researcher/sandbox.py:320 | 0 | мёртвая (раздел 4) | — |
| D1 | `Error: the command contains a NUL byte (\x00); shell commands cannot contain it` | в команде \x00; команда не исполняется, вызов bash считается | researcher/check.py:408 | 0 | достижима, в логах 0 | — |
| D2 | `Error: the command contains characters that are not valid UTF-8 (a lone surrogate); retype it` | одиночный суррогат; команда не исполняется, вызов bash считается | researcher/check.py:412 | 0 | достижима, в логах 0 | — |
| D3 | `Error: the command is {N} characters long; the limit is 8000. Split it into shorter commands` | команда > MAX_CMD=8000 символов; команда не исполняется, вызов bash считается | researcher/check.py:414 | 0 | достижима, в логах 0 | — |
| D4 | `Error: command substitutions are nested more than 100 levels deep` | вложенность $(...) > 100; команда не исполняется, вызов bash считается | researcher/check.py:114 | 0 | достижима, в логах 0 | — |
| D5 | `Error: unbalanced quotes` | незакрытая кавычка; команда не исполняется, вызов bash считается | researcher/check.py:137 | **4/2** (h9t 3/1, p27h 1/1) | действует | Верно. |
| D6 | `Error: unbalanced $((` | $(( без )); команда не исполняется, вызов bash считается | researcher/check.py:102 | 0 | достижима, в логах 0 | — |
| D7 | `Error: command substitution inside ${...} or $((...)) is not supported; assign it to a variable first: v=$(...)` | $( внутри ${…} или $((…)); команда не исполняется, вызов bash считается | researcher/check.py:77 | 0 | достижима, в логах 0 | — |
| D8 | `Error: unbalanced ${` | ${ без }; команда не исполняется, вызов bash считается | researcher/check.py:178 | 0 | достижима, в логах 0 | — |
| D9 | `Error: here-strings (<<<) are not supported (bash needs a temporary file for them); pipe the text instead: printf '%s\n' TEXT \| ...` | <<<; команда не исполняется, вызов bash считается | researcher/check.py:201 | 0 | достижима, в логах 0 | — |
| D10 | `` Error: here-documents (<<) are not supported inside $(...) or `...` `` | << внутри $(...); команда не исполняется, вызов bash считается | researcher/check.py:205 | 0 | достижима, в логах 0 | — |
| D11 | `Error: a here-document needs a word after <<, e.g. <<'EOF'` | << без слова; команда не исполняется, вызов bash считается | researcher/check.py:208 | 0 | достижима, в логах 0 | — |
| D12 | `` Error: the here-document delimiter {WORD} is unquoted, so bash would expand $, ` and \ in its text; quote it: <<'{WORD}' `` | <<EOF без кавычек и в теле есть $ ` \; команда не исполняется, вызов bash считается | researcher/check.py:70 | **1/1** (p27h 1/1) | действует | Верно. |
| D13 | `` Error: a line break inside $(...) or `...` follows a here-document (<<) on the same line `` | перевод строки внутри $(...) после <<; команда не исполняется, вызов bash считается | researcher/check.py:264 | 0 | достижима, в логах 0 | — |
| D14 | `Error: here-documents (<<) are not supported here` | << в месте, которое не разобрал подъём heredoc; команда не исполняется, вызов bash считается | researcher/check.py:28 | 0 | достижима, в логах 0 | — |
| D15 | `Error: output process substitution >(...) is not supported; use a pipe` | >(...); команда не исполняется, вызов bash считается | researcher/check.py:224 | 0 | достижима, в логах 0 | — |
| D16 | `Error: '{op}{target}': the directory is read-only and nothing can be written (no files, no /tmp); print results to stdout instead and narrow them with grep, head or sed -n` | перенаправление вывода в файл (не /dev/null, не &N); команда не исполняется, вызов bash считается | researcher/check.py:14 | **10/7** (q9c 4/3, q9h 1/1, h9t 1/1, h9n 4/2) | действует | Верно (запись запрещает и песочница). |
| D17 | `Error: background jobs ('&') are not allowed` | одиночный &; команда не исполняется, вызов bash считается | researcher/check.py:255 | 0 | достижима, в логах 0 | — |
| D18 | `` Error: unbalanced '$(' \| unbalanced '`' `` | незакрытая подстановка; команда не исполняется, вызов bash считается | researcher/check.py:276 | 0 | достижима, в логах 0 | — |
| D19 | `Error: unbalanced '[['` | [[ без ]]; команда не исполняется, вызов bash считается | researcher/check.py:278 | 0 | достижима, в логах 0 | — |
| D20 | `Error: cannot parse: {ошибка shlex}` | shlex не разобрал простую команду; команда не исполняется, вызов bash считается | researcher/check.py:424 | 0 | достижима, в логах 0 | — |
| D21 | `Error: loops must look like: for f in logs/*; do head -n 3 "$f"; done` | for не вида `for NAME in`; команда не исполняется, вызов bash считается | researcher/check.py:431 | 0 | достижима, в логах 0 | — |
| D22 | `Error: '{report\|finish}' is a separate tool, not a shell command: call the {report\|finish} tool directly instead of bash[, e.g. report(kind="pattern", observation="...", evidence=…)].` | первое слово простой команды — report или finish; команда не исполняется, вызов bash считается | researcher/check.py:375 | 0 | достижима, в логах 0 | При нынешней конфигурации неверно для писателя: инструмента finish (и report) у него нет — есть check; пример `report(kind=…)` — из промпта исследователя. |
| D23 | `Error: '{prog}' writes files: the directory is read-only and nothing can be written (…)` | tee, cp, mv, rm, mkdir, touch, …; команда не исполняется, вызов bash считается | researcher/check.py:378 | 0 | достижима, в логах 0 | — |
| D24 | `Error: '{prog}' is not allowed. Allowed programs: {список из 43 программ}` | программа вне белого списка; команда не исполняется, вызов bash считается | researcher/check.py:380 | **8/7** (q9c 3/2, q9h 3/3, h9n 2/2) | действует | Верно: список — 43 программы белого списка (с python3). |
| D25 | `Error: command works here only as command -v NAME (where a program is)` | command без -v/-V; команда не исполняется, вызов bash считается | researcher/check.py:382 | 0 | достижима, в логах 0 | — |
| D26 | `Error: xargs can only run a program from the list, not '{prog}'; use a loop instead: ... \| while read f; do ...; done` | xargs со встроенной командой; команда не исполняется, вызов bash считается | researcher/check.py:384 | 0 | достижима, в логах 0 | — |
| D27 | `Error: sed -i is not allowed: the directory is read-only …` | sed -i/-I; команда не исполняется, вызов bash считается | researcher/check.py:387 | 0 | достижима, в логах 0 | — |
| D28 | `Error: awk -f (program from a file) is not allowed; give the program inline` | awk -f; команда не исполняется, вызов bash считается | researcher/check.py:341 | 0 | достижима, в логах 0 | — |
| D29 | `Error: awk may only read and print (no system(), getline, or print/printf output to files or commands with > or \|)` | system(), getline, print > / \|; команда не исполняется, вызов bash считается | researcher/check.py:349 | 0 | достижима, в логах 0 | — |
| D30 | `Error: find actions like -exec/-delete are not allowed; pipe the file list into grep, head, xargs or a for loop` | find -exec/-delete/…; команда не исполняется, вызов bash считается | researcher/check.py:391 | 0 | достижима, в логах 0 | — |
| D31 | `Error: sort -o is not allowed: the directory is read-only …` | sort -o/--output; команда не исполняется, вызов bash считается | researcher/check.py:393 | 0 | достижима, в логах 0 | — |
| D32 | `Error: diff can only compare two files here (for piped input or <(...) it needs a temporary file, and nothing can be written). To compare command outputs use comm: comm -3 <(cmd1 \| sort) <(cmd2 \| sort)` | diff с <(...), - или /dev/stdin; команда не исполняется, вызов bash считается | researcher/check.py:396 | **2/2** (h9t 1/1, h9n 1/1) | действует | Верно. |
| E1 | `Applied: {path}, the new text is at lines {a}-{b}. Lines {lo}-{hi} now read:\n{строки с номерами, 2 строки контекста}` | правка применена в существующем файле, new_string не пуст | editor/edit.py:113, editor/edit.py:115 | **212/60** (q9c 41/10, q9h 16/10, h9t 55/10, h9n 53/10, p27h 47/20) | действует | Верно: номера строк и текст файла после правки. |
| E2 | `Applied: {path} created. Lines 1-{n} now read:\n{…}` | правка создала новый файл (пустой old_string) | editor/edit.py:112 | **2/1** (h9t 2/1) | действует | Верно. Оба случая (01_h9t) — вспомогательные скрипты src/analyze.py, src/verify.py: они остаются в src/ и идут оценщику как часть правки. |
| E3 | `Applied: text removed from {path} at line {a}. Lines … now read:\n{…}` | new_string пуст | editor/edit.py:114 | 0 | достижима, в логах 0 | — |
| E4 | `Applied: … The file is now empty.` | после правки файл пуст | editor/edit.py:115 | 0 | достижима, в логах 0 | — |
| E5 | `[... {N} more lines]` | в показе больше SHOW_MAX=80 строк | editor/edit.py:109 | 0 | достижима, в логах 0 | — |
| E6 | `\npyflakes on {path} after this change:\n  line {n}: {сообщение}\n (до 10)` | в .py появились предупреждения pyflakes, которых не было до правки | editor/lint.py:34 | **19/10** (q9c 4/3, h9t 10/3, h9n 3/2, p27h 2/2) | действует | Верно (только предупреждения, которых не было до правки). |
| E7 | `Error: edit not applied. path, old_string and new_string must all be strings.` | не строка в аргументах | editor/edit.py:124 | **2/2** (q9h 1/1, h9n 1/1) | действует | Верно. |
| E8 | `Error: edit not applied. {path} is not a file in src/; only files in src/ can be changed.` | путь вне src/ или в __pycache__ | editor/edit.py:46 | **1/1** (q9c 1/1) | действует | Верно. |
| E9 | `Error: edit not applied. src/bridge.py is the connection to the benchmark, not part of the harness (README.md); it cannot be changed.` | path = src/bridge.py | editor/edit.py:48 | **3/3** (q9c 1/1, h9n 2/2) | действует | Верно. |
| E10 | `Error: edit not applied. {path} is not a file.` | путь — каталог | editor/edit.py:52 | 0 | достижима, в логах 0 | — |
| E11 | `Error: edit not applied. old_string and new_string are the same, so there is nothing to change.` | old == new | editor/edit.py:127 | **4/3** (q9c 1/1, h9t 2/1, h9n 1/1) | действует | Верно. |
| E12 | `Error: edit not applied. old_string is empty, but {path} is not empty; copy the text to replace from it.` | пустой old_string, файл не пуст | editor/edit.py:61 | 0 | достижима, в логах 0 | — |
| E13 | `Error: edit not applied. the directory of {path} does not exist.` | новый файл в несуществующем каталоге | editor/edit.py:63 | 0 | достижима, в логах 0 | — |
| E14 | `Error: edit not applied. {path} does not exist.` | непустой old_string, файла нет | editor/edit.py:66 | 0 | достижима, в логах 0 | — |
| E15 | `Error: edit not applied. old_string does not occur in {path}; it must be copied exactly from the file's current text. Even its beginning does not occur in the file.` | нет вхождения, совпадающее начало < 20 символов | editor/edit.py:30 | **2/2** (h9t 1/1, h9n 1/1) | действует | Верно. |
| E16 | `Error: edit not applied. old_string does not occur in {path}; it must be copied exactly from the file's current text. Its first {n} characters match the file at line {L}; after them the file has {60 симв.}, old_string has {60 симв.}.` | нет вхождения, начало ≥ 20 символов совпадает | editor/edit.py:32 | **10/7** (q9c 1/1, q9h 1/1, h9t 4/3, h9n 4/2) | действует | Верно (номер строки и 60 символов с обеих сторон расхождения). |
| E17 | `Error: edit not applied. old_string occurs {n} times in {path} (starting at lines {…}); include more of the neighbouring text so that it occurs once.` | больше одного вхождения | editor/edit.py:76 | 0 | достижима, в логах 0 | — |
| E18 | `Error: edit not applied. With this change {path} would not parse as Python (SyntaxError: {msg}, line {n}); the file is unchanged.` | .py не компилируется после замены | editor/edit.py:90 | **1/1** (h9n 1/1) | действует | Верно. |
| E19 | `\n\nChecks run on src/ after this edit (they use no bash calls):\n{pyflakes}python3 tests/smoke.py runs without errors.{…}\npython3 tests/rerun.py prints:\n{…}[\n\nCheck against the observation:\nOk: … / Failed: …]` | проверки после применённой правки | editor/gate.py:99-110 | 0 | мёртвая (раздел 4) | — |
| C1 | `Finished.` | Ok оценщика (обе части Ok или пропущены); или src/ не изменён против исходного; или не изменён с последнего вердикта (на check или в F5); или после ROUNDS=30 вердиктов. Во всех случаях сессия кончается | editor/gate.py:27, editor/gate.py:29, editor/review.py:94 | **45/45** (q9c 8/8, q9h 7/7, h9t 8/8, h9n 7/7, p27h 15/15) | действует | Один и тот же текст при разных исходах: Ok оценщика — 41; src/ не изменён с последнего вердикта Failed — 4 (в 3 из 4 — после вердикта из «The turns ran out», в 1 — после Failed на check). Во втором случае сессия кончается с отклонённой правкой, текст этого не различает. |
| C2 | `The reviewer checked your change against the observation. It does not accept it yet.` | хотя бы одна часть оценки не Ok (в т. ч. ответ без разборчивого «Verdict: Ok/Failed») | editor/review.py:97 | **56/36** (q9c 12/7, q9h 6/6, h9t 11/6, h9n 15/8, p27h 12/9) | действует | Верно (ни одного ответа без разборчивого «Verdict»: все 127 вердиктов разобраны как Ok/Failed/skip). |
| C3 | `The reviewer's answer on the change to the code of the harness, with the recorded runs replayed on it:\n{ответ оценщика (Haiku 5.5) как есть}` | часть code (перепрогон записанных прогонов, промпт runs_v2) не Ok | editor/review.py:95, editor/review.py:99 | **46/30** (q9c 9/5, q9h 5/5, h9t 9/5, h9n 12/7, p27h 11/8) | действует | Ответ оценщика как есть. Оценщик перепроигрывает все прогоны полного вида (runs/full_1112), а в logs/ писателя — подмножество: 36 из 81 показанных отказов (check и F5) называют прогоны, которых в logs/ копии нет (review_refs.py). |
| C4 | `The reviewer's answer on the change to what the model gets before its first step (the prompt):\n{ответ оценщика как есть}` | часть prompt (prompt_edit; только если правка меняет то, что модель получает до шага 1) не Ok | editor/review.py:96 | **10/6** (q9c 3/2, q9h 1/1, h9t 2/1, h9n 3/1, p27h 1/1) | действует | Ответ оценщика как есть. |
| C5 | `The reviewer accepted {the change to the code of the harness, with the recorded runs replayed on it \| the change to what the model gets before its first step (the prompt)}.` | одна часть не Ok, другая Ok | editor/review.py:102 | **7/5** (h9n 4/3, p27h 3/2) | действует | Верно (по вердиктам частей). |
| C6 | `Change src/ with edit where the reviewer points, then call check again.` | последний абзац ответа C2 | editor/review.py:103 | **56/36** (q9c 12/7, q9h 6/6, h9t 11/6, h9n 15/8, p27h 12/9) | действует | Верно. |
| C7 | `Replaying the recorded runs on the changed src/ did not finish within {M} minutes. The replay only takes the model's replies from the logs, so the time goes to the harness itself: on some recorded run the changed harness seems to loop without ever asking the model again.\n\nChange src/ with edit, then call check again.` | сборка входа оценщика (перепрогон) упала по таймауту subprocess (ev_input.py: 900 с, местами 60 с) | editor/review.py:72-76 | **1/1** (p27h 1/1) | действует | «15 minutes» верно (таймаут 900 с в ev_input.py); «seems to loop» — предположение обвязки, не проверенный факт. |
| F1 | `The context is almost full. bash is no longer available. Edits are still applied, and check still goes to the reviewer; 3 turns remain, then the session ends.[\n\n{pyflakes по всем изменённым .py}]` | оценка промпта следующего запроса ≥ hard_at = min(HARD_AT=55000, ctx − max_gen − 7500) = 55000 во всех сериях | editor/phase.py:11 + editor/phase.py:13-14; условие editor/session.py:37, editor/session.py:12-16 | **23/23** (q9c 4/4, q9h 4/4, h9t 4/4, h9n 4/4, p27h 7/7) | действует | «The context is almost full»: следующий запрос после заметки — 54 838–56 615 токенов промпта из окна 131 072 (q9c, q9h, h9n: 42–43 %), p27h — 54 867–57 807 из 98 304 (56–59 %); h9t — 40 084–54 584 из 131 072 (31–42 %: код до f6ec1d3 считал в оценке токены рассуждения, которых в истории нет). «3 turns remain, then the session ends»: в 10 из 24 сессий с финальными ходами сессия продолжилась через F5 (до 18 ходов после заметки); раньше кончается при Ok или check без изменений. |
| F2 | `You have used all 100 bash calls. bash is no longer available. Edits are still applied, and check still goes to the reviewer; 3 turns remain, then the session ends.[…]` | к концу хода bash_calls ≥ BASH_LIMIT=100 | editor/phase.py:9 + editor/phase.py:13-14; условие editor/phase.py:33 | **1/1** (p27h 1/1) | действует | Верно: bash_calls = 100 к этому ходу (07_p27h_s2; промпт следующего запроса 38 606 из 98 304). «then the session ends» — та же оговорка, что в F1. |
| F3 | `You have used all 200 tool calls. bash is no longer available. …` | к концу хода tool_calls ≥ STEP_BUDGET=200 | editor/phase.py:10 + editor/phase.py:13-14 | 0 | достижима, в логах 0 | — |
| F4 | `\n\npyflakes on {path} after this change:\n  line {n}: {msg}` | приклеивается к F1–F3, если в изменённых .py есть новые предупреждения | editor/phase.py:12, editor/lint.py:38 | 0 | достижима, в логах 0 | — |
| F5 | `The turns ran out, so your change went to the reviewer.\n\n{текст C2–C6 или C7}\n\nbash is still not available; 3 turns remain for edit and check.` | 3 финальных хода прошли без Ok, правка изменена с последнего вердикта, вердикт Failed → ещё 3 хода | editor/phase.py:31-32 | **25/10** (q9c 2/2, h9t 15/4, h9n 5/2, p27h 3/2) | действует | Верно, что правка ушла оценщику. «3 turns remain» повторяется: до 5 таких заметок за сессию (h9t: 15 заметок в 4 сессиях). |

Примечания к счёту. B8–B12 и N1–N8 считаются и внутри повторов B3: так модель получила ещё 2 пометки обрезки. B11 и B9 совпали в одном выводе (04_p27h_s1). Суммы сходятся с `stats` записей end: 2033 вызова bash = 1936 исполненных (B0) + 47 B1 + 21 B3 + 25 отказов разбора (D) + 4 B7; 237 вызовов edit = 214 применённых (E1 + E2) + 23 отказа.

### 3.1 Исходы оценщика, из которых собираются C1–C7 и F5

Все 127 записей review (`reviews.py`). Вердикт без разборчивого «Verdict» не встретился ни разу.

| code | prompt | на check | в конце финальных ходов (at_end) |
|---|---|---|---|
| Failed | skip | 39 | 21 |
| Ok | skip | 21 | 4 |
| skip | Ok | 18 | 0 |
| skip | Failed | 10 | 0 |
| Failed | Ok | 7 | 3 |
| Ok | Ok | 2 | 0 |
| Failed | Failed | 0 | 1 |
| replay Failed (C7) | — | 1 | 0 |

Сверх того 10 вызовов check кончились исключением CLI (T5), и записи review у них нет. Четыре вердикта Ok в конце (04_h9n, 04_p27h_s1, 07_p27h_s1, 07_p27h_s2) модель не видела: сессия на них закончилась.

### 3.2 Причины конца сессии (модели не показываются)

| № | Причина в записи end | Где | Сессий |
|---|---|---|---|
| X1 | `finish` | editor/phase.py:20 | **45/45** (q9c 8/8, q9h 7/7, h9t 8/8, h9n 7/7, p27h 15/15) |
| X2 | `finish: reviewer Ok at the end ({причина})` | editor/phase.py:29 | **4/4** (h9n 1/1, p27h 3/3) |
| X3 | `forced: {причина} (final turns used)` | editor/phase.py:27 | **11/11** (q9c 2/2, q9h 3/3, h9t 2/2, h9n 2/2, p27h 2/2) |
| X4 | `forced: context estimate too large to send` | editor/session.py:36 | 0 |
| X5 | `forced: too many replies without a tool call` | editor/turn.py:79 | 0 |
| X6 | `forced: model call failed: {…}` | editor/turn.py:31 | 0 |
| X7 | `forced: harness error: {…}` | editor/session.py:51 | 0 |

### 3.3 Тексты рабочей копии, которые модель читает через bash

Это не вставки в разговор, но их готовит обвязка (`editor/work.py:119-145`).

- **README.md.** Берётся README вида (своя версия у alf и у app). Из него убрана строка `  - Read the failed runs; the passed runs are there for comparison and grep.` (`work.py:42, 127-128`) и в конец дописан абзац про `tests/runs.py` (`work.py:44-47, 130`) без фразы «The call numbers are those in the output of `tests/rerun.py`.». README читали в 54 из 60 сессий (`extra.py`). Дописанный абзац дословно:

```text
- `tests/runs.py` — reads the runs recorded in `logs/`. `python3 tests/runs.py steps N` prints run N in short, one line per model call: its number, the log line, what the model sent → the first line of what came back (`steps N 20-30`: calls 20-30). `python3 tests/runs.py show N 40-45` prints lines 40-45 of the log in full.
```

- **tests/runs.py** — это `bin/runs` без строки запуска, комментариев и докстрингов, с заменой `runs show|grep|steps|--help` на `python3 tests/runs.py …` (`work.py:50-57`). Его звали 469 раз в 48 сессиях. В справке осталась строка `  runs                          list runs: result, reason, size`: голое `runs` под замену не попадает. Модель видела её 29 раз, почти всегда через `cat tests/runs.py`.
- **tests/orig_src/** — копия исходного src/ (`work.py:132`). README о ней молчит. Модель читала её в 12 сессиях.

## 4. Ветки, которые при нынешней конфигурации не срабатывают

Тексты, мёртвые по настройке (0 вхождений в логах подтверждено):

- S4 — editor/inputs.py:46-59: C.TICKET = None: скрипты серий не передают --ticket (night_9b_*.sh, ev33.sh, ev37*.sh). В логах: 0 вхождений.
- S5 — editor/inputs.py:32-43: все серии запущены с --input-text (готовый текст). В логах: 0 вхождений.
- N9 — researcher/sandbox.py:320: SCRATCH=False (editor/cfg.py:8). В логах: 0 вхождений.
- E19 — editor/gate.py:99-110: edit_checks возвращает "" первой строкой (editor/gate.py:102); всё ниже — smoke_added, ticket_check, _dead_fact, _why_fact — недостижимо. В логах: 0 вхождений.

Мёртвый код без текста для модели, но с текстом в коде:

- `editor/work.py:13-15` SMOKE_README, `work.py:18-40` RERUN_README, `work.py:60-72` RERUN_AT_README, `work.py:74-107` RERUN_PY определены, но нигде не используются (13.11 rerun и smoke из копии убраны, `work.py:134`).
- `editor/gate.py:15-18` smoke_failure нигде не вызывается. `work.py:113-116` tool_run вызывается только из мёртвых `edit_checks` и `smoke_added`.
- `researcher/check.py:217-218` — вариант отказа «here-documents (<<) are not supported; pass text with echo or printf through a pipe» только для PYTHON=False; у писателя PYTHON=True.
- `researcher/check.py:20-22` — вариант readonly_msg для SCRATCH («only scratch/ can be written …»); у писателя SCRATCH=False. Действует вариант `check.py:14-15` (D16, D23, D27, D31).
- `researcher/sandbox.py:92-98` (запись в scratch) и `sandbox.py:260` (`ulimit -f`) — тоже только при SCRATCH.
- `editor/inputs.py:7, 38-41` CHECK_OUT_CHARS (вывод команды-проверки наблюдения) — только при `--input`.

Ветки, которые зависят от серии (действуют не везде):

- `editor/turn.py:59-61` (прошлое рассуждение в истории) — только q9h (think_history=true).
- `editor/turn.py:39-43` (рассуждение не входит в оценку промпта) — q9c. У q9h рассуждение в истории и его нужно считать. h9t шла на коде без этой ветки: заметка F1 у неё приходила при 40–55 тыс. токенов реального промпта.

Достижимы, но в этих 60 сессиях не сработали ни разу (не мёртвые, просто не встретились; полный список шаблонов с нулём — раздел 5):

- `editor/session.py:33-36` — физический предел. Наибольший промпт — 63 % окна (p27h); сам предел — 93 % окна у q9c и q9h, 83 % у h9t, 96 % у h9n, 90 % у p27h.
- `editor/gate.py:28-29` и `gate.py:43-44` — ROUNDS=30. Наибольшее число вердиктов за сессию — 13.
- `editor/phase.py:10` (F3, 200 вызовов) — 100 bash кончаются раньше, если edit и check вместе не набрали 100 вызовов.
- `editor/turn.py:79` (6 ответов без вызова) — ответ без вызова был 1 раз за все сессии.

## 5. Что не удалось сопоставить

**Из логов в код.** Каждая заметка (50), каждый ответ edit (237), check (112) и инструментов с чужими именами (3), а также каждый ответ bash, начинающийся с «Error» или «This command» (97), совпал с одним из шаблонов таблицы. Несопоставленных нет (`count.json: unmatched = {}`). Есть тексты, которые в логах пришли модели, но не из кода обвязки писателя:

- ответы оценщика внутри C3, C4 и F5 — вывод Haiku 5.5 на промпты `runs_v2` и `prompt_edit` из `probes/1112/ev_input.py:56-71`;
- текст наблюдения в первом сообщении — файлы `runs/typed_1111/in/<вход>.txt`;
- README.md и вывод `tests/runs.py` (3.3);
- вывод программ, трассы Python, `PermissionError` песочницы и сообщения утилит в `[stderr]`. Обвязка в них только переписывает пути (`researcher/sandbox.py:228-232`): корень копии становится «/», stdlib — `/usr/local`, строки sitecustomize вырезаются, `/bin/bash: line N:` превращается в `bash:`. Жалоба xargs на закрытый пайп удаляется (`sandbox.py:286`).

**Из кода в логи.** Шаблоны, которые достижимы при нынешней конфигурации, но в 60 сессиях не встретились ни разу:

- T2 (editor/turn.py:76): `Your reply contained a tool call the system could not parse. Call a tool again using the tool-calling format.`
- T3 (editor/tools.py:65): `Error: could not parse the arguments as JSON ({ошибка json}). Call the tool again with valid JSON arguments.`
- B2 (editor/tools.py:28): `Error: bash needs a 'command' string.`
- B12 (researcher/notes.py:197): `[output truncated: showing the first 8000 of more than 200000 bytes (the command was stopped there); …]`
- N1 (researcher/notes.py:63): `` [note: `read` got no input: nothing is piped into it and there is no other input here. Pipe a list into the loop, e.g. ls logs \| while read f; do ...; done] ``
- N2 (researcher/notes.py:70): `` [note: `{prog}` was given no file and nothing was piped into it, so it read nothing (input comes only from files and pipes here). Name the file, e.g. {пример}] ``
- N3 (researcher/notes.py:79): `` [note: if {$var \| the $(...) result} was empty, `{prog}` got no file name and read nothing (there is no input here except files and pipes); check it, e.g. echo "[{$var}]"] ``
- N6 (researcher/notes.py:99): `[note: BSD find has no -printf; print the paths and shorten them with basename, dirname or sed.]`
- N7 (researcher/notes.py:101): `[note: BSD head needs a count of at least 1.]`
- D1 (researcher/check.py:408): `Error: the command contains a NUL byte (\x00); shell commands cannot contain it`
- D2 (researcher/check.py:412): `Error: the command contains characters that are not valid UTF-8 (a lone surrogate); retype it`
- D3 (researcher/check.py:414): `Error: the command is {N} characters long; the limit is 8000. Split it into shorter commands`
- D4 (researcher/check.py:114): `Error: command substitutions are nested more than 100 levels deep`
- D6 (researcher/check.py:102): `Error: unbalanced $((`
- D7 (researcher/check.py:77): `Error: command substitution inside ${...} or $((...)) is not supported; assign it to a variable first: v=$(...)`
- D8 (researcher/check.py:178): `Error: unbalanced ${`
- D9 (researcher/check.py:201): `Error: here-strings (<<<) are not supported (bash needs a temporary file for them); pipe the text instead: printf '%s\n' TEXT \| ...`
- D10 (researcher/check.py:205): `` Error: here-documents (<<) are not supported inside $(...) or `...` ``
- D11 (researcher/check.py:208): `Error: a here-document needs a word after <<, e.g. <<'EOF'`
- D13 (researcher/check.py:264): `` Error: a line break inside $(...) or `...` follows a here-document (<<) on the same line ``
- D14 (researcher/check.py:28): `Error: here-documents (<<) are not supported here`
- D15 (researcher/check.py:224): `Error: output process substitution >(...) is not supported; use a pipe`
- D17 (researcher/check.py:255): `Error: background jobs ('&') are not allowed`
- D18 (researcher/check.py:276): `` Error: unbalanced '$(' \| unbalanced '`' ``
- D19 (researcher/check.py:278): `Error: unbalanced '[['`
- D20 (researcher/check.py:424): `Error: cannot parse: {ошибка shlex}`
- D21 (researcher/check.py:431): `Error: loops must look like: for f in logs/*; do head -n 3 "$f"; done`
- D22 (researcher/check.py:375): `Error: '{report\|finish}' is a separate tool, not a shell command: call the {report\|finish} tool directly instead of bash[, e.g. report(kind="pattern", observation="...", evidence=…)].`
- D23 (researcher/check.py:378): `Error: '{prog}' writes files: the directory is read-only and nothing can be written (…)`
- D25 (researcher/check.py:382): `Error: command works here only as command -v NAME (where a program is)`
- D26 (researcher/check.py:384): `Error: xargs can only run a program from the list, not '{prog}'; use a loop instead: ... \| while read f; do ...; done`
- D27 (researcher/check.py:387): `Error: sed -i is not allowed: the directory is read-only …`
- D28 (researcher/check.py:341): `Error: awk -f (program from a file) is not allowed; give the program inline`
- D29 (researcher/check.py:349): `Error: awk may only read and print (no system(), getline, or print/printf output to files or commands with > or \|)`
- D30 (researcher/check.py:391): `Error: find actions like -exec/-delete are not allowed; pipe the file list into grep, head, xargs or a for loop`
- D31 (researcher/check.py:393): `Error: sort -o is not allowed: the directory is read-only …`
- E3 (editor/edit.py:114): `Applied: text removed from {path} at line {a}. Lines … now read:\n{…}`
- E4 (editor/edit.py:115): `Applied: … The file is now empty.`
- E5 (editor/edit.py:109): `[... {N} more lines]`
- E10 (editor/edit.py:52): `Error: edit not applied. {path} is not a file.`
- E12 (editor/edit.py:61): `Error: edit not applied. old_string is empty, but {path} is not empty; copy the text to replace from it.`
- E13 (editor/edit.py:63): `Error: edit not applied. the directory of {path} does not exist.`
- E14 (editor/edit.py:66): `Error: edit not applied. {path} does not exist.`
- E17 (editor/edit.py:76): `Error: edit not applied. old_string occurs {n} times in {path} (starting at lines {…}); include more of the neighbouring text so that it occurs once.`
- F3 (editor/phase.py:10 + editor/phase.py:13-14): `You have used all 200 tool calls. bash is no longer available. …`
- F4 (editor/phase.py:12, editor/lint.py:38): `\n\npyflakes on {path} after this change:\n  line {n}: {msg}`

**Не проверено.** Как шаблон чата модели на шлюзе раскладывает tool-ответы и `reasoning_content`, и вставляет ли шлюз что-либо при исчерпании бюджета рассуждения: это вне кода писателя. Профиль think9c/think9h говорит «без фразы». Нумерация шагов в ответах оценщика («Run 6, step 22») не сверялась с номерами вызовов `tests/runs.py steps`.

## 6. Различия текстов: develop (`nrhsi/nrhsi/editor/`, 1af8594) против feature (87118a4)

Разные файлы: editor cfg, phase, prompt, review, schema, session, tools, turn; researcher cfg, model, policy (выборка и история рассуждения), prompt, session, views (последние три — только первое сообщение исследователя, писатель их не использует); bin/runs (только строка запуска, писателю не видна: `work.py:54` её отрезает). Файлы researcher check.py, notes.py, sandbox.py и site совпадают. Ниже — только то, что видит модель.

| Место | develop | feature (логи серий) |
|---|---|---|
| system, строка bash | `… Nothing can be written with it. Output longer than 8000 characters is truncated, so read big files in parts …` | `… Nothing can be written with it. Long output is truncated, so read big files in parts …` |
| system, третий инструмент | `- finish(): submit your changes when they are done. A reviewer checks them against the observation: it replays the recorded runs on the changed src/ and reads what the model gets before its first step. If the reviewer answers Ok, the session ends. Otherwise you get the reviewer's answer: change src/ where it points, then call finish again.` | `- check(): a reviewer checks your current change against the observation: … This is how you test a change: call check as soon as you have one, and again after each fix. If the reviewer answers Ok, the session ends with your change. … A check with src/ unchanged (no change at all, or none since the last check) ends the session with src/ as it is.` |
| system, лимит | `- bash can be called 25 times; after that 3 turns remain without bash: edits are still applied and finish still goes to the reviewer, and then the session ends.` (последний пункт How to work) | нет |
| system, пример | нет | блок `# Example` (раздел 2.1) |
| схема третьего инструмента | `finish`: `Submit your changes to the reviewer: Ok ends the session; otherwise you get the reviewer's answer.` | `check`: `The reviewer checks your current change: Ok ends the session; otherwise you get the reviewer's answer.` |
| T1 | `… Continue with the tools; call finish when you are done.` | `… Continue with the tools; call check when you have a change.` |
| F1–F3 | `… Edits are still applied, and finish still goes to the reviewer; 3 turns remain, then the session ends.` | `… and check still goes to the reviewer; …` |
| F2 / F3, числа | `You have used all 25 bash calls.` / `You have used all 60 tool calls.` (BASH_LIMIT 25, STEP_BUDGET 60) | `… all 100 bash calls.` / `… all 200 tool calls.` |
| F1, порог | HARD_AT 75 000 → hard_at = min(75000, ctx − max_gen − 7500) | 55 000 |
| F5 | `… bash is still not available; 3 turns remain for edit and finish.` | `… for edit and check.` |
| C2 | `Not finished yet. A reviewer checked your change against the observation. It does not accept it yet.` | `The reviewer checked your change against the observation. It does not accept it yet.` |
| C6 | `Change src/ with edit where the reviewer points, then call finish again.` | `… then call check again.` |
| C7 | `Not finished yet. Replaying the recorded runs … without ever asking the model again.\n\nChange src/ with edit, then call finish again.` | без `Not finished yet. `, `… then call check again.` |
| T4 в финальных ходах | `Error: unknown tool 'X'. Tools: edit, finish.` | `… Tools: edit, check.` |
| источник ответа оценщика (C3, C4) | профиль `plain27` (27B без рассуждения, `EJ.call`), промпт кода `runs`, подача EV6a; ROUNDS 6 | Haiku 5.5 через `claude -p`, промпт `runs_v2` (окно 6 шагов, редкие шаги раньше); ROUNDS 30 |
| T5 при сбое оценщика | исключение `EJ.call` (HTTP к шлюзу 27B) | исключение `claude -p` (как 10 раз в h9t) |
| конец по физическому пределу | без вердикта | вердикт записывается (модели не виден) |
| история рассуждения | в историю не кладётся; оценка промпта считает рассуждение | по профилю (think_history); без истории не считает |
| D22 | одинаково в обеих ветках: `'finish' is a separate tool …` | то же; в develop у писателя finish есть, и подсказка верна; в feature finish нет |
