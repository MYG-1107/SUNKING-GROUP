#!/usr/bin/env python3
"""Dependency-free static QA checks for the generated SUNKING GROUP site."""
from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

INTERNAL_HOSTS = {"sunkinggroup.org", "www.sunkinggroup.org"}
GTM_ID = "GTM-PV8P6DSV"


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.h1_parts: list[str] = []
        self.h1_count = 0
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
        elif tag == "h1":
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
        elif tag == "img" and "alt" not in a:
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
        is_legacy_redirect = "noindex" in robots and rel.name != "404.html"

        if is_legacy_redirect:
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
        elif canonical in canonical_urls:
            fail(f"{rel}: duplicate canonical URL {canonical}")
        else:
            canonical_urls.add(canonical)
        canonical_pages += 1

        if parser.h1_count != 1:
            fail(f"{rel}: expected exactly one H1, found {parser.h1_count}")
        if source.count(GTM_ID) < 2:
            fail(f"{rel}: expected GTM script and no-script iframe")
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
        elif og_title != title:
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

        if rel.parts and rel.parts[0] == "blogs":
            if not parser.meta.get("article:published_time"):
                fail(f"{rel}: blog article is missing article:published_time")
            if not parser.meta.get("article:modified_time"):
                fail(f"{rel}: blog article is missing article:modified_time")
            article_nodes = [node for node in parsed_jsonld if node.get("@type") == "Article"]
            if not article_nodes:
                fail(f"{rel}: blog article is missing Article structured data")
            else:
                article = article_nodes[0]
                for field in ("headline", "description", "datePublished", "dateModified", "author", "publisher", "mainEntityOfPage"):
                    if not article.get(field):
                        fail(f"{rel}: Article structured data is missing {field}")

    # Validate local navigation, styles, scripts, images and in-page fragments.
    for file, parser in page_parsers.items():
        rel = file.relative_to(root)
        for raw_url in parser.links:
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

                # Blog articles are deliberately unlisted in public navigation and page content.
                if rel.parts and rel.parts[0] == "blogs":
                    if canonical and canonical not in sitemap_urls:
                        fail(f"{rel}: blog canonical URL is missing from sitemap")
                else:
                    for raw_url in parser.links:
                        parsed = urlsplit(raw_url)
                        if parsed.path.startswith("/blogs/"):
                            fail(f"{rel}: unlisted blog page is linked from a public site page: {raw_url}")
        except ET.ParseError as exc:
            fail(f"sitemap.xml is invalid XML: {exc}")

    robots_path = root / "robots.txt"
    if not robots_path.exists():
        fail("robots.txt is missing")
    else:
        robots_text = robots_path.read_text(encoding="utf-8")
        if "Sitemap: https://sunkinggroup.org/sitemap.xml" not in robots_text:
            fail("robots.txt does not advertise the canonical XML sitemap")
    if not (root / "assets" / "site.css").exists():
        fail("assets/site.css is missing from generated site")
    if not (root / "assets" / "site.js").exists():
        fail("assets/site.js is missing from generated site")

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
        for required in ("const interestAliases", "training:'Leadership and team training'", "consulting:'Business consulting'", "research:'Research and publications'"):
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
    print("PASS: metadata, social titles, landmarks, labels, canonical URLs, GTM, navigation, images, JSON-LD, local links and complete sitemap coverage.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
