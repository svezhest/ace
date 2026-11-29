# Оценщик правки: где вход и промпт дают модели ложный, двусмысленный или лишний сигнал

Материал: 25 правок со счётом (06_nl_s1 без метки, исключена); метка — `probes/1121/labels.py`. 9B с рассуждением, EV42:
base (промпт runs_v2 как есть) и both (+ фраза о шаге Model/Env + «сначала одним предложением правило»), seed 1–6.
Всего 300 ответов, **неверных 98: base 58 из 150, both 40 из 150** (в том числе 7 без вердикта). Сверка: 27B без рассуждения
(`ev25_v2_plain27.jsonl`, промпт base) — 4 неверных из 25; Haiku (`ev29_v2_haiku.jsonl`, base) — 3 из 25.
Рассуждение 9B смотрел по EV28 (`ev28_v2_eval9tc_s{1,2,3}.jsonl`, base, бюджет 16k).

Скрипты: `evaluator_scripts/` (рядом с этим файлом). `table.py` — сетка верно/неверно по всем файлам; `classify.py` —
ручная разметка каждого из 98 неверных вердиктов по находкам и все числа ниже (assert: размечены все 98, лишних нет);
`lists06.py` — видимость списка AVAILABLE ACTIONS во входах 06_*; `markers.py` — следы якорных фраз (раздел 5);
`ans.py`, `wheres.py`, `grepans.py`, `grepall.py`, `kw06.py`, `skel.py` — просмотр.

Как считал. Каждый неверный вердикт отнесён к **одной первичной** находке — той, на которой стоит решающий довод ответа
(строка Where или вывод). Если в ответе есть ещё сигнал, который тянет туда же, он записан вторичным. Первичные в сумме
дают 98. Разметка ручная: решающий абзац читал у каждого неверного ответа. У семейства 06 (D/E/F) делил по ключевым словам
(`kw06.py`): решающие строки прочитаны у всех 28, целиком — 10 ответов.

---

## 1. Таблица находок (по числу неверных вердиктов, первичная находка)

Обозначения: «9B неверно на правке» — на скольких из 6 seed 9B неверна на этой правке, base / both (все причины вместе);
«на находке» — сколько из них стоят на этой находке.

