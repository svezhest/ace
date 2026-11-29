# BR2 — ревьювер 9B T: отказ report из-за пути в evidence

[Указатель](../INDEX.md) · правила — [BR-rules](BR-rules.md) · соседняя отбивка — [BR1](BR1-bounce-notrun.md)

- **Что в логах (RV2 9B, 40 сессий).** Отказов report 49: тип (evidence строкой) 26 — следующий ход report в 22,
  записан в 16; путь 23 — следующий ход **bash в 9** (ищет файл: `find / -name results.jsonl`, `ls -la`), и этот
  bash отбит «Not run: N calls since your last report»: отказанный report счётчик не сбрасывает. Почти все пути —
  `results.jsonl` вместо `logs/results.jsonl`.
- **Текст сейчас** (`evidence.py:46-60`): «Error: report not recorded.\n- '<элемент>': No such file: results.jsonl.
  Similar: logs/results.jsonl\nEach evidence item is free-form text: … Fix it and call report again, e.g. …». Факт
  верный, но «Similar» — слово подсказки, не утверждение; 9B не верит и идёт проверять.
- **Префиксы.** Все 10 сессий, где отказ — только из-за путей и у каждого пропавшего пути ровно один файл с тем же
  именем (тогда замена верна всегда); до конца хода с первым таким отказом. По логам следующий ход: report 5, bash 5.
- **Сверка восстановления (29.11 05:05).** prompt_tokens = следующему ходу лога, 10 из 10 — после двух поправок
  сборки: заметки «[harness] …» пишутся только в лог (`run.w`), модели не идут; в финальной фазе модель получает
  `FINAL_TOOLS` без bash (`turn.py:18`) — 2 префикса из 10 (там bash невозможен, мерка — report / другое).
  Префиксы BR1 и BR1b от этих поправок не изменились (сверено пересборкой).
- **Варианты.** R0 — как сейчас. R1 — строка ошибки утвердительно: «evidence path results.jsonl does not exist; the
  file with that name is logs/results.jsonl.», справка по формату остаётся. R2 — то же + «Nothing else in this report
  is wrong. Send the same report again with the path changed (results.jsonl -> logs/results.jsonl).» без справки
  (действие верно всегда: другие ошибки валидатор перечислил бы). 2 seed → 20 на вариант. Код `probes/1129/br2.py`.
- **Мерка.** Первый вызов следующего хода: report с исправленным путём / report с той же ошибкой / bash / другое.
- **Ожидание (до запуска, 29.11 04:52).** R0 ≈ лог: report 8–12 из 20, bash 8–12. R1: report 13–16. R2: report ≥ 17,
  bash ≤ 2. Если R2 не лучше R1 — лишнее действие не помогает, оставить R1 (короче, без указаний).
- **Отдельно, в коде (не формулировка):** отказанный report должен сбрасывать счётчик отбивки «Not run» или хотя бы
  не давать bash сразу отбить — модель пыталась отчитаться. Решать с автором.
- **Итог.** —
