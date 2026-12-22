#!/usr/bin/env bash
# Cloudflare runs this before publishing. If any step fails, the live site stays as it was.
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m unittest discover -s tests

if [ -n "${SHORTLIST_EXPORT:-}" ]; then # for trying the build with a local file
  python3 scripts/build_data.py "$SHORTLIST_EXPORT" site/data --min-products 1 --prices "${SHORTLIST_PRICES:-tests/prices}"
  exit
fi

work="$(mktemp -d)"
fetch() {
  curl --fail --location --silent --show-error --retry 5 --retry-all-errors --continue-at - \
    --user-agent "ShortList/1.0 (https://github.com/samuellgge/shortlist)" --output "$work/$1" "$2"
}
echo "Downloading Open Food Facts and Open Prices"
fetch export.csv.gz https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz
for x in prices locations products; do fetch $x.jsonl.gz https://prices.openfoodfacts.org/data/$x.jsonl.gz; done
ls -lh "$work"
python3 scripts/build_data.py "$work/export.csv.gz" site/data --prices "$work"
rm -rf "$work"
