import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from chatatlas.archive import convert, load
from chatatlas.ui import page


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
            .split("</section>", 1)[0]
        )

    def test_stats(self):
        html = self.view(overview="1")
        for label in ("2024-01", "Fotografie", "auto → test-model", "69", "2</strong>"):
            self.assertIn(label, html)
        self.assertNotIn("Fotografie", self.view(overview="1", year="2023"))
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
