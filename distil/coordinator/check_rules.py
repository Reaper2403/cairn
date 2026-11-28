"""Hard-rule checker for Coordinator rows (COMMAND §9 + frozen prompt). Usage: check_rules.py rows.jsonl"""
import json,sys,collections,re
ORDER=["update_case","request_human","play_phrase","ask_victim","set_checkin","brief_team","merge_reports","resume_autopilot"]
VICTIM={"play_phrase","ask_victim","set_checkin"}
ETA=re.compile(r"\b(ETA|arriv|in \d+ ?min|\d+ minutes away|gleich da|Minuten)\b",re.I)
def check(u,calls):
    e=[];c=u["case"];cid=c["id"];names=[x["name"] for x in calls]
    teams={t["id"] for t in u.get("teams",[])}
    if len(set(names))<len(names): e.append("dup tool")
    if names!=sorted(names,key=ORDER.index): e.append("order")
    for x in calls:
        n,a=x["name"],x["arguments"]
        if "id" in a and a["id"]!=cid: e.append(f"id {a['id']}")
        if n=="update_case" and a.get("priority",9)>c.get("priority",3): e.append("lowered priority")
        if n=="brief_team" and a["team"] not in teams: e.append("team not in input")
        if n=="play_phrase":
            lang=(c.get("watch") or {}).get("lang") or "en"
            if a.get("lang")!=lang: e.append(f"lang {a.get('lang')}!={lang}")
        if n in VICTIM and (c.get("quiet") or c.get("autopilot") is False): e.append(f"{n} while quiet/owned")
        if n in VICTIM and c.get("channel")=="report": e.append(f"{n} on report")
        if n=="ask_victim":
            if c.get("open_question"): e.append("ask with open question")
            q=a["question_id"]
            if any(f"ask {q} -> yes" in h or f"ask {q} -> no" in h for h in c.get("history",[])): e.append(f"re-ask {q}")
        for k in ("reason","text","summary"):
            if isinstance(a.get(k),str) and ETA.search(a[k]): e.append(f"ETA in {k}")
    return e
if __name__=="__main__":
    bad=0;cnt=collections.Counter()
    for i,l in enumerate(open(sys.argv[1])):
        r=json.loads(l);m=[x for x in r["messages"] if x["role"]!="system"]
        u=json.loads(m[0]["content"]);calls=[{"name":t["function"]["name"],"arguments":t["function"]["arguments"]} for t in (m[1].get("tool_calls") or [])]
        e=check(u,calls)
        if e: bad+=1;print(i,u["event"]["type"],e);cnt.update(x.split()[0] for x in e)
    print("rows with hard-rule errors:",bad,dict(cnt))
