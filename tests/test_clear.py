import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from chatatlas import archive
from chatatlas.viewer import create_app
from tests.test_images import create_archive


class ClearTests(unittest.TestCase):
    def exercise(self, server):
        with tempfile.TemporaryDirectory() as tmp:
            root = create_archive(Path(tmp))
            client = create_app(root, server=server).test_client()
            prefix = client.application.config["ARCHIVE_PREFIX"]
            headers = {"Origin": "http://localhost", "X-Archive-Delete": "confirm"}
            if not server:
                client.application.config["ARCHIVE_HOST"] = "localhost"
            old = archive.git(root, "rev-parse", "HEAD")

            def clear(word, revision=old):
                return client.post(
                    prefix + "delete",
                    headers=headers,
                    json={"kind": "all", "id": revision, "confirmation": word},
                )

            self.assertIn('data-kind="all"', client.get(prefix + "?settings=1").text)
            self.assertNotEqual(clear("wrong").status_code, 200)
            self.assertNotEqual(clear("DELETE", "outdated").status_code, 200)
            self.assertEqual(len(archive.load(root)["chats"]), 4)
            self.assertEqual(clear("DELETE").status_code, 200)
            self.assertNotIn('data-kind="all"', client.get(prefix + "?settings=1").text)
            empty = archive.load(root)
            self.assertFalse(empty["chats"] or empty["files"])
            self.assertFalse(list((root / "objects").glob("*/*")))
            self.assertEqual(
                archive.git(root, "rev-list", "--count", "HEAD"), "1" if server else "2"
            )
            archive.verify(root, empty)
            with patch("chatatlas.archive.sync_projects", return_value={}):
                archive.convert(root, [Path(tmp) / "input"], False)
            self.assertFalse(archive.load(root)["chats"] or archive.load(root)["files"])
            archive.verify(root, archive.load(root))

    def test_server(self):
        self.exercise(True)

    def test_desktop(self):
        self.exercise(False)
