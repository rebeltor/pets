"""Fetch licence/author metadata from Commons for every photo. Usage: python -I licenses.py meta.json licenses.json"""
import sys; sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import json, re, time, html, os
import requests
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bigger import get, UA, COMMONS

FIELDS = ["Artist", "Credit", "LicenseShortName", "License", "LicenseUrl", "UsageTerms", "AttributionRequired",
          "Copyrighted", "Restrictions", "Attribution", "DateTimeOriginal", "Permission"]

def clean(s):
    s = re.sub(r"<br\s*/?>", "; ", s or "")
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()

def main():
    meta_file, out = sys.argv[1:3]
    meta = json.load(open(meta_file, encoding="utf-8"))
    s = requests.Session(); s.headers["User-Agent"] = UA
    want = {fid: "File:" + r["pageimage"].replace("_", " ") for fid, r in meta.items() if r.get("pageimage")}
    result = {}
    items = sorted(want.items())
    for i in range(0, len(items), 25):
        chunk = items[i:i + 25]
        r = get(s, COMMONS, params={"action": "query", "format": "json", "formatversion": 2,
                                    "titles": "|".join(t for _, t in chunk), "prop": "imageinfo",
                                    "iiprop": "extmetadata|url|size", "iiextmetadatafilter": "|".join(FIELDS), "redirects": 1})
        q = r.json()["query"]
        norm = {n["from"]: n["to"] for n in q.get("normalized", [])}
        redir = {n["from"]: n["to"] for n in q.get("redirects", [])}
        pages = {p["title"]: p for p in q["pages"]}
        for fid, title in chunk:
            t = norm.get(title, title); t = redir.get(t, t)
            p = pages.get(t)
            if not p or "imageinfo" not in p:
                result[fid] = {"file": title, "error": "no imageinfo"}; print(fid, "MISSING", title); continue
            ii = p["imageinfo"][0]; em = ii.get("extmetadata", {})
            rec = {"file": t[5:], "page": ii.get("descriptionurl"), "width": ii.get("width"), "height": ii.get("height")}
            for f in FIELDS:
                if f in em:
                    rec[f] = clean(em[f]["value"])
            result[fid] = rec
            print(fid, meta[fid]["name"], "|", rec.get("LicenseShortName"), "|", rec.get("Artist", "")[:60])
        time.sleep(2)
    json.dump(result, open(out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("saved", len(result))

main()
