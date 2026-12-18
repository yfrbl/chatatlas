"""Offline ChatGPT rich-text rendering. Raw HTML stays disabled."""

import json
import re
from html import escape
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

from latex2mathml.converter import convert
from markdown_it import MarkdownIt
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

from .language import tr

MARKER = re.compile(r"\ue200([^\ue200\ue201]*)\ue201")


def references(metadata):
    """Index both direct and grouped references without fetching external data."""
    by_id, by_marker = {}, {}
    for ref in metadata.get("content_references") or []:
        if not isinstance(ref, dict):
            continue
        items = (
            [i for i in ref.get("items") or [] if isinstance(i, dict)]
            if isinstance(ref.get("items"), list)
            else []
        )
        if not items:
            items = [ref]
        if isinstance(ref.get("matched_text"), str):
            by_marker[ref["matched_text"]] = items
        for item in items:
            keys = item.get("refs") or [item.get("ref_id")]
            for key in keys if isinstance(keys, list) else []:
                if isinstance(key, dict):
                    key = f"turn{key.get('turn_index')}{key.get('ref_type')}{key.get('ref_index')}"
                if isinstance(key, str):
                    by_id[key] = item
    return by_id, by_marker


def domain(url):
    if isinstance(url, str) and re.fullmatch(r"https?://[^\s<>]+", url):
        try:
            return (urlsplit(url).hostname or "").removeprefix("www.")
        except ValueError:
            pass
    return ""


def marker_rule(state, silent):
    match = MARKER.match(state.src, state.pos, state.posMax)
    if not match:
        return False
    if not silent:
        token = state.push("reference", "", 0)
        token.content = match[0]
        token.meta["nested"] = bool(state.linkLevel)
    state.pos = match.end()
    return True


def card(url, item):
    host = escape(domain(url))
    title = escape(str(item.get("title") or item.get("name") or host))
    snippet = escape(str(item.get("snippet") or "")[:320])
    return (
        f'<a class="source-card" href="{escape(url)}" target="_blank" rel="noopener noreferrer">'
        f"<small>{host}</small><strong>{title}</strong><span>{snippet}</span></a>"
    )


def reference(tokens, idx, options, env):
    token = tokens[idx]
    raw = token.content
    kind, *parts = raw[1:-1].split("\ue202")
    by_id, by_marker = env.get("references", ({}, {}))
    items = by_marker.get(raw) or [by_id[k] for k in parts if k in by_id]
    first = items[0] if items else {}
    if kind == "entity":
        try:
            data = json.loads(parts[0]) if parts else []
        except (ValueError, RecursionError):
            data = []
        values = data if isinstance(data, list) else []
        name = escape(str(first.get("name") or (values[1] if len(values) > 1 else "")))
        info = first.get("description") or (values[2] if len(values) > 2 else "")
        if name and isinstance(info, str) and info and not token.meta["nested"]:
            return f'<button class="entity" type="button" data-info="{escape(info)}" aria-haspopup="dialog">{name}</button>'
        return name

    if kind == "url" and parts:
        items = [{"url": parts[0]}]
    sources = {i["url"]: i for i in items if domain(i.get("url"))}
    if sources:
        host = escape(domain(next(iter(sources))))
        if token.meta["nested"]:
            return host
        env.setdefault("sources", {}).update(sources)
        if kind in ("navlist", "product", "productcarousel", "image_group"):
            return (
                '<span class="card-strip">'
                + "".join(card(u, i) for u, i in sources.items())
                + "</span>"
            )
        count = f" +{len(sources) - 1}" if len(sources) > 1 else ""
        return f' <button class="citation" type="button" aria-haspopup="dialog">{host}{count}</button><template>{"".join(card(u, i) for u, i in sources.items())}</template>'
    if kind == "filecite":
        return (
            ' <span class="citation">'
            + escape(
                str(first.get("name") or first.get("file_name") or tr("file_source"))
            )
            + "</span>"
        )
    if kind == "image_group" and parts:
        try:
            payload = json.loads(parts[0])
            queries = payload.get("query") if isinstance(payload, dict) else None
            if isinstance(queries, str):
                queries = [queries]
            if isinstance(queries, list) and queries:
                return (
                    tr("span_class_image_query_image_search")
                    + escape(" · ".join(map(str, queries)))
                    + "</span>"
                )
        except (ValueError, RecursionError):
            pass
    return escape(str(first.get("alt") or first.get("title") or ""))


