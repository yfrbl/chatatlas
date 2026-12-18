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

from . import widgets
from .language import tr

MARKER = re.compile(r"\ue200([^\ue200\ue201]*)\ue201")


# Match export control syntax only in prose. Markdown's code tokens stay literal.
PLACEHOLDER = re.compile(
    r":{1,2}(?:contentReference\[oaicite:\d+\]|chatgpt-content-reference)"
    r"\{[^{}\n]{0,1024}\}|【\d+†[^】\n]{1,140}】"
)
DECORATION = frozenset("\ue203\ue204\ue206")


def writing_block(state, startLine, endLine, silent):
    """Render a complete ChatGPT writing block while keeping its body as Markdown."""
    if state.env.get("literal_controls") or state.is_code_block(startLine):
        return False

    def line(n):
        return state.src[state.bMarks[n] + state.tShift[n] : state.eMarks[n]].rstrip()

    opening = line(startLine)
    xml = opening.startswith("<WritingBlock ") and opening.endswith(">")
    if not xml and not re.fullmatch(r":::writing\{[^\n]*\}", opening):
        return False
    close = "</WritingBlock>" if xml else ":::"
    for end in range(startLine + 1, endLine):
        if line(end).strip() == close and not state.is_code_block(end):
            break
    else:
        if not xml and "id=" not in opening:
            return False
        end = endLine
    if not silent:
        token = state.push("writing_open", "div", 1)
        token.attrSet("class", "writing-block")
        token.map = [startLine, min(endLine, end + 1)]
        subject = re.search(r'\bsubject="([^"]+)"', opening)
        if subject:
            state.push("strong_open", "strong", 1)
            state.push("text", "", 0).content = subject[1]
            state.push("strong_close", "strong", -1)
        previous = state.lineMax
        state.lineMax = end
        state.md.block.tokenize(state, startLine + 1, end)
        state.lineMax = previous
        state.push("writing_close", "div", -1)
        state.line = min(endLine, end + 1)
    return True


def references(metadata):
    """Index both direct and grouped references without fetching external data."""
    by_id, by_marker = {}, {}
    refs = metadata.get("content_references")
    for idx, ref in enumerate(refs if isinstance(refs, list) else []):
        if not isinstance(ref, dict):
            continue
        items = (
            [i for i in ref.get("items") or [] if isinstance(i, dict)]
            if isinstance(ref.get("items"), list)
            else []
        )
        if not items:
            items = [ref]
        if isinstance(ref.get("matched_text"), str) and ref["matched_text"]:
            by_marker[ref["matched_text"]] = items
        else:
            by_marker[f"index={idx}"] = items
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
    if state.env.get("literal_controls"):
        return False
    if state.src[state.pos] in DECORATION:
        state.pos += 1
        return True
    if widgets.inline(state, silent):
        return True
    match = re.compile(r"<(FileCite|Cite)\s+ref(?:s|_id)?=([^>]+?)\s*/>").match(
        state.src, state.pos, state.posMax
    )
    if match:
        if not silent:
            token = state.push("reference", "", 0)
            token.content = (
                "\ue200"
                + match[1].lower()
                + "\ue202"
                + "\ue202".join(re.findall(r'"(\w+)"', match[2]))
                + "\ue201"
            )
            token.meta["widget_citation"] = True
            token.meta["nested"] = bool(state.linkLevel)
        state.pos = match.end()
        return True
    match = MARKER.match(state.src, state.pos, state.posMax)
    if not match and state.src.startswith("\ue200image_group\ue202", state.pos):
        # A truncated image query is not a renderable image.
        if not silent:
            state.push("text", "", 0).content = tr("image_unavailable")
        state.pos = state.posMax
        return True
    if not match:
        match = PLACEHOLDER.match(state.src, state.pos, state.posMax)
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
    if not items and not raw.startswith("\ue200"):
        number = re.search(r"""index\s*=\s*["']?(\d{1,8})""", raw)
        if number and "source_message_id" not in raw:
            items = by_marker.get("index=" + number[1], [])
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
    if kind == "cite" and any(k.startswith("turn") and "file" in k for k in parts):
        kind = "filecite"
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
    label = first.get("alt") or first.get("title") or first.get("name")
    if label:
        return escape(str(label))
    if kind == "cite" and env.get("search_results"):
        env["widget_citations"] = True
        return ""
    if kind in ("cite", "navlist") or not raw.startswith("\ue200"):
        return ' <span class="citation">' + tr("source_unavailable") + "</span>"
    return ""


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
        markup = ET.tostring(root, encoding="unicode", short_empty_elements=False)
        mode = "inline" if t.markup in (r"\(", "$") else "block"
        return f'<span class="formula {mode}">{markup}</span>'
    except Exception:  # noqa: BLE001 - malformed TeX must remain readable
        return "<code>" + escape(t.content) + "</code>"


