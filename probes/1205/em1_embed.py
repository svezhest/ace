"""EM1: эмбеддинги описаний находок большим эмбеддером из кэша (окружение forum-rag, стенд погашен).
python em1_embed.py MODEL OUT_DIR PREFIX out.json [--instr "текст инструкции"] [--device mps|cpu]"""
import json, glob, sys, os, time
os.environ["HF_HUB_OFFLINE"] = "1"; os.environ["TOKENIZERS_PARALLELISM"] = "false"
import torch
from sentence_transformers import SentenceTransformer
a = sys.argv[1:]; opt = {a[i]: a[i + 1] for i in range(4, len(a), 2)}
dev = opt.get("--device", "mps"); kw = {"torch_dtype": torch.float16} if dev == "mps" else {}
t0 = time.time(); m = SentenceTransformer(a[0], device=dev, model_kwargs=kw); m.max_seq_length = 1024
keys, texts = [], []
for f in sorted(glob.glob(f"{a[1]}/{a[2]}*.findings.json")):
    d = json.load(open(f))
    for i, x in enumerate(d["findings"], 1): keys.append(f"{d['run']}#{i}"); texts.append(x["description"])
p = f"Instruct: {opt['--instr']}\nQuery: " if "--instr" in opt else None
E = m.encode(texts, normalize_embeddings=True, batch_size=4, **({"prompt": p} if p else {}))
json.dump({k: [round(float(v), 5) for v in e] for k, e in zip(keys, E)}, open(a[3], "w"))
print(len(keys), "ok", a[0], dev, f"{time.time() - t0:.0f} c", "instr" if p else "plain")
