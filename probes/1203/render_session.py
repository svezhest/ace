"""Лог сессии (ревьювер / писатель / слияние) -> .md целиком: инструменты, системный промпт, первое сообщение, каждый ход
(мышление, ответ, вызовы, что вернулось модели), вставки харнесса, вердикты оценщика с его входом как есть."""
import json, os, sys
LOG, OUT, TITLE, INTRO = sys.argv[1:5]
TOOLS = sys.argv[5] if len(sys.argv) > 5 and sys.argv[5] != "-" else None
REVIEW_IN = sys.argv[6] if len(sys.argv) > 6 else None
rows = [json.loads(x) for x in open(LOG)]
F = "`````"
def block(text, lang="text"):
    return f"{F}{lang}\n{str(text).rstrip()}\n{F}\n"
m = rows[0]; lim = m.get("limits") or {}
o = [f"# {TITLE}\n", INTRO + "\n",
     f"Лог: `{LOG.replace('/Users/user/Projects/nrhsi/', '')}`. Стенд `{(m.get('stand') or {}).get('name')}`, температура "
     f"{m.get('temperature')}, seed {m.get('seed')}, бюджет мышления {m.get('think_budget') or lim.get('think_budget')}, "
     f"рассуждение в истории: {m.get('think_history', 'нет (флага нет)')}.\n",
     "Как читать: в каждом ходе — **мышление** (в историю следующих ходов не идёт), **ответ**, **вызовы** и **что вернулось "
     "модели** — тот текст, который она получила. Вставки харнесса и вердикты оценщика стоят там, где были в беседе.\n"]
ts = m.get("tool_schemas") or (json.load(open(TOOLS))["tools"] if TOOLS else None)
if isinstance(ts, str):
    try: ts = json.loads(ts)
    except ValueError: pass
o += ["## Инструменты (как переданы модели)\n", block(json.dumps(ts, ensure_ascii=False, indent=1) if not isinstance(ts, str) else ts, "json")]
o += ["## Лимиты сессии (модели не печатаются, если не сказано иное)\n", block(json.dumps(lim, ensure_ascii=False, indent=1), "json")]
o += ["## Системный промпт\n", block(m["system"]), "## Первое сообщение (user)\n", block(m["first_user"])]
calls = 0
for r in rows[1:]:
    t = r.get("type")
    if t == "note":
        o += ["### Вставка харнесса (user)\n", block(r["text"])]
    elif t == "review":
        o.append(f"### Оценщик (check, после {r.get('call')} вызовов инструментов; стенд оценщика `{r.get('stand')}`)\n")
        for p in r["parts"]:
            o.append(f"**Часть `{p.get('part')}` — вердикт {p.get('verdict')}**" + (f" ({p.get('sec')} с, вход {p.get('chars_in')} знаков)" if p.get("sec") else "") + "\n")
            f = REVIEW_IN and os.path.join(REVIEW_IN, f"{r.get('call')}_{p.get('part')}.txt")
            if f and os.path.exists(f):
                o += ["Вход оценщика (сообщение user, как есть; системный промпт оценщика — в конце файла):\n", block(open(f).read())]
            elif p.get("verdict") != "skip":
                o.append("_(файл входа оценщика не найден)_\n")
            if p.get("content"):
                o += ["Ответ оценщика целиком:\n", block(p["content"])]
    elif t == "turn":
        u = r.get("usage") or {}
        o.append(f"## Ход {r['i']}{' (финальная фаза)' if r.get('final') else ''}\n")
        o.append(f"_{r.get('sec')} с; промпт {u.get('prompt_tokens')} токенов, сгенерировано {u.get('completion_tokens')}; конец генерации: {r.get('finish_reason')}_\n")
        if r.get("error"):
            o += ["**Ошибка вызова модели**\n", block(r["error"])]
        if r.get("reasoning"):
            o += ["**Мышление**\n", block(r["reasoning"])]
        if r.get("content"):
            o += ["**Ответ**\n", block(r["content"])]
        for c, res in zip(r.get("tool_calls") or [], r.get("results") or []):
            name = c.get("name")
            try: args = json.loads(c.get("arguments") or "{}")
            except Exception: args = c.get("arguments")
            if name == "bash" and isinstance(args, dict) and set(args) == {"command"}:
                o += ["**Вызов bash**\n", block(args["command"], "bash")]
            elif isinstance(args, dict) and all(isinstance(v, str) for v in args.values()) and any("\n" in v for v in args.values()):
                o.append(f"**Вызов {name}**\n")
                for k, v in args.items():
                    o += [f"`{k}`:\n", block(v)]
            else:
                o += [f"**Вызов {name}**\n", block(json.dumps(args, ensure_ascii=False, indent=1), "json")]
            shown = res.get("shown")
            if shown == "(= output_head)" or shown is None:
                shown = res.get("output_head", "")
            meta = []
            if "full_chars" in res: meta.append(f"вывод {res['full_chars']} знаков")
            if res.get("truncated"): meta.append("обрезан для модели")
            if res.get("timed_out"): meta.append("таймаут")
            o += [f"**Вернулось модели**{' (' + ', '.join(meta) + ')' if meta else ''}\n", block(shown)]
    elif t == "end":
        o += ["## Конец сессии\n", f"Причина: `{r.get('reason')}`.\n"]
        for i, rep in enumerate(r.get("reports") or [], 1):
            o += [f"### Принятый report #{i}\n", block(json.dumps(rep, ensure_ascii=False, indent=1), "json")]
        for k in ("diff", "final_diff"):
            if r.get(k): o += [f"### Итоговый diff\n", block(r[k], "diff")]
        if r.get("stats"): o += ["### Счётчики\n", block(json.dumps(r.get("stats"), ensure_ascii=False, indent=1), "json")]
    else:
        o += [f"### Запись `{t}`\n", block(json.dumps(r, ensure_ascii=False, indent=1), "json")]
open(OUT, "a" if os.environ.get("APPEND") else "w").write("\n".join(o))
print(OUT, os.path.getsize(OUT) // 1024, "KB")
