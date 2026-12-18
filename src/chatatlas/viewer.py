"""Loopback-only Flask viewer. Each server owns one isolated archive."""

import json
import re
import secrets
import sqlite3
import subprocess
import threading
import zipfile

from flask import Flask, abort, g, request, send_file
from werkzeug.serving import WSGIRequestHandler, make_server

from .archive import convert, load
from .deletion import remove
from .importer import Progress, choose_folder, receive, screen
from .language import language, preferred, tr
from .media import MIMES
from .ui import page


class PrivateHandler(WSGIRequestHandler):
    def log(self, *args):
        # Request paths contain a capability token and private search terms.
        pass


def create_app(root, *, demo=False, default_language=None):
    root = root.resolve()
    app = Flask(__name__, static_folder=None)
    app.url_map.merge_slashes = False
    app.config["ARCHIVE_HOST"] = "127.0.0.1"
    m = load(root) if (root / "manifest.json").is_file() else {"chats": {}}
    lock = threading.Lock()
    progress = Progress()
    selected = None
    prefix = "/" + secrets.token_urlsafe(24) + "/"

    app.config["ARCHIVE_PREFIX"] = prefix

    @app.before_request
    def guard():
        if request.headers.get("Host") != app.config[
            "ARCHIVE_HOST"
        ] or not request.path.startswith(prefix):
            abort(404)
        g.locale_token = language.set(preferred(request.headers, default_language))

    @app.teardown_request
    def restore_locale(error):
        token = g.pop("locale_token", None)
        if token is not None:
            language.reset(token)

    @app.after_request
    def protect(response):
        response.headers.update(
            {
                "Content-Security-Policy": "frame-ancestors 'self'"
                if response.mimetype == "application/pdf"
                else "default-src 'none'; connect-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; media-src 'self'; frame-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Cache-Control": "no-store",
            }
        )
        return response

    @app.post(prefix + "choose-folder")
    @app.post(prefix + "delete")
    @app.post(prefix + "import")
    def modify():
        nonlocal m, progress, selected
        host = app.config["ARCHIVE_HOST"]
        if demo:
            abort(403)
        choose = (
            request.path == prefix + "choose-folder"
            and request.headers.get("X-Choose-Folder") == "1"
        )
        deleting = (
            request.path == prefix + "delete"
            and request.headers.get("X-Archive-Delete") == "confirm"
        )
        token = request.headers.get("X-Folder-Token")
        importing = request.path == prefix + "import" and (
            token
            or request.headers.get("X-Export-Sizes")
            or request.headers.get("X-Manifest-Length")
        )
        if (
            not (choose or importing or deleting)
            or request.headers.get("Origin") != "http://" + host
        ):
            return abort(403)
        if not lock.acquire(False):
            return abort(409)
        try:
            if deleting:
                length = int(request.headers.get("Content-Length", 0))
                if not 0 < length <= 4096:
                    raise ValueError(tr("invalid_request"))
                payload = json.loads(request.stream.read(length))
                if not isinstance(payload, dict) or not isinstance(
                    payload.get("id"), str
                ):
                    raise ValueError(tr("invalid_request"))
                m = remove(root, payload.get("kind"), payload["id"])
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
                        raise ValueError(tr("select_the_folder_again"))
                    folder = selected[1]
                    if not folder.is_dir() or folder.resolve() != folder:
                        raise ValueError(tr("folder_unavailable_select_it_again"))
                    progress.report(tr("reading_folder"), 0, 0)
                    convert(root, [folder], False, progress.report)
                    m = load(root)
                    selected = None
                else:
                    m = receive(root, request.headers, request.stream, progress.report)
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
                {"error": tr("the_zip_file_is_damaged_or_incomplete")},
            )
        except (ValueError, OSError) as exc:
            status, result = 400, {"error": str(exc)}
        except (KeyError, AttributeError, TypeError):
            status, result = (
                400,
                {"error": tr("unexpected_data_format_check_your_chatgpt_export")},
            )
        except (RuntimeError, subprocess.CalledProcessError, sqlite3.Error):
            status, result = (
                500,
                {"error": tr("import_failed_check_your_archive_and_git_status")},
            )
        finally:
            lock.release()

        return result, status

    @app.get(prefix + "progress")
    def snapshot():
        return progress.snapshot()

    @app.get(prefix + "<name>")
    def asset(name):
        if name not in {
            "archive.js",
            "import.js",
            "htmx.min.js",
            "archive.css",
            "import.css",
            "language.css",
            "language.js",
        }:
            abort(404)
        return send_file("static/" + name, etag=False)

    @app.get(prefix + "objects/<bucket>/<name>")
    def attachment(bucket, name):
        if not re.fullmatch(
            r"[a-f0-9]{2}/[a-f0-9]{64}\.[a-z0-9]+", bucket + "/" + name
        ):
            abort(404)
        with lock:
            file = root / "objects" / bucket / name
            if (
                file.stem in m.get("deleted", {}).get("objects", [])
                or not file.is_file()
                or file.resolve() != file.absolute()
            ):
                abort(404)
            mime = MIMES.get(file.suffix, "application/octet-stream")
            if file.suffix == ".dat":
                with file.open("rb") as f:
                    if f.read(12)[4:] == b"ftypavif":
                        mime = "image/avif"
            return send_file(
                file.absolute(),
                mimetype=mime,
                as_attachment=mime == "application/octet-stream",
                etag=False,
            )

    @app.get(prefix + "suggestions")
    def suggestions():
        with lock:
            if "files" not in m:
                abort(404)
            return page(
                root, m, {"q": request.args.get("q", "")}, demo=demo, suggestions=True
            )

    @app.get(prefix)
    def index():
        with lock:
            args = {k: v for k, v in request.args.items() if v}
            if demo:
                args.pop("import", None)
            try:
                if "files" not in m or args.get("import"):
                    return screen(root, len(m["chats"]))
                return page(root, m, args, demo=demo)
            except (IndexError, ValueError):
                abort(400)

    return app


def serve(root, *, demo=False, default_language=None):
    app = create_app(root, demo=demo, default_language=default_language)
    with make_server(
        "127.0.0.1", 0, app, threaded=True, request_handler=PrivateHandler
    ) as server:
        host = f"127.0.0.1:{server.server_port}"
        app.config["ARCHIVE_HOST"] = host
        print(
            "http://"
            + host
            + app.config["ARCHIVE_PREFIX"]
            + ("?id=demo-0" if demo else ""),
            flush=True,
        )
        server.serve_forever()
