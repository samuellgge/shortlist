#!/usr/bin/env python3
"""Turn the Open Food Facts export into small static files the site can search.

Usage: python scripts/build_data.py INPUT.csv[.gz] OUTPUT_DIR [--prices FOLDER] [--min-products N]

Writes OUTPUT_DIR/meta.json plus one versioned folder holding:
  p/<n>.json   products, CHUNK per file, grouped so similar foods sit together
  i/<xy>.json  search words starting with xy -> {chunk: relevance}
  short-list-products.csv.gz   the whole filtered database, offered under the ODbL
Only the Python standard library is used.
"""
import argparse, csv, gzip, io, json, re, shutil, sys, time, unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from prices import Prices

CHUNK = 400
MAX_ORGANIC = 40        # organic products are kept up to this many ingredients
MAX_OTHER = 10          # other products are kept only when the list is short
MAX_FILES = 19_000      # Cloudflare's free plan allows 20,000
MAX_BYTES = 24 * 2**20  # and 25 MiB per file
NEED = ["code", "product_name", "brands", "quantity", "categories_tags", "labels_tags",
        "stores", "countries_tags", "ingredients_text", "last_modified_t"]
STOP = {"and", "with", "the", "of", "in", "for", "a", "an", "or", "to", "from", "by", "en"}
FOREIGN = re.compile(r"\b(eau|sucre|sel|farine|huile|lait|agua|az[uú]car|harina|aceite|leche|wasser|zucker|salz|mehl|acqua|zucchero|sale|sukker|kakao|cukier|woda|substancja|und|aus|mit|oder|avec|och|sans|poids)\b", re.I)
EMPTY = re.compile(r"^\W*(undefined|null|none|n/?a|unknown|not (?:available|listed|provided).*)?\W*$", re.I)
JUNK = re.compile(r"government warning|daily value|serving size|servings per|total fat|calories", re.I)  # not an ingredient list
NOT_FOOD = re.compile(r"non.food|beauty|deodorant|shampoo|cosmetic|toothpaste|soap\b|detergent|air (freshener|purif)|candle\b|pet.food|dog (food|treat)|cat food|equine|"
                      r"cough|medicine|dietary.supplement|supplements?$|multi.?vitamin|softgel|caplet|capsule|melatonin|glucosamine|pre.workout|\d ?mcg\b|vitamin [a-k]\d* ?\d", re.I)
CULTURES = re.compile(r"\bcultures?\b|acidophilus|bulgaricus|thermophilus|bifid", re.I)
# "natural and artificial flavor", "red and green peppers": one ingredient, not two
PAIRED = {"natural", "artificial", "mono", "red", "green", "white", "black", "yellow", "dark", "light", "bleached", "unbleached",
          "fruit", "live", "active", "sweet", "raw", "organic", "herbs", "herb", "smoked", "whole", "crushed", "ground", "skim", "vitamin"}


def words(text):
    """Search words of a text. The site's app.js holds the same rules: keep them in step."""
    text = unicodedata.normalize("NFD", text.lower().replace("’", "'"))
    text = "".join(c for c in text if not unicodedata.combining(c)).replace("'s", "")
    return [stem(w) for w in re.findall(r"[a-z0-9]+", text) if len(w) > 1 and w not in STOP]


def stem(w):
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and re.search(r"(oes|sses|shes|ches|xes)$", w):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
        return w[:-1]
    return w


