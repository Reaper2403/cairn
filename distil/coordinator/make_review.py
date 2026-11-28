"""Readable review sheet. Usage: make_review.py rows.jsonl out.md N seed"""
import json,random,sys
rows=[json.loads(l) for l in open(sys.argv[1])];N=int(sys.argv[3]);random.seed(int(sys.argv[4]))
by={}
for i,r in enumerate(rows):
    m=[x for x in r["messages"] if x["role"]!="system"]
    by.setdefault(json.loads(m[0]["content"])["event"]["type"],[]).append(i)
pick=[]
for k,v in sorted(by.items(),key=lambda kv:-len(kv[1])): pick+=random.sample(v,min(len(v),2))
pick=sorted(pick[:N])
L=["# Coordinator test set review (frozen prompt v2)\n","Per row: OK, or what the coordinator should do instead.\n"]
for i in pick:
    m=[x for x in rows[i]["messages"] if x["role"]!="system"]
    u=json.loads(m[0]["content"]);c=u["case"];w=c.get("watch") or {}
    L.append(f"\n## Row {i}: `{u['event']['type']}` {json.dumps(u['event']['detail'],ensure_ascii=False)}")
    L.append(f"- case **{c['id']}** ({c['channel']}) P{c.get('priority')} · autopilot={c.get('autopilot')} owner={c.get('owner')} quiet={c.get('quiet')} · open_q={c.get('open_question')} missed={c.get('missed_checkins')} q10={c.get('questions_10min')} since_contact={c.get('minutes_since_contact')}")
    L.append(f"- watch: {w.get('mode')} body={w.get('body_state')} hr={w.get('hr_bpm')} trend={w.get('hr_trend')} sos={w.get('sos_active')} attn={w.get('needs_attention')} lang={w.get('lang')}")
    L.append(f"- facts: {json.dumps(c.get('facts'),ensure_ascii=False)}")
    L.append(f"- history: {c.get('history')}")
    L.append(f"- teams: {[(t['id'],t['status'],'near' if t.get('near') else 'far') for t in u.get('teams',[])]}")
    tc=m[1].get("tool_calls")
    L.append("- **answer:** "+("<br>".join(f"`{t['function']['name']}({', '.join(f'{k}={v}' for k,v in t['function']['arguments'].items())})`" for t in tc) if tc else "`"+str(m[1].get("content"))+"`"))
open(sys.argv[2],"w").write("\n".join(L)+"\n");print(pick)
