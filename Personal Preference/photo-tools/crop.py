"""Crop each raw image to the card panel ratio, face centred, and save as JPG.
Usage: python -I crop.py meta.json rawdir outdir report.csv modeldir [ids...]"""
import sys; sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import csv, json, os, sys
import numpy as np
import cv2
from PIL import Image, ImageOps

RATIO = 33.66 / 47.36          # kit panel: frame minus two keylines, w/h
OUT_W = 900
OUT_H = round(OUT_W / RATIO)   # 1266
FACE_FRAC = 0.34               # face height as a fraction of the crop height
FACE_Y = 0.44                  # face centre sits this far down the crop
MIN_H = 620                    # never crop smaller than this (px) if the source allows

def detect(img_bgr, modeldir):
    h, w = img_bgr.shape[:2]
    k = min(1.0, 1024 / max(h, w))
    small = cv2.resize(img_bgr, (round(w * k), round(h * k))) if k < 1 else img_bgr
    sh, sw = small.shape[:2]
    det = cv2.FaceDetectorYN.create(os.path.join(modeldir, "face_detection_yunet_2023mar.onnx"), "", (sw, sh), 0.6, 0.3, 5000)
    det.setInputSize((sw, sh))
    _, faces = det.detect(small)
    out = []
    if faces is not None:
        for f in faces:
            x, y, fw, fh, score = f[0], f[1], f[2], f[3], f[14]
            out.append((x / k, y / k, fw / k, fh / k, float(score), "yunet"))
    if not out:
        cas = cv2.CascadeClassifier(os.path.join(modeldir, "haarcascade_frontalface_default.xml"))
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(gray)
        for (x, y, fw, fh) in cas.detectMultiScale(gray, 1.1, 6, minSize=(max(24, sw // 20), max(24, sw // 20))):
            out.append((x / k, y / k, fw / k, fh / k, 0.5, "haar"))
    out.sort(key=lambda t: -(t[2] * t[3]))
    return out

def crop_box(W, H, face):
    if face:
        fx, fy, fw, fh, _, _ = face
        cx, cy = fx + fw / 2, fy + fh / 2
        ch = max(fh / FACE_FRAC, MIN_H)
    else:
        cx, cy, ch = W / 2, H * 0.38, H
    ch = min(ch, H, W / RATIO)
    cw = ch * RATIO
    left = min(max(cx - cw / 2, 0), W - cw)
    top = min(max(cy - FACE_Y * ch, 0), H - ch)
    return (round(left), round(top), round(left + cw), round(top + ch))

def main():
    meta_file, rawdir, outdir, report, modeldir = sys.argv[1:6]
    only = set(sys.argv[6:])
    os.makedirs(outdir, exist_ok=True)
    meta = json.load(open(meta_file, encoding="utf-8"))
    ov_file = os.path.join(os.path.dirname(os.path.abspath(meta_file)), "overrides.json")
    overrides = json.load(open(ov_file, encoding="utf-8")) if os.path.exists(ov_file) else {}
    rows = []
    for fid, rec in sorted(meta.items()):
        if only and fid not in only:
            continue
        if not rec.get("raw"):
            rows.append([fid, rec["name"], "NO IMAGE", "", "", "", "", "", ""])
            continue
        im = Image.open(os.path.join(rawdir, rec["raw"]))
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im.convert("RGBA"), mask=im.convert("RGBA").split()[3])
            im = bg
        else:
            im = im.convert("RGB")
        W, H = im.size
        faces = detect(cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR), modeldir)
        face = faces[0] if faces else None
        ov = overrides.get(fid, {})
        if "face" in ov and ov["face"] < len(faces):
            face = faces[ov["face"]]
        if "face_box" in ov:                      # x, y, w, h as fractions of the image
            bx, by, bw, bh = ov["face_box"]
            face = (bx * W, by * H, bw * W, bh * H, 1.0, "manual")
        flags = []
        if not face:
            flags.append("no-face")
        elif len(faces) > 1 and faces[1][2] * faces[1][3] >= 0.6 * faces[0][2] * faces[0][3]:
            flags.append("multi-face")
        box = crop_box(W, H, face)
        if "box" in ov:                           # l, t, r, b as fractions of the image
            l, t, r_, b = ov["box"]
            box = (round(l * W), round(t * H), round(r_ * W), round(b * H))
        cw, ch = box[2] - box[0], box[3] - box[1]
        if cw < 400:
            flags.append(f"upscaled-from-{cw}w")
        out = im.crop(box).resize((OUT_W, OUT_H), Image.LANCZOS)
        out.save(os.path.join(outdir, fid + ".jpg"), "JPEG", quality=92, optimize=True)
        rows.append([fid, rec["name"], rec.get("title"), rec.get("pageimage"), f"{W}x{H}",
                     f"{len(faces)}:{face[5] if face else ''}", f"{cw}x{ch}@{box[0]},{box[1]}", " ".join(flags), rec.get("url")])
        print(fid, rec["name"], f"{W}x{H}", "faces", len(faces), "crop", f"{cw}x{ch}", " ".join(flags))
    with open(report, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "name", "article", "file", "source_px", "faces", "crop", "flags", "url"])
        w.writerows(rows)

if __name__ == "__main__":
    main()
