import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class WebTest(unittest.TestCase):
    def test_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = subprocess.Popen(
                [sys.executable, "-m", "chatatlas", "--archive", tmp, "serve"],
                stdout=subprocess.PIPE,
                text=True,
            )
            try:
                url = server.stdout.readline().strip()
                with urlopen(url, timeout=5) as r:
                    self.assertIn(b"Backup hier ablegen", r.read())
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w") as z:
                    z.writestr(
                        "conversations.json",
                        json.dumps(
                            [{"id": "one", "title": "Synthetisch", "mapping": {}}]
                        ),
                    )
                data = buf.getvalue()
                extra = b'[{"id":"two","mapping":{}}]'
                headers = {"X-Export-Sizes": json.dumps([len(data), len(extra)])}
                req = Request(url + "import", data + extra, headers)
                with self.assertRaises(HTTPError) as err:
                    urlopen(req, timeout=5)
                self.assertEqual(err.exception.code, 403)
                err.exception.close()
                req.add_header("Origin", "http://" + urlsplit(url).netloc)
                with urlopen(req, timeout=10) as r:
                    self.assertEqual(json.load(r)["count"], 2)
                with urlopen(url, timeout=5) as r:
                    self.assertIn(b"Synthetisch", r.read())
                chat = b'[{"id":"three","mapping":{}}]'
                manifest = json.dumps(
                    [
                        ["Export/conversations-001.json", len(chat)],
                        ["Export/sub/a.dat", 3],
                        ["Export/empty", 0],
                    ]
                ).encode()
                headers = {
                    "Origin": "http://" + urlsplit(url).netloc,
                    "X-Manifest-Length": str(len(manifest)),
                }
                req = Request(url + "import", manifest + chat + b"abc", headers)
                with urlopen(req, timeout=10) as r:
                    result = json.load(r)
                    self.assertEqual((result["count"], result["files"]), (3, 3))
                with urlopen(url + "progress", timeout=5) as r:
                    result = json.load(r)
                    self.assertEqual(result["chats"], result["chatsTotal"])
                    self.assertEqual(result["files"], 3)
                    self.assertEqual(result["found"], 1)
                    self.assertGreater(len(result["phases"]), 3)
                    self.assertEqual(result["phase"], result["phases"][-1])
                bad = b'[["../outside",0]]'
                headers["X-Manifest-Length"] = str(len(bad))
                with self.assertRaises(HTTPError) as err:
                    urlopen(Request(url + "import", bad, headers), timeout=5)
                self.assertEqual(err.exception.code, 400)
                err.exception.close()
            finally:
                server.terminate()
                server.wait()
                server.stdout.close()

    def test_native_import(self):
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "Test Export ä"
            folder.mkdir()
            (folder / "conversations.json").write_text('[{"id":"native","mapping":{}}]')
            (folder / ".DS_Store").touch()
            server = subprocess.Popen(
                [
                    sys.executable,
                    "-c",
                    "from chatatlas import viewer;import sys,pathlib; viewer.choose_folder=lambda:pathlib.Path(sys.argv[1]).resolve(); viewer.serve(pathlib.Path(sys.argv[2]))",
                    str(folder),
                    str(Path(tmp) / "target"),
                ],
                stdout=subprocess.PIPE,
                text=True,
            )
            try:
                url = server.stdout.readline().strip()
                origin = "http://" + urlsplit(url).netloc

                def post(endpoint, headers):
                    req = Request(
                        url + endpoint,
                        method="POST",
                        headers={"Origin": origin, **headers},
                    )
                    with urlopen(req, timeout=10) as response:
                        return json.load(response)

                selected = post("choose-folder", {"X-Choose-Folder": "1"})
                self.assertEqual(selected["name"], folder.resolve().name)
                self.assertFalse((Path(tmp) / "target").exists())
                with self.assertRaises(HTTPError) as err:
                    post("import", {"X-Folder-Token": "wrong"})
                err.exception.close()
                result = post("import", {"X-Folder-Token": selected["token"]})
                self.assertEqual((result["files"], result["count"]), (1, 1))
                self.assertIsInstance(result["projects"], int)
            finally:
                server.terminate()
                server.wait()
                server.stdout.close()
