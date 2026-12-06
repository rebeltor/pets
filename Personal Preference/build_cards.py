#!/usr/bin/env python3
"""
Personal Preference - modern card set builder
=============================================

Reads cards.csv and writes print-ready card faces (PNG with bleed), plus
proof sheets and, on request, print PDFs.

    python build_cards.py                        # 60 x 87 mm, the 1987 card size
    python build_cards.py --preset us-game       # 55.9 x 87.1 mm stock size
    python build_cards.py --preset poker         # 63.5 x 88.9 mm stock size
    python build_cards.py --size 58x89 --bleed 3 # any other size, in mm
    python build_cards.py --preset tgc-us-game   # The Game Crafter's US Game Deck template
    python build_cards.py --preset notmpc-poker  # NotMPC's poker card template
    python build_cards.py --only FD-001,PE-014   # just these cards
    python build_cards.py --pdf                  # also write one print PDF per category
    python build_cards.py --paper "#F3F1E7"      # tint the card stock colour

Needs Python 3.9+ and Pillow (pip install pillow). --pdf uses reportlab if
it is installed (pip install reportlab) and Pillow's PDF writer otherwise.

Changing a card
---------------
Every face is one row of cards.csv: id, category, english, french, art.
The id is CATEGORY-NUMBER-SIDE; A is the front of the card and B the back.

* Wording: edit the english / french columns. Labels re-fit themselves.
* Artwork: the art column names one to three files from the art/ folder
  joined with "+", e.g.  pizza   or   avocado+bread . Optional extras:
      row:a+b+c    side by side          eq:a+b    equal sizes
      stack:a+b    one above the other   a~        mirror that piece
      a+b@mint     force the panel colour (sky, mint, butter, peach, pink,
                   lavender, aqua, lime, periwinkle, sand)
* Your own picture: put an image in photos/ named after the face, e.g.
  photos/PE-014-A.jpg . It is cropped to fill the frame and replaces the
  illustration on that face.
"""
import argparse
import colorsys
import csv
import hashlib
import math
import os
import struct
import sys
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))

# ----------------------------------------------------------------------------
# Geometry in millimetres, measured from the 1987 originals (60 x 87 mm card)
# ----------------------------------------------------------------------------
BASE_W, BASE_H = 60.0, 87.0
FRAME_W, FRAME_H = 36.6, 50.3      # outer edge of the outer keyline
FRAME_R = 5.7                      # its corner radius
LINE = 0.35                        # keyline weight
LINE_PITCH = 1.12                  # outer keyline edge -> inner keyline edge
SYM_Y = 8.9                        # symbol centre from the top / bottom edge
SYM_EDGE = 3.6                     # outermost point of a symbol from the side edge
TEXT_Y = 9.2                       # label block centre from the top / bottom edge
LABEL_GAP = 2.6                    # clear space between a label line and the corner symbols
LABEL_MAX_W = 38.5                 # a label never runs wider than this
PT = 25.4 / 72.0                   # one point in mm

INK = (0, 0, 0)
DIAMOND_INK = (84, 84, 84)         # the originals print the diamond as a grey screen

CATEGORIES = {
    #  code: (name, corner symbol, output folder)
    "FD": ("Food & Drink", "circle", "1_Food-and-Drink_circle"),
    "PO": ("Potpourri", "triangle", "2_Potpourri_triangle"),
    "AC": ("Activities", "diamond", "3_Activities_diamond"),
    "PE": ("People", "half", "4_People_half-circle"),
}

PRESETS = {
    #  name: (card width mm, card height mm, bleed mm)
    "exact": (60.0, 87.0, 3.0),         # the 1987 card; custom-cut size
    "us-game": (55.9, 87.1, 3.175),     # "US game" stock size, 2.2 x 3.43 in
    "poker": (63.5, 88.9, 3.175),       # poker stock size, 2.5 x 3.5 in
    "bridge": (57.15, 88.9, 3.175),     # bridge stock size, 2.25 x 3.5 in
}

# The Game Crafter's decks. Its templates are a fixed canvas with the finished card centred
# on it, so the bleed is whatever is left over and is not the same across as down. Sizes are
# the ones its product list gives (https://www.thegamecrafter.com/api/tgc/products).
TGC_DECKS = {
    #  preset: (card width mm, card height mm, template px, deck name in its API, its own name)
    "tgc-us-game": (56.0, 87.0, (750, 1125), "USGameDeck", "US Game Deck"),
    "tgc-bridge": (57.15, 88.9, (750, 1125), "BridgeDeck", "Bridge Deck"),
    "tgc-euro-poker": (63.0, 88.0, (825, 1125), "EuroPokerDeck", "Euro Poker Deck"),
    "tgc-poker": (63.5, 88.9, (825, 1125), "PokerDeck", "Poker Deck"),
}
TGC_SAFE = 3.175                   # its safe zone starts 1/8 in inside the cut line

