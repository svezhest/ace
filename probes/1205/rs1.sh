# RS1 + TG1 (05.12 днём): RS1 — фильтратор на тех же входах ALF r3, где отклонена решающая поломка, seed 2 и 3;
# TG1 — группировка 9B готовых тикетов (ND1, ND2), seed 1 и 2. Два потока. Поднимает стенд 9B (видеокарта взята до постановки), в конце отдаёт.
M=/Users/user/Projects/nrhsi; W=/Users/user/Projects/nrhsi-probes/1204-DF-drafter-filter; H=$M/runs/rs1_1205; T=$M/runs/tg1_1205
Q=$M/runs/q1201; L=/Users/user/Projects/llm/logs; F=$M/runs/df1_1204/out/d_a3_
P7=$M/researcher/views/r1-4-11-24-40_final_s7_r3alf_final
mkdir -p $H $T
grep -q "nrhsi:" $L/GPU_OWNER.txt 2>/dev/null || { echo "$(date +%H:%M:%S) владелец не nrhsi — не запускаю"; exit 1; }
if ! lsof -iTCP:50051 -sTCP:LISTEN > /dev/null 2>&1; then bash $M/probes/1129/stand9q7.sh || exit 1; fi
(cd $W && python3 -c "import stand; stand.check(stand.load('think9c7'), ['agent']); stand.check(stand.load('res9t7'), ['agent'])") || { echo "$(date +%H:%M:%S) стенд не тот"; exit 1; }
single() { tag=rs_$1 n=$2 i=$3 s=$4
  (cd $W && python3 $M/probes/1204/filtrator.py --view $P7 --finding ${F}$n.findings.json --index $i --tag $tag --home $H --seed $s --stand res9t7) > $H/${tag}_s$s.out 2>&1
  echo "$(date +%H:%M:%S) $tag seed $s (находка $n#$i) $(tail -n 1 $H/${tag}_s$s.out | cut -c1-200)"; }
cluster() { tag=rs_$1 s=$2
  (cd $W && python3 $M/probes/1204/filtrator_cluster.py --view $P7 --cluster $M/runs/nd2_1205/clusters/$1.json --tag $tag --home $H --seed $s --stand res9t7) > $H/${tag}_s$s.out 2>&1
  echo "$(date +%H:%M:%S) $tag seed $s (группа) $(tail -n 1 $H/${tag}_s$s.out | cut -c1-200)"; }
tg() { tag=$1_s$2
  (cd $W && python3 $M/probes/1205/cluster9b.py --notes $T/in/$1.json --tag $tag --home $T --seed $2 --stand think9c7) > $T/$tag.out 2>&1
  echo "$(date +%H:%M:%S) tg $tag $(tail -n 1 $T/$tag.out | cut -c1-200)"; }
pop() { while ! mkdir $H/.lock 2>/dev/null; do /bin/sleep 1; done; l=$(head -n 1 $H/.jobs); [ -n "$l" ] && sed -i '' 1d $H/.jobs; rmdir $H/.lock; echo "$l"; }
worker() { while :; do [ -f $H/STOP ] && break; l=$(pop); [ -z "$l" ] && break; eval "$l"; done; }
cat > $H/.jobs <<J
tg app 1
tg alf 1
single a1_g6 4 3 2
single a2_g4 11 1 2
single a2_g8 24 1 2
single a2_g9 24 2 2
cluster a1_g1 2
tg app 2
tg alf 2
single a1_g6 4 3 3
single a2_g4 11 1 3
single a2_g8 24 1 3
single a2_g9 24 2 3
cluster a1_g1 3
J
worker & worker & wait
echo "$(date +%H:%M:%S) RS1 done"
[ "$(ls $Q/run | grep -v 25_rs1.sh | wc -l | tr -d ' ')" != "0" ] && { echo "$(date +%H:%M:%S) в очереди идёт другое задание — стенд не гашу"; exit 0; }
p=$(pgrep -f 'qwen-gateway|worker\.py'); [ -n "$p" ] && kill $p
for i in $(seq 12); do pgrep -f 'qwen-gateway|worker\.py' > /dev/null || break; /bin/sleep 5; done
if pgrep -f 'qwen-gateway|worker\.py' > /dev/null || lsof -iTCP:50051 -sTCP:LISTEN > /dev/null 2>&1; then
  echo "$(date +%H:%M:%S) стенд не погас за минуту — видеокарта НЕ отдана, GPU_OWNER оставлен"
else
  rm -f $L/GPU_OWNER.txt
  echo "$(date '+%d.%m %H:%M') nrhsi: пробы RS1, TG1 закончены, стенд 9B погашен; model processes left: none" > $L/GPU_FREE.txt
  echo "$(date +%H:%M:%S) видеокарта отдана"
fi
