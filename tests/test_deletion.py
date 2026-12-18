import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from chatatlas.archive import convert, git, load, search, verify
from chatatlas.deletion import remove
from chatatlas.ui import page
from tests.test_features import chat


class DeletionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "archive"
        self.src = Path(tmp.name) / "input"
        self.src.mkdir()
        self.file = self.src / "conversations.json"
        self.chats = [chat("a", "Snowdrop"), chat("b", "Spring")]
        for c in self.chats:
            c["mapping"]["a"]["message"]["metadata"] = {
                "attachments": [{"id": "file-abc", "name": "Snow.png"}]
            }
        self.file.write_text(json.dumps(self.chats))
        self.img = b"\x89PNG\r\n\x1a\nabc"
        for name in ["file-abc.dat", "file-def.dat"]:
            (self.src / name).write_bytes(self.img)
        convert(self.root, [self.src], False)
        self.m = load(self.root)
        self.obj = self.root / self.m["files"]["file-abc.dat"]["object"]

    def test_chat_exclusion_and_last_chat(self):
        remove(self.root, "chat", "a")
        self.assertTrue(self.obj.is_file())
        self.assertFalse(search(self.root, "Snowdrop"))
        self.assertFalse(
            (self.root / self.m["chats"]["a"]["folder"] / "conversation.json").exists()
        )
        self.chats[0]["title"] = "Edited"
        self.file.write_text(json.dumps(self.chats))
        convert(self.root, [self.src], False)
        self.assertEqual(list(load(self.root)["chats"]), ["b"])
        remove(self.root, "chat", "b")
        convert(self.root, [self.src], False)
        m = load(self.root)
        self.assertFalse(m["chats"])
        self.assertIn("file-abc.dat", m["files"])
        remove(self.root, "media", self.obj.stem)
        convert(self.root, [self.src], False)
        verify(self.root, load(self.root))

    def test_media_reimport_and_shared_links(self):
        m = remove(self.root, "media", self.obj.stem)
        self.assertFalse(self.obj.exists())
        self.assertFalse(search(self.root, "Snow.png"))
        for cid, c in m["chats"].items():
            self.assertFalse(c["attachments"])
            self.assertNotIn("Snow.png", page(self.root, m, {"id": cid}))
            self.assertNotIn(
                "Snow.png", (self.root / c["folder"] / "conversation.md").read_text()
            )
        self.assertNotIn("file-abc.dat", page(self.root, m, {"report": "1"}))
        first = git(self.root, "rev-parse", "HEAD")
        convert(self.root, [self.src], False)
        self.assertEqual(first, git(self.root, "rev-parse", "HEAD"))
        (self.src / "file-abc.dat").write_bytes(b"changed content")
        (self.src / "file-xyz.dat").write_bytes(self.img)
        (self.src / "file-other.dat").write_bytes(b"different")
        convert(self.root, [self.src], False)
        m = load(self.root)
        self.assertEqual(list(m["files"]), ["file-other.dat"])
        verify(self.root, m)

    def test_commit_failure_rolls_back(self):
        def fail(root, *args):
            if "commit" in args:
                raise OSError("test")
            return git(root, *args)

        with (
            patch("chatatlas.deletion.git", side_effect=fail),
            self.assertRaises(OSError),
        ):
            remove(self.root, "media", self.obj.stem)
        self.assertEqual(load(self.root), self.m)
        self.assertEqual(self.obj.read_bytes(), self.img)
        verify(self.root, self.m)
