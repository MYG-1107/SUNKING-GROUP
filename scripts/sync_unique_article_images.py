#!/usr/bin/env python3
"""Download and assign one unique, topic-matched Openverse image to each article.

The resulting WebP files are committed to assets/blog-images. Image metadata is
written into each article's YAML front matter so production pages do not depend
on a browser-side image API call.
"""
from __future__ import annotations

import hashlib
import html as html_lib
import io
import json
import math
import os
import re
import sys
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlparse
from urllib.request import Request, urlopen

import yaml
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
IMAGE_DIR = ROOT / "assets" / "blog-images"
ARTICLE_DIRS = ("blogs", "insights")
ALLOWED_LICENSES = {"cc0", "pdm", "by", "by-sa"}
MAX_SEARCH_PAGES = 8
PAGE_SIZE = 30
MIN_PHASH_DISTANCE = 16
MAX_DOWNLOAD_BYTES = 18 * 1024 * 1024
USER_AGENT = "SUNKING-GROUP-Article-Image-Sync/1.1 (+https://sunkinggroup.org/)"
OPENVERSE_UNAVAILABLE = False
OPENVERSE_ACCESS_TOKEN = os.environ.get("OPENVERSE_ACCESS_TOKEN", "").strip()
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
    "article_image_provider",
    "article_image_original_url",
    "article_image_query",
    "article_image_sha256",
    "article_image_force_refresh",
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
    front = re.sub(r"^article_image_force_refresh\s*:.*\n?", "", old_front, flags=re.M)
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


