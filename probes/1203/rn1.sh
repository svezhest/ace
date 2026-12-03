# RN1 (03.12, автор): постановка GW1 на ветке probe/1203-RN-runs-edit — программа runs по наброску автора и edit с
# сопоставлением по пробелам (probes/1203/rn_chain_writer.py). Ожидание — docs/lab/1203/RN1-runs-edit.md.
# Дальше — как GW1: цепочка писателей с git в рабочей копии. Вся цепочка: писатель 1
# тоже новый, с git. 10 входов L1 (EV33), seed 1, вид = полный вид оценщика (full_1112). Писатель k+1 стартует, если
# писатель k кончил без Ok оценщика; до 3 писателей. Ожидание — docs/lab/1203/GW1-writer-git-chain.md.
M=/Users/user/Projects/nrhsi; H=$M/runs/rn1_1203; T=$M/runs/typed_1111; F=$M/runs/full_1112; W=/Users/user/Projects/nrhsi-probes/1203-RN-runs-edit
mkdir -p $H
# 04.12 00:45, автор: RN1 пустить сразу, GW1 доделывает только начатые сессии (ей поставлен STOP); видеокарту отдать в
# 12:30 по часам ноутбука (9:30 UTC), «метку надо поставить раньше, все тогда делаем gracefully».
# Потоков на стенде три: поток n RN1 стартует, когда идущих сессий GW1 осталось не больше 3-n.
# После DL новый писатель не стартует: идущим сессиям остаётся 5,5 часа до 12:30.
DL=$(date -j -f "%d.%m.%Y %H:%M" "04.12.2026 07:00" +%s)
gw_running() { pgrep -f "gw_chain_writer.py" | wc -l | tr -d ' '; }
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
    [ "$(date +%s)" -ge "$DL" ] && { echo "$(date +%H:%M:%S) $k: срок 07:00 прошёл — новый писатель не стартует"; return; }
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
# три потока в порядке GW1; каждый ждёт свободного места на стенде
lane() {
  n=$1; shift
  until [ "$(gw_running)" -le $((3 - n)) ]; do sleep 30; done
  echo "$(date +%H:%M:%S) поток $n стартует (сессий GW1 идёт: $(gw_running))"
  for k in "$@"; do one $k; done
}
lane 1 00 03 07 &
lane 2 14 01 06 &
lane 3 05 t4 09 04 &
wait
echo "$(date +%H:%M:%S) RN1 done"
