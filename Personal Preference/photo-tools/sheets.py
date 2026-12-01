"""Contact sheets of the finished photos. Usage: python -I sheets.py photodir meta.json sheetdir"""
import sys; sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import json, os, sys
from PIL import Image, ImageDraw, ImageFont

photodir, meta_file, sheetdir = sys.argv[1:4]
os.makedirs(sheetdir, exist_ok=True)
meta = json.load(open(meta_file, encoding="utf-8"))
ids = sorted(meta)
COLS, ROWS = 8, 5
TW, TH = 180, 253
PAD, CAP = 8, 30
try:
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 15)
except Exception:
    font = ImageFont.load_default()
per = COLS * ROWS
for s in range(0, len(ids), per):
    chunk = ids[s:s + per]
    sheet = Image.new("RGB", (COLS * (TW + PAD) + PAD, ROWS * (TH + CAP + PAD) + PAD), (40, 40, 40))
    d = ImageDraw.Draw(sheet)
    for i, fid in enumerate(chunk):
        x = PAD + (i % COLS) * (TW + PAD)
        y = PAD + (i // COLS) * (TH + CAP + PAD)
        p = os.path.join(photodir, fid + ".jpg")
        if os.path.exists(p):
            sheet.paste(Image.open(p).resize((TW, TH), Image.LANCZOS), (x, y))
        else:
            d.rectangle([x, y, x + TW, y + TH], fill=(120, 30, 30))
        d.text((x, y + TH + 2), f"{fid[3:]} {meta[fid]['name']}"[:24], fill=(255, 255, 255), font=font)
    n = s // per + 1
    sheet.save(os.path.join(sheetdir, f"sheet{n}.png"))
    print("sheet", n, chunk[0], "-", chunk[-1])
