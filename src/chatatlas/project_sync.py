"""Read only project metadata from the local desktop app during imports."""

import json
import os
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from .language import tr


def database(path):
    return closing(
        sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.5)
    )


def desktop_projects(home):
    # The sidebar is account-scoped. Do not mix project lists across accounts.
    with database(home / ".codex-global-state.sqlite") as db:
        rows = db.execute(
            "SELECT value FROM settings WHERE key='chatgpt-sidebar-state-v2'"
        )
        for (value,) in rows:
            for sidebar in json.loads(value).values():
                projects = {
                    p["id"]: p["name"].strip()
                    for p in sidebar["projects"]
                    if isinstance(p.get("id"), str)
                    and p["id"]
                    and isinstance(p.get("name"), str)
                    and p["name"].strip()
                }
                pinned = [
                    (c["conversation"]["id"], c["conversation"].get("projectId"))
                    for c in sidebar.get("pinnedConversations", [])
                ]
                yield projects, pinned


def sync_projects(manifest, ids, explicit, home=None):
    """Match only known chat IDs. Missing or ambiguous rows never erase links."""
    if os.environ.get("CHATGPT_ARCHIVE_APP_SYNC") == "0":
        return tr(
            "Lokaler App-Abgleich deaktiviert.", "Local project matching is disabled."
        )
    if home is None:
        home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    fallback = tr(
        "App-Abgleich nicht verfügbar. Gespeicherte Zuordnungen bleiben erhalten.",
        "Local app unavailable. Saved project assignments were kept.",
    )
    try:
        if not (home / ".codex-global-state.sqlite").is_file():
            return fallback
        groups = list(desktop_projects(home))
        pairs = set()
        if (home / "sqlite/codex.db").is_file():
            with database(home / "sqlite/codex.db") as db:
                pairs = {
                    (cid, pid)
                    for cid, pid in db.execute(
                        """SELECT thread_id,project_id FROM local_thread_catalog
                       WHERE source_kind='chatgpt' AND missing_candidate=0
                       AND project_id IS NOT NULL"""
                    )
                    if cid in ids
                }
        matched = []
        for projects, pinned in groups:
            hits = defaultdict(set)
            for cid, pid in pairs.union(pinned):
                if cid in ids and pid in projects:
                    hits[cid].add(pid)
            if hits or projects.keys() & manifest["projects"].keys():
                matched.append((projects, hits))
        if len(matched) != 1:
            return tr(
                "Kein eindeutiges App-Konto. Bisherige Zuordnungen bleiben erhalten.",
                "No unique account match. Previous assignments were kept.",
            )
        names, hits = matched[0]
        links = {
            cid: next(iter(pids))
            for cid, pids in hits.items()
            if len(pids) == 1 and cid not in explicit
        }
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, AttributeError):
        return fallback
    changed = sum(manifest["membership"].get(cid) != pid for cid, pid in links.items())
    manifest["projects"].update(names)
    manifest["membership"].update(links)
    return (
        f"{tr('Lokale App', 'Local app')} · {len(names)} {tr('Projekte', 'Projects')} · {len(links)} {tr('eindeutige Chat-Zuordnungen', 'unique chat assignments')} · "
        f"{changed} {tr('neu oder geändert. Der App-Cache kann unvollständig sein.', 'new or changed. The app cache may be incomplete.')}"
    )
