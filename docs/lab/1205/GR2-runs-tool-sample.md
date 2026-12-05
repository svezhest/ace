# Инструмент `runs`: как выглядит вызов (06.12)

Всё ниже — настоящее: схема и строка промпта выведены из `nrhsi/bin/runs`, вызовы — первый ход пробной сессии
фильтратора (9B `ornith15-9b` q8 с рассуждением, профиль `res9t7`) на журналах ALFWorld новой формы, 06.12 00:24.
Вывод в разделах 2 и 3 воспроизведён той же командой на тех же журналах (с записанным в логе сессии сверен).
Лог сессии — во временном каталоге (`scratchpad/trial/f/logs/`), в репозиторий не входит.

## 1. Что модель получает об инструменте

**Схема в запросе** (поле `tools`, рядом с `bash`, `report`, `reject`, `finish`):

```json
{
 "type": "function",
 "function": {
  "name": "runs",
  "description": "Prints the runs recorded in logs/. A run is a list of events in the order of time: one event is one line of logs/run_N.jsonl, and its number is the field n of that line. Each event has a kind (the field event): prompt — event 1: everything the model got before its first reply, printed in parts under the number 1 (the fields of the event and the tools given to the model, if there are any, then its messages one by one); model — a reply of the model; env — what the task answered; harness — a message the harness added; bridge — a record of a call through the bridge, not a message. A message also has the role it was sent with. In a line of logs/run_N.jsonl a message is the field message: its role, its content and, in a reply of the model, tool_calls; event 1 holds messages — a list of them — and, when the model was given tools, tools. Every other field of a line is written by the harness whose runs these are. Examples: runs() — the runs: number, outcome, events; runs(outcome=\"failed\") — only the failed ones (also: ok, or a reason from the list); runs(run=[6]) — run 6, one line per event; runs(run=[6], from=40, to=45, format=\"full\") — events 40-45 with their whole text; runs(run=[6], from=-3, format=\"medium\") — the last three events; a long text is cut in the middle; runs(run=[6], event=\"prompt\", format=\"medium\") — what the model got before its first reply; runs(run=[6], event=\"model,harness\") — only these kinds of events (-KIND leaves a kind out); runs(run=[6], grep=[\"-i\", \"error\"]) — grep over the whole text of run 6; runs(outcome=\"failed\", event=\"env\", grep=[\"-c\", \"error\"]) — a count for each failed run.",
  "parameters": {
   "type": "object",
   "properties": {
    "run": {
     "type": "array",
     "items": {
      "type": "integer"
     },
     "description": "The numbers of the runs. Without it — every run; with nothing else given — the list of the runs: number, outcome, how many events."
    },
    "outcome": {
     "type": "string",
     "description": "Only the runs with this outcome: failed, ok, or a reason from the list of the runs."
    },
    "from": {
     "type": "integer",
     "description": "The number of the first event to print. A negative number counts from the end: -3 is the last three events."
    },
    "to": {
     "type": "integer",
     "description": "The number of the last event to print."
    },
    "event": {
     "type": "string",
     "description": "Only these kinds of events, separated by commas: prompt, model, env, harness, bridge. -KIND leaves a kind out."
    },
    "format": {
     "type": "string",
     "description": "How to print the events: oneline — one line per event, a long text cut; medium, full — a header for each event and its text under it, medium cuts the middle of a long text; json — the lines of logs/run_N.jsonl as they are."
    },
    "grep": {
     "type": "array",
     "items": {
      "type": "string"
     },
     "description": "Search the text of the selected events with grep: its arguments, the pattern last. With -c — a count for each run."
    }
   }
  }
 }
}
```

**Строка в системном промпте**, раздел `# Tools` (у писателя и у фильтратора одна и та же):

```
- runs(run, outcome, from, to, event, format, grep): prints the runs recorded in logs/ event by event. Every argument is optional:
    run — the numbers of the runs. Without it — every run; with nothing else given — the list of the runs: number, outcome, how many events.
    outcome — only the runs with this outcome: failed, ok, or a reason from the list of the runs.
    from — the number of the first event to print. A negative number counts from the end: -3 is the last three events.
    to — the number of the last event to print.
    event — only these kinds of events, separated by commas: prompt, model, env, harness, bridge. -KIND leaves a kind out.
    format — how to print the events: oneline — one line per event, a long text cut; medium, full — a header for each event and its text under it, medium cuts the middle of a long text; json — the lines of logs/run_N.jsonl as they are.
    grep — search the text of the selected events with grep: its arguments, the pattern last. With -c — a count for each run.
  runs(run=[6]) — run 6, one line per event; runs(run=[6], from=40, to=45, format="full") — events 40-45 with their whole text; runs(run=[6], from=-3, format="medium") — the last three events; a long text is cut in the middle.
  The same program is in bash as `runs`, with the same options: runs 6 --from 40 --to 45 --format full — for pipes and loops over runs.
```

