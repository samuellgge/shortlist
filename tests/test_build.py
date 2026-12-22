import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import build_data as b
import prices

LABELS = [  # label text, expected number of ingredients
    ("Dry roasted organic peanuts, sea salt", 2),
    ("INGREDIENTS: ORGANIC PEANUTS, SEA SALT.", 2),
    ("Organic peanut flour, organic raw cane sugar, salt. Contains: peanuts.", 3),
    ("Organic Dry Roasted Peanuts.", 1),
    ("Organic whole wheat (organic whole wheat flour, organic cracked whole wheat), water, sea salt, yeast", 5),
    ("Water, wheat flour, contains 2% or less of yeast, sea salt", 4),
    ("Wheat flour, water, less than 2% of: salt, yeast", 4),
    ("Milk, cream, live cultures. May contain traces of nuts", 3),
    ("Corn, water, 0.5 lime. Made in a facility that processes soy, nuts", 3),
    ("Tomatoes, onions and _salt_", 3),
    ("Dry Roasted Organic Peanuts and Sea Salt", 2),
    ("Dry roasted organic peanuts - sea salt", 2),
    ("Grade A milk and live cultures (L. acidophilus, L. bulgaricus, S. thermophilus)", 2),
    ("Water, sugar, natural and artificial flavors", 3),
    ("Tomatoes, red and green bell peppers", 2),
    ("Tomato sauce (tomatoes, onion, salt)", 3),
    ("Corn, seasoning [salt, spices (paprika, garlic), oil", 5),
    ("Salt (sea salt)", 1),
    ("Skyr (organic whole milk, live active cultures: L. Bulgaricus, S. Thermophilus)", 2),
    ("Cultured pasteurized milk, cream", 2),
    ("", 0),
]


class Build(unittest.TestCase):
    def test_labels(self):
        for text, n in LABELS:
            with self.subTest(text):
                self.assertEqual(b.total(b.split_ingredients(text)), n, b.split_ingredients(text))

    def test_not_a_list(self):
        self.assertTrue(b.EMPTY.match("undefined") and b.EMPTY.match("N/A") and not b.EMPTY.match("Nuts"))

    def test_not_food(self):
        for name in ("Air purification candle", "Equine Electrolytes", "Kids Melatonin-Free Sleep", "Super B12 1000mcg"):
            self.assertTrue(b.NOT_FOOD.search(name), name)
        for name in ("Vitamin D Milk", "Dove Dark Chocolate", "Cat Cora Olive Oil", "Peanut Butter Pretzel Nuggets"):
            self.assertFalse(b.NOT_FOOD.search(name), name)

    def test_sizes(self):
        for text, g in [("12 x 1.8 oz", 612), ("1/2 Gallon", 1892), ("12 fl. oz. (354mL)", 355), ("1 1/2 lb", 680), ("28 g", 0), ("6ct", 0), ("", 0)]:
            self.assertEqual(round(prices.grams(text)), g, text)

    def test_words(self):
        self.assertEqual(b.words("Trader Joe's Berries & Tomatoes, Jalapeño Crackers"),
                         ["trader", "joe", "berry", "tomato", "jalapeno", "cracker"])

    def test_sample_builds(self):
        with tempfile.TemporaryDirectory() as d:
            b.build(Path(__file__).with_name("sample.tsv"), Path(d) / "data", 5, Path(__file__).with_name("prices"))
            meta = json.loads((Path(d) / "data/meta.json").read_text())
            base = Path(d) / "data" / meta["v"]
            items = [p for f in (base / "p").glob("*.json") for p in json.loads(f.read_text())]
            self.assertEqual(len(items), meta["products"])
            self.assertTrue(all(p[5] for p in items))
            by = {p[0]: p for p in items}
            paid = by["0858595000802"][11]
            self.assertEqual([(x[0], x[2]) for x in paid], [(4.99, "Trader Joe's"), (5.79, "Whole Foods Market")])  # newest per store, US only
            self.assertEqual(by["0196633860927"][12][2], "u")  # no comparable size, so the USDA average
            self.assertEqual(by["0077890403327"][12][2:], ["s", 7])  # no size: a range from similar products
            self.assertIn("peanut", json.loads((base / "i/pe.json").read_text()))
            self.assertNotIn("Beurre de cacahuete", [p[1] for p in items])


if __name__ == "__main__":
    unittest.main()
