import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from chatatlas.archive import convert, git, load
from chatatlas.ui import page
from chatatlas.viewer import create_app


def fixture(base):
    src = base / "input"
    src.mkdir()
    root = base / "archive"
    nodes = {}
    for i in range(65):
        nodes[str(i)] = {
            "parent": str(i - 1) if i else None,
            "message": {
                "author": {"role": "assistant"},
                "content": {
                    "parts": [f"Nachricht {i}" + (" Sternbild" if i in (0, 62) else "")]
                },
                "metadata": {"model_slug": "auto", "resolved_model_slug": "test-model"},
            },
        }
    (src / "conversations.json").write_text(
        json.dumps(
            [
                {
                    "id": "chat",
                    "mapping": nodes,
                    "title": "Astronomie",
                    "project_name": "Fotografie",
                    "create_time": 1704067200,
                    "current_node": "64",
                }
            ]
        )
    )
    for i in range(2):
        task = {
            "id": str(i),
            "title": "Entwurf " + str(i),
            "extra": True,
            "turns": [
                {
                    "role": "user",
                    "input_items": [{"content": [{"text": "Lösung gesucht"}]}],
                },
                {
                    "role": "assistant",
                    "output_items": [{"content": "**Antwort**", "diff": "+added"}],
                    "branch_name": "demo",
                    "turn_status": "TaskTurnStatusEnum.COMPLETED",
                },
            ],
        }
        (src / f"codex-00{i}.json").write_text(
            json.dumps({"conversations": [task]} if i else [task])
        )
    (src / "user_settings.json").write_text(
        json.dumps(
            [
                {
                    "settings": {
                        "default_model_config": {"model": "demo-model"},
                        "unrelated": "secret",
                    }
                }
            ]
        )
    )
    (src / "index.html").write_text(
        """filename:"codex.json",description:"Demo",fields:JSON.parse('[{"field_name":"extra","field_description":"Demo <b>field</b>"}]')"""
    )
    (src / "test.html").write_text("<script>alert(1)</script>")
    (src / "data.csv").write_text("title,id\nDemo,123\n")
    with patch("chatatlas.archive.sync_projects", return_value=""):
        convert(root, [src], False)
    return root


