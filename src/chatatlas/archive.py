import argparse
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import unquote

from .formatting import clean
from .incremental import Changes, signature
from .language import tr
from .media import IMAGES
from .project_sync import sync_projects

SHARD = re.compile(r"conversations(?:[-_]\d+)?\.json$", re.IGNORECASE)
FID = re.compile(
    r"file[-_](?:[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}|[a-zA-Z0-9]+)|file[a-f0-9]{16,}",
    re.IGNORECASE,
)
POINTER = re.compile(r'(?:file-service|sediment|asset)://([^/\s"?#)]+)')


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def key(value):
    return hashlib.sha256(value.encode()).hexdigest()[:20]


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data, encoding="utf8")


def git(root, *args):
    return subprocess.check_output(["git", "-C", root, *args], text=True).strip()


@contextlib.contextmanager
def source(paths):
    with contextlib.ExitStack() as stack:
        entries = []
        for path in paths:
            if path.is_dir():
                entries.extend(
                    (p.relative_to(path).as_posix(), p.open)
                    for p in path.rglob("*")
                    if not p.is_symlink()
                    and p.is_file()
                    and p.name != ".DS_Store"
                    and "__MACOSX" not in p.relative_to(path).parts
                )
            elif path.suffix.lower() == ".json":
                entries.append((path.name, path.open))
            else:
                z = stack.enter_context(zipfile.ZipFile(path))
                stamp = signature(path.open)
                for i in z.infolist():
                    if not i.is_dir():

                        def opener(mode, i=i, z=z):
                            return z.open(i)

                        opener.signature = stamp + [i.header_offset, i.CRC, i.file_size]
                        entries.append((i.filename, opener))
        yield sorted(entries, key=lambda e: e[0])


def extension(head, name):
    signatures = {
        b"\x89PNG\r\n\x1a\n": "png",
        b"\xff\xd8\xff": "jpg",
        b"%PDF-": "pdf",
        b"GIF8": "gif",
        b"ID3": "mp3",
        b"OggS": "ogg",
        b"fLaC": "flac",
        b"PK\x03\x04": "zip",
        b"\x1aE\xdf\xa3": "webm",
    }
    if head[4:12] in (b"ftypavif", b"ftypavis"):
        return "avif"
    if head[8:12] in (b"WEBP", b"WAVE", b"ftyp"):
        return {
            b"WEBP": "webp",
            b"WAVE": "wav",
            b"ftyp": "m4a" if head[12:15] == b"M4A" else "mp4",
        }[head[8:12]]
    for prefix, ext in signatures.items():
        if head.startswith(prefix):
            if ext == "zip" and Path(name).suffix in (".docx", ".xlsx", ".pptx"):
                return Path(name).suffix[1:]
            return ext
    suffix = Path(name).suffix.lower()[1:]
    return suffix if re.fullmatch("[a-z0-9]{1,8}", suffix) else "dat"


def stage_blob(opener, stage, existing=None):
    # A repacked ZIP has different timestamps. Compare bytes before staging.
    if existing is not None and existing.is_file():
        with opener("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256")
        if digest.hexdigest() == existing.stem:
            return existing

    digest = hashlib.sha256()
    with (
        opener("rb") as stream,
        tempfile.NamedTemporaryFile(dir=stage, delete=False) as out,
    ):
        head = stream.read(64)
        block = head
        while block:
            digest.update(block)
            out.write(block)
            block = stream.read(1024 * 1024)
    return Path(out.name), digest.hexdigest(), head


def publish_blob(result, stage, root, name):
    # Publish in source order so identical bytes always get the same extension.
    temp, sha, head = result
    folder = Path("objects") / sha[:2]
    for base in (root, stage):
        existing = next((base / folder).glob(sha + ".*"), None)
        if existing:
            temp.unlink()
            return str(existing.relative_to(base))
    dest = folder / (sha + "." + extension(head, name))
    (stage / folder).mkdir(parents=True, exist_ok=True)
    os.replace(temp, stage / dest)
    return str(dest)


def names(data):
    if isinstance(data, list):
        for row in data:
            yield from names(row)
    elif isinstance(data, dict):
        fid = data.get("file_id") or data.get("id")
        label = data.get("file_name") or data.get("filename") or data.get("name")
        if fid and label:
            yield str(fid), str(label)
        for k, v in data.items():
            if isinstance(v, str) and k.startswith("file"):
                yield k, v
            elif isinstance(v, (list, dict)):
                yield from names(v)


