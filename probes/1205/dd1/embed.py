"""Эмбеддинги описаний находок (all-mpnet-base-v2 из кэша, CPU; окружение forum-rag). python embed.py OUT_DIR PREFIX out.json"""
import json, glob, sys, os
os.environ["HF_HUB_OFFLINE"] = "1"; os.environ["TOKENIZERS_PARALLELISM"] = "false"
from sentence_transformers import SentenceTransformer
m = SentenceTransformer("sentence-transformers/all-mpnet-base-v2", device="cpu")
keys, texts = [], []
for f in sorted(glob.glob(f"{sys.argv[1]}/{sys.argv[2]}*.findings.json")):
    d = json.load(open(f))
    for i, x in enumerate(d["findings"], 1): keys.append(f"{d['run']}#{i}"); texts.append(x["description"])
E = m.encode(texts, normalize_embeddings=True, batch_size=8)
json.dump({k: [round(float(v), 5) for v in e] for k, e in zip(keys, E)}, open(sys.argv[3], "w")); print(len(keys), "ok")
