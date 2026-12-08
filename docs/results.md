# Measurements

A snapshot of 07.12.2026 23:09: every graph the method has been run on so far, node by node. Logs are not in this branch;
the code each graph ran on is linked by commit (branch `develop`).

How to read the scores:
- a score is the number of tasks of the benchmark's train split the benchmark itself counts as solved, out of 40, one
  run per node;
- **every node is measured on its own sample of tasks** (the seed of a measurement includes the node's number), so two scores
  compare two harnesses on different tasks. The standard error of one score at 40 tasks is up to 3 tasks, of the
  difference of two scores up to 4.5: a difference of a few tasks is within the noise of the samples;
- a node without a score is a change the evaluator accepted that has not been measured: a node is measured when its
  turn to be expanded comes, the root of a cycle always;
- no node was measured on the val or test split;
- the graphs below ran with a stop the benchmarks themselves do not have: the bridge ended an episode after three
  identical replies of the model in a row ("repeated reply"). It has been removed since: the starting harness and the
  bridge now leave the end of an episode to the benchmark;
- the graphs below ran on the code before two corrections, and their numbers are not comparable with runs after them:
  the GigaChat proxy rewrote the history of tool calls for the harness being improved too (in `sw_1206_sci`, 2,921 of
  its 22,615 requests; in `gg_1206_app` and `gg_1206_alf`, none) — it is now a plain transport; and the replay of
  runs of the "reply" protocol reported differences that were not there when a hook had blocked a reply (in
  `sw_1206_sci`, 26 of the 440 runs of its nodes replayed on their own `src/`), which the evaluator of that graph saw;
- the stand profiles are named as in the linked commits; in this branch there is one profile per model
  (`stands/ornith9b.json`, `stands/gigachat4.json`).

| graph | benchmark | model of every role and of the harness | roots of the cycles | tickets | accepted changes | state |
|---|---|---|---|---|---|---|
| `graph2_app` | AppWorld | Ornith 1.5 9B (MLX, 8 bit), local | c1 10/40 → c2 10/40 | 10 | 8 | running |
| `graph2_alf` | ALFWorld | Ornith 1.5 9B (MLX, 8 bit), local | c1 25/40 | 5 | 2 | running |
| `gg_1206_app` | AppWorld | GigaChat-4 708B, cloud.ru | c1 21/40 → c2 33/40 (23/40) | 27 | 9 | stopped after 1 cycle (the limit it was started with) |
| `gg_1206_alf` | ALFWorld | GigaChat-4 708B, cloud.ru | c1 37/40 → c2 40/40 | 7 | 6 | stopped: c2 solved 40/40, no failed run was left to work on |
| `sw_1206_sci` | ScienceWorld | GigaChat-4 708B, cloud.ru | c1 18/40 → c2 18/40 → c3 19/40 | 43 | 17 | stopped by hand on 07.12.2026 22:38 |

c1 is the starting harness; cN is the merge of the leaves of cycle N−1.

## Graphs

### `graph2_app` — AppWorld, Ornith 1.5 9B (MLX, 8 bit), local

Stand profiles (agent / filtrator / evaluator): `think9c7 / res9t7 / eval9m7`. Started 2026-12-06 00:10; code: [`2de9ae1`](https://github.com/svezhest/ace/commit/2de9ae11c96e043effc7b87425e4415d6f55b263), [`9ee9ff4`](https://github.com/svezhest/ace/commit/9ee9ff458cfcf4c239565bd0e22b3cfc34527930). State: running.

| node | from | cycle | depth | ticket | score | findings of the node: accepted / not accepted / rejected / covered / error / not used |
|---|---|---|---|---|---|---|
| c1 | the starting harness | 1 | 0 | — | 10/40 | 2 / 1 / 1 / 0 / 0 / 21 |
| n02 | c1 | 1 | 1 | 2 | 12/40 | 2 / 0 / 1 / 0 / 0 / 12 |
| n03 | c1 | 1 | 1 | 3 | 13/40 | 2 / 0 / 2 / 0 / 0 / 19 |
| n04 | n02 | 1 | 2 | 4 | — | not expanded |
| n05 | n02 | 1 | 2 | 5 | — | not expanded |
| n06 | n03 | 1 | 2 | 6 | — | not expanded |
| n07 | n03 | 1 | 2 | 7 | — | not expanded |
| c2 | merge of n04, n05, n06, n07 | 2 | 0 | — | 10/40 | 2 / 0 / 0 / 0 / 1 / 22 |
| n08 | c2 | 2 | 1 | 8 | 20/40 | 0 / 0 / 0 / 0 / 0 / 15 |
| n09 | c2 | 2 | 1 | 9 | — | not expanded |

### `graph2_alf` — ALFWorld, Ornith 1.5 9B (MLX, 8 bit), local

Stand profiles (agent / filtrator / evaluator): `think9c7 / res9t7 / eval9m7`. Started 2026-12-06 00:10; code: [`2de9ae1`](https://github.com/svezhest/ace/commit/2de9ae11c96e043effc7b87425e4415d6f55b263), [`9ee9ff4`](https://github.com/svezhest/ace/commit/9ee9ff458cfcf4c239565bd0e22b3cfc34527930). State: running.

| node | from | cycle | depth | ticket | score | findings of the node: accepted / not accepted / rejected / covered / error / not used |
|---|---|---|---|---|---|---|
| c1 | the starting harness | 1 | 0 | — | 25/40 | 2 / 2 / 1 / 0 / 0 / 8 |
| n01 | c1 | 1 | 1 | 1 | 21/40 | 0 / 0 / 0 / 0 / 1 / 14 |
| n04 | c1 | 1 | 1 | 4 | — | not expanded |

### `gg_1206_app` — AppWorld, GigaChat-4 708B, cloud.ru

Stand profiles (agent / filtrator / evaluator): `giga4 / giga4r / giga4e`. Started 2026-12-06 03:26; code: [`f338b25`](https://github.com/svezhest/ace/commit/f338b2516d8574a530f41b63f415f868d1ead64d), [`7d5f8a4`](https://github.com/svezhest/ace/commit/7d5f8a4d0f043dd9d53a9c79401373b8b1e468d9), [`97cf120`](https://github.com/svezhest/ace/commit/97cf120564cc560932c0eef4d45b020759b39e62). State: stopped after 1 cycle (the limit it was started with).

| node | from | cycle | depth | ticket | score | findings of the node: accepted / not accepted / rejected / covered / error / not used |
|---|---|---|---|---|---|---|
| c1 | the starting harness | 1 | 0 | — | 21/40 | 2 / 1 / 0 / 0 / 1 / 5 |
| n01 | c1 | 1 | 1 | 1 | 30/40 | 2 / 0 / 0 / 1 / 0 / 1 |
| n03 | c1 | 1 | 1 | 3 | 28/40 | 1 / 2 / 0 / 4 / 0 / 0 |
| n04 | n01 | 1 | 2 | 4 | 35/40 | 0 / 2 / 0 / 8 / 0 / 0 |
| n05 | n01 | 1 | 2 | 5 | 32/40 (28/40) | 1 / 4 / 0 / 3 / 0 / 0 |
| n06 | n03 | 1 | 2 | 6 | 32/40 (31/40) | 1 / 6 / 0 / 6 / 0 / 0 |
| n11 | n05 | 1 | 3 | 11 | 31/40 (18/40) | 2 / 3 / 0 / 0 / 0 / 3 |
| n16 | n06 | 1 | 3 | 16 | — | not expanded |
| n26 | n11 | 1 | 4 | 26 | — | not expanded |
| n27 | n11 | 1 | 4 | 27 | — | not expanded |
| c2 | merge of n04, n16, n26, n27 | 2 | 0 | — | 33/40 (23/40) | not expanded |

When this graph ran, the runner withdrew an episode whose code handed to the benchmark was not, line by line, in a reply of the model (the harnesses of tickets 05 and later turn a reply shaped as a tool call into code). That check has since been removed: a score is the benchmark's own evaluation. Where the two differ, the score the graph saw is given in brackets; the graph chose and merged by the bracketed numbers.

The merge of cycle 1 was made three times: the first two left conflict markers in `src/harness.py` and the merged harness scored 0/40 both times; after the `edit` tool and the merge procedure were fixed, the third merge gave the c2 of the table.

### `gg_1206_alf` — ALFWorld, GigaChat-4 708B, cloud.ru

Stand profiles (agent / filtrator / evaluator): `giga4 / giga4r / giga4e`. Started 2026-12-06 03:26; code: [`f338b25`](https://github.com/svezhest/ace/commit/f338b2516d8574a530f41b63f415f868d1ead64d), [`ac209fd`](https://github.com/svezhest/ace/commit/ac209fd5287a209c2c8750f96ae2915923f7f330). State: stopped: every leaf was left without an accepted change before there were 4.

| node | from | cycle | depth | ticket | score | findings of the node: accepted / not accepted / rejected / covered / error / not used |
|---|---|---|---|---|---|---|
| c1 | the starting harness | 1 | 0 | — | 37/40 | 2 / 0 / 0 / 0 / 1 / 5 |
| n01 | c1 | 1 | 1 | 1 | 35/40 | 2 / 1 / 0 / 0 / 0 / 5 |
| n02 | c1 | 1 | 1 | 2 | 37/40 | 2 / 0 / 0 / 0 / 0 / 7 |
| n03 | n01 | 1 | 2 | 3 | — | not expanded |
| n05 | n01 | 1 | 2 | 5 | — | not expanded |
| n06 | n02 | 1 | 2 | 6 | — | not expanded |
| n07 | n02 | 1 | 2 | 7 | — | not expanded |
| c2 | merge of n03, n05, n06, n07 | 2 | 0 | — | 40/40 | 0 / 0 / 0 / 0 / 0 / 0 |

### `sw_1206_sci` — ScienceWorld, GigaChat-4 708B, cloud.ru

Stand profiles (agent / filtrator / evaluator): `giga4b / giga4br / giga4be`. Started 2026-12-06 04:26; code: [`98fe238`](https://github.com/svezhest/ace/commit/98fe238aba4714e96154d7fb771281de1c72d630), [`da6b8ea`](https://github.com/svezhest/ace/commit/da6b8eae5ded99653e422ac80e4e5d62294bced7), [`ad63771`](https://github.com/svezhest/ace/commit/ad63771daa92d7ee144e6890ac9f619d3f7c926e). State: stopped by hand on 07.12.2026 22:38.

| node | from | cycle | depth | ticket | score | findings of the node: accepted / not accepted / rejected / covered / error / not used |
|---|---|---|---|---|---|---|
| c1 | the starting harness | 1 | 0 | — | 18/40 | 2 / 0 / 0 / 0 / 1 / 9 |
| n01 | c1 | 1 | 1 | 1 | 22/40 | 2 / 0 / 0 / 0 / 0 / 9 |
| n02 | c1 | 1 | 1 | 2 | 22/40 | 2 / 0 / 0 / 1 / 0 / 8 |
| n03 | n01 | 1 | 2 | 3 | — | not expanded |
| n04 | n01 | 1 | 2 | 4 | — | not expanded |
| n05 | n02 | 1 | 2 | 5 | — | not expanded |
| n06 | n02 | 1 | 2 | 6 | — | not expanded |
| c2 | merge of n03, n04, n05, n06 | 2 | 0 | — | 18/40 | 2 / 1 / 0 / 0 / 0 / 8 |
| n07 | c2 | 2 | 1 | 7 | 21/40 | 1 / 7 / 0 / 3 / 0 / 0 |
| n09 | c2 | 2 | 1 | 9 | 17/40 | 2 / 0 / 0 / 0 / 0 / 8 |
| n17 | n07 | 2 | 2 | 17 | 24/40 | 2 / 5 / 0 / 0 / 0 / 5 |
| n18 | n09 | 2 | 2 | 18 | — | not expanded |
| n19 | n09 | 2 | 2 | 19 | — | not expanded |
| n20 | n17 | 2 | 3 | 20 | — | not expanded |
| n26 | n17 | 2 | 3 | 26 | — | not expanded |
| c3 | merge of n18, n19, n20, n26 | 3 | 0 | — | 19/40 | 2 / 2 / 0 / 1 / 0 / 3 |
| n29 | c3 | 3 | 1 | 29 | 20/40 | 2 / 8 / 0 / 2 / 0 / 0 |
| n30 | c3 | 3 | 1 | 30 | 23/40 | 0 / 1 / 0 / 0 / 9 / 0 |
| n36 | n29 | 3 | 2 | 36 | 8/40 | 0 / 1 / 0 / 0 / 0 / 7 |
| n40 | n29 | 3 | 2 | 40 | — | not expanded |

On 07.12.2026, 19:12–19:27, the cloud returned replies of another form, without tool calls. It left three traces: ticket 41 of n30 lost its last two writers; the nine filtrators of n30 ended without a tool call, so n30 became a leaf without children; the first 20 episodes of the measurement of n36 have no solved task (the other 20 have 8). The score of n36 is not a measurement of its harness.

## What was not measured

- No repeated measurement of any node, no measurement of two nodes on the same tasks, nothing on val or test.
- The model that improves the harness is always the model the harness runs on; no other pairing was tried.
