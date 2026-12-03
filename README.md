# SAIKUMAR Valves & Cocks

Static, responsive wholesale catalog for SAIKUMAR Valves & Cocks in Rajamahendravaram. Browse products by brand or category, search the catalog, build a multi-item quote list, and send product or quote enquiries through WhatsApp.

## Run locally

Serve this directory from a local HTTP server so the JSON catalog can load:

```sh
python3 -m http.server 8000
```

Open `http://localhost:8000`. For GitHub Pages, choose **Settings → Pages → Deploy from a branch → `main` → `/(root)`**. The static files are served directly from the repository root; no Actions workflow, server runtime, or build step is required.

## Catalog data

- `data/store.json` — business details, contact numbers, map link, brand list and source metadata.
- `data/products.json` — the combined catalog used by the site.
- `data/store-products.json` — the 350 products listed by the store website, including their specifications and local image paths.
- `data/scrape-errors.json` — manufacturer sitemap pages that could not be fetched.
- `img/store-catalog/` — product and brand image assets downloaded from the store's own website.

The current catalog has 10,484 entries across 22 listed brands. Some store-site entries are marked `requires-confirmation`; confirm those model details and availability with the store before quoting. Prices are intentionally quote-only.

## Refresh catalog data

```sh
python3 scripts/scrape_catalog.py
python3 scripts/import_store_catalog.py
```

The equivalent npm commands are `npm run catalog:scrape` and `npm run catalog:store`. Manufacturer product images are retained as source metadata, not copied from manufacturer sites. The store-site images used by its own product listings are cached locally under `img/store-catalog/`.

## Contact details

Phone and WhatsApp numbers, store address and directions are maintained in `data/store.json`. Product-list WhatsApp requests include selected product names, brands, quantities and any available SKUs.
