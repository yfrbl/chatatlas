"""Read-only views for declarative ChatGPT export blocks. Never run export code."""

import json
import re
from html import escape

from .language import tr

ROOT = re.compile(r"<(table|card|grid|row|box|col|list|radio-group)(?:\s[^>]*)?>")
TAG = re.compile(r"<(/?)([A-Za-z][\w-]*)([^<>]*?)\s*(/?)>")
CONTAINERS = {
    "box",
    "card",
    "row",
    "col",
    "grid",
    "grid-item",
    "title",
    "text",
    "caption",
    "label",
    "badge",
    "list",
    "list-item",
    "radio-group",
    "radio",
    "checkbox",
    "button",
    "pressable",
    "escape",
    "underline",
    "segmented-control",
    "textarea",
    "select",
    "g",
    "defs",
    "linearGradient",
    "clipPath",
    "path",
    "symbol",
    "mask",
    "sup",
    "sub",
    "b",
    "strong",
    "span",
    "circle",
    "rect",
    "line",
    "ellipse",
    "polyline",
    "polygon",
    "a",
    "foreignObject",
    "WritingBlock",
    "form",
    "item",
    "table",
    "table-row",
    "table-cell",
}


def block(state, startLine, endLine, silent):
    if state.env.get("literal_controls") or state.is_code_block(startLine):
        return False

    def line(n):
        return state.src[state.bMarks[n] + state.tShift[n] : state.eMarks[n]].strip()

    start = startLine
    if line(start).startswith("{@body "):
        while (
            start < endLine and start - startLine < 1000 and not ROOT.match(line(start))
        ):
            if start > startLine and line(start).startswith(("# ", "## ", "---")):
                return False
            start += 1
    if start == endLine:
        return False
    first = line(start)
    if first in ("<divider/>", "<divider />"):
        end = start
    else:
        match = ROOT.match(first)
        if not match:
            return False
        tag = match[1]
        depth = 0
        for end in range(start, min(endLine, start + 2000)):
            for t in TAG.finditer(line(end)):
                if t[2] == tag and not t[4]:
                    depth += -1 if t[1] else 1
            if depth == 0:
                break
        else:
            return False
        if not line(end).endswith(f"</{tag}>"):
            return False
    if not silent:
        token = state.push("widget", "", 0)
        token.map = [startLine, end + 1]
        token.content = "\n".join(line(i) for i in range(startLine, end + 1))
        token.meta["setup"] = "\n".join(line(i) for i in range(startLine, start))
        token.meta["layout"] = "\n".join(line(i) for i in range(start, end + 1))
        state.line = end + 1
    return True


def literals(raw):
    # Some lists use JS-style unquoted property names. Quote keys outside strings.
    raw = re.sub(
        r'"(?:[^"\\]|\\.)*"|([{,]\s*)(\w+)\s*:',
        lambda m: m[0] if not m[1] else m[1] + '"' + m[2] + '":',
        raw,
    )
    # A variable in a literal object cannot be calculated offline. Keep its
    # siblings (e.g. the metric name and unit) and mark just that value unknown.
    raw = re.sub(
        r'"(?:[^"\\]|\\.)*"|(:\s*)([a-zA-Z_$][\w.$]*)(?=\s*[,}])',
        lambda m: (
            m[0] if not m[1] or m[2] in ("true", "false", "null") else m[1] + "null"
        ),
        raw,
    )
    raw = re.sub(
        r'"(?:[^"\\]|\\.)*"|(:\s*)([\w.$]+(?:\s*[*+/\-]\s*[\w.$]+)+)(?=\s*[,}])',
        lambda m: m[0] if not m[1] else m[1] + "null",
        raw,
    )
    return json.loads(raw)


