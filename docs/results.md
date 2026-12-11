# Measurements

> **NO MEASUREMENT ON A TEST SET HAS BEEN MADE.** Every number below is counted on train tasks. Until the test
> measurements are made, none of these numbers is a result of the method on a benchmark.

The roots of the cycles of every graph run so far, as of 11.12.2026: the first root is the starting harness, each next
one is the merge of the cycle before it. A number is how many of 40 train tasks the benchmark counted as solved;
every root was measured once, on a sample of its own.

On the code of this branch, where a graph starts from the benchmark's own agent:

| graph | benchmark | model of the harness and of every role | roots, solved of 40 train tasks | test |
|---|---|---|---|---|
| `gg3_app` | AppWorld | GigaChat-4 708B, cloud.ru | 27 → 34 → 0 → 11 → 36 → 28 | **not measured** |
| `graph3_app` | AppWorld | Ornith 1.5 9B (MLX, 8 bit), local | 10 → 4 | **not measured** |
| `graph3_alf` | ALFWorld | Ornith 1.5 9B (MLX, 8 bit), local | 25 → 18 | **not measured** |

On earlier code, where the starting harness was not yet the benchmark's own agent:

| graph | benchmark | model of the harness and of every role | roots, solved of 40 train tasks | test |
|---|---|---|---|---|
| `gg_1206_app` | AppWorld | GigaChat-4 708B, cloud.ru | 21 → 33 | **not measured** |
| `gg_1206_alf` | ALFWorld | GigaChat-4 708B, cloud.ru | 37 → 40 | **not measured** |
| `sw_1206_sci` | ScienceWorld | GigaChat-4 708B, cloud.ru | 18 → 18 → 19 | **not measured** |
| `graph2_app` | AppWorld | Ornith 1.5 9B (MLX, 8 bit), local | 10 → 10 | **not measured** |
| `graph2_alf` | ALFWorld | Ornith 1.5 9B (MLX, 8 bit), local | 25 | **not measured** |
