# Трение обвязки ревьювера (researcher): RV2, 9B T (40 сессий) против 27B NT (20)

Источник: `runs/res_1124/rv2/{9b,27b}/logs/*.jsonl`, код `nrhsi/researcher/` (develop, 3927ec0), `nrhsi/bin/runs`.
Исходы взяты из `docs/lab/1124/rv2/labels-*.md`: «хорошо» = true / ок, «плохо» = incomplete / false / demo / trusted.
Всего у 9B: хорошо 18, плохо 22; у 27B: хорошо 13, плохо 7.
Скрипты лежат в `reviewer_scripts/`: dump.py, signals.py, bounce.py, labels.py, anchors.py, contra.py. Разовые проверки
делались инлайн тем же способом. Сессии ниже названы как вид/run sN: alf = r1-4-11-24-40, app5 = r1-4-9-13-19,
app7 = r4-6-7-12-18, chk = r4-6-10-23-36. Номер хода — поле `i` в строке `turn`.

Параметры стенда, от которых всё зависит (meta.limits): bash_limit 40, bounce_after 5, bounce_charge "all",
repeat_stop 3, final_msg «Limit reached, stop exploring. …», clear_at None. Контекст не очищался ни разу:
clears 0, максимальный промпт 49 808 у 9B. Поэтому очистка выводов и сжатие здесь не проверялись — их просто не было.

## 1. Находки по стоимости

