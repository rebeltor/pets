"""Write SOURCES.csv, PHOTO-CREDITS.md and a licence summary from meta.json + licenses.json.
Usage: python -I credits.py meta.json licenses.json photos_dir"""
import sys; sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import csv, json, os, re, urllib.parse
from collections import Counter

meta_file, lic_file, photos = sys.argv[1:4]
meta = json.load(open(meta_file, encoding="utf-8")); lic = json.load(open(lic_file, encoding="utf-8"))

def tidy_author(a):
    a = (a or "").replace("Unknown authorUnknown author", "Unknown author")
    a = re.sub(r"\[\d+\]", "", a)
    a = re.sub(r"\s*;\s*uploaded by.*$", "", a, flags=re.I)
    a = re.sub(r"\s+", " ", a).strip(" ;,.")
    if a.startswith("https://www.flickr.com/photos/ukgov"):
        a = "UK Government (Flickr)"
    return a or "Unknown author"

def pd_scope(tags, date=""):
    """worldwide / usgov / us-only, from the Commons PD templates on the file page."""
    tags = [t.strip() for t in tags]
    import re as _re
    m = _re.search(r"(1[5-9]\d\d)", date or "")
    if m and int(m.group(1)) < 1900 and not any(t.startswith("pd-usgov") for t in tags):
        return "worldwide"
    if any(t.startswith("pd-usgov") for t in tags):
        return "usgov"
    import re as _re
    if any(t.startswith(("pd-old", "pd-art", "cc-zero", "pd-author", "pd-self")) for t in tags):
        return "worldwide"
    return "us-only"

PD_NAMES = {"worldwide": "Public domain (worldwide)", "usgov": "Public domain (US government work)", "us-only": "Public domain (US rules)"}
PD_TERMS = {"worldwide": "public domain", "usgov": "US government work, public domain", "us-only": "public domain in the United States"}

def licence_name(r):
    s = r.get("LicenseShortName", "") or ""
    if s.lower().startswith("public domain") or s.lower().startswith("pd"):
        return PD_NAMES[pd_scope(r.get("pd_tags", []), r.get("DateTimeOriginal", ""))]
    if s == "OGL 3":
        return "Open Government Licence v3.0"
    return s

rows, lines = [], []
counts = Counter(); attr_needed = 0
for fid in sorted(meta):
    m, r = meta[fid], lic.get(fid, {})
    author = tidy_author(r.get("Artist"))
    lname = licence_name(r)
    lurl = r.get("LicenseUrl", "") or ""
    if lname.startswith("Public domain"):
        lurl = ""
    attr = r.get("AttributionRequired", "").lower() == "true"
    fname = (r.get("file") or m.get("pageimage", "")).replace("_", " ")
    page = r.get("page") or "https://commons.wikimedia.org/wiki/File:" + urllib.parse.quote(fname.replace(" ", "_"))
    if lname.startswith("Public domain"):
        terms = PD_TERMS[pd_scope(r.get("pd_tags", []), r.get("DateTimeOriginal", ""))]
    elif lname == "CC0":
        terms = "CC0 1.0 (no rights reserved)"
    elif lname.startswith("Open Government"):
        terms = "Crown copyright, Open Government Licence v3.0"
    else:
        terms = lname
    credit = f'{m["name"]}: "{fname}" by {author}, {terms}, via Wikimedia Commons, {page}' + (" (cropped)" if not (lname.startswith("Public domain") or lname == "CC0") else "")
    counts[lname] += 1; attr_needed += attr
    note = m.get("source_note") or ""
    restr = r.get("Restrictions", "") or ""
    rows.append([fid, m["name"], m.get("title") or "", fname, page, author, lname, lurl, "yes" if attr else "no", credit, note, restr])
    lines.append((fid, credit))

