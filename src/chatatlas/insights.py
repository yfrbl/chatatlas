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
from .language import language, tr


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
        result[key] = (
            str(row.get("title") or tr("untitled")),
            turns,
            path,
            row,
        )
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
    return dt.strftime(tr("y_m_d_h_m_utc")) if dt else tr("no_timestamp")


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
                    str(meta.get("model_slug") or ""),
                    str(meta.get("resolved_model_slug") or ""),
                )
            ] += 1
    return n, counts, str(data.get("default_model_slug") or "")


def num(value):
    text = f"{value:,}"
    return text.replace(",", ".") if language.get() == "de" else text


def percent(share):
    text = f"{share:.1%}"
    return text.replace(".", ",").replace("%", " %") if language.get() == "de" else text


def card(title, body, note="", wide=False):
    slug = re.sub(r"\W+", "-", title.casefold()).strip("-")
    sub = f'<p class="ov-note">{note}</p>' if note else ""
    return (
        f'<section class="ov-card{" ov-wide" if wide else ""}" aria-labelledby="ov-{slug}">'
        f'<h2 id="ov-{slug}">{h(title)}</h2>{sub}{body}</section>'
    )


def bars(title, counts, sort="count"):
    rows = list(counts.items())
    if sort == "count":
        rows.sort(key=lambda pair: (-pair[1], pair[0]))
    else:
        rows.sort(reverse=sort == "desc")
    total = sum(counts.values())
    top = max(counts.values(), default=1)
    if not rows:
        return card(title, tr("small_no_data_for_this_selection_small"))
    body = '<ol class="ov-bars">'
    for label, value in rows:
        body += (
            f'<li><span class="ov-label" title="{h(label)}">{h(label)}</span>'
            f'<span class="ov-track" aria-hidden="true"><span style="width:{100 * value / top:.1f}%"></span></span>'
            f"<b>{num(value)}</b><small>{percent(value / total)}</small></li>"
        )
    return card(title, body + "</ol>")


def month_chart(days):
    months = Counter()
    for d, count in days.items():
        months[(d.year, d.month)] += count
    if not months:
        return card(
            tr("conversations_per_month"),
            tr("small_no_data_for_this_selection_small"),
            wide=True,
        )
    short = tr("overview_month_short").split(",")
    long = tr("overview_month_long").split(",")
    peak = max(months.values())
    head = "".join(
        f'<th scope="col"><abbr title="{h(full)}">{h(name)}</abbr></th>'
        for name, full in zip(short, long)
    )
    body = ""
    for year in sorted({y for y, _ in months}):
        cells = ""
        for month in range(1, 13):
            value = months[(year, month)]
            level = value / peak if value else 0
            zero = "" if value else ' class="ov-zero"'
            cells += (
                f'<td{zero} style="--v:{level:.3f}">'
                f'<span class="ov-col" aria-hidden="true"></span>'
                f'<span class="ov-n">{num(value)}</span></td>'
            )
        total = sum(months[(year, m)] for m in range(1, 13))
        body += f'<tr><th scope="row">{year}</th>{cells}<td class="ov-sum">{num(total)}</td></tr>'
    table = (
        f'<div class="ov-scroll" role="region" tabindex="0" aria-label="{h(tr("conversations_per_month"))}">'
        f'<table class="ov-months"><caption class="ov-sr">{h(tr("conversations_per_month"))}</caption>'
        f'<thead><tr><th scope="col"><span class="ov-sr">{tr("year")}</span></th>{head}'
        f'<th scope="col">{tr("overview_total")}</th></tr></thead>'
        f"<tbody>{body}</tbody></table></div>"
    )
    return card(
        tr("conversations_per_month"), table, tr("overview_months_note"), wide=True
    )


def heatmap(days):
    if not days:
        return ""
    last = max(days)
    first = last - timedelta(days=357 + last.weekday())
    peak = max(days.values())
    cells = ""
    for n in range((last - first).days + 1):
        d = first + timedelta(days=n)
        value = days[d]
        step = 0 if not value else min(4, 1 + int(3 * value / peak))
        cells += f'<i class="ov-l{step}" title="{d.strftime(tr("y_m_d"))} · {num(value)}"></i>'
    legend = (
        f'<p class="ov-legend" aria-hidden="true">{tr("overview_less")}'
        + "".join(f'<i class="ov-l{s}"></i>' for s in range(5))
        + f"{tr('overview_more')}</p>"
    )
    note = (
        f"{tr('overview_activity_note')} · {first.strftime(tr('y_m_d'))} – "
        f"{last.strftime(tr('y_m_d'))}"
    )
    body = (
        f'<div class="ov-scroll"><div class="ov-heat" role="img" '
        f'aria-label="{h(note)}">{cells}</div></div>{legend}'
    )
    return card(tr("overview_activity"), body, h(note), wide=True)


