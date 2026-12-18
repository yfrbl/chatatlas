import unittest

from chatatlas import formatting
from chatatlas.ui import markdown


class RichTest(unittest.TestCase):
    def setUp(self):
        self.md = formatting.renderer()

    def test_grouped_sources(self):
        marker = "\ue200cite\ue202turn2search1\ue202turn2search2\ue201"
        items = [
            {
                "url": "https://example.org/a",
                "title": "<Test>",
                "snippet": "Kurzfassung",
            },
            {"url": "https://example.org/b"},
            {"url": "javascript:alert(1)"},
        ]
        metadata = {"content_references": [{"matched_text": marker, "items": items}]}
        html = markdown(self.md, "Text" + marker + marker, metadata)
        self.assertIn("example.org +1", html)
        self.assertIn("Kurzfassung", html)
        self.assertIn("&lt;Test&gt;", html)
        self.assertEqual(html.count("2 Quellen"), 1)
        self.assertNotIn("javascript:", html)
        self.assertNotIn("example.org", markdown(self.md, marker))

    def test_entity_and_image_search(self):
        marker = '\ue200entity\ue202["place","Berlin","<b>Hauptstadt</b>"]\ue201'
        html = markdown(
            self.md,
            marker
            + '\n\n\ue200image_group\ue202{"query":["Museumsinsel","Spree"]}\ue201',
        )
        self.assertIn('data-info="&lt;b&gt;Hauptstadt&lt;/b&gt;"', html)
        self.assertIn("Museumsinsel · Spree", html)
        self.assertNotIn("\ue200", html)
        self.assertNotIn("<img", html)
        self.assertNotIn(
            "<button", markdown(self.md, "[" + marker + "](https://example.org)")
        )

    def test_math_and_code(self):
        html = markdown(self.md, r"$x^2$ und \(a+b\) sowie $10 und $20. ")
        self.assertEqual(html.count("<math "), 2)
        self.assertIn("$10 und $20", html)
