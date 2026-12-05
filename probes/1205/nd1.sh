# ND1 (05.12, ночь по слову автора «гоняй всю ночь»): узел целиком на App r7 — находки трёх драфтеров (DR2) -> группы 9B
# (probes/1205/cluster9b.py) -> фильтратор на каждую группу (одна находка — probes/1204/filtrator.py, несколько —
# filtrator_cluster.py). Ожидание — docs/lab/1205/ND1-node-whole.md. Один поток, пока идёт 21_night; второй — после неё.
# В конце ждёт конца 21_night и отдаёт видеокарту (docs/gpu.md).
M=/Users/user/Projects/nrhsi; W=/Users/user/Projects/nrhsi-probes/1204-DF-drafter-filter; H=$M/runs/nd1_1205
Q=$M/runs/q1201; L=/Users/user/Projects/llm/logs; NO=$Q/done/21_night.out
P7=$M/researcher/views/r4-6-7-12-18_final_s9_r7app_final; D2=$M/runs/dr2_1205/out
mkdir -p $H
(cd $W && python3 -c "import stand; stand.check(stand.load('think9c7'), ['agent']); stand.check(stand.load('res9t7'), ['agent'])") || { echo "$(date +%H:%M:%S) стенда нет — ND1 его не поднимает"; exit 1; }
done_log() { ls $H/logs/*$1.jsonl >/dev/null 2>&1 && grep -q '"type": "end"' $H/logs/*$1.jsonl; }
group9b() { in=$1; tag=${in}_s1; done_log $tag && return
  (cd $W && python3 $M/probes/1205/cluster9b.py --notes $H/in/$in.json --tag $tag --home $H --seed 1 --stand think9c7) > $H/$tag.out 2>&1
  echo "$(date +%H:%M:%S) $tag $(tail -n 1 $H/$tag.out | cut -c1-200)"; }
single() { tag=nd_$1 n=$2 i=$3; [ -f $H/STOP ] && { echo "$(date +%H:%M:%S) $tag: STOP"; return; }; done_log _$tag && return
  (cd $W && python3 $M/probes/1204/filtrator.py --view $P7 --finding $D2/d2_p7_$n.findings.json --index $i --tag $tag --home $H --seed 1 --stand res9t7) > $H/$tag.out 2>&1
  echo "$(date +%H:%M:%S) $tag (одна находка $n#$i) $(tail -n 1 $H/$tag.out | cut -c1-200)"; }
cluster() { tag=nd_$1; [ -f $H/STOP ] && { echo "$(date +%H:%M:%S) $tag: STOP"; return; }; done_log _$tag && return
  (cd $W && python3 $M/probes/1204/filtrator_cluster.py --view $P7 --cluster $H/clusters/$1.json --tag $tag --home $H --seed 1 --stand res9t7) > $H/$tag.out 2>&1
  echo "$(date +%H:%M:%S) $tag (группа) $(tail -n 1 $H/$tag.out | cut -c1-200)"; }
pop() { while ! mkdir $H/.lock 2>/dev/null; do /bin/sleep 1; done; l=$(head -n 1 $H/.jobs); [ -n "$l" ] && sed -i '' 1d $H/.jobs; rmdir $H/.lock; echo "$l"; }
worker() { while :; do l=$(pop); [ -z "$l" ] && break; eval "$l"; done; }
node() { in=$1; shift
  echo "$(date +%H:%M:%S) ND1 $in: прогоны $*; находок $(python3 $M/probes/1205/nd1_prep.py notes $in $*)"
  group9b $in
  [ -f $H/out/${in}_s1.groups.json ] || { echo "$(date +%H:%M:%S) $in: групп нет — узел пропущен"; return; }
  python3 $M/probes/1205/nd1_prep.py jobs $in ${in}_s1 > $H/.jobs; echo "$(date +%H:%M:%S) $in: заданий фильтратора $(wc -l < $H/.jobs | tr -d ' ')"
  worker & ( until grep -q "night done" $NO 2>/dev/null || [ ! -s $H/.jobs ]; do /bin/sleep 30; done; worker ) & wait; }
node n1 4 6 18
node n2 6 7 12
echo "$(date +%H:%M:%S) ND1 done"
until grep -q "end 21_night.sh" $Q/queue.log; do /bin/sleep 30; done
[ "$(ls $Q/run | grep -v 23_nd1.sh | wc -l | tr -d ' ')" != "0" ] && { echo "$(date +%H:%M:%S) в очереди идёт другое задание — стенд не гашу"; exit 0; }
grep -q "nrhsi:" $L/GPU_OWNER.txt 2>/dev/null || { echo "$(date +%H:%M:%S) владелец не nrhsi — не трогаю"; exit 0; }
p=$(pgrep -f 'qwen-gateway|python3? worker.py'); [ -n "$p" ] && kill $p
for i in $(seq 12); do pgrep -f 'qwen-gateway|python3? worker.py' > /dev/null || break; /bin/sleep 5; done
if pgrep -f 'qwen-gateway|python3? worker.py' > /dev/null || lsof -iTCP:50051 -sTCP:LISTEN > /dev/null 2>&1; then
  echo "$(date +%H:%M:%S) стенд не погас за минуту — видеокарта НЕ отдана, GPU_OWNER оставлен"
else
  rm -f $L/GPU_OWNER.txt
  echo "$(date '+%d.%m %H:%M') nrhsi: ночные пробы DF1, DD1, DR2, FC1, CL1, ND1 закончены, стенд 9B погашен; model processes left: none" > $L/GPU_FREE.txt
  echo "$(date +%H:%M:%S) видеокарта отдана"
fi
