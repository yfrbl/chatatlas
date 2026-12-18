import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

from chatatlas import language
from chatatlas.archive import load
from chatatlas.ui import page
from tests.test_views import fixture


class LanguageTest(unittest.TestCase):
    def test_preference(self):
        headers = {"Accept-Language": "de-AT;q=0.3,en-GB;q=0.9"}
        self.assertEqual(language.preferred(headers), "en")
        self.assertEqual(language.preferred(headers, "de"), "de")
        headers["Cookie"] = "other=1; chatatlas_language=en"
        self.assertEqual(language.preferred(headers, "de"), "en")
        self.assertEqual(
            language.preferred({"Accept-Language": "de-DE,en;q=0.8"}), "de"
        )

    def test_request_language(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            subprocess.Popen(
                [sys.executable, "-m", "chatatlas", "--archive", tmp, "serve"],
                stdout=subprocess.PIPE,
                text=True,
                env={**os.environ, "PYTHONUNBUFFERED": "1"},
            ) as server,
        ):
            try:
                url = server.stdout.readline().strip()
                for headers, expected in [
                    ({"Accept-Language": "en-US"}, "Drop your backup here"),
                    (
                        {"Accept-Language": "en-US", "Cookie": "chatatlas_language=de"},
                        "Backup hier ablegen",
                    ),
                    (
                        {"Accept-Language": "de-DE", "Cookie": "chatatlas_language=en"},
                        "Select folder",
                    ),
                ]:
                    with urlopen(Request(url, headers=headers), timeout=5) as response:
                        self.assertIn(expected, response.read().decode())
            finally:
                server.terminate()

    def test_language_switch_preserves_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = fixture(Path(tmp))
            m = load(root)
            m["chats"]["chat"]["title"] = "Einstellungen"
            token = language.language.set("en")
            try:
                html = page(root, m, {"id": "chat"})
                for label in (
                    'lang="en"',
                    "Search this conversation",
                    "Page 1 of 2",
                    "Delete chat",
                    "Einstellungen",
                    "Nachricht 0",
                    "Fotografie",
                ):
                    self.assertIn(label, html)
                for view, label in [
                    ("overview", "Chats by project"),
                    ("settings", "Default model"),
                    ("report", "Latest import"),
                    ("files", "Generated images"),
                    ("history", "Backup history"),
                    ("codex", "Search tasks and messages"),
                    ("explorer", "Filter by name or path"),
                ]:
                    self.assertIn(label, page(root, m, {view: "1"}))
                language.language.set("de")
                self.assertIn("Chats pro Projekt", page(root, m, {"overview": "1"}))
            finally:
                language.language.reset(token)
