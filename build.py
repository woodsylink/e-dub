"""Build a static Stremio catalog addon: ecchi anime with English dubs.
Sources: manami-project anime-offline-database (tags), MAL-Dubs (English dub list).
Usage: python3 -I build.py <data_dir> <out_dir>
"""
import json, re, sys, os, shutil, urllib.parse

data_dir, out = sys.argv[1], sys.argv[2]
dubs = json.load(open(os.path.join(data_dir, "dubs.json")))
dubbed, incomplete = set(dubs["dubbed"]), set(dubs["incomplete"])
aod = json.load(open(os.path.join(data_dir, "aod.json")))["data"]

def src_id(x, host):
    for s in x["sources"]:
        m = re.match(rf"https://{re.escape(host)}/anime/(\d+)", s)
        if m:
            return int(m.group(1))

SKIP_TAGS = set()
TYPE_LABEL = {"TV": "TV", "MOVIE": "Movie", "OVA": "OVA", "ONA": "ONA"}
SHOW_TAGS = ["harem", "romance", "comedy", "isekai", "fantasy", "action", "school",
             "slice of life", "supernatural", "sci-fi", "horror", "drama", "magic",
             "mecha", "sports", "mystery", "parody", "yuri", "reverse harem"]

items = []
for x in aod:
    tags = set(x.get("tags", []))
    mal = src_id(x, "myanimelist.net")
    kitsu = src_id(x, "kitsu.app")
    if "ecchi" not in tags or mal not in dubbed or tags & SKIP_TAGS:
        continue
    if x["type"] not in TYPE_LABEL or not kitsu:
        continue  # drop specials (mostly bonus/recap episodes) and anything without a Kitsu ID
    score = (x.get("score") or {}).get("arithmeticGeometricMean")
    year = (x.get("animeSeason") or {}).get("year")
    genres = [t.title() for t in SHOW_TAGS if t in tags][:4]
    eps = x.get("episodes") or 0
    bits = [TYPE_LABEL[x["type"]]]
    if "hentai" in tags:
        bits.insert(0, "HENTAI")
        genres = ["Hentai"] + genres[:3]
    if x["type"] != "MOVIE" and eps:
        bits.append(f"{eps} ep")
    if year:
        bits.append(str(year))
    if score:
        bits.append(f"score {score:.1f}/10")
    if mal in incomplete:
        bits.append("dub incomplete")
    desc = " · ".join(bits)
    if x.get("synonyms"):
        desc += "\nAlso known as: " + ", ".join(x["synonyms"][:4])
    items.append({
        "_score": score or 0, "_year": year or 0, "_type": x["type"], "_h": "hentai" in tags,
        "id": f"kitsu:{kitsu}",
        "type": "movie" if x["type"] == "MOVIE" else "series",
        "name": x["title"],
        "poster": x.get("picture"),
        "posterShape": "poster",
        "releaseInfo": str(year) if year else None,
        "genres": genres,
        "description": desc,
        "links": [{"name": "MyAnimeList", "category": "Links",
                   "url": f"https://myanimelist.net/anime/{mal}"}],
    })

# de-duplicate Kitsu IDs (keep first)
seen, uniq = set(), []
for i in items:
    if i["id"] not in seen:
        seen.add(i["id"]); uniq.append(i)
items = uniq

views = {
    None: sorted(items, key=lambda i: (-i["_score"], i["name"])),
    "Top-rated": sorted(items, key=lambda i: (-i["_score"], i["name"])),
    "Newest": sorted(items, key=lambda i: (-i["_year"], -i["_score"])),
    "Oldest": sorted(items, key=lambda i: (i["_year"] or 9999, -i["_score"])),
    "A-Z": sorted(items, key=lambda i: i["name"].lower()),
    "TV": sorted([i for i in items if i["_type"] == "TV"], key=lambda i: -i["_score"]),
    "Movies": sorted([i for i in items if i["_type"] == "MOVIE"], key=lambda i: -i["_score"]),
    "Hentai": sorted([i for i in items if i["_h"]], key=lambda i: -i["_score"]),
    "OVA-ONA": sorted([i for i in items if i["_type"] in ("OVA", "ONA")], key=lambda i: -i["_score"]),
}

PAGE = 100
CAT_TYPE, CAT_ID = "anime", "e-dub"
manifest = {
    "id": "nz.woodsylink.e-dub",
    "version": "1.0.0",
    "name": "Ecchi Anime · English Dub",
    "description": f"{len(items)} ecchi anime with English dubs (TV, movies, OVA/ONA, hentai). "
                   "Built from anime-offline-database tags and the MAL-Dubs list. "
                   "Includes hentai. Needs the Anime Kitsu addon for detail pages.",
    "resources": ["catalog"],
    "types": [CAT_TYPE, "series", "movie"],
    "idPrefixes": ["kitsu"],
    "catalogs": [{
        "type": CAT_TYPE, "id": CAT_ID, "name": "Ecchi · English Dub",
        "extra": [{"name": "genre", "options": [k for k in views if k]},
                  {"name": "skip"}],
    }],
    "behaviorHints": {"configurable": False, "adult": True},
}

if os.path.exists(out):
    shutil.rmtree(out)
cat_dir = os.path.join(out, "catalog", CAT_TYPE, CAT_ID)
os.makedirs(cat_dir)
json.dump(manifest, open(os.path.join(out, "manifest.json"), "w"), indent=1)

def clean(i):
    return {k: v for k, v in i.items() if not k.startswith("_") and v not in (None, [])}

def write(name, metas):
    with open(os.path.join(cat_dir, name + ".json"), "w") as f:
        json.dump({"metas": [clean(m) for m in metas]}, f, separators=(",", ":"))

files = 0
for g, lst in views.items():
    for skip in range(0, max(len(lst), 1), PAGE):
        parts = []
        if g:
            parts.append("genre=" + g)
        if skip:
            parts.append(f"skip={skip}")
        if not parts:
            write(CAT_ID, lst[:PAGE]); files += 1
            continue
        page = lst[skip:skip + PAGE]
        # Stremio requests ".../<id>/<extra>.json"; the folder already holds the id
        write("&".join(parts), page)
        files += 1

# root-level page for the catalog without extras lives at catalog/anime/ecchi-dub.json
os.replace(os.path.join(cat_dir, CAT_ID + ".json"),
           os.path.join(out, "catalog", CAT_TYPE, CAT_ID + ".json"))
open(os.path.join(out, ".nojekyll"), "w").close()
open(os.path.join(out, "index.html"), "w").write(
    "<!DOCTYPE html><meta charset=utf-8><title>E-Dub</title>"
    "<p>Stremio addon. Install by pasting this site's <code>manifest.json</code> URL into Stremio's addon search.</p>")
json.dump([{k: i[k] for k in ("id", "name", "type", "description")} for i in views[None]],
          open(os.path.join(out, "list.json"), "w"), indent=1)
print(len(items), "titles;", files, "catalog files;", {g: len(l) for g, l in views.items() if g})
