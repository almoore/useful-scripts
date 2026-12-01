#!/usr/bin/env python3
"""Render Markdown or Jira wiki markup to HTML and put it on the macOS clipboard.

Chat apps like Microsoft Teams format pasted HTML but show pasted Markdown as
raw text. This does what copying from an editor's Markdown preview does: the
clipboard gets an HTML flavor (used by Teams, Outlook, Confluence, Docs) plus a
plain-text flavor with the original Markdown as a fallback.

Supports tables, fenced code blocks and nested lists.

Jira's comment editor has the same problem but a different input language:
drafts there are wiki markup (`h4.`, `*bold*`, `{{code}}`, `||tables||`), which
a Markdown renderer mangles. Pass --wiki, or invoke as `jira2clip`, for that.

Usage:
    md_to_clipboard.py draft.md              # copy rendered draft.md
    cat draft.md | md_to_clipboard.py        # read from stdin
    md_to_clipboard.py draft.md --html       # print the HTML instead of copying
    md_to_clipboard.py --wiki draft.txt      # treat input as Jira wiki markup
    jira2clip draft.txt                      # same, via the symlinked name

Requires: markdown (pip install markdown); macOS (uses osascript)
"""

import argparse
import os
import subprocess
import sys

import jira_wiki
import markdown


def render(md_text):
    body = markdown.markdown(md_text, extensions=["tables", "fenced_code", "sane_lists"])
    return f'<html><head><meta charset="utf-8"></head><body>{body}</body></html>'


def copy_to_clipboard(html, plain):
    # AppleScript record sets both clipboard flavors at once; HTML goes in as hex
    # so no quoting of the markup is needed.
    escaped = plain.replace("\\", "\\\\").replace('"', '\\"')
    script = (
        f'set the clipboard to {{«class HTML»:«data HTML{html.encode("utf-8").hex()}», '
        f'string:"{escaped}"}}'
    )
    subprocess.run(["osascript", "-e", script], check=True)


def main():
    # Invoked as jira2clip, default to wiki markup; --markdown still overrides.
    wiki_default = "jira" in os.path.basename(sys.argv[0]).lower()

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", nargs="?", help="input file (default: stdin)")
    parser.add_argument("--html", action="store_true", help="print the HTML instead of copying")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--wiki", dest="wiki", action="store_true", default=wiki_default,
                      help="treat input as Jira wiki markup")
    mode.add_argument("--markdown", dest="wiki", action="store_false",
                      help="treat input as Markdown (default unless invoked as jira2clip)")
    args = parser.parse_args()

    if args.file and args.file != "-":
        with open(args.file, encoding="utf-8") as f:
            md_text = f.read()
    else:
        md_text = sys.stdin.read()

    if args.wiki:
        html = jira_wiki.render(md_text)
        plain = jira_wiki.to_plain(md_text)
    else:
        html = render(md_text)
        plain = md_text

    if args.html:
        print(html)
        return

    copy_to_clipboard(html, plain)
    kind = "Jira wiki" if args.wiki else "Markdown"
    print(f"Copied {len(html)} bytes of HTML ({kind}) to the clipboard", file=sys.stderr)


if __name__ == "__main__":
    main()
