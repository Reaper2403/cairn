"""Quality check for Distil-generated rows (train or test jsonl).

  python qc.py <rows.jsonl>                 structural + grounding + mix report
  python qc.py <rows.jsonl> --gemini        also relabel every input with Gemini and report agreement
                                             (needs GEMINI_API_KEY in env; uses bench.py's scorer)

Writes results/qc-<file>.flags.jsonl with every flagged row and why, for reading by hand.
Heuristic checks (keyword lexicons) only FLAG rows; a flag means "read this", not "wrong".
"""
import argparse, collections, json, os, re, sys
from pathlib import Path

import types
src = (Path(__file__).parent / "bench.py").read_text().split("\nap = argparse.ArgumentParser()")[0]
bench =types.ModuleType("bench"); bench.__file__ = str(Path(__file__).parent / "bench.py"); exec(src, bench.__dict__)

LEX = {  # cue words that should appear in the transcript if a label is set (en/de, loose, stems)
    "injury": {"head": r"head|kopf|stirn|schädel", "leg": r"ساق|leg|bein|knee|knie|foot|fuß|fuss|ankle|knöchel",
               "arm": r"arm|hand|shoulder|schulter|wrist|handgelenk|finger", "bleeding": r"blee?d|blood|blut",
               "breathing": r"smoke|rauch|التنفس|breath|luft|atm|atem|can'?t breathe|ersticke|cough|hust"},
    "hazards": {"water": r"water|wasser|flood|flut|hochwasser|überschwemm|rising|steigt|knee|knie",
                "fire": r"fire|feuer|smoke|rauch|brenn|flame|flamm", "gas": r"gas",
                "structural": r"stair|treppe|blocked|blockiert|zusammen|eingebrochen|wall|wand|collaps|einsturz|eingestürzt|crack|riss|ceiling|decke|debris|trümmer|beam|balken|roof|dach",
                "electrical": r"electr|strom|cable|kabel|power|leitung|spark|funk"},
}
CHILD = r"\b(child|children|kids?|baby|babies|son|daughter|kind|kinder|sohn|tochter|säugling|enkel\w*|junge|mädchen)\b|طفل|ابني|ابنتي"
GARBLED = r"\[(inaudible|unverständlich|noise|static|unintelligible)\]"
FILLERS = r"\b(uh|um|äh|ähm|hm|hmm|er)\b"
WATCH_IDS = r"[0-9a-f]{4}|watch|uhr"


def load(p):
    rows = []
    for l in open(p):
        r = json.loads(l)
        m = {x["role"]: x["content"] for x in r["messages"]}
        rows.append((m["user"], m["assistant"]))
    return rows


