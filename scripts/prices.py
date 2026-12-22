"""Prices for Short List. Three kinds, best first; the site always says which one it is showing.

1. reported  what a shopper paid for this exact barcode (Open Prices, open data)
2. similar   what shoppers paid for similar products, as a range (Open Prices)
3. usda      average cost of this kind of food from the US Department of Agriculture, brought up
             to date with grocery inflation. Not specific to organic food.
"""
import gzip, json, re
from collections import defaultdict
from statistics import quantiles

# USDA Food-at-Home Monthly Area Prices, West region, average of 2018, dollars per 100 g
USDA = {10000: .570, 10025: .594, 10050: .448, 10075: .269, 15000: .436, 15025: .326, 15075: .286, 20000: .141, 20075: .239,
        21550: .395, 21575: .193, 23000: .435, 23075: .303, 24500: .264, 24550: .666, 24575: .354, 26000: .428, 26550: .475, 26575: .256,
        27500: .273, 27550: .573, 27575: .227, 29000: .330, 29050: .470, 29075: .479, 30000: .298, 30050: .820, 30075: .423, 30090: 1.374,
        35075: .227, 40000: .113, 40030: .568, 40060: .607, 46000: 1.122, 46050: 1.109, 50000: .944, 50075: 1.049, 51500: .516, 51575: 1.014,
        53000: 1.729, 53075: 1.069, 54500: 1.576, 54550: .639, 56000: 1.027, 57500: .369, 59000: 1.169, 60000: 1.179, 62500: .781, 65000: .371,
        70000: .594, 70050: .550, 71000: .500, 71050: 1.725, 72000: .214, 72010: 1.648, 72020: .291, 72030: .138, 72040: .151, 72050: .442,
        72060: .049, 73000: .397, 73010: .635, 73020: 1.287, 73030: .931, 73040: .465, 73050: .456, 73060: .485, 74000: .738, 74050: .650,
        75000: 1.062, 75050: 1.092, 76000: 1.282, 77000: 1.040, 78000: 2.420}
# Consumer Price Index, food at home, US city average: November 2026 over the 2018 average
INFLATION = 323.570 / 239.661

