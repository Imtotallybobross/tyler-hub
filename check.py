import io, json, os, colorsys, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from PIL import Image

QUERIES = ['"Tyler, the Creator"', '"Tyler, the Creator" tour', '"Tyler, the Creator" album']
KEYWORDS = ["tyler, the creator", "tyler the creator", "chromakopia", "camp flog gnaw", "golf wang", "don't tap the glass"]
TOPIC = os.environ.get("NTFY_TOPIC", "")
UA = {"User-Agent": "Mozilla/5.0"}

YOUTUBE_URL = "https://www.youtube.com/feeds/videos.xml?channel_id=UCsQBsZJltmLzlsJNG7HevBg"

# His albums, newest first. Each one appears once in the menu.
CANON = [
    ("Don't Tap the Glass", "2025"),
    ("Chromakopia", "2024"),
    ("Call Me If You Get Lost: The Estate Sale", "2022"),
    ("Call Me If You Get Lost", "2021"),
    ("IGOR", "2019"),
    ("Flower Boy", "2017"),
    ("Cherry Bomb", "2015"),
    ("Wolf", "2013"),
    ("Goblin", "2011"),
    ("Bastard", "2009"),
]

# New releases containing these words are skipped (deluxe, singles, etc.)
BAD_WORDS = ["- single", "- ep", "instrumental", "live", "remix", "deluxe", "extended", "edition", "version", "commentary"]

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
        out.append({
            "title": it.findtext("title") or "",
            "link": it.findtext("link") or "",
            "source": it.findtext("source") or "",
            "ts": ts
        })
    return out

def fetch_youtube():
    try:
        request = urllib.request.Request(YOUTUBE_URL, headers=UA)
        root = ET.fromstring(urllib.request.urlopen(request, timeout=30).read())

        ns = {"atom": "http://www.w3.org/2005/Atom"}
        videos = []

        for entry in root.findall("atom:entry", ns):
            title = entry.findtext("atom:title", default="Untitled", namespaces=ns)
            link_element = entry.find("atom:link", ns)
            published = entry.findtext("atom:published", namespaces=ns)

            if link_element is None or not published:
                continue

            link = link_element.attrib.get("href")
            if not link:
                continue

            ts = datetime.fromisoformat(
                published.replace("Z", "+00:00")
            ).timestamp()

            videos.append({
                "title": title,
                "link": link,
                "source": "YouTube",
                "ts": ts,
                "type": "youtube"
            })

        return videos

    except Exception as e:
        print("YouTube failed:", e)
        return []

def notify(item):
    if not TOPIC:
        return
    title = "Tyler YouTube" if item.get("type") == "youtube" else "Tyler news"
    req = urllib.request.Request(
        "https://ntfy.sh/" + TOPIC,
        data=item["title"].encode("utf-8"),
        headers={"Title": title, "Click": item["link"]}
    )
    urllib.request.urlopen(req, timeout=30)

def lum(c):
    return (0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]) / 255

def sat(c):
    return colorsys.rgb_to_hsv(c[0] / 255, c[1] / 255, c[2] / 255)[1]

def dist(a, b):
    return sum((a[i] - b[i]) ** 2 for i in range(3)) ** 0.5

def mix(a, b, t):
    return tuple(int(a[i] * (1 - t) + b[i] * t) for i in range(3))