def expand(source, setup=""):
    """Expand only literal arrays, bounded ranges and direct child collections."""
    values = {}
    budget = 300000
    token = re.compile(
        r"\{#each\s+((?:\[(?:(?!\{#each|\{/each\})[\s\S])*?\]|[^\n]*?))\s+as\s+(\w+)(?:,\s*(\w+))?\s*\}|\{/each\}"
    )
    parts = []
    parents = []
    cursor = 0
    for m in token.finditer(source):
        parts.append(source[cursor : m.start()])
        cursor = m.end()
        if m[1]:
            if len(parents) >= 8:
                raise ValueError
            children = []
            parts.append((m, children))
            parents.append(parts)
            parts = children
        elif parents:
            parts = parents.pop()
        else:
            raise ValueError
    if parents:
        raise ValueError
    parts.append(source[cursor:])

    def resolve(name, scope):
        key, *path = name.split(".")
        value = scope.get(key)
        for field in path:
            value = value.get(field) if isinstance(value, dict) else None
        return value

    def collection(expr, scope):
        choice = re.fullmatch(
            r"Array\.from\(\{length:(\w+)===([0-9]{1,3})\?([0-9]{1,3}):([0-9]{1,3})\}\)",
            expr,
        )
        if choice and choice[1] in scope:
            return list(
                range(
                    int(choice[3] if scope[choice[1]] == int(choice[2]) else choice[4])
                )
            )
        if match := re.fullmatch(r"Array\.from\(\{length:\s*([\w.]+)\}\)", expr):
            count = (
                int(match[1])
                if match[1].isdigit() and len(match[1]) < 4
                else resolve(match[1], scope)
            )
            if isinstance(count, int) and 0 <= count <= 500:
                return list(range(count))
            return None
        # A ratio series may select one of two numeric fields at the initial
        # switch position. Accept just this declarative shape, never arbitrary JS.
        series = re.fullmatch(
            r"(\[.*\])\.map\((\w+)=>\(\{\.\.\.\2,(\w+):\((\w+)\?\2\.(\w+):\2\.(\w+)\)/\2\.(\w+)\}\)\)\.sort\(\(a,b\)=>b\.\3-a\.\3\)",
            expr,
        )
        if series:
            raw, _, field, flag, left, right, divisor = series.groups()
            initial = re.search(
                r"\[" + re.escape(flag) + r",\w+\]\s*=\s*DIL\.useState\((true|false)\)",
                setup,
            )
            if not initial:
                raise ValueError
            key = left if initial[1] == "true" else right
            rows = literals(raw)
            if not isinstance(rows, list):
                raise ValueError
            for row in rows:
                if (
                    not isinstance(row, dict)
                    or not all(
                        isinstance(row.get(k), (float, int)) for k in (key, divisor)
                    )
                    or not row[divisor]
                ):
                    raise ValueError
                row[field] = row[key] / row[divisor]
            return sorted(rows, key=lambda row: row[field], reverse=True)
        if expr.startswith("["):
            try:
                return literals(expr)
            except ValueError:
                if re.fullmatch(r"\[[\w.,\s]+\]", expr):
                    return [resolve(k.strip(), scope) for k in expr[1:-1].split(",")]
                raise
        return resolve(expr, scope)

    def visit(items, scope):
        nonlocal budget
        output = []

        def substitute(field):
            nonlocal budget
            if field[1].split(".")[0] not in scope:
                return field[0]
            value = resolve(field[1], scope)
            if field[2] and isinstance(value, (int, float)):
                value = f"{value:.{int(field[3])}f}"
                if ".replace" in field[2]:
                    value = value.replace(".", ",")
            if not isinstance(value, (int, float, str)):
                value = "—"
            slot = f"slot{len(values)}"
            values[slot] = str(value)
            budget -= len(values[slot])
            if budget < 0:
                raise ValueError
            return "{" + slot + "}"

        for part in items:
            budget -= 1
            if budget < 0:
                raise ValueError
            if isinstance(part, str):
                chunk = re.sub(
                    r'\{(\w+(?:\.\w+)*)(\.toFixed\(([0-6])\)(?:\.replace\("\.",","\))?)?\}',
                    substitute,
                    part,
                )
                budget -= len(chunk)
                if budget < 0:
                    raise ValueError
                output.append(chunk)
            else:
                m, children = part
                rows = collection(m[1], scope)
                if not isinstance(rows, list) or len(rows) > 500:
                    raise ValueError
                for index, row in enumerate(rows):
                    local = {**scope, m[2]: row}
                    if m[3]:
                        local[m[3]] = index
                    output.append(visit(children, local))
        return "".join(output)

    return visit(parts, {}), values