# First match wins. None: prices inside the group vary too much for an average to mean anything.
KINDS = [(re.compile(r"\b(?:%s)" % p), k) for p, k in [
    (r"infant formula", 78000), (r"baby food|infant|toddler", 77000), (r"supplement|protein powder|vitamin|meal replacement|whey protein", 76000),
    (r"(olive|avocado|coconut|sesame|walnut|truffle|flax|hemp|algae) oil|ghee|honey|maple syrup|agave|manuka|caviar|saffron|vanilla (extract|bean)|matcha", None),
    (r"wine|beer|cider(?! vinegar)|spirit|liquor|vodka|whisk", 72050),
    (r"peanut butter|nut butter|almond butter|seed butter|tahini|hazelnut spread|cashew butter", 54550),
    (r"ice cream|gelato|sorbet|frozen dessert|frozen yogurt|popsicle", 73050),
    (r"salad dressing|dressing|vinaigrette|mayonnaise|mayo\b|aioli", 70050), (r"jam\b|jams\b|jelly|jellies|preserve|marmalade|fruit spread", 73010),
    (r"soup|broth|stock\b|stocks\b|bouillon|ramen|chili\b", 65000), (r"baby carrot", 24500),
    (r"cake mix|cookie mix|brownie mix|pancake mix|muffin mix|frosting|icing", 73040),
    (r"bacon|sausage|salami|ham\b|hams\b|lunch meat|deli meat|prosciutto|pepperoni|hot dog|jerky|jerkies|bologna|chorizo", 56000),
    (r"tofu|tempeh|meat (alternative|analogue|substitute)|seitan|veggie burger|vegetarian patt", 59000),
    (r"pizza|burrito|frozen meal|frozen entree|lasagna|dumpling|egg roll|potsticker|taquito|quesadilla|enchilada|pot pie", 62500),
    (r"candy|candies|chocolate(?! (milk|drink|syrup))|gummi|gummies|marshmallow|caramel|licorice|confectioner|mints?\b|gum\b", 73020),
    (r"cookie|cake|brownie|pastry|pastries|donut|doughnut|pies?\b|croissant|muffin|biscuits and cakes|cinnamon roll|danish", 73030),
    (r"breakfast cereal|granola|muesli|corn flake|cereals?$", 74000), (r"oatmeal|oats\b|oat flake|porridge|grits|cream of wheat", 10050),
    (r"cracker|pretzel|popcorn|chips?\b|crisps|puffs|rice cake|snack|trail mix|bars?\b|pork rind|tortilla strip", 75050),
    (r"cream cheese|cheese|cheddar|mozzarella|parmesan|ricotta|burrata|feta\b|brie\b|gouda", 46000),
    (r"yogurt|yoghurt|kefir|skyr", 40060), (r"sour cream|heavy cream|whipping cream|half and half|half half|creamer|whipped", 40030),
    (r"(almond|oat|soy|coconut|cashew|rice|hemp|flax|plant based|pea) ?(milk|beverage|drink)|milk substitute|milk alternative|chocolate milk|flavou?red milk", 72020),
    (r"butters?\b(?! bean| lettuce| squash)|margarine|shortening|lard|cooking spray|vegetable oil|canola oil|sunflower oil|oils?\b", 70000),
    (r"evaporated milk|condensed milk|powdered milk|milk powder|buttermilk", None), (r"milks?\b", 40000),
    (r"eggs?\b(?! noodle)", 57500), (r"tuna|canned (salmon|fish|seafood)|sardine|anchov|canned crab|mackerel", 53075),
    (r"salmon|shrimp|cod\b|tilapia|fish|seafood|scallop|crab|lobster|pollock|halibut|trout|clam|mussel|oyster(?! (sauce|cracker))", 53000),
    (r"canned (chicken|turkey)", 51575), (r"chicken|turkey|poultry|duck\b", 51500), (r"beef|pork|lamb|bison|steak|venison|veal|meat", 50000),
    (r"tortilla|bread|bagel|buns?\b|rolls?\b|pita|naan|flatbread|baguette|toast|crouton|crumb|wraps?\b", 10000),
    (r"noodle|pasta(?! sauce)|spaghetti|macaroni|penne|rigatoni|fusilli|linguine|fettuccine|farfalle|rotini|lasagne|rice(?! vinegar)\b|quinoa|couscous|bulgur|farro|barley|millet|amaranth|buckwheat groat", 10025),
    (r"flour|corn ?meal|baking mix|yeast|corn starch|cornstarch|dough|semolina", 10075),
    (r"hummus|guacamole|dips?\b|salsa|ketchup|mustard|sauce|marinade|gravy|vinegar|relish|pesto|condiment|pickle|dill spear|olives?\b|capers|sauerkraut|kimchi|horseradish|miso\b", 71000),
    (r"spice|seasoning|herbs?\b|pepper(corn)?s? (ground|black)|(black|white|cayenne) pepper|cinnamon|turmeric|paprika|cumin|oregano|basil leaves|extract|bay lea|ginger powder|garlic powder|onion powder|curry powder", None),
    (r"salts?\b", None), (r"sugar|sweetener|syrup|molasses|stevia|monk fruit|erythritol", 73000),
    (r"iced tea|sweet tea|kombucha|cold brew|ready to drink|bottled coffee|tea drink|lemonade tea", 72000), (r"coffee|teas?\b|espresso|yerba|chai", 72010),
    (r"juice|smoothie|nectar", 35075), (r"diet|zero sugar|zero calorie", 72030), (r"sparkling water|la ?croix|perrier|pellegrino|topo chico|waters?\b|seltzer|club soda", 72060),
    (r"soda|cola\b|lemonade|soft drink|energy drink|sports drink|beverage|drink|punch|tonic", 72040),
    (r"(dried|dehydrated|freeze dried) .*(fruit|mango|apple|berr|cherr|apricot|fig|cranberr|banana|pineapple)|raisin|prune|dates?\b|dried fruit|fruit leather", 30090),
    (r"almond|cashew|walnut|pecan|pistachio|peanut|macadamia|hazelnut|nuts?\b|seeds?\b|chia|flax", 54500),
    (r"frozen .*(berr|fruit|mango|cherr|pineapple|peach|banana)", 30050), (r"canned .*(fruit|peach|pear|pineapple)|apple ?sauce|compote|fruit cup|fruit salad", 30075),
    (r"frozen (spinach|broccoli|kale)", 26550), (r"frozen .*(bean|edamame|pea\b|peas)", 27550), (r"frozen (corn|potato)", 21550), (r"frozen .*(vegetable|cauliflower|carrot|squash|okra|pepper)", 29050),
    (r"canned .*tomato|tomato (paste|puree)|crushed tomato|diced tomato|tomatoes canned", 23075), (r"canned .*(corn)", 21575),
    (r"(canned|refried|baked) .*(bean|chickpea|lentil)|refried", 27575), (r"beans?\b|lentil|chickpea|garbanzo|split pea|legume|edamame", 27500),
    (r"canned .*vegetable|artichoke hearts", 29075), (r"tomato", 23000), (r"potato|yam\b|cassava|plantain", 20000),
    (r"spinach|kale|lettuce|romaine|arugula|chard|collard|broccoli|greens|salad", 26000), (r"carrot|squash|pumpkin|bell pepper", 24500),
    (r"onion|celery|cucumber|cauliflower|cabbage|mushroom|garlic|asparagus|zucchini|brussels|beet|radish|vegetable|corn\b|peas\b|okra|leek|sprout", 29000),
    (r"apple|banana|orange|\w*berr(?:y|ies)|grape|mango|avocado|lemon|lime\b|clementine|mandarin|tangerine|pomegranate|peach|pear|melon|pineapple|kiwi|cherr|plum|fruit|papaya|fig\b|coconut", 30000),
    (r"dessert|pudding|gelatin|custard", 73060), (r"meals?\b|sandwich|entree", 60000),
]]
VAGUE = {"en:" + x.replace(" ", "-") for x in (
    "plant based foods and beverages,plant based foods,foods,groceries,snacks,sweet snacks,salty snacks,beverages,beverages and beverages preparations,"
    "frozen foods,meals,desserts,condiments,sauces,spreads,fermented foods,fermented milk products,dairies,canned foods,cereals and potatoes,cereals and their products,"
    "fruits and vegetables based foods,plant based beverages,meats and their products,meats,seafood,confectioneries,biscuits and cakes,plant based spreads,sweet spreads,"
    "fats,vegetable fats,dried products,legumes and their products,nuts and their products,canned plant based foods,frozen plant based foods,undefined,unknown,"
    "fruits based foods,vegetables based foods,unsweetened beverages,sweetened beverages,dairy substitutes,food additives,cooking helpers,hot beverages,"
    "breakfasts,festive foods,organic,dried plant based foods,plant based foods and beverages undefined,sugars,sweeteners,non alcoholic beverages,farming products").split(",")}
