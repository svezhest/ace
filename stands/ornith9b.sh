#!/bin/bash
# Starts the stand of stands/ornith9b.json: the worker with Ornith 1.5 9B and its two gateways (8090: no thinking, for the
# harness being improved; 8081: thinking, for the roles). Stops what is running first. The recipe is for three parallel
# sessions up to the edge of the context window on one laptop: 8-bit KV cache, a 7 GB prompt cache, the process
# limited to 21 GiB, no draft models. LLM is the serving project (worker.py, qwen-gateway); LOGS is where the logs go.
LLM=${LLM:-$HOME/Projects/llm}; LOGS=${LOGS:-runs/stand}; mkdir -p $LOGS; LOGS=$(cd $LOGS && pwd)
p=$(pgrep -f 'qwen-gateway|python3? worker.py'); [ -n "$p" ] && kill $p
for i in $(seq 60); do pgrep -f 'qwen-gateway|python3? worker.py' > /dev/null || break; sleep 1; done
# the worker does not always leave on SIGTERM, and a new one next to it would not fit into memory
p=$(pgrep -f 'qwen-gateway|python3? worker.py'); [ -n "$p" ] && { kill -9 $p; sleep 2; }
lsof -iTCP:50051 -sTCP:LISTEN > /dev/null 2>&1 && { echo "$(date +%H:%M:%S) port 50051 still busy, not starting"; exit 1; }
cd $LLM/src/worker
HF_HUB_OFFLINE=1 QWEN_MODEL=../../weights/ornith15-9b-mlx-8bit QWEN_KV_BITS=8 QWEN_MAX_CONTEXT=131072 QWEN_PRESENCE_PENALTY=0 \
  QWEN_PROMPT_CACHE=1 QWEN_PROMPT_CACHE_GB=7 QWEN_PROMPT_CACHE_REPLY=0 QWEN_BATCH_RESERVE_TOKENS=1024 \
  QWEN_PROMPT_CACHE_DISK=$HOME/.cache/qwen-pcdisk-q8 QWEN_MAX_BATCH=16 \
  QWEN_WIRED_LIMIT_GB=21 QWEN_CACHE_LIMIT_GB=1 \
  QWEN_DRAFT_DFLASH=none QWEN_DRAFT_MTP=none QWEN_BATCH_INVARIANT=1 \
  nohup uv run python worker.py >> $LOGS/worker9q.log 2>&1 &
cd $LLM
for i in $(seq 120); do lsof -iTCP:50051 -sTCP:LISTEN > /dev/null 2>&1 && break; sleep 2; done
GATEWAY_ADDR=127.0.0.1:8090 GATEWAY_THINKING=off GATEWAY_SERVED_MODEL_NAMES=ornith15-9b,ornith-ai/Ornith-1.5-9B-MLX-8bit \
  nohup ./target/release/qwen-gateway >> $LOGS/gateway9.log 2>&1 &
GATEWAY_ADDR=127.0.0.1:8081 GATEWAY_SERVED_MODEL_NAMES=ornith15-9b,ornith-ai/Ornith-1.5-9B-MLX-8bit \
  nohup ./target/release/qwen-gateway >> $LOGS/gateway9t.log 2>&1 &
for i in $(seq 120); do
  curl -s -m 120 http://127.0.0.1:8090/v1/chat/completions -H 'content-type: application/json' \
    -d '{"model":"ornith15-9b","messages":[{"role":"user","content":"Say ok"}],"max_tokens":8,"temperature":0}' | grep -q '"choices"' \
    && { echo "$(date +%H:%M:%S) stand9 up"; exit 0; }
  sleep 3
done
echo "$(date +%H:%M:%S) stand9 did not come up"; exit 1