def read_export(entries, stage, root, manifest, report, explicit=None, changes=None):
    report(
        tr("Metadaten lesen", "Reading metadata"),
        0,
        0,
        files=0,
        filesTotal=len(entries),
        found=0,
    )
    changes = changes or Changes(root)
    deleted = manifest.get("deleted", {})
    blocked_chats = set(deleted.get("chats", []))
    blocked_objects = set(deleted.get("objects", []))
    blocked_ids = set(deleted.get("file_ids", []))
    excluded = 0
    labels = {}
    chats = {}
    files = manifest["files"]
    projects = manifest["projects"]
    for path, opener in entries:
        base = Path(path).name
        if base in (
            "conversation_asset_file_names.json",
            "library_files.json",
            "projects.json",
            "gizmos.json",
        ):
            with opener("rb") as f:
                data = json.load(f)
            labels.update(names(data))
            if base in ("projects.json", "gizmos.json"):
                if isinstance(data, dict):
                    data = data.get("projects", data.get("gizmos", list(data.values())))
                for row in data or []:
                    if isinstance(row, dict):
                        pid = row.get("project_id") or row.get("id")
                        if pid and row.get("name"):
                            projects[str(pid)] = row["name"]
                        for cid in row.get("conversation_ids") or []:
                            if pid:
                                if str(cid) in blocked_chats:
                                    continue
                                manifest["membership"][str(cid)] = str(pid)
                                if explicit is not None:
                                    explicit.add(str(cid))
    shards, assets = [], []
    for entry in entries:
        (shards if SHARD.fullmatch(Path(entry[0]).name) else assets).append(entry)
    for number, (path, opener) in enumerate(shards):
        report(
            tr("Chatdateien lesen", "Reading conversation files"),
            number,
            len(shards),
            files=number,
            found=len(chats),
        )
        cached = changes.cached(path, opener)
        if (
            cached
            and cached.get("ids")
            and all(
                cid in manifest["chats"]
                and cid not in chats
                and (root / "chats" / key(cid) / "conversation.json").is_file()
                for cid in cached["ids"]
            )
        ):
            changes.cache[path] = cached
            for cid in cached["ids"]:
                chats[cid] = root / "chats" / key(cid) / "conversation.json"
            continue
        shard_ids = []
        changes.cache.setdefault(path, {})["ids"] = shard_ids
        with opener("rb") as f:
            rows = json.load(f)
            if isinstance(rows, dict):
                rows = rows.get("conversations", [rows])
            for c in rows:
                cid = c.get("conversation_id") or c.get("id")
                if not cid or not isinstance(c.get("mapping"), dict):
                    raise ValueError(
                        f"{tr('Chat ohne ID oder mapping in', 'Chat missing an ID or mapping in')} {path}"
                    )
                cid = str(cid)
                if cid in blocked_chats:
                    excluded += 1
                    continue
                dest = stage / "chats" / key(cid) / "conversation.json"
                serialized = dump(c)
                shard_ids.append(cid)
                existing = root / "chats" / key(cid) / "conversation.json"
                if cid in chats and chats[cid].read_text() != serialized:
                    raise ValueError(
                        f"{tr('Widersprüchliche Chat-ID', 'Conflicting chat ID')} {cid}"
                    )
                digest = hashlib.sha256(serialized.encode()).hexdigest()
                changes.chats[cid] = digest
                prior = (changes.baseline or {}).get("chats", {}).get(cid)
                if existing.is_file() and (
                    (prior and prior == digest)
                    or (not prior and existing.read_text() == serialized)
                ):
                    dest = existing
                else:
                    write(dest, serialized)
                chats[cid] = dest
                report(
                    tr("Chatdateien lesen", "Reading conversation files"),
                    number,
                    len(shards),
                    found=len(chats),
                )
            del rows
    report(
        tr("Chatdateien lesen", "Reading conversation files"),
        len(shards),
        len(shards),
        files=len(shards),
        found=len(chats),
    )
    if not chats and not excluded:
        raise ValueError(
            tr(
                "Keine Chats in conversations.json oder conversations-NNN.json gefunden.",
                "No chats found in conversations.json or conversations-NNN.json.",
            )
        )
    seen = {}
    pending = []
    for path, opener in assets:
        cached = changes.cached(path, opener)
        old = files.get(path)
        if (
            cached
            and old
            and cached.get("object") == old["object"]
            and (root / old["object"]).is_file()
        ):
            changes.cache[path] = cached
            changes.reused += 1
            seen[path] = old["object"]
            changes.files[path] = old["object"]
            base = Path(path).name
            old["name"] = labels.get(base) or labels.get(old["id"], old["name"])
        else:
            pending.append((path, opener))
    skipped = changes.reused
    assets = pending
    report(
        tr("Anhänge und weitere Dateien lesen", "Reading attachments and other files"),
        0,
        len(assets),
    )
    with ThreadPoolExecutor(max_workers=10) as pool:
        jobs = [
            pool.submit(
                stage_blob,
                opener,
                stage,
                root / files[path]["object"] if path in files else None,
            )
            for path, opener in assets
        ]
        next_file = 0
        try:
            for done, job in enumerate(as_completed(jobs), 1):
                job.result()
                report(
                    tr(
                        "Anhänge und weitere Dateien lesen",
                        "Reading attachments and other files",
                    ),
                    done,
                    len(assets),
                    files=len(shards) + skipped + done,
                )
                while next_file < len(jobs) and jobs[next_file].done():
                    path = assets[next_file][0]
                    base = Path(path).name
                    match = FID.search(base)
                    fid = match[0] if match else Path(base).stem
                    label = labels.get(base) or labels.get(fid, base)
                    staged = jobs[next_file].result()
                    digest = staged.stem if isinstance(staged, Path) else staged[1]
                    if digest in blocked_objects or fid in blocked_ids:
                        if not isinstance(staged, Path):
                            staged[0].unlink()
                        next_file += 1
                        continue
                    if isinstance(staged, Path):
                        obj = str(staged.relative_to(root))
                        changes.reused += 1
                    else:
                        obj = publish_blob(staged, stage, root, label)
                    if path in seen and seen[path] != obj:
                        raise ValueError(
                            f"{tr('Doppelter Dateiname', 'Duplicate file name')} {path}"
                        )
                    changes.files[path] = obj
                    changes.cache.setdefault(path, {})["object"] = obj
                    seen[path] = obj
                    files[path] = {"name": label, "id": fid, "object": obj}
                    next_file += 1
        finally:
            for job in jobs:
                job.cancel()
    report(
        tr("Anhänge und weitere Dateien lesen", "Reading attachments and other files"),
        len(assets),
        len(assets),
        files=len(entries),
    )
    return chats


