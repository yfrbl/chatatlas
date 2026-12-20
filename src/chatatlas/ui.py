import json
import re
from datetime import datetime
from html import escape as h
from pathlib import Path
from urllib.parse import unquote, urlencode

from markupsafe import Markup

from . import explorer, formatting, insights, language, media
from .archive import file_lookup, git, image_pointer, render, search
from .incremental import report_page
from .language import tr
from .project_titles import suggest_title
from .templates import render as render_view
from .templates import trusted

ICONS = {
    "pencil": "M15 5l4 4M4 20l4.5-1L21 6.5a2.83 2.83 0 0 0-4-4L4.5 15 4 20Z",
    "atlas": "M5 19A9.8 9.8 0 1 1 10 21.6L3 22.5ZM12 2.25C6.8 6.7 6.8 16 12 21.75C17.2 16 17.2 6.7 12 2.25M2.2 12H21.8",
    "stats": "M4 20V10m8 10V4m8 16v-6",
    "code": "M7 6l-6 6 6 6m10-12 6 6-6 6M14 3l-4 18",
    "clock": "M12 3a9 9 0 1 1-9 9 9 9 0 0 1 9-9m0 4v5l4 2",
    "settings": "M3 7h5m4 0h9M3 17h10m4 0h4M8 5h4v4H8zM13 15h4v4h-4z",
    "panel": "M4 3h16q2 0 2 2v14q0 2-2 2H4q-2 0-2-2V5q0-2 2-2M9 3v18",
    "folder": "M2 7V5q0-2 2-2h6l3 3h7q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V7zm0 2h20",
    "search": "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6",
    "archive": "M3 4h18v5H3zM5 9v11h14V9M10 13h4",
    "download": "M12 3v13m-5-5 5 5 5-5M3 16v3q0 2 2 2h14q2 0 2-2v-3",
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
        datetime.fromtimestamp(i["updated"]).strftime(tr("y_m_d"))
        if i["updated"]
        else ""
    )


def offline_image(target, alt, inside_link):
    """Offer a manual link for remote images without requesting them on page load."""
    host = formatting.domain(target)
    label = tr("external_image") if host else tr("image_unavailable")
    if alt:
        label += " · " + alt
    if host and not inside_link:
        return f'<a class="source" href="{h(target)}" target="_blank" rel="noopener noreferrer">{h(label)}</a>'
    return f'<span class="citation">{h(label)}</span>'


