#!/bin/bash
# GR1: перезапуск идущих графов на новом коде оркестратора без потерь (автор 05.12 19:40: «менять на лету – да, но без
# потерь»). Каждому графу ставится STOP — он выходит перед следующей сессией, идущая сессия доходит до конца; затем
# граф запускается снова с тем же OUT и продолжает по tree.json. Когда оба встали — стенд гасится, видеокарта отдаётся.
# bash graph_restart.sh PID_APP PID_ALF   (прежний graph_run.sh перед этим снять, иначе он погасит стенд)
M=/Users/user/Projects/nrhsi; L=/Users/user/Projects/llm/logs
cd $M
re() { b=$1; bench=$2; pid=$3; out=$M/runs/graph_1205_$b
  touch $out/STOP
  while kill -0 $pid 2>/dev/null; do /bin/sleep 5; done
  rm -f $out/STOP
  echo "$(date '+%d.%m %H:%M:%S') --- перезапуск: новый код оркестратора и ролей ---" >> $out.log
  python3 nrhsi/tree.py $bench --out runs/graph_1205_$b >> $out.log 2>&1
  echo "$(date +%H:%M:%S) $b кончил: rc $?"
}
re app appworld $1 &
re alf alfworld $2 &
wait
p=$(pgrep -f 'qwen-gatewa[y]|worker[.]py'); [ -n "$p" ] && kill $p
for i in $(seq 12); do pgrep -f 'qwen-gatewa[y]|worker[.]py' > /dev/null || break; /bin/sleep 5; done
if pgrep -f 'qwen-gatewa[y]|worker[.]py' > /dev/null || lsof -iTCP:50051 -sTCP:LISTEN > /dev/null 2>&1; then
  echo "$(date +%H:%M:%S) стенд не погас за минуту — видеокарта НЕ отдана, GPU_OWNER оставлен"
else
  rm -f $L/GPU_OWNER.txt
  echo "$(date '+%d.%m %H:%M') nrhsi: графы GR1 встали, стенд 9B погашен; model processes left: none" > $L/GPU_FREE.txt
  echo "$(date +%H:%M:%S) видеокарта отдана"
fi