def project_name(info):
    if not info.get("project_id") and info["project"] == "Ohne Projekt":
        return tr("no_project")
    return info.get("display_project", info["project"])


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
        projects[project_name(i)] += 1
        defaults[default or tr("not_recorded")] += 1
        for (label, resolved), amount in models.items():
            replies[(label or tr("not_recorded"), resolved)] += amount
    for _, turns, _, row in tasks(root, m).values():
        if include(stamp(row.get("created_at") or row.get("create_time"))):
            sessions += 1
            messages += len(turns)
    sort = args.get("sort", "count")
    if sort not in ("count", "asc", "desc"):
        sort = "count"

    def field(name, label, options, current):
        opts = "".join(
            f'<option value="{h(value)}"{" selected" if current == value else ""}>{h(text)}</option>'
            for value, text in options
        )
        return (
            f'<div class="ov-field"><label for="ov-{name}">{label}</label>'
            f'<select id="ov-{name}" name="{name}">{opts}</select></div>'
        )

    out = (
        f'<div class="ov"><header class="ov-head"><h1>{tr("overview")}</h1>'
        f'<p class="ov-note">{tr("current_conversations_and_codex_tasks_by_start_date_in")}</p></header>'
        f'<form class="ov-filters" aria-label="{tr("overview_filters")}">'
        f'<fieldset><legend class="ov-sr">{tr("overview_filters")}</legend>'
        + field(
            "year",
            tr("year"),
            [("", tr("all_years"))] + [(y, y) for y in sorted(years, reverse=True)],
            year,
        )
        + field(
            "label",
            tr("reply_model"),
            [("", tr("all_reply_models"))]
            + [(k, k) for k in sorted({k for k, _ in replies})],
            args.get("label", ""),
        )
        + field(
            "sort",
            tr("overview_sort"),
            [
                ("count", tr("most_frequent_first")),
                ("asc", tr("ascending")),
                ("desc", tr("descending")),
            ],
            sort,
        )
        + '<div class="ov-field ov-check"><label><input type="checkbox" name="auto" value="1"'
        + (" checked" if args.get("auto") else "")
        + f"> {tr('only_resolved_models')}</label></div>"
        + f'<button type="submit">{tr("apply")}</button>'
        + '<input type="hidden" name="overview" value="1"></fieldset></form>'
    )
    out += (
        '<dl class="ov-stats">'
        + "".join(
            f"<div><dt>{title}</dt><dd>{num(value)}</dd></div>"
            for title, value in (
                ("Chats", chats),
                (tr("codex_tasks"), sessions),
                (tr("messages"), messages),
            )
        )
        + "</dl>"
    )
    split = Counter()
    for (label, resolved), n in replies.items():
        if args.get("label") and args["label"] != label:
            continue
        if not args.get("auto") or resolved:
            split[label + (" → " + resolved if resolved else "")] += n
    out += (
        '<div class="ov-grid">'
        + month_chart(days)
        + heatmap(days)
        + bars(tr("chats_by_project"), projects, sort)
        + bars(tr("default_model_per_chat"), defaults, sort)
        + bars(tr("chatgpt_replies_by_model"), split, sort)
        + "</div>"
    )
    return (
        out + tr("p_a_class_pill_href_history_1_view_storage_history_a_p") + "</div>"
    )


PREFS = {
    "default_model_config": "default_model",
    "last_used_model_config": "last_used_by_platform",
    "last_used_model_slug": "last_model",
    "tpp_default_model_config": "default_tpp_model",
    "tpp_last_used_model_config": "last_tpp_model",
    "model_picker_reasoning_effort_visibility": "visible_reasoning_levels",
    "model_sticky_for_new_chats": "remember_model_for_new_chats",
    "model_picker_prefers_auto_for_instant_preset": "prefer_auto_for_instant",
    "model_picker_persists_ultra_effort": "remember_ultra",
    "show_legacy_models": "show_legacy_models",
}


def settings(root, m):
    out = f"<h1>{tr('settings')}</h1><p>{tr('model_preferences_from_this_export_read_only')}</p>"
    rows = ""
    for path, row in records(root, m, r"user_settings(?:[-_]\d+)?\.json"):
        data = row.get("settings", row)
        if not isinstance(data, dict):
            continue
        fields = "".join(
            f"<dt>{tr(labels)}</dt><dd><pre>{h(json.dumps(data[k], ensure_ascii=False, indent=2))}</pre></dd>"
            for k, labels in PREFS.items()
            if k in data
        )
        if fields:
            rows += f"<h2>{h(path)}</h2><dl>{fields}</dl>"
    from importlib.metadata import version

    from .ui import icon

    about = f"""<h2>{icon("atlas")} {tr("about_atlas")}</h2>
    <div class="record"><strong>ChatAtlas {h(version("chatatlas"))}</strong>
    <span>{tr("author_atlas")}</span>
    <a class="source" href="https://github.com/yfrbl/chatatlas" rel="noreferrer">GitHub ↗</a>
    <a class="source" href="https://github.com/yfrbl/chatatlas/blob/main/LICENSE" rel="noreferrer">{tr("license_atlas")} ↗</a>
    <a class="source" href="https://github.com/yfrbl" rel="noreferrer">{tr("commercial_atlas")} ↗</a></div>"""
    return out + (rows or tr("p_no_model_preferences_in_this_export_p")) + about


def history(root):
    out = f"<h1>{tr('backup_history')}</h1><p>{tr('archive_revisions_and_deduplicated_file_sizes_excludin')}</p>"
    log = git(root, "log", "--first-parent", "--format=%H %cs %s")
    rows = []
    for line in log.splitlines():
        sha, day, subject = line.split(" ", 2)
        sizes = git(root, "ls-tree", "-rl", sha, "--", "objects")
        total = sum(int(s.split("\t")[0].split()[-1]) for s in sizes.splitlines())
        labels = {
            "Chat gelöscht": tr("chat_deleted"),
            "Medium gelöscht": tr("media_deleted"),
            "ChatGPT-Projektzuordnungen aktualisieren": tr(
                "update_chatgpt_project_assignments"
            ),
        }
        if re.fullmatch(r"ChatGPT-Import [0-9-]+", subject):
            labels[subject] = subject.replace("ChatGPT-Import", tr("chatgpt_import"))
        rows.append((day, sha, labels.get(subject, subject), total))
    peak = max((r[-1] for r in rows), default=0) or 1
    for day, sha, subject, total in rows:
        out += f'<div class="history"><small>{day} · {sha[:8]}</small><br>{h(subject)}<div><meter value="{total}" max="{peak}"></meter> {total / 1e6:.2f} MB</div></div>'
    return out
