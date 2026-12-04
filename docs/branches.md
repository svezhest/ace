# Папки и ветки (с 03.12)

| папка | ветка | что |
|---|---|---|
| `~/Projects/nrhsi` | `develop` | документы, пробы (`probes/`), все прогоны (`runs/`), замер на бенче |
| `~/Projects/nrhsi-writer` | `writer` | писатель и оценщик |
| `~/Projects/nrhsi-reviewer` | `reviewer` | ревьювер: драфтер, фильтр |

Других рабочих копий нет. Ветки прошлых проб — `probe/<дата>-<код пробы>-<имя>`: код и дата — файл в `docs/lab/<дата>/<код>-…`.
Живые рабочие копии проб (04.12): `~/Projects/nrhsi-probes/1203-RN-runs-edit` — `probe/1203-RN-runs-edit` (от `writer`: `runs` с событиями, `edit` по пробелам; [RN1](lab/1203/RN1-runs-edit.md)); `~/Projects/nrhsi-probes/1204-DF-drafter-filter` — `probe/1204-DF-drafter-filter` (от `reviewer`: та же `runs`; [DF1](lab/1204/DF1-drafter-filtrator.md)).
Аудит, что из них влито, — [lab/1203/branch-audit-agent.md](lab/1203/branch-audit-agent.md).

## Старые имена (в записях до 03.12)

| было | стало |
|---|---|
| `nrhsi-wc`, `feature/writer-think-history` | `nrhsi-writer`, `writer` |
| `nrhsi-wt/per-run`, `feature/researcher-no-anchor` | `nrhsi-reviewer`, `reviewer` |
| `base-o4` (`nrhsi-base`) | `probe/1116-O4-base` |
| `feature/asm-1112` (`nrhsi-wt/asm`) | `probe/1112-AB-asm` |
| `feature/bash-60`, `feature/bash-unnamed` | `probe/1112-BL-bash-60`, `probe/1112-BL-bash-unnamed` |
| `feature/check-keep-passed` (`nrhsi-wt/check-keep`) | `probe/1112-CK-check-keep-passed` |
| `feature/core-compiled` (`nrhsi-wt/core-pyc`) | `probe/1112-RC-core-compiled` |
| `feature/failed-line-any` (`nrhsi-wt/fl-any`) | `probe/1112-FA-failed-line-any` |
| `feature/failed-line-parts` | `probe/1111-FL-failed-line-parts` |
| `feature/lab-split` (`nrhsi-wt/labs`) | `probe/1110-lab-split` |
| `feature/no-printed-limits` (`nrhsi-nl`) | `probe/1115-EV21-no-printed-limits` |
| `feature/passed-fact` (`nrhsi-wt/pf`) | `probe/1112-PF-passed-fact` |
| `feature/rerun-go-on` (`nrhsi-wb`) | `probe/1114-EV18-go-on` |
| `feature/rerun-log-line` | `probe/1111-RL-rerun-log-line` |
| `feature/researcher-per-run` | `probe/1124-RV2-per-run` |
| `feature/researcher-per-run-src` | `probe/1124-RV3-src` |
| `feature/researcher-per-run-contrast` | `probe/1124-RV4-contrast` |
| `feature/researcher-per-run-contrast-nosrc` (`nrhsi-wt/contrast-nosrc`) | `probe/1124-RV4b-contrast-nosrc` |
| `feature/researcher-per-run-nobounce` | `probe/1124-RV5-nobounce` |
| `feature/sandbox-py311` | `probe/1111-sandbox-py311` |
| `feature/thin-writer` (`nrhsi-wt/thin`) | `probe/1104-THIN-thin-writer` |
| `feature/verifier-r2` | `probe/1030-R2-verifier` |
| `feature/writer-check` | `probe/1115-EV21-writer-check` |
| `feature/writer-check-noex` (`nrhsi-wx`) | `probe/1115-EV23-check-noex` |
| `feature/writer-check-v2` | `probe/1117-EV27-writer-check-v2` |
| `feature/writer-evaluator` (`nrhsi-we`) | `probe/1113-EV15-writer-evaluator` |
| `feature/writer-evaluator-nolimit` (`nrhsi-wn`) | `probe/1114-EV16-no-printed-limit` |
| `feature/writer-prompt-rules` (`nrhsi-wp`) | `probe/1114-EV17-writer-prompt-rules` |

Данные из убранных рабочих копий: логи A/B ревьювера 31.10 (`nrhsi-wt/run-b2`, `run-base`) — `runs/archive_1031/`;
прогоны THIN 4–6.11 (`nrhsi-wt/thin-runs`) и `editor/work` ветки thin — `runs/archive_1104_thin/`. Скрипты в `probes/` переведены на новые
пути все (03.12 16:50; `q04_l1.sh` и `wt.sh` для `writer` передают `--full-view`). Ветка пробы, которой нет в трёх папках,
— рабочая копия `~/Projects/nrhsi-probes/<имя без probe/>`, создаётся руками (`git worktree add`), скрипт без неё
останавливается с этой командой (`probes/1112/wt.sh`, `contrast.py`). Задания в `runs/*/*.sh` — запись запусков, пути в
них старые (14 строк в `runs/q1201/done`).
