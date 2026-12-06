#!/usr/bin/env python3
"""
Personal Preference - upload a card set to The Game Crafter
===========================================================

Sends the images of a tgc-* build to your account at thegamecrafter.com through its
API and sets them up there as a game: one deck per category, every card with its own
front and back. It orders nothing and it does not publish the game.

    python build_cards.py --preset tgc-us-game   # build the images first
    python tgc_upload.py --dry-run               # check everything; changes nothing at The Game Crafter
    python tgc_upload.py --only FD-001           # try it with one card
    python tgc_upload.py                         # upload the lot (about 800 images)
    python tgc_upload.py --mark-proofed          # ... and tick every image as proofed

Needs Python 3.9+ and what build_cards.py needs; nothing else.

Signing in
----------
The Game Crafter's API signs in with your username, your password and an API key id.
The key is free: log in at thegamecrafter.com, open your account preferences, answer
"Yes" to being a developer and save, then request a key on the API Keys tab that appears.

Give the three values in any of these ways:
* environment variables TGC_API_KEY_ID, TGC_USERNAME and TGC_PASSWORD;
* a file named tgc.env next to this script with those three as NAME=value lines
  (git ignores it; delete it when you are done);
* nothing at all: the script then asks for them and keeps none of it.

Running it again
----------------
The upload can be stopped and started again at any point; it carries on where it left
off. What was sent is noted in tgc-upload.json inside the build folder, and what your
account holds is read back at each start. After a card is changed and rebuilt, the same
command sends just the images that differ and points their cards at them. It never
deletes anything from your account.
"""
import argparse
import getpass
import hashlib
import http.client
import json
import os
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

import build_cards as bc

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = "https://www.thegamecrafter.com"
GAME_NAME = "Personal Preference - Modern Cards"
ENV_FILE = "tgc.env"
MANIFEST = "tgc-upload.json"
KEYS = {"TGC_API_KEY_ID": "API key id", "TGC_USERNAME": "Username", "TGC_PASSWORD": "Password"}
PACE = 0.3                         # seconds between requests; the API allows 240 a minute
PAGE = 100                         # the most a list request returns at once
TRIES = 6
GONE = (404, 440)                  # the API's "no such object" codes
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class Stop(Exception):
    """Something the person running the script has to sort out; the message says what."""


class ApiError(Exception):
    def __init__(self, code, message, data=None):
        super().__init__(message)
        self.code, self.message, self.data = code, message, data

    def __str__(self):
        about = f" ({self.data})" if self.data not in (None, "") else ""
        return f"{self.message}{about} [code {self.code}]"


def say(text=""):
    print(text, flush=True)


