import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from chatatlas.archive import convert, load, verify
from chatatlas.language import CATALOGS
from chatatlas.viewer import create_app
from tests.test_features import chat


class FlaskViewerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "archive"
        self.app = create_app(self.root)
        self.app.testing = True
        self.prefix = self.app.config["ARCHIVE_PREFIX"]
        self.client = self.app.test_client()
        self.app.config["SERVER_NAME"] = "127.0.0.1"
        self.origin = {"Origin": "http://127.0.0.1"}

    def test_assets_and_guards(self):
        for path in [
            "",
            "htmx.min.js",
            "language.js",
            "archive.js",
            "archive.css",
            "echo.svg",
            "import.js",
            "preflight.js",
            "import.css",
            "language.css",
            "progress",
        ]:
            with self.client.get(self.prefix + path) as r:
                self.assertEqual(r.status_code, 200)
                self.assertIn("script-src 'self'", r.headers["Content-Security-Policy"])
                self.assertEqual(r.headers["Cache-Control"], "no-store")
                self.assertEqual(r.headers["Referrer-Policy"], "no-referrer")
                self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
            self.assertEqual(self.client.get("/wrong/" + path).status_code, 404)
            self.assertEqual(
                self.client.get(
                    self.prefix + path, headers={"Host": "invalid.test"}
                ).status_code,
                404,
            )
        for path in ["manifest.json", "../viewer.py", "objects/01/manifest.json"]:
            self.assertEqual(self.client.get(self.prefix + path).status_code, 404)
        for path, header in [
            ("import", {"X-Export-Sizes": "[2]"}),
            ("delete", {"X-Archive-Delete": "confirm"}),
            ("choose-folder", {"X-Choose-Folder": "1"}),
        ]:
            for headers in [
                self.origin,
                header,
                {**header, "Origin": "http://invalid.test"},
            ]:
                self.assertEqual(
                    self.client.post(self.prefix + path, headers=headers).status_code,
                    403,
                )
        self.assertEqual(CATALOGS["de"].keys(), CATALOGS["en"].keys())

    def test_wizard_only_before_first_import(self):
        for lang, label in [
            ("de", "Willkommen bei ChatAtlas"),
            ("en", "Welcome to ChatAtlas"),
        ]:
            page = self.client.get(self.prefix, headers={"Accept-Language": lang}).text
            self.assertIn(label, page)
            self.assertIn('data-guided="yes"', page)
        self.root.mkdir()
        (self.root / "manifest.json").write_text('{"files":{},"chats":{}}')
        app = create_app(self.root)
        app.config["SERVER_NAME"] = "127.0.0.1"
        url = app.config["ARCHIVE_PREFIX"] + "?import=1"
        client = app.test_client()
        self.assertIn('data-guided="no"', client.get(url).text)
        self.assertIn('data-guided="yes"', client.get(url + "&guide=1").text)

    def test_native_preview_is_metadata_only(self):
        folder = self.root.parent / "export"
        folder.mkdir()

        def preview():
            with patch("chatatlas.viewer.choose_folder", return_value=folder):
                return self.client.post(
                    self.prefix + "choose-folder",
                    headers={**self.origin, "X-Choose-Folder": "1"},
                )

        self.assertEqual(preview().status_code, 400)
        (folder / "conversations-01.json").touch()
        self.assertEqual(preview().status_code, 400)
        (folder / "conversations-01.json").write_bytes(b"not parsed")
        (folder / "media.dat").write_bytes(b"123")
        (folder / ".DS_Store").touch()
        (folder / "link").symlink_to(folder / "media.dat")
        result = preview().json
        self.assertEqual(result["files"], 2)
        self.assertEqual(result["size"], 13)
        self.assertEqual(result["shards"], ["conversations-01.json"])
        self.assertNotIn(str(folder), json.dumps(result))
        self.assertFalse(self.root.exists())

    def test_legacy_archive_and_exclusions(self):
        src = self.root.parent / "input"
        src.mkdir()
        (src / "conversations.json").write_text(
            json.dumps([chat("a", "Sunshine <script>")])
        )
        (src / "file-a.dat").write_bytes(b"\x89PNG\r\n\x1a\nabc")
        convert(self.root, [src], False)
        app = create_app(self.root)
        prefix = app.config["ARCHIVE_PREFIX"]
        client = app.test_client()
        app.config["SERVER_NAME"] = "127.0.0.1"
        obj = next(iter(load(self.root)["files"].values()))["object"]
        with client.get(prefix + obj) as response:
            self.assertEqual(response.data, (src / "file-a.dat").read_bytes())
        page = client.get(prefix + "?id=a", headers={"HX-Request": "true"}).text
        self.assertIn("Sunshine &lt;script&gt;", page)
        self.assertIn('hx-history="false"', page)
        result = client.get(prefix + "suggestions?q=Sunshine").text
        self.assertIn("Sunshine", result)
        self.assertNotIn("<html", result)
        for kind, key in [("chat", "a"), ("media", Path(obj).stem)]:
            response = client.post(
                prefix + "delete",
                headers={**self.origin, "X-Archive-Delete": "confirm"},
                json={"kind": kind, "id": key},
            )
            self.assertEqual(response.json, {"deleted": True})
        self.assertEqual(client.get(prefix + obj).status_code, 404)
        convert(self.root, [src], False)
        manifest = load(self.root)
        self.assertFalse(manifest["chats"])
        self.assertFalse(manifest["files"])
        verify(self.root, manifest)

    def test_busy_import_still_serves_progress(self):
        started = threading.Event()
        finish = threading.Event()

        def waiting():
            started.set()
            finish.wait(5)

        with patch("chatatlas.viewer.choose_folder", waiting):
            worker = threading.Thread(
                target=self.client.post,
                args=(self.prefix + "choose-folder",),
                kwargs={"headers": {**self.origin, "X-Choose-Folder": "1"}},
            )
            worker.start()
            try:
                self.assertTrue(started.wait(2))
                self.assertEqual(
                    self.client.get(self.prefix + "progress").status_code, 200
                )
                self.assertEqual(
                    self.client.post(
                        self.prefix + "delete",
                        headers={**self.origin, "X-Archive-Delete": "confirm"},
                    ).status_code,
                    409,
                )
            finally:
                finish.set()
                worker.join()
