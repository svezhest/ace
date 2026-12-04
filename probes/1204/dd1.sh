# DD1 (04.12, автор: «набрать много сэмплов мультидрафтера и глазами посмотреть сколько одинаково»): драфтер DF1
# (probes/1204/drafter_multi.py, без изменений) на всех проваленных прогонах двух видов-узлов: App r1 (15) и ALF n4 (10).
# Один поток рядом с DF1 (у неё два). Ожидание — docs/lab/1204/DD1-dedup-samples.md.
M=/Users/user/Projects/nrhsi; H=$M/runs/dd1_1204; W=/Users/user/Projects/nrhsi-probes/1204-DF-drafter-filter; F=$M/runs/full_1112
mkdir -p $H
(cd $W && python3 -c "import stand; stand.check(stand.load('think9c7'), ['agent'])") || { echo "$(date +%H:%M:%S) стенда нет — DD1 его не поднимает"; exit 1; }
for vk in "app_r1 ar1" "alf_n4 an4"; do set -- $vk; v=$1; k=$2
  for n in $(python3 -c "
import json,sys
print(' '.join(str(r['run']) for r in map(json.loads, open(sys.argv[1])) if not r['ok']))" $F/$v/logs/results.jsonl); do
    tag=d_${k}_${n}
    [ -f $H/STOP ] && { echo "$(date +%H:%M:%S) $tag: STOP"; continue; }
    [ -f $H/logs/$tag.jsonl ] && grep -q '"type": "end"' $H/logs/$tag.jsonl && continue
    (cd $W && python3 $M/probes/1204/drafter_multi.py --view $F/$v --run $n --tag $tag --home $H --seed 1 --stand think9c7) > $H/$tag.out 2>&1
    echo "$(date +%H:%M:%S) $tag $(tail -n 1 $H/$tag.out | cut -c1-220)"
  done
done
echo "$(date +%H:%M:%S) DD1 done"
