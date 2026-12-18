import json
from datetime import datetime
from html import escape as h
from pathlib import Path
from urllib.parse import urlencode

from . import explorer, formatting, insights, language, layout, media
from .archive import file_lookup, git, image_pointer, render, search
from .incremental import report_page
from .language import tr

ICONS = {
    "atlas": "M12 2a10 10 0 1 1-7.9 16.1L2 22l1.8-4.3A10 10 0 0 1 12 2zM16.5 7.5l-3 6-6 3 3-6z",
    "stats": "M4 20V10m8 10V4m8 16v-6",
    "code": "M7 6l-6 6 6 6m10-12 6 6-6 6M14 3l-4 18",
    "clock": "M12 3a9 9 0 1 1-9 9 9 9 0 0 1 9-9m0 4v5l4 2",
    "settings": "M3 7h5m4 0h9M3 17h10m4 0h4M8 5h4v4H8zM13 15h4v4h-4z",
    "panel": "M4 3h16q2 0 2 2v14q0 2-2 2H4q-2 0-2-2V5q0-2 2-2M9 3v18",
    "folder": "M2 7V5q0-2 2-2h6l3 3h7q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V7zm0 2h20",
    "search": "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6",
    "archive": "M3 4h18v5H3zM5 9v11h14V9M10 13h4",
    "upload": "M12 16V3m-5 5 5-5 5 5M3 15v4q0 2 2 2h14q2 0 2-2v-4",
    "library": "M4 4v16M9 4v16m5-15 6 14",
    "chat": "M4 17a9 9 0 1 1 4 3l-5 1z",
    "copy": "M10 8h9q2 0 2 2v9q0 2-2 2h-9q-2 0-2-2v-9q0-2 2-2M15 5q0-2-2-2H5q-2 0-2 2v8q0 2 2 2",
    "down": "M12 4v16m-7-7 7 7 7-7",
    "more": "M4 12h.2M12 12h.2M20 12h.2",
    "close": "M6 6l12 12M6 18 18 6",
}


def icon(k):
    return f'<svg aria-hidden="true" viewBox="0 0 24 24"><path d="{ICONS[k]}"/></svg>'


def url(**args):
    return "?" + h(urlencode({k: v for k, v in args.items() if v != ""}))


def button(k, label, action):
    return f'<button type="button" class="icon {action}" aria-label="{label}" title="{label}">{icon(k)}</button>'


def date(i):
    return (
        datetime.fromtimestamp(i["updated"]).strftime(tr("%d.%m.%Y", "%Y-%m-%d"))
        if i["updated"]
        else ""
    )


def markdown(md, body, metadata=None):
    env = {"references": formatting.references(metadata or {})}
    tokens = md.parse(body)
    for token in tokens:
        for pos, t in enumerate(token.children or []):
            if t.type in ("link_open", "image"):
                attr = "src" if t.type == "image" else "href"
                target = t.attrGet(attr) or ""
                if target.startswith(("../../objects/", "../../../objects/")):
                    if t.type == "image":
                        t.attrSet("loading", "lazy")
                        t.attrSet("decoding", "async")
                    t.attrSet(attr, "objects/" + target.split("objects/", 1)[1])
                    if t.type == "link_open" and pos + 1 < len(token.children):
                        t.attrSet("class", "attachment")
                        t.attrSet("download", token.children[pos + 1].content)
                elif t.type == "link_open":
                    t.attrSet("target", "_blank")
                    if (
                        target.startswith(("http://", "https://"))
                        and pos + 1 < len(token.children)
                        and "." in token.children[pos + 1].content
                        and token.children[pos + 1].content in target
                    ):
                        t.attrSet("class", "source")
                    t.attrSet("rel", "noopener noreferrer")
    return md.renderer.render(tokens, md.options, env) + formatting.source_list(env)


