# RN1 (03.12, автор): постановка GW1 на ветке probe/1203-RN-runs-edit — программа runs по наброску автора и edit с
# сопоставлением по пробелам (probes/1203/rn_chain_writer.py). Ожидание — docs/lab/1203/RN1-runs-edit.md.
# Дальше — как GW1: цепочка писателей с git в рабочей копии. Вся цепочка: писатель 1
# тоже новый, с git. 10 входов L1 (EV33), seed 1, вид = полный вид оценщика (full_1112). Писатель k+1 стартует, если
# писатель k кончил без Ok оценщика; до 3 писателей. Ожидание — docs/lab/1203/GW1-writer-git-chain.md.
M=/Users/user/Projects/nrhsi; H=$M/runs/rn1_1203; T=$M/runs/typed_1111; F=$M/runs/full_1112; W=/Users/user/Projects/nrhsi-probes/1203-RN-runs-edit
mkdir -p $H
# очередь q1201 пускает два задания сразу: ждём конца GW1 по строке в её журнале, иначе на стенде было бы шесть потоков
until grep -q "end 15_gw1.sh" $M/runs/q1201/queue.log; do sleep 60; done
echo "$(date +%H:%M:%S) GW1 кончилась, RN1 стартует"
(cd $W && python3 -c "import stand,sys; stand.check(stand.load('think9c7'), ['agent','executor'])") || { bash $M/probes/1129/stand9q7.sh || exit 1; }
ok_last() { python3 -c "
import json,sys
rv=[r for r in map(json.loads,open(sys.argv[1])) if r.get('type')=='review']
sys.exit(0 if rv and all(p.get('verdict') in ('Ok','skip') for p in rv[-1]['parts']) else 1)" "$1"; }
has_review() { grep -q '"type": "review"' "$1"; }
one() {
  k=$1
  case $k in 00) b=alf; v=alf_n4; i=00_v_rr;; 01) b=app; v=app_r1; i=01_v_rr;; 03) b=app; v=app_r1; i=03_v_rr;;
    04) b=app; v=app_r4; i=04_v_rr;; 05) b=app; v=app_r4; i=05_v_rr;; 06) b=alf; v=alf_r1; i=06_v_rr;;
    07) b=alf; v=alf_r4chk; i=07_v_rr;; 09) b=app; v=app_n2; i=09_v_rr;; t4) b=app; v=app_r1; i=t4;; 14) b=app; v=app_n2; i=14_real;; esac
  pdiff=; plog=
  for n in 1 2 3; do
    [ -f $H/STOP ] && { echo "$(date +%H:%M:%S) $k: STOP — новый писатель не стартует"; return; }
    tag=${k}_rn${n}_s1
    if ! { [ -f "$H/logs/$tag.jsonl" ] && grep -q '"type": "end"' "$H/logs/$tag.jsonl"; }; then
      prev=""; [ $n -gt 1 ] && prev="--prev-diff $pdiff --prev-log $plog"
      (cd $W && python3 $M/probes/1203/rn_chain_writer.py $prev --bench $b --view $F/$v --full-view $F/$v \
        --input-text $T/in/$i.txt --tag $tag --home $H --seed 1 --stand think9c7 --lint $M/editor/lint) > $H/$tag.out 2>&1
    fi
    echo "$(date +%H:%M:%S) $tag $(tail -n 1 $H/$tag.out | cut -c1-200)"
    pdiff=$H/out/$tag.diff; plog=$H/logs/$tag.jsonl
    [ -f "$plog" ] && [ -f "$pdiff" ] || { echo "$(date +%H:%M:%S) $k: ОШИБКА — у писателя $n нет лога или diff, цепочка остановлена"; return; }
    ok_last $plog && { echo "$(date +%H:%M:%S) $k: писатель $n — Ok, цепочка кончена"; return; }
    has_review $plog || { echo "$(date +%H:%M:%S) $k: ОШИБКА — у писателя $n нет ни одного вердикта оценщика, цепочка остановлена"; return; }
  done
  echo "$(date +%H:%M:%S) $k: три писателя без Ok"
}
# три потока; 00 и 14 (цепочки в CH1) — сразу, 04 (самый долгий в CH1) — после трёх коротких
(one 00; one 03; one 07) &
sleep 20
(one 14; one 01; one 06) &
sleep 20
(one 05; one t4; one 09; one 04) &
wait
echo "$(date +%H:%M:%S) RN1 done"
