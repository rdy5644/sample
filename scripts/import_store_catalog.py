#!/usr/bin/env python3
"""Import the store's own published catalogue and cache its first-party images locally."""

import argparse
import ast
import concurrent.futures
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STORE_URL = "https://saikumarvalvesandcocks.com/"
HEADERS = {"User-Agent": "SaikumarValvesCatalogue/1.0", "Accept": "*/*"}
OFFICIAL_BRAND_SITES = {
    "ashirvad": "https://www.ashirvad.com/",
    "zoloto": "https://www.zolotovalves.com/",
    "lk": "https://www.lnkfaucets.com/",
    "sonata": "https://www.sonataceramicind.com/",
    "leo": "https://leopump.com/",
    "watertec": "https://www.watertecindia.com/",
    "agl": "https://aglasiangranito.com/",
    "plumber": "https://www.plumberbathware.com/",
    "onida-ibibo": "https://www.onidabathfitting.com/",
    "toy": "https://www.toyoindia.in/",
    "rn": "https://www.rnvalves.com/",
    "ultravolt": "https://www.ultravoltwirescables.com/",
    "goldmedal": "https://www.goldmedalindia.com/",
    "hp-adhesives": "https://www.hpadhesives.com/",
}


def fetch(url, timeout=30):
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read(), response.headers.get("Content-Type", "")


def decode_published_arrays(bundle):
    arrays = []
    for match in re.finditer(r"([A-Za-z_$][\w$]*)=JSON\.parse\(", bundle):
        start = match.end()
        quote = bundle[start]
        if quote not in "'\"":
            continue
        end = start + 1
        escaped = False
        while end < len(bundle):
            char = bundle[end]
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                break
            end += 1
        if end >= len(bundle):
            continue
        try:
            data = json.loads(ast.literal_eval(bundle[start : end + 1]))
        except (ValueError, SyntaxError, json.JSONDecodeError):
            continue
        if isinstance(data, list) and data and isinstance(data[0], dict):
            arrays.append(data)
    brands = next((items for items in arrays if {"id", "name", "logo", "subcategories"} <= items[0].keys()), None)
    products = next((items for items in arrays if {"id", "brandName", "subcategoryName", "name", "image"} <= items[0].keys()), None)
    if not brands or not products:
        raise RuntimeError("The live store bundle no longer contains its published brand and product catalogue.")
    return brands, products


def image_target(source_path):
    path = urllib.parse.urlsplit(source_path).path
    if not path.startswith("/images/"):
        raise ValueError(f"Not a first-party store image path: {source_path}")
    return ROOT / "img" / "store-catalog" / path.removeprefix("/images/")


def cache_image(source_path):
    target = image_target(source_path)
    if target.is_file() and target.stat().st_size:
        return source_path, None
    url = urllib.parse.urljoin(STORE_URL, source_path)
    try:
        content, content_type = fetch(url)
        is_image = content_type.startswith("image/") or b"ftypavif" in content[:32]
        if not is_image:
            return source_path, f"Unexpected content type {content_type}"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return source_path, None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return source_path, str(exc)


def category_for(product):
    text = " ".join(
        str(product.get(key, ""))
        for key in ("subcategoryName", "name", "description", "applications")
    ).lower()
    if any(term in text for term in ("electrical", "wire", "cable", "switch", "mcb", "led light")):
        return "electrical"
    if any(term in text for term in ("kitchen", "sink")):
        return "kitchen"
    if any(term in text for term in ("shower", "showerhead", "shower head")):
        return "shower"
    if any(term in text for term in ("bath", "faucet", "tap", "cock", "sanitary", "toilet", "basin")):
        return "bath"
    if any(term in text for term in ("pipe", "valve", "plumbing", "pump", "adhesive", "cement", "fitting", "cable")):
        return "plumbing"
    return "other"


def local_products(products):
    result = []
    for item in products:
        product = {
            "id": f"store-{item['id']}",
            "storeCatalogId": item["id"],
            "brand": item["brandName"],
            "brandId": item["brandId"],
            "name": item["name"],
            "category": category_for(item),
            "subcategory": item.get("subcategoryName", ""),
            "description": item.get("description", ""),
            "sourceUrl": item.get("source") or f"{STORE_URL}#product-{item['id']}",
            "storePageUrl": f"{STORE_URL}#product-{item['id']}",
            "storeListed": True,
            "imageSource": "store website",
            "verificationStatus": item.get("verificationStatus", "listed"),
            "imageSourceUrl": urllib.parse.urljoin(STORE_URL, item["image"]),
            "imageUrl": str(image_target(item["image"]).relative_to(ROOT)),
        }
        for key in ("material", "features", "specifications", "availableSizes", "availableVariants", "applications"):
            if item.get(key):
                product[key] = item[key]
        if item.get("additionalImages"):
            product["additionalImageUrls"] = [
                str(image_target(source).relative_to(ROOT))
                for source in item["additionalImages"]
            ]
        result.append(product)
    return result