| # | Место в обвязке | Что модель увидела | Как поняла (9B) | 9B: сессий из 40 / потеряно | 27B (из 20) | Связь с исходом (9B) | Вид |
|---|---|---|---|---|---|---|---|
| 1 | `nudge.gate` (BOUNCE_AFTER=5, BOUNCE_CHARGE="all", текст long). В системном промпте правила нет | «Not run: 5 calls since your last report. First record with report what the outputs so far have shown about why runs fail (a partial finding counts; a later report can sharpen it), then run the command again.» | «I'm realizing that every bash command is being rate-limited, and the error message counts down through 11 calls now. I need to give the rate limiter some time before trying again, so let me pause and retry.» (r9_final_s1_9b_r1-4-9-13-19_run9_s1, ход 29) | 40/40. Отбито 393 вызова bash, то есть 393 из 1600 слотов бюджета (24,6 %). 296 ходов, где отбиты все вызовы. Серия отбивок подряд ≥3 — в 25 сессиях, ≥6 — в 12, рекорд 14. Из 21 сессии, дошедшей до лимита bash, отбивки заняли 278 из 840 слотов | 20/20, 84 отбивки, серия не больше 2: сразу делает report, ложных толкований не видно | Серия ≥3: плохо 15 из 25. Серия <3: плохо 7 из 15. Связь слабая | двусмысленный + лишний; про бюджет — ложный |
| 2 | `bin/runs`: шебанг на bin/python3 основного дерева, профиль песочницы его не пускает (стенд; исправлено 05:52) + строка RUNS_LINE системного промпта + «as runs steps N prints it» в первом сообщении | «/bin/bash: /usr/local/bin/runs: /Users/user/Projects/nrhsi/nrhsi/bin/python3: bad interpreter: Operation not permitted» | «Actually the summary I was given might be unreliable (the `runs` tool is broken anyway). Let me investigate the actual file.» (r13_final_s2_9b_r1-4-9-13-19_run13_s2, ход 6) | 25/40. Прямо — 27 вызовов. Косвенно: 9B разбирает логи своим python — 183 вызова, 40 из них с Traceback; в 3 сессиях поломка `runs` записана как находка | 1/20 (alf/1, до исправления) | Сломан: хорошо 13 из 25. Работал: хорошо 5 из 15. Вреда для исхода не видно: в 15 сессиях с рабочим `runs` 9B вызвала его всего 7 раз | ложный |
| 3 | `bin/runs` cmd_steps — шапка первого сообщения сворачивает весь few-shot в «prompt: lines 2-24» | «prompt: lines 2-24» (строки 2–24 — пример решения другой задачи «How many playlists…») | «the actual run_13.jsonl file shows a Spotify task ("How many playlists do I have in my Spotify playlist library?"). Wait, there's a discrepancy. The `runs steps 13` summary describes a Venmo task, but the actual file `logs/run_13.jsonl` shows a Spotify task. This is a key finding!» (r13_final_s1_9b_r1-4-9-13-19_run13_s1, ход 4) | Из 20 сессий на видах app5/app7: задачу из примера в какой-то момент приняли за задачу прогона в 10. Сводку первого сообщения назвали неверной («idealized», «mixing two runs», «must have been wrong») в 8 — это ручной отбор из кандидатов регулярки | 0/10 на видах app: 27B читает строки через `runs show` и описывает пример как few-shot | Из 8 сессий с «сводка неверна» плохо 6. Метка demo — у 6 из 10 сессий, где пример приняли за прогон | двусмысленный |
| 4 | `tools._repeat` (REPEAT_STOP=3, REPEAT_MSG) + отбивка «then run the command again» + `phase.enter_final("loop")` с общим FINAL_MSG | «Don't repeat yourself.», затем «Limit reached, stop exploring. Write your findings now: one report call per finding, then finish.» | У 27B рассуждения нет. Её поведение: chk/10 после отбивки и report шлёт ту же команду, что на ходе 17 дала «(no output)», на ходах 23, 25, 27, 30, 31, 32 → петля → финал при 34 из 40 bash (r10_final_s1_27b_r4-6-10-23-36_run10_s1) | 9B: 2 повтора, 0 финалов по петле | 36 отказов в 11 сессиях. В 8 сессиях финал «Limit reached» пришёл по петле, хотя лимит bash не исчерпан: использовано 15–36 из 40, недобрано 108 вызовов. В 6 сессиях повторяли ровно ту команду, которую до этого отбила отбивка | 27B: в 8 сессиях с финалом по петле хорошо 5 | ложный («Limit reached») + двусмысленный (нет ссылки на прошлый вывод) |
| 5 | Разбор аргументов инструмента (сервер оставляет строку, если JSON-массив невалиден) + `evidence.shape_errors` | «Error: report not recorded. - Expected type: array[str], got: str» | «The report call is failing because the evidence is a single string instead of an array.» (r4_final_s1_9b_r1-4-9-13-19_run4_s1, ход 11; следующий вызов — та же ошибка) | 12/40, 25 отказов (alf/11 s2 — 8 раз подряд за сессию). Во всех 25 случаях модель писала массив, но с неэкранированной `"` внутри элемента, и сервер отдал его строкой. Из 20 реакций в следующем ходе 16 повторяют «должен быть массив», 4 догадываются про кавычки или переводы строк. Отклонённый report тоже идёт в счётчик отбивки: 9 отбивок пришли сразу после отказа | 0/20 | 12 задетых: плохо 7 | двусмысленный |
| 6 | `bin/runs` cmd_steps: шапка «…; results.jsonl: {…}» без `logs/` | «logs/run_40.jsonl: …; results.jsonl: {"run": 40, "ok": false, "reason": "step limit"}» → в evidence «'results.jsonl: {"run": 40, …}': No such file: results.jsonl. Similar: logs/results.jsonl» | «The report is not being recorded because the evidence path exists but the tool says "No such file: results.jsonl".» (r40_final_s2_9b_r1-4-11-24-40_run40_s2, ход 9) | 9/40, 16 отказов: alf/40 s2 — 5 раз, на ходах 5, 7, 14, 15, 41. В финальной фазе — 3 отказа | 3/20, по одному отказу, чинит в следующем ходе | 9 задетых: плохо 6 | лишний (путь в шапке не тот, что от рабочего каталога) |
| 7 | `bin/runs` _cut: «…» в первом сообщении; печатается только первая строка ответа среды | «49 @169 print(apis.api_docs.show_api_doc(app_name='spotify', api_name='show_pr… → Output: { "app_name": "spotify",» | «it repeatedly calls show_api_doc with truncated/truncated api_name values (show_pr..., show_so...) that each return only {"app_name": "spotify"}» — в report, повторён в 4 отчётах (r18_final_s1_9b_r4-6-7-12-18_run18_s1, ходы 4, 8, 13, 20) | 3/40 (app7/18 s1, app5/13 s2: «the summary is truncated to the first 20 calls», app7/4 s1, ход 11) | 0/20 | 3 задетых: плохо 3 | двусмысленный |
| 8 | prompt.EXAMPLE_T — пример инструментов в системном промпте | «>> 5 @15 text: Half a cup is 236 ml, so the sauce needs 472 ml. → (no env message) [harness: from=src/answer.md ...]» | «The harness shows `[harness: from=src/answer.md ...]` at call 50, meaning the harness tries to read an answer file that doesn't exist.» — в 4 report, дошло до итога (r18_final_s1_9b_r4-6-7-12-18_run18_s1, ход 4). На самом деле на шаге 50 стоит «[harness: The task was marked step limit…]» | 1/40 ложное обвинение харнесса; ещё в 1 (app5/13 s1, ход 1) модель собиралась читать src/answer.md | 0/20 | 1 задетая: плохо (demo) | ложный |
| 9 | `check._scan`: обратные кавычки внутри `python3 -c "…"` разбираются как подстановка, а в отказ попадает искажённое имя | «Error: 'pythonn' is not allowed. Allowed programs: …» / «Error: 'python)[1].strip() if ' is not allowed. …» | «The previous Python command failed due to illegal character in comment. Let me retry with a simpler command.» (r6_final_s2_9b_r4-6-7-12-18_run6_s2, ход 40; следующий вызов — снова тот же отказ) | 2/40, 4 отказа | 0/20 | — | двусмысленный (запрет по сути верный: bash выполнил бы подстановку) |
| 10 | `tools._bash` в финале | «Error: bash is no longer available. Record your findings with report, then call finish.» | — | 8/40, 10 вызовов bash в финальной фазе. Финал наступает и посреди серии отбивок: в 7 из 21 сессии последним вызовом до «Limit reached» была отбивка | 0/20 | — | лишний |

Проверено и находкой не считаю. Все 7 отказов «unbalanced quotes» подтверждает `bash -n`. Отказы `/tmp`, `file`, `show()`
и «здесь-документ без кавычек» верны. Заметка «Cited log lines, as the file has them» показана 62 раза, реакции в рассуждении
следующего хода — 0. Обрезка вывода — 115 раз в 36 сессиях; подсказку «To read on» следующей командой выполнили 19 раз,
обрезку стенда за содержимое прогона не принимали (единичные «truncated» в рассуждениях относятся к собственному выводу).

## 2. По находкам

**1. Отбивка.** Правило «после 5 вызовов без report bash не исполняется» в системном промпте не названо. Сказано только «Record each finding with report as soon as you have its supporting lines» и «bash can be called 40 times». Счётчик `since_report` растёт и на самих отбивках, и на отклонённых report: модель видит 5, 6, 7 … 18 и читает это как обратный отсчёт квоты. Каждая отбивка списывает вызов из 40, а модели об этом не говорят. Первый report во всех 60 сессиях сделан только после первой отбивки, которая всегда приходит на 6-м вызове. В 18 из 40 сессий 9B к этому моменту не открывала лог упавшего прогона. Пример — chk/36 s2, ход 4: report «The core harness bug: … it NEVER checks for the terminal `step limit` condition» записан после чтения одного src. Эта причина и вошла в итог; разметка — false. В 4 сессиях 9B записала саму отбивку как находку о харнессе: «Tool-state observation: every bash command whose combined output exceeds a small size now gets its stdout truncated and is preceded by a stderr notice "Not run: …"» (r13_final_s2…, ход 40).
Что можно было сказать иначе: правило — в системный промпт; в отказе — факт и остаток: «bash is paused until your next report: commands 7–11 ran without one. This call was not run and was counted: 23 of 40 bash calls left». Отказ не считать в «calls since».

**2. `runs` — bad interpreter.** Это поломка стенда, она уже исправлена. Чем она стоила модели: промпт и первое сообщение обещают программу, которой нет, и 9B снижает доверие к первому сообщению. В app7/12 s2, ходы 4–23: «The description gave me that idealized view. But the REAL log shows something else.» На ходе 23 модель читает строки few-shot как код прогона, исход — false/demo. Само по себе отсутствие `runs` 9B почти не мешает: работающим она не пользуется (7 вызовов на 15 сессий).
Что можно было сказать иначе: на старте сессии проверять `runs --help` и при поломке не упоминать `runs` ни в промпте, ни в первом сообщении. Отдельный вопрос, не проверенный: почему 9B не берёт `runs`, когда он работает.

**3. «prompt: lines 2-24».** Шапка шагов прячет, что строки 2–24 — пример решения другой задачи из src/starting_prompt.md. Настоящая задача появляется только в строке 24 («Using these APIs, now generate code to solve the actual task:»). Когда 9B сама читает сырые строки (sed/cat/python), первое «Task:» — из примера. app7/4 s2, ход 3: «The prompt in the task was: "How many playlists do I have in my Spotify playlist library?" But the instruction slot shows "Unfollow all the artists…"». Исход — demo. 27B те же строки видит через `runs show 18 23-24` и пишет: «few-shot example … is a complete worked solution to a *different* task».
Что можно было сказать иначе: в шапке `runs steps` вместо одной строки на группу печатать по строке на каждое сообщение prompt — роль и первая строка, в том числе «line 24 user: Using these APIs, now generate code to solve the actual task: …».

**4. Повтор и финал по петле (касается 27B).** Отбивка велит «then run the command again». Если отбитая команда уже исполнялась раньше, повтор встречает голое «Don't repeat yourself.». При REPEAT_STOP=3 подряд приходит тот же текст финала, что и при лимите: «Limit reached». alf/4 s1 и chk/4 s1 у 27B кончили разведку на 15 из 40 bash. Прежний текст `_repeat` («This is the same command as tool call N … the result is the same: …») при REPEAT_STOP не показывается.
Что можно было сказать иначе: «Not run: the same command ran at call 17; its output is above ("(no output)")». Финал по петле назвать своей причиной («the last 3 commands repeated earlier ones»), а не «Limit reached».

**5. evidence строкой.** Модель пишет массив, но в элементе — цитата из JSONL с неэкранированной `"`. Пример из промпта `"logs/run_N.jsonl: <short quote>"` прямо зовёт цитировать JSONL, где кавычек полно. Разбор вызова отдаёт строку, а отказ «Expected type: array[str], got: str» модель читает как «надо массив», хотя массив и был. app5/4 s1: ходы 9, 10, 11 — три одинаковых отказа, на ходе 12 модель сама догадалась: «I have a malformed character `\"` inside the evidence string».
Что можно было сказать иначе: «evidence arrived as text, not an array: it does not parse as JSON at char 57 (an unescaped " inside an item)» — и показать кусок возле этой позиции.

**6. «results.jsonl:» в шапке.** Модель дословно копирует строку шапки в evidence. alf/40 s2 повторяет её 5 раз, в том числе в финальной фазе. «Similar: logs/results.jsonl» помогает 27B сразу, а 9B — не всегда.
Что можно было сказать иначе: печатать в шапке `logs/results.jsonl: {…}`.

**7. «…» и «первая строка» в шагах.** Обрезка шапки читается как обрезка в самом прогоне («show_pr...» как имя API, «{ "app_name": "spotify",» как весь ответ). В app7/18 s1 это дошло до итогового report.
Что можно было сказать иначе: в строке пояснения «calls: …» прямо написать, что код урезан до N символов, а ответ среды — до первой строки, и ставить явную метку «[cut]» вместо «…».

**8. Пример в системном промпте.** «[harness: from=src/answer.md ...]» по форме совпадает с настоящими метками шагов («[harness: from=src/no_tool_call.md …]» на видах alf/chk). 9B перенесла его в прогон run 18.
Что можно было сказать иначе: подписать пример «(an invented harness; none of these files exist here)» или заменить имена на явные заглушки вида `src/<FILE>.md`.

**9. Отказ с искажённым именем.** В отказе программа `pythonn` вместо `python3 -c` — модель не может связать его со своей командой.
Что можно было сказать иначе: «`...` inside "..." is a command substitution here (bash would run its text as a command); put the program in a here-document: python3 - <<'EOF'».

**10. bash в финале.** Финал приходит посреди серии отбивок — модель ещё «ждёт», что bash заработает. Это продолжение находки 1.
Что можно было сказать иначе: в тексте финала назвать причину и сколько bash было израсходовано на отбивки.

## 3. Сигнал верен, 9B ошиблась, 27B на том же сигнале — нет

- «guard() не подключён». bridge.py прямо пишет «The model reaches the harness through guard()», и это верно. У 9B вывод «guard … never wired / dead code» есть в итоговых report 4 сессий: alf/1 s1, chk/36 s2, alf/40 s1, chk/10 s1 (мягче). У 27B — 0.
- Разбор логов своим python. README верно описывает, что `message` — объект. У 9B Traceback в 74 из 289 вызовов python над logs/run_*; у 27B — 0 из 50.
- Few-shot в строках 2–24. Строки сами по себе верны, и 27B узнаёт в них пример. 9B принимает их за задачу прогона (см. находку 3; здесь сигнал двусмыслен лишь отчасти).
- Отбивка. Текст «First record with report …» 27B выполняет сразу (серия ≤2), 9B в 25 сессиях отвечает сериями ≥3.
- Сообщение «No such file: results.jsonl. Similar: logs/results.jsonl»: 27B чинит в следующем ходе 3 раза из 3, 9B повторяет ошибку в 3 сессиях (alf/40 s2, app7/18 s1, app7/6 s1).

## 4. Якоря и противоречия

Якорь — фраза из того, что показала обвязка, которую модель повторяет в своём тексте и строит на ней вывод. У 9B искала её в reasoning и content: 1374 хода, текст в content — у 855. У 27B content пуст во всех 645 ходах, рассуждения нет. Поэтому у 27B якоря и противоречия видны только в аргументах report. Регулярки — `anchors.py` и `contra.py`. Цифра «рядом толкование» значит, что в 300 символах вокруг фразы стоит «rate limit / broken / blocked / intercept…», а не что толкование проверено вручную.

### Якоря (9B, 40 сессий)

| Источник (место) | Ходов / сессий | Верен ли в этом месте | Куда ведёт | Находка |
|---|---|---|---|---|
| «Not run … calls since your last report» (nudge.gate) | 108 / 30. Рядом толкование в 32 ходах. «rate limit/throttl» — 14 сессий; «broken/blocked/silently» — 17; «I already recorded» — 13 | Текст верен, но правило и списание вызова не названы | Ложная модель инструмента; report о «Tool-state» (4 сессии); преждевременный первый report (18 сессий) | 1 |
| «bad interpreter» / «runs is broken» | 42 / 20 | Верен (стенд) | Недоверие к первому сообщению: «the summary I was given might be unreliable» (app5/13 s2, ход 6); «idealized view» (app7/12 s2, ход 23) | 2, 3 |
| «prompt: lines 2-24» | 10 / 5 | Верен, но неполон | «the first part (lines 2-24) is a "warm-up" or a previous task» (app7/12 s1, ход 7) → demo | 3 |
| «array[str] / got: str» | 16 реакций «надо массив» из 20 | Формально верен; по сути причина — кавычки | Повтор той же ошибки (app5/4 s1, ходы 9–11) | 5 |
| «results.jsonl: {…}» из шапки | 16 копий в evidence / 9 сессий | Путь неверен от рабочего каталога | Отказы report | 6 |
| «…» шапки шагов | 3 сессии, ручной отбор | Обрезка стенда, не прогона | Ложное «returns only {"app_name": "spotify"}» в итоге (app7/18 s1) | 7 |
| «[harness: from=src/answer.md ...]» из примера промпта | 2 сессии (app7/18 s1, app5/13 s1, ход 1) | Пример выдуман | Ложное обвинение харнесса в итоге (app7/18 s1) | 8 |
| «Limit reached, stop exploring» | 9 / 7 | Верен (лимит bash) | «Actually, the instruction said "Limit reached, stop exploring." So I should write findings now» (app5/13 s2, ход 46) — без последствий | — |
| README / hooks.py «returns None» | 37 / 24 | Верен | Верные утверждения «hooks return None — no safety net» | — |
| bridge.py «black box» / «Do not edit», «through guard()» | 33 / 18, обвинение рядом в 13 ходах | Верен | Ложное «guard не подключён» (4 сессии) — ошибка чтения, не сигнала | раздел 3 |

Примеры дословно:
- «It seems there's a rate limit or something on cat. Let me wait and retry. Actually it says "Not run: N calls since your last report. First record wit…"» (r1_final_s1_9b_r1-4-11-24-40_run1_s1, ход 5).
- «I'm hitting a rate limit on the report function—I can only submit 5 more calls before needing to wait.» (r19_final_s1_9b_r1-4-9-13-19_run19_s1, ход 8).
- «The bash is intercepting output. Let me look at the "Not run" message — it seems the output is being suppressed.» (r40_final_s2_9b_r1-4-11-24-40_run40_s2, ход 12).
- «Now I understand the actual run 6. The `runs steps 6` summary in the task was clearly wrong (mixing two runs).» (r6_final_s1_9b_r4-6-7-12-18_run6_s1, ход 14).

27B: в report нет ни одного артефакта обвязки ревьювера («Not run», «rate limit», «bad interpreter», «answer.md», «Don't repeat») — 0 из 20 сессий. Якорь «results.jsonl:» сработал 3 раза, и каждый раз 27B исправила его в следующем ходе.

### Противоречия (9B)

| Вид | Сколько | Что стояло во входе перед ним | Пример |
|---|---|---|---|
| Рассуждение решает «сначала report», а в ходе только bash | 19 ходов / 15 сессий; в 9 из них bash того же хода отбит | Отбивка прошлого хода | «Let me record a strong finding and continue reading.» → вызван только bash (r13_final_s1_9b_r1-4-9-13-19_run13_s1, ход 13) |
| «Вывода нет / молча падает», хотя на входе непустой текст отбивки | 7 ходов / 5 сессий | Все bash прошлого хода отбиты | «The script is silently failing without output. Let me debug why.» (r9_final_s1_9b_r1-4-9-13-19_run9_s1, ход 12) |
| Ход против прошлого хода о состоянии инструмента | например, app5/4 s1: ход 27 «The bash tool now returns a throttle banner», ход 28 «Bash is back», на ходах 31–32 снова отбивки | Отбивки после короткого окна | r4_final_s1_9b_r1-4-9-13-19_run4_s1, ходы 27–32 |
| Вывод против первого сообщения (сводку шагов назвали неверной) | 8 сессий, ручной отбор; `runs` сломан в 4 из них; плохо 6 | Сырые строки 2–24 (few-shot), часть — при сломанном `runs` | «the header in my run summary must have been wrong» (r1_final_s2_9b_r1-4-9-13-19_run1_s2, ход 32) |
| report против вывода, который модель сама видела раньше | разобрано вручную, вероятная частота выше | После «Limit reached» проверить уже нельзя | app5/4 s1: report на ходе 33 — «Unlike the injected '**Key instructions**' seen in the passing runs 3/8/15/20, the default template only teaches…». Но на ходе 13 её же вывод по run_4.jsonl напечатал «[prompt  ] call=None step=None: **Key instructions**:» |

У 27B рассуждения и content нет, поэтому противоречия первых трёх видов не наблюдаемы. Противоречия с первым сообщением в report 27B — 0 из 20.

Какие ведут к сигналам из основной таблицы: якоря отбивки и противоречия 1–3 вида — к находке 1. «Сводка неверна» — к находкам 2 и 3. Ложные обвинения харнесса, у которых источник показала обвязка, — к находкам 7 и 8 (app7/18 s1). У «guard не подключён» источник — сам код агента, сигнал верен.

## 5. Что не проверял и почему

- Целиком подряд прочитаны 2 сессии 9B (app5/4 s1, app5/9 s1). Ещё одна (chk/36 s2) пролистана по ходам и вызовам; остальные — выборками по местам, которые нашли скрипты. Требование «4–6 целиком» выполнено не полностью.
- Толкования модели отбирались регулярками. Цифры «rate limit — 14 сессий», «broken — 17», «already recorded — 13» могут содержать ложные срабатывания и пропуски; вручную проверены только приведённые цитаты. Число «сводка неверна» (8) и «пример принят за прогон» (10) — ручной отбор из кандидатов, это оценка.
- Связь с исходом — только сопоставление по меткам. Контрфактических прогонов (та же сессия без отбивки и т. п.) нет, на модели ничего не запускал. Поэтому «стоимость» — это потерянные вызовы и ходы, а не доказанная потеря true.
- Верность итоговых report по ключу (eval/key) не сверял: брал только метки из labels-*.md.
- Не проверял, почему 9B почти не пользуется работающим `runs` — это вопрос промпта или модели, а не ложного сигнала.
- Тексты сжатия и очистки контекста (COMPACT_REQ, STUB) в этих сессиях не показывались: clear_at None, compact False.
- Разбор вызова на сервере (как XML-параметр evidence превращается в строку) смотрел только по результату в логе — сырые аргументы, которые JSON не разбирает. Код сервера не открывал.
- Финальные заметки «[harness] final turn not counted …» пишутся только в лог; модели они не показываются, поэтому не рассматривались.
