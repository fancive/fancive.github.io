"""Offline regression tests against tiny, disposable Hugo outputs."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from check_site import check


BASE = "https://example.org/"
ENTRY = '<a class="entry-title-link" href="/post/">文章</a>'
RECORD = {
    "title": "文章", "permalink": BASE + "post/", "date": "2026.03.01",
    "content": "正文", "summary": "", "categories": [], "tags": ["中文"],
}


class SiteTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.write("index.xml", f"<rss><channel><link>{BASE}</link>"
                   f"<item><link>{BASE}post/</link></item></channel></rss>")
        self.write("sitemap.xml", f"<urlset><url><loc>{BASE}</loc></url></urlset>")
        self.write("index.json", json.dumps([RECORD]))
        self.page("index.html", ENTRY)
        self.page("search/index.html")
        self.page("archives/index.html")
        self.page("post/index.html", '<p id="正文">文章</p>')
        self.write("photo.png", "image")

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")

    def page(self, name, body=""):
        self.write(name, f"<main><h1>标题</h1>{body}</main>")

    def fails(self, message):
        with redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as error:
            check(self.root)
        self.assertIn(message, str(error.exception))

    def test_valid_site(self):
        self.page("hidden/index.html", '<a href="../post/#%E6%AD%A3%E6%96%87">正文</a>'
                  '<a href="https://other.example/">外链</a>'
                  '<img srcset="/photo.png 1x, ../photo.png?large 2x">')
        self.write("alias/index.html", '<link rel="canonical" href="/post/">')
        with redirect_stdout(io.StringIO()) as output:
            check(self.root)
        self.assertIn("1 search records", output.getvalue())

    def test_missing_required_outputs(self):
        for name in ("index.json", "index.xml", "sitemap.xml", "index.html",
                     "search/index.html", "archives/index.html"):
            with self.subTest(name=name):
                path = self.root / name
                original = path.read_bytes()
                path.unlink()
                self.fails(name)
                path.write_bytes(original)

    def test_bad_files(self):
        for name, value in (("index.json", "{"), ("index.json", ""), ("index.xml", "<rss>"),
                            ("index.xml", "<rss/>"), ("sitemap.xml", "<urlset/>"),
                            ("sitemap.xml", "<"), ("archives/index.html", ""),
                            ("post/index.html", " "), ("search/index.html", "<html></html>")):
            with self.subTest(name=name, value=value):
                path = self.root / name
                original = path.read_bytes()
                self.write(name, value)
                self.fails(name)
                path.write_bytes(original)

    def test_invalid_index(self):
        for value in (None, {}, [], [None], [{}], ["string"]):
            with self.subTest(value=value):
                self.write("index.json", json.dumps(value))
                self.fails("index.json")

    def test_invalid_record_fields(self):
        for field in RECORD:
            with self.subTest(missing=field):
                item = RECORD.copy()
                del item[field]
                self.write("index.json", json.dumps([item]))
                self.fails(field)
        for field, value in (("title", " "), ("title", 1), ("content", []),
                             ("summary", None), ("date", 1), ("permalink", {}),
                             ("tags", "tag"), ("tags", [3]), ("categories", [None])):
            with self.subTest(field=field, value=value):
                self.write("index.json", json.dumps([{**RECORD, field: value}]))
                self.fails(field)

    def test_bad_search_urls(self):
        for url in ("", "https://other.example/post/", "//other.example/post/",
                    "javascript:void(0)", "https://[", "/%00/", "/%2e%2e/post/",
                    "/missing/", "/photo.png", "#anchor", "//", "/post/index.html/"):
            with self.subTest(url=url):
                self.write("index.json", json.dumps([{**RECORD, "permalink": url}]))
                self.fails("index.json")

    def test_duplicate_targets(self):
        alias = "/%70ost/index.html?source=home#正文"
        self.page("page/2/index.html", ENTRY.replace("/post/", alias))
        self.fails("duplicate")
        self.page("page/2/index.html")
        self.write("index.json", json.dumps([RECORD, {**RECORD, "permalink": alias}]))
        self.fails("duplicate")

    def test_invalid_home_feed(self):
        self.page("index.html")
        self.fails("Home feed is empty")
        for url in ("", "https://other.example/", "/photo.png"):
            with self.subTest(url=url):
                self.page("index.html", ENTRY.replace("/post/", url))
                self.fails("index.html")

    def test_srcset_commas_in_urls(self):
        self.write("photo,large.png", "image")
        self.page("archives/index.html",
                  '<img srcset="data:image/png;base64,AAAA 1x, /photo.png?size=600,400 2x">'
                  '<img srcset="/photo,large.png, /photo.png">')
        with redirect_stdout(io.StringIO()):
            check(self.root)

    def test_srcset_missing_candidate(self):
        for srcset in ("/photo.png, /lost,large.png",
                       "data:image/png;base64,AAAA 1x,/lost,large.png 2x"):
            with self.subTest(srcset=srcset):
                self.page("archives/index.html", f'<img srcset="{srcset}">')
                self.fails("missing lost,large.png")

    def test_broken_links(self):
        for body, message in (
            ('<img srcset="/photo.png 1x, /lost.jpg 2x">', "lost.jpg"),
            ('<img srcset="data:image/png;base64,AAAA 1x, /lost.jpg 2x">', "lost.jpg"),
            ('<a href="/post/#missing">link</a>', "missing anchor"),
            ('<a href="../gone/">link</a>', "gone"),
            ('<img src="/missing.png">', "missing.png"),
            ('<meta property="og:image">', "post/index.html"),
            ("<h1>extra</h1>", "one h1"),
        ):
            with self.subTest(body=body):
                self.page("post/index.html", body)
                self.fails(message)

    def test_broken_xml_link(self):
        self.write("sitemap.xml", "<urlset><url><loc>/gone/</loc></url></urlset>")
        self.fails("gone")
