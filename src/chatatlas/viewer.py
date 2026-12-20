"""Desktop and container viewer. Each process owns one isolated archive."""

import json
import re
import secrets
import sqlite3
import subprocess
import tempfile
import threading
import time
import zipfile
from io import BytesIO
from pathlib import Path

from flask import Flask, abort, g, request, send_file
from werkzeug.serving import WSGIRequestHandler, make_server

from . import server as runtime
from .archive import apply_projects, convert, git, key, load
from .deletion import clear_archive, remove
from .importer import Progress, choose_folder, folder_preview, receive, screen, unpack
from .language import language, preferred, tr
from .media import MIMES
from .project_sync import name_map, rename_plan
from .ui import page


class PrivateHandler(WSGIRequestHandler):
    def log(self, *args):
        # Request paths contain a capability token and private search terms.
        pass


def create_app(
    root, *, demo=False, default_language=None, server=False, proxy=None, inbox=None
):
    root = root.resolve()
    app = Flask(__name__, static_folder=None)
    app.jinja_env.globals["server"] = server
    app.url_map.merge_slashes = False
    app.config["ARCHIVE_HOST"] = "127.0.0.1"
    m = load(root) if (root / "manifest.json").is_file() else {"chats": {}}
    lock = threading.Lock()
    progress = Progress()
    selected = None
    prefix = "/" if server else "/" + secrets.token_urlsafe(24) + "/"

    app.config["ARCHIVE_PREFIX"] = prefix

    job = {}

    def import_result():
        return {
            "count": len(m["chats"]),
            "projects": len(
                set(m["projects"])
                | {c["project_id"] for c in m["chats"].values() if c["project_id"]}
            ),
            "files": progress.state["files"],
            "projectSync": tr("server_projects")
            if server
            else progress.state["projectSync"],
            "summary": progress.state["summary"],
            "missing": sum(len(c["missing"]) for c in m["chats"].values()),
        }

    def process(paths, temp, locale, started):
        nonlocal m
        language.set(locale)
        try:
            runtime.check_export(paths, root.parent)
            with runtime.transaction(root) as pending:
                convert(pending, paths, False, progress.report)
                updated = load(pending)
            m = updated
            job.update(result=import_result(), duration=time.monotonic() - started)
        except zipfile.BadZipFile:
            job.update(error=tr("the_zip_file_is_damaged_or_incomplete"))
        except Exception as exc:
            allowed = [
                tr(k)
                for k in (
                    "server_space",
                    "server_limits",
                    "no_chats_found_in_conversations_json_or_conversations",
                )
            ]
            job.update(error=str(exc) if str(exc) in allowed else tr("server_failure"))
        finally:
            try:
                temp.cleanup()
            finally:
                job.update(running=False)
                lock.release()

    if server:
        from .transfer import ZipTransfer

        transfer = ZipTransfer(root.parent)

        @app.post("/upload")
        def upload():
            if demo or request.headers.get("Origin") != g.origin:
                abort(403)
            key = request.headers.get("X-Upload-Key", "")
            if key:
                if request.headers.get("X-Upload-Cancel") == "1":
                    return transfer.cancel(key)
                return transfer.write(key, request.headers.get("X-Part", -1, type=int))
            if lock.locked():
                abort(409)
            try:
                return transfer.begin(request.headers.get("X-Zip-Size", 0, type=int))
            except (ValueError, OSError):
                return {"error": tr("server_space")}, 507

        @app.get("/healthz")
        def health():
            return {"status": "ok"}

    @app.before_request
    def guard():
        if server:
            if request.endpoint == "health":
                return None
            if proxy:
                if not runtime.trusted_peer(request.remote_addr, proxy):
                    abort(403)
                # The socket peer must match the configured Umbrel app proxy.
                # Never accept forwarded identity or a forwarded Host.
                scheme = (
                    request.headers.get("X-Forwarded-Proto", request.scheme)
                    .split(",")[-1]
                    .strip()
                )
                if scheme not in ("http", "https"):
                    abort(403)
            else:
                scheme = request.scheme
                if not re.fullmatch(
                    r"(?:localhost|127\.0\.0\.1)(?::[0-9]+)?", request.host
                ):
                    abort(403)
            g.origin = scheme + "://" + request.host
        else:
            if request.headers.get("Host") != app.config[
                "ARCHIVE_HOST"
            ] or not request.path.startswith(prefix):
                abort(404)
            g.origin = "http://" + app.config["ARCHIVE_HOST"]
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

    @app.get(prefix + "project-names.json")
    def download_names():
        if demo or "projects" not in m:
            abort(403)
        with lock:
            return name_map(m, desktop=not server), {
                "Content-Disposition": 'attachment; filename="chatatlas-project-names.json"'
            }

    @app.post(prefix + "project-names")
    @app.post(prefix + "choose-folder")
    @app.post(prefix + "delete")
    @app.post(prefix + "import")
    def modify():
        nonlocal m, progress, selected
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
        naming = (
            request.path == prefix + "project-names"
            and request.headers.get("X-Project-Names") == "1"
            and request.is_json
        )
        token = request.headers.get("X-Folder-Token")
        upload_key = request.headers.get("X-Upload-Key") if server else None
        importing = request.path == prefix + "import" and (
            token
            or upload_key
            or request.headers.get("X-Export-Sizes")
            or request.headers.get("X-Manifest-Length")
        )
        if (
            not (choose or importing or deleting or naming)
            or request.headers.get("Origin") != g.origin
        ):
            return abort(403)
        if not lock.acquire(False):
            return abort(409)
        handed_off = False
        try:
            if naming:
                if (
                    "projects" not in m
                    or not 0 < (request.content_length or 0) <= 1048576
                ):
                    abort(400)
                data = request.get_json()
                if not isinstance(data, dict) or data.get("revision") != git(
                    root, "rev-parse", "HEAD"
                ):
                    abort(409)
                plan = rename_plan(m, data.get("names"))
                if server:
                    with runtime.transaction(root) as pending:
                        apply_projects(pending, plan, names_only=True)
                else:
                    apply_projects(root, plan, names_only=True)
                m = load(root)
                return {"saved": len(plan)}
            if deleting:
                length = int(request.headers.get("Content-Length", 0))
                if not 0 < length <= 4096:
                    raise ValueError(tr("invalid_request"))
                payload = json.loads(request.stream.read(length))
                if not isinstance(payload, dict) or not isinstance(
                    payload.get("id"), str
                ):
                    raise ValueError(tr("invalid_request"))
                if payload.get("kind") == "all":
                    if payload.get("confirmation") != "DELETE" or "files" not in m:
                        raise ValueError(tr("invalid_request"))
                    if server:
                        with runtime.transaction(root, replace=True) as pending:
                            updated = clear_archive(root, payload["id"], pending)
                    else:
                        updated = clear_archive(root, payload["id"])
                    m = updated
                    selected = None
                    job.clear()
                elif server:
                    with runtime.transaction(root) as pending:
                        updated = remove(pending, payload.get("kind"), payload["id"])
                    m = updated
                    job.clear()
                else:
                    m = remove(root, payload.get("kind"), payload["id"])
                progress = Progress()
                result = {"deleted": True}
            elif choose:
                if server and not inbox:
                    abort(403)
                folder = inbox if server else choose_folder()
                if server and (not folder.is_dir() or folder.resolve() != folder):
                    raise ValueError(tr("server_failure"))
                result = {}
                if folder:
                    preview = folder_preview(folder, root)
                    selected = (secrets.token_urlsafe(24), folder)
                    result = {"token": selected[0], "name": folder.name, **preview}
            else:
                progress = Progress()
                paths = None
                if token:
                    if not selected or token != selected[0]:
                        raise ValueError(tr("select_the_folder_again"))
                    folder = selected[1]
                    if not folder.is_dir() or folder.resolve() != folder:
                        raise ValueError(tr("folder_unavailable_select_it_again"))
                    progress.report(tr("reading_folder"), 0, 0)
                    paths = [folder]
                    if not server:
                        convert(root, paths, False, progress.report)
                        m = load(root)
                    selected = None
                if server:
                    started = time.monotonic()
                    temp = tempfile.TemporaryDirectory()
                    job.clear()
                    job.update(running=True)
                    try:
                        if upload_key:
                            paths = transfer.finish(upload_key, Path(temp.name))
                        elif paths is None:
                            paths = unpack(
                                Path(temp.name),
                                request.headers,
                                request.stream,
                                progress.report,
                                server=True,
                            )
                        progress.report(tr("checking_export"), 0, 0)
                        threading.Thread(
                            target=process,
                            args=(paths, temp, language.get(), started),
                            daemon=True,
                        ).start()
                        handed_off = True
                        return {"running": True}, 202
                    finally:
                        if not handed_off:
                            job.update(running=False, error=tr("server_failure"))
                            temp.cleanup()
                elif not token:
                    m = receive(root, request.headers, request.stream, progress.report)
                result = import_result()
            status = 200
        except zipfile.BadZipFile:
            status, result = (
                400,
                {"error": tr("the_zip_file_is_damaged_or_incomplete")},
            )
        except (ValueError, OSError) as exc:
            status, result = (
                400,
                {
                    "error": tr("server_failure")
                    if server and isinstance(exc, OSError)
                    else str(exc)
                },
            )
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
            if not handed_off:
                lock.release()

        return result, status

    @app.get(prefix + "progress")
    def snapshot():
        state = progress.snapshot()
        if server:
            state.pop("summary", None)
            state.update(job)
        return state

    @app.get(prefix + "<name>")
    def asset(name):
        if name not in {
            "archive.js",
            "import.js",
            "preflight.js",
            "htmx.min.js",
            "archive.css",
            "echo.svg",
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

    @app.get(prefix + "conversation.md")
    def download_markdown():
        cid = request.args.get("id", "")
        try:
            branch = int(request.args.get("branch", "0"))
        except ValueError:
            abort(400)
        version = request.args.get("version")
        with lock:
            chat = m["chats"].get(cid)
            if not chat:
                abort(404)
            if not 0 <= branch <= len(chat["branches"]):
                abort(400)
            folder = "chats/" + key(cid)
            if version:
                if (
                    branch
                    or version
                    not in git(
                        root, "log", "--format=%H", "--", folder + "/conversation.json"
                    ).splitlines()
                ):
                    abort(404)
                data = subprocess.check_output(
                    ["git", "-C", root, "show", f"{version}:{folder}/conversation.md"]
                )
            else:
                rel = chat["branches"][branch - 1] if branch else "conversation.md"
                if branch and not re.fullmatch(r"branches/[a-f0-9]{20}\.md", rel):
                    abort(404)
                path = root / folder / rel
                if path.resolve() != path or not path.is_file():
                    abort(404)
                data = path.read_bytes()
            title = re.sub(r"[^\w .()-]", "_", chat["title"])[:60].strip(" .")
            suffix = f"-{version[:8]}" if version else f"-{branch}" if branch else ""
            return send_file(
                BytesIO(data),
                mimetype="text/markdown",
                as_attachment=True,
                download_name=f"{title or 'chat'}{suffix}.md",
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
        if server and job.get("running"):
            return screen(
                root,
                initialized="files" in m,
                guide=True,
                server=True,
                inbox=bool(inbox),
                running=True,
            )
        with lock:
            args = {k: v for k, v in request.args.items() if v}
            if demo:
                args.pop("import", None)
            try:
                if "files" not in m or args.get("import"):
                    return screen(
                        root,
                        initialized="files" in m,
                        guide=args.get("guide") == "1",
                        server=server,
                        inbox=bool(inbox),
                    )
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