def update_store_brands(store, brands):
    catalog_brands = []
    for brand in brands:
        entry = {
            "id": brand["id"],
            "name": brand["name"],
            "url": OFFICIAL_BRAND_SITES.get(brand["id"], ""),
            "categoryTag": brand.get("categoryTag", ""),
            "description": brand.get("description", ""),
            "productCount": brand.get("productCount", 0),
        }
        if brand.get("logo"):
            entry["logo"] = str(image_target(brand["logo"]).relative_to(ROOT))
            entry["logoSourceUrl"] = urllib.parse.urljoin(STORE_URL, brand["logo"])
        catalog_brands.append(entry)
    existing_ids = {brand["id"] for brand in catalog_brands}
    for source in store.get("catalogSources", []):
        source_id = source["brand"].lower()
        if source_id not in existing_ids:
            sitemap_parts = urllib.parse.urlsplit(source["sitemap"])
            catalog_brands.append({
                "id": source_id,
                "name": source["brand"],
                "url": f"{sitemap_parts.scheme}://{sitemap_parts.netloc}/",
                "categoryTag": "Manufacturer catalogue",
                "description": f"Products from the {source['brand']} manufacturer catalogue.",
                "productCount": source["productsScraped"],
            })
            existing_ids.add(source_id)
    if "titan" not in existing_ids:
        catalog_brands.append({
            "id": "titan",
            "name": "Titan",
            "url": "",
            "categoryTag": "Requested by store owner",
            "description": "Titan was named as a carried brand; its official product source was not included on the store website.",
            "productCount": 0,
        })
    store["brands"] = catalog_brands
    store["brandSource"] = STORE_URL
    store["brandCount"] = len(catalog_brands)


def merge_products(existing, listed):
    by_normalized_name = {
        (product["brand"].casefold(), re.sub(r"\W+", "", product["name"]).casefold()): product
        for product in existing
    }
    merged = list(existing)
    for product in listed:
        key = (product["brand"].casefold(), re.sub(r"\W+", "", product["name"]).casefold())
        duplicate = by_normalized_name.get(key)
        if duplicate:
            duplicate["storeListed"] = True
            duplicate["storeCatalogId"] = product["storeCatalogId"]
            duplicate["storePageUrl"] = product["storePageUrl"]
            duplicate["imageUrl"] = product["imageUrl"]
            duplicate["imageSourceUrl"] = product["imageSourceUrl"]
            duplicate["imageSource"] = product["imageSource"]
            for field in ("material", "features", "specifications", "availableSizes", "availableVariants", "applications", "subcategory"):
                if product.get(field) and not duplicate.get(field):
                    duplicate[field] = product[field]
        else:
            merged.append(product)
            by_normalized_name[key] = product
    return sorted(merged, key=lambda product: (product["brand"].casefold(), product["category"], product["name"].casefold()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive")

    page, _ = fetch(STORE_URL)
    html = page.decode("utf-8", "replace")
    bundle_path = re.search(r'<script[^>]+src="([^"]+\.js)"', html)
    if not bundle_path:
        raise RuntimeError("Could not locate the store's published JavaScript catalogue.")
    bundle_url = urllib.parse.urljoin(STORE_URL, bundle_path.group(1))
    bundle, _ = fetch(bundle_url)
    brands, products = decode_published_arrays(bundle.decode("utf-8", "replace"))

    images = {
        image
        for product in products
        for image in [product.get("image"), *(product.get("additionalImages") or [])]
        if image and image.startswith("/images/")
    }
    images.update(
        brand["logo"]
        for brand in brands
        if isinstance(brand.get("logo"), str) and brand["logo"].startswith("/images/")
    )
    errors = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as executor:
        for source_path, error in executor.map(cache_image, sorted(images)):
            if error:
                errors.append({"sourceUrl": urllib.parse.urljoin(STORE_URL, source_path), "error": error})

    listed_products = local_products(products)
    products_path = ROOT / "data" / "products.json"
    existing = json.loads(products_path.read_text(encoding="utf-8"))
    for product in existing:
        if product.get("imageUrl", "").startswith(("http://", "https://")):
            product["sourceImageUrl"] = product.pop("imageUrl")
    merged = merge_products(existing, listed_products)
    products_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ROOT / "data" / "store-products.json").write_text(
        json.dumps(listed_products, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    store_path = ROOT / "data" / "store.json"
    store = json.loads(store_path.read_text(encoding="utf-8"))
    update_store_brands(store, brands)
    store["storeListedProductCount"] = len(products)
    store["storeWebsiteImages"] = len(images) - len(errors)
    store["storeWebsiteImageErrors"] = len(errors)
    store["storeProductsRequireConfirmation"] = sum(
        product.get("verificationStatus") != "verified"
        for product in products
    )
    store["catalogNote"] = (
        f"{len(merged):,} products, including {len(products)} listings from the store website across "
        f"{len(store['brands'])} brands. Store-site product and brand images are saved locally. "
        f"{store['storeProductsRequireConfirmation']} store listings are marked for confirmation. "
        "Manufacturer-hosted images are not mirrored; use vendor-approved distributor image feeds for local copies."
    )
    store_path.write_text(json.dumps(store, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    errors_path = ROOT / "data" / "store-image-errors.json"
    if errors:
        errors_path.write_text(json.dumps(errors, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    elif errors_path.exists():
        errors_path.unlink()

    print(f"Imported {len(products)} store-listed products and {len(brands)} brands.")
    print(f"Downloaded {len(images) - len(errors)}/{len(images)} first-party image assets.")
    print(f"Saved {len(merged)} total product records to {products_path}.")
    if errors:
        print(f"{len(errors)} first-party images failed; see {errors_path}.")


if __name__ == "__main__":
    main()
