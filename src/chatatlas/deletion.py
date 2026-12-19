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


def clear_archive(root, revision, replacement=None):
    """Reset the managed server archive or commit deletions in the desktop repo."""
    if git(root, "status", "--porcelain") or revision != git(root, "rev-parse", "HEAD"):
        raise ValueError(tr("archive_changed"))
    if not (root / ".git").is_dir() or (root / ".git").is_symlink():
        raise ValueError(tr("unsafe_archive_path"))
    old = load(root)
    deleted = old.get("deleted", {})
    ids = set(deleted.get("file_ids", []))
    hashes = set(deleted.get("objects", []))
    for item in old["files"].values():
        if item["id"].startswith(("file-", "file_")):
            ids.add(item["id"])
        hashes.add(Path(item["object"]).stem)
    # Include previously replaced media that still exist for older revisions.
    paths = set()
    for path in root.glob("objects/*/*"):
        rel = path.relative_to(root)
        if re.fullmatch(r"objects/[a-f0-9]{2}/[a-f0-9]{64}\.[a-z0-9]+", rel.as_posix()):
            hashes.add(path.stem)
            paths.add(rel)
    empty = {
        "chats": {},
        "files": {},
        "projects": {},
        "membership": {},
        "deleted": {
            "chats": sorted(set(deleted.get("chats", [])) | old["chats"].keys()),
            "objects": sorted(hashes),
            "file_ids": sorted(ids),
        },
    }
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        stage = replacement if replacement is not None else Path(tmp) / "new"
        stage.mkdir()
        save_catalog(stage, empty)
        with closing(sqlite3.connect(stage / "search.sqlite")) as db:
            db.execute(
                "CREATE VIRTUAL TABLE chats USING fts5(id UNINDEXED, title, body)"
            )
        if replacement is not None:
            write(stage / ".gitignore", "/objects/\n/search.sqlite*\n.DS_Store\n")
            git(stage, "init", "-q", "-b", "main")
            git(stage, "add", "-f", "--", ".gitignore", "README.md", "manifest.json")
            git(
                stage,
                "-c",
                "user.name=ChatAtlas",
                "-c",
                "user.email=archive@localhost",
                "commit",
                "-qm",
                "Archive cleared",
            )
        else:
            for cid in old["chats"]:
                folder = Path("chats") / key(cid)
                paths.update(
                    folder / name
                    for name in (
                        "conversation.json",
                        "conversation.md",
                        "metadata.json",
                    )
                )
                paths.update(
                    p.relative_to(root)
                    for p in (root / folder / "branches").glob("*.md")
                )
            paths.add(state_path(root).relative_to(root))
            publish(root, stage, paths, "all")
    return empty


def remove(root, kind, target):
    if git(root, "status", "--porcelain"):
        raise ValueError(tr("review_local_archive_changes_first_2"))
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
            raise ValueError(tr("file_no_longer_available"))
        for path in removed_files:
            item = m["files"].pop(path)
            obj = Path(item["object"])
            if not re.fullmatch(
                r"objects/[a-f0-9]{2}/[a-f0-9]{64}\.[a-z0-9]+", str(obj)
            ):
                raise ValueError(tr("invalid_object_path"))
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
        raise ValueError(tr("item_no_longer_available"))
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
                raise ValueError(tr("unsafe_archive_path"))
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
                if any(p.parts[0] == "chats" for p in paths | additions)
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
            {
                "chat": "Chat gelöscht",
                "media": "Medium gelöscht",
                "all": "Archive cleared",
            }[kind],
        )
    except (OSError, ValueError, subprocess.CalledProcessError):
        for rel in installed:
            (root / rel).unlink(missing_ok=True)
        for rel in moved:
            os.replace(backup / rel, root / rel)
        git(root, "reset", "-q", "HEAD", "--", "README.md", "manifest.json", "chats")
        raise
