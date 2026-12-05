# CL1 (05.12, автор: «натравить 9б на кластеризацию»): один вызов 9B — список находок -> группы. Один поток.
M=/Users/user/Projects/nrhsi; H=$M/runs/cl1_1205; W=/Users/user/Projects/nrhsi-probes/1204-DF-drafter-filter
(cd $W && python3 -c "import stand; stand.check(stand.load('think9c7'), ['agent'])") || { echo "$(date +%H:%M:%S) стенда нет — CL1 его не поднимает"; exit 1; }
one() { in=$1 s=$2; tag=${in}_s$s
  [ -f $H/STOP ] && { echo "$(date +%H:%M:%S) $tag: STOP"; return; }
  [ -f $H/logs/$tag.jsonl ] && grep -q '"type": "end"' $H/logs/$tag.jsonl && return
  (cd $W && python3 $M/probes/1205/cluster9b.py --notes $H/in/$in.json --tag $tag --home $H --seed $s --stand think9c7) > $H/$tag.out 2>&1
  echo "$(date +%H:%M:%S) $tag $(tail -n 1 $H/$tag.out | cut -c1-260)"; }
for t in 01 02 03 04 05 06 07 08 09 10 11 12; do one t$t 1; done
for t in 01 02 03 04 05 06; do one a$t 1; done
one all 1; one all 2; one aall 1
echo "$(date +%H:%M:%S) CL1 done"