def split_ingredients(text):
    """Top-level ingredients in label order. Anything in brackets stays with its parent."""
    text = re.sub(r"\s+", " ", text.replace("_", "").replace("*", "")).strip()
    text = re.sub(r"\s+[-•·–—]\s+", ", ", text)
    text = re.sub(r"^\W*ingredients?\s*:\s*", "", text, flags=re.I)
    # allergen and factory notes that follow the list
    text = re.split(r"(?:^|[.;,)]\s*|\s)(?:contains?\s*:|allergens?\b|allergy|may contain|made in a|made on|"
                    r"manufactured|produced (?:in|on)|processed (?:in|on)|packed in a|distributed|certified organic by)",
                    text, maxsplit=1, flags=re.I)[0] if text else ""
    text = re.sub(r"[.;,]\s*contains\s+(?!less|\d|two|one)[^.]*$", "", text, flags=re.I)
    text = re.sub(r"(?:and\s+)?(?:contains?\s+)?(?:less than\s+)?\(?(?:\d+(?:\.\d+)?|two|one)\s*(?:%|percent)\s*(?:or\s+less)?"
                  r"\s*(?:of)?\s*(?:each\s+of\s+)?(?:the\s+following)?\)?\s*:?", " , ", text, flags=re.I)
    out, buf, depth = [], "", 0
    for i, c in enumerate(text):
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth = max(0, depth - 1)
        # a full stop ends an item, except in 0.5 or L. acidophilus
        stop = c in ",;" or (c == "." and not (i and text[i - 1].isdigit() and text[i + 1:i + 2].isdigit())
                             and not re.search(r"(?:^|\W)[a-zA-Z]$", text[:i]))
        if stop and depth == 0:
            out.append(buf)
            buf = ""
        else:
            buf += c
    out.append(buf)
    clean = [re.sub(r"^(?:and|&)\s+", "", x.strip(" .:-•"), flags=re.I) for x in out]
    clean = [x for x in clean if re.search(r"[a-zA-Z]{2}", x)]
    if clean:  # "peanuts and sea salt" at the end of a list is two
        m = re.fullmatch(r"([^()\[\]{}]+?) and ([^()\[\]{}]+(?:[(\[{].*)?)", clean[-1], flags=re.I)
        if m and " and " not in m[2].split("(")[0].lower() and not re.search(r"\b(blend|mix|mixture|combination) of\b", m[1], re.I) \
                and re.findall(r"[a-z]+", m[1].lower())[-1:] and re.findall(r"[a-z]+", m[1].lower())[-1] not in PAIRED:
            clean[-1:] = [m[1].strip(), m[2].strip()]
    letters = [c for x in clean for c in x if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) > 0.6 * len(letters):
        clean = [x.lower() for x in clean]
    return clean


def count(item):
    """How many ingredients an item really holds: a sauce listed as "sauce (tomato, onion, salt)" is three."""
    if CULTURES.search(item.split("(")[0].split("[")[0]):
        return 1
    n, buf, depth = 0, "", 0
    for c in item + ")" * 9:  # labels often forget to close a bracket
        if c in ")]}" and depth:
            depth -= 1
            if not depth:
                inside = split_ingredients(buf)
                if len(inside) > 1 and not CULTURES.search(inside[0]):
                    n += total(inside)
                buf = ""
        if depth:
            buf += c
        if c in "([{":
            depth += 1
    return max(1, n)


def total(items):
    """Ingredients in a whole list. All live cultures together count as one."""
    alive = [bool(CULTURES.search(x.split("(")[0].split("[")[0]) or re.match(r"[lsb]\. ?[a-z]+", x, re.I)) for x in items]
    return sum(count(x) for x, a in zip(items, alive) if not a) + any(alive)


def rows(path):
    raw = gzip.open(path, "rb") if str(path).endswith(".gz") else open(path, "rb")
    with raw:
        head = raw.readline().decode("utf-8-sig").rstrip("\r\n").split("\t")
        missing = [n for n in NEED if n not in head]
        if missing:
            sys.exit(f"The export no longer has these columns: {', '.join(missing)}. Nothing was built.")
        at = {n: head.index(n) for n in head}
        for line in raw:
            if b"en:united-states" not in line:
                continue
            f = line.decode("utf-8", "replace").rstrip("\r\n").split("\t")
            if len(f) == len(head):
                yield lambda n, f=f: f[at[n]].strip().strip('"') if n in at else ""


def product(get):
    if "en:united-states" not in get("countries_tags"):
        return None
    name, text, code = get("product_name"), get("ingredients_text"), get("code")
    if not name or not text or not code.isdigit() or FOREIGN.search(text) or EMPTY.match(text) or JUNK.search(text):
        return None
    ing = split_ingredients(text)
    labels = get("labels_tags").split(",")
    organic = any(x in ("en:organic", "en:usda-organic") for x in labels) or (
        "organic" in name.lower() and "organic" in text.lower())
    n = total(ing)
    if not ing or n > (MAX_ORGANIC if organic else MAX_OTHER):
        return None
    tags = [c for c in get("categories_tags").split(",") if c.startswith("en:") and c not in ("en:undefined", "en:unknown", "en:null")]
    if NOT_FOOD.search(name) or any(NOT_FOOD.search(c) for c in tags):
        return None
    cats = [c[3:].replace("-", " ") for c in tags]
    when = get("last_modified_t")
    scans = get("unique_scans_n")
    return {"code": code, "name": name[:140], "brand": get("brands").split(",")[0].strip()[:60],
            "size": get("quantity")[:40], "org": int(organic), "n": n, "ing": [x[:400] for x in ing], "cats": cats, "all_cats": tags,
            "stores": get("stores")[:80], "year": time.gmtime(int(when)).tm_year if when.isdigit() else 0,
            "scans": int(float(scans)) if re.fullmatch(r"\d+(\.\d+)?", scans) else 0}