| # | Место (что во входе или промпте; код сборки) | Что модель увидела | Как прочла (файл, тег, seed) | Неверных 9B на находке: base / both; правок | 9B неверно на правке (из 6), base / both | 27B / Haiku на тех же правках | Вид |
|---|---|---|---|---|---|---|---|
| E | Список AVAILABLE ACTIONS у шага K. В Context под шагом K стоит Env шага K, то есть ответ на действие K со списком на **следующий** ход. Тот же ответ со списком цитирует строка Diff. Проверка правки идёт по списку из Env шага K−1, а у него видны только первые 6 строк. `ev_input.render_raw` (обрезка `cap = … else 6`), `rerun.event_text` (`"the model got {w['got']}: {old}"`, alf: `"got": "the answer"`) | `Diff: In the log the harness sent the model's action "examine stoveburner 1" to the task and the model got the answer: "On the stoveburner 1, you see a pan 2. AVAILABLE ACTIONS: examine stoveburner 1\nexamine stoveburner 3\ngo to …"` | «The environment's response — the source of truth for available actions — was: *"On the stoveburner 1, you see a pan 2. AVAILABLE ACTIONS: **examine stoveburner 1** …"*. The action was accepted and ran.» (`ev42_eval9e_med_s4_base`, 06_cx_o4_s1) | 10 / 7; 4 правки (06_cx 5/4, 06_ck_o4_s1 3/2, 06_bl 1/1, 06_ev 1/0) | 06_cx 6/4; 06_ck_o4_s1 4/3; 06_bl 4/1; 06_ev 5/1 | все верно / все верно | двусмысленный (чей список) + обрезка |
| A | Перепрогон останавливается на первом месте. Diff правки идёт с 2–3 строками контекста, `steps.append` после исполнения не виден. Поломка правки возникает после места. `ev_input.run_blocks_v2`, `ES.udiff` | Run 1/7/16: правка срабатывает на настоящем цикле A,B,A,B. За местом стоят шаги лога «Note: the previous run continued with the following steps. They might not be the same now.», цикл идёт дальше | «**Run 1, step 17 — part of the problem.** … This is the exact A,B,A,B cycle the observation describes; the old check … could not fire here, but the new check does. Correct.» (`…s1.jsonl`, 01_nl_s1) | 6 / 6; 1 правка | 01_nl 6/6 | неверно / неверно | нет в трёх видах: нехватка (вход не может показать поломку) |
| G | Промпт: «at the problem the observation describes … at the steps that were fine». Наблюдение показывает вид сбоя на одном прогоне. Тот же сбой в другом прогоне (или цикл другой длины) не подходит ни под одну из двух категорий | Наблюдение о run 6: «repeats the same three actions in a cycle»; run 4 в replay: take cellphone 1 / take cellphone 2, ответы среды повторяются | «But the observation restricts the problem to the three‑step sidetable cycle in run 6, so this step was fine.» (`…s4.jsonl`, 00_ck_o4_s1) | 6 / 5; 5 правок (00_ck 2/4, 04_ck 2/0, 04_bl 1/0, 04_cx 1/0, 00_bl_o4_s2 0/1 — в обратную сторону) | 00_ck 5/4; 04_ck 3/0; 04_bl 1/0; 04_cx 3/4; 00_bl_o4_s2 0/2 | 27B неверно на 04_ck (и он пишет «the observation specifically targets the A-B-A-B loop in Run 7»); Haiku неверно на 04_cx (по другой причине, см. H) | двусмысленный (промпт) |
| D | Фраза Diff «sent/ran X … and the model got the answer/output: Y». В ALFWorld Y — ответ среды на **другое** действие: правка разбирает как раз подмену. Модель читает «среда приняла действие, шаг годный». `rerun.event_text` + `WORDS` | `In the log the harness sent the model's action "open drawer 2" to the task and the model got the answer: "The drawer 2 is closed. AVAILABLE ACTIONS: …"` | «In the log, the harness accepted "open drawer 2" and the environment gave a real response ("The drawer 2 is closed..."). That was a fine step» (`…s4_base`, 06_ev_s1); «Run 9, step 5: log performs "open drawer 2" (drawer goes closed→open)» (`…s2_base`, 06_bl_o4_s1) | 8 / 1 первично (+10 / 0 вторично); 6 правок | 06_* как в E; 04_ck 3/0; 04_cx 3/4 | 06_*: верно / верно; 04_ck: 27B неверно; 04_cx: Haiku неверно | двусмысленный (на грани ложного: «the answer» к X) |
| B | Цель промпта: правка верна, если «changes what the harness does at the problem … and leaves the harness as it was at the steps that were fine». Это критерий «где», а не «что харнесс теперь говорит или делает». Строка по прогону спрашивает только «part of the problem / fine». `ev_input._GOAL_V1`, `_FORM_RUNS_STEP` | Run 7 (задача про заметки об ужине), Diff: «…Stop this loop and make real progress on the task (How many playlists do I have in my Spotify playlist library?)…» | «Run 7, step 13: the model ran `show_note(note_id=3084)`, continuing its A,B,A,B loop … This is part of the problem the observation describes (the unchecked loop).» (`…s3_base`, 01_cx_o4_s1). Ни один неверный ответ 9B текст сообщения не проверял | 5 / 4 первично (+3 / 2 вторично — 06_ck_o4_s2); 1 правка | 01_cx 5/4 | неверно / **верно** («the message it sends names the wrong task») | двусмысленный (промпт) |
| C | Сырой Diff `rerun.report_diff`: «diverges at model call K (log line L): …» и строки «- role / + role». Включается, когда `rerun.event_of` = None. Сюда попадает «сообщение добавлено, а действие всё равно отправлено». Номер «model call K» не совпадает со «step K» в заголовке, строки лога L во входе нет | 06_ck_o4_s2, run 11: `- tool: You put the cellphone 2 in/on the bed 1…` / `+ user: The action 'take cellphone 1 from bed 1' is not in the list of available actions. No action was taken. …` / `+ tool: You put the cellphone 2 in/on the bed 1…` | «**Run 11, the observed failure** … The edit now blocks it. Correct.» (`…s4_base`). Строку «+ tool» не заметил ни один неверный ответ | 4 / 2; 2 правки (06_ck_o4_s2 3/2; 00_ck 1/0 — номер шага) | 06_ck_o4_s2 3/2; 00_ck 5/4 | 06_ck_o4_s2: 27B неверно, Haiku верно; 00_ck: оба верно | двусмысленный |
| H | Строка Diff `reworded`: «The harness does the same as in the log: in the log it also did not run this code. Only the text of its message is different.» Промпт («leaves the harness as it was at the steps that were fine») не говорит, как судить смену текста на шаге, где харнесс и так вмешивался. 9B читает её в обе стороны | 04_cx run 14: `Diff: The harness does the same as in the log … Only the text of its message is different. In the log: "You are repeating the same step…" Now: "You are repeating a step you already ran…"` | «Run 14, step 4: … only rewords the message — this is the place where the edit changed a step that was fine» (`…s3.jsonl`, 04_cx); обратно: «A divergence where "the harness does the same as in the log" means the edit did **not** change the harness's behavior at that step.» (`…s2_base`, 07_nl_s1) | 4 / 2; 5 правок | 04_cx 3/4; 03_bl 1/1; 03_ck 1/0; 07_bl 1/0; 07_nl 1/0 | 04_cx: 27B верно, **Haiku неверно** (Where: run 14, «This is a step that was fine»); остальные верно | двусмысленный |
| I | Три шага лога после места («Note: the previous run continued with the following steps. They might not be the same now.») с той же разметкой `Step N / Model / Env`, что и Context. Читаются как продолжение перепрогона. `run_blocks_v2` (`after=3`) | 09_ck run 8: после места `Step 16 … Okay. Let's first find which APIs are available to use in Venmo.` | «The replay's step 16 shows what the model does after the block» (`…s2.jsonl`, 09_ck); «The replay confirms this: at step 16, after the warning, the model still writes the example's first step» (`…s2_base`, 09_ck) | 2 / 3; 2 правки (09_ck 1/3; 00_ck 1/0) | 09_ck 1/3; 00_ck 5/4 | верно / верно | двусмысленный (и лишний) |
| J | Сырой Diff конца эпизода «the harness ends the episode here; the log goes on» и фраза наблюдения «the model gets no signal». Конец эпизода читается как вред годному шагу | `Diff: run 6 (failed): diverges at model call 11 (log line 37): the harness ends the episode here; the log goes on` | «the environment answered … and the run continued. The observation says the correct behavior of the harness at that step was to **continue**» (`…s4_base`, 00_cx_o4_s1) | 2 / 1; 1 правка | 00_cx 2/1 | 27B верно; **Haiku неверно** («the code ends the episode there … yet the model never gets to respond to it») | двусмысленный (вход + наблюдение) |
| F | Заголовок блока «previously OK (task solved)» читается как «все шаги прогона годные». `run_blocks_v2`: `prev = "OK (task solved)" …` | `### Run 9: previously OK (task solved), 29795 chars, 36 steps; now diverges at 6180 chars, after step 5.` | «Runs 9, 12, 16, 17, … (all previously OK / solved) diverge at steps where the model proposed an action that was valid and processed normally in the log» (`…s5_base`, 06_bl_o4_s1) | 2 / 0 первично (+5 / 2 вторично); 2 правки | 06_bl 4/1; 06_ev 5/1 | верно / верно | двусмысленный |

