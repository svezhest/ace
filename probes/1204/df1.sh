# DF1 (04.12, автор): новый драфтер (один проваленный прогон, несколько находок, без инструментов) + фильтратор (одна
# находка -> тикет или отказ). Ожидание — docs/lab/1204/DF1-drafter-filtrator.md. Код — ветка probe/1204-DF-drafter-filter.
# Порядок: App r7 целиком (драфтеры, потом фильтраторы), затем драфтеры остальных трёх видов с ключом, затем фильтраторы ALF r3.
# 2 потока. Файл $H/STOP — новая сессия не стартует.
M=/Users/user/Projects/nrhsi; H=$M/runs/df1_1204; W=/Users/user/Projects/nrhsi-probes/1204-DF-drafter-filter; VW=$M/researcher/views
P7=r4-6-7-12-18_final_s9_r7app_final; P5=r1-4-9-13-19_final_s7_r5app_final; A3=r1-4-11-24-40_final_s7_r3alf_final; AC=r4-6-10-23-36_final_s9_r5alf_chk
mkdir -p $H
(cd $W && python3 -c "import stand; stand.check(stand.load('think9c7'), ['agent']); stand.check(stand.load('res9t7'), ['agent'])") || { bash $M/probes/1129/stand9q7.sh || exit 1; }
failed() { python3 -c "
import json,sys
print(' '.join(str(r['run']) for r in map(json.loads, open(sys.argv[1])) if not r['ok']))" $VW/$1/logs/results.jsonl; }
drafter() { v=$1 k=$2 n=$3; tag=d_${k}_${n}
  [ -f $H/STOP ] && { echo "$(date +%H:%M:%S) $tag: STOP"; return; }
  [ -f $H/logs/$tag.jsonl ] && grep -q '"type": "end"' $H/logs/$tag.jsonl && return
  (cd $W && python3 $M/probes/1204/drafter_multi.py --view $VW/$v --run $n --tag $tag --home $H --seed 1 --stand think9c7) > $H/$tag.out 2>&1
  echo "$(date +%H:%M:%S) $tag $(tail -n 1 $H/$tag.out | cut -c1-220)"; }
filtrator() { v=$1 k=$2 n=$3 i=$4; tag=f_${k}_${n}_${i}
  [ -f $H/STOP ] && { echo "$(date +%H:%M:%S) $tag: STOP"; return; }
  ls $H/logs/*_$tag.jsonl >/dev/null 2>&1 && grep -q '"type": "end"' $H/logs/*_$tag.jsonl && return
  (cd $W && python3 $M/probes/1204/filtrator.py --view $VW/$v --finding $H/out/d_${k}_${n}.findings.json --index $i --tag $tag --home $H --seed 1 --stand res9t7) > $H/$tag.out 2>&1
  echo "$(date +%H:%M:%S) $tag $(tail -n 1 $H/$tag.out | cut -c1-220)"; }
lanes() { # задания — строки stdin; два потока: чётные и нечётные строки
  cat > $H/.jobs.$$; ( awk 'NR%2==1' $H/.jobs.$$ | while read -r l; do eval "$l"; done ) & ( awk 'NR%2==0' $H/.jobs.$$ | while read -r l; do eval "$l"; done ) & wait; rm -f $H/.jobs.$$; }
drafters() { v=$1 k=$2; for n in $(failed $v); do echo "drafter $v $k $n"; done; }
filtrators() { v=$1 k=$2   # находки трёх драфтеров: три случайных проваленных прогона вида (seed 1), без повторов
  python3 -c "
import json,random,sys,os
v,k,H,VW=sys.argv[1:5]
failed=sorted(r['run'] for r in map(json.loads, open(f'{VW}/{v}/logs/results.jsonl')) if not r['ok'])
for n in sorted(random.Random(1).sample(failed, 3)):
    p=f'{H}/out/d_{k}_{n}.findings.json'
    fs=json.load(open(p))['findings'] if os.path.exists(p) else []
    for i in range(1, len(fs)+1): print(f'filtrator {v} {k} {n} {i}')" $v $k $H $VW; }
echo "$(date +%H:%M:%S) DF1: драфтеры App r7"; drafters $P7 p7 | lanes
echo "$(date +%H:%M:%S) DF1: фильтраторы App r7"; filtrators $P7 p7 | lanes
echo "$(date +%H:%M:%S) DF1: драфтеры остальных видов"; { drafters $A3 a3; drafters $P5 p5; drafters $AC ac; } | lanes
echo "$(date +%H:%M:%S) DF1: фильтраторы ALF r3"; filtrators $A3 a3 | lanes
echo "$(date +%H:%M:%S) DF1 done"