def defaults(source, values):
    # Static snapshot of numeric input defaults and simple annual cost comparisons.
    for name, value in re.findall(
        r'\{@body const \[(\w+),\w+\]\s*=\s*DIL.useState\("?([0-9.]{1,15})"?\)\}',
        source,
    ):
        values[name] = value
    for target, base, rate, period in re.findall(
        r"\{@body const (\w+)\s*=\s*\(?Number\((\w+)\)\|\|0\)?(?:\+([\d.]{1,15})\*(\w+))?\}",
        source,
    ):
        if base in values and (not rate or period in values):
            values[target] = float(values[base]) + (
                float(rate) * float(values[period]) if rate else 0
            )
    currency = re.search(r'currency:"([A-Z]{3})"', source)
    unit = currency[1] if currency else ""
    for key, left, right in re.findall(r"\{(fmt\((\w+)(?:-(\w+))?\))\}", source):
        if left in values and (not right or right in values):
            number = float(values[left]) - float(values[right] if right else 0)
            values[key] = (
                f"{number:.2f}".replace(".", ",") + " €"
                if unit == "EUR"
                else f"{number:.2f} {unit}"
            )
    return re.sub(r"^\{@body .*?\}$", "", source, flags=re.M)


_INCOMPLETE = object()


def display_value(values, key):
    value = values.get(key)
    if value is None or value == "—":
        values[_INCOMPLETE] = True
        return "—"
    return str(value)


def rich_text(text, values):
    def field(m):
        choice = re.fullmatch(r'(\w+)===1\?"([^"]*)":"([^"]*)"', m[1])
        if choice and choice[1] in values:
            return choice[2] if values[choice[1]] == "1" else choice[3]
        return display_value(values, m[1])

    text = escape(re.sub(r"\{([^{}\n]+)\}", field, text))

    def link(m):
        label, url = m.groups()
        if url.startswith("sandbox:"):
            return '<span class="missing-attachment">' + label + "</span>"
        return f'<a href="{url}" target="_blank" rel="noopener noreferrer">{label}</a>'

    text = re.sub(r"\[([^\]\n]+)\]\(((?:https?://|sandbox:)[^\s)]+)\)", link, text)
    text = re.sub(r"\*\*([^*\n]+)\*\*", r"<strong>\1</strong>", text)
    return re.sub(r"(?m)^- ", "• ", text.strip()).replace("\n", "<br>")


def icon(attrs):
    match = re.search(r'name="([\w-]+)"', attrs)
    name = match[1] if match else ""
    if name in (
        "check",
        "check-circle",
        "check-circle-filled",
        "x",
        "x-circle",
        "x-circle-filled",
    ):
        yes = name.startswith("check")
        label = tr("yes" if yes else "no")
        return f'<span class="widget-{"yes" if yes else "no"}" role="img" aria-label="{label}" title="{label}">{"✓" if yes else "✕"}</span>'
    return {"lock": "🔒", "play": "▶"}.get(name, "")


def table(source, values):
    rows = []
    for i, body in enumerate(
        re.findall(r"<table-row\b[^>]*>(.*?)</table-row>", source, re.S)
    ):
        cells = []
        for j, (attrs, content) in enumerate(
            re.findall(r"<table-cell\b([^>]*)>(.*?)</table-cell>", body, re.S)
        ):
            tag = "th" if not i or not j else "td"
            scope = ' scope="col"' if not i else ' scope="row"' if not j else ""
            align = ' class="center"' if 'align="center"' in attrs else ""
            parts = re.split(r"(<icon\b[^>]*?/>)", content)
            inner = "".join(
                icon(part) if k % 2 else rich_text(part, values)
                for k, part in enumerate(parts)
            )
            cells.append(f"<{tag}{scope}{align}>{inner}</{tag}>")
        if not cells:
            raise ValueError
        rows.append("<tr>" + "".join(cells) + "</tr>")
    if not rows:
        raise ValueError
    return (
        '<table class="comparison"><thead>'
        + rows[0]
        + "</thead><tbody>"
        + "".join(rows[1:])
        + "</tbody></table>"
    )


