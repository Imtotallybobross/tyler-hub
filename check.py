import io, json, os, colorsys, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from PIL import Image

QUERIES = ['"Tyler, the Creator"', '"Tyler, the Creator" tour', '"Tyler, the Creator" album']
KEYWORDS = ["tyler, the creator", "tyler the creator", "chromakopia", "camp flog gnaw", "golf wang", "don't tap the glass"]
TOPIC = os.environ.get("NTFY_TOPIC", "")
UA = {"User-Agent": "Mozilla/5.0"}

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
    root = ET.fromstring(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read())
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

def hexc(h, s, v):
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))

def pick_theme(url):
    raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read()
    im = Image.open(io.BytesIO(raw)).convert("RGB").resize((60, 60))
    buckets = {}
    for r, g, b in im.getdata():
        c = buckets.setdefault((r // 32, g // 32, b // 32), [0, 0, 0, 0])
        c[0] += 1
        c[1] += r
        c[2] += g
        c[3] += b
    best, score = (0.08, 0.6, 0.9), -1
    for n, sr, sg, sb in buckets.values():
        h, s, v = colorsys.rgb_to_hsv(sr / n / 255, sg / n / 255, sb / n / 255)
        sc = n * (s + 0.05) * (1 if v > 0.25 else 0.1)
        if sc > score:
            best, score = (h, s, v), sc
    h, s, v = best
    sat = s if s < 0.15 else max(s, 0.55)
    return {"accent": hexc(h, sat, max(v, 0.85)), "bg": hexc(h, min(s, 0.5), 0.1), "card": hexc(h, min(s, 0.5), 0.18)}

def latest_album():
    url = "https://itunes.apple.com/search?term=Tyler%20the%20Creator&entity=album&attribute=artistTerm&limit=200"
    res = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))["results"]
    ok = []
    for r in res:
        name = r.get("collectionName", "").lower()
        artist = r.get("artistName", "").lower().replace(",", "")
        bad = any(w in name for w in ["- single", "instrumental", "live", "remix"])
        if artist == "tyler the creator" and not bad and r.get("releaseDate"):
            ok.append(r)
    ok.sort(key=lambda r: r["releaseDate"], reverse=True)
    r = ok[0]
    art = r["artworkUrl100"].replace("100x100bb", "300x300bb")
    out = {"name": r["collectionName"], "art": art}
    out.update(pick_theme(art))
    return out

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

album = data.get("album")
try:
    album = latest_album()
except Exception as e:
    print("album failed", e)

old = [i for i in data["items"] if relevant(i["title"])]
items = sorted(new + old, key=lambda x: -x["ts"])[:40]
allseen = (data["seen"] + [i["link"] for i in new])[-600:]
json.dump({"updated": datetime.now(timezone.utc).isoformat(), "album": album, "seen": allseen, "items": items}, open("data.json", "w"))
