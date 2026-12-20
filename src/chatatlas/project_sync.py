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
        return tr("local_project_matching_is_disabled")
    if home is None:
        home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    fallback = tr("local_app_unavailable_saved_project_assignments_were_k")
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
            return tr("no_unique_account_match_previous_assignments_were_kept")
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
        f"{tr('local_app')} · {len(names)} {tr('projects')} · {len(links)} {tr('unique_chat_assignments')} · "
        f"{changed} {tr('new_or_changed_the_app_cache_may_be_incomplete')}"
    )


def name_map(manifest, *, desktop=False):
    """Export names only. Never include chat IDs, titles or unmatched accounts."""
    names = dict(manifest["projects"])
    for chat in manifest["chats"].values():
        if chat["project_id"]:
            names.setdefault(chat["project_id"], chat["project"])
    if desktop:
        snapshot = {"projects": names, "membership": {}}
        sync_projects(snapshot, manifest["chats"].keys(), set())
    names.update(manifest.get("project_name_overrides", {}))
    return {
        "format": "chatatlas-project-names-v1",
        "names": {pid: name for pid, name in names.items() if name and name != pid},
    }


def rename_plan(manifest, names):
    if not isinstance(names, dict) or not names:
        raise ValueError(tr("invalid_request"))
    groups = {pid: [] for pid in manifest["projects"]}
    for cid, chat in manifest["chats"].items():
        if chat["project_id"]:
            groups.setdefault(chat["project_id"], []).append(cid)
    aliases = {
        chat["project"]
        for chat in manifest["chats"].values()
        if not chat["project_id"] and chat["project"] != "Ohne Projekt"
    } - groups.keys()
    plan = {}
    for pid, name in names.items():
        if (
            (pid not in groups and pid not in aliases)
            or not isinstance(name, str)
            or not 1 <= len(name.strip()) <= 200
            or not name.strip().isprintable()
            or (pid in groups and name.strip() == pid)
        ):
            raise ValueError(tr("invalid_request"))
        if pid in aliases:
            plan[pid] = {"name": name.strip(), "alias": True}
        else:
            plan[pid] = {"name": name.strip(), "ids": groups[pid]}
    return plan
