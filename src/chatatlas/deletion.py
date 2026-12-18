"""Remove active archive entries and record exclusions for future imports."""

import contextlib
import json
import os
import re
import sqlite3
import subprocess
import tempfile
from contextlib import closing
from pathlib import Path

from .archive import database, dump, git, key, load, render, save_catalog, write
from .incremental import read_state, state_path
from .language import tr


def remove(root, kind, target):
    if git(root, "status", "--porcelain"):
        raise ValueError(
            tr(
                "Lokale Änderungen im Archiv zuerst prüfen.",
                "Review local archive changes first.",
            )
        )
    m = load(root)
    deleted = m.setdefault("deleted", {"chats": [], "objects": [], "file_ids": []})
    paths = set()
    affected = []
    removed_files = set()
    if kind == "chat" and target in m["chats"]:
        m["chats"].pop(target)
        folder = Path("chats") / key(target)
        paths.update(
            [
                folder / "conversation.json",
                folder / "metadata.json",
                folder / "conversation.md",
            ]
        )
        paths.update(
            p.relative_to(root) for p in (root / folder / "branches").glob("*.md")
        )
        deleted["chats"].append(target)
        m["membership"].pop(target, None)
    elif kind == "media" and re.fullmatch("[a-f0-9]{64}", target):
        removed_files = {
            path for path, v in m["files"].items() if Path(v["object"]).stem == target
        }
        if not removed_files:
            raise ValueError(
                tr("Datei nicht mehr vorhanden.", "File no longer available.")
            )
        for path in removed_files:
            item = m["files"].pop(path)
            obj = Path(item["object"])
            if not re.fullmatch(
                r"objects/[a-f0-9]{2}/[a-f0-9]{64}\.[a-z0-9]+", str(obj)
            ):
                raise ValueError(tr("Ungültiger Objektpfad.", "Invalid object path."))
            paths.add(obj)
            if item["id"].startswith(("file-", "file_")):
                deleted["file_ids"].append(item["id"])
        deleted["file_ids"] = sorted(set(deleted["file_ids"]))
        deleted["objects"].append(target)
        affected = [
            c
            for c in m["chats"].values()
            if any(Path(v["object"]).stem == target for v in c["attachments"].values())
        ]
    else:
        raise ValueError(
            tr("Eintrag nicht mehr vorhanden.", "Item no longer available.")
        )
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        stage = Path(tmp) / "new"
        stage.mkdir()
        with (
            closing(database(root)) as source,
            closing(sqlite3.connect(stage / "search.sqlite")) as db,
        ):
            source.backup(db)
            if kind == "chat":
                db.execute("DELETE FROM chats WHERE id=?", (target,))
            for info in affected:
                folder = Path("chats") / key(info["id"])
                c = json.loads((root / folder / "conversation.json").read_bytes())
                lookup = {
                    k: v
                    for k, v in info["attachments"].items()
                    if Path(v["object"]).stem != target
                }
                for k in info["attachments"].keys() - lookup.keys():
                    if k not in deleted["file_ids"]:
                        deleted["file_ids"].append(k)
                for k in ("attachments", "missing", "branches"):
                    info.pop(k)
                pages = render(c, info, folder, lookup, blocked=deleted["file_ids"])
                db.execute("DELETE FROM chats WHERE id=?", (info["id"],))
                for rel, body in pages.items():
                    write(stage / folder / rel, body)
                    db.execute(
                        "INSERT INTO chats VALUES(?,?,?)",
                        (info["id"], info["title"], body.split("---\n\n", 1)[-1]),
                    )
                write(stage / folder / "metadata.json", dump(info))
            db.commit()
        save_catalog(stage, m)
        state = read_state(root)
        if state:
            group = "chats" if kind == "chat" else "files"
            keys = {target} if kind == "chat" else removed_files
            for k in keys:
                state["snapshot"][group].pop(k, None)
            for k in ("new", "changed", "missing"):
                state["summary"][group][k] = [
                    v for v in state["summary"][group][k] if v not in keys
                ]
            state["cache"] = {
                k: v
                for k, v in state["cache"].items()
                if k not in removed_files and target not in v.get("ids", [])
            }
            write(stage / state_path(root).relative_to(root), dump(state))
        publish(root, stage, paths, kind)
    if kind == "chat":
        for directory in (root / folder / "branches", root / folder):
            with contextlib.suppress(OSError):
                directory.rmdir()
    return m


def publish(root, stage, paths, kind):
    # Keep replaced files until the Git commit succeeds, including untracked objects.
    backup = stage.parent / "old"
    additions = {p.relative_to(stage) for p in stage.rglob("*") if p.is_file()}
    installed = []
    moved = []
    try:
        for rel in paths | additions:
            dest = root / rel
            if dest.is_symlink() or not dest.resolve().is_relative_to(root.resolve()):
                raise ValueError(tr("Unsicherer Archivpfad.", "Unsafe archive path."))
            if dest.exists():
                (backup / rel).parent.mkdir(parents=True, exist_ok=True)
                os.replace(dest, backup / rel)
                moved.append(rel)
            if rel in additions:
                os.replace(stage / rel, dest)
                installed.append(rel)
        git(
            root,
            "add",
            "-u",
            "--",
            "README.md",
            "manifest.json",
            *(
                ["chats"]
                if kind == "chat" or any(p.parts[0] == "chats" for p in additions)
                else []
            ),
        )
        git(
            root,
            "-c",
            "user.name=ChatAtlas",
            "-c",
            "user.email=archive@localhost",
            "commit",
            "-qm",
            "Chat gelöscht" if kind == "chat" else "Medium gelöscht",
        )
    except (OSError, ValueError, subprocess.CalledProcessError):
        for rel in installed:
            (root / rel).unlink(missing_ok=True)
        for rel in moved:
            os.replace(backup / rel, root / rel)
        git(root, "reset", "-q", "HEAD", "--", "README.md", "manifest.json", "chats")
        raise
