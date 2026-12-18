import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from chatatlas.archive import convert, git, load, search
from chatatlas.incremental import read_state
from chatatlas.ui import page


def chat(cid, body):
    return {
        "id": cid,
        "title": "Test " + cid,
        "mapping": {
            "a": {
                "message": {
                    "author": {"role": "assistant"},
                    "content": {"parts": [body]},
                }
            }
        },
    }


class FeatureTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "archive"
        self.src = Path(tmp.name) / "input"
        self.src.mkdir()
        self.file = self.src / "conversations.json"

    def run_import(self, rows=None):
        if rows is not None:
            self.file.write_text(json.dumps(rows))
        convert(self.root, [self.src], False)
        return read_state(self.root)["summary"]

    def test_incremental(self):
        a, b = chat("a", "Alpha"), chat("b", "Beta")
        b["mapping"]["second"] = {
            "message": {
                "author": {"role": "assistant"},
                "content": {"parts": ["Alternative"]},
            }
        }
        x = self.src / "file-1.dat"
        x.write_bytes(b"%PDF-1.6")
        self.run_import([a, b])
        index = self.root / "search.sqlite"
        modified = index.stat().st_mtime_ns
        head = git(self.root, "rev-parse", "HEAD")
        with (
            patch("chatatlas.archive.stage_blob", side_effect=AssertionError),
            patch("chatatlas.archive.render", side_effect=AssertionError),
        ):
            same = self.run_import()
        self.assertEqual((same["rendered"], same["reused"]), (0, 1))
        self.assertEqual(git(self.root, "rev-parse", "HEAD"), head)
        self.assertEqual(index.stat().st_mtime_ns, modified)
        x.write_bytes(b"%PDF-1.7")
        report = self.run_import([chat("a", "Gamma"), chat("c", "Neu")])
        self.assertEqual(
            report["chats"],
            {"changed": ["a"], "new": ["c"], "missing": ["b"], "same": 0},
        )
        self.assertEqual(report["files"]["changed"], ["file-1.dat"])
        self.assertEqual(search(self.root, "Gamma"), ["a"])
        self.assertFalse(search(self.root, "Alpha"))
        self.assertEqual(search(self.root, "Beta"), ["b"])
        m = load(self.root)
        self.assertTrue(list(self.root.glob("chats/*/branches/*.md")))
        self.assertIn("Test b", page(self.root, m, {"report": "1"}))
        same = self.run_import()
        self.assertEqual(same["chats"]["missing"], [])

    def test_render(self):
        text = '## Hallo\nA\nB\n\n|Titel|Spalte|\n|---|---|\n|X|Y|\n\n```python\nprint(12)\n```\n\n\\(x^2\\) \ue200entity\ue202["place","Berlin"]\ue201 \ue200cite\ue202turn0search1\ue201'
        c = chat("a", text)
        c["mapping"]["a"]["message"]["metadata"] = {
            "content_references": [
                {
                    "items": [
                        {
                            "url": "https://example.org/a",
                            "refs": [
                                {"turn_index": 0, "ref_index": 1, "ref_type": "search"}
                            ],
                        }
                    ]
                }
            ]
        }
        (self.src / "file-a.dat").write_bytes(b"%PDF-1.7")
        (self.src / "conversation_asset_file_names.json").write_text(
            '{"file-a.dat":"Büro.pdf"}'
        )
        self.run_import([c])
        m = load(self.root)
        html = page(self.root, m, {"id": "a"})
        for part in (
            "<h2>Hallo",
            "<table>",
            "<math ",
            "Berlin",
            "https://example.org/a",
            'class="lang">python',
            "<br",
        ):
            self.assertIn(part, html)
        self.assertNotIn("\ue200", html)
        html = page(self.root, m, {"files": "1"})
        self.assertIn('download="Büro.pdf"', html)
        self.assertNotIn("file-a.dat", html)

    def test_repacked_zip(self):
        import zipfile

        for seq in range(2):
            archive = self.src / f"export-{seq}.zip"
            with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
                z.writestr("conversations.json", json.dumps([chat("a", "One")]))
                z.writestr("file-b.dat", b"same")
            convert(self.root, [archive], False)
        summary = read_state(self.root)["summary"]
        self.assertEqual(summary["reused"], 1)
        self.assertEqual(summary["rendered"], 0)
        self.assertEqual(summary["files"]["same"], 1)
