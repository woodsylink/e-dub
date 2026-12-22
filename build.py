"""Build the static E-Dub Stremio catalog addon: English-dubbed anime catalogs by tag.
Sources: manami-project anime-offline-database (tags), MAL-Dubs (English dub list).
Usage: python3 -I build.py <data_dir> <out_dir>
"""
import json, re, sys, os, shutil

data_dir, out = sys.argv[1], sys.argv[2]
dubs = json.load(open(os.path.join(data_dir, "dubs.json")))
dubbed, incomplete = set(dubs["dubbed"]), set(dubs["incomplete"])
aod = json.load(open(os.path.join(data_dir, "aod.json")))["data"]

TYPE_LABEL = {"TV": "TV", "MOVIE": "Movie", "OVA": "OVA", "ONA": "ONA"}
SHOW_TAGS = ["hentai", "horror", "body horror", "cosmic horror", "psychological", "thriller",
             "dark fantasy", "cyberpunk", "post-apocalyptic", "harem", "isekai", "romance",
             "comedy", "fantasy", "action", "sci-fi", "mystery", "supernatural", "drama",
             "mecha", "school", "slice of life", "magic", "sports", "yuri"]

def src_id(x, host):
    for s in x["sources"]:
        m = re.match(rf"https://{re.escape(host)}/anime/(\d+)", s)
        if m:
            return int(m.group(1))

# ---- collect every English-dubbed title once ----
pool, seen = [], set()
for x in aod:
    mal, kitsu = src_id(x, "myanimelist.net"), src_id(x, "kitsu.app")
    if mal not in dubbed or x["type"] not in TYPE_LABEL or not kitsu or kitsu in seen:
        continue  # specials dropped (mostly bonus/recap episodes); Kitsu ID needed for Stremio
    seen.add(kitsu)
    tags = set(x.get("tags", []))
    score = (x.get("score") or {}).get("arithmeticGeometricMean")
    year = (x.get("animeSeason") or {}).get("year")
    eps = x.get("episodes") or 0
    bits = [TYPE_LABEL[x["type"]]]
    if "hentai" in tags:
        bits.insert(0, "HENTAI")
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
    pool.append({
        "_score": score or 0, "_year": year or 0, "_type": x["type"], "_tags": tags, "_eps": eps,
        "id": f"kitsu:{kitsu}",
        "type": "movie" if x["type"] == "MOVIE" else "series",
        "name": x["title"],
        "poster": x.get("picture"),
        "posterShape": "poster",
        "releaseInfo": str(year) if year else None,
        "genres": [t.title() for t in SHOW_TAGS if t in tags][:4],
        "description": desc,
        "links": [{"name": "MyAnimeList", "category": "Links",
                   "url": f"https://myanimelist.net/anime/{mal}"}],
    })

has = lambda *t: (lambda i: bool(i["_tags"] & set(t)))
no_hentai = lambda i: "hentai" not in i["_tags"]
short = lambda i: i["_type"] == "TV" and 0 < i["_eps"] <= 13

# Hand-picked, not tag-driven: heavy fan service / nudity with adult casts only. The source's
# "adult cast" tags are unreliable (e.g. Burn Up W/Excess carry one but have a 16-year-old lead),
# so check the characters' ages before adding a Kitsu ID here.
# Checked and left out: Mnemosyne, Compiler, Plus-Sized Elf, Mezzo DSA, Peter Grill, Bikini Warriors,
# Ghost Talker's Daydream, Dirty Pair Flash, Burn Up W/Excess/Scramble.
FAN_SERVICE = {f"kitsu:{n}" for n in (
    1423,   # 009-1
    1201,   # AD Police
    333,    # AIKa (not R-16 / Zero)
    4318,   # Abunai Sisters: Koko & Mika
    689,    # Burn Up! (1991 only)
    1034,   # Crying Freeman
    1616,   # Dirty Pair: The Movie
    1580,   # Golgo 13 (1983)
    1581,   # Golgo 13: Queen Bee
    1032,   # Dominion (1988)
    3328,   # Junk Boy
    572,    # Juubee Ninpuuchou (Ninja Scroll)
    3017,   # Mad Bull 34
    1691,   # Midnight Eye: Gokuu
    1692,   # Midnight Eye: Gokuu II
    579,    # Mouse
    288,    # Najica Dengeki Sakusen
    1205,   # Parasite Dolls
    129,    # Re: Cutie Honey
    42018,  # Rinshi!! Ekoda-chan
    2460,   # Sanctuary
    992,    # Youjuu Toshi (Wicked City)
    7807,   # Yume de Aetara (OVA)
    648,   # Yume de Aetara (TV)
)}

