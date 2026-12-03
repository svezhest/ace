# L1 (29.11): писатель 9B T q9c (think9c), 10 входов EV33 × seed 1, вид = полный вид оценщика (full_1112).
# l1b — без мягких лимитов (probes/1129/l1_writer.py), потом l1a — те же лимиты, что в EV33. 3 потока; стенд с кэшем 7 ГБ.
M=/Users/user/Projects/nrhsi; H=$M/runs/l1_1129; T=$M/runs/typed_1111; F=$M/runs/full_1112; W=/Users/user/Projects/nrhsi-writer; Q=$M/runs/q1129
me=$(basename $0)
while [ "$(ls $Q/run | grep -v "^$me$" | wc -l)" -gt 0 ]; do sleep 30; done      # стенд перезапускается — одни
echo "$(date +%H:%M:%S) restart stand with prompt cache 7"
bash $M/probes/1129/stand9q7.sh || exit 1
grep "KV budget" $M/runs/stand_1111/worker9q.log | tail -1
one() {   # $1 вход $2 плечо
  k=$1
  case $k in 00) b=alf; v=alf_n4; i=00_v_rr;; 01) b=app; v=app_r1; i=01_v_rr;; 03) b=app; v=app_r1; i=03_v_rr;;
    04) b=app; v=app_r4; i=04_v_rr;; 05) b=app; v=app_r4; i=05_v_rr;; 06) b=alf; v=alf_r1; i=06_v_rr;;
    07) b=alf; v=alf_r4chk; i=07_v_rr;; 09) b=app; v=app_n2; i=09_v_rr;; t4) b=app; v=app_r1; i=t4;; 14) b=app; v=app_n2; i=14_real;; esac
  tag=${k}_$2_s1
  [ -f "$H/logs/$tag.jsonl" ] && grep -q '"type": "end"' "$H/logs/$tag.jsonl" && return
  if [ $2 = l1b ]; then run="python3 $M/probes/1129/l1_writer.py"; else run="python3 -m nrhsi.editor"; fi
  (cd $W && $run --bench $b --view $F/$v --full-view $F/$v --input-text $T/in/$i.txt --tag $tag --home $H --seed 1 \
    --stand think9c --lint $M/editor/lint) > $H/$tag.out 2>&1
  echo "$(date +%H:%M:%S) $tag $(tail -n 1 $H/$tag.out | cut -c1-200)"
}
for arm in l1b l1a; do
  for lane in "00 05 t4 09" "01 06 14" "03 07 04"; do
    (for k in $lane; do one $k $arm; done) &
    sleep 20
  done
  wait
  echo "$(date +%H:%M:%S) arm $arm done"
done
