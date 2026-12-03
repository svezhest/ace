"""Цепочки писателей T3 сбоку от идущего tree3.py (03.12). В tree3 до d550d7f+1 поток цепочки падал молча (нет каталога
n0.write), и писатели не шли параллельно драфтерам. Этот процесс берёт тикеты из OUT/tree.json по мере появления и гонит
tree3.chain (те же теги t{j}_w{k}, тот же каталог), не больше WRITERS сразу. tree.json не пишет. Когда процесс tree3
кончился и все цепочки кончены — если tree3 упал, возвращает задание в очередь: при возобновлении законченные писатели
(лог с end) не повторяются, tree3 только соберёт детей.

  python3 probes/1203/chains3.py --out runs/tree3_1203 --tree-pid PID"""
import argparse, concurrent.futures as CF, json, os, shutil, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tree3 as T3   # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--tree-pid", type=int, required=True)
ap.add_argument("--nid", default="n0")
ap.add_argument("--writers", type=int, default=2)
ap.add_argument("--wstand", default="think9c7")
ap.add_argument("--bench", default="appworld")
ap.add_argument("--queue", default="/Users/user/Projects/nrhsi/runs/q1201")
ap.add_argument("--job", default="14_t3.sh")
a = ap.parse_args()
a.out = os.path.realpath(a.out)


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


view, wh = f"{a.out}/{a.nid}", f"{a.out}/{a.nid}.write"
pool, futs = CF.ThreadPoolExecutor(max_workers=a.writers), {}
while True:
    tree = json.load(open(f"{a.out}/tree.json"))
    for j, t in enumerate(tree["nodes"][a.nid].get("expand", {}).get("tickets", [])):
        if j not in futs:
            T3.log(f"chains3: тикет {j} -> цепочка")
            futs[j] = pool.submit(T3.chain, a, view, wh, j, t["file"])
    if not alive(a.tree_pid) and all(f.done() for f in futs.values()):
        break
    time.sleep(60)
for j, f in sorted(futs.items()):
    T3.log(f"chains3: тикет {j}: {f.result()}")
pool.shutdown()
q = a.queue
for _ in range(60):                      # очередь пишет «end … rc» сразу после выхода tree3 — подождать её
    last = [x for x in open(f"{q}/queue.log") if a.job in x][-1]
    if " end " in last:
        break
    time.sleep(10)
if "rc=0" not in last and os.path.exists(f"{q}/done/{a.job}"):
    out = f"{q}/done/{a.job.replace('.sh', '.out')}"
    if os.path.exists(out):
        shutil.move(out, out.replace(".out", f".fail{int(time.time())}.out"))
    shutil.move(f"{q}/done/{a.job}", f"{q}/todo/{a.job}")
    T3.log(f"chains3: tree3 кончился без rc=0 ({last.strip()}) — {a.job} снова в todo")
else:
    T3.log(f"chains3: tree3: {last.strip()} — очередь не трогаю")