# id, name, include-test, extra filters {label: test}
CATALOGS = [
    ("e-dub", "Ecchi · English Dub", has("ecchi"),
     {"Harem": has("harem"), "Isekai": has("isekai"), "Horror": has("horror"),
      "Short": short, "Hentai": has("hentai")}),
    ("fan-service", "Fan Service & Nudity · English Dub",
     lambda i: i["id"] in FAN_SERVICE and no_hentai(i), {}),
    ("horror", "Horror · English Dub", lambda i: has("horror")(i) and no_hentai(i),
     {"Body-horror": has("body horror"), "Cosmic-horror": has("cosmic horror"), "Gore": has("gore")}),
    ("psych-thriller", "Psychological & Thriller · English Dub",
     lambda i: has("psychological", "thriller")(i) and no_hentai(i),
     {"Psychological": has("psychological"), "Thriller": has("thriller")}),
    ("dark-fantasy", "Dark Fantasy · English Dub", lambda i: has("dark fantasy")(i) and no_hentai(i), {}),
    ("retro", "Retro Dubs (pre-2000)", lambda i: 0 < i["_year"] < 2000 and no_hentai(i),
     {"1960s-80s": lambda i: i["_year"] < 1990, "1990s": lambda i: i["_year"] >= 1990}),
    ("cyber-apoc", "Cyberpunk & Post-Apocalyptic · English Dub",
     lambda i: has("cyberpunk", "post-apocalyptic")(i) and no_hentai(i),
     {"Cyberpunk": has("cyberpunk"), "Post-apocalyptic": has("post-apocalyptic")}),
    ("seinen", "Seinen · English Dub", lambda i: has("seinen")(i) and no_hentai(i), {}),
]

by_score = lambda l: sorted(l, key=lambda i: (-i["_score"], i["name"]))
COMMON = {
    "Top-rated": by_score,
    "Newest": lambda l: sorted(l, key=lambda i: (-i["_year"], -i["_score"])),
    "Oldest": lambda l: sorted(l, key=lambda i: (i["_year"] or 9999, -i["_score"])),
    "A-Z": lambda l: sorted(l, key=lambda i: i["name"].lower()),
    "TV": lambda l: by_score([i for i in l if i["_type"] == "TV"]),
    "Movies": lambda l: by_score([i for i in l if i["_type"] == "MOVIE"]),
    "OVA-ONA": lambda l: by_score([i for i in l if i["_type"] in ("OVA", "ONA")]),
}

PAGE, CAT_TYPE = 100, "anime"
if os.path.exists(out):
    shutil.rmtree(out)

def clean(i):
    return {k: v for k, v in i.items() if not k.startswith("_") and v not in (None, [])}

def write(path, metas):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump({"metas": [clean(m) for m in metas]}, f, separators=(",", ":"))

manifest_cats, summary, used = [], {}, set()
for cid, name, test, extra in CATALOGS:
    items = [i for i in pool if test(i)]
    used.update(i["id"] for i in items)
    views = {None: by_score(items)}
    views.update({k: f(items) for k, f in COMMON.items()})
    views.update({k: by_score([i for i in items if f(i)]) for k, f in extra.items()})
    views = {k: v for k, v in views.items() if k is None or v}  # hide empty filters
    base = os.path.join(out, "catalog", CAT_TYPE, cid)
    for g, lst in views.items():
        for skip in range(0, max(len(lst), 1), PAGE):
            page = lst[skip:skip + PAGE]
            parts = ([f"genre={g}"] if g else []) + ([f"skip={skip}"] if skip else [])
            write(os.path.join(base, "&".join(parts) + ".json") if parts else base + ".json", page)
    manifest_cats.append({"type": CAT_TYPE, "id": cid, "name": name,
                          "extra": [{"name": "genre", "options": [k for k in views if k]},
                                    {"name": "skip"}]})
    summary[cid] = len(items)

manifest = {
    "id": "nz.woodsylink.e-dub",
    "version": "1.2.0",
    "name": "E-Dub · Ecchi & More (English Dub)",
    "description": "English-dubbed anime catalogs: ecchi (incl. hentai), fan service & nudity, horror, psychological & thriller, "
                   "dark fantasy, retro pre-2000, cyberpunk & post-apocalyptic, seinen. "
                   "Built from anime-offline-database tags and the MAL-Dubs list; refreshed monthly. "
                   "Needs the Anime Kitsu addon for detail pages.",
    "resources": ["catalog"],
    "types": [CAT_TYPE, "series", "movie"],
    "idPrefixes": ["kitsu"],
    "catalogs": manifest_cats,
    "behaviorHints": {"configurable": False, "adult": True},
}
json.dump(manifest, open(os.path.join(out, "manifest.json"), "w"), indent=1)
open(os.path.join(out, ".nojekyll"), "w").close()
open(os.path.join(out, "index.html"), "w").write(
    "<!DOCTYPE html><meta charset=utf-8><title>E-Dub</title>"
    "<p>Stremio addon. Install by pasting this site's <code>manifest.json</code> URL into Stremio's addon search.</p>")
print(len(used), "titles;", summary)
