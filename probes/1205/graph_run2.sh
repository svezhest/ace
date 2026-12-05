#!/bin/bash
# GR2 (автор 05.12 23:06: «останови текущий граф. исправь все красиво. сделай ревью. и запусти граф заново»): граф v3 с
# нового корня на журнале новой формы (номер события n, промпт — одно событие 1), оба бенча двумя процессами на одном
# стенде 9B. Все роли — из этого репозитория (develop). Видеокарта берётся до запуска (GPU_OWNER, docs/gpu.md); когда оба
# графа встали, стенд гасится и видеокарта отдаётся (KEEP_STAND=1 — стенд остаётся, видеокарта за nrhsi).
# bash graph_run2.sh [аргументы tree.py, например --cycles 0 — только замер корня]
M=/Users/user/Projects/nrhsi; L=/Users/user/Projects/llm/logs
grep -q "nrhsi:" $L/GPU_OWNER.txt 2>/dev/null || { echo "$(date +%H:%M:%S) владелец не nrhsi — не запускаю"; exit 1; }
if ! lsof -iTCP:50051 -sTCP:LISTEN > /dev/null 2>&1; then bash $M/probes/1129/stand9q7.sh || exit 1; fi
cd $M
python3 -c "import stand; stand.check(stand.load('think9c7'), ['agent']); stand.check(stand.load('res9t7'), ['agent'])" || { echo "$(date +%H:%M:%S) стенд не тот"; exit 1; }
python3 nrhsi/tree.py appworld --out runs/graph2_app "$@" >> runs/graph2_app.log 2>&1 &
PA=$!
python3 nrhsi/tree.py alfworld --out runs/graph2_alf "$@" >> runs/graph2_alf.log 2>&1 &
PB=$!
echo "$(date +%H:%M:%S) графы пущены: app pid $PA, alf pid $PB"
wait $PA; echo "$(date +%H:%M:%S) app кончил: rc $?"
wait $PB; echo "$(date +%H:%M:%S) alf кончил: rc $?"
[ -n "$KEEP_STAND" ] && { echo "$(date +%H:%M:%S) стенд оставлен (KEEP_STAND)"; exit 0; }
p=$(pgrep -f 'qwen-gatewa[y]|worker[.]py'); [ -n "$p" ] && kill $p
for i in $(seq 12); do pgrep -f 'qwen-gatewa[y]|worker[.]py' > /dev/null || break; /bin/sleep 5; done
if pgrep -f 'qwen-gatewa[y]|worker[.]py' > /dev/null || lsof -iTCP:50051 -sTCP:LISTEN > /dev/null 2>&1; then
  echo "$(date +%H:%M:%S) стенд не погас за минуту — видеокарта НЕ отдана, GPU_OWNER оставлен"
else
  rm -f $L/GPU_OWNER.txt
  echo "$(date '+%d.%m %H:%M') nrhsi: графы GR2 встали, стенд 9B погашен; model processes left: none" > $L/GPU_FREE.txt
  echo "$(date +%H:%M:%S) видеокарта отдана"
fi