# NotMPC (notmpc.com) prints one size, the poker card, and its card maker lays every image over
# this template: 2.74 x 3.74 in, cut to 2.5 x 3.5 in.
NOTMPC_DECKS = {
    #  preset: (card width mm, card height mm, template px)
    "notmpc-poker": (63.5, 88.9, (822, 1122)),
}
NOTMPC_SAFE = 2.54                 # its safe area starts 0.1 in inside the cut line

TEMPLATE_DPI = 300                 # the resolution both printers' templates are drawn at

FONT_PATH = os.path.join(HERE, "fonts", "Fredoka-Card.ttf")
ART_DIR = os.path.join(HERE, "art")
PHOTO_DIR = os.path.join(HERE, "photos")

# Soft panel colours. One is chosen per face to contrast with the artwork.
PANELS = {
    "sky": (207, 232, 247),
    "mint": (205, 239, 217),
    "butter": (252, 240, 186),
    "peach": (252, 219, 195),
    "pink": (250, 213, 224),
    "lavender": (223, 215, 244),
    "aqua": (200, 238, 236),
    "lime": (228, 241, 192),
    "periwinkle": (212, 220, 247),
    "sand": (240, 229, 208),
}

# Words a line should not end on; a soft penalty only.
WEAK_END = {
    "a", "an", "the", "of", "to", "in", "on", "at", "and", "or", "for", "with", "your", "by",
    "à", "au", "aux", "de", "du", "des", "le", "la", "les", "un", "une", "et", "ou", "en",
    "sur", "dans", "pour", "avec", "son", "sa", "ses", "qui", "se", "ne",
}

MAX_PT = {1: 14.5, 2: 13.5, 3: 10.0}
LEADING = 1.06
CAP = 0.70                         # cap height of the card typeface, in em


def stable_hash(text):
    return int(hashlib.md5(text.encode("utf-8")).hexdigest()[:8], 16)


# ----------------------------------------------------------------------------
# Text
# ----------------------------------------------------------------------------
def _layout_engine():
    try:
        from PIL import features
        if features.check("raqm"):
            return ImageFont.Layout.RAQM
        return ImageFont.Layout.BASIC
    except Exception:
        return None


_LAYOUT = _layout_engine()


@lru_cache(maxsize=512)
def font_px(px):
    if _LAYOUT is not None:
        return ImageFont.truetype(FONT_PATH, px, layout_engine=_LAYOUT)
    return ImageFont.truetype(FONT_PATH, px)


@lru_cache(maxsize=20000)
def text_width_em(text):
    return font_px(400).getlength(text) / 400.0


def split_options(words, n):
    """All ways to break `words` into exactly n consecutive lines."""
    if n == 1:
        yield [" ".join(words)]
        return
    for i in range(1, len(words) - n + 2):
        head = " ".join(words[:i])
        for rest in split_options(words[i:], n - 1):
            yield [head] + rest


def symbol_reach(kind, dy0, dy1):
    """How far a corner symbol reaches in from the side edge (mm) between two heights
    measured from the label centre. Keeps each label line clear of the symbols."""
    off = TEXT_Y - SYM_Y
    lo, hi = sorted((dy0 + off, dy1 + off))
    near = 0.0 if lo <= 0 <= hi else min(abs(lo), abs(hi))
    if kind == "circle":
        r = 3.5
        return SYM_EDGE + r + math.sqrt(r * r - near * near) if near < r else 0.0
    if kind == "diamond":
        r = 4.6
        return SYM_EDGE + 2 * r - near if near < r else 0.0
    if kind == "triangle":
        return SYM_EDGE + 8.0 if near < 4.15 else 0.0
    if kind == "half":
        return SYM_EDGE + 5.0 if near < 4.55 else 0.0
    return 0.0


