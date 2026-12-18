import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from chatatlas.archive import convert, git, load
from chatatlas.project_sync import sync_projects


class ProjectSyncTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        (self.home / "sqlite").mkdir()
        self.sidebar = {
            "projects": [{"id": "a", "name": "Alpha "}, {"id": "b", "name": "Beta"}]
        }
        with closing(sqlite3.connect(self.home / ".codex-global-state.sqlite")) as db:
            db.execute("CREATE TABLE settings(key,value)")
            db.execute(
                "INSERT INTO settings VALUES ('chatgpt-sidebar-state-v2',?)",
                (json.dumps({"acc": self.sidebar}),),
            )
            db.commit()
        self.catalog = self.home / "sqlite/codex.db"
        with closing(sqlite3.connect(self.catalog)) as db:
            db.execute(
                "CREATE TABLE local_thread_catalog(thread_id,project_id,source_kind,missing_candidate)"
            )
            db.executemany(
                "INSERT INTO local_thread_catalog VALUES (?,?,?,?)",
                [
                    ("1", "a", "chatgpt", 0),
                    ("2", "b", "chatgpt", 1),
                    ("3", "a", "vscode", 0),
                    ("4", "a", "chatgpt", 0),
                    ("4", "b", "chatgpt", 0),
                    ("5", "b", "chatgpt", 0),
                ],
            )
            db.commit()

    def test_import_rename_move_and_offline(self):
        root = self.home / "target"
        src = self.home / "conversations.json"
        src.write_text(json.dumps([{"id": str(i), "mapping": {}} for i in range(1, 5)]))
        with patch.dict(os.environ, CODEX_HOME=str(self.home)):
            convert(root, [src], False)
            m = load(root)
            self.assertEqual(m["membership"], {"1": "a"})
            self.assertEqual(m["chats"]["1"]["project"], "Alpha")
            with closing(sqlite3.connect(self.catalog)) as db:
                db.execute(
                    "UPDATE local_thread_catalog SET project_id='b' WHERE thread_id='1'"
                )
                db.commit()
            convert(root, [src], False)
            self.assertEqual(load(root)["chats"]["1"]["project"], "Beta")
            head = git(root, "rev-parse", "HEAD")
            self.catalog.write_bytes(b"bad")
            convert(root, [src], False)
            self.assertEqual(git(root, "rev-parse", "HEAD"), head)

    def test_foreign_account_and_export_priority(self):
        data = {"projects": {}, "membership": {"1": "known"}}
        sync_projects(data, {"unknown"}, set(), self.home)
        self.assertEqual(data["projects"], {})
        sync_projects(data, {"1"}, {"1"}, self.home)
        self.assertEqual(data["membership"], {"1": "known"})