# ----------------------------------------------------------------------------
# The API
# ----------------------------------------------------------------------------
def multipart(fields, upload=None):
    """Form fields, and one file if given, encoded the way `curl -F` sends them."""
    boundary = uuid.uuid4().hex
    parts = []
    for key, value in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode("utf-8"))
    if upload:
        field, filename, data = upload
        head = (f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
                "Content-Type: image/png\r\n\r\n")
        parts.append(head.encode("utf-8") + data + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode("ascii"))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class Api:
    """The few calls this script makes, paced to the API's rate limit and retried when a
    request gets no clear answer."""

    def __init__(self, base, pace=PACE, tries=TRIES, timeout=120):
        self.base = base.rstrip("/")
        self.pace, self.tries, self.timeout = pace, tries, timeout
        self.session_id = None
        self._login = None
        self._last = 0.0

    def _send(self, method, path, fields, upload):
        wait = self._last + self.pace - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()
        fields = {k: v for k, v in (fields or {}).items() if v is not None}
        if self.session_id:
            fields.setdefault("session_id", self.session_id)
        url, body = self.base + path, None
        headers = {"Accept": "application/json", "User-Agent": "personal-preference-card-uploader"}
        if method in ("GET", "DELETE"):
            if fields:
                url += "?" + urllib.parse.urlencode(fields)
        else:
            body, headers["Content-Type"] = multipart(fields, upload)
        request = urllib.request.Request(url, data=body, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as reply:
                status, raw = reply.status, reply.read()
        except urllib.error.HTTPError as err:          # the API answers errors with JSON too
            status, raw = err.code, err.read()
        try:
            doc = json.loads(raw.decode("utf-8"))
        except ValueError:
            doc = None
        if isinstance(doc, dict) and isinstance(doc.get("error"), dict):
            err = doc["error"]
            raise ApiError(int(err.get("code") or status), err.get("message") or "error", err.get("data"))
        if not isinstance(doc, dict) or "result" not in doc:
            raise ApiError(status if status >= 400 else 502, f"The Game Crafter gave an unreadable answer (HTTP {status})")
        return doc["result"]

    def call(self, method, path, fields=None, upload=None, recheck=None):
        """One request. `recheck` is for requests that create something: when one gets no
        clear answer it may still have gone through, so before asking again recheck() looks
        for the thing and returns it if it is there."""
        pause, renewed = 2.0, False
        attempt = 0
        while True:
            attempt += 1
            try:
                return self._send(method, path, fields, upload)
            except ApiError as err:
                if err.code == 451 and self._login and not renewed:     # session expired
                    renewed = True
                    self.login(*self._login)
                    continue
                if err.code in (429, 452):                              # asked to slow down
                    wait, why = 30.0, "The Game Crafter asked for a pause"
                elif err.code >= 500:
                    wait, why = pause, f"server error {err.code}"
                else:
                    raise
                problem = err
            except (OSError, http.client.HTTPException) as err:         # no connection, timeout, cut off
                wait, why, problem = pause, f"no answer ({err.__class__.__name__})", err
            if attempt >= self.tries:
                raise problem
            say(f"    {why}; trying again in {wait:g} s")
            time.sleep(wait)
            pause = min(pause * 2, 60.0)
            if recheck:
                found = recheck()
                if found is not None:
                    return found

    def pages(self, path, fields=None):
        """Every item of a list, however many pages it runs to."""
        page = 1
        while True:
            result = self.call("GET", path, dict(fields or {}, _items_per_page=PAGE, _page_number=page))
            items = result.get("items") or []
            yield from items
            total = int((result.get("paging") or {}).get("total_pages") or 0)
            if not items or (page >= total if total else len(items) < PAGE):
                return
            page += 1

    def fetch(self, kind, object_id):
        """The object with this id, or None when there is none."""
        if not object_id:
            return None
        try:
            return self.call("GET", f"/{kind}/{urllib.parse.quote(str(object_id), safe='')}")
        except ApiError as err:
            if err.code in GONE:
                return None
            raise

    def login(self, api_key_id, username, password):
        self.session_id = None
        session = self.call("POST", "/session", {"api_key_id": api_key_id, "username": username, "password": password})
        self.session_id, self._login = session["id"], (api_key_id, username, password)
        return session

    def logout(self):
        if self.session_id:
            try:
                self._send("DELETE", f"/session/{self.session_id}", None, None)
            except (ApiError, OSError, http.client.HTTPException):
                pass
            self.session_id = None


# ----------------------------------------------------------------------------
# What is on this computer
# ----------------------------------------------------------------------------
def read_env_file(path):
    values = {}
    with open(path, encoding="utf-8-sig") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                values[key.strip()] = value
    return values


def ask_password(label):
    """A password from a hidden prompt. Some Windows console windows cannot paste into one:
    Ctrl+V then arrives as a control character, not the clipboard. Say so rather than send it."""
    for _ in range(3):
        value = getpass.getpass(f"  {label}: ")
        if not any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
            return value
        say("    That did not arrive as typed text. This window cannot paste into a hidden prompt with Ctrl+V:\n"
            "    paste with a right-click instead, type it, or put the sign-in in " + ENV_FILE + ".")
    return ""


def credentials():
    """(api key id, username, password) from the environment, tgc.env or the keyboard; None if incomplete."""
    found = {key: os.environ.get(key, "").strip() for key in KEYS}
    path = os.path.join(HERE, ENV_FILE)
    if os.path.exists(path):
        for key, value in read_env_file(path).items():
            if key in found and not found[key]:
                found[key] = value
    if not all(found.values()) and sys.stdin.isatty():
        say("Sign in to The Game Crafter (nothing you type is kept):")
        for key, label in KEYS.items():
            if not found[key]:
                found[key] = ask_password(label) if key == "TGC_PASSWORD" else input(f"  {label}: ").strip()
    return tuple(found[key] for key in KEYS) if all(found.values()) else None


def chosen_cards(cards_csv, only):
    """({card id: category}, every card id in the list) for the cards asked for; ids look like FD-001."""
    faces = bc.read_cards(cards_csv)
    sides = {}
    for face in faces:
        sides.setdefault(face["id"][:-2], set()).add(face["id"][-1])
    lopsided = sorted(cid for cid, ab in sides.items() if ab != {"A", "B"})
    if lopsided:
        raise Stop(f"These cards do not have exactly an -A and a -B row in the card list: {', '.join(lopsided[:8])}")
    wanted = {part.strip().upper() for part in only.split(",") if part.strip()}
    unknown = sorted(w for w in wanted if w not in bc.CATEGORIES and w not in sides)
    if unknown:
        raise Stop(f"--only names cards or categories that are not in the card list: {', '.join(unknown)}")
    picked = {cid: cid[:2] for cid in sorted(sides) if not wanted or cid in wanted or cid[:2] in wanted}
    if not picked:
        raise Stop("No cards to upload.")
    return picked, set(sides)


def local_images(root, cards, size, preset):
    """{face id: (path, sha1)} for both sides of each card, checked against the template size."""
    images, missing, wrong = {}, [], []
    for cid in cards:
        for side in ("A", "B"):
            face_id = f"{cid}-{side}"
            path = bc.face_path(root, face_id)
            if not os.path.exists(path):
                missing.append(face_id)
                continue
            with open(path, "rb") as fh:
                data = fh.read()
            if data[:8] != PNG_MAGIC or struct.unpack(">II", data[16:24]) != tuple(size):
                wrong.append(face_id)
            images[face_id] = (path, hashlib.sha1(data).hexdigest())
    build = f"python build_cards.py --preset {preset}"
    if missing:
        raise Stop(f"{len(missing)} images are not built yet (the first is {missing[0]}). Build them with:\n    {build}")
    if wrong:
        raise Stop(f"{len(wrong)} images are not {size[0]} x {size[1]} px PNGs (the first is {wrong[0]}). Rebuild with:\n    {build}")
    return images


def load_manifest(path, forget):
    blank = {"user_id": None, "game_id": None, "folders": {}, "decks": {}, "files": {}}
    if forget or not os.path.exists(path):
        return blank
    with open(path, encoding="utf-8") as fh:
        return {**blank, **json.load(fh)}


def save_manifest(path, manifest):
    with open(path + ".part", "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1, sort_keys=True)
    os.replace(path + ".part", path)


# ----------------------------------------------------------------------------
# What is at The Game Crafter
# ----------------------------------------------------------------------------
def check_template(api, identity, size):
    """Ask the public product list what size this deck's images must be."""
    try:
        product = api.call("GET", f"/tgc/products/{identity}")
    except ApiError as err:
        if err.code not in GONE:
            raise
        raise Stop(f"The Game Crafter does not list a deck called {identity}: {err}")
    listed = product.get("size")
    if isinstance(listed, dict):
        listed = "x".join(str(v) for v in listed.get("pixels", []))
    if listed != f"{size[0]}x{size[1]}":
        raise Stop(f"The Game Crafter lists {listed} px for its {product.get('name', identity)}, "
                   f"and this build is {size[0]}x{size[1]} px. Nothing was uploaded.")
    return product.get("name", identity)


def why_refused(api, key_id):
    """The API refuses a sign-in the same way whichever of the three values is wrong. A key
    can be looked up without signing in, though, which settles that one."""
    try:
        key = api.fetch("apikey", key_id)
        owner = api.fetch("user", key.get("user_id")) if key else None
    except (ApiError, OSError, http.client.HTTPException):
        return ""
    if not key:
        return ("\nThere is no API key with the id you gave. Copy the key's ID, not its private key, from "
                f"{SITE}/account/apikeys")
    whose = f' on the account shown as "{owner["display_name"]}"' if owner and owner.get("display_name") else ""
    return (f'\nThe API key id is right: it is your key "{key.get("name")}"{whose}. So it was the username or the '
            "password that was refused.\nUse that account's username, and check the password by signing in with it at "
            f"{SITE}")


def named(items, name):
    return next((item for item in items if item.get("name") == name), None)


def pick_designer(api, user_id, wanted, dry):
    """Every game belongs to a "designer" (a publishing name) on the account."""
    mine = list(api.pages(f"/user/{user_id}/designers"))
    if wanted:
        match = next((d for d in mine if (d.get("name") or "").strip().lower() == wanted.strip().lower()), None)
        if match or dry:
            return match
        return api.call("POST", "/designer", {"name": wanted, "user_id": user_id},
                        recheck=lambda: named(api.pages(f"/user/{user_id}/designers"), wanted))
    if len(mine) == 1:
        return mine[0]
    if not mine:
        raise Stop('Your account has no designer yet, the name its games go under. '
                   'Add --designer "A name of your choice" and it is made for you.')
    names = ", ".join(f'"{d.get("name")}"' for d in mine)
    raise Stop(f"Your account has several designers: {names}. Say which with --designer.")


def find_game(api, designer_id, name, manifest):
    game = api.fetch("game", manifest.get("game_id"))
    if game and game.get("designer_id") == designer_id:
        return game
    return named(api.pages(f"/designer/{designer_id}/games"), name)


def find_folder(api, parent_id, name, known_id=None):
    folder = api.fetch("folder", known_id)
    if folder and folder.get("parent_id") == parent_id:
        return folder
    return named(api.pages(f"/folder/{parent_id}/folders"), name)


def ensure_folder(api, user_id, parent, name, known_id, dry):
    if parent is None:                                  # dry run, and the folder above is not there yet
        return None
    folder = find_folder(api, parent["id"], name, known_id)
    if folder or dry:
        return folder
    return api.call("POST", "/folder", {"name": name, "user_id": user_id, "parent_id": parent["id"]},
                    recheck=lambda: find_folder(api, parent["id"], name))


def find_deck(api, game, name, identity, known_id):
    deck = api.fetch("deck", known_id)
    if not deck or deck.get("game_id") != game["id"]:
        deck = named(api.pages(f"/game/{game['id']}/decks"), name)
    if deck and deck.get("identity") != identity:
        raise Stop(f'The game already has a deck "{name}" of another size ({deck.get("identity")}). '
                   "Give this size its own game with --game.")
    return deck


def cards_in(api, deck):
    by_name = {}
    for card in api.pages(f"/deck/{deck['id']}/cards"):
        by_name.setdefault(card.get("name"), []).append(card)
    return by_name


def differs(card, want):
    return any(str(card.get(key)) != str(value) for key, value in want.items())


# ----------------------------------------------------------------------------
# The upload
# ----------------------------------------------------------------------------
def upload_images(api, code, images, folder, manifest, manifest_path, dry, tally):
    """Make sure every image of one category is in its folder; fills manifest["files"]."""
    def listed():
        return list(api.pages(f"/folder/{folder['id']}/files")) if folder else []

    def twin_of(face_id, sha1, files):
        return next((f for f in files if f.get("name") == face_id + ".png" and f.get("sha1_digest") == sha1), None)

    remote = listed()
    remote_ids = {f["id"] for f in remote}
    todo = []
    for face_id in sorted(images):
        path, sha1 = images[face_id]
        known = manifest["files"].get(face_id)
        if known and known["sha1"] == sha1 and (known["id"] in remote_ids or api.fetch("file", known["id"])):
            tally["images in place"] += 1
            continue
        twin = twin_of(face_id, sha1, remote)
        if twin:                                        # sent on an earlier run that left no note
            manifest["files"][face_id] = {"sha1": sha1, "id": twin["id"]}
            tally["images in place"] += 1
            continue
        if known and known["sha1"] != sha1:
            tally["images replaced"] += 1
        manifest["files"].pop(face_id, None)
        todo.append(face_id)
    if dry:
        tally["images to upload"] += len(todo)
        return
    save_manifest(manifest_path, manifest)
    for n, face_id in enumerate(todo, 1):
        path, sha1 = images[face_id]
        with open(path, "rb") as fh:
            data = fh.read()
        name = face_id + ".png"
        sent = api.call("POST", "/file", {"name": name, "folder_id": folder["id"]}, upload=("file", name, data),
                        recheck=lambda: twin_of(face_id, sha1, listed()))
        manifest["files"][face_id] = {"sha1": sha1, "id": sent["id"]}
        save_manifest(manifest_path, manifest)
        tally["images uploaded"] += 1
        if n % 25 == 0 or n == len(todo):
            say(f"    {code}: {n}/{len(todo)} images sent")


def sync_cards(api, deck, card_ids, manifest, proofed, dry, tally):
    """Make one card per id in the deck, each pointing at its own front and back image."""
    have = cards_in(api, deck) if deck else {}
    for cid in card_ids:
        front, back = (manifest["files"].get(f"{cid}-{side}") for side in ("A", "B"))
        want = {"face_id": front and front["id"], "back_id": back and back["id"], "back_from": "Card"}
        if proofed:
            want.update(has_proofed_face=1, has_proofed_back=1)
        old = have.get(cid)
        if old and not differs(old[0], want):
            tally["cards in place"] += 1
        elif dry:
            tally["cards to change" if old else "cards to make"] += 1
        elif old:
            api.call("PUT", f"/card/{old[0]['id']}", want)
            tally["cards changed"] += 1
        else:
            api.call("POST", "/card", dict(want, name=cid, deck_id=deck["id"], quantity=1),
                     recheck=lambda cid=cid: (cards_in(api, deck).get(cid) or [None])[0])
            tally["cards made"] += 1


def check_deck(api, deck, code, card_ids, all_ids, manifest, proofed):
    """Read the deck back and compare it with what was meant to be there."""
    have = cards_in(api, deck)
    faults = []
    for cid in card_ids:
        got = have.get(cid, [])
        want = {"face_id": manifest["files"][f"{cid}-A"]["id"], "back_id": manifest["files"][f"{cid}-B"]["id"], "back_from": "Card"}
        if len(got) != 1:
            faults.append(f"{cid}: the deck holds {len(got)} cards of this name, not 1")
        elif differs(got[0], want):
            faults.append(f"{cid}: does not show the images that were sent for it")
        elif proofed and not (int(got[0].get("has_proofed_face") or 0) and int(got[0].get("has_proofed_back") or 0)):
            faults.append(f"{cid}: is not marked as proofed")
    strangers = sorted(str(name) for name in have if name not in all_ids)
    if strangers:
        faults.append(f"{code}: the deck also holds cards that are not in the card list: {', '.join(strangers[:8])}")
    return faults


def run(a):
    card_w, card_h, size, identity, deck_kind = bc.TGC_DECKS[a.preset]
    root = bc.output_root(a.out, a.preset, card_w, card_h)
    cards, all_ids = chosen_cards(a.cards, a.only)
    images = local_images(root, cards, size, a.preset)
    codes = [code for code in bc.CATEGORIES if code in set(cards.values())]
    say(f"{len(cards)} cards, {len(images)} images, {size[0]} x {size[1]} px, from {root}")

    api = Api(a.api)
    deck_kind = check_template(api, identity, size)
    say(f"The Game Crafter's {deck_kind} takes {size[0]} x {size[1]} px images: these fit.")

    login = credentials()
    if not login:
        if a.dry_run:
            say(f"No sign-in details found, so your account was not looked at. A first upload would send "
                f"{len(images)} images and make {len(cards)} cards in {len(codes)} deck{'s' if len(codes) != 1 else ''}.")
            return 0
        raise Stop("Sign-in details are missing: set " + ", ".join(KEYS) + f", or put them in {ENV_FILE}. "
                   "See the top of this file.")
    try:
        session = api.login(*login)
    except ApiError as err:
        raise Stop(f"The Game Crafter did not accept the sign-in: {err}" + why_refused(api, login[0]))
    try:
        return upload(a, api, session["user_id"], root, cards, all_ids, images, codes, identity, deck_kind)
    finally:
        api.logout()


def upload(a, api, user_id, root, cards, all_ids, images, codes, identity, deck_kind):
    dry = a.dry_run
    manifest_path = os.path.join(root, MANIFEST)
    manifest = load_manifest(manifest_path, a.forget)
    if manifest["user_id"] not in (None, user_id):
        raise Stop("This build was uploaded to a different Game Crafter account before. "
                   "Add --forget to start again for this account.")
    manifest["user_id"] = user_id
    user = api.call("GET", f"/user/{user_id}")
    say(f"Signed in as {user.get('username') or user.get('display_name') or user_id}.")
    tally = {key: 0 for key in ("images in place", "images uploaded", "images to upload", "images replaced",
                                "cards in place", "cards made", "cards changed", "cards to make", "cards to change")}
    would = []                                          # what a dry run found missing

    designer = pick_designer(api, user_id, a.designer, dry)
    if not designer:
        would.append(f'make the designer "{a.designer}"')
    game = find_game(api, designer["id"], a.game, manifest) if designer else None
    if not game and not dry:
        game = api.call("POST", "/game", {"name": a.game, "designer_id": designer["id"]},
                        recheck=lambda: named(api.pages(f"/designer/{designer['id']}/games"), a.game))
        say(f'Made the game "{game.get("name")}".')
    elif game:
        say(f'Using your game "{game.get("name")}".')
    else:
        would.append(f'make the game "{a.game}"')
    if game:
        manifest["game_id"] = game["id"]

    if not user.get("root_folder_id"):
        raise Stop("The Game Crafter did not show this account's file folder, so there is nowhere to upload to. "
                   "Check that the API key belongs to this account.")
    root_folder = {"id": user["root_folder_id"]}
    top = ensure_folder(api, user_id, root_folder, f"{a.game} ({deck_kind})", manifest["folders"].get("top"), dry)
    if top:
        manifest["folders"]["top"] = top["id"]

    decks = {}
    for code in codes:
        name = bc.CATEGORIES[code][0]
        ids = [cid for cid in cards if cards[cid] == code]
        say(f"{name}: {len(ids)} cards")
        folder = ensure_folder(api, user_id, top, name, manifest["folders"].get(code), dry)
        if folder:
            manifest["folders"][code] = folder["id"]
        upload_images(api, code, {f: images[f] for f in images if f[:2] == code}, folder, manifest, manifest_path, dry, tally)

        deck = find_deck(api, game, name, identity, manifest["decks"].get(code)) if game else None
        if not deck and not dry:
            deck = api.call("POST", "/deck", {"name": name, "game_id": game["id"], "identity": identity, "quantity": 1},
                            recheck=lambda: named(api.pages(f"/game/{game['id']}/decks"), name))
        if deck:
            manifest["decks"][code] = deck["id"]
            decks[code] = deck
        else:
            would.append(f'make the deck "{name}"')
        if not dry:
            save_manifest(manifest_path, manifest)
        sync_cards(api, deck, ids, manifest, a.mark_proofed, dry, tally)

    if dry:
        say()
        say("Dry run: nothing was changed at The Game Crafter. A real run would:")
        for line in would:
            say(f"  - {line}")
        say(f"  - upload {tally['images to upload']} images ({tally['images in place']} are there already)")
        say(f"  - make {tally['cards to make']} cards and change {tally['cards to change']} ({tally['cards in place']} are right already)")
        return 0

    say("Reading the decks back to check them ...")
    faults = []
    for code, deck in decks.items():
        ids = [cid for cid in cards if cards[cid] == code]
        faults += check_deck(api, deck, code, ids, all_ids, manifest, a.mark_proofed)
        if a.mark_proofed:                              # a deck takes a back from its first card; tick that too
            fresh = api.fetch("deck", deck["id"]) or {}
            if fresh.get("back_id") and not int(fresh.get("has_proofed_back") or 0):
                api.call("PUT", f"/deck/{deck['id']}", {"has_proofed_back": 1})
    say()
    say(f"Images: {tally['images uploaded']} uploaded now, {tally['images in place']} already there.")
    if tally["images replaced"]:
        say(f"        {tally['images replaced']} of them replace an older version, which is still in your files at The Game Crafter.")
    say(f"Cards:  {tally['cards made']} made, {tally['cards changed']} changed, {tally['cards in place']} already right, "
        f"in {len(decks)} deck{'s' if len(decks) != 1 else ''}.")
    link = game.get("edit_uri") or game.get("view_uri") or f"/make/games/{game['id']}"
    say(f"Game:   {urllib.parse.urljoin(SITE, link)}")
    if faults:
        say()
        say(f"{len(faults)} things do not look right at The Game Crafter:")
        for line in faults[:40]:
            say(f"  - {line}")
        return 1
    say(f"Checked: all {len(cards)} cards are in their decks with their own front and back.")
    if not a.mark_proofed:
        say("The Game Crafter wants every image proofed before it prints a game: do that on its site, "
            "or run this again with --mark-proofed once you are happy with the proof sheets.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Upload a tgc-* build of the card set to The Game Crafter.")
    ap.add_argument("--preset", choices=sorted(bc.TGC_DECKS), default="tgc-us-game",
                    help="which build to upload (default tgc-us-game); build it first with build_cards.py")
    ap.add_argument("--game", default=GAME_NAME, help=f'name of the game to fill (default "{GAME_NAME}"); made if it is not there')
    ap.add_argument("--designer", help="the designer on your account to put the game under; needed only if you have none or several")
    ap.add_argument("--only", default="", help="comma-separated categories or cards, e.g. FD or FD-001,PE-014")
    ap.add_argument("--dry-run", action="store_true", help="look, compare and report; change nothing at The Game Crafter")
    ap.add_argument("--mark-proofed", action="store_true", help="tick every card image as proofed, so the game can be ordered")
    ap.add_argument("--forget", action="store_true", help="ignore the notes of earlier uploads of this build")
    ap.add_argument("--cards", default=os.path.join(HERE, "cards.csv"))
    ap.add_argument("--out", default=os.path.join(HERE, "output"), help="where build_cards.py wrote its builds")
    ap.add_argument("--api", default=SITE + "/api", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
    try:
        return run(a)
    except Stop as err:
        say(f"\n{err}")
    except ApiError as err:
        say(f"\nThe Game Crafter refused a request: {err}\nNothing is lost: run the same command again to carry on.")
    except (OSError, http.client.HTTPException) as err:
        say(f"\nCould not reach The Game Crafter: {err}\nRun the same command again to carry on.")
    except KeyboardInterrupt:
        say("\nStopped. Run the same command again to carry on where it left off.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