@lru_cache(maxsize=4096)
def fit_label(text, kind):
    """Return (point size, lines): the largest setting that fits between the symbols."""
    words = text.split()
    best = None
    for n in (1, 2, 3):
        if n > len(words):
            break
        for lines in split_options(words, n):
            widths = [text_width_em(l) for l in lines]
            pt = MAX_PT[n]
            for _ in range(6):                     # line positions depend on the size
                em = pt * PT
                lead = em * LEADING
                block = em * CAP + lead * (n - 1)
                fit = pt
                for i, w in enumerate(widths):
                    base = -block / 2 + em * CAP + i * lead      # baseline, from label centre
                    reach = symbol_reach(kind, base - em * 0.78, base + em * 0.12)
                    room = min(LABEL_MAX_W, BASE_W - 2 * (reach + LABEL_GAP)) if reach else LABEL_MAX_W
                    fit = min(fit, room / (w * PT))
                if fit >= pt - 0.01:
                    break
                pt = fit
            penalty = 0.0
            for l in lines[:-1]:
                if l.split()[-1].lower() in WEAK_END:
                    penalty += 0.45
            if n > 1:
                penalty += 0.9 * (1 - min(widths) / max(widths))
            score = pt - 0.55 * (n - 1) - penalty
            if best is None or score > best[0]:
                best = (score, pt, tuple(lines))
    return best[1], best[2]


# ----------------------------------------------------------------------------
# Artwork panel
# ----------------------------------------------------------------------------
@lru_cache(maxsize=1024)
def load_art(name):
    path = os.path.join(ART_DIR, name + ".png")
    if not os.path.exists(path):
        raise FileNotFoundError(f"art/{name}.png is missing")
    im = Image.open(path).convert("RGBA")
    box = im.split()[3].getbbox()
    return im.crop(box) if box else im


@lru_cache(maxsize=1024)
def art_hue(name):
    """Dominant hue of a piece of art in degrees, or None when it is mostly neutral."""
    im = load_art(name).copy()
    im.thumbnail((40, 40))
    raw = im.tobytes()
    sx = sy = wsum = 0.0
    for i in range(0, len(raw), 4):
        r, g, b, a = raw[i], raw[i + 1], raw[i + 2], raw[i + 3]
        if a < 128:
            continue
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        if s < 0.28 or v < 0.25:
            continue
        w = s * v
        sx += math.cos(2 * math.pi * h) * w
        sy += math.sin(2 * math.pi * h) * w
        wsum += w
    if wsum < 40 or math.hypot(sx, sy) / wsum < 0.25:
        return None
    return math.degrees(math.atan2(sy, sx)) % 360


def choose_panel(names, key):
    hues = [h for h in (art_hue(n) for n in names[:2]) if h is not None]
    options = []
    for pname, rgb in PANELS.items():
        ph = colorsys.rgb_to_hsv(*[c / 255 for c in rgb])[0] * 360
        dist = min([min(abs(ph - h), 360 - abs(ph - h)) for h in hues], default=180)
        options.append((dist, pname))
    good = sorted(p for d, p in options if d >= 70)
    if len(good) < 3:
        good = sorted(p for d, p in sorted(options, reverse=True)[:4])
    return good[stable_hash(key) % len(good)]


def sticker(im, size_box, mm):
    """Scale art to fit size_box, then add a white die-cut outline and a soft shadow.
    mm = pixels per design millimetre."""
    w, h = im.size
    k = min(size_box[0] / w, size_box[1] / h)
    im = im.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
    w, h = im.size
    edge = max(2, round(0.62 * mm))            # outline width
    blur = max(1.0, 0.75 * mm)                 # shadow softness
    drop = round(0.55 * mm)
    pad = edge + round(3 * blur) + drop + 2
    canvas = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    alpha = Image.new("L", canvas.size, 0)
    alpha.paste(im.split()[3], (pad, pad))
    grown = alpha.filter(ImageFilter.GaussianBlur(edge * 0.55))
    grown = grown.point(lambda v: 255 if v > 26 else 0)
    grown = grown.filter(ImageFilter.GaussianBlur(max(0.8, mm * 0.09)))
    grown = grown.point(lambda v: max(0, min(255, int((v - 90) * 3.4))))
    shadow = ImageChops.offset(grown, 0, drop).filter(ImageFilter.GaussianBlur(blur))
    shadow = shadow.point(lambda v: int(v * 0.30))
    canvas.paste(Image.new("RGBA", canvas.size, (40, 44, 60, 255)), (0, 0), shadow)
    canvas.paste(Image.new("RGBA", canvas.size, (255, 255, 255, 255)), (0, 0), grown)
    canvas.alpha_composite(im, (pad, pad))
    return canvas


