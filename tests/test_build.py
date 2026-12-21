import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import build_data as b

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

    def test_words(self):
        self.assertEqual(b.words("Trader Joe's Berries & Tomatoes, Jalapeño Crackers"),
                         ["trader", "joe", "berry", "tomato", "jalapeno", "cracker"])

    def test_sample_builds(self):
        with tempfile.TemporaryDirectory() as d:
            b.build(Path(__file__).with_name("sample.tsv"), Path(d) / "data", 5)
            meta = json.loads((Path(d) / "data/meta.json").read_text())
            base = Path(d) / "data" / meta["v"]
            items = [p for f in (base / "p").glob("*.json") for p in json.loads(f.read_text())]
            self.assertEqual(len(items), meta["products"])
            self.assertTrue(all(p[5] for p in items))
            self.assertIn("peanut", json.loads((base / "i/pe.json").read_text()))
            self.assertNotIn("Beurre de cacahuete", [p[1] for p in items])


if __name__ == "__main__":
    unittest.main()
