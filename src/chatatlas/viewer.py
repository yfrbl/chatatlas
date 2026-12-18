import json
import secrets
import shutil
import sqlite3
import subprocess
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from .archive import convert, load
from .deletion import remove
from .importer import SCRIPT, Progress, choose_folder, receive, screen
from .language import language, preferred, tr
from .media import MIMES
from .ui import SCRIPT as VIEW_SCRIPT
from .ui import page


def serve(root, *, demo=False, default_language=None):
    m = load(root) if (root / "manifest.json").is_file() else {"chats": {}}
    lock = threading.Lock()
    progress = Progress()
    selected = None
    prefix = "/" + secrets.token_urlsafe(24) + "/"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def parse_request(self):
            if not super().parse_request():
                return False
            language.set(preferred(self.headers, default_language))
            return True

        def do_POST(self):
            nonlocal m, progress, selected
            if demo:
                return self.send_error(403)
            choose = (
                self.path == prefix + "choose-folder"
                and self.headers.get("X-Choose-Folder") == "1"
            )
            deleting = (
                self.path == prefix + "delete"
                and self.headers.get("X-Archive-Delete") == "confirm"
            )
            token = self.headers.get("X-Folder-Token")
            importing = self.path == prefix + "import" and (
                token
                or self.headers.get("X-Export-Sizes")
                or self.headers.get("X-Manifest-Length")
            )
            if (
                not (choose or importing or deleting)
                or self.headers.get("Host") != host
                or self.headers.get("Origin") != "http://" + host
            ):
                return self.send_error(403)
            if not lock.acquire(False):
                return self.send_error(409)
            try:
                if deleting:
                    length = int(self.headers.get("Content-Length", 0))
                    if not 0 < length <= 4096:
                        raise ValueError(tr("Ungültige Anfrage.", "Invalid request."))
                    request = json.loads(self.rfile.read(length))
                    if not isinstance(request, dict) or not isinstance(
                        request.get("id"), str
                    ):
                        raise ValueError(tr("Ungültige Anfrage.", "Invalid request."))
                    m = remove(root, request.get("kind"), request["id"])
                    progress = Progress()
                    result = {"deleted": True}
                elif choose:
                    folder = choose_folder()
                    result = {}
                    if folder:
                        selected = (secrets.token_urlsafe(24), folder)
                        result = {"token": selected[0], "name": folder.name}
                else:
                    progress = Progress()
                    if token:
                        if not selected or token != selected[0]:
                            raise ValueError(
                                tr(
                                    "Bitte den Ordner erneut auswählen.",
                                    "Select the folder again.",
                                )
                            )
                        folder = selected[1]
                        if not folder.is_dir() or folder.resolve() != folder:
                            raise ValueError(
                                tr(
                                    "Ordner nicht mehr verfügbar. Bitte erneut auswählen.",
                                    "Folder unavailable. Select it again.",
                                )
                            )
                        progress.report(tr("Ordner einlesen", "Reading folder"), 0, 0)
                        convert(root, [folder], False, progress.report)
                        m = load(root)
                        selected = None
                    else:
                        m = receive(root, self.headers, self.rfile, progress.report)
                    result = {
                        "count": len(m["chats"]),
                        "files": progress.state["files"],
                        "projectSync": progress.state["projectSync"],
                        "summary": progress.state["summary"],
                        "missing": sum(len(c["missing"]) for c in m["chats"].values()),
                    }
                status = 200
            except zipfile.BadZipFile:
                status, result = (
                    400,
                    {
                        "error": tr(
                            "ZIP beschädigt oder unvollständig.",
                            "The ZIP file is damaged or incomplete.",
                        )
                    },
                )
            except (ValueError, OSError) as exc:
                status, result = 400, {"error": str(exc)}
            except (KeyError, AttributeError, TypeError):
                status, result = (
                    400,
                    {
                        "error": tr(
                            "Unerwartete Datenstruktur. Bitte den ChatGPT-Export prüfen.",
                            "Unexpected data format. Check your ChatGPT export.",
                        )
                    },
                )
            except (RuntimeError, subprocess.CalledProcessError, sqlite3.Error):
                status, result = (
                    500,
                    {
                        "error": tr(
                            "Import fehlgeschlagen. Bitte Archiv und Git-Status prüfen.",
                            "Import failed. Check your archive and Git status.",
                        )
                    },
                )
            finally:
                lock.release()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(result).encode())

        def do_GET(self):
            if self.path == prefix + "progress" and self.headers.get("Host") == host:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(json.dumps(progress.snapshot()).encode())
                return
            with lock:
                self.get_locked()

        def get_locked(self):
            url = urlsplit(self.path)
            if self.headers.get("Host") != host or not url.path.startswith(prefix):
                return self.send_error(404)
            target = url.path[len(prefix) :]
            if target in ("import.js", "archive.js"):
                self.send_response(200)
                self.send_header("Content-Type", "text/javascript; charset=utf-8")
                self.end_headers()
                self.wfile.write(
                    (SCRIPT if target == "import.js" else VIEW_SCRIPT).encode()
                )
                return
            if target:
                import re

                if not re.fullmatch(
                    r"objects/[a-f0-9]{2}/[a-f0-9]{64}\.[a-z0-9]+", target
                ):
                    return self.send_error(404)
                file = root / target
                if (
                    file.stem in m.get("deleted", {}).get("objects", [])
                    or not file.is_file()
                ):
                    return self.send_error(404)
                mime = MIMES.get(file.suffix, "application/octet-stream")
                if file.suffix == ".dat":
                    with file.open("rb") as f:
                        if f.read(12)[4:] == b"ftypavif":
                            mime = "image/avif"
            else:
                try:
                    args = {k: v[0] for k, v in parse_qs(url.query).items()}
                    if demo:
                        args.pop("import", None)
                    if "files" not in m or args.get("import"):
                        data = screen(root, len(m["chats"])).encode()
                    else:
                        data = page(root, m, args, demo=demo).encode()
                except (IndexError, ValueError):
                    return self.send_error(400)
                mime = "text/html; charset=utf-8"
            self.send_response(200)
            self.send_header(
                "Content-Length", str(file.stat().st_size if target else len(data))
            )
            self.send_header("Content-Type", mime)
            self.send_header(
                "Content-Security-Policy",
                "frame-ancestors 'self'"
                if mime == "application/pdf"
                else "default-src 'none'; connect-src 'self'; script-src 'self'; style-src 'unsafe-inline'; img-src 'self' data:; media-src 'self'; frame-src 'self'; form-action 'self'; frame-ancestors 'none'",
            )
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            if mime == "application/octet-stream":
                self.send_header("Content-Disposition", "attachment")
            self.end_headers()
            if target:
                with file.open("rb") as f:
                    shutil.copyfileobj(f, self.wfile)
            else:
                self.wfile.write(data)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        host = f"127.0.0.1:{server.server_port}"
        print("http://" + host + prefix + ("?id=demo-0" if demo else ""), flush=True)
        server.serve_forever()
