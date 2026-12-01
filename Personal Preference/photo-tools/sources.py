"""Write photos/SOURCES.csv crediting the Wikimedia Commons file behind each photo. Usage: python -I sources.py meta.json out.csv"""
import sys; sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import csv, json, urllib.parse
meta_file, out = sys.argv[1:3]
meta = json.load(open(meta_file, encoding="utf-8"))
with open(out, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["id", "person", "wikipedia_article", "commons_file", "commons_page", "note"])
    for fid, r in sorted(meta.items()):
        fn = r.get("pageimage") or ""
        page = "https://commons.wikimedia.org/wiki/File:" + urllib.parse.quote(fn) if fn else ""
        w.writerow([fid, r["name"], r.get("title") or "", fn.replace("_", " "), page, r.get("source_note") or ""])
print("wrote", out, len(meta))