# placements: (centre x, centre y, box size) as fractions of panel width / height / width
LAYOUTS = {
    ("auto", 1): [(0.50, 0.49, 0.84)],
    ("auto", 2): [(0.43, 0.38, 0.68), (0.68, 0.75, 0.44)],
    ("auto", 3): [(0.50, 0.33, 0.62), (0.27, 0.76, 0.40), (0.73, 0.77, 0.40)],
    ("eq", 2): [(0.38, 0.33, 0.56), (0.62, 0.69, 0.56)],
    ("eq", 3): [(0.50, 0.24, 0.47), (0.31, 0.56, 0.47), (0.66, 0.79, 0.47)],
    ("stack", 2): [(0.50, 0.29, 0.58), (0.50, 0.73, 0.58)],
    ("stack", 3): [(0.50, 0.20, 0.42), (0.50, 0.50, 0.42), (0.50, 0.80, 0.42)],
    ("row", 2): [(0.33, 0.50, 0.50), (0.67, 0.50, 0.50)],
    ("row", 3): [(0.25, 0.44, 0.40), (0.52, 0.52, 0.40), (0.77, 0.60, 0.40)],
}


def parse_art(spec):
    spec = spec.strip()
    colour = None
    if "@" in spec:
        spec, colour = spec.rsplit("@", 1)
    layout = "auto"
    if ":" in spec:
        layout, spec = spec.split(":", 1)
    items = []
    for part in spec.split("+"):
        part = part.strip()
        items.append((part.rstrip("~"), part.endswith("~")))
    return layout, items, colour


def find_photo(face_id):
    for ext in (".jpg", ".jpeg", ".png", ".webp", ".JPG", ".JPEG", ".PNG"):
        p = os.path.join(PHOTO_DIR, face_id + ext)
        if os.path.exists(p):
            return p
    return None


def make_panel(face_id, spec, w, h, mm):
    """The picture inside the frame, as an RGB image w x h pixels."""
    photo = find_photo(face_id)
    if photo:
        im = Image.open(photo).convert("RGB")
        k = max(w / im.width, h / im.height)
        im = im.resize((math.ceil(im.width * k), math.ceil(im.height * k)), Image.LANCZOS)
        left, top = (im.width - w) // 2, (im.height - h) // 2
        return im.crop((left, top, left + w, top + h))

    layout, items, colour = parse_art(spec)
    colour = colour or choose_panel([n for n, _ in items], face_id)
    base = PANELS[colour]
    top = tuple(min(255, round(c + (255 - c) * 0.22)) for c in base)
    bottom = tuple(round(c * 0.965) for c in base)
    grad = Image.linear_gradient("L").resize((w, h))
    panel = Image.composite(Image.new("RGB", (w, h), bottom), Image.new("RGB", (w, h), top), grad)
    panel = panel.convert("RGBA")

    places = LAYOUTS.get((layout, len(items))) or LAYOUTS[("auto", len(items))]
    tall = 2.2 if layout == "row" else 1.08        # tall, narrow pieces may fill a row's height
    for i, ((name, flip), (cx, cy, size)) in enumerate(zip(items, places)):
        art = load_art(name)
        if flip:
            art = art.transpose(Image.FLIP_LEFT_RIGHT)
        st = sticker(art, (size * w, min(size * w * tall, 0.72 * h)), mm)
        if i > 0 and layout == "auto":
            tilt = ((stable_hash(face_id + name) % 13) - 6) * 1.2      # -7 .. +7 degrees
            st = st.rotate(tilt, resample=Image.BICUBIC, expand=True)
        panel.alpha_composite(st, (round(cx * w - st.width / 2), round(cy * h - st.height / 2)))
    return panel.convert("RGB")


# ----------------------------------------------------------------------------
# Card face
# ----------------------------------------------------------------------------
class Sheet:
    """Drawing surface for one face. Positions scale with the card's width and height;
    sizes (type, symbols, line weights) scale by the smaller of the two."""

    def __init__(self, card_w, card_h, bleed, dpi, paper, ss=2, canvas=None, min_edge=0.0):
        self.ppm = dpi / 25.4 * ss
        self.card_w = card_w
        self.min_edge = min_edge        # nothing is drawn nearer than this to the cut edge, in mm
        if canvas:                      # a printer's fixed template size; the bleed is what is left over
            self.out_px = tuple(canvas)
        else:
            self.out_px = (round((card_w + 2 * bleed) * dpi / 25.4), round((card_h + 2 * bleed) * dpi / 25.4))
        self.size = (self.out_px[0] * ss, self.out_px[1] * ss)
        self.kx, self.ky = card_w / BASE_W, card_h / BASE_H
        self.k = min(self.kx, self.ky)
        self.ox = (self.size[0] / self.ppm - card_w) / 2      # trim area is centred on the canvas
        self.oy = (self.size[1] / self.ppm - card_h) / 2
        self.paper = paper
        self.im = Image.new("RGB", self.size, paper)
        self.d = ImageDraw.Draw(self.im)

    def x(self, v):
        return (self.ox + v * self.kx) * self.ppm

    def y(self, v):
        return (self.oy + v * self.ky) * self.ppm

    def s(self, v):
        return v * self.k * self.ppm


