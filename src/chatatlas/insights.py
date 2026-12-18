"""Read-only views over archived conversations and auxiliary export files."""

import json
import re
from collections import Counter
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from html import escape as h
from pathlib import Path
from urllib.parse import urlencode

from .archive import git


def link(**kwargs):
    return "?" + h(urlencode(kwargs))


def records(root, m, pattern):
    for path, item in sorted(m["files"].items()):
        if not re.fullmatch(pattern, Path(path).name, re.I):
            continue
        try:
            data = json.loads((root / item["object"]).read_bytes())
        except (ValueError, OSError, RecursionError):
            continue
        if isinstance(data, dict):
            data = data.get("conversations", data.get("tasks", [data]))
        if isinstance(data, list):
            for row in data:
                if isinstance(row, dict):
                    yield path, row


def text(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n\n".join(filter(None, map(text, value)))
    if isinstance(value, dict):
        body = text(
            value.get("content")
            or value.get("text")
            or value.get("body")
            or value.get("message")
            or value.get("parts")
        )
        if isinstance(value.get("diff"), str):
            patch = value["diff"]
            fence = "~" * max(
                3, max((len(s) + 1 for s in re.findall("~+", patch)), default=3)
            )
            body += f"\n\n{fence}diff\n{patch}\n{fence}"
        return body.strip()
    return ""


def tasks(root, m):
    result = {}
    for path, row in records(root, m, r"codex(?:[-_]\d+)?\.json"):
        key = str(row.get("id") or f"{path}-{len(result)}")
        turns = []
        for t in row.get("turns") or row.get("messages") or []:
            if not isinstance(t, dict) or t.get("role") not in ("assistant", "user"):
                continue
            body = text(
                t.get("input_items") if t["role"] == "user" else t.get("output_items")
            ) or text(t)
            state = " · ".join(
                str(t[k]).removeprefix("TaskTurnStatusEnum.")
                for k in ("branch_name", "turn_status", "pull_request_status")
                if t.get(k)
            )
            if body or state:
                turns.append((t["role"], body, [], {"status": state}))
        result[key] = (str(row.get("title") or "Ohne Titel"), turns, path, row)
    return result


def stamp(value):
    try:
        if isinstance(value, str) and "-" in value:
            dt = datetime.fromisoformat(value)
            return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
        if value is not None:
            return datetime.fromtimestamp(float(value), UTC)
    except (ValueError, TypeError, OverflowError, OSError):
        pass
    return None


def date(value):
    dt = stamp(value)
    return dt.strftime("%d.%m.%Y · %H:%M UTC") if dt else "Ohne Zeitangabe"


def model(meta):
    label = meta.get("model_slug")
    actual = meta.get("resolved_model_slug")
    return " → ".join(dict.fromkeys(str(x) for x in (label, actual) if x))


@lru_cache(maxsize=8192)
def metrics(path, mtime, size):
    data = json.loads(path.read_bytes())
    nodes = data["mapping"]
    node = data.get("current_node")
    if node not in nodes:
        leaves = set(nodes) - {v.get("parent") for v in nodes.values()}
        node = max(
            leaves,
            key=lambda k: ((nodes[k].get("message") or {}).get("create_time") or 0, k),
            default=None,
        )
    seen = set()
    counts = Counter()
    n = 0
    while node in nodes and node not in seen:
        seen.add(node)
        msg = nodes[node].get("message") or {}
        node = nodes[node].get("parent")
        meta = msg.get("metadata") or {}
        role = (msg.get("author") or {}).get("role")
        if role not in ("user", "assistant") or meta.get(
            "is_visually_hidden_from_conversation"
        ):
            continue
        n += 1
        if role == "assistant":
            counts[
                (
                    str(meta.get("model_slug") or "Ohne Angabe"),
                    str(meta.get("resolved_model_slug") or ""),
                )
            ] += 1
    return n, counts, str(data.get("default_model_slug") or "Ohne Angabe")


def bars(title, counts, sort="count"):
    rows = list(counts.items())
    if sort == "count":
        rows.sort(key=lambda pair: -pair[1])
    else:
        rows.sort(reverse=sort == "desc")
    total = sum(counts.values())
    top = max(counts.values(), default=1)
    out = f"<h2>{h(title)}</h2>"
    for label, value in rows:
        out += f'<div class="bar"><span>{h(label)}</span><meter min="0" max="{top}" value="{value}"></meter><b>{value:,}</b><small>{value / total:.1%}</small></div>'
    return out if rows else out + "<small>Keine Daten in dieser Auswahl.</small>"


def dashboard(root, m, args):
    year = args.get("year", "")
    years = set()
    days = Counter()
    projects = Counter()
    replies = Counter()
    defaults = Counter()
    chats = messages = sessions = 0

    def include(dt):
        if dt:
            years.add(str(dt.year))
        if year and (not dt or str(dt.year) != year):
            return False
        if dt:
            days[dt.date()] += 1
        return True

    for i in m["chats"].values():
        if not include(stamp(i["created"])):
            continue
        path = root / i["folder"] / "conversation.json"
        stat = path.stat()
        n, models, default = metrics(path, stat.st_mtime_ns, stat.st_size)
        chats += 1
        messages += n
        projects[i["project"]] += 1
        defaults[default] += 1
        replies.update(models)
    for _, turns, _, row in tasks(root, m).values():
        if include(stamp(row.get("created_at") or row.get("create_time"))):
            sessions += 1
            messages += len(turns)
    sort = args.get("sort", "count")
    out = '<h1>Übersicht</h1><form class="tools"><select name="year" aria-label="Jahr"><option value="">Alle Jahre</option>'
    for y in sorted(years, reverse=True):
        out += f"<option {'selected' if year == y else ''}>{y}</option>"
    out += '</select><select name="sort" aria-label="Sortierung">'
    for key, label in (
        ("count", "Häufigste zuerst"),
        ("asc", "Aufsteigend"),
        ("desc", "Absteigend"),
    ):
        out += f'<option value="{key}" {"selected" if sort == key else ""}>{label}</option>'
    out += '</select><select name="label" aria-label="Antwortmodell"><option value="">Alle Antwortmodelle</option>'
    for label in sorted({k for k, _ in replies}):
        out += f"<option {'selected' if args.get('label') == label else ''}>{h(label)}</option>"
    out += (
        '</select><label><input type="checkbox" name="auto" value="1" '
        + ("checked" if args.get("auto") else "")
        + '> Nur aufgelöste Modelle</label><button>Anwenden</button><input type="hidden" name="overview" value="1"></form>'
    )
    out += (
        '<div class="numbers">'
        + "".join(
            f"<div><small>{title}</small><strong>{value:,}</strong></div>"
            for title, value in (
                ("Chats", chats),
                ("Codex-Aufgaben", sessions),
                ("Nachrichten", messages),
            )
        )
        + "</div>"
    )
    out += "<small>Aktuelle Chatverläufe und Codex-Aufgaben. Jahresfilter nach Startdatum in UTC. Einträge ohne Datum zählen nur unter „Alle Jahre“.</small>"
    if days:
        last = max(days)
        first = last - timedelta(days=357 + last.weekday())
        out += (
            "<h2>Aktivität</h2><p>Gestartete Chats und Aufgaben · "
            + first.strftime("%d.%m.%Y")
            + " – "
            + last.strftime("%d.%m.%Y")
            + '</p><div class="heat">'
        )
        peak = max(days.values())
        for n in range((last - first).days + 1):
            d = first + timedelta(days=n)
            out += f'<i title="{d:%d.%m.%Y} · {days[d]}" style="opacity:{0.09 if not days[d] else 0.3 + 0.7 * days[d] / peak:.2f}"></i>'
        out += "</div>"
    months = Counter()
    for d, count in days.items():
        months[d.strftime("%Y-%m")] += count
    out += (
        bars("Verläufe pro Monat", months, sort)
        + bars("Chats pro Projekt", projects, sort)
        + bars("Standardmodell pro Chat", defaults, sort)
    )
    split = Counter()
    for (label, resolved), n in replies.items():
        if args.get("label") and args["label"] != label:
            continue
        if not args.get("auto") or resolved:
            split[label + (" → " + resolved if resolved else "")] += n
    out += bars("ChatGPT-Antworten nach Modell", split, sort)
    return (
        out + '<p><a class="pill" href="?history=1">Speicherverlauf ansehen →</a></p>'
    )


PREFS = {
    "default_model_config": "Standardmodell",
    "last_used_model_config": "Zuletzt verwendet je Plattform",
    "last_used_model_slug": "Letztes Modell",
    "tpp_default_model_config": "TPP-Standardmodell",
    "tpp_last_used_model_config": "Letztes TPP-Modell",
    "model_picker_reasoning_effort_visibility": "Sichtbare Denkstufen",
    "model_sticky_for_new_chats": "Modell für neue Chats merken",
    "model_picker_prefers_auto_for_instant_preset": "Auto bei Instant bevorzugen",
    "model_picker_persists_ultra_effort": "Ultra merken",
    "show_legacy_models": "Ältere Modelle anzeigen",
}


def settings(root, m):
    out = "<h1>Einstellungen</h1><p>Modellpräferenzen aus dem Export · schreibgeschützt</p>"
    rows = ""
    for path, row in records(root, m, r"user_settings(?:[-_]\d+)?\.json"):
        data = row.get("settings", row)
        if not isinstance(data, dict):
            continue
        fields = "".join(
            f"<dt>{label}</dt><dd><pre>{h(json.dumps(data[k], ensure_ascii=False, indent=2))}</pre></dd>"
            for k, label in PREFS.items()
            if k in data
        )
        if fields:
            rows += f"<h2>{h(path)}</h2><dl>{fields}</dl>"
    return out + (rows or "<p>Keine Modellpräferenzen im Export.</p>")


def history(root):
    out = "<h1>Backup-Verlauf</h1><p>Versionierte Änderungen am Archiv · Größe der deduplizierten Dateiobjekte je Stand, ohne Git-Historie.</p>"
    log = git(root, "log", "--first-parent", "--format=%H %cs %s")
    rows = []
    for line in log.splitlines():
        sha, day, subject = line.split(" ", 2)
        sizes = git(root, "ls-tree", "-rl", sha, "--", "objects")
        total = sum(int(s.split("\t")[0].split()[-1]) for s in sizes.splitlines())
        rows.append((day, sha, subject, total))
    peak = max((r[-1] for r in rows), default=0) or 1
    for day, sha, subject, total in rows:
        out += f'<div class="history"><small>{day} · {sha[:8]}</small><br>{h(subject)}<div><meter value="{total}" max="{peak}"></meter> {total / 1e6:.2f} MB</div></div>'
    return out