def file_lookup(files):
    lookup = {}
    variants = {}
    for path, item in files.items():
        for alias in (item["id"], Path(path).name, Path(path).stem, item["name"]):
            if alias in lookup and lookup[alias] != item:
                lookup[alias] = None
            else:
                lookup[alias] = item
        # Some sediment pointers use a different separator than the export file.
        match = re.fullmatch(r"file[-_]?([a-fA-F0-9]{16,})", item["id"])
        if match:
            for prefix in ("file-", "file_", "file"):
                alias = prefix + match[1]
                prior = variants.setdefault(alias, item)
                if prior and prior["object"] != item["object"]:
                    variants[alias] = None
    for alias, item in variants.items():
        lookup.setdefault(alias, item)
    return lookup


def image_pointer(part):
    if not isinstance(part, dict):
        return None
    pointer = part.get("asset_pointer")
    match = POINTER.match(pointer) if isinstance(pointer, str) else None
    if match:
        return match[1]
    if part.get("content_type") == "image_asset_pointer":
        fid = part.get("file_id") or pointer
        return fid if isinstance(fid, str) else None
    return None


def inline_images(message, body, images, *, rich):
    """Preserve multimodal part order and resolve local sandbox image embeds."""
    content = message.get("content") or {}
    parts = content.get("parts") or []
    placed = set()
    if content.get("content_type") != "code" and any(
        image_pointer(p) in images for p in parts
    ):
        ordered = []
        for part in parts:
            fid = image_pointer(part)
            if fid in images:
                ordered.append(images[fid])
                placed.add(fid)
            elif isinstance(part, str):
                ordered.append(part)
            elif isinstance(part, dict) and part.get("text"):
                ordered.append(str(part["text"]))
        body = "\n\n".join(ordered)
        if not rich:
            body = clean(body, message.get("metadata") or {})

    def embed(match):
        fid = Path(unquote(match[1])).name
        if fid in images:
            placed.add(fid)
            return images[fid]
        return match[0]

    if content.get("content_type") != "code":
        body = re.sub(
            r"!\[[^\]\n]*\]\((?:sandbox:/mnt/data/|file-service://|sediment://|asset://)([^)\n]+)\)",
            embed,
            body,
        )
    return body, placed