def symbol_inset(card_w, min_edge=0.0):
    """How far the corner symbols sit in from the cut edge, in mm on the finished card. It
    scales with the card's width unless a printer's safe zone asks for more."""
    return max(SYM_EDGE * card_w / BASE_W, min_edge)


def draw_symbol(sh, kind, left, top):
    """One corner symbol. Shapes on the right-hand side are mirrored, as on the originals."""
    cy = sh.y(SYM_Y if top else BASE_H - SYM_Y)
    inset = symbol_inset(sh.card_w, sh.min_edge)
    edge = (sh.ox + (inset if left else sh.card_w - inset)) * sh.ppm
    sign = 1 if left else -1

    def inward(mm):                     # a point `mm` in from the symbol's outermost point
        return edge + sign * sh.s(mm)

    if kind == "circle":
        r, cx = sh.s(3.5), inward(3.5)
        sh.d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=INK)
    elif kind == "diamond":
        r, cx = sh.s(4.6), inward(4.6)
        sh.d.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill=DIAMOND_INK)
    elif kind == "triangle":                # points up at the top, down at the bottom (portrait card)
        half, rise, cx = sh.s(4.0), sh.s(4.15), inward(4.0)
        up = -1 if top else 1
        sh.d.polygon([(cx, cy + up * rise), (cx - half, cy - up * rise), (cx + half, cy - up * rise)], fill=INK)
    elif kind == "half":
        r, cx, flat = sh.s(4.55), inward(4.55), inward(5.0)
        box = [cx - r, cy - r, cx + r, cy + r]
        if left:
            sh.d.pieslice(box, 90, 270, fill=INK)
        else:
            sh.d.pieslice(box, 270, 90, fill=INK)
        xa, xb = sorted((cx, flat))
        sh.d.rectangle([xa - 1, cy - r, xb, cy + r], fill=INK)


def draw_label(sh, text, kind, top):
    pt, lines = fit_label(text, kind)
    em = pt * PT                                   # design mm
    font = font_px(max(4, round(sh.s(em))))
    lead = sh.s(em * LEADING)
    block = sh.s(em * CAP) + lead * (len(lines) - 1)
    centre = sh.y(TEXT_Y if top else BASE_H - TEXT_Y)
    first = centre - block / 2 + sh.s(em * CAP)
    for i, line in enumerate(lines):
        sh.d.text((sh.x(BASE_W / 2), first + i * lead), line, font=font, fill=INK, anchor="ms")


def render_face(face, card_w=BASE_W, card_h=BASE_H, bleed=3.0, dpi=300, paper=(255, 255, 255), canvas=None,
                min_edge=0.0):
    """face: dict with id, category, english, french, art. Returns the finished RGB image.
    canvas: output size in px when the printer's template fixes it; `bleed` is then not used.
    min_edge: keep the corner symbols at least this far from the cut edge, in mm."""
    symbol = CATEGORIES[face["category"]][1]
    sh = Sheet(card_w, card_h, bleed, dpi, paper, canvas=canvas, min_edge=min_edge)

    for left in (True, False):
        for top in (True, False):
            draw_symbol(sh, symbol, left, top)
    draw_label(sh, face["french"], symbol, top=True)
    draw_label(sh, face["english"], symbol, top=False)

    x0, y0 = sh.x((BASE_W - FRAME_W) / 2), sh.y((BASE_H - FRAME_H) / 2)
    x1, y1 = sh.x((BASE_W + FRAME_W) / 2), sh.y((BASE_H + FRAME_H) / 2)
    r = sh.s(FRAME_R)

    def ring(inset, fill):
        sh.d.rounded_rectangle([x0 + inset, y0 + inset, x1 - inset, y1 - inset], radius=r - inset, fill=fill)

    ring(0, INK)
    ring(sh.s(LINE), paper)
    ring(sh.s(LINE_PITCH), INK)
    q = sh.s(LINE_PITCH + LINE)
    px0, py0, px1, py1 = round(x0 + q), round(y0 + q), round(x1 - q), round(y1 - q)
    pw, ph = px1 - px0, py1 - py0
    panel = make_panel(face["id"], face["art"], pw, ph, sh.s(1.0))
    mask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, pw - 1, ph - 1], radius=r - q, fill=255)
    sh.im.paste(panel, (px0, py0), mask)

    return sh.im.resize(sh.out_px, Image.LANCZOS)


