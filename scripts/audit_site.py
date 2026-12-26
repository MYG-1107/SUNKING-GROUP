#!/usr/bin/env python3
"""Dependency-free static QA checks for the generated SUNKING GROUP site."""
from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

INTERNAL_HOSTS = {"sunkinggroup.org", "www.sunkinggroup.org"}
GTM_ID = "GTM-PV8P6DSV"
LEGACY_REDIRECT_PATHS = {
    "about.html", "consulting.html", "contact.html", "education.html",
    "leadership.html", "privacy-policy.html", "programmes.html", "ssbm.html",
    "terms.html", "training.html", "programmes/lsmt-mba/index.html",
}
CANONICAL_HOST = "sunkinggroup.org"


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.h1_parts: list[str] = []
        self.h1_count = 0
        self.heading_levels: list[int] = []
        self.in_title = False
        self.in_h1 = False
        self.in_jsonld = False
        self.jsonld_parts: list[str] = []
        self.jsonld_blocks: list[str] = []
        self.meta: dict[str, list[str]] = {}
        self.links: list[str] = []
        self.ids: set[str] = set()
        self.duplicate_ids: list[str] = []
        self.control_ids: set[str] = set()
        self.controls_without_id: list[str] = []
        self.label_for: set[str] = set()
        self.text_parts: list[str] = []
        self.images_missing_alt: list[str] = []
        self.nav_labels = 0
        self.html_lang = ""
        self.menu_button_controls = ""
        self.has_menu_button = False
        self.has_primary_nav = False
        self.main_count = 0
        self.header_count = 0
        self.footer_count = 0
        self.gtm_mentions = 0
        self.contact_form = False
        self.form_note = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag == "html":
            self.html_lang = a.get("lang") or ""
        if "id" in a and a["id"]:
            element_id = a["id"] or ""
            if element_id in self.ids:
                self.duplicate_ids.append(element_id)
            self.ids.add(element_id)
        if tag == "label" and a.get("for"):
            self.label_for.add(a["for"] or "")
        if tag in {"input", "select", "textarea"}:
            if a.get("id"):
                self.control_ids.add(a["id"] or "")
            else:
                self.controls_without_id.append(tag)
        if tag == "title":
            self.in_title = True
        elif tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self.heading_levels.append(int(tag[1]))
            if tag == "h1":
                self.in_h1 = True
                self.h1_count += 1
        elif tag == "meta":
            key = (a.get("name") or a.get("property") or "").lower()
            if key:
                self.meta.setdefault(key, []).append(a.get("content") or "")
        elif tag in {"a", "link"} and a.get("href"):
            self.links.append(a["href"] or "")
            if tag == "link" and "canonical" in (a.get("rel") or "").lower().split():
                self.meta.setdefault("canonical", []).append(a["href"] or "")
        elif tag in {"img", "script"} and a.get("src"):
            self.links.append(a["src"] or "")
            if tag == "img" and (
                "alt" not in a
                or (not (a.get("alt") or "").strip() and a.get("aria-hidden") != "true" and a.get("role") != "presentation")
            ):
                self.images_missing_alt.append(a.get("src") or "(unknown image)")
        elif tag == "nav":
            if a.get("aria-label"):
                self.nav_labels += 1
            if a.get("id") == "primary-navigation":
                self.has_primary_nav = True
        elif tag == "main":
            self.main_count += 1
        elif tag == "header":
            self.header_count += 1
        elif tag == "footer":
            self.footer_count += 1
        elif tag == "button" and "menu-toggle" in (a.get("class") or "").split():
            self.has_menu_button = True
            self.menu_button_controls = a.get("aria-controls") or ""
        elif tag == "script" and a.get("type") == "application/ld+json":
            self.in_jsonld = True
            self.jsonld_parts = []
        elif tag == "script" and GTM_ID in (a.get("src") or ""):
            self.gtm_mentions += 1
        elif tag == "iframe" and GTM_ID in (a.get("src") or ""):
            self.gtm_mentions += 1
        elif tag == "form" and a.get("id") == "contact-form":
            self.contact_form = True
        elif tag == "p" and "form-note" in (a.get("class") or "").split():
            self.form_note = True

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data)
        if self.in_h1:
            self.h1_parts.append(data)
        if self.in_jsonld:
            self.jsonld_parts.append(data)
        else:
            self.text_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self.in_title = False
        elif tag == "h1":
            self.in_h1 = False
        elif tag == "script" and self.in_jsonld:
            self.in_jsonld = False
            self.jsonld_blocks.append("".join(self.jsonld_parts).strip())
            self.jsonld_parts = []