def references(message):
    content = json.dumps(message.get("content"), ensure_ascii=False)
    refs = dict.fromkeys(POINTER.findall(content))
    for part in (message.get("content") or {}).get("parts") or []:
        fid = image_pointer(part)
        if isinstance(fid, str):
            refs.setdefault(fid, None)
    for a in (message.get("metadata") or {}).get("attachments") or []:
        if isinstance(a, dict):
            fid = a.get("id") or a.get("file_id")
            if fid:
                refs[str(fid)] = a.get("name")
    for name in re.findall(r'sandbox:/mnt/data/([^\s)"?#]+)', content):
        refs[Path(unquote(name)).name] = unquote(name)
    return refs


def display(message, *, rich=False):
    content = message.get("content") or {}
    parts = content.get("parts") or [content.get("text", "")]
    lines = []
    for part in parts:
        if isinstance(part, str):
            lines.append(part)
        elif isinstance(part, dict) and part.get("text"):
            lines.append(str(part["text"]))
    body = "\n\n".join(lines)
    if content.get("content_type") == "code":
        fence = "`" * max(
            3, max((len(x) + 1 for x in re.findall(r"`+", body)), default=3)
        )
        lang = re.sub(r"[^a-zA-Z0-9+#_-]", "", str(content.get("language") or ""))
        return f"{fence}{lang}\n{body}\n{fence}"
    return (
        clean(body, message.get("metadata") or {})
        if not rich and (message.get("author") or {}).get("role") == "assistant"
        else body
    )


def render(c, info, folder, lookup, *, selected=None, blocked=()):
    nodes = c["mapping"]
    parents = {v.get("parent") for v in nodes.values()}
    leaves = sorted(set(nodes) - parents)
    active = c.get("current_node")
    if active not in nodes:
        active = max(
            leaves,
            key=lambda n: ((nodes[n].get("message") or {}).get("create_time") or 0, n),
            default=None,
        )
    missing = set()
    linked = {}
    visited = set()
    paths = {}
    messages = {}
    for leaf in [active] + [n for n in leaves if n != active]:
        rel = "conversation.md" if leaf == active else "branches/" + key(leaf) + ".md"
        if selected is not None and selected != rel:
            continue
        chain = []
        seen = set()
        node = leaf
        while node is not None:
            if node in seen or node not in nodes:
                raise ValueError(
                    f"{tr('Ungültiger Nachrichtenbaum in', 'Invalid message tree in')} {info['id']}"
                )
            seen.add(node)
            chain.append(nodes[node].get("message"))
            node = nodes[node].get("parent")
        visited.update(seen)
        turns = []
        lines = ["# " + info["title"]]
        for msg in reversed(chain):
            if not msg:
                continue
            role = (msg.get("author") or {}).get("role")
            if id(msg) not in messages:
                messages[id(msg)] = (
                    display(msg, rich=selected is not None),
                    references(msg),
                )
            body, refs = messages[id(msg)]
            links = []
            images = {}
            for fid, label in refs.items():
                item = lookup.get(fid)
                if fid in blocked:
                    continue
                if not item:
                    missing.add(fid)
                    links.append(
                        (
                            "⚠ Datei fehlt · "
                            if selected is None
                            else tr("⚠ Datei fehlt · ", "⚠ Missing file · ")
                        )
                        + fid
                    )
                    continue
                linked[fid] = item
                target = os.path.relpath(item["object"], (folder / rel).parent)
                title = (
                    str(label or item["name"])
                    .replace("]", "")
                    .replace("[", "")
                    .replace("\n", " ")
                )
                if title.lower().endswith(".dat"):
                    title = (
                        item["name"]
                        if not item["name"].lower().endswith(".dat")
                        else Path(title).stem + Path(target).suffix
                    )
                image = Path(target).suffix.lower() in IMAGES or (
                    Path(title).suffix.lower() == ".avif"
                    and Path(target).suffix == ".dat"
                )
                if image:
                    title = re.sub(r"[\r\n\\\[\]]", " ", title)
                    images[fid] = f"![{title}]({target})"
                else:
                    links.append(f"[{title}]({target})")
            if role in ("system", "developer"):
                continue
            hidden = (msg.get("metadata") or {}).get(
                "is_visually_hidden_from_conversation"
            )
            if hidden:
                # A hidden generator can carry the actual result. Never show its
                # instructions, input attachments or other tool state.
                if role != "tool" or (msg.get("author") or {}).get("name") not in (
                    "image_gen",
                    "image_gen.text2im",
                    "dalle.text2im",
                    "dalle",
                ):
                    continue
                images = {
                    fid: images[fid]
                    for part in (msg.get("content") or {}).get("parts") or []
                    if isinstance(part, dict)
                    and part.get("content_type") == "image_asset_pointer"
                    and (fid := image_pointer(part)) in images
                }
                body, links = "", []
            if images:
                placed = set()
                if role == "assistant":
                    body, placed = inline_images(
                        msg, body, images, rich=selected is not None
                    )
                seen_objects = {linked[k]["object"] for k in placed}
                for fid, image_link in images.items():
                    obj = linked[fid]["object"]
                    if obj not in seen_objects:
                        links.append(image_link)
                        seen_objects.add(obj)
            if body or links:
                if selected is not None:
                    meta = dict(msg.get("metadata") or {})
                    meta.update(_message_id=msg.get("id"), _time=msg.get("create_time"))
                    turns.append((role, body, links, meta))
                    continue
                lines += [
                    "## "
                    + {"assistant": "ChatGPT", "user": "Du", "tool": "Werkzeug"}.get(
                        role, role or "Nachricht"
                    ),
                    body,
                    *links,
                ]
        if selected is not None:
            return turns
        paths[rel] = "---\n" + dump(info) + "---\n\n" + "\n\n".join(lines) + "\n"
    if selected is not None:
        raise ValueError("Unbekannter Verlauf")
    if set(nodes) != visited:
        raise ValueError(tr("Zyklus im Nachrichtenbaum", "Cycle in message tree"))
    info.update(
        missing=sorted(missing),
        attachments=linked,
        branches=sorted(set(paths) - {"conversation.md"}),
    )
    return paths