# ----------------------------------------------------------------------------
# Data and output
# ----------------------------------------------------------------------------
def read_cards(path):
    faces = []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            row = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
            if row.get("id"):
                faces.append(row)
    return faces


def printer_template(preset):
    """For a preset that is a printer's own template: (card width mm, card height mm, template px,
    its name, safe zone in mm inside the trim line, how to send the build). None for the others."""
    if preset in TGC_DECKS:
        card_w, card_h, px, _identity, deck_name = TGC_DECKS[preset]
        return card_w, card_h, px, f"The Game Crafter {deck_name}", TGC_SAFE, "upload with tgc_upload.py"
    if preset in NOTMPC_DECKS:
        card_w, card_h, px = NOTMPC_DECKS[preset]
        return card_w, card_h, px, "NotMPC poker card", NOTMPC_SAFE, "import with the files notmpc_xml.py writes"
    return None


def output_root(out, tag, card_w, card_h):
    """The folder one card size is built into, e.g. output/exact_60x87mm."""
    return os.path.join(out, f"{tag}_{card_w:g}x{card_h:g}mm")


def face_path(root, face_id):
    """.../<category folder>/fronts/FD-001-A.png or .../backs/FD-001-B.png"""
    folder = CATEGORIES[face_id[:2]][2]
    side = "fronts" if face_id.endswith("-A") else "backs"
    return os.path.join(root, folder, side, face_id + ".png")


