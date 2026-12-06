#!/usr/bin/env python3
"""
Personal Preference - order files for NotMPC's "Import XML"
===========================================================

NotMPC (notmpc.com) prints poker-size cards. Its card maker, "Build your deck",
has an "Import XML" button that fills a whole deck in one go. The XML holds no
pictures: it lists, card by card, the web address of the front and of the back,
and NotMPC downloads them. So the build has to be on the web before the import:

    python build_cards.py --preset notmpc-poker
    ... put the build folder, output/notmpc-poker_63.5x88.9mm, on the web ...
    python notmpc_xml.py --base-url https://example.org/cards/
    python notmpc_xml.py --base-url https://example.org/cards/ --check

--base-url is the address of that folder, so that
<base-url>/1_Food-and-Drink_circle/fronts/FD-001-A.png opens the first image.
The script writes one XML per category, a deck of 100 cards each, into the
build folder. --check also downloads every image from its address and compares
it with the built file, so a missing or stale upload shows before NotMPC meets
it. --only FD-001,FD-002 writes a small deck for a first try.

At NotMPC: Build your deck, set the deck to borderless, Import XML, choose one
file. It needs nothing beyond Python and the build.

What NotMPC's importer reads (from its page script, December 2026): an <order>
with <details><quantity>, then <fronts> and <backs>, each a list of <card>
holding <id> (an http or https address, or a Google Drive file id), <slots>
(positions in the deck, counted from 0) and <name>. At most 612 cards and 4 MB.
"""
import argparse
import concurrent.futures
import hashlib
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import build_cards as bc
from tgc_upload import Stop, chosen_cards, local_images, say

HERE = os.path.dirname(os.path.abspath(__file__))

PRESET = "notmpc-poker"
MAX_CARDS = 612          # the most cards NotMPC's importer takes in one deck
MAX_URL = 2048           # the longest address it takes
MAX_XML = 4 * 1024 * 1024


def image_url(base, root, path):
    """The web address of a built image, given the address the build folder is published at."""
    relative = os.path.relpath(path, root).replace(os.sep, "/")
    return base + urllib.parse.quote(relative)


def checked_base(text):
    """--base-url as NotMPC will accept it, ending in a slash."""
    base = text.strip()
    parts = urllib.parse.urlsplit(base)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise Stop("--base-url has to be a web address starting with https:// (or http://).")
    if parts.username or parts.password:
        raise Stop("--base-url must not carry a user name or password: NotMPC refuses such addresses.")
    if parts.query or parts.fragment:
        raise Stop("--base-url has to be a plain folder address, without ? or # parts.")
    return base if base.endswith("/") else base + "/"


def deck_xml(card_ids, urls):
    """The order file for one deck: card_ids in deck order, urls {face id: address}."""
    order = ET.Element("order")
    ET.SubElement(ET.SubElement(order, "details"), "quantity").text = str(len(card_ids))
    for group, side in (("fronts", "A"), ("backs", "B")):
        faces = ET.SubElement(order, group)
        for slot, cid in enumerate(card_ids):
            card = ET.SubElement(faces, "card")
            ET.SubElement(card, "id").text = urls[f"{cid}-{side}"]
            ET.SubElement(card, "slots").text = str(slot)
            ET.SubElement(card, "name").text = f"{cid}-{side}.png"
    ET.indent(order)
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(order, encoding="utf-8") + b"\n"


def fetch_sha1(url):
    request = urllib.request.Request(url, headers={"User-Agent": "notmpc_xml.py"})
    with urllib.request.urlopen(request, timeout=60) as reply:
        return hashlib.sha1(reply.read()).hexdigest()


def check_online(images, urls):
    """Download every image and compare it with the built file. Returns the list of faults."""
    def one(face_id):
        try:
            return face_id, None if fetch_sha1(urls[face_id]) == images[face_id][1] else "is not the image that was built"
        except urllib.error.HTTPError as err:
            return face_id, f"HTTP {err.code}"
        except (OSError, ValueError) as err:
            return face_id, str(getattr(err, "reason", err))

    faults, done = [], 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for face_id, fault in pool.map(one, sorted(images)):
            done += 1
            if fault:
                faults.append(f"{face_id}: {fault} ({urls[face_id]})")
            if done % 200 == 0:
                say(f"  {done}/{len(images)} images checked")
    return faults


def run(a):
    card_w, card_h, size = bc.NOTMPC_DECKS[PRESET]
    root = bc.output_root(a.out, PRESET, card_w, card_h)
    base = checked_base(a.base_url)
    cards, all_ids = chosen_cards(a.cards, a.only)
    images = local_images(root, cards, size, PRESET)
    urls = {face_id: image_url(base, root, path) for face_id, (path, _sha1) in images.items()}
    longest = max(urls.values(), key=len)
    if len(longest) > MAX_URL:
        raise Stop(f"The image addresses come out longer than the {MAX_URL} characters NotMPC accepts: use a shorter --base-url.")

    written = []
    for code, (name, _symbol, folder) in bc.CATEGORIES.items():
        ids = [cid for cid in cards if cards[cid] == code]
        if not ids:
            continue
        if len(ids) > MAX_CARDS:
            raise Stop(f"{name} has {len(ids)} cards and a NotMPC deck holds {MAX_CARDS} at most.")
        whole = len(ids) == sum(1 for cid in all_ids if cid[:2] == code)
        part = "" if whole else f"-{len(ids)}-card{'s' if len(ids) != 1 else ''}"
        path = os.path.join(root, f"notmpc-{folder}{part}.xml")
        data = deck_xml(ids, urls)
        if len(data) > MAX_XML:
            raise Stop(f"The order file for {name} comes out larger than the 4 MB NotMPC accepts.")
        with open(path, "wb") as fh:
            fh.write(data)
        written.append((name, len(ids), path, urls[ids[0] + "-A"]))

    say(f"{len(cards)} cards, {len(images)} images of {size[0]} x {size[1]} px, to be fetched from {base}")
    for name, count, path, _first in written:
        say(f"  {name}: {count} card{'s' if count != 1 else ''} -> {path}")

    if a.check:
        say(f"Downloading all {len(images)} images to compare them with the build ...")
        faults = check_online(images, urls)
        if faults:
            say(f"\n{len(faults)} of {len(images)} images are not right at that address:")
            for line in faults[:20]:
                say(f"  - {line}")
            if len(faults) > 20:
                say(f"  ... and {len(faults) - 20} more")
            say("Publish the build folder again, or correct --base-url, before importing at NotMPC.")
            return 1
        say(f"Checked: all {len(images)} images are online and match the build.")
    else:
        say(f"First image: {written[0][3]}")
        say("Open that address in a browser to see that it shows the card, or run this again with --check.")
    say("At notmpc.com: Build your deck, choose Borderless, then Import XML with one file per deck.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Write NotMPC \"Import XML\" order files for a notmpc-poker build.")
    ap.add_argument("--base-url", required=True,
                    help="web address the build folder is published at; NotMPC downloads the images from there")
    ap.add_argument("--only", default="", help="comma-separated categories or cards, e.g. FD or FD-001,FD-002")
    ap.add_argument("--check", action="store_true", help="download every image and compare it with the build")
    ap.add_argument("--cards", default=os.path.join(HERE, "cards.csv"))
    ap.add_argument("--out", default=os.path.join(HERE, "output"), help="where build_cards.py wrote its builds")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
    try:
        return run(a)
    except Stop as err:
        say(f"\n{err}")
    except KeyboardInterrupt:
        say("\nStopped.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