def load(root):
    return json.loads((root / "manifest.json").read_text())


def database(root):
    return sqlite3.connect(f"{(root / 'search.sqlite').as_uri()}?mode=ro", uri=True)


def search(root, query):
    with contextlib.closing(database(root)) as db:
        return [
            r[0]
            for r in db.execute(
                "SELECT DISTINCT id FROM chats WHERE chats MATCH ?",
                ('"' + query.replace('"', '""') + '"',),
            )
        ]


def prepare(root, stage, entries, report):
    manifest = (
        load(root)
        if (root / "manifest.json").exists()
        else {"chats": {}, "files": {}, "projects": {}, "membership": {}}
    )
    prior_files = {k: v["object"] for k, v in manifest["files"].items()}
    changes = Changes(root)
    explicit = set()
    chats = read_export(entries, stage, root, manifest, report, explicit, changes)
    report(
        tr(
            "Projekte mit lokaler App abgleichen",
            "Matching projects with the local app",
        ),
        0,
        0,
    )
    status = sync_projects(manifest, manifest["chats"].keys() | chats.keys(), explicit)
    print(status)
    report(
        tr("Projektabgleich abgeschlossen", "Project matching complete"),
        1,
        1,
        projectSync=status,
    )
    if changes.baseline is None:
        changes.baseline = {
            "chats": {cid: "old" for cid in manifest["chats"]},
            "files": prior_files,
        }
    lookup = file_lookup(manifest["files"])
    catalog = manifest["chats"]
    previous = set(catalog)
    with contextlib.closing(sqlite3.connect(stage / "search.sqlite")) as db:
        indexed = (root / "search.sqlite").exists()
        if not indexed:
            db.execute(
                "CREATE VIRTUAL TABLE chats USING fts5(id UNINDEXED, title, body)"
            )
        ids = sorted(previous | chats.keys())
        report(
            tr("Chats aufbereiten", "Processing chats"),
            0,
            len(ids),
            chats=0,
            chatsTotal=len(ids),
        )
        for number, cid in enumerate(ids, 1):
            old = catalog.get(cid, {})
            folder = Path("chats") / key(cid)
            src = chats.get(cid, root / folder / "conversation.json")
            previous_hash = changes.baseline["chats"].get(cid)
            unchanged = src.is_relative_to(root) and bool(old)
            if cid in chats:
                if unchanged and previous_hash and previous_hash != "old":
                    changes.chats[cid] = previous_hash
                else:
                    if cid not in changes.chats:
                        changes.chats[cid] = hashlib.sha256(
                            src.read_bytes()
                        ).hexdigest()
                    if unchanged and previous_hash == "old":
                        changes.baseline["chats"][cid] = changes.chats[cid]
            if (
                unchanged
                and indexed
                and (
                    manifest["membership"].get(cid, old["project_id"])
                    == old["project_id"]
                    and manifest["projects"].get(old["project_id"], old["project"])
                    == old["project"]
                    and all(lookup.get(k) == v for k, v in old["attachments"].items())
                    and not any(lookup.get(k) for k in old["missing"])
                )
            ):
                report(
                    tr("Chats aufbereiten", "Processing chats"),
                    number,
                    len(ids),
                    chats=number,
                )
                continue
            if indexed and not changes.rendered:
                with contextlib.closing(database(root)) as source_db:
                    source_db.backup(db)
            changes.rendered.add(cid)
            if indexed:
                db.execute("DELETE FROM chats WHERE id=?", (cid,))
            c = json.loads(src.read_text())
            project = c.get("project") or {}
            if not isinstance(project, dict):
                project = {"name": str(project)}
            pid = str(
                c.get("project_id")
                or project.get("id")
                or manifest["membership"].get(cid)
                or c.get("gizmo_id")
                or old.get("project_id")
                or ""
            )
            name = (
                manifest["projects"].get(pid)
                or c.get("project_name")
                or project.get("name")
            )
            if not name and old.get("project_id") == pid:
                name = old.get("project")
            info = {
                "id": cid,
                "title": c.get("title") or "Ohne Titel",
                "project_id": pid,
                "project": name or pid or "Ohne Projekt",
                "archived": bool(c.get("is_archived")),
                "created": c.get("create_time"),
                "updated": c.get("update_time") or c.get("create_time"),
                "folder": str(folder),
            }
            pages = render(
                c,
                info,
                folder,
                lookup,
                blocked=manifest.get("deleted", {}).get("file_ids", []),
            )

            write(stage / folder / "metadata.json", dump(info))
            for rel, body in pages.items():
                write(stage / folder / rel, body)
                db.execute(
                    "INSERT INTO chats VALUES(?,?,?)",
                    (cid, info["title"], body.split("---\n\n", 1)[-1]),
                )
            catalog[cid] = info
            report(
                tr("Chats aufbereiten", "Processing chats"),
                number,
                len(ids),
                chats=number,
            )
        db.commit()
    if indexed and not changes.rendered:
        (stage / "search.sqlite").unlink(missing_ok=True)
    changes.finish(report)
    report(tr("Index schreiben", "Writing index"), 0, 0)
    save_catalog(stage, manifest)
    write(stage / ".gitignore", "/objects/\n/search.sqlite*\n.DS_Store\n")
    stats(manifest)
    return changes