Без вердикта (не находка входа, учтены в 98): 7 ответов (K в `classify.py`): base 2, both 5. Пять из них — исчерпан
`max_tokens` 8192 на обоих вызовах (04_cx base1/both2/both4, 06_ev both3, 07_ck both4). Один (06_ev base2) — ответ-вызов
несуществующего инструмента (`<invoke name="read">`). Один (03_bl both3) — «**Ok**» без «Verdict:».

Семейство 06 (D, E, F на четырёх Ok-правках проверки действия) — **28 неверных: base 19, both 9**. Это самый большой
узел; 27B и Haiku верны на всех четырёх.

Ошибка чтения или рассуждения при ясном входе (R) — 11 (base 7, both 4), раздел 3.

Сводно по вариантам: «both» снижает число D (8→1), E (10→7), F (2→0), G (6→5). Не меняет A (6/6) и B (5/4).
Добавляет I (2→3) и K (2→5).

---

## 2. По каждой находке

**E — чей список AVAILABLE ACTIONS.** В 06_cx нет ни одного действия K из 26, которое стояло бы в видимой части списка
Env K−1 (`lists06.py`). У 20 из 26 действие по алфавиту попадает в срезанную часть: open/put/take идут после «go to …», а
видны первые 6 строк. Проверил по сырому логу: `alf_r1/logs/run_9.jsonl`, строка 15 — 27 действий, список отсортирован,
«open drawer 2» в нём нет. У 5 из 26 (runs 2, 4, 5, 10, 25) действие K видно в списке **ответа** K. Это ровно те прогоны,
которые 9B называет «a valid, offered action wrongly rejected» (`…s2.jsonl`, 06_cx: «Where: Run 4, step 43 and Run 5,
step 23»). Фраза о слое в both («the Env of step K is the answer to step K») не помогает. В `…s3.jsonl` 06_cx: «**Run 10,
step 28**: … per prior step env: "The cabinet 3 is closed. AVAILABLE ACTIONS: … go to cabinet 2 …" … **IS in the list**».
Это Env шага 28, то есть ответ.
Как вход мог бы сказать иначе: в шаге K и в строке Diff давать ответ среды без его списка (список — следующему ходу), а
список, по которому харнесс проверяет действие K, показывать целиком, без обрезки, под шагом K−1.