def cards(source, values):
    out = []
    stack = []
    cursor = 0

    # Keep emphasis spanning an inline entity together with its surrounding text.
    def entity(match):
        label = attribute(match[1], "value")
        if not label:
            label = tr("product_unavailable")
        slot = f"entity{len(values)}"
        values[slot] = label
        return "{" + slot + "}"

    source = re.sub(r"<Entity\s+([^<>]*?)/>", entity, source)
    for match in TAG.finditer(source):
        out.append(rich_text(source[cursor : match.start()], values))
        cursor = match.end()
        closing, tag, attrs, single = match.groups()
        if closing:
            if not stack or stack.pop() != tag:
                raise ValueError
            out.append("</div>")
        elif tag in CONTAINERS and not single:
            stack.append(tag)
            extra = " three" if tag == "grid" and "columns={3}" in attrs else ""
            out.append(f'<div class="widget-{tag}{extra}">')
        elif tag == "Link" and not single:
            stack.append(tag)
            out.append("<div>")
        elif tag == "svg" and not single:
            stack.append(tag)
            out.append('<div class="widget-score">')
        elif tag == "icon":
            out.append(icon(attrs))
        elif tag in ("Chart", "MapWidgetV2"):
            out.append(data_view(tag, attrs))
        elif tag == "Link":
            label = attribute(attrs, "title")
            url = attribute(attrs, "url")
            if re.fullmatch(r"https?://[^\s<>]+", url):
                out.append(
                    f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">{escape(label or url)}</a>'
                )
            else:
                out.append(escape(label))
        elif tag == "divider":
            out.append("<hr>")
        elif tag == "Entity":
            title = re.search(r'value="([^"]+)"', attrs)
            out.append(escape(title[1]) if title else tr("product_unavailable"))
        elif tag == "AsyncImage" and "query=" in attrs:
            out.append("<small>" + tr("image_unavailable") + "</small>")
        elif tag == "input":
            value = re.search(r"value=\{(\w+)\}", attrs)
            if value:
                out.append(escape(display_value(values, value[1])))
    if any(tag not in ("box", "row", "col") for tag in stack):
        raise ValueError
    out.extend("</div>" for _ in stack)
    markup = "".join(out)
    markup = re.sub(
        r'\*\*(<div(?: class="widget-text")?>)([^<>]*)(</div>)\*\*',
        r"\1<strong>\2</strong>\3",
        markup,
    )
    # A bold phrase may straddle a link or an inline label.
    return re.sub(
        r"\*\*([^*<>]*<a [^>]+>[^<>]*</a>[^*<>]*)\*\*", r"<strong>\1</strong>", markup
    )


def bind_lists(source, setup):
    """Supply named literal arrays to simple loops without evaluating expressions."""
    arrays = {}
    for m in re.finditer(
        r"(?m)^\{@body const (\w+)\s*=\s*(\[.*?\])\s*\}(?=\n(?:\{@body|$)|\Z)",
        setup,
        re.S,
    ):
        arrays[m[1]] = m[2]
    budget = 300000

    def resolve(m):
        nonlocal budget
        if m[1] not in arrays:
            return m[0]
        data = arrays[m[1]]
        budget -= len(data)
        if budget < 0:
            raise ValueError
        return "{#each " + data + " as "

    return re.sub(r"\{#each\s+(\w+)\s+as\s+", resolve, source)