def save_catalog(stage, manifest):
    catalog = manifest["chats"]
    index = ["# ChatGPT-Archiv"]
    group = None
    for i in sorted(
        catalog.values(),
        key=lambda i: (i["archived"], i["project"], -float(i["updated"] or 0), i["id"]),
    ):
        heading = ("Archiviert / " if i["archived"] else "") + i["project"]
        if group != heading:
            group = heading
            index.append("\n## " + group + "\n")
        index.append(f"- [{i['title']}]({i['folder']}/conversation.md)")
    write(stage / "README.md", "\n".join(index) + "\n")
    write(stage / "manifest.json", dump(manifest))


def apply_projects(root, projects):
    """Attach verified ChatGPT IDs without changing message bodies or the search index."""
    if git(root, "status", "--porcelain"):
        raise ValueError(
            tr("Archiv hat lokale Änderungen", "The archive has local changes")
        )
    m = load(root)
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        stage = Path(tmp)
        for pid, project in projects.items():
            name = project["name"]
            m["projects"][pid] = name
            for cid in project["ids"]:
                if cid in m.get("deleted", {}).get("chats", []):
                    continue
                m["membership"][cid] = pid
                info = m["chats"].get(cid)
                if not info or (info["project_id"] == pid and info["project"] == name):
                    continue
                info.update(project_id=pid, project=name)
                folder = Path(info["folder"])
                write(stage / folder / "metadata.json", dump(info))
                for rel in ["conversation.md", *info["branches"]]:
                    path = folder / rel
                    header, sep, body = (root / path).read_text().partition("\n---\n\n")
                    meta = json.loads(header.removeprefix("---\n"))
                    meta.update(project_id=pid, project=name)
                    write(stage / path, "---\n" + dump(meta).rstrip() + sep + body)
        save_catalog(stage, m)
        for file in stage.rglob("*"):
            if file.is_file():
                os.replace(file, root / file.relative_to(stage))
    git(
        root,
        "add",
        "--",
        "manifest.json",
        "README.md",
        *(["chats"] if m["chats"] else []),
    )
    if git(root, "diff", "--cached", "--name-only"):
        git(
            root,
            "-c",
            "user.name=ChatAtlas",
            "-c",
            "user.email=archive@localhost",
            "commit",
            "-qm",
            "ChatGPT-Projektzuordnungen aktualisieren",
        )


