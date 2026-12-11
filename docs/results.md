# Measurements

> **TEST TASKS HAVE BEEN MEASURED ONCE, FOR THREE GRAPHS.** The last root of each graph on the code of this branch
> was run against its starting harness on the same test tasks, one run a side. Every other number below is counted
> on train tasks and is not a result of the method on a benchmark.

## On test tasks

Measured on 11.12.2026: the starting harness (the first root) and the last root of a graph play the same test tasks,
`run.py --split test --allow-test --seed 1211`, the model of the harness answering at temperature 0. A task is
counted when the benchmark counts it as solved.

| graph | benchmark, test tasks | model of the harness | starting harness | last root | solved by the starting harness only / by the root only | two-sided sign test |
|---|---|---|---|---|---|---|
| `gg3_app` | AppWorld `test_normal`, all 168 | GigaChat-4 708B, cloud.ru | 107 | 130 | 17 / 40 | p = 0.003 |
| `graph3_app` | AppWorld `test_normal`, 167 of 168 | Ornith 1.5 9B (MLX, 8 bit), local | 31 | 10 | 30 / 9 | p = 0.001 |
| `graph3_alf` | ALFWorld test, 200 of 500 | Ornith 1.5 9B (MLX, 8 bit), local | 121 | 115 | 37 / 31 | p = 0.54 |

What these numbers do not cover:

- **One run a side.** How much a second run of the same harness differs is not measured; GigaChat does not repeat
  a reply at temperature 0.
- **Only the last root of a graph.** The roots between the first and the last were not run on test tasks.
- **Part of the test tasks.** 300 of the 500 ALFWorld test tasks and all of AppWorld's `test_challenge` were not run.
  One `graph3_app` task is left out of the count: a model call of the starting harness ran over 600 seconds on
  the loaded stand.
- **The graphs on earlier code**, in the second table below, were not run on test tasks at all.

## On train tasks

On the code of this branch, where a graph starts from the benchmark's own agent:

| graph | benchmark | model of the harness and of every role | roots, solved of 40 train tasks |
|---|---|---|---|
| `gg3_app` | AppWorld | GigaChat-4 708B, cloud.ru | 27 → 34 → 0 → 11 → 36 → 28 |
| `graph3_app` | AppWorld | Ornith 1.5 9B (MLX, 8 bit), local | 10 → 4 |
| `graph3_alf` | ALFWorld | Ornith 1.5 9B (MLX, 8 bit), local | 25 → 18 |

On earlier code, where the starting harness was not yet the benchmark's own agent:

| graph | benchmark | model of the harness and of every role | roots, solved of 40 train tasks | test |
|---|---|---|---|---|
| `gg_1206_app` | AppWorld | GigaChat-4 708B, cloud.ru | 21 → 33 | **not measured** |
| `gg_1206_alf` | ALFWorld | GigaChat-4 708B, cloud.ru | 37 → 40 | **not measured** |
| `sw_1206_sci` | ScienceWorld | GigaChat-4 708B, cloud.ru | 18 → 18 → 19 | **not measured** |
| `graph2_app` | AppWorld | Ornith 1.5 9B (MLX, 8 bit), local | 10 → 10 | **not measured** |
| `graph2_alf` | ALFWorld | Ornith 1.5 9B (MLX, 8 bit), local | 25 | **not measured** |
