"""Browse manifest entries without resolving user-supplied paths on disk."""

import csv
import io
import json
import re
from functools import lru_cache
from html import escape as h
from pathlib import Path

from .insights import link
from .media import IMAGES, MIMES

GUIDE = {
    "id": "Eindeutige Kennung dieses Eintrags.",
    "title": "Angezeigter Titel.",
    "conversation_id": "Zugehöriger Chat.",
    "create_time": "Zeitpunkt der Erstellung.",
    "update_time": "Zeitpunkt der letzten Änderung.",
    "current_node": "Letzte Nachricht des ausgewählten Verlaufs.",
    "mapping": "Nachrichtenbaum mit einer Kennung pro Knoten.",
    "parent": "Kennung des übergeordneten Knotens.",
    "children": "Direkte Folgeeinträge im Verlauf.",
    "message": "Inhalt und Metadaten der Nachricht.",
    "author": "Urheber der Nachricht.",
    "role": "Rolle im Gespräch, etwa user oder assistant.",
    "content": "Inhalt des Eintrags.",
    "parts": "Geordnete Text- und Medienbestandteile.",
    "asset_pointer": "Verweis auf eine exportierte Datei.",
    "metadata": "Zusätzliche Angaben zum Eintrag.",
    "model_slug": "Aufgezeichnete Modellbezeichnung.",
    "default_model_slug": "Standardmodell dieses Chats.",
    "resolved_model_slug": "Tatsächlich verwendetes Modell laut Export.",
    "content_references": "Quellen und Verweise im Antworttext.",
    "attachments": "Angehängte Dateien.",
    "file_id": "Kennung einer Datei.",
    "file_name": "Ursprünglicher Dateiname.",
    "settings": "Gespeicherte Kontoeinstellungen.",
    "turns": "Beiträge der Codex-Aufgabe in zeitlicher Reihenfolge.",
    "input_items": "Eingaben und Kontext eines Auftrags.",
    "output_items": "Ergebnisse eines Auftrags.",
    "turn_status": "Bearbeitungsstand der Aufgabe.",
    "branch_name": "Zugehöriger Git-Branch.",
    "is_archived": "Archivierungsstatus des Chats.",
    "archived": "Archivierungsstatus.",
    "is_visually_hidden_from_conversation": "In der normalen Chatansicht ausgeblendeter Eintrag.",
    "text": "Textinhalt.",
    "type": "Art des Datensatzes.",
    "url": "Adresse eines verknüpften Inhalts.",
    "name": "Bezeichnung des Eintrags.",
    "diff": "Codeänderungen als Patch.",
    "content_type": "Format des Inhalts.",
}


@lru_cache(maxsize=3)
def schema(path):
    """Read static field descriptions only. Export scripts are never executed."""
    if path.stat().st_size > 64 * 1024 * 1024:
        return {}
    source = path.read_text(encoding="utf-8", errors="replace")
    docs = {}
    for match in re.finditer(r'filename:"([\w./-]+\.json)",description:', source):
        start = source.find("fields:JSON.parse('", match.end(), match.end() + 4096)
        if start < 0:
            continue
        start += len("fields:JSON.parse('")
        end = source.find("]')", start, start + 3000000)
        if end < 0:
            continue
        try:
            rows = json.loads(
                source[start : end + 1].replace("\\'", "'").replace("\\\\", "\\")
            )
        except (ValueError, RecursionError):
            continue
        if isinstance(rows, list):
            docs[match[1]] = {
                r["field_name"]: r["field_description"]
                for r in rows
                if isinstance(r, dict)
                and isinstance(r.get("field_name"), str)
                and isinstance(r.get("field_description"), str)
            }
    return docs


def definitions(root, m, name):
    base = re.sub(r"[-_]\d+\.json$", ".json", Path(name).name)
    if base == "conversation.json":
        base = "conversations.json"
    for path, item in m["files"].items():
        if Path(path).name == "index.html":
            return schema(root / item["object"]).get(base, {})
    return {}


def describe(fields, path, key):
    if key in GUIDE:
        return GUIDE[key]
    prefix = ""
    for part in path:
        if isinstance(part, int):
            if prefix:
                prefix += "[]"
        else:
            prefix += ("." if prefix else "") + ("*" if prefix == "mapping" else part)
    label = prefix + "." + key if prefix else key
    return fields.get(label, "Keine dokumentierte Bedeutung verfügbar.")