def stats(m):
    items = list(m["chats"].values())
    missing = sum(len(i["missing"]) for i in items)
    objects = {i["object"] for i in m["files"].values()}
    print(
        f"{len(items)} {tr('Chats ·', 'chats ·')} {len(objects)} {tr('Dateiobjekte', 'file objects')} · {missing} {tr('fehlende Verweise', 'missing references')}"
    )
    from collections import Counter

    types = Counter(
        Path(i["object"]).suffix
        for path, i in m["files"].items()
        if path.lower().endswith(".dat")
    )
    if types:
        print(tr("DAT-Dateien", "DAT files"), dict(types))
    for i in items:
        if i["missing"]:
            print(i["folder"], *i["missing"])


def convert(root, paths, preview, report=lambda *args, **kwargs: None):
    if any(
        p.is_dir() and (root.is_relative_to(p) or p.is_relative_to(root)) for p in paths
    ):
        raise ValueError(
            tr(
                "Quelle und Archiv getrennt halten",
                "Keep the source and archive directories separate",
            )
        )
    if root.exists() and any(root.iterdir()):
        if not (root / ".git").is_dir() or not (root / "manifest.json").is_file():
            raise ValueError(
                tr(
                    "Bitte leeren Archivordner auswählen",
                    "Select an empty archive folder",
                )
            )
        if git(root, "status", "--porcelain"):
            raise ValueError(
                tr(
                    "Lokale Änderungen im Archiv zuerst prüfen",
                    "Review local archive changes first",
                )
            )
    with tempfile.TemporaryDirectory() as tmp, source(paths) as entries:
        stage = Path(tmp)
        changes = prepare(root, stage, entries, report)
        if preview:
            return
        root.mkdir(parents=True, exist_ok=True)
        if not (root / ".git").exists():
            git(root, "init", "-q", "-b", "main")
        report(tr("Archiv speichern", "Saving archive"), 0, 0)
        # Install objects before publishing any references to them.
        for obj in stage.glob("objects/*/*"):
            dest = root / obj.relative_to(stage)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(obj, dest)
        for cid in changes.rendered:
            for branch in (root / "chats" / key(cid) / "branches").glob("*.md"):
                if not (stage / branch.relative_to(root)).exists():
                    branch.unlink()
        pending = [f for f in stage.rglob("*") if f.is_file()]
        for number, file in enumerate(pending):
            report(tr("Archiv speichern", "Saving archive"), number, len(pending))
            dest = root / file.relative_to(stage)
            if (
                dest.exists()
                and dest.suffix != ".sqlite"
                and file.read_bytes() == dest.read_bytes()
            ):
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(file, dest)
        report(tr("Git-Version sichern", "Saving Git revision"), 0, 0)
        git(
            root,
            "add",
            "-f",
            "--",
            ".gitignore",
            "README.md",
            "manifest.json",
            *(["chats"] if changes.rendered else []),
        )
        if git(root, "diff", "--cached", "--name-only"):
            git(
                root,
                "-c",
                "user.name=ChatAtlas",
                "-c",
                "user.email=archive@localhost",
                "commit",
                "-qm",
                "ChatGPT-Import " + datetime.date.today().isoformat(),
            )
            print(tr("Gesichert", "Saved"), git(root, "rev-parse", "--short", "HEAD"))
        else:
            print(tr("Unverändert", "Unchanged"))
        changes.save()


