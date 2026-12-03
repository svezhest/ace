#!/bin/bash
# wt.sh ДЕРЕВО ВХОД STAND [SEED=1] [HOME=runs/bl_1112] — одна сессия писателя кодом из рабочего дерева ветки
# ДЕРЕВО: main (~/Projects/nrhsi, develop), writer (~/Projects/nrhsi-writer), reviewer (~/Projects/nrhsi-reviewer) или имя ветки
# пробы без «probe/» (например 1112-CK-check-keep-passed; карта старых имён — docs/branches.md) — её рабочая копия
# ~/Projects/nrhsi-probes/ИМЯ, создаётся руками. Виды, входы и результаты — в основном дереве. (03.12: было ~/Projects/nrhsi-wt/ДЕРЕВО.)
# ВХОД: t1..t5 (тикеты за 9B о run 1), k10 (отчёт о run 32), 01, 08 (рукописные). Тег — ВХОД_ДЕРЕВО_STAND_sSEED.
M=/Users/user/Projects/nrhsi; T=$M/runs/typed_1111
case $1 in main) W=$M;; writer|reviewer) W=$M-$1;;
  *) W=/Users/user/Projects/nrhsi-probes/$1
     [ -d "$W" ] || { echo "нет рабочей копии ветки probe/$1: git -C $M worktree add $W probe/$1"; exit 1; };;
esac
nn=$2; STAND=$3; s=${4:-1}; H=${5:-$M/runs/bl_1112}; mkdir -p $H
case $nn in
  t[1-5]) b=app; v=app_r1; in=$T/in/$nn.txt; tk=$M/docs/tickets_1111/$nn.json;;
  t[1-5]c) b=app; v=app_r1; in=$M/docs/tickets_1112/$nn.txt; tk=$M/docs/tickets_1112/$nn.json;;   # проба CI: вход + шаги задетых удачных прогонов
  k10c) b=alf; v=alf_n4; in=$M/docs/tickets_1112/k10c.txt; tk=$M/docs/tickets_1112/k10c.json;;
  k10) b=alf; v=alf_n4; in=$T/in/10_real.txt; tk=$M/docs/tickets_1111/k10.json;;
  01) b=app; v=app_r1; in=$T/in/01_v_rr.txt; tk=$M/docs/tickets_1106k/01.json;;
  08) b=alf; v=alf_r1; in=$T/in/08_v_rr.txt; tk=$M/docs/tickets_1106k/08.json;;
  *) echo "неизвестный вход $nn"; exit 1;;
esac
tag=${nn}_$1_${STAND}_s$s
fv=""; [ "$1" = writer ] && fv="--full-view $M/runs/full_1112/$v"   # 03.12: оценщик ветки writer берёт полный вид узла только параметром
cd $W || exit 1
python3 -m nrhsi.editor --bench $b --view $T/$v --input-text $in --ticket $tk --tag $tag --home $H --seed $s \
  --stand $STAND --lint $M/editor/lint $fv > $H/$tag.out 2>&1
echo "$(date +%H:%M:%S) $tag $(git -C $W rev-parse --short HEAD) $(tail -n 1 $H/$tag.out | cut -c1-150)"
