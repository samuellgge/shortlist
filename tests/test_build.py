import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import build_data as b

LABELS = [  # label text, expected top-level ingredients
    ("Dry roasted organic peanuts, sea salt", 2),
    ("INGREDIENTS: ORGANIC PEANUTS, SEA SALT.", 2),
    ("Organic peanut flour, organic raw cane sugar, salt. Contains: peanuts.", 3),
    ("Organic Dry Roasted Peanuts.", 1),
    ("Organic whole wheat (organic whole wheat flour, organic cracked whole wheat), water, sea salt, yeast", 4),
    ("Water, wheat flour, contains 2% or less of yeast, sea salt", 4),
    ("Wheat flour, water, less than 2% of: salt, yeast", 4),
    ("Milk, cream, live cultures. May contain traces of nuts", 3),
    ("Corn, water, 0.5 lime. Made in a facility that processes soy, nuts", 3),
    ("Tomatoes, onions and _salt_", 2),
    ("", 0),
]


class Build(unittest.TestCase):
    def test_labels(self):
        for text, n in LABELS:
            with self.subTest(text):
                self.assertEqual(len(b.split_ingredients(text)), n, b.split_ingredients(text))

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