def verify(root, m):
    if git(root, "status", "--porcelain"):
        raise ValueError(
            tr("Archiv hat lokale Änderungen", "The archive has local changes")
        )
    git(root, "fsck", "--no-progress")
    objects = {row["object"] for row in m["files"].values()}
    for revision in git(root, "log", "--format=%H", "--", "manifest.json").splitlines():
        snapshot = json.loads(git(root, "show", revision + ":manifest.json"))
        objects.update(row["object"] for row in snapshot["files"].values())
    objects.update(
        str(p.relative_to(root))
        for p in root.glob("objects/*/*.*")
        if not p.name.startswith(".")
    )
    blocked = set(m.get("deleted", {}).get("objects", []))
    for obj in objects:
        if Path(obj).stem in blocked:
            if (root / obj).exists():
                raise ValueError(
                    tr(
                        "Gelöschte Datei weiterhin vorhanden",
                        "Deleted file still present",
                    )
                )
            continue
        with (root / obj).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != Path(obj).stem:
                raise ValueError(
                    f"{tr('Prüfsumme falsch für', 'Checksum mismatch for')} {obj}"
                )
    with contextlib.closing(database(root)) as db:
        if db.execute("pragma integrity_check").fetchone()[0] != "ok" or set(
            m["chats"]
        ) != {i[0] for i in db.execute("select id from chats")}:
            raise ValueError(tr("Suchindex beschädigt", "Corrupt search index"))
    stats(m)
    print(
        tr(
            "Git, Suchindex und Objekt-Prüfsummen geprüft",
            "Git, search index and object checksums verified",
        )
    )


def main():
    os.umask(0o077)
    from importlib.metadata import version

    parser = argparse.ArgumentParser(
        prog="chatgpt-archive"
        if Path(sys.argv[0]).name == "chatgpt-archive"
        else "chatatlas",
        description="ChatAtlas lets you search ChatGPT exports and Codex sessions locally. The interface supports English and German.",
    )
    parser.add_argument(
        "--version", action="version", version="%(prog)s " + version("chatatlas")
    )
    parser.add_argument(
        "--archive", type=Path, default=Path.home() / "Documents" / "ChatGPT-Archiv"
    )
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser(
        "demo", help="Browse a temporary read-only archive with fictional chats"
    )
    for action in ("inspect", "import"):
        p = sub.add_parser(
            action,
            help="Preview without saving"
            if action == "inspect"
            else "Import export ZIPs, folders or conversations.json",
        )
        p.add_argument("paths", nargs="+", type=Path)
        p.add_argument("--dry-run", action="store_true")
    for action, help_text in {
        "stats": "Count chats, attachments and missing references",
        "verify": "Check Git, SQLite and object digests",
        "backup": "Verify and run your configured Restic backup",
        "serve": "Start the local browser import and viewer",
    }.items():
        sub.add_parser(action, help=help_text)
    sub.add_parser("projects", help="Apply a local project mapping").add_argument(
        "mapping", type=Path
    )
    sub.add_parser("search", help="Search the archive for a phrase").add_argument(
        "query"
    )
    parser.add_argument(
        "--lang",
        choices=("en", "de"),
        help="CLI language and viewer default (otherwise use browser preferences)",
    )
    args = parser.parse_args()
    from .language import language

    if args.lang:
        language.set(args.lang)
    root = args.archive.resolve()
    try:
        if args.action == "demo":
            from .demo import run

            run(default_language=args.lang)
            return
        with open(
            Path(tempfile.gettempdir()) / ("chatgpt-" + key(str(root)) + ".lock"), "a"
        ) as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if args.action in ("inspect", "import"):
                convert(
                    root,
                    [p.resolve() for p in args.paths],
                    args.action == "inspect" or args.dry_run,
                )
                return
            if args.action == "projects":
                apply_projects(root, json.loads(args.mapping.read_text()))
                return
            if args.action == "serve":
                from .viewer import serve

                serve(root, default_language=args.lang)
                return
            m = load(root)
            if args.action == "search":
                for cid in search(root, args.query):
                    i = m["chats"][cid]
                    print(i["title"], root / i["folder"] / "conversation.md")
            elif args.action == "stats":
                stats(m)
            else:
                verify(root, m)
                if args.action == "backup":
                    subprocess.run(["restic", "backup", str(root)], check=True)
    except BlockingIOError:
        parser.error(
            tr(
                "Archiv in Benutzung. Viewer zuerst schließen.",
                "Archive in use. Close the viewer first.",
            )
        )
    except (
        ValueError,
        OSError,
        zipfile.BadZipFile,
        sqlite3.Error,
        subprocess.CalledProcessError,
    ) as e:
        parser.error(str(e))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
