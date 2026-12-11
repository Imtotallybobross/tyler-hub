import json, os, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

QUERIES = ['"Tyler, the Creator"', '"Tyler, the Creator" tour', '"Tyler, the Creator" album']
KEYWORDS = ["tyler, the creator", "tyler the creator", "chromakopia", "camp flog gnaw", "golf wang", "don't tap the glass"]
TOPIC = os.environ.get("NTFY_TOPIC", "")

def relevant(title):
    t = title.lower()
    return any(k in t for k in KEYWORDS)

def load():
    try:
        return json.load(open("data.json")), False
    except Exception:
        return {"seen": [], "items": []}, True

def fetch(q):
    url = "https://news.google.com/rss/search?q=" + urllib.parse.quote(q + " when:7d") + "&hl=en-US&gl=US&ceid=US:en"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    root = ET.fromstring(urllib.request.urlopen(req, timeout=30).read())
    out = []
    for it in root.iter("item"):
        try:
            ts = parsedate_to_datetime(it.findtext("pubDate")).timestamp()
        except Exception:
            ts = 0
        out.append({"title": it.findtext("title") or "", "link": it.findtext("link") or "", "source": it.findtext("source") or "", "ts": ts})
    return out

def notify(item):
    if not TOPIC:
        return
    req = urllib.request.Request("https://ntfy.sh/" + TOPIC, data=item["title"].encode("utf-8"), headers={"Title": "Tyler news", "Click": item["link"]})
    urllib.request.urlopen(req, timeout=30)

data, first = load()
seen = set(data["seen"])
new = []
for q in QUERIES:
    try:
        for it in fetch(q):
            if it["link"] and it["link"] not in seen:
                seen.add(it["link"])
                if relevant(it["title"]):
                    new.append(it)
    except Exception as e:
        print("failed", q, e)

for it in new[:5]:
    notify(it)

old = [i for i in data["items"] if relevant(i["title"])]
items = sorted(new + old, key=lambda x: -x["ts"])[:40]
allseen = (data["seen"] + [i["link"] for i in new])[-600:]
json.dump({"updated": datetime.now(timezone.utc).isoformat(), "seen": allseen, "items": items}, open("data.json", "w"))
