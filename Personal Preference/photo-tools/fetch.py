"""Resolve each person's Wikipedia article and download its lead image.
Usage: python -I fetch.py people.txt rawdir meta.json [ids...]"""
import sys; sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import json, os, re, sys, time, urllib.parse
import requests

API = "https://en.wikipedia.org/w/api.php"
UA = "PersonalPreferenceCardKit/1.0 (card-art fetch script)"
THUMB_W = 1280
DELAY = 1.5

# Ambiguous or nicknamed entries -> exact article title
TITLES = {
    "Drake": "Drake (musician)",
    "Prince": "Prince (musician)",
    "Mozart": "Wolfgang Amadeus Mozart",
    "Beethoven": "Ludwig van Beethoven",
    "Kate Middleton": "Catherine, Princess of Wales",
    "King Charles III": "Charles III",
    "Queen Elizabeth II": "Elizabeth II",
    "Princess Diana": "Diana, Princess of Wales",
    "Mister Rogers": "Fred Rogers",
    "Alex Ovechkin": "Alexander Ovechkin",
    "Céline Dion": "Celine Dion",
}

def get(s, url, **kw):
    """GET with back-off on 429/5xx, honouring Retry-After."""
    wait = 15
    for attempt in range(7):
        r = s.get(url, timeout=120, **kw)
        if r.status_code in (429, 500, 502, 503, 504):
            ra = r.headers.get("Retry-After")
            pause = int(ra) if ra and ra.isdigit() else wait
            print(f"   {r.status_code}; waiting {pause}s", flush=True)
            time.sleep(pause)
            wait = min(wait * 2, 120)
            continue
        r.raise_for_status()
        return r
    r.raise_for_status()
    return r

def main():
    people_file, rawdir, meta_file = sys.argv[1:4]
    only = set(sys.argv[4:])
    os.makedirs(rawdir, exist_ok=True)
    meta = {}
    if os.path.exists(meta_file):
        meta = json.load(open(meta_file, encoding="utf-8"))
    s = requests.Session()
    s.headers["User-Agent"] = UA
    for line in open(people_file, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        name, fname = line.split("|")
        fid = fname.rsplit(".", 1)[0]
        if only and fid not in only:
            continue
        if fid in meta and meta[fid].get("raw") and os.path.exists(os.path.join(rawdir, meta[fid]["raw"])):
            continue
        title = TITLES.get(name, name)
        rec = {"id": fid, "name": name, "query": title}
        try:
            r = get(s, API, params={
                "action": "query", "format": "json", "formatversion": 2,
                "titles": title, "redirects": 1,
                "prop": "pageimages|description",
                "piprop": "original|thumbnail|name", "pithumbsize": THUMB_W,
                "maxlag": 5,
            })
            page = r.json()["query"]["pages"][0]
            rec["title"] = page.get("title")
            rec["description"] = page.get("description")
            rec["pageimage"] = page.get("pageimage")
            orig = page.get("original") or {}
            thumb = page.get("thumbnail") or {}
            rec["orig_w"], rec["orig_h"] = orig.get("width"), orig.get("height")
            rec["orig_url"] = orig.get("source")
            url = thumb.get("source") or orig.get("source")
            if not url:
                rec["error"] = "no page image"
                print(f"{fid} {name}: NO IMAGE ({page.get('title')})")
                meta[fid] = rec
                continue
            rec["url"] = url
            ext = os.path.splitext(urllib.parse.urlparse(url).path)[1].lower() or ".jpg"
            if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".tif", ".tiff"):
                ext = ".jpg"
            raw = fid + ext
            d = get(s, url)
            with open(os.path.join(rawdir, raw), "wb") as f:
                f.write(d.content)
            rec["raw"] = raw
            print(f"{fid} {name}: {rec['title']} <- {rec['pageimage']} ({thumb.get('width')}x{thumb.get('height')}, orig {rec['orig_w']}x{rec['orig_h']})")
        except Exception as e:
            rec["error"] = repr(e)
            print(f"{fid} {name}: ERROR {e!r}")
        meta[fid] = rec
        json.dump(meta, open(meta_file, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        time.sleep(DELAY)
    json.dump(meta, open(meta_file, "w", encoding="utf-8"), indent=1, ensure_ascii=False)

main()
