#!/usr/bin/env bash
# Cloudflare runs this before publishing. If any step fails, the live site stays as it was.
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m unittest discover -s tests

if [ -n "${SHORTLIST_EXPORT:-}" ]; then # for trying the build with a local file
  python3 scripts/build_data.py "$SHORTLIST_EXPORT" site/data --min-products 1
  exit
fi

file="$(mktemp -d)/export.csv.gz"
echo "Downloading Open Food Facts (about 1 GB)"
curl --fail --location --silent --show-error --retry 5 --retry-all-errors --continue-at - \
  --user-agent "ShortList/1.0 (https://github.com/samuellgge/shortlist)" \
  --output "$file" https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz
ls -lh "$file"
python3 scripts/build_data.py "$file" site/data
rm -f "$file"