def fail(message: str) -> None:
    ERRORS.append(message)


def resolve_local_target(root: Path, source: Path, raw_url: str) -> tuple[Path | None, str]:
    parsed = urlsplit(raw_url)
    if parsed.scheme in {"mailto", "tel", "javascript", "data"}:
        return None, ""
    if parsed.scheme in {"http", "https"}:
        if parsed.hostname not in INTERNAL_HOSTS:
            return None, ""
    elif parsed.netloc:
        return None, ""
    raw_path = unquote(parsed.path)
    if not raw_path:
        target = source
    elif raw_path.startswith("/"):
        target = root / raw_path.lstrip("/")
    else:
        target = source.parent / raw_path
    if target.is_dir():
        target = target / "index.html"
    if not target.suffix and not target.exists():
        target = target / "index.html"
    return target.resolve(), unquote(parsed.fragment)


def main() -> int:
    global ERRORS
    ERRORS = []
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "_site").resolve()
    if not root.is_dir():
        print(f"ERROR: generated site directory not found: {root}")
        return 2

    html_files = sorted(root.rglob("*.html"))
    canonical_pages = 0
    page_parsers: dict[Path, PageParser] = {}
    canonical_urls: set[str] = set()
    article_image_assets: dict[str, str] = {}
    article_page_count = 0

    for file in html_files:
        try:
            source = file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            fail(f"{file.relative_to(root)}: HTML is not UTF-8")
            continue
        parser = PageParser()
        parser.feed(source)
        page_parsers[file.resolve()] = parser
        rel = file.relative_to(root)
        # Google Search Console's HTML verification token is intentionally a bare file.
        if rel.as_posix() == "googlec26adc5a82f03703.html":
            continue
        robots = " ".join(parser.meta.get("robots", [])).lower()
        is_legacy_redirect = rel.as_posix() in LEGACY_REDIRECT_PATHS

        # Every HTML response, including legacy redirects and the 404 template, keeps GTM.
        if source.count(GTM_ID) < 2:
            fail(f"{rel}: expected GTM script and no-script iframe")

        if "noindex" in robots and not (is_legacy_redirect or rel.as_posix() == "404.html"):
            fail(f"{rel}: unexpected noindex directive on a canonical content page")

        if is_legacy_redirect:
            if "noindex" not in robots:
                fail(f"{rel}: legacy redirect must remain noindex to avoid duplicate indexing")
            if not "".join(parser.title_parts).strip():
                fail(f"{rel}: legacy redirect is missing a title")
            if not (parser.meta.get("description") or [""])[0].strip():
                fail(f"{rel}: legacy redirect is missing a meta description")
            redirect_canonical = (parser.meta.get("canonical") or [""])[0].strip()
            if not redirect_canonical.startswith("https://" + CANONICAL_HOST + "/"):
                fail(f"{rel}: legacy redirect canonical must use the canonical HTTPS host")
            continue

        title = "".join(parser.title_parts).strip()
        description = (parser.meta.get("description") or [""])[0].strip()
        canonical = (parser.meta.get("canonical") or [""])[0].strip()
        if not title:
            fail(f"{rel}: missing title")
        if not description:
            fail(f"{rel}: missing meta description")
        elif not 70 <= len(description) <= 180:
            fail(f"{rel}: meta description length {len(description)} is outside 70–180 characters")
        if not canonical:
            fail(f"{rel}: missing canonical URL")
        elif not canonical.startswith("https://" + CANONICAL_HOST + "/"):
            fail(f"{rel}: canonical URL must use HTTPS and the canonical host")
        elif canonical in canonical_urls:
            fail(f"{rel}: duplicate canonical URL {canonical}")
        else:
            canonical_urls.add(canonical)
        canonical_pages += 1

        if parser.h1_count != 1:
            fail(f"{rel}: expected exactly one H1, found {parser.h1_count}")
        if rel.as_posix() != "404.html" and (not robots or "index" not in robots or "noindex" in robots):
            fail(f"{rel}: canonical content page must be indexable")
        if parser.heading_levels:
            if parser.heading_levels[0] != 1:
                fail(f"{rel}: heading hierarchy must start with H1")
            previous_level = parser.heading_levels[0]
            for level in parser.heading_levels[1:]:
                if level > previous_level + 1:
                    fail(f"{rel}: heading hierarchy skips from H{previous_level} to H{level}")
                    break
                previous_level = level
        if not parser.has_primary_nav or not parser.has_menu_button:
            fail(f"{rel}: shared navigation or mobile menu toggle is missing")
        if parser.nav_labels == 0:
            fail(f"{rel}: navigation is missing an accessible aria-label")
        if not parser.html_lang:
            fail(f"{rel}: document language is missing from the html element")
        if parser.menu_button_controls != "primary-navigation" or "primary-navigation" not in parser.ids:
            fail(f"{rel}: mobile menu button does not control the primary navigation")
        if parser.main_count != 1:
            fail(f"{rel}: expected exactly one main landmark, found {parser.main_count}")
        if parser.header_count == 0 or parser.footer_count == 0:
            fail(f"{rel}: shared header or footer landmark is missing")
        if not any(urlsplit(link).scheme == "tel" for link in parser.links):
            fail(f"{rel}: shared phone contact action is missing")
        if parser.duplicate_ids:
            fail(f"{rel}: duplicate id attribute(s): {', '.join(parser.duplicate_ids)}")
        if r"\n" in "".join(parser.text_parts):
            fail(f"{rel}: visible page text contains a literal \\n escape instead of a line break")
        if parser.images_missing_alt:
            fail(f"{rel}: image(s) missing alt attribute: {', '.join(parser.images_missing_alt)}")
        og_title = (parser.meta.get("og:title") or [""])[0].strip()
        twitter_title = (parser.meta.get("twitter:title") or [""])[0].strip()
        og_url = (parser.meta.get("og:url") or [""])[0].strip()
        if not og_title or not parser.meta.get("og:description"):
            fail(f"{rel}: missing Open Graph title or description")
        og_images = parser.meta.get("og:image") or []
        twitter_images = parser.meta.get("twitter:image") or []
        if not og_images or not twitter_images:
            fail(f"{rel}: missing Open Graph or Twitter image")
        for image_url in og_images[:1] + twitter_images[:1]:
            image_parsed = urlsplit(image_url)
            if image_parsed.scheme != "https" or image_parsed.hostname != CANONICAL_HOST:
                fail(f"{rel}: social image URL must use HTTPS on the canonical host")
            image_target = root / unquote(image_parsed.path.lstrip("/"))
            if not image_target.is_file():
                fail(f"{rel}: social image does not resolve to a generated asset: {image_url}")
        if og_title and og_title != title:
            fail(f"{rel}: Open Graph title does not match the page title")
        if not twitter_title:
            fail(f"{rel}: missing Twitter title")
        elif twitter_title != title:
            fail(f"{rel}: Twitter title does not match the page title")
        if og_url and canonical and og_url != canonical:
            fail(f"{rel}: Open Graph URL does not match the canonical URL")

        parsed_jsonld: list[dict] = []
        for block in parser.jsonld_blocks:
            try:
                data = json.loads(block)
                if not isinstance(data, (dict, list)):
                    fail(f"{rel}: JSON-LD block is not an object or array")
                elif isinstance(data, dict):
                    graph = data.get("@graph", [])
                    if isinstance(graph, list):
                        parsed_jsonld.extend(node for node in graph if isinstance(node, dict))
                    else:
                        parsed_jsonld.append(data)
            except json.JSONDecodeError as exc:
                fail(f"{rel}: invalid JSON-LD ({exc})")

        is_blog_article = bool(rel.parts and rel.parts[0] == "blogs" and rel.as_posix() != "blogs/index.html")
        is_insights_article = bool(rel.parts and rel.parts[0] == "insights" and rel.as_posix() != "insights/index.html")
        if is_blog_article or is_insights_article:
            generated_html = file.read_text(encoding="utf-8")
            article_page_count += 1
            if 'class="article-feature-image"' not in generated_html:
                fail(f"{rel}: article is missing its visible featured image")
            # The article's featured image is intentionally shown once in the reading column.
            # Requiring the same file again as a decorative hero background created duplicate imagery.
            image_match = re.search(
                r'<figure class="article-feature-image"[^>]*>.*?<img[^>]+src="([^"]+)"',
                generated_html,
                flags=re.S,
            )
            if not image_match:
                fail(f"{rel}: article featured image source is missing")
            else:
                image_path = urlsplit(image_match.group(1)).path
                if image_path.startswith("/assets/blog-images/"):
                    image_target = root / image_path.lstrip("/")
                    if not image_target.is_file():
                        fail(f"{rel}: assigned article image file is missing: {image_path}")
                    if image_path in article_image_assets:
                        fail(
                            f"{rel}: article image is repeated; also assigned to "
                            f"{article_image_assets[image_path]}: {image_path}"
                        )
                    else:
                        article_image_assets[image_path] = rel.as_posix()
            if not parser.meta.get("article:published_time"):
                fail(f"{rel}: article is missing article:published_time")
            if not parser.meta.get("article:modified_time"):
                fail(f"{rel}: article is missing article:modified_time")
            if not parser.meta.get("keywords") or not (parser.meta.get("keywords") or [""])[0].strip():
                fail(f"{rel}: article is missing SEO keyword metadata")
            if not parser.meta.get("og:image:alt") or not (parser.meta.get("og:image:alt") or [""])[0].strip():
                fail(f"{rel}: article is missing Open Graph image alt text")
            article_nodes = [node for node in parsed_jsonld if node.get("@type") == "Article"]
            if not article_nodes:
                fail(f"{rel}: article is missing Article structured data")
            else:
                article = article_nodes[0]
                for field in ("headline", "description", "datePublished", "dateModified", "author", "publisher", "mainEntityOfPage", "image"):
                    if not article.get(field):
                        fail(f"{rel}: Article structured data is missing {field}")

    # Once local article images have been synced, every article must have one
    # distinct committed file. During an unmerged PR, the existing fallback is allowed.
    if article_image_assets and len(article_image_assets) != article_page_count:
        fail(
            "unique article image library is incomplete: "
            f"{len(article_image_assets)} local images for {article_page_count} articles"
        )

    # Validate local navigation, styles, scripts, images and in-page fragments.
    for file, parser in page_parsers.items():
        rel = file.relative_to(root)
        for raw_url in parser.links:
            parsed_url = urlsplit(raw_url)
            if parsed_url.scheme == "http":
                fail(f"{rel}: insecure HTTP link or asset reference: {raw_url}")
            target, fragment = resolve_local_target(root, file, raw_url)
            if target is None:
                continue
            if not target.exists():
                fail(f"{rel}: broken local reference {raw_url}")
                continue
            if fragment and target.suffix.lower() in {".html", ".htm"}:
                target_parser = page_parsers.get(target.resolve())
                if target_parser and fragment not in target_parser.ids:
                    fail(f"{rel}: missing fragment #{fragment} in {raw_url}")

    sitemap = root / "sitemap.xml"
    if not sitemap.exists():
        fail("sitemap.xml is missing")
    else:
        try:
            tree = ET.parse(sitemap)
            ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
            locations = [el.text or "" for el in tree.findall(".//sm:loc", ns)]
            if not locations:
                fail("sitemap.xml contains no URL entries")
            if len(locations) != len(set(locations)):
                fail("sitemap.xml contains duplicate URL entries")
            sitemap_urls = set(locations)
            for location in locations:
                location_url = urlsplit(location)
                if location_url.scheme != "https" or location_url.hostname != CANONICAL_HOST:
                    fail(f"sitemap URL must use the canonical HTTPS host: {location}")
                if location_url.path.endswith(".html"):
                    fail(f"sitemap should use clean URLs, not .html aliases: {location}")
                target, _ = resolve_local_target(root, root / "index.html", location)
                if target is not None and not target.exists():
                    fail(f"sitemap entry does not resolve to a generated file: {location}")
                target_parser = page_parsers.get(target.resolve()) if target is not None else None
                if target_parser:
                    target_robots = " ".join(target_parser.meta.get("robots", [])).lower()
                    if "noindex" in target_robots:
                        fail(f"sitemap includes a noindex page: {location}")

            # Every indexable page must be discoverable through the sitemap.
            # The separately verified Search Console token and noindex pages are excluded.
            for file, parser in page_parsers.items():
                rel = file.relative_to(root)
                robots_value = " ".join(parser.meta.get("robots", [])).lower()
                canonical = (parser.meta.get("canonical") or [""])[0].strip()
                if rel.as_posix() == "googlec26adc5a82f03703.html" or "noindex" in robots_value:
                    continue
                if canonical and canonical not in sitemap_urls:
                    fail(f"{rel}: indexable canonical URL is missing from sitemap")

                # Blog articles may be featured on the homepage and linked from shared navigation.
                # Keep the public directory as the complete index of every standalone blog page.
                if rel.parts and rel.parts[0] == "blogs" and rel.as_posix() != "blogs/index.html":
                    if canonical and canonical not in sitemap_urls:
                        fail(f"{rel}: blog canonical URL is missing from sitemap")

            # Every indexable page should provide a visible path to the Blog Library.
            for file, parser in page_parsers.items():
                rel = file.relative_to(root)
                robots_value = " ".join(parser.meta.get("robots", [])).lower()
                if rel.as_posix() == "googlec26adc5a82f03703.html" or "noindex" in robots_value:
                    continue
                blog_links = [urlsplit(raw_url).path for raw_url in parser.links]
                if "/blogs/" not in blog_links:
                    fail(f"{rel}: shared Blog Library navigation link is missing")

            # The Blog Library should list every standalone blog article page.
            blog_index_file = root / "blogs" / "index.html"
            blog_index_parser = page_parsers.get(blog_index_file.resolve())
            if blog_index_parser is None:
                fail("public Blog Library page /blogs/ is missing")
            else:
                archive_paths = {urlsplit(raw_url).path for raw_url in blog_index_parser.links}
                for file, parser in page_parsers.items():
                    rel = file.relative_to(root)
                    if rel.parts and rel.parts[0] == "blogs" and rel.as_posix() != "blogs/index.html":
                        canonical = (parser.meta.get("canonical") or [""])[0].strip()
                        article_path = urlsplit(canonical).path
                        if article_path and article_path not in archive_paths:
                            fail(f"{rel}: article is missing from the public Blog Library page")
        except ET.ParseError as exc:
            fail(f"sitemap.xml is invalid XML: {exc}")

    robots_path = root / "robots.txt"
    if not robots_path.exists():
        fail("robots.txt is missing")
    else:
        robots_text = robots_path.read_text(encoding="utf-8")
        if "User-agent: *" not in robots_text or "Allow: /" not in robots_text:
            fail("robots.txt must allow public website crawling")
        if "Disallow: /404.html" not in robots_text:
            fail("robots.txt should exclude the 404 response")
        if "Sitemap: https://sunkinggroup.org/sitemap.xml" not in robots_text:
            fail("robots.txt does not advertise the canonical XML sitemap")
    if not (root / "assets" / "site.css").exists():
        fail("assets/site.css is missing from generated site")
    if not (root / "assets" / "site.js").exists():
        fail("assets/site.js is missing from generated site")
    logo_path = root / "assets" / "logo.svg"
    if not logo_path.is_file():
        fail("assets/logo.svg is missing from generated site")
    elif logo_path.stat().st_size > 5_000:
        fail("assets/logo.svg should remain a small, cacheable brand asset")

    primary_logo_path = root / "logo_of_sunking_group.jpeg"
    if not primary_logo_path.is_file():
        fail("logo_of_sunking_group.jpeg is missing from generated site")
    else:
        primary_logo_bytes = primary_logo_path.read_bytes()
        if len(primary_logo_bytes) > 120_000:
            fail("Primary SUNKING GROUP logo exceeds the 120 KB performance budget")
        if len(primary_logo_bytes) < 4 or primary_logo_bytes[:3] != b"\xff\xd8\xff":
            fail("Primary SUNKING GROUP logo is not a valid JPEG")
        else:
            frame_markers = {
                0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
            }
            logo_width = logo_height = None
            position = 2
            while position + 9 < len(primary_logo_bytes):
                if primary_logo_bytes[position] != 0xFF:
                    position += 1
                    continue
                marker_position = position + 1
                while marker_position < len(primary_logo_bytes) and primary_logo_bytes[marker_position] == 0xFF:
                    marker_position += 1
                if marker_position >= len(primary_logo_bytes):
                    break
                marker = primary_logo_bytes[marker_position]
                if marker in frame_markers:
                    logo_height = int.from_bytes(primary_logo_bytes[marker_position + 4:marker_position + 6], "big")
                    logo_width = int.from_bytes(primary_logo_bytes[marker_position + 6:marker_position + 8], "big")
                    break
                if marker in {0xD8, 0xD9} or 0xD0 <= marker <= 0xD7:
                    position = marker_position + 1
                    continue
                segment_length = int.from_bytes(primary_logo_bytes[marker_position + 1:marker_position + 3], "big")
                if segment_length < 2:
                    break
                position = marker_position + 1 + segment_length
            if (logo_width, logo_height) != (659, 661):
                fail(f"Primary SUNKING GROUP logo must be 659x661, found {logo_width}x{logo_height}")
    og_path = root / "assets" / "og-image.png"
    if not og_path.is_file():
        fail("assets/og-image.png is missing from generated site")
    else:
        og_bytes = og_path.read_bytes()
        if len(og_bytes) > 200_000:
            fail("Open Graph PNG exceeds the 200 KB performance budget")
        if len(og_bytes) < 24 or og_bytes[:8] != b"\x89PNG\r\n\x1a\n":
            fail("Open Graph image is not a valid PNG")
        else:
            og_width = int.from_bytes(og_bytes[16:20], "big")
            og_height = int.from_bytes(og_bytes[20:24], "big")
            if (og_width, og_height) != (1200, 630):
                fail(f"Open Graph image must be 1200x630, found {og_width}x{og_height}")
    favicon_path = root / "favicon.svg"
    if not favicon_path.is_file():
        fail("favicon.svg is missing from generated site")

    contact = page_parsers.get((root / "contact" / "index.html").resolve())
    if contact and not contact.contact_form:
        fail("contact page does not contain #contact-form")
    if contact and not contact.form_note:
        fail("contact page does not explain the static email-draft behaviour")
    if contact:
        unlabeled = sorted(contact.control_ids - contact.label_for)
        if contact.controls_without_id:
            fail(f"contact page has form control(s) without an id: {', '.join(contact.controls_without_id)}")
        if unlabeled:
            fail(f"contact page has form control(s) without an associated label: {', '.join(unlabeled)}")

    site_js = root / "assets" / "site.js"
    if site_js.exists():
        js_source = site_js.read_text(encoding="utf-8")
        for required in ("const interestAliases", "training:'Leadership and team training'", "consulting:'Business consulting'", "research:'Research and publications'", "event:'sunking_call_click'", "event:'sunking_enquiry_email_draft_opened'"):
            if required not in js_source:
                fail(f"assets/site.js is missing contact-form query mapping: {required}")
    else:
        fail("assets/site.js is missing contact-form query mapping checks")

    print(f"Checked {len(html_files)} generated HTML files; {canonical_pages} indexable/utility pages.")
    if ERRORS:
        print(f"Found {len(ERRORS)} issue(s):")
        for error in ERRORS:
            print(f" - {error}")
        return 1
    print("PASS: metadata, indexability, HTTPS canonicals, heading hierarchy, GTM on all HTML pages, image alt text, Open Graph assets, JSON-LD, local links, robots.txt and complete clean-URL sitemap coverage.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
