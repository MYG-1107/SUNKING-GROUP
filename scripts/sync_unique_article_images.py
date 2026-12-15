#!/usr/bin/env python3
"""Download and assign one unique, topic-matched Openverse image to each article.

The resulting WebP files are committed to assets/blog-images. Image metadata is
written into each article's YAML front matter so production pages do not depend
on a browser-side image API call.
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import re
import sys
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

import yaml
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
IMAGE_DIR = ROOT / "assets" / "blog-images"
ARTICLE_DIRS = ("blogs", "insights")
ALLOWED_LICENSES = {"cc0", "pdm", "by", "by-sa"}
MAX_SEARCH_PAGES = 8
PAGE_SIZE = 30
MIN_PHASH_DISTANCE = 12
MAX_DOWNLOAD_BYTES = 18 * 1024 * 1024
USER_AGENT = "SUNKING-GROUP-Article-Image-Sync/1.0 (+https://sunkinggroup.org/)"
ARTICLE_IMAGE_FIELDS = (
    "article_image",
    "article_image_alt",
    "article_image_title",
    "article_image_creator",
    "article_image_creator_url",
    "article_image_source",
    "article_image_license",
    "article_image_license_url",
    "article_image_id",
    "article_image_original_url",
    "article_image_query",
    "article_image_sha256",
)


def log(message: str) -> None:
    print(message, flush=True)


def read_front_matter(path: Path) -> tuple[dict[str, Any], str, str]:
    text = path.read_text(encoding="utf-8")
    match = re.match(r"\A---\s*\n(.*?)\n---(?=\s*(?:\n|\Z))", text, flags=re.S)
    if not match:
        raise ValueError(f"{path.relative_to(ROOT)}: missing YAML front matter")
    metadata = yaml.safe_load(match.group(1)) or {}
    if not isinstance(metadata, dict):
        raise ValueError(f"{path.relative_to(ROOT)}: YAML front matter is not a mapping")
    return metadata, match.group(1), text[match.end():]


def replace_front_matter(path: Path, old_front: str, body: str, fields: dict[str, str]) -> None:
    front = old_front
    for key, value in fields.items():
        line = f"{key}: {json.dumps(value, ensure_ascii=False)}"
        pattern = re.compile(rf"^{re.escape(key)}\s*:.*$", flags=re.M)
        if pattern.search(front):
            front = pattern.sub(lambda _: line, front, count=1)
        else:
            front = front.rstrip() + "\n" + line
    path.write_text(f"---\n{front.rstrip()}\n---{body}", encoding="utf-8")


def article_slug(metadata: dict[str, Any], path: Path) -> str:
    permalink = str(metadata.get("permalink") or "").strip("/")
    if permalink:
        return permalink.split("/")[-1]
    return path.stem


def build_query(metadata: dict[str, Any]) -> str:
    heading = str(metadata.get("page_heading") or metadata.get("title") or "").strip()
    section = str(metadata.get("article_section") or metadata.get("section_title") or "").strip()
    tags = metadata.get("article_tags") or []
    if not isinstance(tags, list):
        tags = [str(tags)]
    keywords = str(metadata.get("keywords") or "").replace(",", " ")
    summary = str(metadata.get("summary") or metadata.get("description") or "").strip()
    extra = str(metadata.get("hero_image_query") or "").strip()

    # The specific article title is deliberately first; broad category terms
    # supplement it rather than replacing it with one generic category search.
    parts = [heading, section, " ".join(map(str, tags)), keywords, summary, extra]
    query = " ".join(part for part in parts if part)
    query = re.sub(r"\s+", " ", query).strip()
    return query[:240]


def request_json(url: str, attempts: int = 5) -> dict[str, Any]:
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    for attempt in range(attempts):
        try:
            request = Request(url, headers=headers)
            with urlopen(request, timeout=45) as response:
                payload = response.read(8 * 1024 * 1024)
            value = json.loads(payload.decode("utf-8"))
            if not isinstance(value, dict):
                raise ValueError("Openverse response was not a JSON object")
            return value
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            code = getattr(exc, "code", None)
            if code not in (None, 408, 425, 429, 500, 502, 503, 504) and isinstance(exc, HTTPError):
                raise
            if attempt == attempts - 1:
                raise RuntimeError(f"Openverse API request failed after {attempts} attempts: {exc}") from exc
            time.sleep(min(2 ** attempt, 20))
    raise RuntimeError("Openverse API request failed")


def image_hash(image: Image.Image) -> int:
    """64-bit perceptual hash using the low-frequency 2-D DCT."""
    size = 32
    gray = ImageOps.grayscale(image).resize((size, size), Image.Resampling.LANCZOS)
    pixels = list(gray.getdata())
    matrix = [pixels[row * size:(row + 1) * size] for row in range(size)]

    cosine = [
        [math.cos((2 * position + 1) * frequency * math.pi / (2 * size))
         for position in range(size)]
        for frequency in range(8)
    ]
    coefficients: list[float] = []
    for vertical in range(8):
        for horizontal in range(8):
            if vertical == 0 and horizontal == 0:
                continue
            total = 0.0
            for y in range(size):
                row_factor = cosine[vertical][y]
                row = matrix[y]
                for x in range(size):
                    total += row[x] * row_factor * cosine[horizontal][x]
            coefficients.append(total)

    ordered = sorted(coefficients)
    median = ordered[len(ordered) // 2]
    bits = 0
    for coefficient in coefficients:
        bits = (bits << 1) | int(coefficient > median)
    return bits


def hamming_distance(left: int, right: int) -> int:
    return (left ^ right).bit_count()


def download_image(url: str) -> tuple[bytes, Image.Image]:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("Image URL must be HTTPS")
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "image/avif,image/webp,image/*"})
    with urlopen(request, timeout=50) as response:
        content_type = (response.headers.get("Content-Type") or "").lower()
        data = response.read(MAX_DOWNLOAD_BYTES + 1)
    if len(data) > MAX_DOWNLOAD_BYTES:
        raise ValueError("Image exceeds the maximum download size")
    if not content_type.startswith("image/"):
        raise ValueError(f"Image URL returned non-image content: {content_type}")
    image = Image.open(io.BytesIO(data))
    image = ImageOps.exif_transpose(image).convert("RGB")
    if image.width < 480 or image.height < 300:
        raise ValueError(f"Image is too small: {image.width}x{image.height}")
    return data, image


def save_webp(image: Image.Image, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    output = image.copy()
    output.thumbnail((1600, 1050), Image.Resampling.LANCZOS)
    output.save(destination, format="WEBP", quality=84, method=6)


def search_results(query: str, page: int) -> dict[str, Any]:
    params = {
        "q": query,
        "license": "cc0,pdm,by,by-sa",
        "license_type": "commercial",
        "category": "photograph",
        "aspect_ratio": "wide",
        "size": "large",
        "page_size": str(PAGE_SIZE),
        "page": str(page),
        "mature": "false",
        "filter_dead": "true",
    }
    url = "https://api.openverse.org/v1/images/?" + urlencode(params)
    return request_json(url)


def candidate_is_unique(
    item: dict[str, Any],
    used_ids: set[str],
    used_urls: set[str],
) -> bool:
    license_name = str(item.get("license") or "").lower()
    if license_name not in ALLOWED_LICENSES:
        return False
    image_url = str(item.get("url") or item.get("thumbnail") or "").strip()
    source_url = str(item.get("foreign_landing_url") or "").strip()
    image_id = str(item.get("id") or "").strip()
    if not image_url.startswith("https://") or not source_url.startswith("https://"):
        return False
    if image_id and image_id in used_ids:
        return False
    if image_url in used_urls or source_url in used_urls:
        return False
    return True


def find_unique_candidate(
    query: str,
    used_ids: set[str],
    used_urls: set[str],
    used_hashes: list[int],
) -> tuple[dict[str, Any], Image.Image, str, int]:
    for page in range(1, MAX_SEARCH_PAGES + 1):
        response = search_results(query, page)
        results = response.get("results") or []
        log(f"  Openverse page {page}: {len(results)} results")
        for item in results:
            if not isinstance(item, dict) or not candidate_is_unique(item, used_ids, used_urls):
                continue
            direct_url = str(item.get("url") or item.get("thumbnail") or "")
            try:
                raw, image = download_image(direct_url)
            except Exception as exc:
                log(f"    skipped unavailable image: {exc}")
                continue
            digest = hashlib.sha256(raw).hexdigest()
            if digest in used_urls:
                continue
            perceptual = image_hash(image)
            closest = min((hamming_distance(perceptual, prior) for prior in used_hashes), default=64)
            if closest < MIN_PHASH_DISTANCE:
                log(f"    skipped visually similar image (perceptual distance {closest})")
                continue
            return item, image, digest, perceptual
        page_count = min(int(response.get("page_count") or 1), MAX_SEARCH_PAGES)
        if page >= page_count:
            break
        time.sleep(0.15)
    raise RuntimeError(
        "No sufficiently distinct, downloadable image found after "
        f"{MAX_SEARCH_PAGES} Openverse result pages for query: {query}"
    )


def collect_articles() -> list[tuple[Path, dict[str, Any], str, str]]:
    articles = []
    for directory in ARTICLE_DIRS:
        for path in sorted((ROOT / directory).glob("*.md")):
            if path.name == "index.md":
                continue
            metadata, front, body = read_front_matter(path)
            query = build_query(metadata)
            if not query:
                raise RuntimeError(f"{path.relative_to(ROOT)} has no searchable article context")
            articles.append((path, metadata, front, body))
    return articles


def main() -> int:
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    articles = collect_articles()
    if not articles:
        raise RuntimeError("No Article pages found under blogs/ or insights/")

    used_ids: set[str] = set()
    used_urls: set[str] = set()
    used_hashes: list[int] = []
    assigned = 0
    skipped_existing = 0

    # Reserve already committed article images before searching for any new one.
    for path, metadata, _front, _body in articles:
        image_path = str(metadata.get("article_image") or "")
        if not image_path.startswith("/assets/blog-images/"):
            continue
        local_file = ROOT / image_path.lstrip("/")
        if not local_file.is_file():
            continue
        image_id = str(metadata.get("article_image_id") or "")
        image_source = str(metadata.get("article_image_source") or "")
        original_url = str(metadata.get("article_image_original_url") or "")
        image_digest = str(metadata.get("article_image_sha256") or "")
        if image_id:
            if image_id in used_ids:
                raise RuntimeError(f"Duplicate Openverse image ID already assigned: {image_id}")
            used_ids.add(image_id)
        for url in (image_source, original_url):
            if url:
                if url in used_urls:
                    raise RuntimeError(f"Duplicate image source already assigned: {url}")
                used_urls.add(url)
        raw = local_file.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest in used_urls:
            raise RuntimeError(f"Duplicate local image file already assigned: {image_path}")
        used_urls.add(digest)
        if image_digest and image_digest != digest:
            log(f"  note: refreshed digest for {path.name}")
        with Image.open(local_file) as existing_image:
            perceptual = image_hash(existing_image.convert("RGB"))
        closest = min((hamming_distance(perceptual, prior) for prior in used_hashes), default=64)
        if closest < MIN_PHASH_DISTANCE:
            raise RuntimeError(f"Existing article image is visually similar to another article: {path.name}")
        used_hashes.append(perceptual)
        skipped_existing += 1

    for index, (path, metadata, front, body) in enumerate(articles, start=1):
        current_image = str(metadata.get("article_image") or "")
        if current_image.startswith("/assets/blog-images/") and (ROOT / current_image.lstrip("/")).is_file():
            continue

        slug = article_slug(metadata, path)
        query = build_query(metadata)
        heading = str(metadata.get("page_heading") or metadata.get("title") or slug).strip()
        log(f"[{index}/{len(articles)}] {slug}: {query}")

        item, image, digest, perceptual = find_unique_candidate(query, used_ids, used_urls, used_hashes)
        destination = IMAGE_DIR / f"{slug}.webp"
        save_webp(image, destination)

        image_id = str(item.get("id") or "")
        image_url = str(item.get("url") or item.get("thumbnail") or "")
        source_url = str(item.get("foreign_landing_url") or "")
        license_name = str(item.get("license") or "").upper()
        license_url = str(item.get("license_url") or "")
        creator = str(item.get("creator") or "Openverse contributor").strip()
        creator_url = str(item.get("creator_url") or "")
        if not creator_url.startswith("https://"):
            creator_url = ""
        if not license_url.startswith("https://"):
            license_url = ""
        image_title = str(item.get("title") or "").strip()
        alt_detail = image_title or creator or heading
        alt = re.sub(r"\s+", " ", f"{alt_detail} — {heading}").strip()[:180]

        generated = {
            "article_image": f"/assets/blog-images/{slug}.webp",
            "article_image_alt": alt,
            "article_image_title": image_title or heading,
            "article_image_creator": creator,
            "article_image_creator_url": creator_url,
            "article_image_source": source_url,
            "article_image_license": license_name,
            "article_image_license_url": license_url,
            "article_image_id": image_id,
            "article_image_original_url": image_url,
            "article_image_query": query,
            "article_image_sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
        }
        replace_front_matter(path, front, body, generated)

        if image_id:
            used_ids.add(image_id)
        for url in (image_url, source_url, digest, hashlib.sha256(destination.read_bytes()).hexdigest()):
            if url:
                used_urls.add(url)
        used_hashes.append(perceptual)
        assigned += 1
        log(f"  saved {destination.relative_to(ROOT)} ({destination.stat().st_size:,} bytes), licence {license_name}")
        time.sleep(0.15)

    log(
        f"Finished {len(articles)} article pages: {skipped_existing} existing assignments retained, "
        f"{assigned} new unique images saved."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        log(f"ERROR: {error}")
        raise SystemExit(1)