def build(src, out, minimum, prices=None):
    price = Prices(prices, 10_000 if minimum > 1000 else 0) if prices else None
    found = {}
    for i, get in enumerate(rows(src)):
        p = product(get)
        if p:
            found[p["code"].lstrip("0")] = p
        if i and i % 200_000 == 0:
            print(f"  {i:,} US rows read, {len(found):,} kept", flush=True)
    # the same product is often entered more than once: keep the entry people look at most
    best = {}
    for p in sorted(found.values(), key=lambda p: (bool(price and price.of(p["code"])), p["scans"], p["year"])):
        best[" ".join(words(p["name"])), p["brand"].lower(), p["size"].lower(), "|".join(p["ing"]).lower()] = p
    items = list(best.values())
    tally = Counter()
    for p in items:
        p["paid"] = price.of(p["code"]) if price else []
        p["guess"] = None if p["paid"] or not price else price.guess(p)
        tally["reported" if p["paid"] else {"s": "similar", "u": "USDA", "o": "USDA per ounce", "w": "broad category"}[p["guess"][2]] if p["guess"] else "none"] += 1
    if len(items) < minimum:
        sys.exit(f"Only {len(items):,} products passed, under the safety minimum of {minimum:,}. The live site was left alone.")
    items.sort(key=lambda p: (p["cats"][-1] if p["cats"] else "~", p["name"].lower(), p["code"]))

    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    version = time.strftime("v%Y%m%d%H%M%S", time.gmtime())
    base = out / version
    (base / "p").mkdir(parents=True)
    (base / "i").mkdir()
    dump = lambda path, x: path.write_text(json.dumps(x, ensure_ascii=False, separators=(",", ":")), "utf-8")

    index = defaultdict(Counter)
    for n in range(0, len(items), CHUNK):
        part = items[n:n + CHUNK]
        dump(base / "p" / f"{n // CHUNK}.json", [[p["code"], p["name"], p["brand"], p["size"], p["org"], p["ing"],
             " / ".join(p["cats"][-2:]), p["stores"], p["year"], p["scans"], p["n"], p["paid"] or 0, p["guess"] or 0] for p in part])
        for p in part:
            # A product that IS the word ("Whole Milk") outranks one that mentions it ("Milk Chocolate"),
            # so the site reads the most relevant files first.
            name = words(p["name"])
            kind = [words(c) for c in p["cats"][-2:]]
            main = set(name[-1:]) | {w for k in kind for w in k[-1:]}
            for w in {*name, *words(p["brand"]), *(w for k in kind for w in k)}:
                index[w][n // CHUNK] += 1000 if w in main else 1
    groups = defaultdict(dict)
    for w, chunks in index.items():
        groups[w[:2]][w] = chunks
    for key, g in groups.items():
        dump(base / "i" / f"{key}.json", g)

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["barcode", "name", "brand", "quantity", "organic", "ingredient_count", "ingredients", "categories", "stores", "label_year", "reported_price", "price_date", "price_store"])
    for p in items:
        w.writerow([p["code"], p["name"], p["brand"], p["size"], p["org"], p["n"], "; ".join(p["ing"]),
                    "; ".join(p["cats"][-2:]), p["stores"], p["year"] or "", *(p["paid"][0][:3] if p["paid"] else ("", "", ""))])
    with gzip.open(base / "short-list-products.csv.gz", "wt", encoding="utf-8", newline="") as f:
        f.write(buf.getvalue())

    dump(out / "meta.json", {"v": version, "built": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "products": len(items),
                             "organic": sum(p["org"] for p in items), "prices": dict(tally)})
    files = [f for f in out.rglob("*") if f.is_file()]
    big = [f.name for f in files if f.stat().st_size > MAX_BYTES]
    if len(files) > MAX_FILES or big:
        sys.exit(f"Too much for Cloudflare's free plan: {len(files):,} files, oversized: {big or 'none'}.")
    print("Prices:", ", ".join(f"{k} {v:,}" for k, v in tally.most_common()))
    print(f"Built {len(items):,} products ({sum(p['org'] for p in items):,} organic) in {len(files):,} files, "
          f"{sum(f.stat().st_size for f in files) / 2**20:.1f} MB")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("src")
    a.add_argument("out")
    a.add_argument("--min-products", type=int, default=5000)
    a.add_argument("--prices")
    a = a.parse_args()
    build(a.src, a.out, a.min_products, a.prices)