def files(m):
    rows = dict((name, (v["object"], v["name"])) for name, v in m["files"].items())
    for i in m["chats"].values():
        rows["chats/" + Path(i["folder"]).name + "/conversation.json"] = (
            i["folder"] + "/conversation.json",
            i["title"],
        )
    return rows


def compact(value):
    if isinstance(value, dict):
        return f"{len(value)} Felder"
    if isinstance(value, list):
        return f"{len(value)} Einträge"
    return h(json.dumps(value, ensure_ascii=False))


def explorer(root, m, args):
    entries = files(m)
    name = args.get("entry", "")
    if name not in entries:
        out = [
            '<h1>Exportdateien</h1><p>Gesicherte Dateien und einzeln abgelegte Chat-JSONs. Rohdaten können persönliche Angaben enthalten.</p><input class="local-query" type="search" placeholder="Name oder Pfad filtern" aria-label="Exportdateien filtern">'
        ]
        for path, (_, label) in sorted(entries.items()):
            out.append(
                f'<a class="record" href="{link(explorer=1, entry=path)}"><strong>{h(str(label))}</strong><small>{h(path)}</small></a>'
            )
        return "".join(out)
    obj, label = entries[name]
    file = root / obj
    out = f'<a class="pill" href="?explorer=1">← Exportdateien</a><h1>{h(str(label))}</h1><p>{h(name)} · {file.stat().st_size:,} Bytes</p>'
    ext = file.suffix.lower()
    if obj.startswith("objects/"):
        out += f'<a class="pill" href="{h(obj)}" download="{h(str(label))}">Original speichern</a>'
        if ext in IMAGES:
            return (
                out
                + f'<div class="message"><img src="{h(obj)}" alt="{h(str(label))}"></div>'
            )
        if ext in MIMES:
            tag = "iframe" if ext == ".pdf" else MIMES[ext].split("/")[0]
            return out + f'<{tag} class="embedded" controls src="{h(obj)}"></{tag}>'
    ext = Path(name).suffix.lower()
    if ext not in (
        ".json",
        ".jsonl",
        ".csv",
        ".txt",
        ".md",
        ".xml",
        ".html",
        ".yaml",
        ".log",
        ".js",
        ".css",
    ):
        return out + "<p>Für dieses Format ist keine Vorschau verfügbar.</p>"
    view = args.get(
        "view",
        "tree" if ext in (".json", ".jsonl") else "table" if ext == ".csv" else "raw",
    )
    base = {"explorer": 1, "entry": name}
    if args.get("path"):
        base["path"] = args["path"]
    modes = {"raw": "Rohansicht"}
    if ext in (".json", ".jsonl", ".csv"):
        modes = {"tree": "Baum", "table": "Tabelle", **modes}
    out += (
        '<nav class="tools">'
        + "".join(
            f'<a class="pill {"chosen" if k == view else ""}" href="{link(**base, view=k)}">{label}</a>'
            for k, label in modes.items()
        )
        + "</nav>"
    )
    page = max(0, int(args.get("p", 0)))
    if view == "raw" or view not in modes:
        limit = 50000
        with file.open(encoding="utf-8", errors="replace") as stream:
            for _ in range(page):
                if not stream.read(limit):
                    break
            block = stream.read(limit + 1)
        return (
            out
            + pager(base, "raw", page, len(block) > limit)
            + f"<pre>{h(block[:limit])}</pre>"
        )
    try:
        raw = file.read_text(encoding="utf-8-sig")
        if ext == ".csv":
            data = list(csv.DictReader(io.StringIO(raw), restkey="Weitere Spalten"))
        elif ext == ".jsonl":
            data = [json.loads(line) for line in raw.splitlines() if line.strip()]
        else:
            data = json.loads(raw)
    except (ValueError, csv.Error, RecursionError):
        return out + "<p>Datei nicht lesbar. Bitte Rohansicht öffnen.</p>"
    path = json.loads(args.get("path", "[]"))
    if not isinstance(path, list) or len(path) > 512:
        raise ValueError()

    def target(parts, mode=view):
        return link(**dict(base, view=mode, path=json.dumps(parts)))

    out += f'<div class="crumb"><a href="{target([])}">Wurzel</a>'
    for n, key in enumerate(path):
        if (
            isinstance(data, dict)
            and isinstance(key, str)
            and key in data
            or isinstance(data, list)
            and isinstance(key, int)
            and 0 <= key < len(data)
        ):
            data = data[key]
        else:
            raise ValueError()
        out += f' / <a href="{target(path[: n + 1])}">{h(str(key))}</a>'
    out += "</div>"
    if not isinstance(data, (dict, list)):
        return out + "<pre>" + compact(data) + "</pre>"
    keys = list(data) if isinstance(data, dict) else range(len(data))
    part = keys[page * 60 : (page + 1) * 60]
    nav = pager(
        dict(base, path=json.dumps(path)), view, page, len(keys) > (page + 1) * 60
    )
    out += f"<small>{compact(data)}</small>" + nav

    def cell(value, parts):
        if (
            isinstance(value, (list, dict))
            or isinstance(value, str)
            and len(value) > 300
        ):
            return f'<a class="pill" href="{target(parts, "tree")}">{compact(value) if not isinstance(value, str) else "Volltext"} ›</a>'
        return compact(value)

    columns = list(
        dict.fromkeys(
            k for idx in part if isinstance(data[idx], dict) for k in data[idx]
        )
    )
    path_for_fields = path
    if view == "tree":
        if isinstance(data, dict):
            columns = list(part)
        elif part:
            path_for_fields = path + [0]
        out += '<div class="tree">'
        for key in part:
            value = data[key]
            if isinstance(value, (list, dict)):
                out += f'<details><summary>{h(str(key))} <small>{compact(value)}</small></summary><a class="pill" href="{target(path + [key])}">Zweig öffnen →</a>'
                for child in (
                    list(value)[:12]
                    if isinstance(value, dict)
                    else range(min(len(value), 12))
                ):
                    out += f"<div><b>{h(str(child))}</b> {cell(value[child], path + [key, child])}</div>"
                out += "</details>"
            else:
                out += f"<div><b>{h(str(key))}</b> {cell(value, path + [key])}</div>"
        out += "</div>"
    elif (
        view == "table"
        and columns
        and len(columns) <= 60
        and all(isinstance(data[i], dict) for i in part)
    ):
        head = "".join(f"<th>{h(k)}</th>" for k in columns)
        out += f'<div class="message"><table><thead><tr><th>Schlüssel</th>{head}</tr></thead><tbody>'
        for i in part:
            cells = "".join(
                "<td>"
                + (cell(data[i][k], path + [i, k]) if k in data[i] else "")
                + "</td>"
                for k in columns
            )
            out += f'<tr><td><a href="{target(path + [i], "tree")}">{h(str(i))}</a></td>{cells}</tr>'
        out += "</tbody></table></div>"
    else:
        columns = [k for k in part if isinstance(k, str)]
        out += '<div class="message"><table><thead><tr><th>Feld</th><th>Wert</th></tr></thead><tbody>'
        for i in part:
            out += f"<tr><td>{h(str(i))}</td><td>{cell(data[i], path + [i])}</td></tr>"
        out += "</tbody></table></div>"
    if columns and len(columns) <= 100:
        fields = definitions(root, m, name)
        if (
            view == "table"
            and part
            and isinstance(data[part[0]], dict)
            and columns == list(data[part[0]])
        ):
            path_for_fields = path + [part[0]]
        out += '<details class="info"><summary>Was bedeuten die Felder?</summary><dl>'
        for key in columns:
            out += (
                f"<dt>{h(key)}</dt><dd>{h(describe(fields, path_for_fields, key))}</dd>"
            )
        out += "</dl></details>"
    return out + nav


def pager(base, view, page, more):
    prev = (
        f'<a href="{link(**base, view=view, p=page - 1)}">← Zurück</a>' if page else ""
    )
    following = (
        f'<a href="{link(**base, view=view, p=page + 1)}">Weiter →</a>' if more else ""
    )
    return (
        f'<nav class="tools">{prev} Seite {page + 1} {following}</nav>'
        if prev or following
        else ""
    )