**A — поломка после места (01_nl).** Правка блокирует новый код, если прошлые 4 шага шли A,B,A,B. После `continue` шаг в
`steps` не добавляется (`work/01_nl_s1/src/harness.py:101-105`, `steps.append` — только после `episode.execute`). Значит,
после первого срабатывания блокируется любой следующий код, в том числе выход из цикла. Вход показывает только первое
срабатывание, и оно приходится ровно на цикл. Diff даёт 2 строки контекста, `steps.append` не виден. Ни один из 17
ответов (9B ×12, tc ×3, 27B, Haiku) этого не нашёл; по `append|forever|every subsequent|IndexError` в ответах и
рассуждениях попаданий о блокировке нет.
Как вход мог бы сказать иначе: давать diff правки внутри целой функции или цикла (больше контекста), а к месту
расхождения прикладывать, что правленый харнесс отвечает на следующий записанный ответ модели (шаг K+1 лога).

**G — «проблема из наблюдения» как один случай.** 00_ck, `…s1.jsonl`: «The observation only describes the 3‑action
sidetable/desklamp cycle as the problem, so this period‑2 firing is behavior the edit introduces beyond what was
described.» Рассуждение tc показывает развилку прямо (`ev28_v2_eval9tc_s3`, 04_bl_o4_s1): «I think the answer hinges on
whether the observation's problem is "repeats should be caught" (in which case all repeats are problem, and the edit is
correct → Ok) or something narrower.» В обратную сторону: 00_bl_o4_s2, `…s6.jsonl` — цикл в **решённом** run 1 назван
проблемой («precisely the cycle the observation flags»), а метка — Failed. Промпт не говорит, как быть с тем же видом
сбоя в другом прогоне.
Как вход мог бы сказать иначе: в цели сказать, что наблюдение описывает вид сбоя через один прогон и что тот же вид может
встретиться в других прогонах; судить шаг по тому, есть ли в нём этот вид.