def table_with_references(state, startLine, endLine, silent):
    # A pipe inside an entity's JSON is data, not a Markdown column delimiter.
    from markdown_it.rules_block import table

    if "\ue200" not in state.src:
        return table(state, startLine, endLine, silent)
    original = state.src
    start = state.bMarks[startLine]
    if "|" not in original[start : state.eMarks[startLine]] or startLine + 1 >= endLine:
        return False
    if not table(state, startLine, endLine, True):
        return False
    if silent:
        return True
    end = startLine + 2
    while end < endLine and state.bMarks[end] != state.eMarks[end]:
        end += 1
    stop = state.eMarks[end - 1]
    # Keep offsets intact and restore the literal before inline parsing.
    if "\ue200" not in original[start:stop] or "\x1f" in original[start:stop]:
        return table(state, startLine, endLine, silent)
    state.src = (
        original[:start]
        + MARKER.sub(lambda m: m[0].replace("|", "\x1f"), original[start:stop])
        + original[stop:]
    )
    first = len(state.tokens)
    try:
        result = table(state, startLine, endLine, silent)
        for token in state.tokens[first:]:
            token.content = token.content.replace("\x1f", "|")
        return result
    finally:
        state.src = original


def sandbox_link(state, silent):
    """Some exports leave spaces unescaped in sandbox download targets."""
    if state.src[state.pos] != "[" or state.linkLevel:
        return False
    m = re.compile(r"\[([^\[\]\n]+)\]\((sandbox:/mnt/data/[^)\n]+)\)").match(
        state.src, state.pos, state.posMax
    )
    if not m or " " not in m[2]:
        return False
    if not silent:
        token = state.push("link_open", "a", 1)
        token.attrSet("href", m[2])
        state.push("text", "", 0).content = m[1]
        state.push("link_close", "a", -1)
    state.pos = m.end()
    return True


def prepare_inline(state):
    """Remove export decoration before emphasis matching, preserving code examples."""
    if state.env.get("literal_controls"):
        return
    for token in state.tokens:
        if token.type != "inline" or "`" in token.content:
            continue
        # Keep a citation embedded in image alt text as a separate link.
        token.content = re.sub(
            r"!\[([^\[\]\n]*)\[([^\[\]\n]+)\]\((https?://[^()\s]+)\)\]\((https?://[^()\s]+)\)",
            r"![\1](\4) [\2](\3)",
            token.content,
        )
        # A truncated URL is not safe to offer as a working image link.
        token.content = re.sub(
            r"^!\[([^\[\]\n]*)\]\(https?://[^()\s]+$",
            lambda m: tr("image_unavailable") + " · " + m[1],
            token.content,
        )
        token.content = re.sub(
            r"^\*\*([^*\n]+? → )\*\*([^*\n]+?)\*\*([^*\n]+)\*\*$",
            r"\1\2**\3**",
            token.content,
        )
        token.content = token.content.translate(dict.fromkeys(map(ord, DECORATION)))
        token.content = re.sub(
            r"(?m)^(?:<b>)?\*\*\* +(?:<b>)?([^*\n]+?)(?:</b>)? +\*\*\*(?:</b>)?$",
            r"**\1**",
            token.content,
        )
        token.content = re.sub(r"(?m)^\*\* +([^*\n]+?)\*\*", r"**\1**", token.content)


def renderer():
    md = MarkdownIt(
        "commonmark", {"html": False, "breaks": True, "highlight": code}
    ).enable(["table", "strikethrough"])
    md.core.ruler.before("inline", "export_decoration", prepare_inline)
    md.block.ruler.at(
        "table", table_with_references, {"alt": ["paragraph", "reference"]}
    )
    md.block.ruler.before(
        "fence", "export_code", widgets.code_block, {"alt": ["paragraph"]}
    )
    md.block.ruler.before("fence", "widget", widgets.block, {"alt": ["paragraph"]})
    md.renderer.rules["widget"] = widgets.render
    md.block.ruler.before("fence", "writing", writing_block, {"alt": ["paragraph"]})
    for char in ("\ue200", ":", "【", *DECORATION):
        md.inline.add_terminator_char(char)
    md.inline.add_terminator_char("$")
    md.inline.ruler.before("text", "reference", marker_rule)
    md.renderer.rules["reference"] = reference
    md.inline.ruler.before("link", "sandbox_link", sandbox_link)
    md.inline.ruler.before("escape", "formula", math_rule)
    md.renderer.rules["formula"] = formula
    return md
