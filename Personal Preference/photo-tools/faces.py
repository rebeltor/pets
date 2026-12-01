"""Draw numbered face boxes on a raw image. Usage: python -I faces.py meta.json rawdir modeldir outdir id [id...]"""
import sys; sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import json, os
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageOps
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from crop import detect
meta_file, rawdir, modeldir, outdir = sys.argv[1:5]
meta = json.load(open(meta_file, encoding="utf-8"))
font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 28)
for fid in sys.argv[5:]:
    im = ImageOps.exif_transpose(Image.open(os.path.join(rawdir, meta[fid]["raw"]))).convert("RGB")
    faces = detect(cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR), modeldir)
    d = ImageDraw.Draw(im)
    for i, (x, y, w, h, sc, src) in enumerate(faces):
        d.rectangle([x, y, x + w, y + h], outline=(255, 255, 0), width=max(3, im.width // 300))
        d.text((x, max(0, y - 34)), str(i), fill=(255, 255, 0), font=font)
    im.thumbnail((1400, 1000))
    im.save(os.path.join(outdir, f"faces-{fid}.png"))
    print(fid, meta[fid]["name"], [(i, round(w)) for i, (x, y, w, h, sc, src) in enumerate(faces)])
