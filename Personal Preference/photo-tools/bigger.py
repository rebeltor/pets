"""Find a higher-resolution source for weak entries.
Usage: python -I bigger.py meta.json rawdir canddir id [id...]
 1. If the article's original image is larger than what we downloaded, fetch it.
 2. Else look at the Commons file page for the file it was cropped from and fetch that.
 3. Else run a Commons search and save thumbnails of the top hits for manual choice."""
import sys; sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import json, os, re, sys, time, urllib.parse
import requests

COMMONS = "https://commons.wikimedia.org/w/api.php"
UA = "PersonalPreferenceCardKit/1.0 (card-art fetch script)"
MAXW = 2400

def get(s, url, **kw):
    wait = 15
    for attempt in range(7):
        try:
            r = s.get(url, timeout=120, **kw)
        except requests.exceptions.ConnectionError as e:
            print(f"   connection dropped ({e.__class__.__name__}); retrying in 10s", flush=True)
            time.sleep(10); continue
        if r.status_code in (429, 500, 502, 503, 504):
            ra = r.headers.get("Retry-After")
            pause = int(ra) if ra and ra.isdigit() else wait
            print(f"   {r.status_code}; waiting {pause}s", flush=True)
            time.sleep(pause); wait = min(wait * 2, 120); continue
        r.raise_for_status(); return r
    r.raise_for_status(); return r

def imageinfo(s, filename, width=MAXW):
    r = get(s, COMMONS, params={"action": "query", "format": "json", "formatversion": 2, "titles": "File:" + filename,
                                "prop": "imageinfo", "iiprop": "url|size|mime", "iiurlwidth": width, "redirects": 1})
    pages = r.json()["query"]["pages"]
    if not pages or "imageinfo" not in pages[0]:
        return None
    ii = pages[0]["imageinfo"][0]
    ii["title"] = pages[0]["title"]
    return ii

def wikitext(s, filename):
    r = get(s, COMMONS, params={"action": "query", "format": "json", "formatversion": 2, "titles": "File:" + filename,
                                "prop": "revisions", "rvprop": "content", "rvslots": "main", "redirects": 1})
    pages = r.json()["query"]["pages"]
    try:
        return pages[0]["revisions"][0]["slots"]["main"]["content"]
    except (KeyError, IndexError):
        return ""

def download(s, url, rawdir, fid, tag):
    ext = os.path.splitext(urllib.parse.urlparse(url).path)[1].lower() or ".jpg"
    if ext not in (".jpg", ".jpeg", ".png", ".webp"):
        ext = ".jpg"
    raw = f"{fid}-{tag}{ext}"
    d = get(s, url)
    open(os.path.join(rawdir, raw), "wb").write(d.content)
    return raw

def main():
    meta_file, rawdir, canddir = sys.argv[1:4]
    ids = sys.argv[4:]
    os.makedirs(canddir, exist_ok=True)
    meta = json.load(open(meta_file, encoding="utf-8"))
    s = requests.Session(); s.headers["User-Agent"] = UA
    from PIL import Image
    for fid in ids:
        rec = meta[fid]
        cur_w = Image.open(os.path.join(rawdir, rec["raw"])).width if rec.get("raw") else 0
        name, fname = rec["name"], rec.get("pageimage")
        print(f"== {fid} {name} ({fname}, have {cur_w}px, orig {rec.get('orig_w')})")
        done = False
        try:
            step(s, rec, fid, name, fname, cur_w, rawdir, canddir, done)
        except Exception as e:
            print(f"   FAILED: {e!r}")
        json.dump(meta, open(meta_file, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        time.sleep(1.5)

def step(s, rec, fid, name, fname, cur_w, rawdir, canddir, done):
    if True:
        # 1. bigger original of the same file
        if fname and rec.get("orig_w") and rec["orig_w"] > cur_w * 1.2:
            ii = imageinfo(s, fname)
            if ii:
                url = ii.get("thumburl") if ii["width"] > MAXW else ii["url"]
                rec["raw"] = download(s, url, rawdir, fid, "orig"); rec["source_note"] = "full-size original"
                print("   fetched original", ii["width"], "x", ii["height"]); done = True
        # 2. parent file this one was cropped from
        if not done and fname:
            wt = wikitext(s, fname)
            cands = re.findall(r"([^\[\]\|\{\}\n=<>]+?\.(?:jpe?g|png|tiff?))", wt, flags=re.I)
            cands = [re.sub(r"^\s*(?:File|Image)\s*:\s*", "", c, flags=re.I).strip().replace("_", " ") for c in cands]
            cands = [c for c in dict.fromkeys(cands) if "/" not in c and "http" not in c.lower() and 5 < len(c) < 120
                     and len(c.split()) < 12 and c.lower() != fname.replace("_", " ").lower()]
            print("   parent candidates:", cands[:5])
            best = None
            for c in cands[:5]:
                ii = imageinfo(s, c)
                time.sleep(1)
                if ii and ii.get("mime", "").startswith("image/") and ii["width"] >= 1.5 * cur_w and (not best or ii["width"] > best["width"]):
                    best = ii
            if best:
                url = best.get("thumburl") if best["width"] > MAXW else best["url"]
                rec["raw"] = download(s, url, rawdir, fid, "parent")
                rec["pageimage"] = best["title"].replace("File:", "").replace(" ", "_"); rec["url"] = url
                rec["orig_w"], rec["orig_h"] = best["width"], best["height"]; rec["source_note"] = "uncropped parent file"
                print("   fetched parent", rec["pageimage"], best["width"], "x", best["height"]); done = True
        # 3. commons search -> candidate thumbnails
        if not done and rec.get("candidates"):
            print("   keeping earlier search candidates"); done = True
        if not done:
            r = get(s, COMMONS, params={"action": "query", "format": "json", "formatversion": 2, "generator": "search",
                                        "gsrsearch": f'"{name}" filetype:bitmap', "gsrnamespace": 6, "gsrlimit": 12,
                                        "prop": "imageinfo", "iiprop": "url|size|mime", "iiurlwidth": 300})
            pages = r.json().get("query", {}).get("pages", [])
            pages = [p for p in pages if p.get("imageinfo") and p["imageinfo"][0]["width"] >= 600 and p["imageinfo"][0]["height"] >= p["imageinfo"][0]["width"] * 0.8]
            pages.sort(key=lambda p: p.get("index", 0))
            cl = []
            for i, p in enumerate(pages[:8]):
                ii = p["imageinfo"][0]
                try:
                    t = download(s, ii["thumburl"], canddir, fid, f"c{i}")
                except Exception as e:
                    print("   cand fail", e); continue
                cl.append({"i": i, "thumb": t, "file": p["title"].replace("File:", ""), "w": ii["width"], "h": ii["height"]})
                time.sleep(0.8)
            rec["candidates"] = cl
            print("   candidates:", len(cl))
            for c in cl:
                print(f"     c{c['i']} {c['w']}x{c['h']} {c['file']}")

if __name__ == "__main__":
    main()