def markdown(md, body, metadata=None, *, attachments=(), exported=True):
    env = {"references": formatting.references(metadata or {})}
    downloads = (metadata or {}).get("_downloads", {})
    used = set()
    unavailable = set()
    tokens = md.parse(body, {"literal_controls": not exported})
    for idx, token in enumerate(tokens):
        children = token.children or []
        if not children:
            continue
        if (
            idx >= 2
            and tokens[idx - 2].type == "list_item_open"
            and children[0].type == "text"
        ):
            task = re.match(r"^\[([ xX])\]\s+", token.content)
            if task and children[0].content.startswith(task[0]):
                tokens[idx - 2].attrSet("class", "task-item")
                symbol = "☐ " if task[1] == " " else "☑ "
                children[0].content = symbol + children[0].content[task.end() :]
        inside_link = False
        missing = False
        for pos, t in enumerate(children):
            if t.type == "link_close":
                if missing:
                    t.tag = "span"
                inside_link = missing = False
                continue
            if t.type not in ("link_open", "image"):
                continue
            image = t.type == "image"
            attr = "src" if image else "href"
            target = t.attrGet(attr) or ""
            if not image:
                inside_link = True
                if target.startswith(
                    ("sandbox:/mnt/data/", "file-service://", "asset://", "sediment://")
                ):
                    name = Path(unquote(target.split("?", 1)[0].split("#", 1)[0])).name
                    if name not in downloads:
                        missing = True
                        unavailable.add(tr("missing_file") + name)
                        t.tag = "span"
                        t.attrs = {
                            "class": "missing-attachment",
                            "title": tr("missing_file") + name,
                        }
                        continue
                    target, title = downloads[name]
                    used.add(target)
                    t.attrSet("download", title)
            if target.startswith(("../../objects/", "../../../objects/")):
                t.attrSet(attr, "objects/" + target.split("objects/", 1)[1])
                if image:
                    t.attrSet("loading", "lazy")
                    t.attrSet("decoding", "async")
                elif pos + 1 < len(children):
                    t.attrSet("class", "attachment")
                    if not t.attrGet("download"):
                        t.attrSet("download", children[pos + 1].content)
            elif image:
                if not target.startswith("data:image/"):
                    t.type = "html_inline"
                    t.content = offline_image(target, t.content, inside_link)
            else:
                t.attrSet("target", "_blank")
                t.attrSet("rel", "noopener noreferrer")
                if formatting.domain(target) and pos + 1 < len(children):
                    label = children[pos + 1]
                    citation = re.fullmatch(r"oai_citation:\d+[‡†](.*)", label.content)
                    if citation and label.type == "text":
                        label.content = citation[1] or formatting.domain(target)
                    if citation or ("." in label.content and label.content in target):
                        t.attrSet("class", "source")
    groups = (metadata or {}).get("search_result_groups")
    if ("<Cite " in body or "\ue200cite" in body) and isinstance(groups, list):
        env["search_results"] = {
            entry["url"]: entry
            for group in groups
            if isinstance(group, dict) and isinstance(group.get("entries"), list)
            for entry in group["entries"]
            if isinstance(entry, dict) and formatting.domain(entry.get("url"))
        }
    result = md.renderer.render(tokens, md.options, env)
    if env.get("widget_citations"):
        # The export may group search results without tying each ID to a URL.
        env.setdefault("sources", {}).update(env.get("search_results", {}))
    result += formatting.source_list(env)
    # Render attachments separately so an unclosed code fence cannot swallow them.
    extras = [
        link
        for link in attachments
        if link not in unavailable
        and not any(link.endswith(f"]({target})") for target in used)
    ]
    if extras:
        result += markdown(md, "\n\n".join(dict.fromkeys(extras)))
    return result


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
        controls = tr("details_class_versions_summary_history_summary_div")
        for n in range(len(i["branches"]) + 1):
            label = f"Alternative {n}" if n else tr("current_conversation")
            controls += f'<a href="{url(id=cid, branch=n, find=args.get("find", ""))}">{label}</a>'
        for sha, day in list(history.items())[1:]:
            controls += f'<a href="{url(id=cid, version=sha)}">{day} · {sha[:7]}</a>'
        controls += "</div></details>"
    if version in history:
        c = json.loads(git(root, "show", version + ":" + folder + "/conversation.json"))
        i = json.loads(git(root, "show", version + ":" + folder + "/metadata.json"))
        branch = 0
        controls += f"<small>{tr('revision')} {history[version]}</small>"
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
        tr("chat_id"): cid,
        tr("history"): f"Alternative {branch}" if branch else tr("main_conversation"),
        tr("created"): insights.date(i["created"]),
        tr("updated"): insights.date(i["updated"]),
        tr("project"): insights.project_name(i),
        tr("default_model"): c.get("default_model_slug") or tr("not_recorded"),
        tr("alternatives"): len(i["branches"]),
        tr("attachments"): len(attachments)
        + added
        + len(set(unplaced) - {v["object"] for v in attachments.values()}),
        tr("archived"): tr("yes") if i["archived"] else tr("no"),
    }
    meta = details(info, turns)
    if branch:
        meta = f'<div class="stamp">Alternative {branch}</div>' + meta
    if unplaced:
        pictures = "".join(
            f'<img loading="lazy" decoding="async" src="{h(obj)}" alt="{tr("generated_image")} {n}">'
            for n, obj in enumerate(unplaced, 1)
        )
        meta += f'<div class="info"><strong>{tr("images_generated_in_this_chat")} ({len(unplaced)})</strong><p>{tr("the_export_does_not_link_these_images_to_a_specific_re")}</p><div class="message chat-images">{pictures}</div></div>'
    label = tr("download_markdown")
    query = url(id=cid, branch=branch, version=version if version in history else "")
    download = f'<a class="icon" href="conversation.md{query}" download aria-label="{label}" title="{label}">{icon("download")}</a>'
    return download + controls, meta + thread(turns, args)


