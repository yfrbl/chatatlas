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

    def test_user_markdown_and_checklists(self):
        from chatatlas.ui import thread

        html = thread(
            [
                (
                    "user",
                    "**Aufgaben**\n\n- [x] Fertig\n- [ ] Offen\n\n<script>test()</script>",
                    [],
                    {},
                )
            ],
            {},
        )
        self.assertIn("<strong>Aufgaben</strong>", html)
        self.assertIn("☑ Fertig", html)
        self.assertIn("☐ Offen", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)

    def test_export_markers_and_writing(self):
        marker = ":contentReference[oaicite:0]{index=0}"
        text = (
            ':::writing{variant="email" id="123"}\n\ue203**Hallo**\ue204\ue206 '
            + marker
            + "\n:::\n\nEnde"
        )
        html = markdown(
            self.md, text, {"content_references": [{"url": "https://example.org/a"}]}
        )
        self.assertIn('<div class="writing-block">', html)
        self.assertIn("<strong>Hallo</strong>", html)
        self.assertIn('href="https://example.org/a"', html)
        self.assertIn("</div>\n<p>Ende</p>", html)
        for raw in (":::", "contentReference", "\ue203", "\ue204", "\ue206"):
            self.assertNotIn(raw, html)
        self.assertIn(marker, markdown(self.md, f"`{marker}`"))
        self.assertIn(":::writing", markdown(self.md, f"```\n{text}\n```"))
        self.assertIn(":::writing", markdown(self.md, ":::writing{}\nUnvollständig"))

    def test_citation_fallbacks(self):
        text = '::chatgpt-content-reference{index="7" source_message_id="test"}'
        html = markdown(
            self.md, text + " 【3†source】 [oai_citation:0‡Demo](https://example.org)"
        )
        self.assertNotIn("source_message_id", html)
        self.assertNotIn("oai_citation", html)
        self.assertIn(">Demo</a>", html)
        self.assertEqual(html.count("Quelle nicht verfügbar"), 2)

    def test_offline_image(self):
        html = markdown(self.md, "![<test>](https://example.org/a.png)")
        self.assertNotIn("<img", html)
        self.assertNotIn("<test>", html)
        self.assertIn('href="https://example.org/a.png"', html)
        nested = markdown(
            self.md, "[![Demo](https://example.org/a.png)](https://example.org)"
        )
        self.assertEqual(nested.count("<a "), 1)

    def test_sandbox_file(self):
        from pathlib import Path

        from chatatlas.archive import render
        from chatatlas.ui import thread
        from tests.test_features import chat

        target = "objects/ab/" + ("a" * 64) + ".pdf"
        row = chat("demo", "[**Export**](sandbox:/mnt/data/My%20file.pdf)")
        lookup = {"My file.pdf": {"object": target, "name": "My file.pdf"}}

        def show(files):
            turns = render(
                row, row.copy(), Path("chats/demo"), files, selected="conversation.md"
            )
            return thread(turns, {})

        html = show(lookup)
        self.assertEqual(html.count(target), 1)
        self.assertIn('download="My file.pdf"', html)
        self.assertIn("<strong>Export</strong>", html)
        self.assertNotIn("sandbox:", html)
        self.assertIn('class="missing-attachment"', show({}))
        self.assertNotIn("sandbox:", show({}))

    def test_attachment_after_unclosed_code(self):
        html = markdown(
            self.md, "```python\nprint(1)", attachments=["[Demo](../../objects/a.txt)"]
        )
        self.assertLess(html.index("</pre>"), html.index('href="objects/a.txt"'))

    def test_only_tool_directed_code_collapses(self):
        from pathlib import Path

        from chatatlas.archive import render
        from chatatlas.ui import thread
        from tests.test_features import chat

        row = chat("example", "")
        msg = row["mapping"]["a"]["message"]
        msg["content"] = {
            "content_type": "code",
            "language": "python",
            "text": "print(42)",
        }
        for recipient, collapsed in [("python", True), ("all", False)]:
            msg["recipient"] = recipient
            turns = render(
                row, row.copy(), Path("chats/demo"), {}, selected="conversation.md"
            )
            html = thread(turns, {})
            self.assertEqual("<details><summary>Werkzeugaufruf" in html, collapsed)
            self.assertIn("42", html)
