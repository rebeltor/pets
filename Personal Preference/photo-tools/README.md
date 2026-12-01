# photo-tools

The scripts that made the People card photographs in `../photos/PE-*.jpg`,
and the data they produced. They are kept so a photo can be re-fetched,
re-cropped or replaced the same way.

| File | What it does |
|---|---|
| `people.txt` | The list of people, one `name\|filename` line per card face |
| `fetch.py` | Looks up each person's Wikipedia article and downloads its lead image: `python -I fetch.py people.txt raw meta.json` |
| `bigger.py` | For weak images, finds the full-size original, the uncropped parent file, or Commons search candidates |
| `pick.py` | Adopts a search candidate as the source for an entry |
| `crop.py` | Detects the face (YuNet, Haar cascade fallback) and crops to the card panel ratio 33.66:47.36, saved at 900 x 1266 px JPG |
| `overrides.json` | Per-entry overrides for `crop.py`: force a face index or a crop box |
| `sheets.py`, `faces.py` | Contact sheets for checking, and numbered face boxes for choosing an override |
| `sources.py`, `licenses.py`, `credits.py` | Read each file's licence data from Commons and write `../photos/SOURCES.csv` and `../photos/PHOTO-CREDITS.md` |
| `meta.json` | The source chosen for every face: article, Commons file, URL |
| `licenses.json`, `report.csv` | The licence data as fetched, and the crop report (source size, crop box, faces found) |
| `face_detection_yunet_2023mar.onnx`, `haarcascade_frontalface_default.xml` | Face detection models from the OpenCV projects |

Needs Python 3 with Pillow, opencv-python-headless and requests. The scripts
keep their downloads in a `raw/` folder beside `meta.json`, which is not
part of the repository.

Wikimedia rate-limits bulk downloads (HTTP 429): the scripts wait about 1.5 s
between requests, back off when told to, and resume where they left off.
Wikipedia lead images are often small pre-cropped files, so `bigger.py` looks
for the uncropped parent on Commons.