TOO_VAGUE = {"en:" + x for x in ("plant-based-foods-and-beverages", "plant-based-foods", "foods", "groceries", "undefined", "unknown", "fermented-foods", "organic",
                               "breakfasts", "festive-foods", "farming-products", "beverages-and-beverages-preparations", "food-additives")}
UNIT = {"g": 1, "gram": 1, "gr": 1, "kg": 1000, "kilogram": 1000, "mg": .001, "ml": 1, "l": 1000, "liter": 1000, "litre": 1000, "cl": 10,
        "oz": 28.35, "onz": 28.35, "ounce": 28.35, "floz": 29.57, "lb": 453.6, "pound": 453.6, "gal": 3785, "gallon": 3785, "qt": 946, "quart": 946, "pt": 473, "pint": 473}
SIZE = re.compile(r"(?:(\d+)\s*(?:x|ct|pk|pack|count)\s*[/,x-]?\s*)?((?:\d+\s+)?\d+\s*/\s*\d+|\d*[.,]?\d+)\s*-?\s*(fl\.?\s*oz|fluid ounce|grams?|gr|g|kilograms?|kg|ml|cl|lit(?:er|re)s?|l|ounces?|onz|oz|lbs?|pounds?|gal(?:lon)?s?|qts?|quarts?|pts?|pints?)\b", re.I)


def grams(text):
    """Net weight in grams (or ml) from text such as "12 x 1.8 oz", or 0. Under 2 oz is usually a serving, not a package."""
    m = SIZE.search(text or "")
    if not m:
        return 0
    n = m[2].replace(",", ".")
    if "/" in n:
        whole, _, frac = n.rpartition(" ") if re.search(r"\d\s+\d", n) else ("0", "", n)
        a, b = re.split(r"\s*/\s*", frac)
        n = float(whole) + float(a) / (float(b) or 1)
    unit = re.sub(r"[\s.]", "", m[3].lower())
    unit = "floz" if unit.startswith("fl") else unit
    g = float(n) * (UNIT.get(unit) or UNIT.get(unit.rstrip("s"), 0)) * min(int(m[1] or 1), 100)
    return g if 57 <= g <= 25_000 else 0


def kind(cats, name):
    """USDA food group, from the most specific category to the name."""
    for text in [*reversed([c[3:].replace("-", " ") for c in cats if c not in VAGUE]), name.lower()]:
        for rule, k in KINDS:
            m = rule.search(text)
            if m:  # foods without a USDA figure are still compared with each other
                return k or "like " + re.sub(r"s$", "", m[0])
    return None


