import re
import unittest
from html.parser import HTMLParser
from pathlib import Path


JARVIS = Path(__file__).resolve().parents[2] / "jarvis"


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.elements = []
        self.feed((JARVIS / "index.html").read_text(encoding="utf-8"))

    def attributes(self, element):
        return [attributes for tag, attributes in self.elements if tag == element]

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))


class JarvisStaticTests(unittest.TestCase):
    def test_android_viewport_and_four_named_sections(self):
        page = Page()
        metadata = {attrs.get("name"): attrs.get("content") for attrs in page.attributes("meta")}
        self.assertEqual(metadata["viewport"], "width=device-width, initial-scale=1")
        self.assertEqual(page.attributes("html")[0]["lang"], "es")
        heading_ids = {attrs["id"] for attrs in page.attributes("h2")}
        self.assertEqual(
            [attrs["aria-labelledby"] for attrs in page.attributes("section")],
            ["instructions-title", "decisions-title", "results-title", "work-title"],
        )
        self.assertEqual(
            heading_ids,
            {attrs["aria-labelledby"] for attrs in page.attributes("section")},
        )
        self.assertEqual(page.attributes("label")[0]["for"], page.attributes("textarea")[0]["id"])

    def test_real_handoffs_and_assets_within_jarvis_path(self):
        page = Page()
        self.assertEqual(
            {attrs["href"] for attrs in page.attributes("a")},
            {
                "https://chatgpt.com/",
                "https://github.com/CarlosVergaraChile/coipo-auto/issues/53",
                "https://github.com/CarlosVergaraChile/coipo-auto/issues/54",
            },
        )
        assets = [attrs["href"] for attrs in page.attributes("link")]
        assets += [attrs["src"] for attrs in page.attributes("script")]
        self.assertEqual(assets, ["./styles.css", "./app.js"])
        for asset in assets:
            self.assertTrue((JARVIS / asset).is_file())

    def test_public_page_cannot_submit_instructions(self):
        page = Page()
        policies = [
            attrs["content"]
            for attrs in page.attributes("meta")
            if attrs.get("http-equiv") == "Content-Security-Policy"
        ]
        self.assertEqual(len(policies), 1)
        self.assertIn("default-src 'none'", policies[0])
        self.assertIn("form-action 'none'", policies[0])
        self.assertFalse(page.attributes("form"))
        self.assertEqual(page.attributes("textarea")[0]["autocomplete"], "off")
        self.assertEqual(page.attributes("button")[0]["type"], "button")
        script = (JARVIS / "app.js").read_text(encoding="utf-8")
        self.assertIsNone(
            re.search(r"\b(fetch|XMLHttpRequest|WebSocket|sendBeacon|localStorage|sessionStorage)\b", script)
        )


if __name__ == "__main__":
    unittest.main()