def details(info, turns):
    from collections import Counter

    labels = Counter(
        insights.model(meta) or tr("not_recorded")
        for role, _, _, meta in turns
        if role == "assistant"
    )
    info[tr("messages")] = len(turns)
    if labels:
        info[tr("replies_by_model")] = " · ".join(
            f"{key} ({n})" for key, n in labels.items()
        )
    pairs = "".join(f"<dt>{h(k)}</dt><dd>{h(str(v))}</dd>" for k, v in info.items())
    return f'<details class="info"><summary>Details · {language.count(len(turns), "message")}</summary><dl>{pairs}</dl></details>'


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
    messages = []
    for n, (role, body, links, metadata) in enumerate(
        turns[page * size : (page + 1) * size], page * size
    ):
        pictures = []
        if role == "tool" or metadata.get("_tool_call"):
            pictures = [link for link in links if link.startswith("![")]
            links = [link for link in links if not link.startswith("![")]
        content = markdown(
            md, body, metadata, attachments=links, exported=role != "user"
        )
        model = insights.model(metadata) if role == "assistant" else None
        messages.append(
            dict(
                match=bool(hits and n == hits[hit]),
                role=role,
                tool_call=metadata.get("_tool_call"),
                label=tr("you")
                if role == "user"
                else ("Codex" if codex else "ChatGPT"),
                content=Markup(content),
                model=model if isinstance(model, str) else None,
                pictures=Markup(markdown(md, "\n\n".join(pictures)))
                if pictures
                else "",
                status=metadata.get("status") if codex else None,
            )
        )
    return render_view(
        "thread",
        params=params,
        query=query,
        hits=hits,
        hit=hit,
        pages=pages,
        page=page,
        messages=messages,
        url=trusted(url),
        icon=trusted(icon),
        button=trusted(button),
    )


def codex_page(root, m, args):
    tasks = insights.tasks(root, m)
    key = args.get("task")
    if key in tasks:
        title, turns, path, row = tasks[key]
        info = {
            tr("task_id"): key,
            tr("source_file"): path,
            tr("archived"): tr("yes") if row.get("archived") else tr("no"),
            tr("created"): insights.date(
                row.get("created_at") or row.get("create_time")
            ),
        }
        return (
            f'<a class="pill" href="?codex=1">← {tr("all_tasks")}</a><h1>{h(title)}</h1>'
            + details(info, turns)
            + thread(turns, args, codex=True)
        )
    query = args.get("term", "").strip()
    out = f'<h1>Codex</h1><form class="tools"><input type="hidden" name="codex" value="1"><input name="term" placeholder="{tr("search_tasks_and_messages")}" aria-label="{tr("search_codex")}" value="{h(query)}"><button>{tr("search")}</button></form>'
    rows = []
    for key, (title, turns, _, row) in tasks.items():
        found = any(query.casefold() in t[1].casefold() for t in turns)
        if query and query.casefold() not in title.casefold() and not found:
            continue
        rows.append(
            f'<a class="record" href="{url(codex=1, task=key, find=query if found else "")}"><strong>{h(title)}</strong><small>{language.count(len(turns), "message")} · {insights.date(row.get("created_at") or row.get("create_time"))}{tr("archived_2") if row.get("archived") else ""}</small></a>'
        )
    return (
        out
        + f"<p>{language.count(len(rows), 'task')}</p>"
        + "".join(rows)
        + ("" if tasks else tr("p_no_readable_codex_tasks_in_this_export_p"))
    )


def project_key(i):
    return i["project_id"] or (i["project"] if i["project"] != "Ohne Projekt" else "")


