import io
import json
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from chatatlas import server
from chatatlas.viewer import create_app
from tests.test_features import chat


class ServerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "archive"
        self.client = create_app(self.root, server=True).test_client()
        self.origin = {"Origin": "http://localhost"}
        self.env = patch.dict("os.environ", {"CHATGPT_ARCHIVE_APP_SYNC": "0"})
        self.env.start()
        self.addCleanup(self.env.stop)

    def upload(self, data=None):
        data = data if data is not None else json.dumps([chat("a", "example")]).encode()
        return self.client.post(
            "/import",
            data=data,
            headers={**self.origin, "X-Export-Sizes": json.dumps([len(data)])},
        )

    def wait(self):
        for _ in range(500):
            state = self.client.get("/progress").json
            if not state["running"]:
                return state
            time.sleep(0.02)
        self.fail("worker timed out")

    def test_parallel_zip(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as archive:
            archive.writestr("conversations.json", json.dumps([chat("a", "example")]))
        body = buf.getvalue()
        with patch("chatatlas.transfer.PART", 128):
            start = {**self.origin, "X-Zip-Size": str(len(body))}
            self.assertEqual(
                self.client.post("/upload", headers={"X-Zip-Size": "3"}).status_code,
                403,
            )
            key = self.client.post("/upload", headers=start).json["key"]
            auth = {**self.origin, "X-Upload-Key": key}
            self.assertEqual(
                self.client.post("/upload", headers=start).status_code, 409
            )
            headers = {**auth, "X-Part": "0"}
            self.assertEqual(
                self.client.post("/upload", headers=headers, data=b"x").status_code, 400
            )
            self.assertEqual(self.client.post("/import", headers=auth).status_code, 409)
            for offset in reversed(range(0, len(body), 128)):
                res = self.client.post(
                    "/upload",
                    headers={**auth, "X-Part": str(offset // 128)},
                    data=body[offset : offset + 128],
                )
                self.assertEqual(res.status_code, 204)
            self.assertEqual(
                self.client.post(
                    "/upload", headers=headers, data=body[:128]
                ).status_code,
                409,
            )
            self.assertEqual(self.client.post("/import", headers=auth).status_code, 202)
            self.assertEqual(self.wait()["result"]["count"], 1)
            self.assertEqual(self.client.post("/import", headers=auth).status_code, 403)

    def test_cancel_zip(self):
        start = {**self.origin, "X-Zip-Size": "123"}
        key = self.client.post("/upload", headers=start).json["key"]
        auth = {**self.origin, "X-Upload-Key": key, "X-Upload-Cancel": "1"}
        self.assertEqual(self.client.post("/upload", headers=auth).status_code, 204)
        self.assertEqual(self.client.post("/upload", headers=auth).status_code, 403)

    def test_server_branding(self):
        self.client = create_app(
            self.root, server=True, default_language="en"
        ).test_client()
        with self.client.get("/echo.svg") as icon:
            self.assertEqual(icon.mimetype, "image/svg+xml")
        for path in ["/?import=1", "/"]:
            html = self.client.get(path).get_data(as_text=True)
            self.assertIn('href="echo.svg"', html)
            self.assertIn("Server archive", html)
            self.assertNotIn("Local archive", html)
            if path == "/?import=1":
                self.upload()
                self.assertEqual(self.wait()["result"]["count"], 1)

    def test_release_labels(self):
        self.upload()
        self.wait()
        for lang, label in (("de", "Lizenzbedingungen"), ("en", "License terms")):
            client = create_app(
                self.root, server=True, default_language=lang
            ).test_client()
            settings = client.get("/?settings=1").text
            self.assertIn(label, settings)
            self.assertIn("Yannic Fraebel", settings)
            for path in ["/?settings=1", "/?import=1", "/"]:
                self.assertNotRegex(
                    client.get(path).text,
                    r"ChatAtlas Test|· (Draft|Entwurf)|ChatAtlas 1\.0\.0rc",
                )

    def test_umbrel_bridge(self):
        default = "eth0 00000000 0100150A 0003 0 0 0 00000000"
        subnet = "eth0 0000150A 00000000 0001 0 0 0 0000FFFF"
        self.assertEqual(server.umbrel_gateway(subnet + "\n" + default), "10.21.0.1")
        for routes in (
            subnet,
            default.replace("0003", "0001"),
            default + "\n" + default.replace("0100150A", "0200150A"),
        ):
            with self.assertRaises(RuntimeError):
                server.umbrel_gateway(routes)

    def test_proxy_boundary(self):
        client = create_app(self.root, server=True, proxy="proxy").test_client()
        self.assertEqual(client.get("/healthz").json, {"status": "ok"})
        headers = {
            "Host": "umbrel.local:33877",
            "X-Forwarded-Proto": "https",
            "Origin": "https://umbrel.local:33877",
            "X-Export-Sizes": "[2]",
        }
        with patch(
            "chatatlas.server.socket.getaddrinfo",
            return_value=[(0, 0, 0, "", ("10.0.0.2", 0))],
        ):
            for route in ["/", "/progress", "/objects/x/y", "/suggestions"]:
                self.assertEqual(client.get(route, headers=headers).status_code, 403)
            self.assertEqual(
                client.post("/import", headers=headers, data=b"[]").status_code, 403
            )
            peer = {"REMOTE_ADDR": "10.0.0.2"}
            self.assertEqual(
                client.get("/", headers=headers, environ_base=peer).status_code, 200
            )
            for origin in [
                "http://umbrel.local:33877",
                "https://other.invalid",
                "null",
            ]:
                self.assertEqual(
                    client.post(
                        "/import",
                        headers={**headers, "Origin": origin},
                        environ_base=peer,
                        data=b"[]",
                    ).status_code,
                    403,
                )
            self.assertEqual(
                client.post(
                    "/delete",
                    headers={**headers, "X-Archive-Delete": "confirm"},
                    environ_base=peer,
                    json={},
                ).status_code,
                400,
            )
        self.assertEqual(
            self.client.get("/", headers={"Host": "external.invalid"}).status_code, 403
        )
        self.assertEqual(
            self.client.post(
                "/choose-folder", headers={**self.origin, "X-Choose-Folder": "1"}
            ).status_code,
            403,
        )

    def test_reload_and_failed_import(self):
        gate = threading.Event()
        with patch(
            "chatatlas.server.check_export", side_effect=lambda *args: gate.wait(5)
        ):
            self.assertEqual(self.upload().status_code, 202)
            try:
                self.assertIn('data-running="yes"', self.client.get("/").text)
                self.assertEqual(self.upload().status_code, 409)
            finally:
                gate.set()
            self.assertEqual(self.wait()["result"]["count"], 1)
        manifest = (self.root / "manifest.json").read_bytes()
        self.assertEqual(self.upload(b"[broken").status_code, 202)
        self.assertIn("error", self.wait())
        self.assertEqual((self.root / "manifest.json").read_bytes(), manifest)
        self.assertIn("Yannic Fraebel", self.client.get("/?settings=1").text)
        self.assertEqual(
            self.client.post(
                "/delete",
                headers={**self.origin, "X-Archive-Delete": "confirm"},
                json={"kind": "chat", "id": "a"},
            ).status_code,
            200,
        )
        self.upload()
        self.assertEqual(self.wait()["result"]["count"], 0)

    def test_untrusted_zip_and_space(self):
        for name in ("../escape", "/absolute", "path\\file"):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                z.writestr(name, b"123")
            self.assertEqual(self.upload(buf.getvalue()).status_code, 202)
            self.assertIn("error", self.wait())
        with patch("chatatlas.server.MAX_EXPANDED", 1):
            self.upload()
            self.assertIn("error", self.wait())
        with patch("chatatlas.server.MAX_FILES", 0):
            self.assertEqual(self.upload().status_code, 400)
        with patch("chatatlas.server.RESERVE", 2**62):
            self.assertEqual(self.upload().status_code, 400)
        self.assertFalse(self.root.exists())

    def test_recover(self):
        (self.base / ".atlas-pending").mkdir()
        old = self.base / ".atlas-previous"
        old.mkdir()
        (old / "record").touch()
        server.recover(self.root)
        server.recover(self.root)
        self.assertTrue((self.root / "record").exists())
        self.assertFalse((self.base / ".atlas-pending").exists())

    def test_inbox(self):
        folder = self.base / "inbox"
        folder.mkdir()
        (folder / "conversations.json").write_text(json.dumps([chat("b", "data")]))
        self.client = create_app(self.root, server=True, inbox=folder).test_client()
        chosen = self.client.post(
            "/choose-folder", headers={**self.origin, "X-Choose-Folder": "1"}
        ).json
        self.assertEqual(
            self.client.post(
                "/import", headers={**self.origin, "X-Folder-Token": chosen["token"]}
            ).status_code,
            202,
        )
        self.assertEqual(self.wait()["result"]["count"], 1)
