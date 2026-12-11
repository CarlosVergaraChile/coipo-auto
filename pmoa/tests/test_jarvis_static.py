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
        labels = {attrs["for"] for attrs in page.attributes("label")}
        self.assertIn(page.attributes("textarea")[0]["id"], labels)

    def test_real_handoffs_and_assets_within_jarvis_path(self):
        page = Page()
        self.assertEqual(
            {attrs["href"] for attrs in page.attributes("a")},
            {
                "https://gemini.google.com/",
                "https://github.com/CarlosVergaraChile/coipo-auto/issues/53",
                "https://github.com/CarlosVergaraChile/coipo-auto/issues/54",
            },
        )
        assets = [attrs["href"] for attrs in page.attributes("link")]
        assets += [attrs["src"] for attrs in page.attributes("script")]
        self.assertEqual([a.split("?")[0] for a in assets], ["./styles.css", "./app.js"])
        for asset in assets:
            self.assertTrue((JARVIS / asset.split("?")[0]).is_file())

    def test_no_client_storage_or_embedded_secrets(self):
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
        for inp in page.attributes("input"):
            self.assertEqual(inp["autocomplete"], "off")
        for btn in page.attributes("button"):
            self.assertEqual(btn["type"], "button")
        html = (JARVIS / "index.html").read_text(encoding="utf-8")
        script = (JARVIS / "app.js").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"\b(localStorage|sessionStorage)\b", script))
        self.assertIsNone(re.search(r"(AIza|ghp_|sk-)", html + script))


if __name__ == "__main__":
    unittest.main()
