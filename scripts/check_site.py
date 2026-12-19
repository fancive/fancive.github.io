"""Check a clean Hugo build offline. Only the Python standard library is needed."""

import json
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from typing import Optional
from urllib.parse import unquote, urljoin, urlsplit


def srcset_urls(value: str) -> list[str]:
    """Collect candidate URLs without validating density or width descriptors."""
    whitespace = " \t\n\f\r"
    urls = []
    pos = 0
    while pos < len(value):
        if value[pos] in whitespace + ",":
            pos += 1
            continue
        # Read up to whitespace. Only trailing commas terminate a bare URL.
        start = pos
        while pos < len(value) and value[pos] not in whitespace:
            pos += 1
        token = value[start:pos]
        urls.append(token.rstrip(","))
        if token.endswith(","):
            continue

        # Skip descriptors until the next comma outside parentheses.
        in_parens = False
        while pos < len(value):
            char = value[pos]
            pos += 1
            if char == "," and not in_parens:
                break
            if char in "()":
                in_parens = char == "("
    return urls


class Page(HTMLParser):
    def __init__(self, path: Path):
        super().__init__()
        self.ids = set()
        self.urls = []
        self.has_main = False
        self.headings = 0
        self.feed_entries = []
        try:
            text = path.read_text(encoding="utf-8")
            if not text.strip():
                raise ValueError("empty file")
            self.feed(text)
            self.close()
        except (OSError, ValueError, AssertionError) as exc:
            raise SystemExit(f"{path}: invalid HTML: {exc}") from exc

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "main":
            self.has_main = True
        if tag == "h1":
            self.headings += 1
        for key in ("href", "src"):
            if key in attrs:
                self.urls.append(attrs[key])
        if tag == "meta" and attrs.get("property") == "og:image":
            self.urls.append(attrs.get("content"))
        if "srcset" in attrs:
            self.urls.extend(srcset_urls(attrs["srcset"] or "") or [""])
        if tag == "a" and "entry-title-link" in (attrs.get("class") or "").split():
            self.feed_entries.append(attrs.get("href"))


def read_xml(path: Path) -> ET.Element:
    try:
        return ET.parse(path).getroot()
    except (OSError, ET.ParseError, LookupError, ValueError) as exc:
        raise SystemExit(f"{path}: cannot read XML: {exc}") from exc


def read_index(path: Path) -> list:
    try:
        records = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as exc:
        raise SystemExit(f"{path}: cannot read JSON: {exc}") from exc
    if not isinstance(records, list) or not records:
        raise SystemExit(f"{path}: expected a non-empty array")
    for number, item in enumerate(records, 1):
        source = f"{path.name} record {number}"
        if not isinstance(item, dict):
            raise SystemExit(f"{source}: expected an object")
        for field in ("title", "permalink", "content", "summary", "date"):
            if not isinstance(item.get(field), str):
                raise SystemExit(f"{source}: {field} must be a string")
            if field in ("title", "permalink", "date") and not item[field].strip():
                raise SystemExit(f"{source}: empty {field}")
        for field in ("tags", "categories"):
            values = item.get(field)
            if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
                raise SystemExit(f"{source}: {field} must be an array of strings")
    return records


def check(root: Path) -> None:
    rss = read_xml(root / "index.xml")
    base = (rss.findtext("channel/link") or "").strip()
    try:
        home = urlsplit(base)
        if (home.scheme not in ("http", "https") or not home.hostname or home.username is not None
                or re.search(r"[\s\\]", base) or home.port == 0):
            raise ValueError("expected an absolute HTTP(S) homepage link")
    except ValueError as exc:
        raise SystemExit(f"index.xml: invalid channel/link: {exc}") from exc

    errors = set()
    missing = {}
    pages = {p.relative_to(root): Page(p) for p in root.rglob("*.html")}
    for name in ("index.html", "search/index.html", "archives/index.html"):
        page = pages.get(Path(name))
        if not page or not page.has_main:
            errors.add(f"{name}: missing page or <main>")

    def check_url(source: Path, href: Optional[str], *, local=False) -> Optional[Path]:
        try:
            if not href or not href.strip():
                raise ValueError("empty URL")
            raw = urlsplit(href)
            if (raw.scheme in ("http", "https") or href.startswith("//")) and not raw.hostname:
                raise ValueError("missing host")
            target = urlsplit(urljoin(urljoin(base, source.as_posix()), href))
            if target.netloc.lower() != home.netloc.lower() or target.scheme not in ("http", "https"):
                if local:
                    raise ValueError("expected a local URL")
                return None
            if source == Path("index.json") and not (raw.netloc or href.startswith("/")):
                raise ValueError("expected a root-relative or absolute permalink")
            if re.search(r"\s|%(?![0-9a-fA-F]{2})", href):
                raise ValueError("invalid URL")
            decoded = unquote(target.path, errors="strict")
            path = Path(decoded.lstrip("/"))
            if ".." in path.parts or re.search(r"[\x00-\x1f\\]", decoded):
                raise ValueError("invalid path")
            if decoded.endswith("/") or (root / path).is_dir():
                path /= "index.html"
            if not (root / path).is_file():
                missing.setdefault(path, source)
                return None
            if target.fragment and path in pages and unquote(target.fragment) not in pages[path].ids:
                errors.add(f"{source}: missing anchor {href}")
            return path
        except (ValueError, OSError) as exc:
            errors.add(f"{source}: {exc}: {href!r}")
            return None

    def page_target(source: Path, href: Optional[str]) -> Optional[Path]:
        path = check_url(source, href, local=True)
        if path is not None and path not in pages:
            errors.add(f"{source}: expected an HTML page at {path}")
        return path

    entries = []
    for path, page in pages.items():
        # Hugo redirects have no <main>.
        if page.has_main and page.headings != 1:
            errors.add(f"{path}: expected one h1, got {page.headings}")
        for href in page.urls:
            check_url(path, href)
        if path == Path("index.html") or (len(path.parts) == 3 and path.match("page/*/index.html")):
            entries.extend(page_target(path, href) for href in page.feed_entries)
    if not entries or len(entries) != len(set(entries)):
        errors.add("Home feed is empty or contains duplicate posts across pages")

    index = read_index(root / "index.json")
    seen = set()
    for item in index:
        path = page_target(Path("index.json"), item["permalink"])
        if path is not None and path in seen:
            errors.add(f"index.json: duplicate target {path}")
        seen.add(path)

    if not (root / "sitemap.xml").is_file():
        errors.add("Missing sitemap.xml")
    for path in root.rglob("*.xml"):
        source = path.relative_to(root)
        tree = rss if source == Path("index.xml") else read_xml(path)
        locations = tree.findall(".//{*}loc")
        if source == Path("sitemap.xml") and not locations:
            errors.add("sitemap.xml: no locations")
        for link in locations:
            check_url(source, link.text, local=True)
        for item in tree.findall("./channel/item"):
            check_url(source, item.findtext("link"), local=True)
    for target, source in missing.items():
        errors.add(f"{source}: missing {target}")
    if errors:
        raise SystemExit("\n".join(sorted(errors)))
    print(f"Checked {sum(p.has_main for p in pages.values())} pages, "
          f"{len(entries)} home entries and {len(index)} search records.")


if __name__ == "__main__":
    check(Path(sys.argv[1] if len(sys.argv) > 1 else "public"))
