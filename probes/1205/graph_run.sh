#!/bin/bash
# GR1 (05.12, автор: «сразу запустить граф со всем что мы тут придумали»; «оба бенча, параллельно. на замер 40»; «идти
# пока идется»): граф v3 (nrhsi/tree.py) на AppWorld и ALFWorld двумя процессами на одном стенде 9B. Видеокарта взята до
# запуска (GPU_OWNER); в конце, когда оба графа встали, стенд гасится и видеокарта отдаётся (docs/gpu.md).
M=/Users/user/Projects/nrhsi; W=/Users/user/Projects/nrhsi-writer; D=/Users/user/Projects/nrhsi-probes/1204-DF-drafter-filter
L=/Users/user/Projects/llm/logs
grep -q "nrhsi:" $L/GPU_OWNER.txt 2>/dev/null || { echo "$(date +%H:%M:%S) владелец не nrhsi — не запускаю"; exit 1; }
if ! lsof -iTCP:50051 -sTCP:LISTEN > /dev/null 2>&1; then bash $M/probes/1129/stand9q7.sh || exit 1; fi
(cd $D && python3 -c "import stand; stand.check(stand.load('think9c7'), ['agent']); stand.check(stand.load('res9t7'), ['agent'])") || { echo "$(date +%H:%M:%S) стенд не тот"; exit 1; }
cd $M
python3 nrhsi/tree.py appworld --out runs/graph_1205_app >> runs/graph_1205_app.log 2>&1 &
PA=$!
python3 nrhsi/tree.py alfworld --out runs/graph_1205_alf >> runs/graph_1205_alf.log 2>&1 &
PB=$!
echo "$(date +%H:%M:%S) графы пущены: app pid $PA, alf pid $PB"
wait $PA; echo "$(date +%H:%M:%S) app кончил: rc $?"
wait $PB; echo "$(date +%H:%M:%S) alf кончил: rc $?"
p=$(pgrep -f 'qwen-gatewa[y]|worker[.]py'); [ -n "$p" ] && kill $p
for i in $(seq 12); do pgrep -f 'qwen-gatewa[y]|worker[.]py' > /dev/null || break; /bin/sleep 5; done
if pgrep -f 'qwen-gatewa[y]|worker[.]py' > /dev/null || lsof -iTCP:50051 -sTCP:LISTEN > /dev/null 2>&1; then
  echo "$(date +%H:%M:%S) стенд не погас за минуту — видеокарта НЕ отдана, GPU_OWNER оставлен"
else
  rm -f $L/GPU_OWNER.txt
  echo "$(date '+%d.%m %H:%M') nrhsi: графы GR1 встали, стенд 9B погашен; model processes left: none" > $L/GPU_FREE.txt
  echo "$(date +%H:%M:%S) видеокарта отдана"
fi
