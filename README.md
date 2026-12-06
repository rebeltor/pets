# Print files for NotMPC

This branch holds the 800 card faces of the Personal Preference modern card
set, built on NotMPC's poker card template (63.5 x 88.9 mm, 822 x 1122 px), and
nothing else. It exists so that NotMPC's "Import XML" can download them. The
`notmpc-*.xml` files are the order files to import, one deck of 100 cards each.

The files are made by `build_cards.py --preset notmpc-poker` and
`notmpc_xml.py` on the main branch; see "Printing at NotMPC" in the README
there. The branch can be deleted once the cards have been printed.

The People cards show photographs from Wikimedia Commons. Their authors and
licences are listed card by card in `PHOTO-CREDITS.md`.
