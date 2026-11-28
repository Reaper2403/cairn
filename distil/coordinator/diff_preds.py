"""Compare predictions with references per row. Usage: diff_preds.py preds.jsonl [--show N]"""
import json,sys,collections
def calls(m):
    tc=m.get("tool_calls") or []
    out={}
    for t in tc:
        f=t["function"];a=f["arguments"];a=json.loads(a) if isinstance(a,str) else a
        out[f["name"]]=a
    return out
def key(n,a):
    return {k:a.get(k) for k in ("priority","phrase_id","question_id","lang","minutes","team","fields") if k in a}
rows=[json.loads(l) for l in open(sys.argv[1])]
cat=collections.Counter();ex=collections.defaultdict(list)
for i,r in enumerate(rows):
    if r["llm-as-a-judge"]>=1: continue
    R=calls(r["completion"]);P=calls(r["prediction"])
    u=json.loads([m for m in r["prompt"] if m["role"]=="user"][0]["content"])
    diffs=[]
    for n in sorted(set(R)|set(P)):
        if n not in P: diffs.append(f"missing {n}")
        elif n not in R: diffs.append(f"extra {n}")
        elif key(n,R[n])!=key(n,P[n]): diffs.append(f"{n} {key(n,R[n])} vs {key(n,P[n])}")
    if not diffs: diffs=["same structure (judge on wording/order)"]
    for d in diffs: cat[" ".join(d.split()[:2])]+=1
    ex[u["event"]["type"]].append((i,diffs))
for k,v in cat.most_common(): print(v,k)
for k,v in ex.items():
    print("==",k,len(v))
    for i,d in v[:6]: print("  ",i,d)