def strip_expressions(source):
    """Isolate nested attribute expressions, including arrows and comparisons."""
    parts = []
    cursor = depth = 0
    quote = None
    escaped = False
    for pos, char in enumerate(source):
        if not depth:
            if char == "{":
                parts.append(source[cursor:pos])
                cursor = pos
                depth = 1
            continue
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
        elif char in "'\"\x60":
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                value = source[cursor : pos + 1]
                parts.append(
                    "{dynamic}"
                    if any(x in value for x in "<>") or "{" in value[1:]
                    else value
                )
                cursor = pos + 1
    if depth:
        raise ValueError
    return "".join(parts) + source[cursor:]


def render(tokens, idx, options, env):
    raw = tokens[idx].content
    try:
        if len(raw) > 100000:
            raise ValueError
        setup = tokens[idx].meta.get("setup", "")
        layout = tokens[idx].meta.get("layout", raw)

        # Declarations can also occur inside a layout, e.g. after its title.
        def collect(m):
            nonlocal setup
            setup += "\n" + m[0]
            return ""

        layout = re.sub(r"(?ms)^\{@body [^\n]*?=\s*\[\n.*?^\]\}$", collect, layout)
        layout = re.sub(r"(?m)^\{@body [^\n]*\}$", collect, layout)
        # Bind literal collections only. Expressions and event handlers are never run.
        layout = bind_lists(layout, setup)
        source, values = expand(layout, setup)
        if "{#each" in source:
            raise ValueError
        if "<Cite " in source:
            env["widget_citations"] = True
        if setup:
            defaults(setup + "\n" + source, values)
        if source.startswith("<table"):
            markup = table(source, values)
        else:
            note = "<small>" + tr("static_widget") + "</small>" if setup else ""
            markup = (
                '<div class="widget">'
                + note
                + cards(strip_expressions(source), values)
                + "</div>"
            )
        if values.get(_INCOMPLETE):
            markup += (
                '<small class="widget-incomplete">'
                + tr("widget_incomplete")
                + "</small>"
            )
        return markup
    except (ValueError, RecursionError, OverflowError):
        return (
            "<details><summary>"
            + tr("widget_unavailable")
            + "</summary><pre>"
            + escape(raw)
            + "</pre></details>"
        )


def code_block(state, startLine, endLine, silent):
    start = state.bMarks[startLine] + state.tShift[startLine]
    if (
        state.env.get("literal_controls")
        or state.is_code_block(startLine)
        or not state.src.startswith("<CodeBlock", start)
    ):
        return False
    opening = state.src[start : state.eMarks[startLine]]
    if not re.fullmatch(r"<CodeBlock(?: [^>]*)?>\s*", opening):
        return False
    for end in range(startLine + 1, endLine):
        if state.src[state.bMarks[end] : state.eMarks[end]].strip() == "</CodeBlock>":
            break
    else:
        end = endLine
    if not silent:
        token = state.push("fence", "code", 0)
        lang = re.search(r'language="([\w+#-]+)"', opening)
        token.info = lang[1] if lang else ""
        token.content = state.getLines(startLine + 1, end, state.blkIndent, True)
        state.line = min(endLine, end + 1)
        token.map = [startLine, state.line]
    return True


INLINE = re.compile(
    r"<(Entity|Link|AsyncImageGroup|AsyncImage|MemoryCite|MessageReaction|PlacesMetadataBar|Rating|MapWidgetV2|Chart|icon|divider|spacer|badge|caption|text|title|underline|escape|list-item|list|label|box|row|col|grid|grid-item|card|WritingBlock|CodeBlock)\b([^<>]*?)(/?)>"
)
CLOSE = re.compile(
    r"</(?:WritingBlock|CodeBlock|list-item|list|row|box|col|card|grid|grid-item|text|title|caption|escape|badge|label|underline)>"
)


def attribute(attrs, key):
    match = re.search(r"\b" + key + r'="((?:[^"\\]|\\.)*)"', attrs)
    return match[1] if match else ""