def request_json(
    url: str,
    attempts: int = 5,
    extra_headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    if extra_headers:
        headers.update(extra_headers)
    for attempt in range(attempts):
        try:
            request = Request(url, headers=headers)
            with urlopen(request, timeout=45) as response:
                payload = response.read(8 * 1024 * 1024)
            value = json.loads(payload.decode("utf-8"))
            if not isinstance(value, dict):
                raise ValueError("Image API response was not a JSON object")
            return value
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            code = getattr(exc, "code", None)
            if code not in (None, 408, 425, 429, 500, 502, 503, 504) and isinstance(exc, HTTPError):
                raise
            if attempt == attempts - 1:
                raise RuntimeError(f"Image API request failed after {attempts} attempts: {exc}") from exc
            time.sleep(min(2 ** attempt, 20))
    raise RuntimeError("Image API request failed")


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
    if image.width / image.height < 1.08:
        raise ValueError(f"Image is not a usable landscape photograph: {image.width}x{image.height}")
    return data, image


def save_webp(image: Image.Image, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    output = image.copy()
    output.thumbnail((1600, 1050), Image.Resampling.LANCZOS)
    output.save(destination, format="WEBP", quality=84, method=6)


def search_openverse(query: str, page: int) -> dict[str, Any]:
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
    headers = {"Authorization": f"Bearer {OPENVERSE_ACCESS_TOKEN}"} if OPENVERSE_ACCESS_TOKEN else None
    return request_json(url, extra_headers=headers)


def clean_metadata_value(value: Any) -> str:
    text = str(value or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def normalise_commons_license(value: str) -> str:
    name = clean_metadata_value(value).lower()
    if "noncommercial" in name or "non-commercial" in name or re.search(r"\bnd\b|no derivatives", name):
        return ""
    if "cc0" in name or "creative commons zero" in name:
        return "cc0"
    if "public domain" in name or name in {"pdm", "public-domain"}:
        return "pdm"
    if re.search(r"cc\s*by[- ]?sa|cc-by-sa", name):
        return "by-sa"
    if re.search(r"cc\s*by|cc-by", name):
        return "by"
    return ""


def commons_search_variants(query: str) -> list[str]:
    """Return short, topic-specific phrases that work well with Commons search."""
    lowered = query.lower()
    terms = re.findall(r"[a-z0-9]+", lowered)
    stop_words = {
        "a", "an", "and", "after", "as", "at", "before", "by", "for", "from",
        "guide", "how", "in", "into", "of", "on", "or", "the", "to", "with",
        "your", "their", "this", "that", "practical", "framework", "strategies",
        "small", "business", "businesses", "what", "should", "could", "would",
    }
    title_terms = [word for word in terms[:16] if word not in stop_words]
    primary = " ".join(title_terms[:3]).strip()

    topic_queries = [
        (("employee retention", "retention strategy"), ["employee retention workplace", "employee engagement team discussion", "human resources manager employees", "small business staff meeting"]),
        (("employee engagement", "engagement survey"), ["employee engagement workplace team", "employees discussing at work", "human resources team meeting", "workplace team collaboration"]),
        (("balanced scorecard", "scorecard"), ["management performance review meeting", "business leaders reviewing strategy", "executives reviewing business performance", "balanced scorecard workshop"]),
        (("kpis vs okrs", "kpi vs okr", "key performance indicators", "okrs"), ["business team objectives results workshop", "management goal setting meeting", "key results performance planning", "business objectives team meeting"]),
        (("strategic vs operational", "operational leadership"), ["executive leadership strategy meeting", "business operations leadership meeting", "senior managers planning session", "corporate strategy workshop"]),
        (("research proposal", "proposal writing"), ["university student research library", "academic researcher working laptop", "graduate student study research", "university research study session"]),
        (("project governance", "project life cycle"), ["project managers team meeting", "project planning workshop office", "project steering committee meeting", "project management review meeting"]),
        (("raci matrix", "roles responsibilities"), ["project team roles meeting", "project managers planning workshop", "team responsibilities discussion", "project team collaboration office"]),
        (("time management", "time prioritisation", "time prioritization"), ["professional planning work calendar", "manager scheduling tasks office", "workplace time planning", "professional desk planner notebook"]),
        (("balanced scorecard", "scorecard"), ["business dashboard", "performance metrics", "scorecard", "business analytics", "office planning"]),
        (("business continuity", "continuity planning"), ["emergency planning", "disaster recovery", "business resilience", "office safety", "continuity"]),
        (("business diagnostic", "diagnostic checklist"), ["business consultant", "consulting", "business assessment", "office meeting"]),
        (("consulting brief", "terms of reference"), ["consulting", "project planning", "business meeting", "planning workshop"]),
        (("organisational design", "organizational design"), ["office team", "company structure", "organization", "workplace planning", "team meeting"]),
        (("change management", "change readiness"), ["change management", "organizational change", "transformation", "workshop", "team meeting"]),
        (("customer journey", "customer experience"), ["customer service", "customer experience", "service team", "customer meeting"]),
        (("service quality", "quality management"), ["quality assurance", "customer service", "service team", "operations"]),
        (("project portfolio", "project prioritisation"), ["project management", "project planning", "project team", "business planning"]),
        (("project governance", "governance"), ["project management", "project team", "governance meeting", "team planning"]),
        (("raci", "roles and responsibilities", "accountability"), ["project team", "team responsibilities", "project planning", "team meeting", "office collaboration"]),
        (("risk appetite", "risk management", "risk tolerance"), ["risk management", "risk assessment", "emergency planning", "risk governance"]),
        (("risk management", "risk register"), ["risk assessment", "risk management", "business resilience", "safety planning"]),
        (("learning transfer", "corporate training"), ["workplace training", "training workshop", "employee training", "learning session"]),
        (("train the trainer", "trainer programme"), ["training workshop", "teacher classroom", "adult learning", "classroom training"]),
        (("on the job training", "workplace training"), ["workplace training", "employee training", "skills demonstration", "training session"]),
        (("workplace coaching", "coaching framework", "coaching vs mentoring"), ["workplace coaching", "mentoring", "manager employee", "professional conversation"]),
        (("facilitation skills", "workshop facilitation"), ["workshop", "group discussion", "team brainstorming", "business meeting"]),
        (("career development", "career plan"), ["career development", "employee development", "professional mentoring", "career meeting"]),
        (("hybrid team communication", "remote team", "distributed team"), ["remote work", "video conference", "hybrid workplace", "team collaboration"]),
        (("internal communication", "communication audit"), ["office team discussion", "business communication", "team meeting", "workplace communication"]),
        (("ethical leadership", "ethical decision"), ["leadership meeting", "corporate governance", "professional board meeting", "business ethics"]),
        (("delegation", "delegate effectively"), ["manager assigning tasks", "team leader", "task planning", "office collaboration"]),
        (("kpis vs okrs", "kpi", "okr"), ["business dashboard", "performance metrics", "goal setting", "business planning"]),
        (("organisational capability", "organizational capability", "capability framework"), ["employee skills", "workforce planning", "skills assessment", "professional development"]),
        (("organisational culture", "organizational culture", "corporate culture"), ["corporate culture", "company employees", "workplace culture", "team meeting"]),
        (("performance management", "performance review", "performance conversations"), ["performance review", "employee feedback", "manager meeting", "workplace conversation"]),
        (("executive mba", "mba geneva", "mba admission", "mba admissions", "bachelor business administration", "business administration"), ["business school", "university students", "graduate students", "lecture classroom", "university campus"]),
        (("mba vs dba", "mba and dba", "dba vs phd", "doctoral study"), ["doctoral student", "graduate students", "university researcher", "business school"]),
        (("ssbm online", "online dba", "online study", "online vs campus"), ["online learning", "computer learning", "university campus", "classroom"]),
        (("leadership development", "middle managers"), ["leadership workshop", "management course", "executive seminar", "manager training"]),
        (("research data", "research proposal", "literature review", "mixed methods", "qualitative research", "quantitative research"), ["research student", "university researcher", "academic research", "data analysis", "research interview"]),
        (("postdoctoral", "postdoc", "research fellowship"), ["university researcher", "research student", "academic research", "laboratory"]),
        (("professional development course", "course selection"), ["adult education", "professional development", "students studying", "career development"]),
        (("competency mapping", "skills matrix", "competency framework"), ["employee skills", "skills assessment", "professional development", "team training"]),
        (("training roi", "training return on investment", "training effectiveness"), ["corporate training", "training workshop", "adult learning", "employee training"]),
        (("customer service training", "frontline teams"), ["customer service", "service team", "customer support", "frontline staff"]),
        (("experiential learning", "learning by doing"), ["hands on learning", "practical training", "adult education", "learning workshop"]),
        (("hr policies", "human resources policies"), ["human resources", "employee handbook", "hr meeting", "workplace policy"]),
        (("learning and development strategy", "development strategy"), ["employee learning", "training planning", "learning workshop", "classroom training"]),
        (("stakeholder mapping", "stakeholder engagement", "stakeholder analysis"), ["stakeholder meeting", "community meeting", "planning workshop", "project team"]),
        (("workforce planning", "workforce framework"), ["workforce planning", "human resources", "employee skills", "team planning"]),
        (("workplace conflict", "conflict resolution", "mediation"), ["conflict resolution", "workplace discussion", "mediation", "team communication"]),
        (("time management", "prioritisation", "prioritization"), ["time management", "task planning", "planning calendar", "office planning"]),
        (("standard operating procedures", "operating procedures", "sop"), ["workplace process", "employee training", "quality management", "office checklist"]),
        (("strategic vs operational", "operational leadership"), ["leadership meeting", "business strategy", "operations meeting", "office team discussion"]),
        (("succession planning", "workforce planning"), ["workforce planning", "human resources", "employee development", "leadership meeting"]),
    ]

    selected: list[str] = []
    for triggers, phrases in topic_queries:
        if any(trigger in lowered for trigger in triggers):
            selected.extend(phrases)
            break

    if any(term in lowered for term in ("mba", "dba", "ssbm", "geneva", "bachelor", "master")):
        selected.extend(["business school", "university students", "university campus", "graduate students"])
    elif any(term in lowered for term in ("research", "literature", "thesis", "academic", "postgraduate", "doctoral")):
        selected.extend(["research student", "university researcher", "academic library", "data analysis"])
    elif any(term in lowered for term in ("training", "learning", "trainer", "facilitation", "coaching")):
        selected.extend(["training workshop", "classroom learning", "employee training", "workplace learning"])
    elif any(term in lowered for term in ("employee", "people", "leadership", "coaching", "team", "hr", "workforce")):
        selected.extend(["office team meeting", "employee discussion", "professional workshop", "team collaboration"])
    else:
        selected.extend(["business meeting", "office planning", "professional meeting", "team workshop"])

    if primary:
        selected.append(primary)

    # These broad, photo-oriented fallbacks are intentionally last. Relevance,
    # licence, landscape and perceptual-hash filters still apply before assignment.
    selected.extend(["office meeting", "team workshop", "university classroom", "people working"])
    unique: list[str] = []
    for candidate in selected:
        candidate = re.sub(r"\s+", " ", candidate).strip()
        if candidate and candidate not in unique:
            unique.append(candidate)
    return unique[:14]


def search_wikimedia_commons(query: str, page: int) -> dict[str, Any]:
    # Commons Imageinfo exposes the original file MIME, URL and attribution.
    # Accept only genuine raster image files, never PDF previews or SVG diagrams.
    params = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": "6",
        "gsrlimit": "50",
        "gsroffset": str((page - 1) * 50),
        "prop": "imageinfo|categories",
        "iiprop": "url|mime|extmetadata",
        "iiurlwidth": "1600",
        "clshow": "!hidden",
        "cllimit": "30",
    }
    url = "https://commons.wikimedia.org/w/api.php?" + urlencode(params)
    payload = request_json(url)
    normalized: list[dict[str, Any]] = []
    pages = (payload.get("query") or {}).get("pages") or []
    raw_count = len(pages)
    raster_count = 0
    licensed_count = 0
    allowed_extensions = {".jpg", ".jpeg", ".png", ".webp"}
    allowed_mimes = {"image/jpeg", "image/png", "image/webp"}

    for page_item in pages:
        info_items = page_item.get("imageinfo") or []
        if not info_items:
            continue
        info = info_items[0]

        original_file_url = str(info.get("url") or "")
        original_path = urlparse(original_file_url).path.lower()
        extension = Path(original_path).suffix
        mime_type = str(info.get("mime") or "").lower()
        if extension not in allowed_extensions:
            continue
        if mime_type and mime_type not in allowed_mimes:
            continue
        raster_count += 1

        image_url = str(info.get("thumburl") or "")
        if not image_url.startswith("https://"):
            image_url = original_file_url
        if not image_url.startswith("https://"):
            continue

        ext = info.get("extmetadata") or {}
        license_short = clean_metadata_value((ext.get("LicenseShortName") or {}).get("value"))
        license_code = normalise_commons_license(license_short)
        if not license_code:
            continue
        licensed_count += 1

        description = clean_metadata_value((ext.get("ImageDescription") or {}).get("value"))
        object_name = clean_metadata_value((ext.get("ObjectName") or {}).get("value"))
        file_title = str(page_item.get("title") or "Wikimedia Commons image")
        subject_title = object_name or file_title.removeprefix("File:")
        creator = clean_metadata_value((ext.get("Artist") or {}).get("value")) or "Wikimedia Commons contributor"
        license_url = clean_metadata_value((ext.get("LicenseUrl") or {}).get("value"))
        source_url = str(info.get("descriptionurl") or "")
        if not source_url.startswith("https://"):
            source_url = "https://commons.wikimedia.org/wiki/" + quote(file_title.replace(" ", "_"))

        category_names = [
            clean_metadata_value(category.get("title", "").removeprefix("Category:"))
            for category in page_item.get("categories", [])
            if category.get("title")
        ]
        category_text = " ".join(category_names)

        normalized.append({
            "id": "wikimedia:" + str(page_item.get("pageid") or file_title),
            "url": image_url,
            "thumbnail": image_url,
            "original_file_url": original_file_url,
            "foreign_landing_url": source_url,
            "license": license_code,
            "license_url": license_url,
            "creator": creator,
            "creator_url": "",
            "title": subject_title,
            "description": description,
            "categories": category_text,
            "width": info.get("width"),
            "height": info.get("height"),
            "provider": "Wikimedia Commons",
        })

    return {
        "results": normalized,
        "page_count": MAX_SEARCH_PAGES,
        "provider": "Wikimedia Commons",
        "raw_count": raw_count,
        "raster_count": raster_count,
        "licensed_count": licensed_count,
    }


def search_results(query: str, page: int, provider: str) -> dict[str, Any]:
    if provider == "wikimedia":
        return search_wikimedia_commons(query, page)
    return search_openverse(query, page)


def is_non_photographic_asset(item: dict[str, Any]) -> bool:
    """Reject designed graphics, screenshots and obvious off-topic image types."""
    title = clean_metadata_value(item.get("title"))
    description = clean_metadata_value(item.get("description"))
    categories = clean_metadata_value(item.get("categories"))
    original_url = str(item.get("original_file_url") or "")
    text = " ".join((title, description, categories, original_url)).lower()
    path = urlparse(original_url).path.lower()

    if Path(path).suffix in {".pdf", ".svg", ".ppt", ".pptx", ".doc", ".docx", ".epub", ".xls", ".xlsx"}:
        return True

    blocked_patterns = (
        r"\b(?:book|ebook|journal|magazine|report|thesis|dissertation)\b",
        r"\b(?:front|back)?\s*cover\b",
        r"\b(?:diagram|flowchart|flow\s+chart|infographic|screenshot|slide|presentation|poster|brochure)\b",
        r"\b(?:logo|icon|schematic|spreadsheet|excel|chart|graph|table\s+of\s+contents)\b",
        r"\b(?:figure\s*\d+|figure|framework|matrix|model|lifecycle|life\s+cycle|process\s+map)\b",
        r"\b(?:dashboard|dashboard\s+widget|user\s+interface|website\s+interface|web\s+page|screen\s+capture)\b",
        r"\b(?:instrument\s+panel|vehicle\s+dashboard|truck|car\s+dashboard|bus\s+dashboard)\b",
        r"\b(?:investment\s+life\s+cycle|milestone\s+review\s+chart|program\s*\(investment\))\b",
        r"\b(?:pdf|powerpoint|document\s+scan|scanned\s+document)\b",
        r"\b(?:military|army|soldier|navy|marine|air\s+force|battlefield|tank)\b",
    )
    return any(re.search(pattern, text) for pattern in blocked_patterns)


def relevant_for_article(item: dict[str, Any], article_heading: str) -> bool:
    """Require a topic match while rejecting obvious non-photographic false positives."""
    if is_non_photographic_asset(item):
        return False

    category = clean_metadata_value(item.get("category")).lower()
    if category and category not in {"photograph", "photography", "photo"}:
        return False

    stop_words = {
        "a", "an", "and", "after", "as", "at", "before", "by", "for", "from",
        "guide", "how", "in", "into", "of", "on", "or", "the", "to", "with",
        "your", "their", "this", "that", "practical", "framework", "strategies",
        "small", "business", "businesses", "work", "workplace", "professional",
        "management", "manager", "managers", "team", "teams", "people", "plan",
        "build", "connect", "direction", "delivery", "questions", "question",
        "aim", "method", "methods", "choosing", "choose", "effective", "effectively",
        "what", "before", "right", "use", "make", "clear", "guide", "understand",
    }
    title_terms = list(dict.fromkeys(
        token for token in re.findall(r"[a-z0-9]+", article_heading.lower())
        if (len(token) >= 4 or token in {"mba", "dba", "ssbm", "kpi", "okr", "raci", "hr"})
        and token not in stop_words
    ))
    if not title_terms:
        return False

    candidate_text = " ".join([
        str(item.get("title") or ""),
        str(item.get("description") or ""),
        str(item.get("categories") or ""),
        str(item.get("original_file_url") or ""),
    ]).lower()
    candidate_terms = set(re.findall(r"[a-z0-9]+", candidate_text))

    synonyms = {
        "governance": {"governance", "oversight", "committee", "board", "accountability", "management"},
        "retention": {"retention", "employee", "employees", "staff", "worker", "workforce", "engagement"},
        "balanced": {"balanced", "scorecard", "performance", "strategy", "strategic"},
        "proposal": {"proposal", "research", "academic", "study", "university", "student"},
        "strategic": {"strategic", "strategy", "planning", "executive", "leadership"},
        "operational": {"operational", "operations", "operating", "delivery", "process"},
        "time": {"time", "clock", "calendar", "schedule", "planning", "work"},
        "scorecard": {"scorecard", "dashboard", "kpi", "metric", "performance"},
        "kpi": {"kpi", "kpis", "key", "indicator", "dashboard", "metric", "performance"},
        "kpis": {"kpi", "kpis", "key", "indicator", "dashboard", "metric", "performance"},
        "okr": {"okr", "okrs", "objective", "key", "result", "goal", "performance"},
        "okrs": {"okr", "okrs", "objective", "key", "result", "goal", "performance"},
        "raci": {"raci", "responsibility", "responsible", "accountability", "accountable", "roles", "project", "team"},
        "matrix": {"matrix", "roles", "responsibility", "accountability", "planning", "project", "skills"},
        "responsible": {"responsible", "responsibility", "roles", "accountability", "accountable", "project"},
        "accountable": {"accountable", "accountability", "responsibility", "roles", "project"},
        "responsibilities": {"responsibility", "responsibilities", "roles", "accountability", "team"},
        "roles": {"roles", "responsibility", "responsibilities", "team", "project"},
        "consultant": {"consultant", "consulting", "consultancy", "advisory", "assessment", "analysis"},
        "consulting": {"consultant", "consulting", "consultancy", "advisory", "business"},
        "diagnostic": {"diagnostic", "assessment", "analysis", "evaluation", "consultant"},
        "checklist": {"checklist", "assessment", "evaluation", "review"},
        "delegation": {"delegation", "delegate", "assigning", "responsibility", "manager", "team"},
        "delegate": {"delegate", "delegation", "assigning", "responsibility", "manager", "team"},
        "cross": {"cross", "interdisciplinary", "multidisciplinary", "collaboration", "project"},
        "functional": {"functional", "interdisciplinary", "multidisciplinary", "collaboration", "project"},
        "capability": {"capability", "skills", "competence", "competency", "workforce"},
        "competency": {"competency", "competence", "skills", "capability", "assessment"},
        "competence": {"competency", "competence", "skills", "capability", "assessment"},
        "culture": {"culture", "corporate", "organisation", "organization", "workplace", "values"},
        "performance": {"performance", "appraisal", "review", "evaluation", "feedback"},
        "appetite": {"appetite", "tolerance", "governance", "risk", "assessment"},
        "executive": {"executive", "leadership", "business", "management", "graduate"},
        "geneva": {"geneva", "switzerland", "swiss", "university", "campus"},
        "mba": {"mba", "business", "school", "university", "student", "education", "graduate"},
        "dba": {"dba", "doctorate", "doctoral", "university", "student", "education", "graduate"},
        "ssbm": {"ssbm", "mba", "business", "school", "university", "graduate"},
        "bachelor": {"bachelor", "bachelors", "undergraduate", "degree", "student", "university"},
        "bachelors": {"bachelor", "bachelors", "undergraduate", "degree", "student", "university"},
        "master": {"master", "masters", "graduate", "postgraduate", "degree", "university"},
        "masters": {"master", "masters", "graduate", "postgraduate", "degree", "university"},
        "degree": {"degree", "bachelor", "master", "graduate", "education", "university"},
        "online": {"online", "virtual", "remote", "digital", "computer", "internet"},
        "development": {"development", "leadership", "learning", "training", "skills", "workshop"},
        "organisational": {"organisational", "organizational", "organisation", "organization", "corporate"},
        "organizational": {"organisational", "organizational", "organisation", "organization", "corporate"},
        "balanced": {"balanced", "scorecard", "dashboard", "kpi", "metric"},
        "retention": {"retention", "employee", "employees", "staff", "worker", "workforce", "engagement"},
        "employee": {"employee", "employees", "staff", "worker", "workforce", "engagement"},
        "design": {"design", "structure", "organisation", "organization", "organisational", "organizational"},
        "change": {"change", "transformation", "transition", "reform", "adaptation", "readiness"},
        "readiness": {"readiness", "change", "preparedness", "adaptation", "transformation"},
        "journey": {"journey", "customer", "service", "experience", "consumer"},
        "customer": {"customer", "consumer", "client", "service", "experience", "support"},
        "quality": {"quality", "assurance", "standard", "service", "customer"},
        "portfolio": {"portfolio", "project", "programme", "program"},
        "project": {"project", "portfolio", "planning", "programme", "program", "team"},
        "prioritisation": {"prioritisation", "prioritization", "priority", "project", "portfolio"},
        "prioritization": {"prioritisation", "prioritization", "priority", "project", "portfolio"},
        "risk": {"risk", "assessment", "safety", "hazard", "insurance", "governance"},
        "learning": {"learning", "education", "study", "training", "teaching", "student"},
        "training": {"training", "trainer", "learning", "workshop", "education"},
        "trainer": {"trainer", "training", "teacher", "facilitator", "educator"},
        "coaching": {"coaching", "coach", "mentoring", "mentor", "manager"},
        "mentoring": {"mentoring", "mentor", "coaching", "coach", "career"},
        "facilitation": {"facilitation", "facilitator", "workshop", "meeting", "brainstorm"},
        "career": {"career", "employment", "professional", "development", "mentoring"},
        "communication": {"communication", "meeting", "discussion", "conference", "video", "collaboration"},
        "hybrid": {"hybrid", "remote", "virtual", "distributed", "video", "conference"},
        "remote": {"remote", "hybrid", "virtual", "distributed", "teleconference", "video"},
        "leadership": {"leadership", "leader", "leaders", "executive", "management", "governance", "team"},
        "strategic": {"strategic", "strategy", "planning", "executive", "leadership"},
        "operational": {"operational", "operations", "operating", "delivery", "process"},
        "ethical": {"ethical", "ethics", "governance", "integrity", "compliance"},
        "research": {"research", "academic", "scientific", "scholar", "university", "study", "student"},
        "qualitative": {"qualitative", "interview", "research", "academic", "study"},
        "quantitative": {"quantitative", "data", "statistics", "research", "academic", "study"},
        "literature": {"literature", "research", "academic", "journal", "publication", "scholarly"},
        "review": {"review", "analysis", "research", "academic", "paper", "study"},
        "data": {"data", "dataset", "research", "statistics", "information", "analytics"},
        "postgraduate": {"postgraduate", "graduate", "university", "student", "academic"},
        "postdoctoral": {"postdoctoral", "postdoc", "doctoral", "research", "academic", "university"},
        "postdoc": {"postdoctoral", "postdoc", "doctoral", "research", "academic", "university"},
        "continuity": {"continuity", "resilience", "emergency", "recovery", "disaster"},
        "succession": {"succession", "workforce", "career", "leadership", "planning"},
        "workforce": {"workforce", "employee", "employees", "staff", "human", "resources"},
        "intelligence": {"intelligence", "emotional", "psychology", "leadership"},
        "emotional": {"emotional", "emotion", "psychology", "intelligence", "wellbeing"},
        "conflict": {"conflict", "resolution", "mediation", "dispute", "negotiation"},
        "resolution": {"resolution", "conflict", "mediation", "dispute", "negotiation"},
        "structured": {"structured", "process", "mediation", "discussion", "meeting"},
        "conversation": {"conversation", "discussion", "dialogue", "meeting", "feedback"},
        "conversations": {"conversation", "discussion", "dialogue", "meeting", "feedback"},
        "procedure": {"procedure", "procedures", "process", "workflow", "checklist"},
        "procedures": {"procedure", "procedures", "process", "workflow", "checklist"},
        "operating": {"operating", "procedure", "process", "workflow", "operations"},
        "stakeholder": {"stakeholder", "community", "engagement", "partnership", "meeting"},
        "stakeholders": {"stakeholder", "community", "engagement", "partnership", "meeting"},
        "uncertainty": {"uncertainty", "risk", "decision", "forecast", "probability"},
        "decision": {"decision", "governance", "management", "leadership", "risk"},
        "onboarding": {"onboarding", "induction", "employee", "training", "orientation"},
        "engagement": {"engagement", "employee", "workforce", "staff", "survey"},
        "service": {"service", "customer", "support", "quality", "delivery"},
        "planning": {"planning", "plan", "strategy", "strategic", "workforce", "business"},
        "process": {"process", "workflow", "operations", "improvement", "procedure"},
        "mapping": {"mapping", "map", "planning", "stakeholder", "customer", "journey"},
        "proposal": {"proposal", "research", "academic", "study", "university"},
        "methods": {"methods", "methodology", "research", "academic", "study"},
        "methodology": {"methods", "methodology", "research", "academic", "study"},
        "programme": {"programme", "program", "course", "education", "training"},
        "programmes": {"programme", "program", "course", "education", "training"},
        "time": {"time", "clock", "calendar", "schedule", "planning", "work"},
        "appetite": {"appetite", "tolerance", "governance", "risk", "assessment"},
    }

    matched_terms: set[str] = set()
    matched_candidate_terms: set[str] = set()
    for term in title_terms:
        equivalents = synonyms.get(term, {term})
        matches = {
            candidate
            for candidate in candidate_terms
            for equivalent in equivalents
            if len(candidate) >= 4 and len(equivalent) >= 4
            and (
                candidate == equivalent
                or candidate.startswith(equivalent)
                or equivalent.startswith(candidate)
            )
        }
        if matches:
            matched_terms.add(term)
            matched_candidate_terms.update(matches)

    # Two independent matches are required. A single generic word such as
    # "dashboard" must not satisfy both "balanced" and "scorecard".
    return len(matched_terms) >= 2 and len(matched_candidate_terms) >= 2



def candidate_is_unique(
    item: dict[str, Any],
    used_ids: set[str],
    used_urls: set[str],
    article_heading: str,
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
    if not relevant_for_article(item, article_heading):
        return False
    return True


def find_unique_candidate(
    query: str,
    article_heading: str,
    used_ids: set[str],
    used_urls: set[str],
    used_hashes: list[int],
) -> tuple[dict[str, Any], Image.Image, str, int]:
    global OPENVERSE_UNAVAILABLE

    variants = commons_search_variants(query)
    visual_queries = variants[:12] if variants else [query]
    providers = ["wikimedia"] if OPENVERSE_UNAVAILABLE else ["openverse", "wikimedia"]

    for provider in providers:
        queries = visual_queries[:7] if provider == "openverse" else visual_queries[:12]
        page_limit = 2 if provider == "openverse" else 2

        for provider_query in queries:
            for page in range(1, page_limit + 1):
                try:
                    response = search_results(provider_query, page, provider)
                except Exception as exc:
                    if provider == "openverse":
                        OPENVERSE_UNAVAILABLE = True
                        log(f"  Openverse is unavailable ({exc}); switching to Wikimedia Commons.")
                        break
                    log(f"  Commons query returned an error: {exc}")
                    break

                results = response.get("results") or []
                log(
                    f"  {response.get('provider') or provider} query '{provider_query}' page {page}: "
                    f"{len(results)} usable results (raw={response.get('raw_count', len(results))}, "
                    f"raster={response.get('raster_count', len(results))}, "
                    f"licensed={response.get('licensed_count', len(results))})"
                )
                for item in results:
                    if not isinstance(item, dict) or not candidate_is_unique(item, used_ids, used_urls, article_heading):
                        continue
                    direct_url = str(item.get("url") or item.get("thumbnail") or "")
                    try:
                        raw, image = download_image(direct_url)
                    except Exception as exc:
                        log(f"    skipped unavailable or unsuitable image: {exc}")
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

                if not results:
                    break
                page_count = min(int(response.get("page_count") or page_limit), page_limit)
                if page >= page_count:
                    break
                time.sleep(0.15)

            if provider == "openverse" and OPENVERSE_UNAVAILABLE:
                break

        if provider == "openverse" and not OPENVERSE_UNAVAILABLE:
            log("  No suitable distinct Openverse photograph found; trying Wikimedia Commons.")

    raise RuntimeError(
        "No sufficiently relevant, distinct, downloadable photograph found after "
        f"searching Openverse and Wikimedia Commons for query: {query}"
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
    refresh_all = "--refresh-all" in sys.argv[1:]
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    articles = collect_articles()
    if refresh_all:
        log("Refresh-all mode: replacing every article photo with a newly validated unique photograph.")
    if not articles:
        raise RuntimeError("No Article pages found under blogs/ or insights/")

    used_ids: set[str] = set()
    used_urls: set[str] = set()
    used_hashes: list[int] = []
    assigned = 0
    skipped_existing = 0

    # Reserve existing images only during incremental runs.
    # Refresh-all starts with empty ID/URL/hash sets and replaces every photo.
    if not refresh_all:
        # Reserve already committed article images before searching for any new one.
        for path, metadata, _front, _body in articles:
            if metadata.get("article_image_force_refresh"):
                continue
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

    failed_articles: list[tuple[Path, str, str]] = []
    for index, (path, metadata, front, body) in enumerate(articles, start=1):
        current_image = str(metadata.get("article_image") or "")
        force_refresh = bool(metadata.get("article_image_force_refresh"))
        if not refresh_all and not force_refresh and current_image.startswith("/assets/blog-images/") and (ROOT / current_image.lstrip("/")).is_file():
            continue

        slug = article_slug(metadata, path)
        query = build_query(metadata)
        heading = str(metadata.get("page_heading") or metadata.get("title") or slug).strip()
        log(f"[{index}/{len(articles)}] {slug}: {query}")

        try:
            item, image, digest, perceptual = find_unique_candidate(query, heading, used_ids, used_urls, used_hashes)
        except Exception as exc:
            failed_articles.append((path, query, str(exc)))
            log(f"  no suitable unique image for {slug}; continuing to the next article: {exc}")
            continue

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
        image_title = clean_metadata_value(item.get("title"))[:140]
        alt_detail = image_title or heading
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
            "article_image_provider": str(item.get("provider") or "Openverse"),
            "article_image_original_url": str(item.get("original_file_url") or image_url),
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
        f"{assigned} new unique images saved, {len(failed_articles)} articles still need images."
    )
    if failed_articles:
        report = ROOT / "scripts" / "article-image-sync-failures.json"
        report.write_text(json.dumps([
            {"article": path.relative_to(ROOT).as_posix(), "query": query, "reason": reason}
            for path, query, reason in failed_articles
        ], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        for path, query, reason in failed_articles:
            log(f"UNRESOLVED {path.relative_to(ROOT)} | {query} | {reason}")
        raise RuntimeError(f"{len(failed_articles)} article pages did not have a sufficiently distinct image.")
    return 0



if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        log(f"ERROR: {error}")
        raise SystemExit(1)