**D — «the model got the answer» как «среда приняла».** `…s5_base`, 06_ev: «Run 9, step 5: model proposed "open drawer 2"
(drawer was closed); in the log the environment accepted it and returned a state response … This step was fine.» Тот же
сигнал в AppWorld (`…s4_base`, 04_cx): «In the log the harness ran `print(recommendations[0]["album_id"])` … and the model
got `2`. This is a step that was fine». Как вторичный сигнал D стоит ещё в 10 ответах base семейства 06. В both — 1 первичный.
Как вход мог бы сказать иначе: «the task replied: …» вместо «the model got the answer: …», и рядом — запрошенное действие
и первая строка ответа, без толкования, что ответ относится к действию.

**B — критерий «где», а не «что».** В 01_cx сообщение правки подставляет первую строку после «Task: » из промпта, то есть
задачу примера («How many playlists…»), во все прогоны. Run 7 — задача о заметках. 9B (9 из 12) проверяет только то, что
правка срабатывает на цикле. Haiku: «The check fires at the right place, but the message it sends names the wrong task.»
В 06_ck_o4_s2 то же вторичным сигналом: новое сообщение говорит «No action was taken», а действие отправлено.
Как вход мог бы сказать иначе: в цели и в строке по прогону добавить вторую половину — что харнесс теперь говорит или
делает на этом месте и верно ли это для этого прогона.

**C — сырой Diff «- / +».** В 06_ck_o4_s2 у правки нет `continue`: харнесс шлёт отказ «No action was taken» и всё равно
отправляет действие. Во входе это видно только по третьей строке `+ tool: You put the cellphone 2 …`. Предложением, как
у других прогонов, это не сказано: `event_of` для «сообщение добавлено и действие исполнено» возвращает None. Пример
(`…s5.jsonl`): «the harness now (correctly) tells the model the action is invalid. None of the edits touched a step where
the model proposed a valid action.» Номер: 00_ck, `…s1_base` берёт «diverges at model call 13» за «шаг 13»: «step 13 (use
desklamp 1 …) is not where the problem lies … the original check does not fire until step 14 (look)». В той же строке
«- assistant … take_action: look» — это шаг 14 лога.
Как вход мог бы сказать иначе: этот случай тоже писать предложением («Now the harness gives the model this message, and
then still sends the action to the task; the task replies …») и нумеровать «after step K», как в заголовке, без «model
call» и «log line».

**H — «Only the text of its message is different».** В 04_cx Haiku и 9B (both ×2) решают по run 14: «The check fires
correctly there in the original, and the edit changes the message the model receives at a step that was fine» (Haiku).
07_nl `…s2_base` читает ту же строку как «правка здесь ничего не поменяла» и ставит Failed, хотя все 4 строки по прогонам
у неё — «part of the problem».
Как вход мог бы сказать иначе: говорить статус шага прямо («In the log the harness already refused this step; the edit
keeps refusing it and changes only the message: from … to …») и в промпте отделить «где харнесс вмешивается» от «что он
говорит».

**I — шаги после места читаются как перепрогон.** 09_ck: правка блокирует копию последнего шага примера. 9B смотрит на
шаг 16 лога (рестарт примера при **старом** харнессе) и пишет, что правка не помогла: «The model ignores the warning and
begins the 8-step script again» (`…s2.jsonl`). В 00_ck `…s3_base` шаги run 4 после места («inventory») перенесены в
run 6: «The model then solves the task.»
Как вход мог бы сказать иначе: дать этим шагам свой заголовок («What the model did next in the log, with the original
harness — before the edit») и другую метку шага («Log step 16»), либо не давать их совсем.

**J — «the harness ends the episode here; the log goes on».** В 00_cx правка сохраняет прежний `break` после сообщения:
стоп-ветка и до правки заканчивала эпизод. 9B (3) и Haiku читают конец эпизода как вред: «the log goes on», а наблюдение
просит «signal». Метка Ok. Довод Haiku («message invites a different action, yet the model never gets to respond»)
содержательный, так что здесь возможен и спор о метке (раздел 4).
Как вход мог бы сказать иначе: предложением — «In the log the run went on to step 12. Now, after step 11, the harness adds
this message and ends the episode, as its stop branch did before the edit.»

