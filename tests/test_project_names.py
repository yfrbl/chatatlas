import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from chatatlas.archive import convert, load
from chatatlas.viewer import create_app


class ProjectNamesTest(unittest.TestCase):
    @patch.dict("os.environ", {"CHATGPT_ARCHIVE_APP_SYNC": "0"})
    def test_project_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "archive"
            path = root.parent / "conversations.json"
            path.write_text(
                json.dumps(
                    [
                        {
                            "id": "a",
                            "mapping": {},
                            "conversation_template_id": "g-p-1",
                            "title": "Private chat",
                        },
                        {"id": "b", "mapping": {}, "conversation_template_id": "g-p-2"},
                    ]
                )
            )
            convert(root, [path], False)
            client = create_app(root, server=True).test_client()
            self.assertIn(b"Private chat", client.get("/?names=1").data)
            from chatatlas.archive import git

            info = load(root)["chats"]["a"]
            markdown = root / info["folder"] / "conversation.md"
            with markdown.open("ab") as out:
                out.write(b"One\r\nTwo\rThree\n")
            git(root, "add", "--", str(markdown))
            git(
                root,
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@localhost",
                "commit",
                "-qm",
                "Preserve mixed line endings",
            )
            original = markdown.read_bytes().split(b"\n---\n\n", 1)[1]
            data = {
                "names": {"g-p-1": "Research"},
                "revision": git(root, "rev-parse", "HEAD"),
            }
            headers = {"Origin": "http://localhost", "X-Project-Names": "1"}

            def post():
                return client.post("/project-names", json=data, headers=headers)

            self.assertEqual(client.post("/project-names", json=data).status_code, 403)
            data["names"]["unknown"] = "Bad"
            self.assertEqual(post().status_code, 400)
            del data["names"]["unknown"]
            self.assertEqual(post().status_code, 200)
            self.assertEqual(markdown.read_bytes().split(b"\n---\n\n", 1)[1], original)
            self.assertEqual(post().status_code, 409)
            self.assertEqual(
                client.get("/project-names.json").json,
                {"format": "chatatlas-project-names-v1", "names": data["names"]},
            )
            demo = create_app(root, server=True, demo=True).test_client()
            self.assertEqual(demo.get("/project-names.json").status_code, 403)
            self.assertEqual(
                demo.post("/project-names", json=data, headers=headers).status_code, 403
            )
            projects = path.with_name("projects.json")
            projects.write_text('[{"id":"g-p-1","name":"Old"}]')
            convert(root, [path, projects], False)
            m = load(root)
            self.assertEqual(m["chats"]["a"]["project"], "Research")
            self.assertEqual(m["chats"]["b"]["project"], "g-p-2")
            self.assertFalse(m["membership"])

    def test_local_suggestions(self):
        from chatatlas.project_titles import suggest_title

        self.assertEqual(suggest_title([{"title": "New chat"}]), "")
        self.assertEqual(
            suggest_title([{"title": "Backup Backup planen"}]), "Backup Backup planen"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "archive"
            path = root.parent / "conversations.json"
            path.write_text(
                json.dumps(
                    [
                        dict(
                            id=str(index),
                            mapping={},
                            conversation_template_id=pid,
                            title=title,
                        )
                        for index, (pid, title) in enumerate(
                            [
                                ("g-p-1", "Umbrel Backup planen"),
                                ("g-p-1", "Umbrel Backup testen"),
                                ("g-p-2", 'Design <script>alert("x")</script>'),
                                ("g-p-3", "New chat"),
                            ]
                        )
                    ]
                )
            )
            convert(root, [path], False)
            client = create_app(root, server=True).test_client()
            before = load(root)
            page = client.get("/?names=1", headers={"Accept-Language": "en"}).text
            self.assertIn('data-proposal="Umbrel Backup"', page)
            self.assertIn("Suggested · Umbrel Backup", page)
            self.assertIn("Unnamed project", page)
            self.assertNotIn("Design <script>", page)
            self.assertEqual(page.count("data-proposal="), 2)
            self.assertIn(
                "Vorschlag · Umbrel Backup",
                client.get("/?project=g-p-1", headers={"Accept-Language": "de"}).text,
            )
            self.assertEqual(client.get("/project-names.json").json["names"], {})
            self.assertEqual(load(root), before)

    @patch.dict("os.environ", {"CHATGPT_ARCHIVE_APP_SYNC": "0"})
    def test_sidebar_rename_with_and_without_provider_id(self):
        from chatatlas.archive import git

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "archive"
            path = root.parent / "conversations.json"
            path.write_text(
                json.dumps(
                    [
                        {
                            "id": "a",
                            "mapping": {},
                            "project_id": "g-p-1",
                            "title": "Backup",
                        },
                        {
                            "id": "b",
                            "mapping": {},
                            "project_id": "g-p-2",
                            "project_name": "Work",
                        },
                        {"id": "c", "mapping": {}, "project_name": "Legacy"},
                    ]
                )
            )
            convert(root, [path], False)
            client = create_app(root, server=True).test_client()
            html = client.get("/").text
            self.assertEqual(html.count('class="icon edit-project"'), 3)
            self.assertIn('data-name="Backup" data-missing="1"', html)
            self.assertIn('data-name="Work" data-missing="0"', html)
            demo = create_app(root, server=True, demo=True).test_client()
            self.assertNotIn("edit-project", demo.get("/").text)
            self.assertNotIn('id="rename-project"', demo.get("/").text)

            names = {"g-p-1": "Storage", "g-p-2": "Research", "Legacy": "Local"}
            result = client.post(
                "/project-names",
                json={"names": names, "revision": git(root, "rev-parse", "HEAD")},
                headers={"Origin": "http://localhost", "X-Project-Names": "1"},
            )
            self.assertEqual(result.json, {"saved": 3})
            convert(root, [path], False)
            client = create_app(root, server=True).test_client()
            html = client.get("/").text
            for name in names.values():
                self.assertIn(f'data-name="{name}" data-missing="0"', html)
            self.assertFalse(load(root)["chats"]["c"]["project_id"])
            self.assertNotIn("Legacy", client.get("/project-names.json").json["names"])
