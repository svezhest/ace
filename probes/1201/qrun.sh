#!/bin/bash
# 01.12 (копия q1129): очередь задач на стенд 9B (переживает сессию). Задание — todo/NN_имя.sh; до P заданий сразу (стенд держит пачку 16).
Q=/Users/user/Projects/nrhsi/runs/q1201; P=${P:-2}
echo "$(date '+%d.%m %H:%M:%S') queue start pid $$" >> $Q/queue.log
while true; do
  while [ "$(ls $Q/run | wc -l)" -ge $P ]; do sleep 20; done
  j=$(ls $Q/todo 2>/dev/null | sort | head -1)
  if [ -z "$j" ]; then [ -f $Q/STOP ] && break; sleep 30; continue; fi
  mv $Q/todo/$j $Q/run/$j
  ( echo "$(date '+%H:%M:%S') start $j" >> $Q/queue.log
    bash $Q/run/$j > $Q/done/${j%.sh}.out 2>&1; rc=$?
    mv $Q/run/$j $Q/done/$j; echo "$(date '+%H:%M:%S') end $j rc=$rc" >> $Q/queue.log ) &
  sleep 5
done
wait; echo "$(date '+%d.%m %H:%M:%S') queue stop" >> $Q/queue.log
