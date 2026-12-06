# Personal Preference: a modern card set

A home-made set of 400 new cards for [Personal Preference](https://en.wikipedia.org/wiki/Personal_Preference),
the 1987 board game by Donal Carlston in which one player secretly ranks four
cards from favourite to least favourite and everyone else guesses the order.
This set keeps the four categories, the corner symbols and the card size of
the 1987 game and replaces the subjects with present-day ones. It is meant to
be played with a copy of the game you already own.

Every face is labelled in French at the top and in English at the bottom.

## The cards

| Category | Code | Corner symbol | Cards |
|---|---|---|---|
| Food & Drink | FD | circle | 100 |
| Potpourri | PO | triangle | 100 |
| Activities | AC | diamond | 100 |
| People | PE | half circle | 100 |

Each card has a different subject on each side, so 400 cards give 800 faces.
A face is named by category, card number and side: `FD-001-A` is the front
of Food & Drink card 1 and `FD-001-B` is its back. A face shows one to three
illustrations in a coloured panel, or, on the People cards, a photograph of
the person.

The illustrations are Google's Noto Emoji set plus 63 drawings made for this
set. The 200 People faces are portraits from Wikimedia Commons, cropped to
the card frame and credited one by one (see Photographs below).

## What is in this folder

| File or folder | What it is |
|---|---|
| `cards.csv` | The card list: one row per face, with its English and French labels and its artwork |
| `build_cards.py` | Turns the list into print-ready images |
| `tgc_upload.py` | Uploads a build to The Game Crafter and sets up the decks there (see below) |
| `notmpc_xml.py` | Writes the order files that NotMPC's "Import XML" button reads (see below) |
| `art/` | 670 illustrations used on the cards |
| `photos/` | The 200 People photographs, credited in `photos/PHOTO-CREDITS.md`. Add your own picture here to replace any illustration |
| `fonts/`, `licenses/`, `CREDITS.md` | The typeface, and the licences for the typeface, the artwork and the photographs |
| `photo-tools/` | The scripts that found, chose and cropped the People photographs, with the data they produced |
| `output/` | Where builds land. Not kept in the repository: about 150 MB per card size, and rebuilt in a minute |

## Build

Needs Python 3.9 or newer and the Pillow library.

```
pip install pillow
python build_cards.py
```

The cards are written to `output/exact_60x87mm/`, in one folder per category,
each with a `fronts` and a `backs` folder, together with `PRINT-SPECS.txt`
and a `proof_sheets.pdf` that shows every card. A full build takes a minute
or two.

## Card size

The default is the size of the 1987 cards, 60 x 87 mm, with 3 mm of bleed.
Print services sell fixed sizes, so the kit can re-fit the layout:

| Command | Finished card | Image size |
|---|---|---|
| `python build_cards.py` | 60 x 87 mm (the originals) | 780 x 1098 px |
| `python build_cards.py --preset us-game` | 55.9 x 87.1 mm | 735 x 1104 px |
| `python build_cards.py --preset bridge` | 57.15 x 88.9 mm | 750 x 1125 px |
| `python build_cards.py --preset poker` | 63.5 x 88.9 mm | 825 x 1125 px |
| `python build_cards.py --size 58x89 --bleed 3` | any size, in mm | |

Two printers have presets drawn on their own templates: see Printing at The
Game Crafter and Printing at NotMPC below.

Check the printer's own template for the size you order. If it asks for
different pixel dimensions, set `--size` and `--bleed` to match it.

Other options: `--only FD-001,PE-014` builds just those cards (add `--out` to
keep a partial build apart from a full one, since the proof sheets are
rewritten each time), `--pdf` also writes one print PDF per category (pages
alternate front, back), `--paper "#F3F1E7"` tints the card background, and
`--dpi 600` doubles the resolution.

## Changing a card

Each face is one row of `cards.csv`. The `id` is category, card number and
side, as above.

- **Wording.** Edit the `english` and `french` columns. Labels re-fit
  themselves, on up to three lines.
- **Artwork.** The `art` column names one to three files from `art/`, joined
  with `+`, for example `pizza` or `avocado+bread`. The first one is drawn
  largest. Prefix with `row:`, `eq:` or `stack:` to change the arrangement, and
  add `@mint` (or sky, butter, peach, pink, lavender, aqua, lime, periwinkle,
  sand) to choose the panel colour.
- **Your own picture.** Save an image in `photos/` named after the face, for
  example `photos/PE-014-A.jpg`. It fills the frame in place of the
  illustration. Use a portrait image at least 400 x 560 px.
- **A new card.** Add two rows, an `-A` and a `-B`, with the next free number.

Open `cards.csv` in a spreadsheet if you like, and save it as CSV UTF-8 so
the French accents survive.

## Printing

- Every image already includes the bleed. Upload the files as they are. All
  type and symbols sit at least 3 mm inside the trim line.
- The `fronts` and `backs` folders line up one to one when sorted by name,
  and both sides read the same way up.
- Order double-sided printing with a different image on every back.
- Each category is 100 cards, so it can be ordered as its own deck.
- The print-ready sets are not kept in the repository. Build the size you
  need, and if you want to share one, zip its `output/<size>/` folder and
  attach it to a GitHub release.

## Printing at The Game Crafter

[The Game Crafter](https://www.thegamecrafter.com) prints single copies of card
decks. Its decks come in fixed sizes and none is 60 x 87 mm, so choose the
nearest:

| Command | Its deck | Finished card | Next to the 1987 card |
|---|---|---|---|
| `python build_cards.py --preset tgc-us-game` | US Game Deck | 56 x 87 mm | 4 mm narrower, same height |
| `python build_cards.py --preset tgc-bridge` | Bridge Deck | 57.15 x 88.9 mm | 2.9 mm narrower, 1.9 mm taller |
| `python build_cards.py --preset tgc-euro-poker` | Euro Poker Deck | 63 x 88 mm | 3 mm wider, 1 mm taller |
| `python build_cards.py --preset tgc-poker` | Poker Deck | 63.5 x 88.9 mm | 3.5 mm wider, 1.9 mm taller |

These builds are drawn on The Game Crafter's own templates (750 x 1125 px, or
825 x 1125 px for the two poker sizes) with all type and symbols inside its
safe zone. The US Game Deck is the only one that is no bigger than the 1987
card in either direction, so it fits wherever the original cards fit.

The set is 800 images on 400 cards, each card with its own back.
`tgc_upload.py` sends them through The Game Crafter's API and sets them up in
your account as one game with a deck per category.

1. **Get an API key.** Log in at thegamecrafter.com, open your account
   preferences, answer "Yes" to being a developer and save. Request a key on
   the API Keys tab that appears. It is free.
2. **Give the script your sign-in.** Either set the environment variables
   `TGC_API_KEY_ID`, `TGC_USERNAME` and `TGC_PASSWORD`, or put those three as
   `NAME=value` lines in a file named `tgc.env` in this folder (git ignores
   it), or do neither and type them when the script asks.
3. **Build, check, upload.**

```
python build_cards.py --preset tgc-us-game
python tgc_upload.py --dry-run
python tgc_upload.py --only FD-001
python tgc_upload.py
```

The dry run signs in, compares the build with your account and reports what
an upload would do, without changing anything. `--only FD-001` uploads a
single card, so you can look at it on the site before sending the rest. The
full upload is about 1,200 requests, paced to stay under the API's limit of
240 a minute; allow ten to twenty minutes.

- **It can be stopped and run again.** It carries on where it left off, and a
  second run of a finished upload changes nothing. After you edit a card and
  rebuild, the same command sends only the images that changed and points
  their cards at them. It never deletes anything from your account.
- **Other sizes.** Add `--preset tgc-bridge` (or another from the table) to
  both commands. Keep each size in its own game with `--game "Another name"`.
- **Designer.** The Game Crafter files every game under a "designer", a
  publishing name on your account. If you have none, or several, the script
  says so and `--designer "Name"` settles it.
- **Proofing.** The Game Crafter asks you to mark every image as proofed
  before a game is ordered. Check the cards in `proof_sheets.pdf` and a few
  on the site, then run `python tgc_upload.py --mark-proofed` to tick all 800
  at once instead of one by one.
- **Ordering.** The script orders nothing and does not publish the game. Open
  the game on the site (the script prints its address) and add it to your
  cart. Leave it unpublished: the photographs and the game's name are fine
  for a copy you print for yourself, not for one sold in the shop (see
  Photographs and Licences below).

## Printing at NotMPC

[NotMPC](https://notmpc.com) prints in the United States, in one card size:
poker, 63.5 x 88.9 mm. That is 3.5 mm wider and 1.9 mm taller than the 1987
card, so check that the cards still fit where you keep them.

```
python build_cards.py --preset notmpc-poker
```

builds the set on NotMPC's template (822 x 1122 px), with all type and
symbols inside its safe-area line. Its card maker, "Build your deck", takes
the images in two ways.

**By hand.** Set the deck to 100 cards and borderless. Upload the 100 files
of a category's `fronts` folder, press "Fill empty cards from tray", then do
the same on the back with the `backs` folder. Images are placed in the order
they were uploaded, so check in "Review deck" that card 1 shows the first
file on both sides.

**With "Import XML".** One file fills a deck, every card with its own front
and back in the right place. The XML holds no pictures, only the web address
of each one, and NotMPC downloads them. So the build has to be on the web
first.

1. **Publish the build folder**, `output/notmpc-poker_63.5x88.9mm`, anywhere
   that serves its files to everyone without a sign-in. If this repository is
   public on GitHub, a branch that holds the four category folders will do;
   its address is `https://raw.githubusercontent.com/<you>/<repository>/<branch>/`.
2. **Write the order files**, giving that address:

   ```
   python notmpc_xml.py --base-url https://raw.githubusercontent.com/<you>/<repository>/<branch>/ --check
   ```

   This writes four files into the build folder, one deck of 100 cards per
   category. `--check` downloads every image from its address and compares it
   with the build, so a missing upload shows now and not at NotMPC.
3. **Import.** At NotMPC, sign in, open "Build your deck", choose borderless,
   press "Import XML" and pick one file. Look through "Review deck", then add
   the deck to the cart. Repeat for the other three.

Try it first with two cards: `--only PE-001,PE-002` writes a small order
file. Leave the published folder online until the cards have been printed.

## Photographs

The People photographs were fetched from Wikipedia and Wikimedia Commons by
the scripts in `photo-tools/`: look up each person's article, take its lead
image or a larger uncropped original from Commons, detect the face and crop
to the card panel at 900 x 1266 px. Every photo is credited with its author,
licence and source link in `photos/PHOTO-CREDITS.md`; `photos/SOURCES.csv`
has the same data as a table. `photo-tools/README.md` describes the scripts.

The photos are a mix of public domain, CC0, Creative Commons Attribution
(CC BY), Attribution-ShareAlike (CC BY-SA) and UK Open Government Licence
images. All of them allow printing for private use. If you pass the files on
or publish the cards, keep the credits with them; the CC BY-SA ones also
require that any altered version be shared under the same licence. Pictures of
living people carry personality rights as well, which are separate from the
photo's copyright and matter only if the cards are sold or used in
advertising.

## Licences

- Illustrations: Noto Emoji, Apache License 2.0; the 63 drawings whose names
  start with `x-` are free to use.
- Typeface: Fredoka, SIL Open Font License 1.1.
- Photographs: per file, see above.
- The licence texts and full credits are in `CREDITS.md` and `licenses/`.

The game, its name and the card layout belong to the game's publisher. This
set is a home-made add-on for a copy you own.