## 2. Вызов, который сделала 9B (ход 1, первый вызов)

Модель прислала (так он записан в логе сессии — имя инструмента и аргументы):

```json
{"name": "runs", "arguments": {"run": [35], "from": 55, "to": 65, "format": "full"}}
```

Харнесс исполнил его той же программой, что и команду bash, в той же песочнице:

```
runs --call '{"run": [35], "from": 55, "to": 65, "format": "full"}'
```

То же самое командой: `runs 35 --from 55 --to 65 --format full`

Модель получила (3932 знаков):

```
[run 35: failed: step limit, 152 events; event 1 is the prompt]
==> 55 env tool <==
On the countertop 1, you see a bread 1. AVAILABLE ACTIONS: examine countertop 1
go to cabinet 1
go to cabinet 10
go to cabinet 11
go to cabinet 12
go to cabinet 13
go to cabinet 14
go to cabinet 15
go to cabinet 16
go to cabinet 17
go to cabinet 18
go to cabinet 19
go to cabinet 2
go to cabinet 20
go to cabinet 3
go to cabinet 4
go to cabinet 5
go to cabinet 6
go to cabinet 7
go to cabinet 8
go to cabinet 9
go to coffeemachine 1
go to countertop 2
go to diningtable 1
go to diningtable 2
go to drawer 1
… (ещё 147 строк — в этом файле обрезано мной; модель получила все 175)
```

## 3. Вызов с ошибкой (тот же ход, второй вызов)

Модель прислала:

```json
{"name": "runs", "arguments": {"outcome=\"failed\"\n</parameter": "", "grep": ["MUST call the take_action tool"]}}
```

Имя аргумента здесь — `outcome="failed"\n</parameter` с пустым значением: 9B вписала в свой формат вызова кусок вида
`outcome="failed"`, как в примерах промпта (`runs(outcome="failed", …)`). Это один случай из двух вызовов; сколько
таких будет — не знаю, считать по сессиям графа.

Модель получила:

```
[stderr]
runs: Unknown argument: outcome="failed"
</parameter. Arguments: run, outcome, from, to, event, format, grep
examples: runs()    runs(run=[6], from=40, to=45, format="full")    runs(run=[6], grep=["-i", "error"])
```

Правильный вызов того же:

```json
{"name": "runs", "arguments": {"outcome": "failed", "grep": ["MUST call the take_action tool"]}}
```

```
3:25 harness user | You MUST call the take_action tool — do NOT output plain text without a tool call.
3:34 harness user | You MUST call the take_action tool — do NOT output plain text without a tool call.
3:43 harness user | You MUST call the take_action tool — do NOT output plain text without a tool call.
3:52 harness user | You MUST call the take_action tool — do NOT output plain text without a tool call.
3:61 harness user | You MUST call the take_action tool — do NOT output plain text without a tool call.
3:70 harness user | You MUST call the take_action tool — do NOT output plain text without a tool call.
3:79 harness user | You MUST call the take_action tool — do NOT output plain text without a tool call.
3:88 harness user | You MUST call the take_action tool — do NOT output plain text without a tool call.
3:97 harness user | You MUST call the take_action tool — do NOT output plain text without a tool call.
3:106 harness user | You MUST call the take_action tool — do NOT output plain text without a tool call.
3:115 harness user | You MUST call the take_action tool — do NOT output plain text without a tool call.
3:124 harness user | You MUST call the take_action tool — do NOT output plain text without a tool call.
… (ещё 45 строк — в этом файле обрезано мной; модель получила все 57)
```

## 4. Подсказки — в виде вызова

```json
{"name": "runs", "arguments": {"run": [35], "from": 59, "to": 63}}
```

```
[run 35: failed: step limit, 152 events; event 1 is the prompt]
59 model assistant | The task is complete. I have successfully put a cool bread on the countertop. Th… (+296 chars)
60 bridge | send, not_shown: [{"role": "user", "content": "No executable tool calls found. P… (+28 chars)
61 harness user | You MUST call the take_action tool — do NOT output plain text without a tool cal… (+2 chars)
62 model assistant | tool call take_action: {"action": "examine countertop 1"}
63 bridge | send
[one line per event; the whole text of an event: runs(run=[35], from=59, to=59, format="full")]
```

Командой `runs 35 --from 59 --to 63` последняя строка была бы:
`[one line per event; the whole text of an event: runs 35 --from 59 --to 59 --format full]`.