def source_list(env):
    sources = env.get("sources")
    if not sources:
        return ""
    label = tr("1_source") if len(sources) == 1 else f"{len(sources)} {tr('sources')}"
    return f'<details class="sources"><summary>{label}</summary>{"".join(card(u, i) for u, i in sources.items())}</details>'


def clean(body, metadata):
    if "\ue200" not in body:
        return body
    links, _ = references(metadata)

    def replace(match):
        kind, *parts = match[1].split("\ue202")
        if kind == "entity" and parts:
            try:
                payload = json.loads(parts[0])
                return (
                    str(payload[1])
                    if isinstance(payload, list) and len(payload) > 1
                    else ""
                )
            except (ValueError, RecursionError):
                return ""
        result = []
        for part in parts:
            url = links.get(part, {}).get("url") or (part if kind == "url" else None)
            if not isinstance(url, str) or not re.fullmatch(r"https?://[^\s<>]+", url):
                continue
            try:
                domain = urlsplit(url).hostname
            except ValueError:
                continue
            if domain:
                result.append(
                    f"[{domain.removeprefix('www.')}]("
                    + url.replace(")", "%29").replace("(", "%28")
                    + ")"
                )
        if result:
            return " " + " ".join(dict.fromkeys(result))
        if kind == "filecite":
            return " 〔Dateiquelle〕"
        return ""

    return MARKER.sub(replace, body)


def code(src, language, *_):
    label = language or "Code"
    out = escape(src)
    if language and len(src) < 100000:
        try:
            out = highlight(
                src,
                get_lexer_by_name(language, stripnl=False, ensurenl=False),
                HtmlFormatter(nowrap=True),
            )
        except ClassNotFound:
            pass
    return (
        '<pre><span class="lang">'
        + escape(label)
        + "</span><code>"
        + out
        + "</code></pre>"
    )


def math_rule(state, silent):
    start = state.pos
    delimiter = state.src[start : start + 2]
    end = {r"\(": r"\)", r"\[": r"\]", "$$": "$$"}.get(delimiter)
    if not end and delimiter.startswith("$"):
        inline = re.compile(r"\$(?!\s)([^$\n]{1,1500}?)(?<!\s)\$(?![\d$])").match(
            state.src, start, state.posMax
        )
        if not inline:
            return False
        delimiter = end = "$"
    if not end:
        return False
    at = state.src.find(end, start + len(delimiter), state.posMax)
    if at < 0 or at - start > 1500:
        return False
    if not silent:
        token = state.push("formula", "math", 0)
        token.content = state.src[start + len(delimiter) : at]
        token.markup = delimiter
    state.pos = at + len(end)
    return True


def formula(tokens, idx, *_):
    t = tokens[idx]
    try:
        # Keep only presentational MathML, including for untrusted LaTeX.
        raw = convert(
            t.content, display="inline" if t.markup in (r"\(", "$") else "block"
        )
        root = ET.fromstring(raw)
        for node in root.iter():
            name = node.tag.split("}")[-1]
            if name not in [
                "math",
                "mrow",
                "mi",
                "mn",
                "mo",
                "mtext",
                "mspace",
                "msup",
                "msub",
                "msubsup",
                "mfrac",
                "msqrt",
                "mroot",
                "mstyle",
                "mover",
                "munder",
                "munderover",
                "mtable",
                "mtr",
                "mtd",
                "mpadded",
                "mphantom",
                "menclose",
                "mmultiscripts",
                "mprescripts",
                "none",
            ]:
                raise ValueError()
            node.tag = name
            node.attrib = {
                k: v
                for k, v in node.attrib.items()
                if k
                in (
                    "display",
                    "mathvariant",
                    "stretchy",
                    "columnalign",
                    "displaystyle",
                    "fence",
                    "accent",
                    "linethickness",
                )
            }
        return ET.tostring(root, encoding="unicode", short_empty_elements=False)
    except Exception:  # noqa: BLE001 - malformed TeX must remain readable
        return "<code>" + escape(t.content) + "</code>"


def renderer():
    md = MarkdownIt(
        "commonmark", {"html": False, "breaks": True, "highlight": code}
    ).enable(["table", "strikethrough"])
    md.inline.add_terminator_char("\ue200")
    md.inline.add_terminator_char("$")
    md.inline.ruler.before("text", "reference", marker_rule)
    md.renderer.rules["reference"] = reference
    md.inline.ruler.before("escape", "formula", math_rule)
    md.renderer.rules["formula"] = formula
    return md