def page(root, m, args, *, demo=False, suggestions=False):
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
            if names.get(pid, pid) == pid:
                names[pid] = i["project"] or pid
    keys = sorted(
        projects,
        key=lambda k: -float(projects[k][0]["updated"] or 0) if projects[k] else 0,
    )
    editable = set(m["projects"]) | {
        i["project_id"] for i in ordered if i["project_id"]
    }
    missing_names = [pid for pid in keys if pid in editable and names[pid] == pid]
    aliases = set(keys) - editable
    for pid in aliases:
        names[pid] = m.get("project_aliases", {}).get(pid, pid)
    editable.update(aliases)
    proposals = {pid: suggest_title(projects[pid]) for pid in missing_names}
    display = names.copy()
    for pid, proposal in proposals.items():
        display[pid] = (
            f"{tr('name_suggested')} · {proposal}" if proposal else tr("name_unnamed")
        )
    # Keep suggestions out of the manifest, exports and Markdown.
    if missing_names or aliases:
        chats = {
            key: dict(chat, display_project=display[project_key(chat)])
            if project_key(chat) in proposals or project_key(chat) in aliases
            else chat
            for key, chat in chats.items()
        }
        m = dict(m, chats=chats)
        current = chats.get(cid)
    active = project_key(current) if current else selected

    def project_row(pid):
        name = h(proposals.get(pid) or display[pid])
        badge = (
            f'<em class="suggested-name">{tr("name_suggested")}</em>'
            if proposals.get(pid)
            else ""
        )
        link = f'<a class="row {"active" if active == pid else ""}" href="{url(project=pid)}">{icon("folder")}<span title="{h(display[pid])}">{name}{badge}</span><small>{len(projects[pid])}</small></a>'

        if demo:
            return link
        label = h(f"{tr('rename_project')} · {display[pid]}")
        value = proposals.get(pid, names[pid])
        edit = (
            f'<button type="button" class="icon edit-project" aria-label="{label}" '
            f'title="{label}" data-key="{h(pid)}" data-name="{h(value)}" '
            f'data-missing="{int(pid in proposals)}">{icon("pencil")}</button>'
        )
        return f'<div class="project-item">{link}{edit}</div>'

    def row(i, full=False):
        title = h(i["title"])
        sub = h(display[project_key(i)]) if full and project_key(i) else ""
        return (
            f'<a href="{url(id=i["id"], find=q if full else "")}" class="row {"active" if i["id"] == cid else ""}">{icon("chat") if full else ""}<span title="{title}">{title}</span>'
            + (f"<small>{sub} &nbsp; {date(i)}</small>" if full else "")
            + "</a>"
        )

    def matching_chats():
        ids = set(search(root, q))
        return [
            i
            for i in ordered
            if i["id"] in ids or q.casefold() in i["title"].casefold()
        ]

    if suggestions:
        return render_view(
            "suggestions",
            q=q,
            matches=matching_chats() if q else ordered,
            row=trusted(row),
        )

    views = {
        "overview": ("stats", tr("overview"), insights.dashboard),
        "codex": ("code", "Codex", codex_page),
        "explorer": ("folder", tr("export_files"), explorer.explorer),
        "history": (
            "clock",
            tr("backup_history"),
            lambda root, m, args: insights.history(root),
        ),
        "settings": (
            "settings",
            tr("settings"),
            lambda root, m, args: insights.settings(root, m),
        ),
    }
    revision = git(root, "rev-parse", "HEAD") if editable and not demo else None
    if editable and not demo:
        views["names"] = (
            "folder",
            tr("manage_names"),
            lambda root, m, args: render_view(
                "names",
                revision=revision,
                missing=missing_names,
                proposals=proposals,
                named=[pid for pid in keys if pid not in proposals],
                names=names,
                projects=projects,
            ),
        )
    view = next((key for key in views if args.get(key)), None)

    def nav(key):
        glyph, title, _ = views[key]
        return f'<a class="row {"active" if key == view else ""}" href="?{key}=1">{icon(glyph)}{title}</a>'

    recent = [i for i in ordered if not i["archived"] and not project_key(i)]
    controls = ""
    heading = ""
    if current:
        if active:
            heading = f'<a href="{url(project=active)}">{icon("folder")} {h(display[active])}</a><span> / </span>'
        heading += "<b>" + h(current["title"]) + "</b>"
        controls, content = conversation(root, current, args, m)
        if not demo:
            controls += f'<button class="delete" data-kind="chat" data-id="{h(cid)}" data-label="{h(current["title"])}" aria-label="{tr("delete_chat")}" title="{tr("delete_chat")}"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7"/></svg></button>'
    elif view:
        _, heading, handler = views[view]
        content = handler(root, m, args)
    elif args.get("files"):
        heading = tr("library")
        content = media.gallery(root, m, demo=demo)
    elif args.get("report"):
        heading = tr("import_report")
        content = report_page(root, m)
    else:
        if q:
            rows = matching_chats()
            title = tr("results_for") + h(q) + tr("punctuation")
        elif selected in projects:
            rows = projects[selected]
            title = icon("folder") + h(display[selected])
        elif archive:
            rows = [i for i in ordered if i["archived"]]
            title = tr("archived_chats")
        else:
            rows = ordered
            title = tr("chat_history")
        heading = tr("chatatlas_span_archive_span")
        content = render_view(
            "results",
            title=Markup(title),
            local=selected in projects or archive,
            q=q,
            rows=rows,
            row=trusted(row),
            icon=trusted(icon),
        )
    return render_view(
        "archive",
        current=current,
        keys=keys,
        can_name=bool(editable) and not demo,
        project_revision=revision,
        unnamed=len(missing_names),
        active=active,
        clear_revision=git(root, "rev-parse", "HEAD")
        if view == "settings" and not demo and (chats or m["files"])
        else None,
        total=len(chats),
        ordered=ordered,
        recent=recent,
        demo=demo,
        project_row=trusted(project_row),
        nav=trusted(nav),
        row=trusted(row),
        icon=trusted(icon),
        button=trusted(button),
        heading=Markup(heading),
        controls=Markup(controls),
        content=Markup(content),
    )