def srgb_profile():
    try:
        from PIL import ImageCms
        profile = bytearray(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    except Exception:
        return None
    # The profile records when it was made. Pin that, so the same cards always build to the
    # same files byte for byte and tgc_upload.py can tell which images have really changed.
    profile[24:36] = struct.pack(">6H", 2000, 1, 1, 0, 0, 0)
    return bytes(profile)


def _job(args):
    face, o = args
    out = face_path(o["root"], face["id"])
    im = render_face(face, o["w"], o["h"], o["bleed"], o["dpi"], o["paper"], o["canvas"], o["min_edge"])
    kw = {"dpi": (o["dpi"], o["dpi"]), "optimize": True}
    if o["icc"]:
        kw["icc_profile"] = o["icc"]
    im.save(out, **kw)
    return face["id"]


def write_pdf(pages, path, card_w, card_h, bleed):
    """pages: image paths in print order (front, back, front, back ...).
    bleed: (at the sides, top and bottom) in mm."""
    bleed_x, bleed_y = bleed
    try:
        from reportlab.lib.units import mm
        from reportlab.pdfgen import canvas
    except Exception:
        ims = [Image.open(p).convert("RGB") for p in pages]
        ims[0].save(path, save_all=True, append_images=ims[1:], resolution=300.0, quality=95)
        return
    pw, ph = (card_w + 2 * bleed_x) * mm, (card_h + 2 * bleed_y) * mm
    c = canvas.Canvas(path, pagesize=(pw, ph), pageCompression=1)
    c.setTitle(os.path.splitext(os.path.basename(path))[0])
    for p in pages:
        c.setPageSize((pw, ph))
        try:
            c.setTrimBox((bleed_x * mm, bleed_y * mm, pw - bleed_x * mm, ph - bleed_y * mm))
            c.setBleedBox((0, 0, pw, ph))
        except Exception:
            pass
        c.drawImage(p, 0, 0, width=pw, height=ph)
        c.showPage()
    c.save()


def write_proofs(faces, root, path, pairs_per_row=4, rows=4):
    """Contact sheets: the front and back of each card side by side, with the card id."""
    order = {code: i for i, code in enumerate(CATEGORIES)}
    ids = sorted({f["id"][:-2] for f in faces}, key=lambda c: (order[c[:2]], c))
    label_font = ImageFont.truetype(FONT_PATH, 24)
    cell_w, gap, lab = 340, 14, 36
    sheets = []
    for start in range(0, len(ids), pairs_per_row * rows):
        thumbs = []
        for cid in ids[start:start + pairs_per_row * rows]:
            pair = []
            for side in ("A", "B"):
                im = Image.open(face_path(root, f"{cid}-{side}")).convert("RGB")
                pair.append(im.resize((cell_w, round(im.height * cell_w / im.width)), Image.LANCZOS))
            thumbs.append((cid, pair))
        cell_h = thumbs[0][1][0].height
        step = 2 * cell_w + 6 + gap + 8
        sheet = Image.new("RGB", (gap + pairs_per_row * step, gap + rows * (cell_h + lab + gap)), (232, 232, 228))
        d = ImageDraw.Draw(sheet)
        for i, (cid, pair) in enumerate(thumbs):
            r, c = divmod(i, pairs_per_row)
            x, y = gap + c * step, gap + r * (cell_h + lab + gap)
            sheet.paste(pair[0], (x, y))
            sheet.paste(pair[1], (x + cell_w + 6, y))
            name = CATEGORIES[cid[:2]][0]
            d.text((x + cell_w + 3, y + cell_h + 5), f"{cid}   {name}   front | back", font=label_font, fill=(70, 70, 70), anchor="ma")
        sheets.append(sheet)
    sheets[0].save(path, save_all=True, append_images=sheets[1:], resolution=150.0, quality=86)
    return sheets


def write_specs(root, card_w, card_h, bleed, dpi, px, counts, template=None, min_edge=0.0):
    """A plain-text spec sheet to hand to the printer along with the files.
    bleed: (at the sides, top and bottom) in mm. template: (the printer's name for the size, its
    safe zone in mm, how to send the build) when the build is on a printer's own template."""
    bleed_x, bleed_y = bleed
    if abs(bleed_x - bleed_y) < 0.005:
        bleed_text = f"{bleed_x:g} mm on every side"
    else:
        bleed_text = f"{bleed_x:.2f} mm at the sides, {bleed_y:.2f} mm top and bottom"
    safe = "3 mm"
    if template:
        safe = f"{math.floor(symbol_inset(card_w, min_edge) * 10) / 10:g} mm"
    lines = [
        "Personal Preference - modern card set: print specification",
        "",
        f"Finished card (trim) size : {card_w:g} x {card_h:g} mm  ({card_w / 25.4:.2f} x {card_h / 25.4:.2f} in), portrait, rounded corners",
        f"Bleed                     : {bleed_text}",
        f"Each image                : {px[0]} x {px[1]} px at {dpi} dpi = {px[0] / dpi * 25.4:g} x {px[1] / dpi * 25.4:g} mm, sRGB PNG",
        f"Safe area                 : all type and symbols sit at least {safe} inside the trim line",
        "Printing                  : double-sided, full colour both sides",
    ]
    if template:
        name, zone, how = template
        lines.append(f"Template                  : {name} (safe zone {zone:g} mm inside the trim line); {how}")
    lines += [
        "",
        "Cards",
    ]
    for code, (name, sym, folder) in CATEGORIES.items():
        if counts.get(code):
            shape = {"half": "half circle"}.get(sym, sym)
            n = counts[code]
            lines.append(f"  {folder:<26}: {n} card{'s' if n != 1 else ''} ({name}, {shape} symbol)")
    lines += [
        "",
        "Each card is two files with the same number: fronts/XX-001-A.png is the front",
        "and backs/XX-001-B.png is the back of the same card. Sorted by name, the fronts",
        "and backs folders line up one to one. Both sides read the same way up.",
        "proof_sheets.pdf shows every card, front and back, for checking only.",
    ]
    with open(os.path.join(root, "PRINT-SPECS.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def parse_colour(text):
    text = text.strip().lstrip("#")
    if len(text) != 6:
        raise argparse.ArgumentTypeError("use a hex colour such as #F3F1E7")
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build the Personal Preference modern card set.")
    ap.add_argument("--cards", default=os.path.join(HERE, "cards.csv"))
    ap.add_argument("--out", default=os.path.join(HERE, "output"))
    ap.add_argument("--preset", choices=sorted(PRESETS) + sorted(TGC_DECKS) + sorted(NOTMPC_DECKS), default="exact",
                    help="card size: exact = 60 x 87 mm (default), us-game, poker, bridge; "
                         "tgc-us-game, tgc-bridge, tgc-euro-poker, tgc-poker match The Game Crafter's templates; "
                         "notmpc-poker matches NotMPC's")
    ap.add_argument("--size", help="finished card size in mm as WIDTHxHEIGHT; overrides --preset")
    ap.add_argument("--bleed", type=float, help="bleed on every side in mm; overrides the preset")
    ap.add_argument("--dpi", type=int, default=None, help="resolution (default 300)")
    ap.add_argument("--paper", type=parse_colour, default=(255, 255, 255),
                    help="card background as a hex colour, e.g. #F3F1E7 (default white)")
    ap.add_argument("--only", default="", help="comma-separated card ids, e.g. FD-001,PE-014")
    ap.add_argument("--pdf", action="store_true", help="also write one print PDF per category")
    ap.add_argument("--no-proof", action="store_true", help="skip the proof sheets")
    ap.add_argument("--jobs", type=int, default=0, help="worker processes (default: all cores)")
    a = ap.parse_args(argv)

    canvas = template = None
    min_edge = 0.0
    tag = a.preset
    fixed = printer_template(a.preset)
    if fixed:
        if a.size or a.bleed is not None or a.dpi not in (None, TEMPLATE_DPI):
            ap.error("the tgc-* and notmpc-* presets are the printers' templates as they stand; "
                     "leave out --size, --bleed and --dpi")
        card_w, card_h, canvas = fixed[:3]
        a.dpi = TEMPLATE_DPI
        bleed = ((canvas[0] / a.dpi * 25.4 - card_w) / 2, (canvas[1] / a.dpi * 25.4 - card_h) / 2)
        template = fixed[3:]
        min_edge = SYM_EDGE             # clear of the safe-zone line the templates draw, on the narrow decks too
    else:
        a.dpi = a.dpi or 300
        card_w, card_h, bleed = PRESETS[a.preset]
        if a.size:
            card_w, card_h = (float(v) for v in a.size.lower().split("x"))
            tag = "custom"
        if a.bleed is not None:
            bleed = a.bleed
        bleed = (bleed, bleed)
    root = output_root(a.out, tag, card_w, card_h)

    faces = read_cards(a.cards)
    if a.only:
        wanted = {c.strip().upper() for c in a.only.split(",") if c.strip()}
        faces = [f for f in faces if f["id"][:-2] in wanted]
    if not faces:
        sys.exit("No cards to build.")
    for f in faces:
        os.makedirs(os.path.dirname(face_path(root, f["id"])), exist_ok=True)

    opts = {"root": root, "w": card_w, "h": card_h, "bleed": bleed[0], "dpi": a.dpi, "paper": a.paper,
            "canvas": canvas, "min_edge": min_edge, "icc": srgb_profile()}
    jobs = [(f, opts) for f in faces]
    done = 0
    if a.jobs == 1 or len(jobs) < 8:
        for j in jobs:
            _job(j)
            done += 1
    else:
        from multiprocessing import Pool
        with Pool(a.jobs or None) as pool:
            for _ in pool.imap_unordered(_job, jobs, chunksize=4):
                done += 1
                if done % 200 == 0:
                    print(f"  {done}/{len(jobs)} faces", flush=True)
    px = canvas or (round((card_w + 2 * bleed[0]) * a.dpi / 25.4), round((card_h + 2 * bleed[1]) * a.dpi / 25.4))
    if template:
        print(f"{done} faces: {card_w:g} x {card_h:g} mm, {template[0]} template = {px[0]} x {px[1]} px")
    else:
        print(f"{done} faces: {card_w:g} x {card_h:g} mm + {bleed[0]:g} mm bleed at {a.dpi} dpi = {px[0]} x {px[1]} px")
    print(f"Written to {root}")
    counts = {}
    for f in faces:
        if f["id"].endswith("-A"):
            counts[f["category"]] = counts.get(f["category"], 0) + 1
    write_specs(root, card_w, card_h, bleed, a.dpi, px, counts, template, min_edge)

    if a.pdf:
        for code, (name, _sym, folder) in CATEGORIES.items():
            ids = sorted({f["id"][:-2] for f in faces if f["category"] == code})
            if not ids:
                continue
            pages = [face_path(root, f"{cid}-{side}") for cid in ids for side in ("A", "B")]
            write_pdf(pages, os.path.join(root, folder + ".pdf"), card_w, card_h, bleed)
        print("Print PDFs written (pages alternate front, back).")
    if not a.no_proof:
        write_proofs(faces, root, os.path.join(root, "proof_sheets.pdf"))
        print("Proof sheets written.")


if __name__ == "__main__":
    main()
