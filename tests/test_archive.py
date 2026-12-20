import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from chatatlas.archive import convert, git, load, search, verify
from chatatlas.viewer import page


def node(parent, text):
    return {
        "parent": parent,
        "message": {"author": {"role": "assistant"}, "content": {"parts": [text]}},
    }


class TestArchive(unittest.TestCase):
    def test_project_templates_and_cached_upgrade(self):
        from unittest.mock import patch

        from chatatlas import archive

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict("os.environ", {"CHATGPT_ARCHIVE_APP_SYNC": "0"}),
        ):
            root = Path(tmp) / "archive"
            path = Path(tmp) / "conversations.json"
            path.write_text(
                json.dumps(
                    [
                        {
                            "id": "a",
                            "mapping": {},
                            "conversation_template_id": "g-p-123",
                        },
                        {"id": "b", "mapping": {}, "conversation_template_id": "g-123"},
                    ]
                )
            )
            convert(root, [path], False)
            m = load(root)
            self.assertEqual(m["chats"]["a"]["project_id"], "g-p-123")
            self.assertFalse(m["chats"]["b"]["project_id"])
            m.pop("project_templates_scanned")
            m["chats"]["a"].update(project_id="", project="Ohne Projekt")
            with patch.object(archive, "load", return_value=m):
                convert(root, [path], False)
            self.assertEqual(m["chats"]["a"]["project_id"], "g-p-123")

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "target"
            path = Path(tmp) / "export.zip"
            chat = {
                "id": "one",
                "title": "Ideen",
                "project_name": "Privat",
                "current_node": "b",
                "mapping": {
                    "a": node(None, "Start"),
                    "b": node("a", "Käsekuchen <script>"),
                    "c": node("a", "Alternative"),
                },
            }
            chat["mapping"]["b"]["message"]["content"]["parts"].append(
                {"asset_pointer": "file-service://file-123"}
            )
            chat["mapping"]["b"]["message"]["metadata"] = {
                "attachments": [{"id": "file-missing"}]
            }
            data = b"\x89PNG\r\n\x1a\nabc"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("folder/conversations-001.json", json.dumps([chat]))
                z.writestr(
                    "folder/conversations-002.json", json.dumps([dict(chat, id="two")])
                )
                z.writestr("folder/file-123.dat", data)
                z.writestr("../file-456.dat", data)
                z.writestr(
                    "conversation_asset_file_names.json", '{"file-123":"Bild.png"}'
                )
            convert(root, [path], True)
            self.assertFalse(root.exists())
            convert(root, [path], False)
            first = git(root, "rev-parse", "HEAD")
            convert(root, [path], False)
            self.assertEqual(first, git(root, "rev-parse", "HEAD"))
            m = load(root)
            i = m["chats"]["one"]
            self.assertEqual(i["missing"], ["file-missing"])
            self.assertEqual(len(list(root.rglob("*.png"))), 1)
            obj = root / i["attachments"]["file-123"]["object"]
            self.assertEqual(obj.read_bytes(), data)
            self.assertFalse((Path(tmp) / "file-456.dat").exists())
            self.assertEqual(set(search(root, "Alternative")), {"one", "two"})
            html = page(root, m, {"id": "one"})
            self.assertIn('src="objects/', html)
            self.assertIn("Bild.png", html)
            self.assertNotIn("<script>", html)
            self.assertIn("<p>Alternative", page(root, m, {"id": "one", "branch": "1"}))
            chat.pop("project_name")
            chat["mapping"]["b"] = node("a", "Neuer Text")
            path = Path(tmp) / "conversations.json"
            path.write_text(json.dumps([chat]))
            convert(root, [path], False)
            m = load(root)
            self.assertEqual(m["chats"]["one"]["project"], "Privat")
            self.assertIn("two", m["chats"])
            self.assertIn("Käsekuchen", page(root, m, {"id": "one", "version": first}))
            self.assertEqual(search(root, "Neuer Text"), ["one"])
            verify(root, m)
            obj.write_bytes(b"broken")
            with self.assertRaises(ValueError):
                verify(root, m)

    def test_parallel_files_keep_source_order(self):
        from io import BytesIO
        from threading import Event

        from chatatlas.archive import read_export

        second_ready = Event()

        def first(mode):
            self.assertTrue(second_ready.wait(3))
            return BytesIO(b"identical")

        def second(mode):
            second_ready.set()
            return BytesIO(b"identical")

        entries = [
            ("conversations.json", lambda mode: BytesIO(b'[{"id":"a","mapping":{}}]')),
            ("first.txt", first),
            ("second.dat", second),
        ]
        manifest = {"files": {}, "projects": {}}
        counts = []

        def report(phase, done, total, **state):
            if "files" in state:
                counts.append(state["files"])

        with tempfile.TemporaryDirectory() as folder:
            stage = Path(folder)
            read_export(entries, stage, stage / "unused", manifest, report)
            files = manifest["files"]
            self.assertEqual(
                files["first.txt"]["object"], files["second.dat"]["object"]
            )
            self.assertTrue(files["first.txt"]["object"].endswith(".txt"))
            self.assertEqual(counts, sorted(counts))
            self.assertEqual(counts[-1], len(entries))

    def test_project_restore(self):
        from chatatlas.archive import apply_projects

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "archive"
            path = Path(tmp) / "conversations.json"
            path.write_text(
                json.dumps([{"id": "a", "mapping": {"1": node(None, "Antwort")}}])
            )
            convert(root, [path], False)
            apply_projects(
                root,
                {
                    "g1": {"name": "A & B", "ids": ["a"]},
                    "g2": {"name": "Leer", "ids": []},
                },
            )
            m = load(root)
            html = page(root, m, {"project": "g1"})
            self.assertIn("A &amp; B", html)
            self.assertIn('href="?id=a"', html)
            self.assertIn("Keine passenden Chats", page(root, m, {"project": "g2"}))
            first = git(root, "rev-parse", "HEAD")
            convert(root, [path], False)
            self.assertEqual(first, git(root, "rev-parse", "HEAD"))
            self.assertEqual(load(root)["chats"]["a"]["project_id"], "g1")