class Views(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = fixture(Path(tmp.name))
        cls.m = load(cls.root)

    def view(self, **args):
        return (
            page(self.root, self.m, args)
            .split("<section>", 1)[1]
            .rsplit("</section>", 1)[0]
        )

    def test_markdown_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = fixture(base)
            folder = root / load(root)["chats"]["chat"]["folder"]
            previous = (folder / "conversation.md").read_bytes()
            revision = git(root, "rev-parse", "HEAD")
            source = base / "input" / "conversations.json"
            chats = json.loads(source.read_text())
            chat = chats[0]
            chat["title"] = "Prüfung / Archiv"
            nodes = chat["mapping"]
            nodes["alternative"] = json.loads(json.dumps(nodes["64"]))
            nodes["64"]["message"]["content"]["parts"] = ["Updated text"]
            source.write_text(json.dumps(chats))
            with patch("chatatlas.archive.sync_projects", return_value=""):
                convert(root, [source.parent], False)
            alternate = load(root)["chats"]["chat"]["branches"][0]
            for server in (False, True):
                app = create_app(root, server=server, default_language="en")
                prefix = app.config["ARCHIVE_PREFIX"]
                client = app.test_client()

                def get(path, client=client, prefix=prefix):
                    return client.get(prefix + path, base_url="http://127.0.0.1")

                self.assertIn("Download chat as Markdown", get("?id=chat").text)
                self.assertNotIn("conversation.md?", get("?overview=1").text)
                url = "conversation.md?id=chat"
                response = get(url)
                self.assertEqual(
                    response.data, (folder / "conversation.md").read_bytes()
                )
                self.assertIn("attachment;", response.headers["Content-Disposition"])
                self.assertIn("no-store", response.headers["Cache-Control"])
                self.assertEqual(response.mimetype, "text/markdown")
                self.assertEqual(get(url + "&version=" + revision).data, previous)
                self.assertEqual(
                    get(url + "&branch=1").data, (folder / alternate).read_bytes()
                )
                self.assertEqual(get(url + "&branch=-1").status_code, 400)
                self.assertEqual(get(url + "&branch=bad").status_code, 400)
                self.assertEqual(get(url + "&version=HEAD").status_code, 404)
                self.assertEqual(get("conversation.md?id=../").status_code, 404)
                if not server:
                    self.assertEqual(
                        client.get("/" + url, base_url="http://127.0.0.1").status_code,
                        404,
                    )

    def test_stats(self):
        html = self.view(overview="1")
        for label in ("Fotografie", "auto → test-model", "<dd>69</dd>", "<dd>2</dd>"):
            self.assertIn(label, html)
        self.assertNotIn("Fotografie", self.view(overview="1", year="2023"))

    def test_overview_layout(self):
        html = self.view(overview="1", sort="asc", label="auto", auto="1")
        self.assertNotIn("2024-01", html)
        self.assertIn('<label for="ov-year">Jahr</label>', html)
        self.assertIn('<label for="ov-label">Antwortmodell</label>', html)
        self.assertIn('<option value="asc" selected>', html)
        self.assertIn('<option value="auto" selected>', html)
        self.assertIn('name="auto" value="1" checked', html)
        self.assertIn('<input type="hidden" name="overview" value="1">', html)
        table = html.split('<table class="ov-months">', 1)[1].split("</table>", 1)[0]
        self.assertIn('<abbr title="Januar">Jan</abbr>', table)
        self.assertIn('<abbr title="Dezember">Dez</abbr>', table)
        row = table.split('<th scope="row">2024</th>', 1)[1].split("</tr>", 1)[0]
        cells = row.split("<td")[1:]
        self.assertEqual(len(cells), 13)
        self.assertIn('<span class="ov-n">1</span>', cells[0])
        self.assertIn("ov-zero", cells[1])
        self.assertIn('class="ov-sum">1<', cells[12])
        self.assertNotIn("ov-zero", cells[0])
        self.assertIn('class="ov-l4" title="01.01.2024 · 1"', html)

    def test_overview_english_months_by_year(self):
        from chatatlas.language import language

        token = language.set("en")
        try:
            html = self.view(overview="1")
        finally:
            language.reset(token)
        self.assertIn('<abbr title="October">Oct</abbr>', html)
        self.assertIn('<label for="ov-sort">Sort lists</label>', html)
        self.assertIn("100.0%", html)
        self.assertIn("ChatGPT-Import", self.view(history="1"))
        html = self.view(settings="1")
        self.assertIn("demo-model", html)
        self.assertNotIn("secret", html)

    def test_codex(self):
        self.assertIn("2 Aufgaben", self.view(codex="1", term="lösung"))
        html = self.view(codex="1", task="1")
        for label in (
            "COMPLETED",
            "demo",
            "Lösung gesucht",
            "<strong>Antwort",
            "added",
        ):
            self.assertIn(label, html)

    def test_search_pages(self):
        html = self.view(id="chat", find="Sternbild", hit="1")
        self.assertIn("Seite 2 von 2", html)
        self.assertIn("Nachricht 62", html)
        self.assertNotIn("Nachricht 0 ", html)
        self.assertIn('id="match"', html)
        self.assertIn("auto → test-model", html)
        self.assertIn("Nachricht 0 ", self.view(id="chat", find="Sternbild", hit="2"))

    def test_guide(self):
        html = self.view(explorer="1", entry="codex-000.json", path="[0]")
        self.assertIn("Demo &lt;b&gt;field&lt;/b&gt;", html)
        self.assertIn("Zweig öffnen", html)

    def test_explorer(self):
        html = self.view(explorer="1", entry="test.html")
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("123", self.view(explorer="1", entry="data.csv"))
        self.assertIn(
            "Angezeigter Titel",
            self.view(explorer="1", entry="codex-000.json", view="table"),
        )
        self.assertIn(
            "Entwurf 0", self.view(explorer="1", entry="codex-000.json", path="[0]")
        )
        self.assertNotIn("<pre>", self.view(explorer="1", entry="../../.git/config"))
