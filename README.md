# Short List

A free grocery search that filters by ingredient count. It is a static site. Cloudflare builds it from
this repository: it downloads the Open Food Facts database, turns it into small files and publishes them.
There is no server, no database and no API key.

## How it publishes

- Every commit to `main` makes Cloudflare rebuild and publish the site, including fresh product data.
- Every Monday the "Weekly data refresh" job under **Actions** makes a small commit, which does the same.
- Build logs are in Cloudflare under **Workers & Pages > shortlist > Deployments**.

For your own domain, open the Worker's **Domains** tab. The domain has to be on the same Cloudflare account.

## Change things

- **Towns, stores, aisles, filters:** the lists at the top of `site/app.js`.
- **Which products are kept:** `MAX_ORGANIC` and `MAX_OTHER` at the top of `scripts/build_data.py`.
- **Fresh data now:** **Actions > Weekly data refresh > Run workflow**.

## Good to know

- If a download is broken or looks too small, the build stops and the live site stays as it was.
- There are no prices. Azure Standard and store links open a web search of that store's site.

## Try it on your computer

    python3 scripts/build_data.py tests/sample.tsv site/data --min-products 1
    python3 -m http.server -d site 8000

Then open http://localhost:8000. Run the tests with `python3 -m unittest discover -s tests`.

## Data license

Contains data from [Open Food Facts](https://world.openfoodfacts.org), available under the
[Open Database License](https://opendatacommons.org/licenses/odbl/1-0/). The filtered version this
project makes is offered under the same license through the download link in the site's footer. Keep both the credit and the link.