def to_hex(c):
    return "#%02x%02x%02x" % tuple(c)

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
    avg = sorted([(n, (sr // n, sg // n, sb // n)) for n, sr, sg, sb in buckets.values()], reverse=True)
    dom = avg[0][1]
    ink = (245, 245, 245) if lum(dom) < 0.5 else (17, 17, 17)

    # Vivid colors, even small ones like a colored title, win as the accent
    vivid = [
        (n, c) for n, c in avg
        if n >= 12 and sat(c) >= 0.3 and max(c) >= 90
        and abs(lum(c) - lum(dom)) >= 0.15 and dist(c, dom) > 70
    ]
    if vivid:
        accent = max(vivid, key=lambda x: x[0] * sat(x[1]))[1]
    else:
        far = [c for n, c in avg[1:6] if abs(lum(c) - lum(dom)) >= 0.25]
        accent = far[0] if far else ink

    palette = [dom, accent]
    for n, c in avg:
        if all(dist(c, p) > 70 for p in palette):
            palette.append(c)
        if len(palette) == 5:
            break

    others = [c for c in palette[2:] if abs(lum(c) - lum(dom)) >= 0.25]
    accent2 = others[0] if others else ink
    onaccent = (255, 255, 255) if lum(accent) < 0.6 else (17, 17, 17)
    card = mix(dom, ink, 0.06)
    return {
        "bg": to_hex(dom),
        "card": to_hex(card),
        "accent": to_hex(accent),
        "accent2": to_hex(accent2),
        "ink": to_hex(ink),
        "onaccent": to_hex(onaccent),
        "palette": [to_hex(c) for c in palette],
    }

def clean(name):
    n = name.replace("\u2019", "'").lower()
    n = n.split(" (")[0].split(" [")[0]
    return n.strip()

def itunes_search(term, attribute=None, limit=200):
    url = "https://itunes.apple.com/search?term=" + urllib.parse.quote(term) + "&entity=album&limit=" + str(limit)
    if attribute:
        url += "&attribute=" + attribute
    req = urllib.request.Request(url, headers=UA)
    return json.load(urllib.request.urlopen(req, timeout=30))["results"]

def is_tyler(r):
    artist = r.get("artistName", "").lower().replace(",", "")
    return artist == "tyler the creator" and bool(r.get("releaseDate")) and bool(r.get("collectionName"))

def make_album(name, year, r):
    art = r["artworkUrl100"].replace("100x100bb", "300x300bb")
    a = {"name": name, "year": year, "art": art}
    a.update(pick_theme(art))
    return a

def all_albums():
    results = [r for r in itunes_search("Tyler the Creator", "artistTerm") if is_tyler(r)]
    canon_keys = set(clean(t) for t, y in CANON)

    def best(key):
        cands = [r for r in results if clean(r["collectionName"]) == key]
        if not cands:
            return None
        return min(cands, key=lambda r: (len(r["collectionName"]), r["releaseDate"]))

    out = []
    newest = ""
    for title, year in CANON:
        key = clean(title)
        r = best(key)
        if r is None:
            try:
                results.extend(x for x in itunes_search("Tyler the Creator " + title, None, 25) if is_tyler(x))
            except Exception as e:
                print("search failed", title, e)
            r = best(key)
        if r is None:
            print("album not found", title)
            continue
        try:
            out.append(make_album(title.upper(), year, r))
            if r["releaseDate"] > newest:
                newest = r["releaseDate"]
        except Exception as e:
            print("theme failed", title, e)

    if not out:
        return []

    # Brand-new albums that are not in the list above
    fresh, seen_keys = [], set()
    for r in sorted(results, key=lambda r: r["releaseDate"], reverse=True):
        name = r["collectionName"]
        key = clean(name)
        low = name.lower()
        bad = any(w in low for w in BAD_WORDS) or " +" in low or low.endswith("+")
        if key in canon_keys or key in seen_keys or bad or r["releaseDate"] <= newest:
            continue
        seen_keys.add(key)
        try:
            fresh.append(make_album(name, r["releaseDate"][:4], r))
        except Exception as e:
            print("theme failed", name, e)
        if len(fresh) == 3:
            break

    return fresh + out

data, first = load()
seen = set(data["seen"])
new = []

# Get Google News
for q in QUERIES:
    try:
        for it in fetch(q):
            if it["link"] and it["link"] not in seen:
                seen.add(it["link"])
                if relevant(it["title"]):
                    new.append(it)
    except Exception as e:
        print("failed", q, e)

# Get YouTube uploads
for it in fetch_youtube():
    if it["link"] and it["link"] not in seen:
        seen.add(it["link"])
        new.append(it)

# Send notifications for new items
for it in new[:5]:
    notify(it)

# Get every album and its colors
albums = data.get("albums", [])
try:
    albums = all_albums() or albums
except Exception as e:
    print("album failed", e)
album = albums[0] if albums else data.get("album")

# Keep old news and YouTube videos
old = [
    i for i in data["items"]
    if i.get("type") == "youtube" or relevant(i["title"])
]

items = sorted(new + old, key=lambda x: -x["ts"])[:1000]

allseen = (data["seen"] + [i["link"] for i in new])[-600:]

json.dump({
    "updated": datetime.now(timezone.utc).isoformat(),
    "album": album,
    "albums": albums,
    "seen": allseen,
    "items": items
}, open("data.json", "w"))