def conversation(root, i, args, m):
    cid = i["id"]
    folder = i["folder"]
    revisions = git(
        root, "log", "--format=%H %cs", "--", folder + "/conversation.json"
    ).splitlines()
    history = {r.split()[0]: r.split()[1] for r in revisions}
    version = args.get("version")
    branch = int(args.get("branch", 0))
    if branch < 0 or branch > len(i["branches"]):
        raise ValueError()
    controls = ""
    if i["branches"] or len(history) > 1:
        controls = tr(
            '<details class="versions"><summary>Verlauf ▾</summary><div>',
            '<details class="versions"><summary>History ▾</summary><div>',
        )
        for n in range(len(i["branches"]) + 1):
            label = (
                f"Alternative {n}"
                if n
                else tr("Aktueller Verlauf", "Current conversation")
            )
            controls += f'<a href="{url(id=cid, branch=n, find=args.get("find", ""))}">{label}</a>'
        for sha, day in list(history.items())[1:]:
            controls += f'<a href="{url(id=cid, version=sha)}">{day} · {sha[:7]}</a>'
        controls += "</div></details>"
    if version in history:
        c = json.loads(git(root, "show", version + ":" + folder + "/conversation.json"))
        i = json.loads(git(root, "show", version + ":" + folder + "/metadata.json"))
        branch = 0
        controls += f"<small>{tr('Stand', 'Revision')} {history[version]}</small>"
    else:
        c = json.loads((root / folder / "conversation.json").read_text())
    rel = (["conversation.md"] + i["branches"])[branch]
    deleted = m.get("deleted", {})
    attachments = {
        k: v
        for k, v in i["attachments"].items()
        if Path(v["object"]).stem not in deleted.get("objects", [])
    }
    unresolved = set(i.get("missing", []))
    for node in c["mapping"].values():
        content = (node.get("message") or {}).get("content") or {}
        for part in content.get("parts") or []:
            fid = image_pointer(part)
            if fid and fid not in attachments:
                unresolved.add(fid)
    if unresolved and version not in history:
        lookup = file_lookup(m["files"])
        for fid in unresolved:
            item = lookup.get(fid)
            if item and Path(item["object"]).stem not in deleted.get("objects", []):
                attachments.setdefault(fid, item)
    if any(v["name"].lower().endswith(".dat") for v in attachments.values()):
        aliases = media.metadata(root, m, "conversation_asset_file_names.json")
        if isinstance(aliases, dict):
            attachments = {
                k: {**item, "name": str(aliases.get(item["name"]) or item["name"])}
                for k, item in attachments.items()
            }
    turns = render(
        c,
        i.copy(),
        Path(folder),
        attachments,
        selected=rel,
        blocked=deleted.get("file_ids", []),
    )
    query = args.get("find", "").strip().casefold()
    if (
        query
        and "branch" not in args
        and version not in history
        and not matches(turns, query)
    ):
        for number, alternative in enumerate(i["branches"], 1):
            candidate = render(
                c,
                i.copy(),
                Path(folder),
                attachments,
                selected=alternative,
                blocked=deleted.get("file_ids", []),
            )
            if matches(candidate, query):
                branch = number
                args = dict(args, branch=str(branch))
                turns = candidate
                break
    added = 0
    unplaced = []
    if version not in history:
        added = media.add_generated_images(
            root,
            m,
            cid,
            turns,
            attachments,
            branched=bool(i["branches"]),
            unplaced=unplaced,
        )
    info = {
        tr("Chat-ID", "Chat ID"): cid,
        tr("Verlauf", "History"): f"Alternative {branch}"
        if branch
        else tr("Hauptverlauf", "Main conversation"),
        tr("Erstellt", "Created"): insights.date(i["created"]),
        tr("Aktualisiert", "Updated"): insights.date(i["updated"]),
        tr("Projekt", "Project"): insights.project_name(i),
        tr("Standardmodell", "Default model"): c.get("default_model_slug")
        or tr("Ohne Angabe", "Not recorded"),
        tr("Alternativen", "Alternatives"): len(i["branches"]),
        tr("Anhänge", "Attachments"): len(attachments)
        + added
        + len(set(unplaced) - {v["object"] for v in attachments.values()}),
        tr("Archiviert", "Archived"): tr("Ja", "Yes")
        if i["archived"]
        else tr("Nein", "No"),
    }
    meta = details(info, turns)
    if branch:
        meta = f'<div class="stamp">Alternative {branch}</div>' + meta
    if unplaced:
        pictures = "".join(
            f'<img loading="lazy" decoding="async" src="{h(obj)}" alt="{tr("Generiertes Bild", "Generated image")} {n}">'
            for n, obj in enumerate(unplaced, 1)
        )
        meta += f'<div class="info"><strong>{tr("Generierte Bilder dieses Chats", "Images generated in this chat")} ({len(unplaced)})</strong><p>{tr("Der Export ordnet diese Bilder keiner bestimmten Antwortvariante zu.", "The export does not link these images to a specific reply branch.")}</p><div class="message chat-images">{pictures}</div></div>'
    return controls, meta + thread(turns, args)


def details(info, turns):
    from collections import Counter

    labels = Counter(
        insights.model(meta) or tr("Ohne Angabe", "Not recorded")
        for role, _, _, meta in turns
        if role == "assistant"
    )
    info[tr("Nachrichten", "Messages")] = len(turns)
    if labels:
        info[tr("Antworten nach Modell", "Replies by model")] = " · ".join(
            f"{key} ({n})" for key, n in labels.items()
        )
    pairs = "".join(f"<dt>{h(k)}</dt><dd>{h(str(v))}</dd>" for k, v in info.items())
    return f'<details class="info"><summary>Details · {language.count(len(turns), ("Nachricht", "Nachrichten"), "message")}</summary><dl>{pairs}</dl></details>'


