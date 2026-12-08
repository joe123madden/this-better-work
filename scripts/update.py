"""Daily research job for BEYOND THE NOISE.

  python scripts/update.py news      add recent items to data/news.json
  python scripts/update.py records   refresh data/records.json (run weekly; costs more)

Needs ANTHROPIC_API_KEY. Every item must carry an https source link that
actually appeared in the web search results. Anything else is dropped.
"""
import json, os, re, sys, datetime as dt
from urllib.parse import urlparse
import anthropic

MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")
SEARCHES_PER_CALL = int(os.environ.get("MAX_SEARCHES", "5"))
TODAY = dt.datetime.now(dt.timezone.utc).date()
PARTIES = ["Labor", "Liberal / Nationals", "Greens", "One Nation"]
ISSUES = ["Housing", "Migration", "Energy and climate", "Tax", "Cost of living", "Health", "Education"]
TYPES = ["Law", "Bill", "Vote", "Pledge", "Policy", "Note", "Statement", "Deal", "Motion"]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
client = anthropic.Anthropic()

def load(name):
    with open(os.path.join(ROOT, "data", name), encoding="utf8") as f:
        return json.load(f)

def save(name, obj):
    with open(os.path.join(ROOT, "data", name), "w", encoding="utf8") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)
        f.write("\n")

def ask(prompt):
    """One model call with web search. Returns (text, set of urls the search really returned)."""
    msgs = [{"role": "user", "content": prompt}]
    urls, text = set(), ""
    for _ in range(4):
        r = client.messages.create(
            model=MODEL, max_tokens=4000, messages=msgs,
            tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": SEARCHES_PER_CALL}])
        for b in r.content:
            if b.type == "web_search_tool_result" and isinstance(b.content, list):
                urls |= {x.url for x in b.content if getattr(x, "url", None)}
            if b.type == "text":
                text += b.text
        if r.stop_reason != "pause_turn":
            break
        msgs = [{"role": "user", "content": prompt}, {"role": "assistant", "content": r.content}]
    return text, urls

def parse_json(text):
    m = re.search(r"(\[.*\]|\{.*\})", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except ValueError:
        return None

def clean_item(i, urls, max_age=45):
    """Return a safe news item or None."""
    try:
        d = dt.date.fromisoformat(str(i["date"]))
        url = i.get("url") or ""
        ok_url = url.startswith("https://") and urlparse(url).netloc and url in urls
        if not ok_url or d > TODAY or (TODAY - d).days > max_age:
            return None
        out = {
            "date": d.isoformat(),
            "issue": i["issue"] if i.get("issue") in ISSUES else "Other",
            "party": i["party"] if i.get("party") in PARTIES else "Other",
            "type": i["type"] if i.get("type") in TYPES else "Note",
            "title": str(i["title"]).strip()[:140],
            "summary": str(i["summary"]).strip()[:420],
            "source": str(i.get("source") or urlparse(url).netloc)[:60],
            "url": url,
        }
        return out if out["title"] and out["summary"] else None
    except (KeyError, ValueError, TypeError):
        return None

def merge_news(old, new, keep_days=120, cap=200):
    seen = {(n.get("url"), n["title"].lower()) for n in old}
    merged = list(old)
    for n in new:
        k = (n["url"], n["title"].lower())
        if k not in seen:
            seen.add(k); merged.append(n)
    merged = [n for n in merged if (TODAY - dt.date.fromisoformat(n["date"])).days <= keep_days]
    merged.sort(key=lambda n: n["date"], reverse=True)
    return merged[:cap]

RULES = f"""Today is {TODAY}. You research Australian federal politics for a neutral voter tool.
Use web search. Prefer Parliament of Australia, Hansard (OpenAustralia), ministers' and parties' own pages,
the Parliamentary Library, ABC, SBS, AAP and Reuters. Report only what the sources say. Never invent a bill,
vote, quote, date or link. Say plainly whether something is a Law, Bill, Vote, Pledge, Policy, Statement, Deal or Motion
(a pledge or a bill is not law). Be neutral: no praise, criticism or voting advice."""

def news_job():
    old, new = load("news.json"), []
    for p in PARTIES + ["Government or Parliament (all parties)"]:
        prompt = RULES + f"""
Find new developments from the last 14 days for: {p}. Cover laws passed, bills introduced, votes, formal policy
announcements and deals, mainly on: {', '.join(ISSUES)}.
Reply with ONLY a JSON array (empty [] if nothing verified). Each item:
{{"date":"YYYY-MM-DD","party":one of {PARTIES} or "Other","issue":one of {ISSUES} or "Other","type":one of {TYPES},
"title":"max 120 chars","summary":"1-2 neutral sentences","source":"publisher name","url":"https link you found"}}"""
        text, urls = ask(prompt)
        arr = parse_json(text)
        got = [c for c in (clean_item(i, urls) for i in (arr if isinstance(arr, list) else [])) if c]
        print(f"{p}: {len(got)} verified item(s)")
        new += got
    save("news.json", merge_news(old, new))
    print(f"news.json now has {len(load('news.json'))} items")

def records_job():
    recs = load("records.json")
    for key, rec in recs.items():
        prompt = RULES + f"""
Review the current record for {rec['party']} on {rec['issue']}. Current entries (type, text):
{json.dumps(rec['items'], ensure_ascii=False)}
Search for changes: a bill passing, lapsing or being introduced, a new vote, a changed or dropped pledge or policy.
Reply with ONLY JSON: {{"changed":true|false,"items":[{{"t":"one of {TYPES}","x":"one short factual sentence with a date where known","u":"https source link you found"}}]}}.
If nothing has changed, reply {{"changed":false,"items":[]}}. If changed, "items" is the full replacement list (max 6),
keeping still-correct current entries as they are. Every NEW or altered entry needs a "u" link from your search."""
        text, urls = ask(prompt)
        o = parse_json(text)
        if not isinstance(o, dict) or not o.get("changed"):
            continue
        items = []
        for i in o.get("items", [])[:6]:
            same = any(i.get("x") == c["x"] and i.get("t") == c["t"] for c in rec["items"])
            if i.get("t") in TYPES and str(i.get("x", "")).strip() and (same or i.get("u") in urls):
                items.append({"t": i["t"], "x": str(i["x"]).strip()[:420], **({"u": i["u"]} if i.get("u") else {})})
        if items:
            rec["items"], rec["checked"] = items, TODAY.isoformat()
            print(f"updated {key}: {rec['party']} / {rec['issue']}")
    save("records.json", recs)

if __name__ == "__main__":
    {"news": news_job, "records": records_job}[sys.argv[1] if len(sys.argv) > 1 else "news"]()
