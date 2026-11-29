# Ревьювер (researcher): что обвязка показывает модели

Опись по коду `nrhsi/nrhsi/researcher/` (develop 1af8594) и `nrhsi/bin/runs`. Сверено с записанными сессиями `runs/res_1124/{rv2,rv3,rv4b,rv5}/{9b,27b}/logs/*.jsonl`: rv2·9B 40, rv2·27B 20, rv3·9B 40, rv4b·9B 40, rv5·9B 14 — всего 154 сессии. Тексты модели даны дословно, по-английски, переменные в `{фигурных скобках}`. Все числа посчитаны скриптами из `surface/reviewer_scripts/`: classify.py → counts.json (вхождения шаблонов), claims.py (проверка утверждений), steps_check.py (первое сообщение против `runs steps`), notallowed.py, nofile.py, bash_n.py (отказы разбора и report), tools_dump.py (схемы инструментов), build_md.py (таблица раздела 3).

«Вхождение» — ответ инструмента или сообщение обвязки от имени user, где шаблон встретился хотя бы раз; meta (system, first_user, limits.stub) вхождением не считается.

## 1. Действующие настройки

Серии запускались одинаково: `python3 -m nrhsi.researcher --view … --runs N --policy final --stand {res9t|res27} --seed {1|2}`, без `--set` (runs/res_1124/rv*.sh). Политика `final` — cfg.py:94-97, применяется policy.py:34-47; модель и генерация — только из профиля стенда (policy.py:49-66, stands/*.json). Значения ниже — из `meta.limits` всех 154 сессий (meta.py), они совпадают внутри каждой серии.

| Настройка | 9B (res9t) | 27B (res27) | Откуда |
|---|---|---|---|
| модель | ornith15-9b (mlx 8bit), шлюз think :8081 | qwen38-27b (mlx oq4e), шлюз main :8092, GATEWAY_THINKING off | stands/res9t.json, res27.json |
| мышление / бюджет | вкл., thinking_budget 2048 на ход | выкл. | профиль → policy.py:63; model.py:17-20 |
| temperature / выборка | 1.0; top_p 0.95, top_k 20, min_p 0, presence 0 | 0.0 | policy.py:62, 64; model.py:16 |
| seed запроса | `--seed` + номер хода | то же | turn.py:18 |
| max_tokens (max_gen) | 4096 | 8192 | профиль → policy.py:63 |
| окно (ctx) | 131072 | 98304 | QWEN_MAX_CONTEXT профиля → policy.py:58-60 (cfg.py:13 = 65536 переписывается) |
| hard_at — финал по окну | 52000 (оценка: prompt_tokens + completion прошлого ответа + len/3+8 новых сообщений, state.py:52-54, model.py:36-37) | 52000 | cfg.py:94 (умолчание cfg.py:16 = 54000) |
| warn_at | None | None | cfg.py:94 |
| clear_at / keep_results | None / 5 (без clear_at keep не действует) | то же | cfg.py:94 / cfg.py:18 |
| bash_limit | 40 вызовов bash; в счёт идут исполненные, повторы, отказы разбора, отбивки | то же | cfg.py:94; tools.py:91-96; nudge.py:45-46 |
| step_budget / step_warn | 300 / 285 | то же | cfg.py:95 |
| bounce_after / bounce_charge / bounce_text | 5 / "all" / "long" (rv2–rv4b); **None** в rv5 | 5 / "all" / "long" | cfg.py:97, 36, 37; rv5 — ветка feature/researcher-per-run-nobounce cfg.py:97 |
| draft_at / remind_every | None / None | то же | cfg.py:35, 33 |
| repeat_stop | 3 (повтор не исполняется; 3 подряд → финал) | то же | cfg.py:96, 73 |
| final_msg | "Limit reached, stop exploring. …" | то же | cfg.py:74-75, 96 |
| final_turns / final_fix_turns | 4 / 2 | то же | cfg.py:38 / cfg.py:94 |
| out_chars | 8000 (и RUNS_OUT_CHARS программы runs) | то же | cfg.py:42; sandbox.py:259 |
| cmd_timeout / max_capture / max_cmd / max_depth | 20 с / 200000 байт / 8000 / 100 | то же | cfg.py:43, 44, 56, 55 |
| evidence_mode | free | free | cfg.py:95 |
| python / runs_tool / runs_mode / runs_format | True / True / "bash" / "raw" | то же | cfg.py:96, 68-69 |
| scratch (в meta не пишется) | True: писать можно только в scratch/ вида | то же | cfg.py:96; видно по тексту системного промпта |
| notes, compact, hypotheses, diary, checklist, taxonomy, say_first, cause | всё выкл. | то же | cfg.py:23-24, 61-67 |
| api_retries | 2 (модели не видно) | 2 | model.py:40 |

Чего модель не получает: собственные рассуждения прошлых ходов (в историю кладутся только content и tool_calls, turn.py:61-66; reasoning пишется только в лог). Записи лога `{"type":"note","text":"[harness] …"}` модели не отправляются (phase.py:29-30).

**Чем различаются серии.** Системный промпт и список инструментов одинаковы во всех 154 сессиях (md5 системного промпта один — 2e7691b4; инструменты bash, report, finish). Различия — в первом сообщении, в отбивке и в моделях:

| Серия | Ветка @коммит | Что в первом сообщении | Отбивка | Сессии | first_user, символов (min–max) | prompt_tokens 1-го хода |
|---|---|---|---|---|---|---|
| rv2 | feature/researcher-per-run @fc9d916 (9B); 27B — уже после bac3bd3 | постановка + `runs steps N` | 5 | 9B 40 (s1, s2), 27B 20 (s1) | 2275–62262 | 9B 2396–19124; 27B 2398–19126 |
| rv3 | feature/researcher-per-run-src @0c3a2e8 | + README.md и все файлы src/ с номерами строк | 5 | 9B 40 | 18902–93390 | 7517–29204 |
| rv4b | feature/researcher-per-run-contrast-nosrc @b984ed4 | + `runs steps M` самого похожего пройденного run (Жаккар по словам) | 5 | 9B 40 | 4932–65141 | 3287–20006 |
| rv5 | feature/researcher-per-run-nobounce @c153b5a | как rv2 | **нет** | 9B 14 (серия снята, rv5_stop.sh) | 3219–7863 | 2746–4422 |

Код researcher/ и bin/ в ветке per-run (bac3bd3) совпадает с develop; fc9d916 отличается только шебангом bin/runs. В ветках rv3/rv4b/rv5 отличия только перечисленные (git diff develop…: prompt.py first_user, session.py, views.py src_text/contrast_text, cfg.py:97). rv4 (14 meta без ходов, снята) в опись не входит.

Поломка стенда, не текст обвязки: в rv2·9B программа `runs` не запускалась ни в одной сессии (шебанг fc9d916 указывал на bin/python3 основного дерева, песочница worktree его не пускает) — модель получала `/bin/bash: /usr/local/bin/runs: /Users/user/Projects/nrhsi/nrhsi/bin/python3: bad interpreter: Operation not permitted` (27 раз в 25 сессиях; в rv2·27B — 1 раз, в первой сессии).

## 2. Что модель получает в начале

### 2.1. Системный промпт (дословно из meta; один во всех 154 сессиях)

Собирается в prompt.py:169-223 (`build_system`) из шаблона SYSTEM_T (prompt.py:50-66) заменами: строка report — EV_FREE_SYS (prompt.py:15-17); блок runs — RUNS_LINE (85-90) и пример EXAMPLE_T (100-118) вместо строки про jq; python3 — PYTHON_SCRATCH_LINE и IMPORT_LINE (127-129); запись — SCRATCH_WRITE (132-133) вместо «Nothing can be written»; про лимит — CTX_LINE["none"] (46-47) с LIMIT_LINE (166), N = 40; список программ — C.ALLOWED (cfg.py:47-51 + python3, runs по policy.py:41). Проверка: build_system() под политикой final даёт байт в байт этот текст (tools_dump.py).

```text
You are a research agent working in a read-only copy of a repository: the source code of an AI agent's harness (its prompts and the code that runs it) and the logs of the agent's runs on tasks. Some runs passed and some failed.

Your job: find the weaknesses of the harness — in its prompts or its code — that make runs fail, and show how each one leads to failure. Look for concrete problems in individual failed runs, behaviour patterns that recur across runs, and meta-observations about how the runs unfold as a whole. Name the part of the harness responsible whenever you can tell. Every finding must rest on lines you have actually read in the files.

# Tools
- bash(command): a shell in the working directory. Programs: :, [, [[, awk, basename, break, cat, cd, column, comm, command, continue, cut, diff, dirname, echo, expr, false, find, grep, head, jq, ls, nl, od, paste, printf, pwd, python3, read, rev, runs, sed, seq, sort, tail, test, tr, true, uniq, wc, which, xargs, xxd. Pipes, ';', '&&', '||', $(...), for/while loops and if work. Files can be written only in scratch/ (empty at the start; > scratch/NAME, or from python3); everything else is read-only, and there is no /tmp. Output longer than 8000 characters is truncated, so read big files in parts (sed -n '40,90p' FILE, head, tail) and search with grep -n; read the logs with runs.
- runs (a program in bash) reads the run logs message by message:
    runs                          list runs: result, reason, size
    runs show N 40-45             messages 40-45 (= lines 40-45 of logs/run_N.jsonl)
    runs show N --tail 6          the last 6 messages
    runs grep -i "error" N M      matches in runs N and M, with message numbers
    runs steps N                  one line per model call: what it sent and what came back
- The shell is bash 3.2 with macOS/BSD utilities: GNU-only options are missing (use grep -E, not grep -P; no find -printf).
- python3 is available (standard library; no network; it can write only in scratch/).
- In python3, modules in src/ can be imported and their functions called: python3 -c 'import sys; sys.path.insert(0, "src"); import MODULE; print(MODULE.FUNCTION(...))'.
- report(kind, observation, evidence): record one finding. kind is "problem", "pattern" or "meta". evidence is a list of what supports the finding, in free form: a short quote copied from a file together with its path, "path:line" or "path:start-end", or a path alone, for example ["logs/run_N.jsonl: <short quote>", "src/FILE:12-30"]. Paths are checked to exist; line numbers and quotes are not checked.
- finish(): end the investigation.

# How to work
- README.md describes the layout.
- Work like an engineer debugging a system: look around, form a hypothesis, check it against the files, record it, continue.
- Record each finding with report as soon as you have its supporting lines. The context is not cleared, and bash can be called 40 times, then the session ends after a few turns. Recorded findings are kept.
- Targeted commands (grep -n, sed -n ranges, runs show N A-B) work better than printing many whole files at once.
- An example of the tools:
    bash: runs
    >>   run  ok     reason        messages  chars
    >>     2  false  wrong answer        31  18210
    bash: runs steps 2
    >> logs/run_2.jsonl: 31 lines, 9 model calls; results.jsonl: {"run": 2, "ok": false, "reason": "wrong answer"}
    >> ...
    >> 4 @12 convert: {"amount": "1/2 cup"} → 1 cup = 236 ml
    >> 5 @15 text: Half a cup is 236 ml, so the sauce needs 472 ml. → (no env message) [harness: from=src/answer.md ...]
    bash: runs show 2 12-13
    >> --- 12 model assistant (214 chars)
    >> ...
    bash: runs grep -c '1 cup = 236' 2 5
    >> logs/run_2.jsonl: 3 matches in 3 messages
    >> logs/run_5.jsonl: 0 matches in 0 messages
    bash: grep -n "def parse_amount" -A 12 src/units.py
    >> ...
    bash: python3 -c 'import sys; sys.path.insert(0, "src"); import units; print(units.parse_amount("1/2 cup"))'
    >> (1.0, 'cup')
- Call finish when you are done.
```

Что утверждает и верно ли при нынешних числах:
- «Some runs passed and some failed» — верно: в виде 1 проваленный run и все пройденные (24 у ALFWorld, 4 у AppWorld; views.py:76-94).
- «find the weaknesses of the harness … that make runs fail … concrete problems in individual failed runs, behaviour patterns that recur across runs» — проваленный run в виде один на сессию; первое сообщение при этом говорит «what in the harness, if anything».
- «Programs: …» — совпадает с белым списком. «Pipes, ';', '&&', '||', $(...), for/while loops and if work» — верно; `case`, определения функций оболочки и `done < <(…)` разбор отклоняет (таблица C).
- «Files can be written only in scratch/ … > scratch/NAME» — верно; `> /scratch/NAME` отклоняется, хотя для чтения «/» = корень вида (3 случая, таблица C).
- «Output longer than 8000 characters is truncated» — верно (OUT_CHARS 8000; обрезок — 376 вхождений, таблица G).
- «runs … reads the run logs» — верно, кроме rv2·9B, где runs был сломан стендом.
- «python3 … no network; it can write only in scratch/» — верно (sandbox-exec deny default, sandbox.py:71-98). «modules in src/ can be imported» — 74 команды с импортом harness/hooks/bridge, 5 из них — ModuleNotFoundError из-за пути.
- «Paths are checked to exist; line numbers and quotes are not checked» — верно (evidence.py:123-150); проверяется только первое слово элемента до «:», если похоже на путь.
- «The context is not cleared» — верно (CLEAR_AT None; заглушек 0).
- «bash can be called 40 times, then the session ends after a few turns» — в 40 идут и отбивки, и повторы, и отказы разбора: исполнено в среднем 24,0 / 23,2 / 20,8 / 19,9 / 30,9 команд (rv2·9B / rv2·27B / rv3 / rv4b / rv5), отбивок 9,8 / 4,2 / 8,2 / 9,4 / 0 на сессию (peek3.py). «a few turns» — до 4 ходов финала (+ до 2 не в счёт). Финал по окну (52000) и по трём повторам подряд здесь не упомянут; так в финал вошли 13 сессий из 64.
- Пример «An example of the tools» — выдуманная система (convert, рецепты); форма вывода runs в нём совпадает с настоящей. 1 раз модель вставила в команду буквально `bash: runs show …` (таблица C).
- «README.md describes the layout» — верно; README вида при этом говорит про src/ «This is what you edit», а писать ревьювер может только в scratch/.

### 2.2. Первое сообщение (user)

Собирается в prompt.py:232-239 (`first_user`), шаги — views.py:125-130 (`steps_text`: `bin/runs steps N` с RUNS_OUT_CHARS = 10^7, т. е. без обрезки), вызов — session.py:29.

Шаблон (rv2, rv5, develop):

```text
Investigate failed run {n} in this repository: what went wrong in it, as the environment's responses show it, and what in the harness, if anything, made it fail or could have prevented it. Here is the run step by step, as runs steps {n} prints it:

{вывод runs steps n}

Call finish when you are done.
```

rv3 (ветка feature/researcher-per-run-src, prompt.py:238-241 той ветки; views.src_text) — перед «Call finish…» вставлено:

```text

The harness, as it is in this repository (README.md and every file of src/, with line numbers):

==> README.md <==
     1	# …
==> src/{file} <==
     1	…
```

rv4b (ветка feature/researcher-per-run-contrast-nosrc, prompt.py:242-247 той ветки; views.contrast_text) — перед «Call finish…» вставлено:

```text

For comparison, the passed run most similar to it, step by step, as runs steps {m} prints it:

{вывод runs steps m}
```

Реальный пример (rv2·9B, `r6_final_s1_9b_r4-6-7-12-18_run6_s1`, 1999 символов шагов; самый короткий из записанных):

```text
Investigate failed run 6 in this repository: what went wrong in it, as the environment's responses show it, and what in the harness, if anything, made it fail or could have prevented it. Here is the run step by step, as runs steps 6 prints it:

logs/run_6.jsonl: 53 lines, 9 model calls; results.jsonl: {"run": 6, "ok": false, "reason": "wrong result"}
lines 1-24:
  bridge fill (line 1)
    template: src/starting_prompt.md
    slots.main_user.first_name: Ronald
    slots.main_user.last_name: Harrison
    slots.main_user.email: ron.harrison@gmail.com
    slots.main_user.phone_number: 3546176171
    slots.app_descriptions: [ ⏎ { ⏎ "name": "api_docs", ⏎ "description": "An app to search and explore API documentation." ⏎ }, ⏎ { ⏎ "name": "supervisor", ⏎ "description": "An app to acc…
    slots.instruction: Mark "Learning to cook a signature dish from scratch" in my Bucket List Simple Note as done.
  prompt: lines 2-24
calls: number @line  what the model sent → first line of the next env message; [..] other events before the next call (not marked: bridge execute, which follow most calls)
1 @25 print(apis.api_docs.show_api_descriptions(app_name='simple_note')) → Output: [ { "name": "show_account",
2 @28 print(apis.api_docs.show_api_doc(app_name='simple_note', api_name='logi… → Output: { "app_name": "simple_note",
3 @31 print(apis.api_docs.show_api_descriptions(app_name='supervisor')) → Output: [ { "name": "show_active_task",
4 @34 passwords=apis.supervisor.show_account_passwords() → Output: [ { "account_name": "amazon",
5 @37 matching = [account_password for account_password in passwords if accou… → Output: { "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJzaW1wbGVfbm90…
6 @40 search_result = apis.simple_note.search_notes(access_token=login_result… → Output: [ { "note_id": 318,
7 @43 note_content = apis.simple_note.show_note(access_token=login_result["ac… → Output: { "note_id": 318,
8 @46 # My Bucket List ([x] = done, [ ] = not done)) (+1 more code blocks) → Output: {"message": "Note updated."}
9 @49 apis.supervisor.complete_task(answer="Note updated.") → Output: Execution successful. [harness: The task was marked finished.]
last line (53): {"event": "bridge", "call": "end", "reason": "finished"}

Call finish when you are done.
```

Что утверждает и верно ли: «as runs steps {n} prints it» — в сессии `runs steps N` печатает с RUNS_OUT_CHARS = 8000 и режет строки по ширине `budget / число вызовов` (bin/runs:488-511). Из 20 пар (вид, run) текст совпадает дословно с выводом в bash в 5; в 14 bash-вывод режет строки шагов короче (`… AVA…` вместо полной строки); для run 19 (AppWorld, 414 вызовов) первое сообщение несёт 61984 символа шагов, а `runs steps 19` в bash показывает вызовы 1-85 и `[calls 1-85 of 414 shown; next: runs steps 19 86-]` (steps_check.py). Шапки `runs steps` внутри первого сообщения в счёт вхождений таблицы E не входят.

Неиспользуемые варианты первого сообщения: FIRST_USER (prompt.py:71-72, без шагов), CAUSE_FIRST (prompt.py:164-165), многопрогонный `runs steps {n}:\n…` (prompt.py:239) — в сессии всегда один run.

### 2.3. Инструменты

В meta записаны только имена (`bash, report, finish`); схемы ниже получены вызовом `build_tools()` под политикой final (tools_dump.py) — тем же кодом, что дал совпавший системный промпт. Собираются в prompt.py:254-277 (описание evidence — EV_FREE_DESC, prompt.py:18-20). В финальной фазе запрос несёт только report и finish (FINAL_TOOLS, policy.py:46; turn.py:18).

```json
[
 {
  "type": "function",
  "function": {
   "name": "bash",
   "description": "Run a shell command in the working directory. Pipes, ';', '&&', '||', $(...), for/while loops and if work; only scratch/ can be written. Long output is truncated: use grep -n, sed -n 'a,bp', head, tail.",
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
   "name": "report",
   "description": "Record one finding with evidence. Call it as soon as a finding is supported; several report calls in one reply are fine.",
   "parameters": {
    "type": "object",
    "properties": {
     "kind": {
      "type": "string",
      "enum": [
       "problem",
       "pattern",
       "meta"
      ]
     },
     "observation": {
      "type": "string",
      "description": "What you found and why it matters"
     },
     "evidence": {
      "type": "array",
      "items": {
       "type": "string"
      },
      "description": "What supports the finding, in free form: a short quote with the path of its file (e.g. logs/run_N.jsonl: <short quote>), 'path:line', 'path:start-end' or a path; paths are checked to exist"
     }
    },
    "required": [
     "kind",
     "observation",
     "evidence"
    ]
   }
  }
 },
 {
  "type": "function",
  "function": {
   "name": "finish",
   "description": "End the investigation.",
   "parameters": {
    "type": "object",
    "properties": {}
   }
  }
 }
]
```

Что утверждают: bash — «only scratch/ can be written. Long output is truncated» — верно. report — «paths are checked to exist» — верно (только путь в начале элемента). finish — верно. Отдельного инструмента runs нет (RUNS_MODE = "bash"); модель 2 раза вызвала `runs` как инструмент и получила «unknown tool», 1 раз — отбивку.

## 3. Тексты, которые обвязка вставляет в разговор

Порядок — по ходу вызова: отбивка → разбор вызова → разбор команды → исполнение → вывод runs → заметки → обрезка → приписки цикла → report → finish → сообщения от имени user (финал, ответ без вызова). Столбец «Пришло»: всего, затем по сериям «вхождений/сессий»; знаменатели сессий: rv2·9B 40, rv2·27B 20, rv3·9B 40, rv4b·9B 40, rv5·9B 14. «0 — мёртвая (…)» — ветка выключена настройкой; «0 — достижима, не встретилась» — при нынешних настройках может сработать, но в логах её нет. Отказы разбора: `/bin/bash -n` (только синтаксис) принимает все 37 строк, отклонённых как «not allowed» / «sed -i» / запись, и отвергает все 11 «unbalanced …» (bash_n.py).

#### A. Перед исполнением bash: отбивка дневника (nudge.gate, вызывается из tools.py:26)

| № | Текст (шаблон) | Когда появляется | Где | Пришло модели: вхождений/сессий | Что утверждает; верно ли при нынешних числах |
|---|---|---|---|---|---|
| 1 | `Not run: {N} calls since your last report. First record with report what the outputs so far have shown about why runs fail (a partial finding counts; a later report can sharpen it), then run the command again.` | Вызов с именем bash или runs вне финала, когда since_report ≥ BOUNCE_AFTER = 5 (rv2–rv4b; в rv5 BOUNCE_AFTER = None). since_report растёт на каждом вызове любого инструмента (turn.py:105) и обнуляется только принятым report (tools.py:234). Команда не исполняется; вызов списывается из 40 (BOUNCE_CHARGE = "all", nudge.py:45-46). | nudge.py:36-40 (текст 38-40) | **1184**: rv2·9B 393/40; rv2·27B 84/20; rv3·9B 329/40; rv4b·9B 378/40 | {N} = все вызовы с последнего принятого report, включая сами отбитые и отклонённые report: у 9B N от 5 до 23, у 27B 5–6. «since your last report» — принятого report ещё не было ни одного в 105 / 23 / 75 / 101 отбивках (rv2·9B / rv2·27B / rv3 / rv4b). Сразу после отклонённого report: 40 / 0 / 13 / 49. Что отбивка тратит один из 40 вызовов bash, не сказано ни здесь, ни в системном промпте; доля отбивок в счётчике 40 за сессию: в среднем 0,28 / 0,14 / 0,27 / 0,30, максимум 0,62. «then run the command again» — верно: после принятого report следующие 5 вызовов исполняются. 1 раз (rv4b) пришла на вызов несуществующего инструмента `runs` вместо «unknown tool» (gate проверяет имя раньше, чем есть ли такой инструмент, nudge.py:25). |
| 2 | `Not run: {N} calls since your last report.` | BOUNCE_TEXT = "terse" | nudge.py:37 | 0 — мёртвая (BOUNCE_TEXT = "long") | — |
| 3 | `Not run: {b} of {BASH_LIMIT} bash calls are used. Before going on, record with report each finding you have so far (partial ones count; later reports can sharpen them), then run the command again.` | DRAFT_AT — номера вызовов | nudge.py:33-35 | 0 — мёртвая (DRAFT_AT = None) | — |
| 4 | `Not run. In the reply itself, before the call, write what you saw in the last output and what this command will check; then call it.` | SAY_FIRST — минимум символов текста перед bash | prompt.py:157-158 (SAY_MSG), tools.py:20-25 | 0 — мёртвая (SAY_FIRST = None) | — |

#### B. Разбор вызова инструмента (tools.py)

| № | Текст (шаблон) | Когда появляется | Где | Пришло модели: вхождений/сессий | Что утверждает; верно ли при нынешних числах |
|---|---|---|---|---|---|
| 5 | `Error: {ExceptionType}: {message[:300]}` | Исключение в обработке любого вызова | tools.py:30-33 | 0 — достижима, не встретилась | — |
| 6 | `Error: could not parse the arguments as JSON ({e}). Call the tool again with valid JSON arguments.` | Аргументы не JSON-объект | tools.py:38-45 | 0 — достижима, не встретилась | — |
| 7 | `Error: unknown tool '{name}'. Tools: bash, report, finish.` (в финале: `Tools: report, finish.`) | Имя инструмента не из списка | tools.py:60-63 | **4**: rv2·9B 2/2; rv3·9B 1/1; rv4b·9B 1/1 | Список верен. Пришло на `runs` ×2 (в системном промпте runs — «a program in bash»), `python3` ×1 (в финале), ×1 на имя-команду (модель положила весь `cd src && python3 -c "…"` в имя инструмента). |
| 8 | `Error: bash is no longer available. Record your findings with report, then call finish.` | bash в финальной фазе (в запросе финала уже только report и finish, turn.py:18) | tools.py:87-90 | **37**: rv2·9B 10/8; rv3·9B 9/7; rv4b·9B 8/6; rv5·9B 10/5 | Верно. В счётчик 40 не идёт. |
| 9 | `Error: all {BASH_LIMIT} bash calls are used; this command was not run. Record your findings with report, then call finish.` | bash_calls ≥ 40 внутри того же ответа (финал включается только после хода, phase.py:41-42), BASH_LIMIT = 40 | tools.py:91-95 | **1**: rv2·9B 1/1 | Верно («all 40»). |
| 10 | `Error: bash needs a 'command' string.` | Нет строки command | tools.py:98-99 | 0 — достижима, не встретилась | Вызов при этом уже списан из 40 (tools.py:96 стоит раньше). |
| 11 | `Don't repeat yourself.` | Команда (с точностью до пробелов) уже исполнялась в этой сессии — на любом расстоянии: выводы не чистятся (CLEAR_AT = None), так что `run.cleared` пуст. Не исполняется; списывается из 40 (tools.py:96 до проверки); три подряд (REPEAT_STOP = 3) → финал по причине «loop» (tools.py:128-129, phase.py:35-38). | cfg.py:73; tools.py:100-103, 119-130 | **41**: rv2·9B 2/2; rv2·27B 36/11; rv3·9B 1/1; rv4b·9B 2/2 | Текст ничего не утверждает о фактах; что команда не исполнена, что вызов списан и что третий повтор подряд закрывает bash — не сказано. 27B: 8 из 20 сессий ушли в финал этим путём. Что было в первом выводе повторённых команд: 27B — 28 обычный вывод, 8 «(no output)»; rv4b — 1 повтор команды, которая в первый раз была отказом разбора («Error: …»); rv3 — 1 повтор команды со scratch/ (файл там мог измениться). |
| 12 | `This is the same command as tool call {k}, and the files have not changed, so the result is the same:\n{первые 600 символов}\n\nTo learn something new, run a different command (another file, another range with sed -n, another pattern), or record what you have found.` | REPEAT_STOP пуст | tools.py:131-135 | 0 — мёртвая (REPEAT_STOP = 3) | — |

#### C. Отказы разбора команды (check.py, приходят как `Error: …`, sandbox.py:246/252; каждый уже списан из 40, tools.py:96)

| № | Текст (шаблон) | Когда появляется | Где | Пришло модели: вхождений/сессий | Что утверждает; верно ли при нынешних числах |
|---|---|---|---|---|---|
| 13 | `Error: '{p}' is not allowed. Allowed programs: :, [, [[, awk, basename, break, cat, cd, column, comm, command, continue, cut, diff, dirname, echo, expr, false, find, grep, head, jq, ls, nl, od, paste, printf, pwd, python3, read, rev, runs, sed, seq, sort, tail, test, tr, true, uniq, wc, which, xargs, xxd` | Первое слово простой команды (после разбора check._scan) не из белого списка | check.py:379-380 | **28**: rv2·9B 6/3; rv3·9B 9/7; rv4b·9B 8/4; rv5·9B 5/4 | Список верен. {p} — первое слово куска, как его нарезал разбор: в 16 из 28 это не то, что модель писала командой — `pythonn` ×10, `python)[1].strip() if ` ×2, `python,more`, `n`, `\s*\[` (обратные кавычки внутри "…" в коде python3 -c разобраны как подстановка; bash -n эти строки тоже принимает как подстановку), `X` ×1 (внутренняя заглушка разбора: `done < <(jq …)` — допустимый bash, отклонён). Остальные 12: file ×5, sleep, case, type, python, runsr, show (функция оболочки), `bash:` (модель скопировала форму «bash: runs …» из примера в системном промпте). `/bin/bash -n` принимает все 30 строк этого и следующего типов (bash_n.py). |
| 14 | `Error: sed -i is not allowed: only scratch/ can be written (> scratch/NAME, or from python3); everything else is read-only and there is no /tmp` | sed -i / -I / --in-place | check.py:386-387 (+21-22) | **2**: rv3·9B 1/1; rv5·9B 1/1 | Верно. |
| 15 | `Error: '{op}{target}': only scratch/ can be written (> scratch/NAME, or from python3); everything else is read-only and there is no /tmp` | Перенаправление вывода не в /dev/null и не в относительный scratch/… | check.py:225-240 (+21-22) | **7**: rv2·9B 2/2; rv3·9B 2/1; rv4b·9B 2/2; rv5·9B 1/1 | 4 из 7 — в /tmp (верно: /tmp нет). 3 из 7 — в `/scratch/…`: отказ, хотя для чтения «/» в bash и python3 — корень вида (sandbox.py:196-225, site/sitecustomize.py), и `/scratch/x` там означает тот же scratch/x. |
| 16 | `Error: unbalanced quotes` | Нет закрывающей кавычки | check.py:137, 145 | **10**: rv2·9B 7/6; rv3·9B 1/1; rv4b·9B 1/1; rv5·9B 1/1 | Верно: `/bin/bash -n` тоже отвергает все 10 строк. |
| 17 | `Error: unbalanced $((` | Нет `))` | check.py:100-102 | **1**: rv2·9B 1/1 | Верно (bash -n отвергает). |
| 18 | `` Error: the here-document delimiter {WORD} is unquoted, so bash would expand $, ` and \ in its text; quote it: <<'{WORD}' `` | Тело here-doc с $ ` \ при некавыченном разделителе (PYTHON = True) | check.py:69-71 | **1**: rv2·9B 1/1 | Верно как описание bash; сама строка для bash допустима (bash -n принимает). |
| 19 | `Error: the command contains a NUL byte (\x00); shell commands cannot contain it` | NUL в команде | check.py:407-408 | 0 — достижима, не встретилась | — |
| 20 | `Error: the command contains characters that are not valid UTF-8 (a lone surrogate); retype it` | Одиночный суррогат | check.py:409-412 | 0 — достижима, не встретилась | — |
| 21 | `Error: the command is {L} characters long; the limit is 8000. Split it into shorter commands` | Длина > MAX_CMD = 8000 | check.py:413-414 | 0 — достижима, не встретилась | — |
| 22 | `Error: command substitution inside ${...} or $((...)) is not supported; assign it to a variable first: v=$(...)` | `$(`/`` ` `` внутри `${…}` или `$((…))` | check.py:77-78, 103-104, 179-180 | 0 — достижима, не встретилась | — |
| 23 | `Error: command substitutions are nested more than 100 levels deep` | Вложенность > MAX_DEPTH = 100 | check.py:113-114 | 0 — достижима, не встретилась | — |
| 24 | `Error: unbalanced ${` | Нет `}` | check.py:176-178 | 0 — достижима, не встретилась | — |
| 25 | `Error: here-strings (<<<) are not supported (bash needs a temporary file for them); pipe the text instead: printf '%s\n' TEXT | ...` | `<<<` (при PYTHON = True) | check.py:200-202 | 0 — достижима, не встретилась | — |
| 26 | `` Error: here-documents (<<) are not supported inside $(...) or `...` `` | here-doc внутри подстановки | check.py:204-205 | 0 — достижима, не встретилась | — |
| 27 | `Error: a here-document needs a word after <<, e.g. <<'EOF'` | `<<` без слова | check.py:206-208 | 0 — достижима, не встретилась | — |
| 28 | `Error: here-documents (<<) are not supported here` (при PYTHON = False: `…; pass text with echo or printf through a pipe`) | `<<` в разборе без here-doc | check.py:216-218 (HEREDOC_MSG 28) | 0 — мёртвая (PYTHON = True: lift_heredocs (sandbox.py:241-248) снимает все `<<` до этой проверки) | — |
| 29 | `Error: output process substitution >(...) is not supported; use a pipe` | `>(` | check.py:223-224 | 0 — достижима, не встретилась | — |
| 30 | `Error: background jobs ('&') are not allowed` | одиночный `&` | check.py:254-255 | 0 — достижима, не встретилась | — |
| 31 | `` Error: a line break inside $(...) or `...` follows a here-document (<<) on the same line `` | перевод строки в подстановке после here-doc | check.py:262-264 | 0 — достижима, не встретилась | — |
| 32 | `Error: unbalanced '$('` / `` unbalanced '`' `` / `unbalanced '[['` | незакрытая подстановка или `[[` | check.py:275-278 | 0 — достижима, не встретилась | — |
| 33 | `Error: cannot parse: {shlex error}` | shlex не разобрал кусок | check.py:421-424 | 0 — достижима, не встретилась | — |
| 34 | `Error: loops must look like: for f in logs/*; do head -n 3 "$f"; done` | for без `NAME in` | check.py:429-431 | 0 — достижима, не встретилась | — |
| 35 | `Error: 'report' is a separate tool, not a shell command: call the report tool directly instead of bash, e.g. report(kind="pattern", observation="...", evidence=["logs/run_N.jsonl: <short quote>", "src/FILE:12-30"]).` (для finish — без примера) | report/finish как команда оболочки | check.py:374-376 | 0 — достижима, не встретилась | — |
| 36 | `Error: '{p}' writes files: only scratch/ can be written (…)` | tee, cp, mv, rm, mkdir, touch … (WRITE_PROGS) | check.py:377-378 | 0 — достижима, не встретилась | Утверждает, что scratch/ доступен для записи, но и туда эти программы не пускает (отказ по имени программы). |
| 37 | `Error: command works here only as command -v NAME (where a program is)` | `command` без -v/-V | check.py:381-382 | 0 — достижима, не встретилась | — |
| 38 | `Error: xargs can only run a program from the list, not '{p}'; use a loop instead: ... | while read f; do ...; done` | xargs со встроенной командой | check.py:383-385 | 0 — достижима, не встретилась | — |
| 39 | `Error: awk -f (program from a file) is not allowed; give the program inline` | awk -f | check.py:340-341 | 0 — достижима, не встретилась | — |
| 40 | `Error: awk may only read and print (no system(), getline, or print/printf output to files or commands with > or |)` | system/getline/вывод print в файл | check.py:348-349 | 0 — достижима, не встретилась | — |
| 41 | `Error: find actions like -exec/-delete are not allowed; pipe the file list into grep, head, xargs or a for loop` | find -exec/-delete/-fprint… | check.py:390-391 | 0 — достижима, не встретилась | — |
| 42 | `Error: sort -o is not allowed: only scratch/ can be written (…)` | sort -o | check.py:392-393 | 0 — достижима, не встретилась | — |
| 43 | `Error: diff can only compare two files here (for piped input or <(...) it needs a temporary file, and nothing can be written). To compare command outputs use comm: comm -3 <(cmd1 | sort) <(cmd2 | sort)` | diff с пайпом / <(…) / - | check.py:394-397 | 0 — достижима, не встретилась | «nothing can be written» расходится с системным промптом (запись в scratch/ разрешена). |

#### D. Исполнение и форма вывода (sandbox.py)

| № | Текст (шаблон) | Когда появляется | Где | Пришло модели: вхождений/сессий | Что утверждает; верно ли при нынешних числах |
|---|---|---|---|---|---|
| 44 | `Error: the command did not end within 20s and was stopped (a search over many files, or a program that does not end).` | CMD_TIMEOUT = 20 с | sandbox.py:281-283 | 0 — достижима, не встретилась | — |
| 45 | `(no output, exit code {rc})` | Пусто, код ≠ 0 | sandbox.py:288-289 | **9**: rv2·9B 4/3; rv2·27B 4/2; rv3·9B 1/1 | Верно. |
| 46 | `(no output)` | Пусто, код 0 | sandbox.py:290-291 | **88**: rv2·9B 28/18; rv2·27B 10/6; rv3·9B 29/13; rv4b·9B 14/9; rv5·9B 7/5 | Верно. |
| 47 | `{stdout}\n[stderr]\n{stderr}` | stderr не пуст (хвост `xargs … signal 13` вырезан, sandbox.py:286) | sandbox.py:287 | **440**: rv2·9B 150/39; rv2·27B 1/1; rv3·9B 145/34; rv4b·9B 80/31; rv5·9B 64/11 | Верно. Порядок: сначала весь stdout, потом весь stderr (не как шли). |
| 48 | `bash: …` вместо `/bin/bash: line {N}: …`; пути: корень вида → `/`, nrhsi/bin → `/usr/local/bin`, каталог python → `/usr/local` | Всегда (переписывание текста вывода) | sandbox.py:228-232 | **23**: rv2·9B 2/2; rv3·9B 3/3; rv4b·9B 17/1; rv5·9B 1/1 | Счёт — выводы с строкой «bash: …» (17 из 23 — одна сессия rv4b с `cd /app`). Утверждает «/» = корень вида, что совпадает с поведением cd/ls/cat (sandbox.py:196-225), но не с проверкой путей report (см. rej_nofile, раздел I). |
| 49 | `/bin/bash: /usr/local/bin/runs: /Users/user/Projects/nrhsi/nrhsi/bin/python3: bad interpreter: Operation not permitted` | rv2: шебанг bin/runs в fc9d916 указывал на bin/python3 основного дерева; поправлено в bac3bd3 (05:52) до прогона 27B | поломка стенда, не текст обвязки | **28**: rv2·9B 27/25; rv2·27B 1/1 | rv2·9B: runs не работал ни в одной сессии (ни одного вывода runs за 40 сессий); у 27B — только в первой сессии. |
| 50 | `[note: scratch/ held {N} MB, over the 64 MB limit, and was emptied]` | scratch/ > SCRATCH_MAX = 64 МБ | sandbox.py:302-320 | 0 — достижима, не встретилась | — |

#### E. Программа runs (nrhsi/bin/runs; RUNS_OUT_CHARS = 8000 из sandbox.py:259, свой запас RESERVE = 300)

| № | Текст (шаблон) | Когда появляется | Где | Пришло модели: вхождений/сессий | Что утверждает; верно ли при нынешних числах |
|---|---|---|---|---|---|
| 51 | `runs — the run logs, message by message (a message = one line of logs/run_N.jsonl, printed raw)` … (весь HELP, 25 строк) | `runs -h` / `--help` / `help` | bin/runs:21-45, 642-644 | **6**: rv3·9B 1/1; rv4b·9B 3/3; rv5·9B 2/2 | HELP: «-E, -n accepted, change nothing»; «PATTERN is a regular expression (Python syntax)» — при ошибке в регулярке шаблон молча ищется как текст (bin/runs:588-591), этого HELP не говорит. |
| 52 | `run  ok  reason  messages  chars` + строки `{run}  {ok}  {reason}  {lines}  {chars}` | `runs` без аргументов | bin/runs:168-195 | **23**: rv2·27B 6/6; rv3·9B 10/10; rv4b·9B 4/4; rv5·9B 3/3 | Верно. В виде 1 проваленный и 24 (ALFWorld) / 4 (AppWorld) пройденных. |
| 53 | `(not in results.jsonl)` | run_N.jsonl без строки в results.jsonl | bin/runs:183 | 0 — достижима, не встретилась | — |
| 54 | `--- {k} {event [call|role]} ({L} chars)\n{строка jsonl как есть}` | `runs show N …` | bin/runs:269-282 | **245**: rv2·27B 149/16; rv3·9B 59/22; rv4b·9B 23/9; rv5·9B 14/6 | Верно: k = номер строки файла. |
| 55 | `[shown {c1}-{c2} of {L} chars; more: runs show {n} {k} --chars {c2+1}-]` | Сообщение длиннее PART = 4000 символов | bin/runs:279-281 | **32**: rv2·27B 26/8; rv3·9B 4/3; rv4b·9B 2/2 | Верно. |
| 56 | `[messages {a}-{last} of {a-b} shown; next: runs show {n} {last+1}-{b}]` | Вывод дошёл до 7700 символов | bin/runs:283-293 | **82**: rv2·27B 50/12; rv3·9B 19/8; rv4b·9B 10/5; rv5·9B 3/2 | Верно. |
| 57 | `no messages with {role R | event E} in messages {a}-{b} of logs/run_{n}.jsonl` | Фильтр --role/--event пуст | bin/runs:261-264 | **1**: rv5·9B 1/1 | Верно. |
| 58 | `logs/run_{n}.jsonl is empty` | Пустой лог | bin/runs:249-250 | 0 — достижима, не встретилась | — |
| 59 | `logs/run_{n}.jsonl: {L} lines, {C} model calls; results.jsonl: {строка}` | `runs steps N` (и в первом сообщении) | bin/runs:453 | **37**: rv2·27B 16/8; rv3·9B 10/10; rv4b·9B 5/5; rv5·9B 6/6 | Верно. |
| 60 | `lines 1-{k}:` + `  {event} (line {x}): …` / `  {event}: lines {a}-{b}` / поля `    {field}: …` | steps с первого вызова | bin/runs:454-482 | **35**: rv2·27B 16/8; rv3·9B 8/8; rv4b·9B 5/5; rv5·9B 6/6 | Верно. |
| 61 | `calls: number @line  what the model sent → first line of the next env message  (tool {name}); [..] other events before the next call (not marked: {kinds}, which follow most calls)` | steps | bin/runs:483-486 | **36**: rv2·27B 17/8; rv3·9B 8/8; rv4b·9B 4/4; rv5·9B 7/6 | Верно. |
| 62 | `[calls {a}-{k} of {C} shown; next: runs steps {n} {k+1}-]` | Строки не влезли в 7700 | bin/runs:520-521 | 0 — достижима, не встретилась | — |
| 63 | `last line ({L}): {последняя строка лога, до 600 символов}` | steps до последнего вызова | bin/runs:487, 522-523 | **31**: rv2·27B 15/9; rv3·9B 6/6; rv4b·9B 4/4; rv5·9B 6/5 | Верно. |
| 64 | `logs/run_{n}.jsonl has {L} lines and no model replies` | Лог без ответов модели | bin/runs:421-422 | 0 — достижима, не встретилась | — |
| 65 | `logs/run_{k}.jsonl:{j} {event…}: …{150 символов вокруг}…` | `runs grep PATTERN [N…]` | bin/runs:607-621 | **9**: rv2·27B 3/3; rv3·9B 4/2; rv4b·9B 1/1; rv5·9B 1/1 | Верно. |
| 66 | `  [+{x} more places in this message: runs show {k} {j}]` | > 3 сниппетов в сообщении | bin/runs:619-620 | 0 — достижима, не встретилась | — |
| 67 | `[matches {a}-{b} of {N} shown; next: runs grep … --skip {b}]` | Совпадения не влезли в 7700 | bin/runs:634-637 | **1**: rv3·9B 1/1 | Верно; `--skip` в HELP и системном промпте не описан. |
| 68 | `no matches for {pattern} in {runs N … | any run}` | Нет совпадений | bin/runs:622-623 | **2**: rv3·9B 2/2 | Верно. |
| 69 | `logs/run_{k}.jsonl: {t} matches in {m} messages` | `runs grep -c` | bin/runs:597-606 | 0 — достижима, не встретилась | — |
| 70 | `all {N} matches were shown before --skip {s}` | --skip за концом | bin/runs:632-633 | 0 — достижима, не встретилась | — |
| 71 | `[stderr]\nruns: unknown command '{x}' (runs --help)` | Первое слово не show/grep/steps/help (модель писала `runs 40` и т. п.) | bin/runs:655-658 | **12**: rv3·9B 5/5; rv4b·9B 3/3; rv5·9B 4/4 | Верно. |
| 72 | `runs: unexpected '{x}': one range per command, written like 18-21 (runs --help)` | Второй диапазон в show | bin/runs:245-246 | **1**: rv3·9B 1/1 | Верно. |
| 73 | `runs: logs/run_{n}.jsonl has {T} messages (lines 1-{T})[; numbering starts at 1]` | Начало диапазона за пределами | bin/runs:252-253 | **1**: rv3·9B 1/1 | Верно. |
| 74 | Прочие ошибки runs (stderr, `runs: …`): `no logs/results.jsonl found; run runs from the working directory`; `'{x}' is not a run number[; usage: runs {cmd} N ...  e.g. runs {cmd} …]`; `there is no logs/run_{n}.jsonl here (runs lists the runs)`; `usage: runs show N [A-B] [--tail K] [--role R[,R]] [--chars A-B]`; `{opt} needs a value`; `--tail needs a number of messages, e.g. --tail 6`; `--chars needs a range like 4001- or 4001-8000`; `unexpected '{x}' (runs --help)`; `--chars works on one message: runs show N 12 --chars 4001-`; `message {k} has {L} chars`; `usage: runs steps N [A-B]   (A-B: model calls, e.g. runs steps 4 20-)`; `unexpected '{x}': runs steps N [A-B]`; `logs/run_{n}.jsonl has {C} model calls (1-{C})`; `grep: invalid option -- '{c}'\nusage: runs grep [-i] [-c] PATTERN [N ...]`; `usage: runs grep [-i] [-c] PATTERN [N ...]   e.g. runs grep -i "error" 12 33` | Соответствующие ошибки аргументов | bin/runs:61, 136, 154-155, 162, 209, 219, 222, 234, 248, 266, 275, 410, 418, 443, 560, 579-586, 595 | 0 — достижима, не встретилась | — |

#### F. Заметки к выводу bash (notes.py; приписываются после обрезки как `\n[note: …]`, sandbox.py:328-329)

| № | Текст (шаблон) | Когда появляется | Где | Пришло модели: вхождений/сессий | Что утверждает; верно ли при нынешних числах |
|---|---|---|---|---|---|
| 75 | `[note: these are macOS/BSD utilities; GNU-only options do not exist here.]` | stderr содержит `illegal/invalid/unrecognized option` или `unknown primary` | notes.py:102-103 | **6**: rv2·9B 2/2; rv3·9B 3/3; rv4b·9B 1/1 | Верно (в 4 из 6 — `cat -A`). |
| 76 | `[note: BSD grep has no -P; use grep -E (write [0-9] for \d).]` | grep -P | notes.py:98 | 0 — достижима, не встретилась | — |
| 77 | `[note: BSD find has no -printf; print the paths and shorten them with basename, dirname or sed.]` | find -printf | notes.py:99-100 | 0 — достижима, не встретилась | — |
| 78 | `[note: BSD head needs a count of at least 1.]` | head -n 0 | notes.py:101 | 0 — достижима, не встретилась | — |
| 79 | `` [note: `{p}` was given no file and nothing was piped into it, so it read nothing (input comes only from files and pipes here). Name the file, e.g. {пример}] `` | Фильтр без файла и без пайпа | notes.py:69-71 | **2**: rv2·9B 1/1; rv3·9B 1/1 | Верно (stdin — /dev/null). |
| 80 | `` [note: if {$VAR | the $(...) result} was empty, `{p}` got no file name and read nothing (there is no input here except files and pipes); check it, e.g. echo "[{$VAR}]"] `` | Единственный аргумент-файл — переменная, вывод пуст | notes.py:72-80 | 0 — достижима, не встретилась | — |
| 81 | `` [note: `read` got no input: nothing is piped into it and there is no other input here. Pipe a list into the loop, e.g. ls logs | while read f; do ...; done] `` | read без входа | notes.py:61-64 | 0 — достижима, не встретилась | — |
| 82 | `[note: logs/results.jsonl lists the runs in this directory.]` | `No such file` на logs/run_N.jsonl, которого нет в виде | notes.py:88-94 | **1**: rv3·9B 1/1 | Верно. |

#### G. Обрезка вывода (notes.clip, OUT_CHARS = 8000)

| № | Текст (шаблон) | Когда появляется | Где | Пришло модели: вхождений/сессий | Что утверждает; верно ли при нынешних числах |
|---|---|---|---|---|---|
| 83 | `` [output truncated: showing the first 8000 of {N} characters, {M} lines; shown: lines 1-{k} of the output. To read on: `{cmd} | sed -n '{k+1},{k+150}p'`. Or narrow it with grep -n.] `` (несколько частей — `{ cmd; } | …`) | Вывод > 8000, команда однострочная ≤ 200 символов без `#` | notes.py:180-186, 212-216 | **153**: rv2·9B 46/22; rv2·27B 11/8; rv3·9B 27/18; rv4b·9B 47/24; rv5·9B 22/7 | {k} — число целых строк в показанных 8000 символах; строка k+1 показана частично и в «lines 1-k» не входит, «To read on» начинает с неё — верно. Подсказка — новый вызов bash (из 40). |
| 84 | `` [output truncated: showing the first 8000 of {N} characters, {M} lines; shown: lines 1-{k} of the output. To read on: run the same command again with `| sed -n '{k+1},{k+150}p'` added at the end (wrap it as { ...; } if it has several parts). Or narrow it with grep -n.] `` | То же, команда многострочная / длиннее 200 / с `#` | notes.py:182-183, 212-216 | **153**: rv2·9B 40/24; rv2·27B 2/1; rv3·9B 53/21; rv4b·9B 44/23; rv5·9B 14/10 | То же. |
| 85 | `` [output truncated: showing the first 8000 of {N} characters, {M} lines; shown: lines {a}-{b} of {file}, which has {nl} lines. To read on: `sed -n '{b+1},{min(end,b+150)}p' {file}`. Or narrow it with grep -n.] `` | Команда — чтение одного файла (cat F / sed -n 'a,bp' F / head / tail, можно после cd) | notes.py:134-177, 206-211, 215-216 | **63**: rv2·9B 26/14; rv2·27B 19/10; rv3·9B 5/3; rv4b·9B 11/8; rv5·9B 2/1 | Номера — строки самого файла; верно. |
| 86 | `` [output truncated: showing the first 8000 of {N} characters, {M} lines; the first line alone is longer than 8000 characters. To read on: `… | head -n 1 | cut -c 8001-16000`. Or narrow it with grep -n.] `` | В показанной части нет \n | notes.py:202-205 | **6**: rv2·9B 3/3; rv2·27B 1/1; rv3·9B 1/1; rv4b·9B 1/1 | Верно; подсказка ведёт только по первой строке. |
| 87 | `` [output truncated: showing the first 8000 of more than 200000 bytes (the command was stopped there); shown: …] `` | stdout > MAX_CAPTURE = 200000 байт — команда убита | notes.py:196-197; sandbox.py:154-180 | **1**: rv5·9B 1/1 | Верно. |

#### H. Приписки цикла к выводу (turn._notes)

| № | Текст (шаблон) | Когда появляется | Где | Пришло модели: вхождений/сессий | Что утверждает; верно ли при нынешних числах |
|---|---|---|---|---|---|
| 88 | `[note: about {est} of {CTX} context tokens used. Start wrapping up: report the findings you can support, then call finish.]` | est ≥ WARN_AT | turn.py:124-127 | 0 — мёртвая (WARN_AT = None) | — |
| 89 | `[note: {left} tool calls left. Report what you have found, then call finish.]` | tool_calls ≥ STEP_WARN = 285 (STEP_BUDGET = 300) | turn.py:128-130 | 0 — мёртвая (максимум вызовов за сессию 67: исследование кончается на 40 bash раньше) | — |
| 90 | `[note: {n} calls since your last report; {k} of 40 bash calls left. Record with report what these outputs have shown about why runs fail, or a sharper version of an earlier finding, together with your next command.]` | REMIND_EVERY | nudge.py:9-20 | 0 — мёртвая (REMIND_EVERY = None) | — |
| 91 | `[hypotheses: H1 open: …; …]` | HYPOTHESES | turn.py:133-135 | 0 — мёртвая (HYPOTHESES = False) | — |
| 92 | `[output cleared from context to save space ({lines} lines). Run the command again if you need it.]` | est ≥ CLEAR_AT, старше KEEP_RESULTS = 5 | cfg.py:21-22; context.py:10-21 | 0 — мёртвая (CLEAR_AT = None) | Шаблон есть в meta.limits.stub — это не вхождение. |

#### I. Ответы report

| № | Текст (шаблон) | Когда появляется | Где | Пришло модели: вхождений/сессий | Что утверждает; верно ли при нынешних числах |
|---|---|---|---|---|---|
| 93 | `Recorded finding #{k}.` | report принят | tools.py:228-243 | **905**: rv2·9B 272/40; rv2·27B 124/20; rv3·9B 240/40; rv4b·9B 224/40; rv5·9B 45/14 | {k} — порядковый номер принятой находки в сессии; верно. |
| 94 | `\nCited log lines, as the file has them:\n- …` (не больше 6 строк на элемент и 15 на ответ) | В принятом report есть ссылки на logs/run_N.jsonl | evidence.py:232-284; tools.py:239-242 | **269**: rv2·9B 63/19; rv2·27B 54/15; rv3·9B 68/20; rv4b·9B 59/18; rv5·9B 25/9 | Тип строки берётся из полей самой строки (event/role); верно. |
| 95 | `- {path}:{a-b} — by line: {x} event {e}[, call {c}] · …` (одна строка: `- {path}:{x} — event {e}`) | Ссылка path:line / path:a-b | evidence.py:249-268 | **249**: rv2·9B 62/18; rv2·27B 36/8; rv3·9B 68/20; rv4b·9B 58/18; rv5·9B 25/9 | Верно. |
| 96 | `- {path}: '{цитата[:40]}...' — found on line[s] {x} (event {e}), …` | Цитата без номера, найдена дословно (≥ 8 символов) | evidence.py:269-281 | **20**: rv2·9B 1/1; rv2·27B 17/8; rv4b·9B 1/1; rv5·9B 1/1 | Верно; не найденная цитата — молча пропускается (evidence.py:276-277). |
| 97 | `- {path}:{ref} — the file has lines 1-{n}` | Номер за пределами файла | evidence.py:258-261 | **3**: rv3·9B 2/2; rv4b·9B 1/1 | Находка при этом уже принята («Recorded finding #k» выше): в режиме free номера строк не проверяются (так и сказано в системном промпте). Все 3 — ссылка на строку 0. |
| 98 | `- (more items not listed)` | Больше 15 строк | evidence.py:236-239 | 0 — достижима, не встретилась | — |
| 99 | `Error: report not recorded.\n- {ошибка}\n- …\nEach evidence item is free-form text: a short quote with the path of its file, 'path:line', 'path:start-end' or a path; a path in it must exist in the directory. Fix it and call report again, e.g. report(kind="pattern", observation="...", evidence=["logs/run_N.jsonl: <short quote>", "src/FILE:12-30"])` | Есть ошибки ниже | tools.py:213-227 | **166**: rv2·9B 49/20; rv2·27B 3/3; rv3·9B 49/24; rv4b·9B 57/14; rv5·9B 8/4 | «a path in it must exist»: проверяется только первое слово до «:», если в нём есть «/» или расширение (evidence.py:119-150); путь дальше в тексте элемента не проверяется. Отклонённый report не сбрасывает счётчик отбивки (см. A). |
| 100 | `- Expected type: array[str], got: {str | dict …}` | evidence не список | evidence.py:25-31 | **91**: rv2·9B 25/12; rv3·9B 23/11; rv4b·9B 38/6; rv5·9B 5/2 | Верно: схема инструмента — array of string. Самая частая ошибка report. |
| 101 | `- evidence[{i}]: expected type: str, got: {list …}` | Элемент не строка | evidence.py:27-28 | **7**: rv2·9B 1/1; rv3·9B 5/4; rv5·9B 1/1 | Верно. |
| 102 | `- missing required argument: evidence (array[str])` | Нет evidence | evidence.py:29-30 | **1**: rv4b·9B 1/1 | Верно. |
| 103 | `- observation must be a non-empty string` | observation пуст/не строка | tools.py:178-179 | **3**: rv4b·9B 3/1 | Верно. |
| 104 | `- kind must be one of problem, pattern, meta` | kind не из enum | tools.py:176-177 | 0 — достижима, не встретилась | — |
| 105 | `- observation contains a NUL byte (\x00)` | NUL | tools.py:180-181 | 0 — достижима, не встретилась | — |
| 106 | `- evidence must be a non-empty list of strings` | Пустой список | evidence.py:130-131 | 0 — достижима, не встретилась | — |
| 107 | `- '{e}': contains a NUL byte (\x00)` | NUL в элементе | evidence.py:136-137 | 0 — достижима, не встретилась | — |
| 108 | `- '{e[:200]}': No such file: {path}. Similar: {до 3 путей вида}` | Первое слово-путь не существует | evidence.py:45-60, 143-144 | **58**: rv2·9B 21/10; rv2·27B 3/3; rv3·9B 17/11; rv4b·9B 15/10; rv5·9B 2/2 | Верно по отношению к виду. Из 61 отказа «No such file» (все варианты): 48 — путь без каталога (`results.jsonl`, `harness.py`; Similar[0] = `logs/…`/`src/…`); 4 — путь с ведущим «/» (`/logs/run_13.jsonl`), который в bash означает корень вида и там открывается; прочие — опечатки каталога (nofile.py). |
| 109 | `- '{e}': No such file: {path}` | То же, похожих нет | evidence.py:48, 60 | **2**: rv3·9B 1/1; rv4b·9B 1/1 | Верно (2 случая — файлы scratch/, которых нет). |
| 110 | `- '{e}': No such file: {path} (wildcards are not expanded)` | Путь с * ? [ | evidence.py:49-50 | **1**: rv3·9B 1/1 | Верно. |
| 111 | `- '{e}': {path} is in scratch/ (written in this session), not a file of the repository` | Путь в scratch/ | evidence.py:63-64, 146-147 | **5**: rv2·9B 3/2; rv3·9B 2/2 | Верно. |
| 112 | `- '{e}': expected 'path:line' or 'path:start-end'` / `… is too large to cite` / `… has {n} lines; cite the lines you mean, e.g. '{path}:12-30'` / `… Is a directory: {path}` / `- evidence must be a non-empty list of 'path:line' or 'path:start-end' strings` (и подсказка strict, tools.py:224-225) | EVIDENCE_MODE = strict | evidence.py:66-116 | 0 — мёртвая (EVIDENCE_MODE = "free") | — |
| 113 | `Recorded finding #{k}. The check printed:\n…` / `check must be a non-empty string: a shell command` / `the check did not run: …` / `Check printed nothing.` | EVIDENCE_MODE = check | tools.py:189-199, 236-238 | 0 — мёртвая (EVIDENCE_MODE = "free") | — |
| 114 | `Noted.` / `Error: note needs a 'text' string.` | инструмент note | tools.py:248-253 | 0 — мёртвая (NOTES = False (инструмента нет)) | — |
| 115 | `H{k} recorded.` / `H{k}: {held|refuted|unclear}.` / `Error: verdict needs an existing id (…) and result held, refuted or unclear.` | инструменты hypothesis/verdict | tools.py:256-279 | 0 — мёртвая (HYPOTHESES = False) | — |

#### J. Ответы finish

| № | Текст (шаблон) | Когда появляется | Где | Пришло модели: вхождений/сессий | Что утверждает; верно ли при нынешних числах |
|---|---|---|---|---|---|
| 116 | `Finished.` | finish; сессия кончается (остальные вызовы того же ответа не исполняются, turn.py:71-74) | tools.py:288 | **133**: rv2·9B 35/35; rv2·27B 20/20; rv3·9B 36/36; rv4b·9B 35/35; rv5·9B 7/7 | Верно. |
| 117 | `Not finished yet: a report call was not recorded (the reason is in its result). Fix it and call report again, then call finish.` | В финале есть неисправленный отклонённый report и осталось FINAL_FIX_TURNS (= 2) ходов | tools.py:282-287 | **1**: rv2·9B 1/1 | Верно. |

#### K. Сообщения обвязки от имени user (run.note_user): финал и ответы без вызова

| № | Текст (шаблон) | Когда появляется | Где | Пришло модели: вхождений/сессий | Что утверждает; верно ли при нынешних числах |
|---|---|---|---|---|---|
| 118 | `Limit reached, stop exploring. Write your findings now: one report call per finding, then finish.` | Вход в финал по любой причине: 40 вызовов bash (phase.py:41-42), 3 повтора подряд (35-38), оценка промпта ≥ HARD_AT = 52000 (session.py:103-104); после него в запросе только report и finish (turn.py:18), ходов FINAL_TURNS = 4 (+ до 2 не в счёт, пока не исправлен отклонённый report, phase.py:26-30) | cfg.py:74-75, 96; phase.py:6-10 | **64**: rv2·9B 21/21; rv2·27B 14/14; rv3·9B 11/11; rv4b·9B 11/11; rv5·9B 7/7 | Причины входа (claims.py): rv2·9B — лимит bash 21; rv2·27B — лимит 4, повторы 8, окно 2; rv3 — лимит 9, окно 2; rv4b — лимит 10, окно 1; rv5 — лимит 7. «Limit reached» в 13 случаях пришёл не по лимиту bash: про повторы и про порог окна 52000 модели нигде не сказано. Что bash больше нет, текст прямо не говорит («stop exploring»); вызовов bash в финале — 37 (группа B). Сколько ходов в финале, не сказано: 21 сессия кончилась «forced: bash limit (final turns used)» без finish (rv2·9B 5, rv3 4, rv4b 5, rv5 7). |
| 119 | `You have used all {N} bash calls.` / `You have used all 300 tool calls.` / `The context is almost full (about {est} of {CTX} tokens).` + ` bash is no longer available. Record each finding you can support with report now (several report calls in one reply are fine), then call finish. Example: report(…)` | FINAL_MSG пуст | phase.py:11-15 | 0 — мёртвая (FINAL_MSG задан) | — |
| 120 | `Your reply contained no tool call. Continue with bash, record findings with report, or call finish.` | Ответ без вызова вне финала (6 таких → конец сессии, turn.py:93-94) | turn.py:88 | 0 — достижима, не встретилась | — |
| 121 | `Your reply contained no tool call. Call report for each supported finding, then finish.` | То же в финале | turn.py:89 | 0 — достижима, не встретилась | — |
| 122 | `Your reply contained a tool call the system could not parse. Call a tool again using the tool-calling format.` | Битый вызов (`<tool_call>` / `<function=` в тексте) | turn.py:85-87 | 0 — достижима, не встретилась | — |
| 123 | `[Earlier messages were removed from your context to save space. Your summary of them:]\n\n{summary}\n\n[Findings recorded so far with report:]\n{list}` | Сжатие | context.py:110-114 | 0 — мёртвая (COMPACT = False) | — |
| 124 | `Your context is nearly full. All messages before this one will now be removed …` / `Write the summary now, as plain text.` | Сжатие | prompt.py:74-80; context.py:62-64 | 0 — мёртвая (COMPACT = False) | — |


Итог таблицы: 124 строк (часть строк объединяет близкие тексты: 16 ошибок runs — одна строка, ошибки strict-режима — одна), из них 57 пришли модели хотя бы раз, 50 достижимы при нынешних настройках, но в логах не встретились, 17 выключены настройками.

## 4. Ветки и механизмы, которые при нынешней конфигурации не срабатывают

Каждая — с настройкой, которая её выключает; «0» — подтверждено нулём вхождений в 154 сессиях вне meta (classify.py), для текста системного промпта — тем, что системный промпт во всех сессиях один (md5 2e7691b4).

Тексты, которые модель могла бы получить:

| Механизм / текст | Настройка | В логах |
|---|---|---|
| Отбивка «Not run: {N} calls since your last report. First record…» в rv5 | BOUNCE_AFTER = None (ветка nobounce, cfg.py:97) | 0 в rv5 |
| Короткая отбивка «Not run: {N} calls since your last report.» (nudge.py:37) | BOUNCE_TEXT = "long" | 0 |
| Предотчёт «Not run: {b} of 40 bash calls are used…» (nudge.py:33-35) | DRAFT_AT = None | 0 |
| Напоминание «[note: {n} calls since your last report; …]» (nudge.py:9-20) | REMIND_EVERY = None | 0 |
| «Not run. In the reply itself…» (SAY_MSG, tools.py:20-25) | SAY_FIRST = None | 0 |
| Старый ответ на повтор «This is the same command as tool call {k}…» (tools.py:131-135) | REPEAT_STOP = 3 (ветка только при пустом REPEAT_STOP) | 0 |
| «[note: about {est} of {CTX} context tokens used…]» (turn.py:124-127) | WARN_AT = None | 0 |
| «[note: {left} tool calls left…]» (turn.py:128-130) и финал «You have used all 300 tool calls.» | STEP_WARN = 285 / STEP_BUDGET = 300 при максимуме 67 вызовов за сессию: bash_limit 40 закрывает исследование раньше | 0 |
| Заглушка «[output cleared from context…]» (context.py:18-53) | CLEAR_AT = None (шаблон есть только в meta.limits.stub) | 0 |
| Сжатие: COMPACT_REQ, «Write the summary now…», «[Earlier messages were removed…]» (context.py:56-121) | COMPACT = False | 0 |
| Инструмент note и «Noted.» (prompt.py NOTE_TOOL_LINE, tools.py:248-253) | NOTES = False | 0; в списке инструментов нет |
| Инструменты hypothesis/verdict, «H{k} recorded.», «[hypotheses: …]» (tools.py:256-279, turn.py:133-135) | HYPOTHESES = False | 0; в списке нет |
| Старые сообщения финала «You have used all {N} bash calls.» / «The context is almost full…» + «bash is no longer available. Record each finding…» (phase.py:11-15) | FINAL_MSG задан | 0 |
| Ошибки evidence strict-режима и подсказка strict (evidence.py:66-116, tools.py:224-225) | EVIDENCE_MODE = "free" | 0 |
| report(kind, observation, check), «The check printed:», «Check printed nothing.» (tools.py:189-199, 236-238) | EVIDENCE_MODE = "free" | 0 |
| «here-documents (<<) are not supported here» (check.py:216-218) | PYTHON = True: lift_heredocs (sandbox.py:241-248) снимает `<<` до этой проверки | 0 |
| Инструмент runs(args) и его описание (prompt.py RUNS_TOOL_LINE, RUNS_BOTH_NOTE; tools.py:46-47, 74-82) | RUNS_MODE = "bash" | 0 (в списке нет) |

Варианты системного промпта и первого сообщения, которых нет ни в одной сессии: CTX_LINE "stub"/"notes"/"compact" (prompt.py:36-45); строка про jq (JQ_LINE, 83-84 — заменена примером runs); строка `bash(command): a read-only shell … Nothing can be written` (заменена scratch-вариантом); EV_STRICT_SYS / EV_CHECK_SYS; «the session ends after 300 tool calls» (заменено LIMIT_LINE); DIARY_LINE, HYP_LINE, TRAIL_LINE, CHECK_LINE, SAY_LINE (DIARY, HYPOTHESES, TAXONOMY, CHECKLIST, SAY_FIRST выкл.); CAUSE_JOB (CAUSE = False); PYTHON_LINE без scratch; FIRST_USER, CAUSE_FIRST и многопрогонный первый абзац (в сессии один run).

Механизмы без текста для модели, тоже не сработавшие: снимки (SNAPSHOT_DIR = None, state.py:61-73); очистка по CLEAR_TO/CLEAR_AT_LEAST; конец «forced: context estimate too large to send» (порог ctx − max_gen − 1500 = 125476 / 88612 выше hard_at 52000; ни одной такой причины конца); конец после 6 ответов без вызова (no_call = 0 во всех сессиях); повторы запроса к API (api_retries = 0).

Достижимы, но в логах не встретились ни разу (50 строк таблицы): исключение обвязки, битый JSON аргументов, bash без command; 24 отказа разбора (NUL, UTF-8, длина > 8000, подстановка в `${}`/`$(())`, глубина, `${`, `<<<`, here-doc в подстановке и без слова, `>(`, `&`, перевод строки после here-doc, незакрытые `$(`/`` ` ``/`[[`, shlex, for, report/finish как команда, tee/cp/rm…, `command`, xargs со встроенной, awk -f, awk с system/getline/выводом, find -exec, sort -o, diff с пайпом); таймаут 20 с; переполнение scratch/ 64 МБ; у runs — `(not in results.jsonl)`, пустой лог, `[calls … shown; next: runs steps …]`, лог без ответов модели, `[+k more places…]`, `grep -c`, `--skip` за концом и 16 ошибок аргументов; заметки BSD про grep -P, find -printf, head -n 0, про пустую переменную и про `read` без входа; `(more items not listed)`; отказы report по kind, NUL, пустому списку; все три ответа на реплику без вызова инструмента.

## 5. Что не удалось сопоставить

Из логов к коду:
- Все ответы инструментов report, finish и ответы на неизвестные инструменты (1210 штук) сопоставлены шаблонам; несопоставленных нет.
- Среди выводов bash эвристика «начинается с `Error`/`Not run`/`[`/`Don't`, но не шаблон» нашла 15 выводов — все это печать самой модели из python3 (`[N model call N]`, `[step N] print(…)` и т. п.), не тексты обвязки.
- `bad interpreter: Operation not permitted` (rv2) — текст bash/песочницы на сломанный шебанг, в коде обвязки его нет.
- Сообщения программ (`cat: results.jsonl: No such file or directory` — 33 вывода, трассы Python, `bash: [: : integer expression expected`, BSD usage) — вывод самих программ, обвязка их только переписывает (sandbox.py:228-232) и в опись как тексты не входят.

Из кода к логам:
- 50 достижимых строк таблицы без вхождений и 17 выключенных (раздел 4).
- Записи лога `[harness] final turn not counted: a rejected report is not fixed yet …` (14 в логах, phase.py:29-30) и `[harness] cleared…` / `[harness] snapshot…` / `[harness] compaction failed…` (context.py:43, 51, 106; state.py:73) — только в лог, модели не уходят.
- Схемы инструментов в логах не записаны (meta хранит только имена); они восстановлены из кода (раздел 2.3), сверить их с тем, что реально ушло в запрос, по логам нельзя.
- Части первого сообщения rv3 (README и src/ с номерами строк) и rv4b (шаги пройденного run) — из веток, а не из develop: в develop их нет (prompt.py:232-239 develop знает только шаги).
- Ограничение подсчёта: шаблон ищется регулярным выражением в тексте ответа инструмента; ответ считается один раз, сколько бы раз шаблон в нём ни встретился. Шапки `runs steps` в первом сообщении в таблицу E не считались.
