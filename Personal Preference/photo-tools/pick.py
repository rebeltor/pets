"""Adopt a search candidate as the source: python -I pick.py meta.json rawdir id cN [id cN ...]"""
import sys; sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import json, os, time, urllib.parse, requests
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bigger import get, imageinfo, download, UA, MAXW
meta_file, rawdir = sys.argv[1:3]
pairs = list(zip(sys.argv[3::2], sys.argv[4::2]))
meta = json.load(open(meta_file, encoding="utf-8"))
s = requests.Session(); s.headers["User-Agent"] = UA
for fid, cn in pairs:
    r = meta[fid]
    c = next(c for c in r["candidates"] if f"c{c['i']}" == cn)
    ii = imageinfo(s, c["file"])
    url = ii.get("thumburl") if ii["width"] > MAXW else ii["url"]
    r["raw"] = download(s, url, rawdir, fid, "pick")
    r["pageimage"] = c["file"].replace(" ", "_"); r["url"] = url
    r["orig_w"], r["orig_h"] = ii["width"], ii["height"]; r["source_note"] = "chosen from Commons search"
    print(fid, r["name"], "<-", c["file"], ii["width"], "x", ii["height"])
    json.dump(meta, open(meta_file, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    time.sleep(1.5)
