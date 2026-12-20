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
            git(root, "-c", "user.name=Test", "-c", "user.email=test@localhost",
                "commit", "-qm", "Preserve mixed line endings")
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