def is_organic(p):
    return any("organic" in x for x in p.get("labels_tags") or []) or "organic" in (p.get("product_name") or "").lower()


def rows(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


class Prices:
    def __init__(self, folder, least=0):
        places = {}
        for x in rows(f"{folder}/locations.jsonl.gz"):
            shop = x.get("osm_brand") or x.get("osm_name") or re.sub(r"^https?://(www\.)?|/.*$", "", x.get("website_url") or "")
            if shop and (x.get("osm_address_country_code") or "us").lower() == "us":
                places[x["id"]] = (shop[:40], (x.get("osm_address_city") or "")[:40],
                                   round(float(x["osm_lat"]), 2) if x.get("osm_lat") else None, round(float(x["osm_lon"]), 2) if x.get("osm_lon") else None)
        info = {x["code"].lstrip("0"): x for x in rows(f"{folder}/products.jsonl.gz") if x.get("code")}
        self.reported = defaultdict(dict)
        n = 0
        for x in rows(f"{folder}/prices.jsonl.gz"):
            place, code = places.get(x.get("location") or x.get("location_id")), (x.get("product_code") or "").lstrip("0")
            if x.get("currency") != "USD" or not place or not code or x.get("duplicate_of") or not x.get("date") or (x.get("price_per") or "UNIT") != "UNIT":
                continue
            price = float(x.get("price") or 0)
            if not .2 <= price <= 300:
                continue
            n += 1
            old, where = self.reported[code].get(place), place
            if not old or x["date"] > old[1]:
                self.reported[code][where] = (price, x["date"], bool(x.get("price_is_discounted")), float(x.get("price_without_discount") or price))
        if n < least:
            raise SystemExit(f"Only {n:,} US prices arrived, expected at least {least:,}. The live site was left alone.")
        # comparable prices: one per product and store, by category and by USDA group
        self.pool, self.known = defaultdict(list), {}
        for code, seen in self.reported.items():
            p = info.get(code)
            if not p:
                continue
            cats, org = p.get("categories_tags") or [], is_organic(p)
            size = grams(p.get("quantity")) or (p.get("product_quantity") or 0)
            size = size if 57 <= size <= 25_000 else 0
            regular = sorted(v[3] for v in seen.values())
            for key in {c for c in cats if c not in TOO_VAGUE} | {kind(cats, p.get("product_name") or "")} - {None}:
                self.pool[key, org].append((regular[len(regular) // 2], size))
        print(f"  {n:,} US prices for {len(self.reported):,} products at {len(places):,} places")

    def of(self, code):
        """Up to 8 stores, newest first: [price, date, store, town, lat, lon, 1 if on sale]"""
        got = sorted(self.reported.get(code.lstrip("0"), {}).items(), key=lambda x: x[1][1], reverse=True)[:8]
        return [[v[0], v[1], *place, int(v[2])] for place, v in got]

    def guess(self, p):
        """[low, high, source, comparable products] or None. Sources: s similar, u USDA for the package, o USDA per ounce,
        w anything in the same broad category."""
        size, k = round(grams(p["size"])), kind(p["all_cats"], p["name"])
        keys = (*(c for c in reversed(p["all_cats"]) if c not in VAGUE), *([k] if k else []))
        broad = tuple(c for c in reversed(p["all_cats"]) if c in VAGUE and c not in TOO_VAGUE)
        ask = keys, k, bool(p["org"]), size, broad
        if ask not in self.known:
            self.known[ask] = self._guess(*ask)
        return self.known[ask]

    def _guess(self, keys, k, organic, size, broad):
        for key in keys:
            for org, least in ((organic, 5), (None, 8)):
                got = self.pool.get((key, org), []) if org is not None else self.pool.get((key, True), []) + self.pool.get((key, False), [])
                if size:
                    got = [(price / g * size, g) for price, g in got if g and size / 2 <= g <= size * 2]
                if len(got) >= least:
                    low, _, high = quantiles([x[0] for x in got], n=4)
                    if high <= low * 3.5:
                        return [round(low, 2), round(high, 2), "s", len(got)]
        if k in USDA and size <= 2000:  # bulk packs cost far less per ounce than the average
            per = USDA[k] * INFLATION
            return [round(per * size / 100, 2), 0, "u", 0] if size else [round(per * .2835, 2), 0, "o", 0]
        if size <= 2000:
            for key in broad:
                got = [x[0] for x in self.pool.get((key, True), []) + self.pool.get((key, False), [])]
                if len(got) >= 20:
                    low, _, high = quantiles(got, n=4)
                    return [round(low, 2), round(high, 2), "w", len(got)]
        return None