with open(os.path.join(photos, "SOURCES.csv"), "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["id", "person", "wikipedia_article", "commons_file", "commons_page", "author", "license", "license_url", "attribution_required", "credit_line", "note", "restrictions"])
    w.writerows(rows)

order = ["Public domain (worldwide)", "Public domain (US government work)", "Public domain (US rules)", "CC0", "CC BY 2.0", "CC BY 3.0", "CC BY 3.0 pl", "CC BY 4.0", "CC BY-SA 2.0", "CC BY-SA 3.0", "CC BY-SA 4.0", "Open Government Licence v3.0"]
summary = [(k, counts[k]) for k in order if counts[k]] + [(k, v) for k, v in counts.items() if k not in order]
with open(os.path.join(photos, "PHOTO-CREDITS.md"), "w", encoding="utf-8") as f:
    f.write("# Photo credits for the People cards\n\n")
    f.write("Every photograph on the People cards (PE-001 to PE-100) comes from Wikimedia Commons. Each line below is the credit for one card face, in the form the Creative Commons licences ask for: title, author, source, licence. The photos were cropped to fit the card frame; nothing else was changed.\n\n")
    f.write("## Licences used\n\n| Licence | Cards | What it asks of you |\n|---|---|---|\n")
    terms = {"Public domain (worldwide)": "Nothing. Credit is a courtesy.",
             "Public domain (US government work)": "Nothing in the United States. Credit the agency as a courtesy.",
             "Public domain (US rules)": "Nothing in the United States (not renewed, published without notice, or similar); a few are also public domain in their home country (Canada, UK, India, Argentina). Elsewhere the photo may still be in copyright, so credit the author and treat it like a CC BY image.",
             "CC0": "Nothing. The author waived all rights; credit is a courtesy.",
             "Open Government Licence v3.0": "Credit the source and say it is used under the OGL v3.0. Commercial use allowed.",
            }
    for k, v in summary:
        if k.startswith("CC BY-SA"):
            t = "Credit the author and licence, link the licence, say it was cropped. Commercial use allowed. If you distribute the adapted photo, it stays under the same licence (share-alike)."
        elif k.startswith("CC BY"):
            t = "Credit the author and licence, link the licence, say it was cropped. Commercial use allowed."
        else:
            t = terms.get(k, "")
        f.write(f"| {k} | {v} | {t} |\n")
    f.write("\n## One line per card\n\n")
    for fid, credit in lines:
        f.write(f"- **{fid}** {credit}\n")
    f.write("\nLicence texts: CC BY 2.0 https://creativecommons.org/licenses/by/2.0/ · CC BY 3.0 https://creativecommons.org/licenses/by/3.0/ · CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ · CC BY-SA 2.0 https://creativecommons.org/licenses/by-sa/2.0/ · CC BY-SA 3.0 https://creativecommons.org/licenses/by-sa/3.0/ · CC BY-SA 4.0 https://creativecommons.org/licenses/by-sa/4.0/ · CC0 https://creativecommons.org/publicdomain/zero/1.0/ · OGL v3.0 https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/\n")

print("licence counts:"); [print(f"  {k:32} {v}") for k, v in summary]
print("attribution required:", attr_needed, "of", len(rows))
print("restrictions noted:", [(r[0], r[11]) for r in rows if r[11]])
print("empty/unknown author:", [(r[0], r[1]) for r in rows if r[5] in ("", "Unknown author")])
print("pd scope:", Counter(lname for lname in (r[6] for r in rows) if lname.startswith("Public")))
pd_unknown = [(r[0], r[1]) for r in rows if r[6] == "Public domain" and r[5] == "Unknown author"]
print("PD with unknown author:", pd_unknown)
# which PD claims are US-only? look at the License field
us_only = [(fid, meta[fid]["name"], lic[fid].get("License")) for fid in sorted(meta) if (lic[fid].get("LicenseShortName","").lower().startswith("public")) and lic[fid].get("License") and ("us" in lic[fid]["License"].lower() or "no notice" in lic[fid]["License"].lower() or "not renewed" in lic[fid]["License"].lower())]
print("PD claims that are US-specific:", len(us_only)); [print("  ", u) for u in us_only]
print("other PD License tags:", Counter(lic[fid].get("License") for fid in meta if lic[fid].get("LicenseShortName","").lower().startswith("public")))
