# Ночь 05.12 (автор: «гоняй всю ночь»): DR2 — драфтер с ответом на повтор (probes/1204/drafter_multi2.py), FC1 — фильтратор
# на кластере находок (probes/1204/filtrator_cluster.py). Ожидания — docs/lab/1205/DR2-…md, FC1-…md.
# Ждёт конца DF1 (её два потока), идёт в 2 потока рядом с DD1; по концу ждёт DD1 и отдаёт видеокарту (docs/gpu.md).
M=/Users/user/Projects/nrhsi; W=/Users/user/Projects/nrhsi-probes/1204-DF-drafter-filter; VW=$M/researcher/views
Q=$M/runs/q1201; L=/Users/user/Projects/llm/logs; H2=$M/runs/dr2_1205; HF=$M/runs/fc1_1205
P7=$VW/r4-6-7-12-18_final_s9_r7app_final; AR1=$M/runs/full_1112/app_r1
mkdir -p $H2 $HF
until grep -q "end 18_df1.sh" $Q/queue.log; do /bin/sleep 60; done
if pgrep -f 'python3? worker.py' > /dev/null; then echo "$(date +%H:%M:%S) стенд на месте"; else
  grep -q "nrhsi:" $L/GPU_OWNER.txt 2>/dev/null || { echo "$(date +%H:%M:%S) стенда нет и владелец не nrhsi — не запускаю"; exit 1; }
  bash $M/probes/1129/stand9q7.sh || exit 1; fi
(cd $W && python3 -c "import stand; stand.check(stand.load('think9c7'), ['agent']); stand.check(stand.load('res9t7'), ['agent'])") || { echo "$(date +%H:%M:%S) стенд не тот"; exit 1; }
drafter2() { v=$1 k=$2 n=$3; tag=d2_${k}_${n}
  [ -f $H2/STOP ] && { echo "$(date +%H:%M:%S) $tag: STOP"; return; }
  [ -f $H2/logs/$tag.jsonl ] && grep -q '"type": "end"' $H2/logs/$tag.jsonl && return
  (cd $W && python3 $M/probes/1204/drafter_multi2.py --view $v --run $n --tag $tag --home $H2 --seed 1 --stand think9c7) > $H2/$tag.out 2>&1
  echo "$(date +%H:%M:%S) $tag $(tail -n 1 $H2/$tag.out | cut -c1-260)"; }
fcl() { c=$1 s=$2; tag=fc_${c}_s${s}
  [ -f $HF/STOP ] && { echo "$(date +%H:%M:%S) $tag: STOP"; return; }
  ls $HF/logs/*_$tag.jsonl >/dev/null 2>&1 && grep -q '"type": "end"' $HF/logs/*_$tag.jsonl && return
  (cd $W && python3 $M/probes/1204/filtrator_cluster.py --view $P7 --cluster $M/probes/1205/clusters/$c.json --tag $tag --home $HF --seed $s --stand res9t7) > $HF/$tag.out 2>&1
  echo "$(date +%H:%M:%S) $tag $(tail -n 1 $HF/$tag.out | cut -c1-260)"; }
lanes() { cat > $H2/.jobs.$$; ( awk 'NR%2==1' $H2/.jobs.$$ | while read -r l; do eval "$l"; done ) & ( awk 'NR%2==0' $H2/.jobs.$$ | while read -r l; do eval "$l"; done ) & wait; rm -f $H2/.jobs.$$; }
echo "$(date +%H:%M:%S) DR2: App r7"; for n in 4 6 7 12 18; do echo "drafter2 $P7 p7 $n"; done | lanes
echo "$(date +%H:%M:%S) FC1: кластеры App r7"; for s in 1 2 3; do for c in a a2 b c m m2; do echo "fcl $c $s"; done; done | lanes
echo "$(date +%H:%M:%S) DR2: App r1"; for n in 1 2 4 5 6 7 9 10 11 12 13 14 16 17 18; do echo "drafter2 $AR1 ar1 $n"; done | lanes
echo "$(date +%H:%M:%S) night done"
# отдать видеокарту, когда кончится и DD1
until grep -q "end 19_dd1.sh" $Q/queue.log; do /bin/sleep 60; done
[ "$(ls $Q/run | grep -v 21_night.sh | wc -l | tr -d ' ')" != "0" ] && { echo "$(date +%H:%M:%S) в очереди идёт другое задание — стенд не гашу"; exit 0; }
grep -q "nrhsi:" $L/GPU_OWNER.txt 2>/dev/null || { echo "$(date +%H:%M:%S) владелец не nrhsi — не трогаю"; exit 0; }
p=$(pgrep -f 'qwen-gateway|python3? worker.py'); [ -n "$p" ] && kill $p
for i in $(seq 12); do pgrep -f 'qwen-gateway|python3? worker.py' > /dev/null || break; /bin/sleep 5; done
if pgrep -f 'qwen-gateway|python3? worker.py' > /dev/null || lsof -iTCP:50051 -sTCP:LISTEN > /dev/null 2>&1; then
  echo "$(date +%H:%M:%S) стенд не погас за минуту — видеокарта НЕ отдана, GPU_OWNER оставлен"
else
  rm -f $L/GPU_OWNER.txt
  echo "$(date '+%d.%m %H:%M') nrhsi: ночные пробы DF1, DD1, DR2, FC1 закончены, стенд 9B погашен; model processes left: none" > $L/GPU_FREE.txt
  echo "$(date +%H:%M:%S) видеокарта отдана"
fi
