#!/bin/bash
# EM1: эмбеддинги большими эмбеддерами, потом отдать видеокарту
M=/Users/user/Projects/nrhsi; PY=/Users/user/Projects/forum-rag/.venv/bin/python; D=$M/runs/dd1_1204/out; O=$M/runs/em1_1205; L=/Users/user/Projects/llm/logs
I="Identify notes that describe the same failure of an agent"
cd $M
for v in ar1 an4; do
  $PY probes/1205/em1_embed.py BAAI/bge-m3 $D d_${v}_ $O/emb_${v}_bge-m3.json 2>&1 | tail -3
  $PY probes/1205/em1_embed.py Qwen/Qwen3-Embedding-4B $D d_${v}_ $O/emb_${v}_qwen4b.json 2>&1 | tail -3
  $PY probes/1205/em1_embed.py Qwen/Qwen3-Embedding-4B $D d_${v}_ $O/emb_${v}_qwen4b-instr.json --instr "$I" 2>&1 | tail -3
done
date '+%d.%m %H:%M:%S EM1 embed done'
if pgrep -f 'em1_embed.py' >/dev/null; then echo "процесс эмбеддера жив — видеокарта НЕ отдана"; else
  rm -f $L/GPU_OWNER.txt; echo "$(date '+%d.%m %H:%M') nrhsi: проба EM1 (эмбеддеры) закончена; model processes left: none" > $L/GPU_FREE.txt; echo "видеокарта отдана"; fi
