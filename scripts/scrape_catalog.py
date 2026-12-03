#!/usr/bin/env python3
"""Refresh the static product catalogue from the manufacturers' public sitemaps."""

import argparse
import concurrent.futures
import html
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
USER_AGENT = "SaikumarValvesCatalogue/1.0"
VENDORS = [
    {
        "brand": "Jaquar",
        "sitemap": "https://www.jaquar.com/sitemap.xml",
        "host": "www.jaquar.com",
        "match": re.compile(r"https://www\.jaquar\.com/en/(?!blog/)[^/?#]+/[^/?#]+/?$"),
    },
    {
        "brand": "Hindware",
        "sitemap": "https://hindware.com/sitemap.xml",
        "host": "hindware.com",
        "match": re.compile(r"https://hindware\.com/p/[^/?#]+/[^/?#]+/?$"),
    },
    {
        "brand": "Kohler",
        "sitemap": "https://www.kohler.co.in/pdp-sitemap.xml",
        "host": "www.kohler.co.in",
        "match": re.compile(r"https://www\.kohler\.co\.in/p/[^/?#]+/[^/?#]+/?$"),
    },
    {
        "brand": "Ashirvad",
        "sitemap": "https://www.ashirvad.com/product-sitemap.xml",
        "host": "www.ashirvad.com",
        "match": re.compile(r"https://www\.ashirvad\.com/product/[^/?#]+/?$"),
    },
]
class PageMetadata(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta = {}
        self.headings = []
        self.json_scripts = []
        self._heading = False
        self._script = False
        self._script_type = ""
        self._script_text = []
        self._heading_text = []
        self.title = []
        self._title = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta":
            key = attrs.get("property") or attrs.get("name")
            value = attrs.get("content")
            if key and value:
                self.meta[key.lower()] = value.strip()
        elif tag == "h1":
            self._heading = True
            self._heading_text = []
        elif tag == "title":
            self._title = True
        elif tag == "script":
            self._script = True
            self._script_type = attrs.get("type", "").lower()
            self._script_text = []

    def handle_endtag(self, tag):
        if tag == "h1" and self._heading:
            value = " ".join("".join(self._heading_text).split())
            if value:
                self.headings.append(value)
            self._heading = False
        elif tag == "title":
            self._title = False
        elif tag == "script" and self._script:
            if self._script_type == "application/ld+json":
                self.json_scripts.append("".join(self._script_text))
            self._script = False
            self._script_type = ""

    def handle_data(self, data):
        if self._heading:
            self._heading_text.append(data)
        if self._title:
            self.title.append(data)
        if self._script:
            self._script_text.append(data)


def fetch(url, timeout=30):
    parts = urllib.parse.urlsplit(url)
    encoded_url = urllib.parse.urlunsplit((
        parts.scheme,
        parts.netloc,
        urllib.parse.quote(parts.path, safe="/%:@!$&'()*+,;=-._~"),
        urllib.parse.quote(parts.query, safe="=&?/:;+,%@!$'()*-._~"),
        parts.fragment,
    ))
    request = urllib.request.Request(
        encoded_url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Encoding": "gzip",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            import gzip

            body = gzip.decompress(body)
        return body


def product_urls(vendor):
    root = ET.fromstring(fetch(vendor["sitemap"]))
    urls = []
    for element in root.iter():
        if element.tag.endswith("loc") and element.text:
            value = element.text.strip()
            if vendor["match"].fullmatch(value):
                urls.append(value.rstrip("/"))
    return sorted(set(urls))


def scalar(value):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        for item in value:
            result = scalar(item)
            if result:
                return result
    if isinstance(value, dict):
        return scalar(value.get("url") or value.get("contentUrl") or value.get("name"))
    return ""


def clean_text(value):
    value = re.sub(r"<[^>]+>", " ", str(value))
    for _ in range(3):
        decoded = html.unescape(value)
        if decoded == value:
            break
        value = decoded
    return re.sub(r"\s+", " ", value).strip()


def json_products(value):
    if isinstance(value, dict):
        types = value.get("@type", [])
        if isinstance(types, str):
            types = [types]
        if any(item.lower() == "product" for item in types if isinstance(item, str)):
            yield value
        for child in value.values():
            yield from json_products(child)
    elif isinstance(value, list):
        for child in value:
            yield from json_products(child)


def category_for(brand, url, product_name):
    path = urllib.parse.urlparse(url).path.lower()
    searchable = f"{path} {product_name}".replace("-", " ")
    if any(term in searchable for term in ("kitchen", "sink", "cooking", "chimney", "hob")):
        return "kitchen"
    if any(term in searchable for term in ("shower", "showering", "steam", "body spray", "rain shower")):
        return "shower"
    if any(term in searchable for term in ("pipe", "plumbing", "cpvc", "upvc", "swr", "fitting", "valve", "drainage", "water supply")):
        return "plumbing"
    if any(term in searchable for term in ("bath", "toilet", "wc", "basin", "faucet", "tap", "sanitary", "urinal", "flush", "cistern", "bidet", "washbasin", "lavatory", "bathtub", "bathroom", "diverter", "bathfitting")):
        return "bath"
    if brand == "Ashirvad":
        return "plumbing"
    return "other"


def slug_name(url):
    slug = urllib.parse.urlparse(url).path.rstrip("/").split("/")[-1]
    return re.sub(r"\s+", " ", re.sub(r"[-_]+", " ", slug)).strip().title()


def scrape_page(vendor, url, robots, host_lock, last_request, delay):
    robot_parser = robots[vendor["host"]]
    if robot_parser and not robot_parser.can_fetch(USER_AGENT, url):
        return None, "blocked by robots.txt"
    with host_lock[vendor["host"]]:
        remaining = delay - (time.monotonic() - last_request[vendor["host"]])
        if remaining > 0:
            time.sleep(remaining)
        last_request[vendor["host"]] = time.monotonic()
    try:
        document = fetch(url)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return None, str(exc)

    parser = PageMetadata()
    try:
        parser.feed(document.decode("utf-8", "replace"))
    except Exception as exc:
        return None, f"HTML parse failed: {exc}"

    structured = []
    for script in parser.json_scripts:
        try:
            structured.extend(json_products(json.loads(script)))
        except (json.JSONDecodeError, TypeError):
            continue
    detail = structured[0] if structured else {}
    title = (
        scalar(detail.get("name"))
        or (parser.headings[0] if parser.headings else "")
        or parser.meta.get("og:title", "")
        or "".join(parser.title).strip()
    )
    title = clean_text(title)
    for suffix in (r"\s*\|\s*Hindware\s*$", r"^\s*Buy\s+", r"\s+Online at Kohler India\s*$"):
        title = re.sub(suffix, "", title, flags=re.IGNORECASE).strip()
    if not title:
        title = slug_name(url)

    description = scalar(detail.get("description")) or parser.meta.get("og:description") or parser.meta.get("description", "")
    description = clean_text(description)
    description = description[:500]
    image = scalar(detail.get("image")) or parser.meta.get("og:image") or parser.meta.get("twitter:image", "")
    if image.startswith("//"):
        image = f"https:{image}"
    elif image.startswith("/"):
        origin = urllib.parse.urlparse(url)
        image = f"{origin.scheme}://{origin.netloc}{image}"
    product_line = clean_text(scalar(detail.get("brand")))
    product_line = "" if product_line.lower() in {"", vendor["brand"].lower(), "kohler-india"} else product_line
    sku = scalar(detail.get("sku") or detail.get("mpn") or detail.get("productID"))

    product = {
        "id": f"{vendor['brand'].lower()}-{re.sub(r'[^a-z0-9]+', '-', urllib.parse.urlparse(url).path.lower()).strip('-')}",
        "name": title,
        "brand": vendor["brand"],
        "category": category_for(vendor["brand"], url, title),
        "description": description or f"Ask us for trade pricing and availability for this {vendor['brand']} product.",
        "sourceUrl": url,
    }
    if sku:
        product["sku"] = sku
    if product_line:
        product["productLine"] = product_line
    if image:
        product["imageUrl"] = image
    return product, None


def load_robots(vendors):
    import urllib.robotparser

    result = {}
    for vendor in vendors:
        url = f"https://{vendor['host']}/robots.txt"
        parser = urllib.robotparser.RobotFileParser(url)
        try:
            parser.parse(fetch(url).decode("utf-8", "replace").splitlines())
            result[vendor["host"]] = parser
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Could not read {url}; refusing to crawl without robots.txt: {exc}") from exc
    return result


def main():
    argument_parser = argparse.ArgumentParser(description=__doc__)
    argument_parser.add_argument("--workers", type=int, default=8, help="Total concurrent product-page requests (default: 8)")
    argument_parser.add_argument("--delay", type=float, default=0.25, help="Minimum seconds between requests to the same vendor host (default: 0.25)")
    argument_parser.add_argument("--limit", type=int, help="Only scrape the first N product pages per vendor (for a quick trial)")
    argument_parser.add_argument("--retry-errors", action="store_true", help="Retry URLs in data/scrape-errors.json and merge results into the catalogue")
    args = argument_parser.parse_args()
    if args.workers < 1 or args.delay < 0:
        argument_parser.error("--workers must be positive and --delay cannot be negative")
    if args.retry_errors and args.limit:
        argument_parser.error("--retry-errors cannot be combined with --limit")

    robots = load_robots(VENDORS)
    vendor_urls = {}
    for vendor in VENDORS:
        urls = product_urls(vendor)
        if args.limit:
            urls = urls[:args.limit]
        vendor_urls[vendor["brand"]] = urls
        print(f"{vendor['brand']}: {len(urls)} product pages in sitemap")

    if args.retry_errors:
        error_path = ROOT / "data" / "scrape-errors.json"
        previous_errors = json.loads(error_path.read_text(encoding="utf-8")) if error_path.exists() else []
        vendor_by_brand = {vendor["brand"]: vendor for vendor in VENDORS}
        tasks = [
            (vendor_by_brand[entry["brand"]], entry["sourceUrl"])
            for entry in previous_errors
            if entry["brand"] in vendor_by_brand and "/en/blog/" not in entry["sourceUrl"]
        ]
        print(f"Retrying {len(tasks)} failed product pages.")
    else:
        tasks = [
            (vendor, url)
            for vendor in VENDORS
            for url in vendor_urls[vendor["brand"]]
        ]

    host_locks = {vendor["host"]: threading.Lock() for vendor in VENDORS}
    last_request = {vendor["host"]: 0.0 for vendor in VENDORS}
    scraped = []
    errors = []
    started = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(
                scrape_page,
                vendor,
                url,
                robots,
                host_locks,
                last_request,
                args.delay,
            ): (vendor["brand"], url)
            for vendor, url in tasks
        }
        for index, future in enumerate(concurrent.futures.as_completed(futures), start=1):
            brand, url = futures[future]
            try:
                product, error = future.result()
            except Exception as exc:
                product, error = None, str(exc)
            if product:
                scraped.append(product)
            elif error:
                errors.append({"brand": brand, "sourceUrl": url, "error": error})
            if index % 250 == 0 or index == len(futures):
                print(f"Processed {index}/{len(futures)} pages; collected {len(scraped)} products, {len(errors)} errors.")

    products_path = ROOT / "data" / ("products-preview.json" if args.limit else "products.json")
    if args.retry_errors:
        existing_products = json.loads(products_path.read_text(encoding="utf-8"))
        merged = {
            product["sourceUrl"]: product
            for product in existing_products
            if "/en/blog/" not in product["sourceUrl"]
        }
        for product in merged.values():
            vendor = next((item for item in VENDORS if urllib.parse.urlparse(product["sourceUrl"]).hostname == item["host"]), None)
            if vendor:
                product["name"] = clean_text(product["name"])
                product["description"] = clean_text(product["description"])
                previous_line = product.get("productLine") or product["brand"]
                product["brand"] = vendor["brand"]
                if previous_line.lower() not in {vendor["brand"].lower(), "kohler-india"}:
                    product["productLine"] = clean_text(previous_line)
                else:
                    product.pop("productLine", None)
        merged.update({product["sourceUrl"]: product for product in scraped})
        scraped = list(merged.values())
    scraped.sort(key=lambda product: (product["brand"].lower(), product["category"], product["name"].lower(), product["sourceUrl"]))
    products_path.write_text(json.dumps(scraped, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if not args.limit:
        store_path = ROOT / "data" / "store.json"
        store = json.loads(store_path.read_text(encoding="utf-8"))
        store["catalogNote"] = (
            f"Catalogue refreshed {time.strftime('%Y-%m-%d')} from {len(VENDORS)} supplied manufacturer feeds. "
            f"{len(errors)} sitemap pages could not be fetched. Titan was named without a source URL, so its products are not included. "
            "Confirm stock and trade prices with us."
        )
        store["catalogSources"] = [
            {
                "brand": vendor["brand"],
                "sitemap": vendor["sitemap"],
                "sitemapProductPages": len(vendor_urls[vendor["brand"]]),
                "productsScraped": sum(item["id"].startswith(f"{vendor['brand'].lower()}-") for item in scraped),
            }
            for vendor in VENDORS
        ]
        store["catalogScrapeErrors"] = len(errors)
        store_path.write_text(json.dumps(store, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        if errors:
            (ROOT / "data" / "scrape-errors.json").write_text(json.dumps(errors, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        elif (ROOT / "data" / "scrape-errors.json").exists():
            (ROOT / "data" / "scrape-errors.json").unlink()
    elapsed = time.monotonic() - started
    print(f"Saved {len(scraped)} products to {products_path} in {elapsed:.1f}s; {len(errors)} page errors.")
    if errors:
        print("Review data/scrape-errors.json and rerun after resolving temporary vendor availability issues.")


if __name__ == "__main__":
    main()