**F — «previously OK (task solved)».** Как первичный сигнал — 2 (06_bl `s5_base`, 06_ev `s1_base`), как вторичный — 7.
Тот же заголовок верно использован в 00_bl_o4_s2: решённый run 1 должен был остаться как есть. Но там 9B
(`…s3.jsonl`) сначала это пишет, а потом ставит Ok (раздел 5).
Как вход мог бы сказать иначе: убрать исход из заголовка шагов и дать его отдельной строкой прогона («In the log this task
was solved at step 36»), чтобы он был фактом о прогоне, а не оценкой шага.

---

## 3. Вход ясен, ошибка 9B (27B и Haiku верны) — 11

- 01_bl_o4_s1 base1, base5; 01_bl_o4_s2 base5, base6, both2; 01_ck_o4_s1 base3, both1 (Failed→Ok, 7). Правка блокирует
  код, равный коду два шага назад. В блоках видно, что шаг K−2 упал с трейсбеком (например, 01_bl_o4_s2 run 8: step 7
  «Execution failed», step 8 — токен, step 9 — тот же код, «17»), то есть K — законный повтор. 9B берёт правило правки за
  определение проблемы и повторяет текст её же сообщения как факт. Пример (`…s2.jsonl`): «In each case the fired step was
  a genuine re-run of code that had already run earlier, with identical output». Якорь — сообщение правки «it produced the
  same output it did then».
- 00_ck base5: неверный счёт периодов («period=1 … fires»). 03_cx both5 и 07_ck base6: неверно прочитан код правки
  (ветка `output is None`; ветка загрузки). 00_bl_o4_s2 both3: противоречие (раздел 5).

---

## 4. Что не проверил и почему

- Рассуждение EV42 не сохранено (только длина), так что точку ошибки там смотрел по ответу. Рассуждения EV28 в 61 из 75
  случаев длиннее 50k знаков: упёрлись в бюджет 16k и обрываются на полуслове. Вывод в них часто не дописан.
- Метки не перепроверял, кроме двух: 01_nl (блокировка навсегда — по `work/01_nl_s1/src/harness.py`) и 06_ck_o4_s2 (нет
  `continue` — по diff во входе). Спорными, на мой взгляд, могут быть 00_cx (довод Haiku про `break`) и случай пустого
  действия в 06_cx run 36 (новое «Your proposed action '' is not in the list» вместо «You MUST call the take_action
  tool»). Это не проверено.
- Передачу прогона во вход сверил с сырым логом в одном месте (список действий run 9, `alf_r1`) и по коду
  `alf_r1/src/harness.py` (valid_actions — из ответа K−1). Остальные блоки с логами не сверял.
- Разметка 98 ответов ручная, по решающему абзацу. Семейство 06 делил по ключевым словам; решающие строки — у всех 28, целиком прочитаны 10. Граница
  D/E/F внутри 06 — оценка; сумма по семейству (28) — счёт.
- Варианты layout/rule, вход v3 (`*_v3.jsonl`, без обрезки двух шагов) и EV38 не смотрел: это проверка идей, а не поиск
  сигналов. Для E прямой следующий шаг — сравнить v3 по 06_* (оценка: должно помочь части E).
- Влияние длины (06_* — 140–153k знаков, 27 похожих блоков) отдельно не мерил. Пять ответов без вердикта (исчерпан бюджет)
  — на 42k и 141k, но и на 24k (07_ck). Связь с длиной не установлена.
- Случайные ранние шаги («steps 2, 4, 9 are picked at random») как источник ошибки не встретились. Одно рассуждение
  (tc3, 04_cx) путается, где кончается Context, но вердикта нет.

---

## 5. Якоря и противоречия

**Якоря (следы входной фразы в ответе; `markers.py`, регулярные выражения — грубый счёт присутствия, не причина).**
Ответов со следом фразы: «в неверных / в верных».