def check(user, ans):
    flags = []
    try:
        i = json.loads(user)
    except Exception:
        return ["input not JSON"], None, None
    s = bench.score_row(user, ans, ans)  # structure: valid, keys, enums
    if not s["valid_json"]:
        return ["answer not JSON"], i, None
    o = json.loads(ans)
    if not s["keys_ok"]:
        flags.append(f"keys {list(o)}")
    if not s["enum_ok"]:
        flags.append("value outside enum")
    t = (i.get("transcript") or "").lower()
    fam = bench.family(user)
    if fam == "victim" and set(i) != {"asked", "speaker", "transcript", "lang_hint"}:
        flags.append(f"victim input keys {list(i)}")
    if fam == "rescuer" and set(i) != {"speaker", "transcript"}:
        flags.append(f"rescuer input keys {list(i)}")
    for field, lex in LEX.items():
        for lab in o.get(field) or []:
            if lab in lex and not re.search(lex[lab], t):
                flags.append(f"ungrounded {field}:{lab}")
    if re.search(CHILD, t) and o.get("needs_human") is not True:
        flags.append("child mentioned but needs_human false")
    garbled = bool(re.search(GARBLED, t)) or len(re.findall(r"\w+", t)) <= 2
    if garbled and o.get("needs_human") is not True:
        flags.append("looks garbled but needs_human false")
    if fam == "rescuer":
        if isinstance(o.get("conscious"), list) and isinstance(o.get("people"), int) and len(o["conscious"]) != o["people"]:
            flags.append("conscious length != people")
        lt = o.get("location_text")
        if lt:
            w = [x for x in re.findall(r"\w+", lt.lower()) if len(x) >= 4 and x in t]
            pos = [m.start() if (m := re.search(r"\b" + re.escape(x), t)) else t.find(x) for x in w]
            if pos != sorted(pos):
                flags.append("location_text words out of transcript order")
            miss = [w for w in re.findall(r"\w+", lt.lower()) if w not in t]
            if len(miss) > max(1, len(lt.split()) // 3):
                flags.append(f"location_text words not in transcript: {miss}")
        mw = o.get("mentions_watch")
        if mw and not re.search(WATCH_IDS, t):
            flags.append("watch id but transcript has no id/watch word")
        if mw and not re.fullmatch(r"[0-9A-F]{4}", mw):
            flags.append(f"bad watch id format {mw}")
    else:
        if i.get("asked") == "ARE_YOU_HURT" and o.get("injury") and o.get("answer") != "yes":
            flags.append("injury described to ARE_YOU_HURT but answer not yes")
        if i.get("asked") is None and o.get("answer") != "unclear":
            flags.append("asked null but answer not unclear")
    return flags, i, o


def mix(parsed):
    c = collections.defaultdict(collections.Counter)
    seen, dups = set(), 0
    lens = []
    for i, o in parsed:
        t = (i.get("transcript") or "")
        key = re.sub(r"\W+", " ", t.lower()).strip()
        dups += key in seen
        seen.add(key)
        fam = "rescuer" if i.get("speaker") == "rescuer" else "victim"
        lens.append(len(t.split()))
        c["family"][fam] += 1
        c["lang (label)"][o.get("lang", "-") if fam == "victim" else "-"] += 1
        c["asked"][str(i.get("asked")) if fam == "victim" else "-"] += 1
        c["needs_human"][f"{fam}:{o.get('needs_human')}"] += 1
        if fam == "victim":
            c["answer"][o.get("answer")] += 1
        else:
            c["urgency"][o.get("urgency")] += 1
            c["mentions_watch"]["set" if o.get("mentions_watch") else "null"] += 1
        c["noise cue"]["fillers" if re.search(FILLERS, t.lower()) else ("garbled" if re.search(GARBLED, t.lower()) else "none")] += 1
        c["has uppercase+period (clean-looking)"][bool(re.search(r"[A-Z]", t) and t.rstrip().endswith("."))] += 1
    return c, dups, lens


def gemini_agreement(rows, name):
    from openai import OpenAI
    key = os.environ.get("GEMINI_API_KEY") or sys.exit("GEMINI_API_KEY not set")
    cl = OpenAI(base_url="https://generativelanguage.googleapis.com/v1beta/openai/", api_key=key)
    model = os.environ.get("GEMINI_MODEL") or "gemini-4-neon"
    system = json.load(open(Path(__file__).parent / "job_description.json"))["task_description"]
    from concurrent.futures import ThreadPoolExecutor
    def one(r):
        for _ in range(3):
            try:
                return cl.chat.completions.create(model=model, temperature=0, max_tokens=8192, messages=[
                    {"role": "system", "content": system}, {"role": "user", "content": r[0]}]).choices[0].message.content or ""
            except Exception:
                import time; time.sleep(4)
        return ""
    with ThreadPoolExecutor(8) as ex:
        preds = list(ex.map(one, rows))
    scored = [bench.score_row(u, a, p) for (u, a), p in zip(rows, preds)]
    s = bench.summarize(scored)
    print(f"\nGemini vs generated labels (agreement, 1.0 = identical): {s['all']['score']:.3f}, "
          f"exact rows {s['all']['exact_row']:.2f}")
    print("  per field:", s["all"]["per_field"])
    out = Path(__file__).parent / "results" / f"qc-{name}.gemini-disagree.jsonl"
    with open(out, "w") as f:
        for (u, a), p, sc in zip(rows, preds, scored):
            if not sc["exact"]:
                f.write(json.dumps({"input": json.loads(u), "generated": json.loads(a), "gemini": p,
                                    "fields": {k: v for k, v in sc["fields"].items() if v < 1}}, ensure_ascii=False) + "\n")
    print(f"  disagreements written to {out}")


ap = argparse.ArgumentParser()
ap.add_argument("rows")
ap.add_argument("--gemini", action="store_true")
a = ap.parse_args()
rows = load(a.rows)
name = f"{Path(a.rows).parent.name}-{Path(a.rows).stem}"
parsed, flagged = [], []
for u, ans in rows:
    f, i, o = check(u, ans)
    if i is not None and o is not None:
        parsed.append((i, o))
    if f:
        flagged.append({"flags": f, "input": u, "answer": ans})
(Path(__file__).parent / "results").mkdir(exist_ok=True)
fp = Path(__file__).parent / "results" / f"qc-{name}.flags.jsonl"
fp.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in flagged))
print(f"{len(rows)} rows, {len(flagged)} flagged ({len(flagged) / max(1, len(rows)):.0%}) -> {fp}")
fc = collections.Counter(f.split(":")[0] if f.startswith("ungrounded") else re.sub(r"\[.*|\{.*", "", f) for x in flagged for f in x["flags"])
for k, v in fc.most_common():
    print(f"  {v:4}  {k}")
c, dups, lens = mix(parsed)
print(f"\nmix ({len(parsed)} parsed rows; near-duplicate transcripts: {dups}; words per transcript "
      f"min {min(lens) if lens else 0} median {sorted(lens)[len(lens) // 2] if lens else 0} max {max(lens) if lens else 0})")
for k, cnt in c.items():
    print(f"  {k}: " + ", ".join(f"{v}={n}" for v, n in cnt.most_common()))
if a.gemini:
    gemini_agreement(rows, name)
