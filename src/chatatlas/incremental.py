"""Private, replaceable import state, independent of the versioned catalog."""

import json
import os
from html import escape
from pathlib import Path
from urllib.parse import quote

from .language import count, tr


def state_path(root):
    return root / ".git" / "chatgpt-import.json"


def read_state(root):
    try:
        state = json.loads(state_path(root).read_bytes())
        return state if isinstance(state, dict) and state.get("schema") == 1 else {}
    except (OSError, ValueError):
        return {}


def signature(opener):
    path = getattr(opener, "__self__", None)
    if not isinstance(path, Path):
        return getattr(opener, "signature", None)
    s = path.stat()
    return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns]


class Changes:
    def __init__(self, root):
        self.root = root
        state = read_state(root)
        self.old = state.get("cache", {})
        self.baseline = state.get("snapshot")
        self.cache = {}
        self.chats = {}
        self.files = {}
        self.rendered = set()
        self.reused = 0

    def cached(self, path, opener):
        stamp = signature(opener)
        if stamp is None:
            return None
        self.cache[path] = {"stamp": stamp}
        row = self.old.get(path, {})
        return row if row.get("stamp") == stamp else None

    def finish(self, report):
        snapshot = {"chats": self.chats, "files": self.files}
        self.summary = {}
        for group, now in snapshot.items():
            prior = (self.baseline or {}).get(group, {})
            self.summary[group] = {
                "new": sorted(now.keys() - prior.keys()),
                "changed": sorted(
                    k for k in now.keys() & prior.keys() if now[k] != prior[k]
                ),
                "missing": sorted(prior.keys() - now.keys()),
                "same": sum(v == prior.get(k) for k, v in now.items()),
            }
        self.summary.update(reused=self.reused, rendered=len(self.rendered))
        self.state = {
            "schema": 1,
            "cache": self.cache,
            "snapshot": snapshot,
            "summary": self.summary,
        }
        for name, label in [("chats", "Chats"), ("files", tr("Dateien", "Files"))]:
            x = self.summary[name]
            print(
                f"{label} · {len(x['new'])} {tr('neu', 'new')} · {len(x['changed'])} {tr('geändert', 'changed')} · {x['same']} {tr('unverändert', 'unchanged')} · {len(x['missing'])} {tr('fehlen im Export', 'missing from export')}"
            )
        report(
            tr("Importbericht erstellen", "Preparing import report"),
            1,
            1,
            summary=self.summary,
        )

    def save(self):
        path = state_path(self.root)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, ensure_ascii=False))
        os.replace(tmp, path)


def report_page(root, m):
    summary = read_state(root).get("summary")
    if not summary:
        return tr(
            "<h1>Importbericht</h1><p>Ab dem nächsten Import verfügbar.</p>",
            "<h1>Import report</h1><p>Available after your next import.</p>",
        )
    html = [
        tr(
            "<h1>Letzter Import</h1><p>Fehlende Einträge bleiben im Archiv erhalten.</p>",
            "<h1>Latest import</h1><p>Items missing from this export remain in the archive.</p>",
        ),
        f"<p>{count(summary['rendered'], ('Chat', 'Chats'), 'chat')} {tr('aufbereitet', 'processed')} · {count(summary['reused'], ('Datei', 'Dateien'), 'file')} {tr('wiederverwendet', 'reused')}</p>",
    ]
    for group, label in [("chats", "Chats"), ("files", tr("Dateien", "Files"))]:
        x = summary[group]
        html.append(
            f"<h2>{label}</h2><p>{x['same']} {tr('unverändert', 'unchanged')}</p>"
        )
        for k, title in [
            ("new", tr("Neu", "New")),
            ("changed", tr("Geändert", "Changed")),
            ("missing", tr("Im Export nicht enthalten", "Absent from export")),
        ]:
            html.append(f"<details><summary>{title} ({len(x[k])})</summary>")
            for key in x[k]:
                if group == "chats":
                    item = m["chats"][key]
                    html.append(
                        f'<a class="row" href="?id={quote(key)}">{escape(item["title"])}</a>'
                    )
                else:
                    item = m["files"][key]
                    html.append(
                        f'<a class="row" href="{escape(item["object"])}" download="{escape(item["name"])}">{escape(item["name"])}</a>'
                    )
            html.append("</details>")
    return "".join(html)
