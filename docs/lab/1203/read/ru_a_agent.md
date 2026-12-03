# RU — отчёт агента А: чем модели решают типовые задачи чтения логов (03.12)

[RU](../RU-runs-usage.md) · отчёт субагента дословно; мной перепроверено только оговорённое в RU.

## Чем модели на деле читают логи: разбор 7149 команд из 281 сессии

## Сводка

- **27B читает логи через `runs`, 9B — мимо неё.** Настоящих вызовов `runs` 868 команд из 7149: R27B 259/442 (59%), R9B 383/4172 (9%), W9B 226/2535 (9%). Медианная доля `runs` в сессии: 0,59 / 0,06 / 0,08; у R9B 70 из 191 сессии без единого вызова.
- **Флаг `runs` в выгрузке завышен.** Он стоит на 1228 командах; в 270 из них «runs» — слово в echo или python, а логи читаются сырьём (флаги `runs` и `raw_logs` взаимоисключающие). Все мои числа — по собственному разбору.
- **18–20% команд вообще не выполнились** (`ok` = None/False, 1395 штук: «Not run: N calls since your last report», «This command was already run…», «Don't repeat yourself»). «Следующий ход» после них — обычно та же команда.
- **`runs` почти не ошибается, сырой путь у 9B ошибается часто.** Ошибка в stderr: `runs` около 1%, мимо `runs` — R9B 12%, W9B 14%, R27B 0. Главные причины: не угадано устройство записи (`KeyError: 'message'` 71, `'content'` 26, `'tool_calls'` 15, `NoneType` 46) и экранированные кавычки внутри JSON.
- **После сырой ошибки 9B на `runs` не переходит**: 6 переходов на 765 ошибок, обычно правит ту же команду.
- **Из `runs` используются три формы**: `show N A-B` (385 из 510 show), `steps` (257), пустой список (73). `--role/--event` — 10 раз (для env и harness — ни разу), `--chars` — 23, `grep` — 71.
- **Пять повторяющихся ловушек `runs`**: `\|` в `runs grep` молча даёт «no matches»; `steps N A B` через пробел не работает (в `show` работает); `--chars A-B` шире 4000 молча режется, а подсказку съедает `| grep`; `2>/dev/null` прячет сообщение об ошибке; `runs N` без `show`.
- **Сырой `sed -n` заливает контекст**: без конвейера медиана вывода 7–8 тыс. знаков, 43–53% больше 8 тыс., максимум 65–76 тыс. У `runs show` медиана 3,3–5 тыс., максимум 7,7 тыс.

Как получены числа: «регулярка» — счёт по всем 7149 командам моими скриптами; «глазами N» — прочитаны команда и начало ответа. Группы: R27B, R9B — reviewer, W9B — writer.

Общие числа (регулярка):

| | R27B | R9B | W9B |
|---|---|---|---|
| Команд / сессий | 442 / 21 | 4172 / 206 | 2535 / 54 |
| Не выполнено харнессом | 91 | 922 | 382 |
| Команд с вызовом `runs` | 259 | 383 | 226 |
| show / steps / grep / список | 211 / 56 / 5 / 7 | 227 / 75 / 28 / 59 | 72 / 126 / 38 / 7 |
| `runs N` без подкоманды | 0 | 35 | 1 |

`runs` не запустилась 28 раз (R9B 27, R27B 1; «bad interpreter», res_1124/rv2); после этого 24 раза из 27 следующая команда сырая. Ещё 3 у W9B — `cd logs && python3 tests/runs.py` (неверный каталог).

## 1. Показать шаг (сообщение N или вызов K)

**Чем (регулярка):**

| Форма | R27B | R9B | W9B |
|---|---|---|---|
| `runs show N A-B` | 192 | 171 | 22 |
| `runs show N A B` (пробел) | 0 | 9 | 26 |
| `runs steps N A-B` | 0 | 39 | 110 |
| `sed -n 'Np'` / `'A,Bp'` по logs/run | 21 | 428 | 169 |
| python `lines[N]` | 13 | 115 | 71 |

- Одно сообщение через `runs show N A` запрошено 1 раз; всегда берут диапазон, медиана ширины 10–11 сообщений.
- В сессиях, где `runs` работала: R9B 208 `runs` против 198 `sed`, W9B 170 против 110, R27B 200 против 16.
- После `sed` у R9B: как есть 156, `| cut -c` 114, `| python` 98, `| jq` 76.

**С первого раза (глазами 32: 14 `runs`, 18 сырых):**
- `runs show A-B` возвращает нужное. Если в диапазоне длинное сообщение, вывод обрывается на границе; модель идёт по подсказке следующим диапазоном (`show 13 25-52` → `36-52` → `47-52`).
- `sed` по регулярке: R9B 326 вывод / 33 ошибка / 69 не выполнено; W9B 132 / 20 / 15.

**Ошибки:**
- `steps N A B` через пробел — 6 команд; в одной сессии три подряд, форму `A-B` модель не нашла.
- Номера строк вместо номеров вызовов в `steps` — 2 случая.
- `2>/dev/null` прячет сообщение, модель видит пустоту.

**Примеры:**
- res_1124/rv2/27b/logs/r18_final_s1_27b_r4-6-7-12-18_run18_s1.jsonl t8: `runs show 18 160-176` → t9 `runs show 18 174-176`.
- tree3_1203/n0.review/logs/r7-17-19-22-30_final_s1004_d4.jsonl t1–t2: `runs steps 7 13 17 21` → «runs: unexpected '17': runs steps N [A-B]» → `runs steps 7 5 14` → `runs steps 7 60 72` (та же ошибка).
- ch1_1202/logs/04_ch3_s1.jsonl t6: `cd /; python3 tests/runs.py steps 7 20 30 2>/dev/null | head -40` → «(no output)»; t8 с `2>&1` увидела ошибку и ушла на `steps 7 2>&1 | head -40`.
- l1_1129/logs/05_l1b_s1.jsonl t9: `python3 tests/runs.py steps 6 44-54` → «runs: logs/run_6.jsonl has 9 model calls (1-9)».
- res_1124/rv2/9b/logs/r6_final_s1_9b_r4-6-7-12-18_run6_s1.jsonl t19: `runs show 6 2-24 2>/dev/null | head -60` → «(no output)» (`runs` сломана, stderr скрыт) → t20 `sed -n '2,24p' logs/run_6.jsonl | jq -c …`.

## 2. Прочитать длинное сообщение полностью

**Чем:**
- `--chars` — 23 команды: R27B 17 (5 не выполнены), R9B 3, W9B 3.
- Мимо (регулярка): `sed -n 'Np' … | cut -c1-N` — R9B 69, R27B 16, W9B 2; `sed -n 'Np' | jq -r '.message.content'` — R9B 28; окна `cut -c<≥1000>-` — R9B 5.

**С первого раза (глазами 40: все 23 `--chars` и 17 сырых):**
- Длинное сообщение чаще пропускают, чем дочитывают. Из 32 выводов `runs show`, где в начале виден заголовок длиннее 4000 знаков, следующая команда: другой диапазон 19, `--chars` 3, другая `runs` 5, сырьё 4, конец сессии 1.
- У 9B из 6 `--chars` три с неверной формой: `--chars 8000`, `--chars 1000`, `--chars 64-68` без номера сообщения.
- В сырых из 17 прочитанных 5 сорвались на пути к полю.

**Ловушка `--chars` (проверил на стенде):**
- `--chars 4001-10493` отдаёт только 4001–8000; подсказка «more: … --chars 8001-» стоит в конце и съедается `| grep`.
- Кусок — одна строка сырого JSON, поэтому `grep -n` возвращает либо весь кусок, либо ничего.
- В сессии r4 (27B) на это ушло t21–t42.

**Примеры:**
- res_1124/rv2/27b/logs/r4_final_s1_27b_r4-6-7-12-18_run4_s1.jsonl t21: `runs show 4 27 --chars 4001-10493 | grep -n "unfollow\|following"` (вернулся весь кусок одной строкой); t33 `… | grep -n "liked_songs"` → пусто; t41 `runs show 4 27 --chars 1-4000 | grep -c "show_liked_songs"; runs show 4 27 --chars 4001-8000 | grep -c "show_liked_songs"` → `1` / `0`.
- res_1124/rv2/27b/logs/r13_final_s1_27b_r1-4-9-13-19_run13_s1.jsonl t21: `runs show 13 57 --chars 4001-18191 | grep -E '"transaction_id"|"email"|"created_at"|"private"' | head -80` → пусто (в сыром куске кавычки экранированы) → t22 свой python.
- tree3_1203/n0.review/logs/r7-17-19-22-30_final_s1004_d4.jsonl t3: `runs show 7 13 --chars 1000; echo "===="; jq -c '.content' logs/run_7.jsonl | sed -n '2p'` → «--chars needs a range like 4001- or 4001-8000» и `null`.
- l2_1201/logs/t4_l2_s1.jsonl t56: `sed -n '42p' logs/run_1.jsonl | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['content'])"` → KeyError → t57 `d['message']['content']`.
- d2_1203/logs/r7_final_s1_p7_7.jsonl t13: `sed -n '44p' logs/run_7.jsonl | jq -r '.message.content' | cut -c1-900` → `null` (строка 44 — bridge execute, поля message нет).

## 3. Последние сообщения прогона

**Чем (регулярка):**

| Форма | R27B | R9B | W9B |
|---|---|---|---|
| `--tail` в вызове `runs` | 1 | 39 | 8 |
| `tail -K файл`, K>1 | 0 | 26 | 8 |
| `tail -1 файл` | 2 | 24 | 4 |
| python `[-K:]` | 0 | 30 | 5 |
| `runs steps … \| tail` | 1 | 5 | 15 |

- Значения K у `--tail`: 6 — 16 раз (число из справки), 8 — 8, 3 — 6.
- 27B хвост берёт явным диапазоном (`runs show 1 169-175`), зная число сообщений из списка.

**С первого раза (глазами 18):**
- `show N --tail K` и `tail` работают.
- Срыв — `runs N --tail K` без `show`: это первая команда во многих сессиях res_1124 R9B. Из 36 таких вызовов: 10 «bad interpreter», 13 «unknown command», 8 сработали (старая версия), остальные не выполнены.
- После «unknown command» в 6 случаях из 13 следующая команда — `runs --help`; дальше примерно пополам `runs show` и `cat`/`sed`.

**Примеры:**
- l2_1201/logs/03_l2_s1.jsonl t5: `python3 tests/runs.py show 9 --tail 6`.
- res_1124/rv3/9b/logs/r1_final_s2_9b_r1-4-9-13-19_run1_s2.jsonl t17: `cd $(pwd) && grep -n "Stop repeating" logs/run_3.jsonl | head; echo "---"; runs show 3 --tail 2`.
- res_1124/rv3/9b/logs/r19_final_s2_9b_r1-4-9-13-19_run19_s2.jsonl t1: `cd "$(dirname run_19.jsonl)" 2>/dev/null; runs 19` → «runs: unknown command '19' (runs --help)».
- tree3_1203/n0.review/logs/r1-2-4-6-7-8-10-11-12-14-15-17-18-19-20-21-22-23-24-25-27-28-30-31-32-33-34-35-37-38_final_s1005_f5.jsonl t7: `echo "===== run_8 last 12 lines ====="; tail -n 12 logs/run_8.jsonl | cut -c1-350`.

## 4. Список проваленных и удачных прогонов

**Чем (регулярка):**

| Форма | R27B | R9B | W9B |
|---|---|---|---|
| `cat …results.jsonl` | 17 | 260 | 43 |
| python `open(results.jsonl)` | 0 | 116 | 94 |
| пустой `runs` | 7 | 58 | 7 |

- Ещё: `grep` по results 39, `jq select(.ok…)` 17.
- Перечитывают results два раза и больше: R9B в 111 сессиях из 206, W9B в 24 из 54, R27B в 1 из 21.

**С первого раза (глазами 20):** `cat` и `runs` дают нужное.

**Ошибки:**
- Путь `results.jsonl` без `logs/`.
- `python3 -m json.tool` на JSONL → «Extra data».
- Фильтр по полю, которое уже выброшено предыдущим шагом конвейера.

**Примеры:**
- res_1124/rv2/27b/logs/r4_final_s1_27b_r1-4-11-24-40_run4_s1.jsonl t1: `runs`.
- res_1124/rv3/9b/logs/r36_final_s1_9b_r4-6-10-23-36_run36_s1.jsonl t17: `grep -o '"reason": "[^"]*"' /logs/results.jsonl | sort | uniq -c`.
- l2_1201/logs/04_l2_s1.jsonl t104: `cat logs/results.jsonl | python3 -m json.tool | head -60` → «Extra data: line 2 column 1» → t106 `head -25 logs/results.jsonl`.
- syn4a_1202/logs/syn4a_s1.jsonl t18: `… $(jq -r '"\(.ok): \(.reason)"' logs/results.jsonl | grep "\"run\": $r") …` → пустой результат у каждого прогона.

## 5. Поиск текста в проваленных или удачных прогонах

**Чем (регулярка):**

| Форма | R27B | R9B | W9B |
|---|---|---|---|
| `runs grep` (вызовов) | 5 | 28 | 38 |
| цикл `for` + `grep` | 11 | 101 | 10 |
| `grep` по маске `logs/run_*.jsonl` | 8 | 38 | 5 |
| `grep` по двум и более названным файлам | 10 | 11 | 2 |

- `runs grep` — 17 сессий; 28 из 38 вызовов W9B приходятся на одну сессию.
- Набор «удачных» задают номерами вручную (`runs grep -i "complete_task" 3 8 15 20`, `for n in 3 7 8 9 12 …`); цикл по `$(jq -r 'select(.ok==true)|.run' logs/results.jsonl)` — 7 команд.

**С первого раза (глазами: все 71 вызов `runs grep` и 16 сырых):**
- 15 из 71 вызовов содержат `\|`. В `runs grep` это буквальная черта: «no matches», а с `-c` — нули по всем прогонам без намёка на причину. Модель делает вывод «такого нет».
- В l2_1201/logs/t4_l2_s1.jsonl так 8 вызовов (t27–t48) вперемешку с рабочими одиночными шаблонами; причину модель не нашла.
- Выдуманные опции: `-o` (2, «invalid option»), `-l`, `--skip 27`.
- Совпадения в строке 1 (fill) и в промпте засоряют выдачу; модели отсекают их `| grep -v '"prompt"'` или `| grep -i "assistant"`.
- Сырой `grep -n` выдаёт целые строки JSON, поэтому почти всегда идёт с `| cut -c1-200` или `| head`.

**Примеры:**
- l2_1201/logs/t4_l2_s1.jsonl t34: `python3 tests/runs.py grep -n "datetime.now\|AttributeError: module 'datetime'" 2>&1 | head -40` → «no matches … in any run»; t37 `… grep -n "AttributeError: module 'datetime'" 2>&1 | head -20` → совпадения в run_2, run_3, run_13.
- l2_1201/logs/t4_l2_s1.jsonl t27: `python3 tests/runs.py grep -i -c "step limit\|timeout\|wrong result\|success" 2>&1 | head -30` → «0 matches in 0 messages» у каждого прогона.
- tree3_1203/n0.review/logs/r14-15-18-23-25_final_s1000_d0.jsonl t1: `cd /; runs grep -i "error\|traceback\|step limit" logs/run_18.jsonl` → «no matches».
- res_1124/rv3/9b/logs/r4_final_s1_9b_r1-4-9-13-19_run4_s1.jsonl t27: `cd "$(pwd)"; runs grep -n "complete_task" 3 4 8 15 20` (работает); t28 то же с `--skip 27`.
- res_1124/rv2/27b/logs/r36_final_s1_27b_r4-6-10-23-36_run36_s1.jsonl t12: `grep -l "desklamp" logs/run_*.jsonl; echo ---; grep -l "look at" logs/run_*.jsonl`.

## 6. Сообщения только от среды (env)

**Чем:**
- Через `runs` — 0. Все 10 употреблений `--role/--event` за выгрузку прочитаны: env среди них нет.
- Мимо, строгая регулярка (фильтр env без упоминания model/execute/harness/prompt) — 412 команд: python 339 (R9B 212, W9B 116, R27B 11), `jq select(.event=="env")` 52 (W9B 33, R9B 19), `grep '"event": "env"'` 19.

**С первого раза (глазами 16):**
- 6 не дали нужного: `KeyError: 'message'`, `NoneType`, пустой вывод, запись в /tmp запрещена.
- У env-записи нет полей `step` и `call`; модели их печатают и получают `null`/`None`.
- Роль у env — `user` или `tool`, поэтому `--role env` вернёт «no messages with role env» (проверил на стенде; модели так не пробовали).

**Примеры:**
- d2_1203/logs/r36_final_s1_ac_36.jsonl t7: `jq -r 'select(.event=="env") | select(.message.role=="tool") | .message.content' logs/run_36.jsonl | grep -c 'AVAILABLE ACTIONS'` → 40.
- syn5_1202/logs/syn5_s2.jsonl t237: `cat logs/run_20.jsonl | jq -r 'select(.event=="env") | "step \(.step): \(.message.content[0:80])"' 2>/dev/null | sed -n '1,40p'` → «step null: Output: …».
- ch1_1202/logs/04_ch3_s1.jsonl t61: python печатает `env messages at steps: [None, None, …]`; t62 смотрит сырую строку.
- res_1124/rv2/27b/logs/r40_final_s1_27b_r1-4-11-24-40_run40_s1.jsonl t38: python считает одинаковые ответы среды («24 x On the dresser 1…») — сработало сразу.

## 7. Обзор прогона по шагам

**Чем:**
- `runs steps` — 257 вызовов (W9B 126, R9B 75, R27B 56) в 81 сессии (R9B 49 из 206, W9B 22 из 54, R27B 10 из 21).
- W9B почти всегда берёт кусок `steps N A-B`.
- R27B всегда берёт весь прогон и режет сам: `| head -30/-40` 22, `| grep` 15, `| sed -n '40,60p'` 5; диапазон `A-B` не использует.
- Мимо: python-скрипты «модель/execute + env» — по широкой регулярке R9B 474, W9B 528. Из 15 прочитанных настоящих обзоров 6, симуляций своего правила 4, прочее 5.

**С первого раза:**
- `runs steps` даёт нужное, включая шапку с результатом, слотами (в том числе instruction) и последней строкой.
- Из 6 самодельных обзоров 3 упали или вернули пустое из-за пути к полю.

**Примеры:**
- res_1124/rv2/27b/logs/r23_final_s1_27b_r4-6-10-23-36_run23_s1.jsonl t10: `runs steps 20 | head -40` → t11 `runs steps 20 | sed -n '40,60p'`.
- ch1_1202/logs/00_ch2_s1.jsonl t6: `cd /; echo "=== RUN 6: all model calls (number: action -> first obs line) ==="; python3 tests/runs.py steps 6 1-50 2>/dev/null`.
- res_1124/rv2/9b/logs/r18_final_s1_9b_r4-6-7-12-18_run18_s1.jsonl t35: `cat > scratch/head.py <<'EOF' … def txt(m): return m.get("content") or "" … EOF python3 scratch/head.py 2>&1` → все строки «-> env stepNone first line: (empty)».
- rv6_1201/9b/logs/r10_final_s1_9b_r4-6-10-23-36_run10_s1.jsonl t22: python «ENV RESPONSE ANOMALIES (model request vs env reply)» — сработало.

## 8. Условие задачи (instruction)

**Чем (регулярка):**

| Форма | R27B | R9B | W9B |
|---|---|---|---|
| поле `instruction` (grep/python по строке 1) | 4 | 123 | 83 |
| текст «Your task is to» | 6 | 80 | 0 |
| `sed -n '1p'/'3p'`, `head -1..3` | 0 | 80 | 8 |
| `runs show N 1[-3]` | 2 | 8 | 7 |
| шапка `runs steps N \| head -30/-40` | 22 | — | — |

- 237 команд (R9B 151, W9B 80, R27B 6) берут условие сразу у многих прогонов в цикле — ищут прогоны с той же задачей.

**С первого раза (глазами 16):**
- Шапка `runs steps` и python `['slots']['instruction']` дают нужное.
- `grep -o '"instruction": "[^"]*"'` обрезает текст на первой экранированной кавычке; так у 27B дважды.
- Шаблон с кавычкой, которой в логе нет, возвращает пустое.

**Примеры:**
- res_1124/rv2/27b/logs/r12_final_s1_27b_r4-6-7-12-18_run12_s1.jsonl t25: `grep -o '"instruction": "[^"]*"' logs/run_15.jsonl logs/run_20.jsonl logs/run_8.jsonl logs/run_3.jsonl` → «logs/run_15.jsonl:"instruction": "Arrange my \"» (обрезано).
- d2_1203/logs/r12_final_s1_p7_12.jsonl t33: `…; for n in 3 8 12 15 20; do echo "--- run_$n ---"; sed -n '1p' logs/run_$n.jsonl | python3 -c 'import json,sys; s=json.load(sys.stdin); print(s["slots"]["instruction"])'; done` — работает.
- res_1124/rv2/9b/logs/r24_final_s2_9b_r1-4-11-24-40_run24_s2.jsonl t31: `grep -o '"Your task is to[^"]*"' logs/run_24.jsonl | head -1` → пусто.
- res_1124/rv2/27b/logs/r18_final_s1_27b_r4-6-7-12-18_run18_s1.jsonl t21: `runs steps 3 | head -30`.

## 9. Промпт агента (всё до первого вызова модели)

**Чем (регулярка):**

| Форма | R27B | R9B | W9B |
|---|---|---|---|
| `runs show N 1-K` / `2-K` (K≤40) | 12 | 42 | 9 |
| `sed -n '1,Kp'` | 3 | 36 | 16 |
| `head -N` / `head -c` | 0 | 40 | 15 |
| фильтр `event=="prompt"` (чаще внутри скриптов) | 0 | 103 | 89 |

- `cat` файла целиком — R9B 17; вывод 30–83 тыс. знаков.

**С первого раза (глазами 18):**
- `runs show N 1-24` за один вызов не помещается: вывод останавливается около 7,5 тыс. знаков, нужно 2–3 вызова, и модели их делают.
- Сообщение 23 длиной 4073 знака показывается обрезанным. Среди всех 23 вызовов `--chars` на него нет ни одного — хвост не дочитывал никто.
- `sed -n '1,40p'` отдаёт всё, но 16–29 тыс. знаков сырого JSON.

**Примеры:**
- rv6_1201/9b/logs/r6_final_s1_9b_r4-6-7-12-18_run6_s1.jsonl t2: `runs show 6 1-24` → следующая `runs show 6 25-53`.
- res_1124/rv2/27b/logs/r6_final_s1_27b_r4-6-7-12-18_run6_s1.jsonl t12: `runs show 6 1-24` → t13 `runs show 6 10-24`.
- l2_1201/logs/06_l2_s1.jsonl t2: `wc -l logs/run_11.jsonl; echo "---"; sed -n '1,40p' logs/run_11.jsonl` (16538 знаков).
- rv6_1201/9b/logs/r4_final_s1_9b_r4-6-7-12-18_run4_s1.jsonl t23: python «CHAIN the model saw (dedup by type+start)».

## 10. Окрестность находки

**Чем (регулярка):**
- Основной способ — два хода, найти номер строки и затем показать диапазон (считаны только соседние команды, где номер виден в первых 1500 знаках ответа — нижняя граница):

| Пара ходов | R27B | R9B | W9B |
|---|---|---|---|
| `grep -n` → `sed -n` | 7 | 24 | 19 |
| `grep -n` → `runs show` | 2 | 3 | 0 |
| `runs grep` → `runs show` | 2 | 1 | 0 |
| `runs grep` → `sed -n` | 0 | 0 | 3 |

- `grep -A/-B/-C` прямо по файлу лога — 4 (R9B), по выводу конвейера — 5.
- python-окно `[i-k:i+k]` — R9B 13, W9B 7.
- У `runs grep` есть 150 знаков с каждой стороны, окна по сообщениям нет; `-A2` он принимает за шаблон: «'foo' is not a run number» (проверил на стенде).

**С первого раза (глазами 17 команд и 6 пар):**
- Двухходовая связка работает.
- `grep -A` по сырому JSON внутри сообщения бесполезен: текст — одна строка с `\n`.

**Примеры:**
- res_1124/rv2/27b/logs/r11_final_s1_27b_r1-4-11-24-40_run11_s1.jsonl t24: `grep -n "put the cd 3 in/on the diningtable 1" logs/run_12.jsonl | head -3` → t25 `sed -n '40,41p' logs/run_12.jsonl | cut -c1-350`.
- res_1124/rv3/9b/logs/r1_final_s2_9b_r1-4-9-13-19_run1_s2.jsonl t17 (`grep -n "Stop repeating" logs/run_3.jsonl …`) → t18 `cd $(pwd) && runs show 3 28-36`.
- rv6_1201/9b/logs/r12_final_s2_9b_r4-6-7-12-18_run12_s2.jsonl t24: `runs show 12 60 --chars 4001- | sed -n '1,200p' | grep -A2 "play_count"` → вернулся весь кусок одной строкой.
- l1_1129/logs/t4_l1b_s1.jsonl t18: `… python3 runs.py show $r --tail 4 2>/dev/null | grep -A2 'bridge end'; done` — работает, потому что у `show` заголовок и тело на разных строках.

## 11. Одно поле у всех шагов (код, действие, итоговый ответ)

**Чем (регулярка):**

| Форма | R27B | R9B | W9B |
|---|---|---|---|
| `grep -o '"поле": "[^"]*"'` | 7 | 82 | 10 |
| `jq … .code / tool_calls / .arguments` | 0 | 94 | 45 |
| `grep '"code"'` / `'"call": "execute"'` | 0 | 22 | 22 |
| `jq select(model) .message.content` | 0 | 34 | 8 |

- Через `runs`: `runs steps` (столбец «что послала модель») и `show --event model,bridge` — 4 раза.
- Остальное — python-скрипты; не считал.

**С первого раза (глазами 17 команд и 7 строк с `"action"`):**
- `grep -o '"code": "[^"]*"'` по строкам execute работает, но режет на первой `\"`.
- `grep -o '"action": "[^"]*"'` даёт пустое: действие лежит внутри экранированной строки `arguments`. Из 25 таких команд 4 чисто пустые, ещё в нескольких в ответе только заголовки echo.
- Обращение к несуществующему полю (`.action`, `has("tool_calls")` на верхнем уровне) ошибки не даёт; модель получает неверную разметку и строит на ней вывод.

**Примеры:**
- res_1124/rv2/27b/logs/r40_final_s1_27b_r1-4-11-24-40_run40_s1.jsonl t26: `grep -o '"action": "[^"]*"' logs/run_40.jsonl | sort | uniq -c` → «(no output)».
- res_1124/rv2/27b/logs/r36_final_s1_27b_r4-6-10-23-36_run36_s1.jsonl t20: python `json.loads(c['function']['arguments'])['action']` + `Counter(acts)` → «Counter({'examine laptop 4': 19, 'look': 10, …})».
- l1_1129/logs/07_l1b_s1.jsonl t25: `jq -r 'select(.event=="model") | select(has("tool_calls")|not) | .message.content' logs/run_1.jsonl | head -8` — `has` на верхнем уровне всегда ложно, выборка «без tool_calls» включает все ответы.
- rv6_1201/9b/logs/r6_final_s2_9b_r4-6-7-12-18_run6_s2.jsonl t40: `echo "=== run 6: search_notes / show_note / update_note codes ==="; grep -o '"code": "[^"]*"' logs/run_6.jsonl | sed 's/"code": "//'`.
- d2_1203/logs/r24_final_s1_a3_24.jsonl t7: цикл `sed -n "${n}p" … | jq -c '.action // empty'` по 24 строкам → пусто.

## 12. Счёт вхождений по прогонам

**Чем (регулярка):**

| Форма | R27B | R9B | W9B |
|---|---|---|---|
| `runs grep -c` | 0 | 2 | 4 |
| `grep -c` по прогонам (цикл или маска) | 10 | 84 | 8 |
| `grep -c` в одном прогоне | 4 | 159 | 50 |
| `… \| sort \| uniq -c` | 7 | 122 | 12 |
| python-счёт по прогонам | 6 | 186 | 132 |

**С первого раза (глазами 18):**
- `for f in logs/run_*.jsonl; do … grep -c …; done` и `grep -c X logs/run_*.jsonl | grep -v ':0'` работают.
- `runs grep -c` с `\|` молча даёт нули (см. задачу 5).

**Примеры:**
- res_1124/rv2/27b/logs/r36_final_s1_27b_r4-6-10-23-36_run36_s1.jsonl t10: `for f in logs/run_*.jsonl; do echo "$f: $(grep -c 'no_tool_call.md' $f)"; done`.
- res_1124/rv2/27b/logs/r1_final_s1_27b_r1-4-11-24-40_run1_s1.jsonl t10: `grep -l "repeated" logs/run_*.jsonl; echo ---; grep -c "no_tool_call" logs/run_*.jsonl | grep -v ':0'; …`.
- l2_1201/logs/t4_l2_s1.jsonl t11: `python3 tests/runs.py grep -i -c "error|Traceback|KeyError|IndexError|AttributeError|failed|wrong" 2>&1 | head -40` → «logs/run_1.jsonl: 7 matches in 3 messages …».
- d2_1203/logs/r19_final_s1_p5_19.jsonl t3: `grep -c "same code as in the previous step" logs/run_19.jsonl; …` → 395.

## 13. Сравнить два прогона

**Чем:**
- Сравнение — это один и тот же запрос к двум прогонам подряд и сличение глазами.
- Регулярка «ровно два прогона + слова сравнения (pass/success/vs/compare)»: R9B 24, W9B 20 (из них через `runs` — 4); три и более прогонов — 24.
- Соседние `runs show/steps` по разным прогонам: W9B 28, R27B 13, R9B 12.
- `diff`/`comm` — 7 команд, почти все по src; по логам одна, и она вернула 200 тыс. знаков.

**С первого раза (глазами 19):** запросы работают; расхождение модель ищет сама по двум выводам.

**Примеры:**
- rv6_1201/9b/logs/r24_final_s1_9b_r1-4-11-24-40_run24_s1.jsonl t6: `echo "===== run_3 (success) first 12 model steps ====="; runs steps 3 2>/dev/null | head -20; echo; echo "===== run_9 (success) ====="; runs steps 9 2>/dev/null | head -30`.
- d2_1203/logs/r40_final_s1_a3_40.jsonl t3: `…; runs steps 22 2>/dev/null | grep -i 'look at\|desklamp\|cd ' | head; echo; …; runs steps 17 2>/dev/null | grep -i 'look at\|desklamp\|cd ' | head`.
- res_1124/rv5/9b/logs/r4_final_s1_9b_r1-4-9-13-19_run4_s1.jsonl t21: `echo "=== warnings in passing run 3? ==="; grep -inE "repea|stop repeating|split|no .+code block|more than one" logs/run_3.jsonl | head; …; grep -inE "repea|stop repeating" logs/run_20.jsonl | head; …` — первым совпадением пришла строка 1 (fill) целиком.
- tree3_1203/n0.review/logs/r1-2-4-6-7-8-10-11-12-14-15-17-18-19-20-21-22-23-24-25-27-28-30-31-32-33-34-35-37-38_final_s1005_f5.jsonl t21: `cd logs … diff run_4.jsonl run_22.jsonl && echo "4==22 identical for all lines"` → 200000 знаков.

## 14. Повторы и циклы

**Чем (регулярка):**
- Только мимо `runs`: `… | sort | uniq -c` — R9B 54, W9B 6, R27B 4; python `Counter` по коду или действию — R9B 57, W9B 32, R27B 3.
- python «сравнить с предыдущим шагом» — R9B 191, W9B 313, R27B 6 (широкая регулярка; у W9B это в основном прогон собственного детектора, см. «сверх списка»).
- `runs steps | sort | uniq -c` — 2.
- Часть повторов модели видят глазами в `runs steps A-B`.

**С первого раза (глазами 19):**
- Python `Counter` у 27B работает сразу.
- У 9B частые срывы: `grep -o '"action"…' | uniq -c` → пусто; распаковка кортежей (`ValueError: not enough values to unpack`); `NoneType`.

**Примеры:**
- res_1124/rv2/27b/logs/r19_final_s1_27b_r1-4-9-13-19_run19_s1.jsonl t25: python печатает `i, call, len(c), same/diff` для каждого ответа модели (30121 знак вывода).
- res_1124/rv2/9b/logs/r24_final_s1_9b_r1-4-11-24-40_run24_s1.jsonl t11: `…; grep -o '"action": "[^"]*"' logs/run_12.jsonl | sort | uniq -c | sort -rn | head -20` → под заголовком пусто.
- d2_1203/logs/r7_final_s1_p7_7.jsonl t20: `… jq … '.message.content' logs/run_7.jsonl | sed 's/[[:space:]]*$//' | cut -c1-60 | sort | uniq -c | sort -rn | head`.
- l1_1129/logs/04_l1b_s1.jsonl t15: `echo "=== RUN 7 (problem): steps 10,12,14 (A,B,A, no productive step between) ===" && python3 tests/runs.py steps 7 10-14`.

## 15. Только сообщения харнесса

**Чем:**
- `runs show --event harness` — 0 раз. Через `runs` только поиск по тексту предупреждения (`runs grep -i "same code" …`, несколько вызовов) и один `runs grep -ni "harness" 4`.
- Мимо, строгая регулярка (фильтр harness без model/env/execute) — 171 команда: `grep` по слову «harness» 62, `grep` по тексту предупреждения 53 (R9B 40, W9B 7, R27B 6), python 50, `jq` 6.

**С первого раза (глазами 15):**
- `grep -n '"event": "harness"'` и `jq 'select(.event=="harness") | .message'` дают нужное.
- В python те же срывы на пути к полю и на импорте несуществующего модуля.
- У harness-записи нет `call` и `step`; привязку к шагу модели строят соседними строками.

**Примеры:**
- rv6_1201/9b/logs/r9_final_s2_9b_r1-4-9-13-19_run9_s2.jsonl t7: `jq -c 'select(.event=="harness") | .message' logs/run_9.jsonl`.
- res_1124/rv2/27b/logs/r11_final_s1_27b_r1-4-11-24-40_run11_s1.jsonl t14: `grep -n "not_shown\|harness" logs/run_11.jsonl | head; echo ---; grep -c "event" logs/run_11.jsonl`.
- syn4a_1202/logs/syn4a_s2.jsonl t139: python печатает `line 59 | call None | step None | You sent the same code…`.
- res_1124/rv3/9b/logs/r4_final_s1_9b_r1-4-9-13-19_run4_s1.jsonl t32: `cd "$(pwd)"; runs grep -ni "harness" 4` → «no matches for harness in runs 4».
- syn5_1202/logs/syn5_s1.jsonl t15: `…; python3 tests/runs.py grep -n "same code" 9; …; sed -n '56p;58p;59p;60p' logs/run_9.jsonl`.

## 16. Соответствие «строка ↔ шаг ↔ номер вызова»

**Чем (регулярка):**
- Готовое соответствие даёт `runs steps` («K @строка»), 257 вызовов.
- Мимо: `grep -n` по `"event"/"call"/"step"` — R9B 78, W9B 48; `nl -ba` — R9B 55, W9B 10; python `enumerate` с печатью строки и call/step — R9B 135, W9B 99, R27B 6.
- Переход «`@строка` из steps → `show`/`sed` на эту строку» найден 6 раз; это нижняя граница, видны только первые 1500 знаков.

**С первого раза (глазами 17):**
- `grep -n '"step": 13'` работает.
- Python иногда печатает индекс с нуля и называет его строкой; следующий `sed` тогда сдвинут на одну.
- Номер шага execute и номер вызова модели расходятся, когда харнесс блокирует ход; модели выясняют это отдельными командами.

**Примеры:**
- l2_1201/logs/01_l2_s1.jsonl t120: `echo "=== events around step 13-15 in run_1 ==="; grep -n "\"call\": 1[2-6]\|\"step\": 1[2-6]\|\"call\": \"execute\"" logs/run_1.jsonl | grep -E "1[2-6]" | cut -c1-90`.
- ch1_1202/logs/04_ch3_s1.jsonl t14: python `print(o.get('event'), 'line', i+1, 'step', o.get('step'))` по первым 77 строкам.
- syn5_1202/logs/syn5_s1.jsonl t35: `for r in 14 17 18; do echo "===== run_$r ====="; grep -n '"event": "bridge"\|"event": "model"\|"event": "harness"' logs/run_$r.jsonl | sed -n '1,50p'; done` → 45061 знак (строки целиком).
- l1_1129/logs/05_l1b_s1.jsonl t9: `python3 tests/runs.py steps 6 44-54` — номера строк вместо номеров вызовов.

## 17. Причина конца прогона

**Чем (регулярка):**
- Главный источник — results.jsonl (задача 4) и шапка `runs steps`, где есть строка результата и последняя строка лога.
- Отдельно: фильтр `call=="end"` (grep/jq/python) — R9B 176, W9B 70, R27B 5; `tail -1/-2 файл` — R9B 36, W9B 4, R27B 2; `runs show --tail 1-3` — 6; results по номеру прогона — 13.
- Из 17 прочитанных причина конца была целью в 9. Обычно её берут сразу по всем прогонам циклом.

**С первого раза:**
- Работает.
- Поля end-записи меняются между стендами (`reason`, `status`, `detail`), модели уточняют их отдельным вызовом.

**Примеры:**
- res_1124/rv2/27b/logs/r6_final_s1_27b_r4-6-10-23-36_run6_s1.jsonl t18: `for f in logs/run_*.jsonl; do n=$(basename $f .jsonl | sed 's/run_//'); turns=$(grep -c '"call": "send"' $f); last=$(tail -1 $f | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("reason",""))'); echo "run $n: sends=$turns end=$last"; done`.
- ch1_1202/logs/00_ch2_s1.jsonl t5: `cd /; echo "=== RUN 12 results ==="; cat logs/results.jsonl | jq -c 'select(.run==12)'; …`.
- res_1124/rv2/9b/logs/r36_final_s2_9b_r4-6-10-23-36_run36_s2.jsonl t6: `… grep -h '"call": "end"' logs/run_*.jsonl | sort | uniq -c`.
- res_1124/rv2/27b/logs/r19_final_s1_27b_r1-4-9-13-19_run19_s1.jsonl t22: python по прогонам (3,8,15,19,20) печатает число model/harness и `json.loads(lines[-1])`.

## Сверх списка

Счёт регуляркой; отдельной выборки по этим задачам не читал, примеры — из команд, прочитанных выше.

1. **Проиграть лог через свой код или правило** — «сработал бы мой хук или детектор на этом прогоне, на каком шаге». Самая частая задача писателя.
   - С импортом `hooks`/`harness`: 290 команд (W9B 228, R9B 62; 17 сессий).
   - Самодельная симуляция (`fires`/`simulate`/`replay`/`should_block`/`detect`): ещё 270 (W9B 219, R9B 51; 51 сессия).
   - Примеры: l1_1129/logs/04_l1b_s1.jsonl t68 и t108 (`def recent_codes(run, upto_step…)` → таблица PASS/FAIL по прогонам); tree3_1203/n0.write/logs/t3_w1.jsonl t58 (`def simulate(run)` — «hook_fires / guard_fires» на каждом вызове).
   - `runs` здесь не участвует: нужен лог как последовательность (код, вывод) в python.

2. **Выяснить устройство записи** — какие ключи у события, сколько событий каждого типа: 274 команды (R9B 200, W9B 74) в 102 сессиях. Медианный ход около 17: это не только начало сессии, а возврат после каждого `KeyError`.
   - Примеры: d2_1203/logs/r9_final_s1_p5_9.jsonl t9 (`sed -n '46p' logs/run_9.jsonl | jq -r 'keys'; …`); res_1124/rv4b/9b/logs/r10_final_s2_9b_r4-6-10-23-36_run10_s2.jsonl t7 (`jq -r '.event' logs/run_10.jsonl | sort | uniq -c`).

3. **Та же задача в других прогонах**: 237 команд (R9B 151, W9B 80, R27B 6) в 59 сессиях.
   - Пример: d2_1203/logs/r10_final_s1_ac_10.jsonl t3 (`for n in $(seq 3 40); do if grep -q "cool some potato and put it in garbagecan" logs/run_$n.jsonl; then echo "run $n: SAME TASK"; fi; done`).

4. **Разобрать содержимое одного длинного ответа среды** (список API, транзакции, документация): 180 команд (R9B 111, W9B 54, R27B 15) в 40 сессиях.
   - Примеры: res_1124/rv2/27b/logs/r13_final_s1_27b_r1-4-9-13-19_run13_s1.jsonl t25 (`re.findall(r'"transaction_id": (\d+)', c)`); d2_1203/logs/r18_final_s1_p7_18.jsonl t18 (`jq -r 'select(.event=="env") | .message.content' … | grep -oE '"name": "[a-z_]+"' | sort -u`).

5. **Размер и состав**: `wc -l logs/run_N.jsonl`, `ls logs/` — 303 команды в 175 сессиях. Пустой `runs` это уже показывает, но его зовут в 73 командах.

6. **Сводная таблица по всем прогонам** (число вызовов, конец, число предупреждений у каждого) — пересекается с задачами 12 и 17; отдельно не считал.

7. **Проверка отсутствия** («встречалось ли X вообще») — `grep -c` в ожидании нуля; отдельно не считал. Именно здесь `\|` в `runs grep` даёт ложное «нет».

8. **Вывалить файл целиком** (`cat logs/run_N.jsonl`) — 13 команд R9B, 30–83 тыс. знаков.

## Что не смотрел

- **Ответы дальше первых 1500 знаков.** Подсказки `runs` о продолжении стоят в конце вывода и в выгрузке не видны; «что вернулось» оценено по началу и по `full_chars`.
- **Рассуждения моделей между командами и их промпты.** Почему 9B выбирает сырьё, по данным не видно.
- **Команды, не читающие логи.** «Следующий ход» — это следующая команда из выгрузки, между ними могли быть другие.
- **Правильность выводов моделей.** Ложные «нет совпадений» отмечены по механике, а не по итоговым отчётам.
- **Большая корзина python-скриптов.** Доли внутри неё (обзор / симуляция / прочее) — из выборок по 15–20 команд; широкие регулярки в задачах 7, 14, 16, 17 — верхняя граница кандидатов.
- **Версии `runs`.** Поведение проверял только на нынешней `/Users/user/Projects/nrhsi-reviewer/nrhsi/bin/runs` в `tree3_1203/n0`; в res_1123c/res_1124 стояли другие версии (там иногда работала `runs N`).
- **Различие 27B и 9B смешано с экспериментом.** Все 21 сессия 27B — из res_1123c/res_1124, роль только reviewer; писателя 27B в данных нет.
- **Разбивка по сериям и вес сессий.** Числа взвешены по командам; длинные сессии (syn5, l1, l2) весят больше. Например, 28 из 38 `runs grep` писателя — одна сессия.
- **21 команду**, где мой разбор нашёл вызов `runs`, а флаг выгрузки `runs=false`, глазами не проверял.

Скрипты лежат в `/private/tmp/claude-501/-Users-user-Projects-itmo/0b27b398-da99-461f-b5a5-02754fadcd5d/scratchpad/ru_a/` (`load.py`, `feat.py`, `tasks.py`, `rd.py`, `probe.sh`, `probe2.sh`). В репозиториях nrhsi ничего не менял, модели не запускал.