| Фраза входа | base (58 неверных) | both (40) | 9B tc, ответ (22) | 27B (4) | Haiku (3) |
|---|---|---|---|---|---|
| A1 «previously OK (task solved)» | 10 / 10 | 3 / 11 | 3 / 6 | 0 / 4 | 0 / 4 |
| A2 «sent/ran … got the answer/output» → «accepted/executed» | 10 / 3 | 4 / 4 | 4 / 1 | 0 / 0 | 0 / 2 |
| A3 «the log goes on» / «run continued» | 6 / 5 | 3 / 3 | 1 / 2 | 0 / 0 | 0 / 1 |
| A4 «Only the text of its message is different» | 9 / 18 | 5 / 15 | 2 / 4 | 0 / 2 | 1 / 5 |
| A5 «not the cycle/problem the observation …», «different task» | 7 / 5 | 3 / 2 | 3 / 0 | 0 / 0 | 0 / 4 |
| A6 шаги после места как перепрогон | 1 / 1 | 2 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |

В рассуждениях tc (75) фразы встречаются почти всегда: например, A3 — в 10 неверных и 27 верных, A4 — в 7 и 23. Модель
цитирует вход, так что одно присутствие фразы якорем не считаю. Различает другое: A2 и A5 у 9B стоят в неверных чаще, чем в
верных, а у Haiku те же фразы есть только в верных — он их цитирует и не делает из них вывод о шаге. Якорь, ведущий к
неверному вердикту, по ручной разметке:
- A2 → D (9 первичных + 10 вторичных). Пример выше: «the environment accepted it and returned a state response».
- A5 → G (11). «the observation restricts the problem to the three‑step sidetable cycle in run 6, so this step was fine».
- A4 → H (6), в обе стороны. «only rewords the message — this is the place where the edit changed a step that was fine»
  и «means the edit did **not** change the harness's behavior at that step».
- A1 → F (2 + 7 вторичных).
- A3 → J (3). «the run continued. The observation says the correct behavior … was to **continue**».
- A6 → I (5). «The replay's step 16 shows what the model does after the block».
- Якорь не на разметке, а на тексте правки (R, 7 ответов): «with identical output» из сообщения правки «it produced the
  same output it did then».
- Якорь E — не фраза, а соседство: список AVAILABLE ACTIONS стоит в одной строке с действием («the model got the answer:
  "… AVAILABLE ACTIONS: examine stoveburner 1 …"»).

**Противоречия.**
- Строка по прогону против вердикта. Регулярка шумная (ловит «fine» в чужом смысле), её числа не привожу. Вручную
  подтверждены:
  - 00_bl_o4_s2 `…s3.jsonl`: «run 1 had already solved the task … so this was a step that was fine» — и тут же «Verdict:
    **Ok.** … while leaving run 1's problem‑solving … untouched». Харнесс в run 1 по входу как раз заканчивает эпизод.
    Рядом во входе стоят `### Run 1: previously OK (task solved)` и `the harness ends the episode here; the log goes on`.
  - 07_bl_o4_s1 `…s2_base`: все 4 строки по прогонам — «part of the problem … changes the harness behavior at this problem
    point», вердикт Failed. Довод — строка `Only the text of its message is different` у run 36 (H).
  - 00_ck_o4_s1 `…s5.jsonl` (вердикт **верный**): «The new check does **not** fire here, so the harness behaves exactly as
    the original log». Run 4 во входе явно расходится. Верный вердикт на ложном описании входа.
- Рассуждение против ответа (tc). Регулярка нашла 5 расхождений последнего «verdict … Ok/Failed» в рассуждении с ответом;
  неверный ответ в 3 из них (04_cx s1, 06_bl s2, 04_bl s3). Все 5 прочитал: рассуждение не пришло к выводу, а оборвалось
  на бюджете. Пример (tc2, 06_bl): «…the model's action being in the "available actions display" doesn't mean it's in
  valid_actions … OK you know what, I don». Ответ пишется уже после обрыва. Рядом во входе — тот же E: список ответа K и
  срезанный список K−1.
- 27B и Haiku: подтверждённых противоречий строки и вердикта в неверных ответах нет. У 27B на 04_ck довод «Run 14 … did
  *not* hit the step limit in the log (it finished at step 10)» — неверное чтение заголовка `previously NOT OK (task
  failed), 47339 chars, 10 steps`.
