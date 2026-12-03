"""Драфтер дерева v3 (03.12): сессия ревьювера 9B T (ветка reviewer) на K заданных проваленных прогонов
узла (+ все удачные) -> не больше одного черновика «что в логе»: без места в коде и без починки (tree-v3 «Тикет и
ревьювер»). Отличие от ревьювера final — только абзац задачи и строка про запись находок [моё: формулировка]; отбивки и
напоминания выключены. Черновик — последний принятый report (автор 03.12: модель исправляет себя между report и finish).
Запуск из nrhsi-reviewer: python3 THIS --view V --runs 1,4,7,9,12 --tag T --home H --seed S --stand res9t7"""
import argparse, os, sys
sys.path.insert(0, os.getcwd())
from nrhsi.researcher import cfg as C, prompt as P, policy as PO, session as SE   # noqa: E402

ap = argparse.ArgumentParser()
for k in ("--view", "--runs", "--tag", "--home"):
    ap.add_argument(k, required=True)
ap.add_argument("--seed", type=int, default=1)
ap.add_argument("--stand", default="res9t7")
ap.add_argument("--dry", action="store_true")
a = ap.parse_args()

JOB_OLD = ("Your job: find the weaknesses of the harness — in its prompts or its code — that make runs fail, and show how "
           "each one leads to failure. Look for concrete problems in individual failed runs, behaviour patterns that recur "
           "across runs, and meta-observations about how the runs unfold as a whole. Name the part of the harness "
           "responsible whenever you can tell. Every finding must rest on lines you have actually read in the files.")
JOB_NEW = ("Your job: find one thing that went wrong in the failed runs and describe it as it shows in the logs: what the "
           "model, the harness or the environment did, and how that led to the failure. Describe what happens in the "
           "runs, not where it comes from in the code and not how to fix it. Your description must rest on lines you "
           "have actually read in the logs.")
REC_OLD = "- Record each finding with report as soon as you have its supporting lines."
REC_NEW = "- When you have it, record it with one report (one problem), then call finish."
FIRST = ("Find one thing that went wrong in the failed runs, describe what happens in the logs, record it with report "
         "and call finish.")

C.HERE = os.path.abspath(a.home)
C.LAYOUT = os.path.realpath(a.view)
PO.apply_policy("final", {"BOUNCE_AFTER": None, "DRAFT_AT": None, "REMIND_EVERY": None})
s = P.build_system()
assert s.count(JOB_OLD) == 1 and s.count(REC_OLD) == 1, "промпт ревьювера изменился — сверить замены"
P.SYSTEM = s.replace(JOB_OLD, JOB_NEW).replace(REC_OLD, REC_NEW)
P.FIRST_USER = FIRST
runs = [int(x) for x in a.runs.split(",")]
if a.dry:
    print(P.SYSTEM); print("-----"); print(P.first_user()); sys.exit(0)
PO.apply_stand(a.stand)
SE.session("rand", len(runs), a.seed, C.TEMP, a.tag, runs=runs)
