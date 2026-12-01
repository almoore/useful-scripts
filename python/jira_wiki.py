"""Jira wiki markup -> HTML.

Jira's rich-text comment editor formats pasted HTML but shows pasted wiki
markup as literal text, so a draft written as `h4.` / `*bold*` / `{{code}}`
needs converting before it goes on the clipboard. Markdown renderers cannot do
this: `h4.` means nothing to them and `*bold*` is italic, not bold.

Covers the subset that actually turns up in drafts: headings, bold, italic,
monospace, strikethrough, inline and block code, noformat, tables, bullet and
numbered lists (two levels), links, blockquotes and horizontal rules.
"""

import html as _html
import re

__all__ = ["render", "to_plain"]

_HEADING = re.compile(r"^h([1-6])\.\s+(.*)$")
_CODE_OPEN = re.compile(r"^\{(code|noformat)(?::([^}]*))?\}\s*$")
_CODE_CLOSE = re.compile(r"^\{(code|noformat)\}\s*$")
_TABLE_HEAD = re.compile(r"^\s*\|\|(.+)\|\|\s*$")
_TABLE_ROW = re.compile(r"^\s*\|(.+)\|\s*$")
_LIST = re.compile(r"^([*#]{1,2})\s+(.*)$")
_RULE = re.compile(r"^-{4,}\s*$")
_QUOTE = re.compile(r"^bq\.\s+(.*)$")


def _inline(text):
    """Inline markup. Escapes first, so markup cannot inject tags."""
    out = _html.escape(text)
    # {{monospace}} before anything else so its contents stay literal
    out = re.sub(r"\{\{(.+?)\}\}", lambda m: "<code>%s</code>" % m.group(1), out)
    # [label|url] and bare [url]
    out = re.sub(r"\[([^\]|]+)\|([^\]]+)\]", r'<a href="\2">\1</a>', out)
    out = re.sub(r"\[(https?://[^\]]+)\]", r'<a href="\1">\1</a>', out)
    out = re.sub(r"(?<![\w*])\*([^*\n]+?)\*(?![\w*])", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<![\w_])_([^_\n]+?)_(?![\w_])", r"<em>\1</em>", out)
    out = re.sub(r"(?<![\w-])-([^-\n]+?)-(?![\w-])", r"<del>\1</del>", out)
    return out


def _cells(row, tag):
    sep = "||" if tag == "th" else "|"
    parts = [c.strip() for c in row.split(sep)]
    return "".join("<%s>%s</%s>" % (tag, _inline(c), tag) for c in parts)


def render(src):
    """Return an HTML fragment wrapped in a styled div."""
    lines = src.replace("\r\n", "\n").split("\n")
    out, stack, in_table, i = [], [], False, 0
    # stack entries are (kind, nested_inside_li) so a sublist closes its parent <li>
    def _close_one():
        kind, inside_li = stack.pop()
        out.append("</ul>" if kind == "*" else "</ol>")
        if inside_li:
            out.append("</li>")

    def close_lists():
        while stack:
            _close_one()

    def close_table():
        nonlocal in_table
        if in_table:
            out.append("</tbody></table>")
            in_table = False

    while i < len(lines):
        line = lines[i].rstrip()

        m = _CODE_OPEN.match(line)
        if m and not _CODE_CLOSE.match(line):
            close_lists(); close_table()
            lang = (m.group(2) or "").split("|")[0].strip()
            body, i = [], i + 1
            while i < len(lines) and not _CODE_CLOSE.match(lines[i].rstrip()):
                body.append(lines[i]); i += 1
            cls = ' class="language-%s"' % lang if lang else ""
            out.append("<pre><code%s>%s</code></pre>" % (cls, _html.escape("\n".join(body))))
            i += 1
            continue

        if not line.strip():
            close_lists(); close_table(); i += 1; continue

        if _RULE.match(line):
            close_lists(); close_table(); out.append("<hr/>"); i += 1; continue

        m = _HEADING.match(line)
        if m:
            close_lists(); close_table()
            out.append("<h%s>%s</h%s>" % (m.group(1), _inline(m.group(2)), m.group(1)))
            i += 1; continue

        m = _QUOTE.match(line)
        if m:
            close_lists(); close_table()
            out.append("<blockquote><p>%s</p></blockquote>" % _inline(m.group(1)))
            i += 1; continue

        m = _TABLE_HEAD.match(line)
        if m:
            close_lists()
            if not in_table:
                out.append('<table border="1" cellpadding="6" cellspacing="0">'); in_table = True
                out.append("<thead>")
                out.append("<tr>%s</tr>" % _cells(m.group(1), "th"))
                out.append("</thead><tbody>")
            else:
                out.append("<tr>%s</tr>" % _cells(m.group(1), "th"))
            i += 1; continue

        m = _TABLE_ROW.match(line)
        if m and in_table:
            out.append("<tr>%s</tr>" % _cells(m.group(1), "td"))
            i += 1; continue

        m = _LIST.match(line)
        if m:
            close_table()
            marks, text = m.group(1), m.group(2)
            depth, kind = len(marks), marks[-1]
            while len(stack) > depth:
                _close_one()
            while len(stack) < depth:
                # a deeper level belongs inside the previous <li>, not beside it
                inside_li = bool(out) and out[-1].endswith("</li>")
                if inside_li:
                    out[-1] = out[-1][: -len("</li>")]
                out.append("<ul>" if kind == "*" else "<ol>")
                stack.append((kind, inside_li))
            if stack and stack[-1][0] != kind:
                inside_li = stack[-1][1]
                _close_one()
                if inside_li:
                    out.append("<li>")
                    stack.append((kind, False))
                    out.append("<ul>" if kind == "*" else "<ol>")
                    stack[-1] = (kind, True)
                else:
                    out.append("<ul>" if kind == "*" else "<ol>")
                    stack.append((kind, False))
            out.append("<li>%s</li>" % _inline(text))
            i += 1; continue

        close_lists(); close_table()
        out.append("<p>%s</p>" % _inline(line))
        i += 1

    close_lists(); close_table()
    return ('<div style="font-family:-apple-system,Segoe UI,Helvetica,sans-serif;'
            'font-size:14px;line-height:1.5">%s</div>' % "\n".join(out))


def to_plain(src):
    """Strip wiki markers for the plain-text clipboard flavor."""
    out = src
    out = re.sub(r"^h[1-6]\.\s+", "", out, flags=re.M)
    out = re.sub(r"^bq\.\s+", "", out, flags=re.M)
    out = re.sub(r"^\{(code|noformat)(?::[^}]*)?\}\s*$", "", out, flags=re.M)
    out = re.sub(r"\{\{(.+?)\}\}", r"\1", out)
    out = re.sub(r"\[([^\]|]+)\|([^\]]+)\]", r"\1 (\2)", out)
    out = re.sub(r"(?<![\w*])\*([^*\n]+?)\*(?![\w*])", r"\1", out)
    out = re.sub(r"(?<![\w_])_([^_\n]+?)_(?![\w_])", r"\1", out)
    return out