def matches(turns, query):
    if not query:
        return []
    needle = query.casefold()
    return [
        n
        for n, (_, body, links, _) in enumerate(turns)
        if needle in (body + " " + " ".join(links)).casefold()
    ]


def thread(turns, args, *, codex=False):
    md = formatting.renderer()
    query = args.get("find", "").strip()
    size = 60
    hits = matches(turns, query)
    hit = int(args.get("hit", 0)) % len(hits) if hits else 0
    pages = max(1, (len(turns) + size - 1) // size)
    page = min(pages - 1, max(0, int(args.get("p", hits[hit] // size if hits else 0))))
    params = {
        k: args[k] for k in ("id", "version", "branch", "task", "codex") if k in args
    }
    fields = "".join(
        f'<input type="hidden" name="{k}" value="{h(v)}">' for k, v in params.items()
    )
    tools = f'<form class="thread-search">{fields}<input name="find" type="search" aria-label="{tr("Im Verlauf suchen", "Search this conversation")}" placeholder="{tr("Im Verlauf suchen", "Search this conversation")}" value="{h(query)}"><button aria-label="{tr("Suchen", "Search")}">{icon("search")}</button>'
    if hits:
        tools += f"<small>{hit + 1} / {len(hits)}</small>"
        for delta, arrow, label in (
            (-1, "↑", tr("Vorheriger Treffer", "Previous match")),
            (1, "↓", tr("Nächster Treffer", "Next match")),
        ):
            tools += f'<a aria-label="{label}" href="{url(**params, find=query, hit=(hit + delta) % len(hits))}#match">{arrow}</a>'
    elif query:
        tools += tr("<small>Keine Treffer</small>", "<small>No matches</small>")
    nav = ""
    if pages > 1:
        nav = '<nav class="tools">'
        for label, n in (
            (tr("← Zurück", "← Previous"), page - 1),
            (f"{tr('Seite', 'Page')} {page + 1} {tr('von', 'of')} {pages}", page),
            (tr("Weiter →", "Next →"), page + 1),
        ):
            if n == page:
                nav += f"<span>{label}</span>"
            elif 0 <= n < pages:
                nav += f'<a href="{url(**params, find=query, p=n)}">{label}</a>'
        nav += "</nav>"
    html = [tools + "</form>", nav]
    if not turns:
        html.append(
            tr(
                "<p>Keine lesbaren Nachrichten in diesem Verlauf.</p>",
                "<p>No readable messages in this conversation.</p>",
            )
        )
    for n, (role, body, links, metadata) in enumerate(
        turns[page * size : (page + 1) * size], page * size
    ):
        if role == "user":
            content = (
                '<div class="prompt">'
                + h(body)
                + "</div>"
                + markdown(md, "\n\n".join(links))
            )
            label = tr("Du", "You")
        else:
            pictures = []
            if role == "tool":
                pictures = [link for link in links if link.startswith("![")]
                links = [link for link in links if not link.startswith("![")]
            content = markdown(md, "\n\n".join([body, *links]), metadata)
            label = "Codex" if codex else "ChatGPT"
            model = insights.model(metadata)
            if role == "assistant" and isinstance(model, str) and model:
                content += f'<small class="model" title="{tr("Modell laut Export", "Model recorded in the export")}">{h(model)}</small>'
            if role == "tool" and content:
                content = (
                    tr(
                        "<details><summary>Werkzeugausgabe</summary>",
                        "<details><summary>Tool output</summary>",
                    )
                    + content
                    + "</details>"
                )
            if pictures:
                content += markdown(md, "\n\n".join(pictures))
        if codex and metadata.get("status"):
            content += f'<small class="model">{h(metadata["status"])}</small>'
        anchor = 'id="match"' if hits and n == hits[hit] else ""
        html.append(
            f'<article {anchor} class="{"user" if role == "user" else "reply"}" aria-label="{label}"><div class="message">{content}</div>{button("copy", tr("Nachricht kopieren", "Copy message"), "copy")}</article>'
        )
    return (
        "".join(html) + nav + button("down", tr("Zum Ende", "Jump to bottom"), "bottom")
    )


def codex_page(root, m, args):
    tasks = insights.tasks(root, m)
    key = args.get("task")
    if key in tasks:
        title, turns, path, row = tasks[key]
        info = {
            tr("Aufgaben-ID", "Task ID"): key,
            tr("Quelldatei", "Source file"): path,
            tr("Archiviert", "Archived"): tr("Ja", "Yes")
            if row.get("archived")
            else tr("Nein", "No"),
            tr("Erstellt", "Created"): insights.date(
                row.get("created_at") or row.get("create_time")
            ),
        }
        return (
            f'<a class="pill" href="?codex=1">← {tr("Alle Aufgaben", "All tasks")}</a><h1>{h(title)}</h1>'
            + details(info, turns)
            + thread(turns, args, codex=True)
        )
    query = args.get("term", "").strip()
    out = f'<h1>Codex</h1><form class="tools"><input type="hidden" name="codex" value="1"><input name="term" placeholder="{tr("Aufgaben und Nachrichten durchsuchen", "Search tasks and messages")}" aria-label="{tr("Codex durchsuchen", "Search Codex")}" value="{h(query)}"><button>{tr("Suchen", "Search")}</button></form>'
    rows = []
    for key, (title, turns, _, row) in tasks.items():
        found = any(query.casefold() in t[1].casefold() for t in turns)
        if query and query.casefold() not in title.casefold() and not found:
            continue
        rows.append(
            f'<a class="record" href="{url(codex=1, task=key, find=query if found else "")}"><strong>{h(title)}</strong><small>{language.count(len(turns), ("Nachricht", "Nachrichten"), "message")} · {insights.date(row.get("created_at") or row.get("create_time"))}{tr(" · Archiviert", " · Archived") if row.get("archived") else ""}</small></a>'
        )
    return (
        out
        + f"<p>{language.count(len(rows), ('Aufgabe', 'Aufgaben'), 'task')}</p>"
        + "".join(rows)
        + (
            ""
            if tasks
            else tr(
                "<p>Dieser Export enthält keine lesbaren Codex-Aufgaben.</p>",
                "<p>No readable Codex tasks in this export.</p>",
            )
        )
    )


def project_key(i):
    return i["project_id"] or (i["project"] if i["project"] != "Ohne Projekt" else "")


def page(root, m, args, *, demo=False):
    q = args.get("q", "").strip()
    cid = args.get("id", "")
    archive = args.get("archive")
    selected = args.get("project", "")
    chats = m["chats"]
    current = chats.get(cid)
    ordered = sorted(chats.values(), key=lambda i: -float(i["updated"] or 0))
    projects = {key: [] for key in m["projects"]}
    names = m["projects"].copy()
    for i in ordered:
        pid = project_key(i)
        if pid:
            projects.setdefault(pid, []).append(i)
            names.setdefault(pid, i["project"])
    keys = sorted(
        projects,
        key=lambda k: -float(projects[k][0]["updated"] or 0) if projects[k] else 0,
    )
    active = project_key(current) if current else selected

    def project_row(pid):
        name = h(names[pid])
        return f'<a class="row {"active" if active == pid else ""}" href="{url(project=pid)}">{icon("folder")}<span title="{name}">{name}</span><small>{len(projects[pid])}</small></a>'

    def row(i, full=False):
        title = h(i["title"])
        sub = h(i["project"]) if full and project_key(i) else ""
        return (
            f'<a href="{url(id=i["id"], find=q if full else "")}" class="row {"active" if i["id"] == cid else ""}">{icon("chat") if full else ""}<span title="{title}">{title}</span>'
            + (f"<small>{sub} &nbsp; {date(i)}</small>" if full else "")
            + "</a>"
        )

    import_link = (
        tr(
            '<div class="row">Demo · Nur lesen</div>',
            '<div class="row">Read-only demo</div>',
        )
        if demo
        else f'<a class="row" href="?import=1">{icon("upload")}{tr("Backup importieren", "Import backup")}</a>'
    )
    views = {
        "overview": ("stats", tr("Übersicht", "Overview"), insights.dashboard),
        "codex": ("code", "Codex", codex_page),
        "explorer": ("folder", tr("Exportdateien", "Export files"), explorer.explorer),
        "history": (
            "clock",
            tr("Backup-Verlauf", "Backup history"),
            lambda root, m, args: insights.history(root),
        ),
        "settings": (
            "settings",
            tr("Einstellungen", "Settings"),
            lambda root, m, args: insights.settings(root, m),
        ),
    }
    view = next((key for key in views if args.get(key)), None)

    def nav(key):
        glyph, title, _ = views[key]
        return f'<a class="row {"active" if key == view else ""}" href="?{key}=1">{icon(glyph)}{title}</a>'

    side = f"""<aside><header><a class="brand" href="./">{icon("atlas")} ChatAtlas</a>{button("panel", tr("Seitenleiste schließen", "Close sidebar"), "toggle")}</header>
    <div class="scroll">{import_link}
    <button class="row find">{icon("search")}{tr("Chats suchen", "Search chats")}<kbd>⌘ K</kbd></button>
    {nav("overview")}<a class="row" href="./">{icon("chat")}Chats</a>{nav("codex")}
    <a class="row" href="?files=1">{icon("library")}{tr("Bibliothek", "Library")}</a>
    <a class="row" href="?archive=1">{icon("archive")}{tr("Archivierte Chats", "Archived chats")}</a>
    <details open class="archive-tools"><summary>{tr("Archiv", "Archive")}</summary>{nav("explorer")}{nav("history")}<a class="row" href="?report=1">{icon("archive")}{tr("Importbericht", "Import report")}</a>{nav("settings")}</details>
    <details open class="projects"><summary>{tr("Projekte", "Projects")}</summary>"""
    side += "".join(project_row(k) for k in keys[:6])
    if len(keys) > 6:
        side += (
            f'<details class="extra" {"open" if active in keys[6:] else ""}><summary class="row">{icon("more")}{tr("Weitere Projekte", "More projects")} ({len(keys) - 6})</summary>'
            + "".join(project_row(k) for k in keys[6:])
            + "</details>"
        )
    if not keys:
        side += tr(
            "<small>Keine Projektangaben vorhanden</small>",
            "<small>No project information available</small>",
        )
    side += tr(
        "</details><details open><summary>Deine Chats</summary>",
        "</details><details open><summary>Your chats</summary>",
    )
    recent = [i for i in ordered if not i["archived"] and not project_key(i)]
    side += "".join(row(i) for i in recent)
    side += f"""</details></div><footer><i>{icon("archive")}</i><div>{tr("Lokales Archiv", "Local archive")}<small>{language.count(len(chats), ("Chat", "Chats"), "chat")} · {language.count(len(keys), ("Projekt", "Projekte"), "project")}</small></div>{language.switch()}</footer><div class="resize" title="{tr("Breite ändern · Doppelklick zum Zurücksetzen", "Resize · Double-click to reset")}" role="separator" aria-label="{tr("Seitenleistenbreite", "Sidebar width")}" aria-orientation="vertical" tabindex="0"></div></aside>"""
    controls = ""
    heading = ""
    if current:
        if active:
            heading = f'<a href="{url(project=active)}">{icon("folder")} {h(names[active])}</a><span> / </span>'
        heading += "<b>" + h(current["title"]) + "</b>"
        controls, content = conversation(root, current, args, m)
        if not demo:
            controls += f'<button class="delete" data-kind="chat" data-id="{h(cid)}" data-label="{h(current["title"])}" aria-label="{tr("Chat löschen", "Delete chat")}" title="{tr("Chat löschen", "Delete chat")}"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7"/></svg></button>'
    elif view:
        _, heading, handler = views[view]
        content = handler(root, m, args)
    elif args.get("files"):
        heading = tr("Bibliothek", "Library")
        content = media.gallery(root, m, demo=demo)
    elif args.get("report"):
        heading = tr("Importbericht", "Import report")
        content = report_page(root, m)
    else:
        if q:
            ids = set(search(root, q))
            rows = [
                i
                for i in ordered
                if i["id"] in ids or q.casefold() in i["title"].casefold()
            ]
            title = tr("Suche nach „", "Results for “") + h(q) + tr("“", "”")
        elif selected in projects:
            rows = projects[selected]
            title = icon("folder") + h(names[selected])
        elif archive:
            rows = [i for i in ordered if i["archived"]]
            title = tr("Archivierte Chats", "Archived chats")
        else:
            rows = ordered
            title = tr("Chatverlauf", "Chat history")
        heading = tr("ChatAtlas <span>Archiv</span>", "ChatAtlas <span>Archive</span>")
        content = f'<h1>{title}</h1><form class="filter"><input type="search" placeholder="{tr("Chats durchsuchen", "Search chats")} …" aria-label="{tr("Chats durchsuchen", "Search chats")}" name="q" value="{h(q)}">{icon("search")}</form><div class="list"><small>{language.count(len(rows), ("Chat", "Chats"), "chat")}</small>'
        if selected in projects or archive:
            content = content.replace('class="filter"', 'class="filter local"')
        content += "".join(row(i, True) for i in rows)
        if not rows:
            content += tr(
                "<p>Keine passenden Chats in diesem Backup.</p>",
                "<p>No matching chats in this backup.</p>",
            )
        content += "</div>"
    return f"""<!doctype html><html lang="{language.language.get()}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <link rel="icon" href="data:,"><title>{h(current["title"]) + " · " if current else ""}ChatAtlas</title><style>{STYLE}{language.CSS}</style>
    <body>{side}<div class="shade toggle"></div><main><header>{button("panel", tr("Seitenleiste öffnen", "Open sidebar"), "toggle")}<div class="heading">{heading}</div>{controls}{button("search", tr("Chats suchen", "Search chats"), "find")}</header>
    <section>{content}</section></main>
    <dialog><form><input type="search" name="q" aria-label="{tr("Alle Chats suchen", "Search all chats")}" placeholder="{tr("Alle Chats durchsuchen", "Search all chats")} …" autofocus required>{button("close", tr("Schließen", "Close"), "close")}</form>
    <div class="results"><small>{tr("Zuletzt aktualisiert", "Recently updated")}</small>{"".join(row(i, True) for i in ordered[:8])}</div></dialog>
    <dialog id="reader"><form method="dialog"><strong></strong><button aria-label="{tr("Schließen", "Close")}">✕</button></form><div></div></dialog>
    <dialog id="confirm-delete"><h2></h2><strong></strong><p></p><p>{tr("Dieser Eintrag wird bei künftigen Importen übersprungen. Frühere Git-Stände, der Originalexport und externe Sicherungen bleiben erhalten.", "Future imports will skip this item. Previous Git revisions, the original export and external backups will remain unchanged.")}</p><div role="alert"></div><footer><button autofocus>{tr("Abbrechen", "Cancel")}</button><button class="confirm">{tr("Dauerhaft löschen", "Delete permanently")}</button></footer></dialog>
    <script src="archive.js"></script></body></html>"""


STYLE = """
*{box-sizing:border-box}
:root{color-scheme:light dark;--bg:#fff;--fg:#171717;--muted:#686868;--side:#f9f9f9;--hover:#eee;--sel:#e7e7e7;--bubble:#f4f4f4;--line:#0001;--width:260px}
@media(prefers-color-scheme:dark){:root{--bg:#212121;--fg:#ececec;--muted:#aaa;--side:#171717;--hover:#2a2a2a;--sel:#303030;--bubble:#303030;--line:#fff2}}
body{margin:0;color:var(--fg);background:var(--bg);font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
button,input{font:inherit;color:inherit;background:none;border:none}button,a,summary{cursor:pointer}a{color:inherit;text-decoration:none}
button,summary{padding:0}summary{list-style:none}summary::-webkit-details-marker{display:none}
svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.75;stroke-linecap:round;stroke-linejoin:round;flex:none}
aside{position:fixed;inset:0 auto 0 0;width:var(--width);background:var(--side);display:flex;flex-direction:column;z-index:5}
header,footer,.row,.brand,.icon,h1,.heading,.heading a,form{display:flex;align-items:center;gap:10px}
header{height:58px;flex:none;padding:0 16px;justify-content:space-between}
.brand{font-size:17px;font-weight:600;letter-spacing:-.4px}
.brand svg{stroke-width:2.2}
.scroll{overflow:auto;scrollbar-width:thin;padding:0 8px 18px;flex:1}
.scroll>details>summary{font-weight:550;color:var(--muted);padding:22px 10px 6px;font-size:13px}
.scroll>details>summary:after{content:' ›';display:inline-block;margin-left:7px}.scroll>details[open]>summary:after{transform:rotate(90deg)}
.row{min-height:37px;width:100%;padding:7px 10px;border-radius:10px;text-align:left}
.row span,.heading b,.heading a,.row small{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
small,kbd,.stamp,.heading span{color:var(--muted);font:12px/1.5 system-ui}
.row small,kbd{margin-left:auto;flex:none;max-width:42%}
.icon{display:inline-flex;justify-content:center;width:34px;height:34px;flex:none;border-radius:9px}
.row:hover,.icon:hover,.versions a:hover{background:var(--hover)}.row.active{background:var(--sel)}
.extra svg{stroke-width:3}.extra[open]>summary{color:var(--muted)}
footer{padding:13px 18px;border-top:1px solid var(--line);font-weight:500}
footer i{border-radius:50%;background:#11695e;color:white;display:grid;place-items:center;width:32px;height:32px}footer small{display:block}
main{margin-left:var(--width)}
main header{position:sticky;top:0;background:var(--bg);z-index:2}
.heading{font-size:16px;min-width:0;margin-right:auto;font-weight:550}
.heading a{flex-shrink:0;max-width:42%;font-size:14px;color:var(--muted)}
.heading b{font-weight:550}
.versions{position:relative;white-space:nowrap}.versions div{position:absolute;right:0;border-radius:15px;background:var(--bg);box-shadow:0 5px 25px #0002;padding:8px;max-height:60vh;overflow:auto}
.versions a{display:block;padding:8px 14px;border-radius:8px}
section{max-width:816px;margin:auto;padding:0 24px 95px;overflow-wrap:anywhere}
h1{font-size:28px;letter-spacing:-.8px;line-height:1.3;margin:40px 0 24px}h1 svg{width:30px;height:30px}
.list>.row{font-size:15px;border-bottom:1px solid var(--line);min-height:58px;border-radius:0}
.list>.row svg{color:var(--muted)}.list>small{display:block;margin-bottom:8px}
form{padding:10px 15px;border-bottom:1px solid var(--line)}
.filter{border:1px solid var(--line);box-shadow:0 2px 6px #0000000a;border-radius:24px;margin-bottom:30px}
input{width:100%;outline:none;font-size:16px}form:focus-within{border-color:var(--muted)}
dialog{background:var(--bg);color:var(--fg);padding:0;border:none;border-radius:20px;width:min(620px,94vw);box-shadow:0 10px 60px #0002}dialog::backdrop,.shade{background:#0005}
.results{padding:15px;max-height:55vh;overflow:auto}.results>small{display:block;margin:4px 10px}
.stamp{text-align:center;margin:15px 0 26px}
article{display:flex;flex-direction:column;align-items:start;margin-bottom:24px;font-size:16px;line-height:1.65}
.message{width:100%;min-width:0}.user{align-items:flex-end;margin-bottom:12px}.user .message{border-radius:22px;background:var(--bubble);max-width:78%;width:fit-content;padding:10px 18px;line-height:1.55}.prompt{white-space:pre-wrap}
.message>:first-child{margin-top:0}.message>:last-child{margin-bottom:0}
.message a.attachment{display:inline-flex;align-items:center;gap:8px;max-width:100%;padding:12px 16px;border:1px solid var(--sel);border-radius:14px;text-decoration:none;background:var(--bg);font-size:14px}
.message a.attachment:before{content:'↓';font-size:19px}
.message a{text-decoration:underline;text-underline-offset:3px}
.message h1,.message h2,.message h3{display:block;font-size:1.23em;letter-spacing:-.3px;margin:1.4em 0 .4em}
.message p{margin:0 0 1em}.message li p{margin:.25em 0}.message ul,.message ol{padding-left:1.6em}
.message img{max-width:100%;max-height:70vh;object-fit:contain;vertical-align:middle;border-radius:16px}.reply .message p:has(>img:only-child){margin:12px 0}.user .message img{max-height:34vh}
.message table{display:block;border-collapse:collapse;overflow:auto;font-size:14px}
.message td,.message th{padding:10px 14px;border-bottom:1px solid var(--line);text-align:left}
.message hr{border:0;border-top:1px solid var(--line);margin:28px 0}
blockquote{border-left:3px solid var(--sel);padding-left:16px;margin-left:0}
code,pre{font:13px/1.65 ui-monospace,Menlo,monospace;background:var(--bubble);border-radius:5px}
code{padding:2px 5px}pre{padding:16px;border-radius:14px;overflow:auto}pre code{padding:0}
article .icon{color:var(--muted);margin:5px -5px 0;width:30px;height:30px}article svg{width:16px;height:16px}
.user .copy{opacity:0}.user:hover .copy,.user .copy:focus{opacity:1}
.bottom{position:fixed;bottom:22px;left:calc((100% + var(--width))/2);transform:translateX(-50%);border-radius:50%;background:var(--bg);border:1px solid var(--line);box-shadow:0 2px 6px #0001}
[hidden]{display:none!important}
@media(min-width:761px){body:not(.collapsed) main .toggle,.collapsed aside{display:none}.collapsed{--width:0px}}
@media(max-width:760px){main{margin:0}body:not(.opened) aside{display:none}.opened .shade{position:fixed;inset:0;z-index:4}.bottom{left:50%}section{padding-inline:16px}header{padding:0 8px;gap:5px}.heading a,.heading span,.list .row small{display:none}.user .message{max-width:90%}.user .copy{opacity:1}}
"""
SCRIPT = (
    language.JS
    + """
const $=s=>document.querySelector(s), dialog=$('dialog:not([id])'), side=$('.scroll');
const mobile=matchMedia('(max-width:760px)');
if(localStorage.hidePanel==='true')document.body.classList.add('collapsed');
document.querySelectorAll('.toggle').forEach(el=>el.onclick=()=>{
  document.body.classList.toggle(mobile.matches?'opened':'collapsed');
  if(!mobile.matches)localStorage.hidePanel=document.body.classList.contains('collapsed');
});
function find(){ dialog.showModal(); dialog.querySelector('input').focus(); }
document.querySelectorAll('.find').forEach(el=>el.onclick=find);
$('.close').onclick=()=>dialog.close();
dialog.onclick=e=>{if(e.target===dialog)dialog.close()};
document.onkeydown=e=>{
  if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k'){e.preventDefault();find()}
  if(e.key==='Escape')document.body.classList.remove('opened');
};
const filter=$('.filter');
if(filter){
 const input=filter.querySelector('input');
 input.oninput=()=>{
   const q=input.value.toLocaleLowerCase();
   let n=0;
   for(const a of document.querySelectorAll('.list a')){
     a.hidden=!a.textContent.toLocaleLowerCase().includes(q);
     if(!a.hidden)n++;
   }
   $('.list>small').textContent=n+countLabel(n,' Chat',tr(' Chats',' chats'));
 };
 if(filter.classList.contains('local'))filter.onsubmit=e=>e.preventDefault();
}
const bottom=$('.bottom');
if(bottom){
 bottom.onclick=()=>window.scrollTo({top:document.body.scrollHeight,behavior:'smooth'});
 const update=()=>bottom.hidden=window.innerHeight+scrollY>=document.documentElement.scrollHeight-60;
 window.addEventListener('scroll',update,{passive:true});window.addEventListener('load',update);update();
}
document.querySelectorAll('article .copy').forEach(btn=>btn.onclick=async()=>{
 const saved=btn.innerHTML;
 const copy=btn.previousElementSibling.cloneNode(true);
 copy.querySelectorAll('.entity').forEach(el=>el.replaceWith(el.textContent));
 copy.querySelectorAll('button,template,.model,.sources,.lang').forEach(el=>el.remove());
 copy.style.position='fixed';copy.style.left='-100000px';
 document.body.append(copy);
 const text=copy.innerText;
 copy.remove();
 await navigator.clipboard.writeText(text);
 btn.innerHTML='✓';setTimeout(()=>btn.innerHTML=saved,1200);
});
for(const pre of document.querySelectorAll('pre:has(code)')){
 const btn=document.createElement('button');
 btn.textContent=tr('Code kopieren','Copy code');btn.style.float='right';
 btn.onclick=async()=>{await navigator.clipboard.writeText(pre.querySelector('code').textContent);btn.textContent=tr('Kopiert','Copied');setTimeout(()=>btn.textContent=tr('Code kopieren','Copy code'),1300)};
 pre.prepend(btn);
}
if(sessionStorage.sideTop)side.scrollTop=Number(sessionStorage.sideTop);
window.addEventListener('pagehide',()=>sessionStorage.sideTop=side.scrollTop);
"""
)

STYLE += (
    media.CSS
    + formatting.CSS
    + "section:has(.grid) .tile .cover{position:relative}section:has(.grid) .tile .cover img{position:absolute;inset:0}"
)
SCRIPT += media.JS + formatting.JS

STYLE += """
.delete{color:var(--muted);padding:6px;display:inline-flex;align-items:center;border-radius:8px;flex-shrink:0}
.delete:hover,.delete:focus-visible{color:light-dark(#b22222,#ff8888);background:#d5343414}
.tile .delete{font-size:12px;padding:2px}
#confirm-delete{padding:24px;width:min(94vw,440px);overflow-wrap:anywhere}
#confirm-delete h2{margin-top:0}#confirm-delete footer{justify-content:end;padding:14px 0 0}
#confirm-delete button{padding:10px 14px;border:1px solid var(--line);border-radius:24px}
#confirm-delete .confirm{color:white;background:#bf2727}
#confirm-delete [role=alert]{color:light-dark(#b22222,#ff8888)}
"""
SCRIPT += """
const removal=$('#confirm-delete'), confirmButton=removal.querySelector('.confirm');
let deletion;
for(const btn of document.querySelectorAll('button.delete')){
 btn.onclick=()=>{
  const {kind,id,label}=btn.dataset;
  deletion={kind,id};
  const chat=kind==='chat';
  removal.querySelector('h2').textContent=chat?tr('Chat löschen?','Delete chat?'):tr('Datei überall löschen?','Delete file everywhere?');
  removal.querySelector('strong').textContent=label;
  removal.querySelector('p').textContent=chat?tr('Alle Antwortzweige werden aus dem lokalen Archiv entfernt. Medien bleiben in der Bibliothek.','All conversation branches will be removed from the local archive. Media will remain in the library.'):tr('Die Datei wird aus der Bibliothek und allen verknüpften Chats entfernt. Auch identische Kopien werden gesperrt.','The file will be removed from the library and all linked chats. Identical copies will also be excluded.');
  removal.querySelector('[role=alert]').textContent='';
  removal.showModal();
 };
}
removal.querySelector('button').onclick=()=>removal.close();
removal.oncancel=e=>{if(confirmButton.disabled)e.preventDefault()};
confirmButton.onclick=async()=>{
 const buttons=removal.querySelectorAll('button');
 buttons.forEach(b=>b.disabled=true);
 confirmButton.textContent=tr('Wird gelöscht …','Deleting …');
 try{
  const response=await fetch('delete',{method:'POST',headers:{'X-Archive-Delete':'confirm','Content-Type':'application/json'},body:JSON.stringify(deletion)});
  if(!response.ok){
    if(response.status===409)throw new Error(tr('Archiv ist gerade belegt.','The archive is busy.'));
    const data=await response.json();
    throw new Error(data.error);
  }
  if(deletion.kind==='media')location.reload();
  else location.replace('./');
 }catch(error){
  removal.querySelector('[role=alert]').textContent=error.message;
  buttons.forEach(b=>b.disabled=false);
  confirmButton.textContent=tr('Dauerhaft löschen','Delete permanently');
 }
};
"""

STYLE += (
    layout.CSS
    + ".chat-images{display:flex;gap:10px;overflow-x:auto}.chat-images img{height:150px;flex:none}"
)
SCRIPT += layout.JS