def data_view(tag, attrs):
    """Show geographic and chart data without fetching map tiles or running scripts."""
    field = "points" if tag == "MapWidgetV2" else "content"
    try:
        raw = attrs.split(field + "={", 1)[1]
        data = json.JSONDecoder().raw_decode(raw)[0]
        if tag == "MapWidgetV2":
            labels = [
                " · ".join(
                    escape(str(item[k])) for k in ("name", "address") if item.get(k)
                )
                for item in data
                if isinstance(item, dict)
            ]
            if any(labels):
                return (
                    '<span class="place-list">'
                    + "".join("<span>" + x + "</span>" for x in labels if x)
                    + "</span>"
                )
        elif isinstance(data, dict):
            rows = [r for r in data.get("data", []) if isinstance(r, dict)]
            if rows:
                keys = list(dict.fromkeys(k for row in rows for k in row))
                if len(keys) * len(rows) <= 10000:
                    return (
                        '<span class="chart-data" role="table">'
                        + "".join(
                            '<span role="row">'
                            + "".join(
                                '<span role="cell">'
                                + escape(str(row.get(k, "")))
                                + "</span>"
                                for k in keys
                            )
                            + "</span>"
                            for row in [dict(zip(keys, keys, strict=True)), *rows]
                        )
                        + "</span>"
                    )
    except (ValueError, TypeError, IndexError, RecursionError):
        pass
    return '<span class="citation">' + tr("preview_unavailable") + "</span>"


def inline(state, silent):
    if (
        state.src.startswith("{#each", state.pos)
        and state.pos + 6 < state.posMax
        and state.src[state.pos + 6].isupper()
    ):
        # Truncated directive immediately followed by prose.
        state.pos += 6
        return True
    if state.src.startswith("::browser-complete{", state.pos):
        directive = re.compile(r"::browser-complete\{[^}\n]+\}").match(
            state.src, state.pos, state.posMax
        )
        if directive:
            if not silent:
                title = attribute(directive[0], "title")
                state.push("text", "", 0).content = title or tr("preview_unavailable")
            state.pos = directive.end()
            return True
    if state.src[state.pos] != "<":
        return False
    match = INLINE.match(state.src, state.pos, state.posMax)
    if not match:
        end = CLOSE.match(state.src, state.pos, state.posMax)
        if end:
            state.pos = end.end()
            return True
        return False
    tag, attrs, single = match.groups()
    end = match.end()
    label = ""
    if not single and tag in (
        "Link",
        "Entity",
        "badge",
        "text",
        "title",
        "caption",
        "underline",
        "escape",
        "label",
    ):
        closing = f"</{tag}>"
        at = state.src.find(closing, end, state.posMax)
        if at >= 0 and "<" not in state.src[end:at]:
            label = state.src[end:at]
            end = at + len(closing)
    if not silent:
        label = label or attribute(attrs, "value") or attribute(attrs, "title")
        result = re.sub(r"\*\*([^*\n]+)\*\*", r"<strong>\1</strong>", escape(label))
        if tag == "Link":
            url = attribute(attrs, "url")
            if re.fullmatch(r"https?://[^\s<>]+", url) and not state.linkLevel:
                result = f'<a target="_blank" rel="noopener noreferrer" href="{escape(url)}">{result or escape(url)}</a>'
            elif not label:
                result = escape(tr("source_unavailable"))
        elif tag == "Entity" and not label:
            result = tr("preview_unavailable")
        elif tag in ("MapWidgetV2", "Chart"):
            result = data_view(tag, attrs)
        elif tag == "MessageReaction":
            result = escape(attribute(attrs, "emoji"))
        elif tag in ("AsyncImage", "AsyncImageGroup"):
            result = '<span class="citation">' + tr("image_unavailable") + "</span>"
        elif tag == "MemoryCite":
            result = '<span class="citation">' + tr("memory_reference") + "</span>"
        elif tag == "icon":
            result = icon(attrs)
        elif tag == "divider":
            result = " · "
        elif tag == "badge":
            result = '<span class="citation">' + result + "</span>"
        if result:
            state.push("html_inline", "", 0).content = result
    state.pos = end
    return True
