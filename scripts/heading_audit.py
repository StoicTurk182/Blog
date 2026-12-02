#!/usr/bin/env python3
"""
Heading audit for Hugo content (read-only).

Parses each Markdown file with a CommonMark parser (markdown-it-py), so code
fences, setext headings and HTML blocks are handled the way Goldmark handles
them, then checks the heading outline against the site rules.

Usage:
    python heading_audit.py <content_dir> [--json out.json]
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml
from markdown_it import MarkdownIt

MD = MarkdownIt("commonmark").enable("table").enable("strikethrough")

SERIES = re.compile(
    r"^(part|step|phase|stage|section|lab|module|chapter|exercise|task|option|"
    r"method|scenario|day|appendix|test|check|fix|stage)\s+([0-9]+|[a-z])\b[:.\s-]?",
    re.I,
)
NUMBERED = re.compile(r"^([0-9]+)[.)]\s")
NO_SPACE = re.compile(r"^(#{2,6}[^#\s]|#[A-Z][a-z])")
MANUAL_TOC = re.compile(r"^\s*(table of contents|contents|toc)\s*:?\s*$", re.I)
REFERENCES = re.compile(r"\b(references|sources|further reading)\b", re.I)
TOC_LAYOUTS = {None, "", "professional"}  # posts + projects render .TableOfContents


def split_front_matter(text):
    lines = text.splitlines(keepends=True)
    if not lines:
        return {}, "", 0
    first = lines[0].strip()
    if first in ("---", "+++"):
        for i in range(1, len(lines)):
            if lines[i].strip() == first:
                raw = "".join(lines[1:i])
                fm = {}
                try:
                    if first == "---":
                        fm = yaml.safe_load(raw) or {}
                    else:
                        import tomllib
                        fm = tomllib.loads(raw)
                except Exception as e:  # noqa: BLE001
                    fm = {"_error": str(e)}
                return fm, "".join(lines[i + 1:]), i + 1
    return {}, text, 0


def slug(s):
    s = s.lower()
    s = re.sub(r"[^\w\- ]", "", s)
    return re.sub(r"\s", "-", s.strip())


SC_OPEN = re.compile(r"^\s*\{\{<\s*([a-zA-Z0-9_-]+)(?![^>]*/\s*>\}\})[^>]*>\}\}\s*$")


def blank_shortcode_inner(body):
    """Blank the inner lines of {{< name >}}...{{< /name >}} blocks.

    {{< >}} shortcodes receive their inner content raw (codemirror.html
    escapes it into a textarea), so Goldmark never sees it as Markdown and
    its # lines are not headings. Line count is kept for line numbers.
    {{% %}} shortcodes are left alone: their inner content is Markdown.
    """
    lines = body.split("\n")
    out, i = [], 0
    while i < len(lines):
        m = SC_OPEN.match(lines[i])
        if m:
            close = re.compile(r"^\s*\{\{<\s*/\s*" + re.escape(m.group(1)) + r"\s*>\}\}\s*$")
            j = next((k for k in range(i + 1, len(lines)) if close.match(lines[k])), None)
            if j is not None:
                out.append("")
                out.extend("" for _ in range(i + 1, j))
                out.append("")
                i = j + 1
                continue
        out.append(lines[i])
        i += 1
    return "\n".join(out)


def audit_file(path, root):
    text = path.read_text(encoding="utf-8")
    fm, body, offset = split_front_matter(text)
    body = blank_shortcode_inner(body)
    tokens = MD.parse(body)
    bold_lines = []
    section = path.relative_to(root).parts[0] if len(path.relative_to(root).parts) > 1 else "root"
    layout = fm.get("layout")
    toc_on = bool(fm.get("toc"))
    renders_toc = section in ("posts", "projects") and layout in TOC_LAYOUTS
    title = str(fm.get("title", ""))

    headings = []
    code_lines = set()
    findings = []

    def add(sev, rule, line, msg):
        findings.append({"severity": sev, "rule": rule, "line": line, "message": msg})

    for i, tok in enumerate(tokens):
        if tok.type in ("fence", "code_block") and tok.map:
            code_lines.update(range(tok.map[0], tok.map[1]))
        if tok.type in ("html_block",) and tok.content and re.search(r"<h[1-6][\s>]", tok.content, re.I):
            add("info", "raw-html-heading", tok.map[0] + 1 + offset,
                "Raw HTML heading tag; not included in the generated TOC")
        if tok.type == "heading_open":
            level = int(tok.tag[1])
            inline = tokens[i + 1]
            txt = inline.content.strip()
            setext = tok.markup in ("=", "-")
            # next block token after heading_close
            nxt = tokens[i + 3].type if i + 3 < len(tokens) else None
            headings.append({
                "level": level, "text": txt, "line": tok.map[0] + 1 + offset,
                "setext": setext, "underlined": nxt == "hr",
            })
        if tok.type == "paragraph_open" and tok.map:
            inline = tokens[i + 1]
            content = inline.content.strip()
            first_line = content.splitlines()[0] if content else ""
            if NO_SPACE.match(first_line):
                add("error", "heading-no-space", tok.map[0] + 1 + offset,
                    f"'{first_line[:60]}' renders as text, not a heading (no space after #)")
            m = re.fullmatch(r"\*\*(.+?)\*\*:?", content) or re.fullmatch(r"__(.+?)__:?", content)
            if m and "\n" not in content:
                inner = m.group(1).strip()
                if MANUAL_TOC.match(inner):
                    add("warning", "manual-toc", tok.map[0] + 1 + offset,
                        f"Manual '{inner}' block in content; Hugo already generates the TOC")
                elif len(inner) <= 60 and not inner.endswith((".", ">")) and ">" not in inner:
                    bold_lines.append((tok.map[0] + 1 + offset, inner))

    # ---------- outline checks ----------
    h1s = [h for h in headings if h["level"] == 1]
    sub = [h for h in headings if h["level"] >= 2]

    # A "# Title" that opens the content is dropped by single.html and
    # tools-single.html (replaceRE on .Content), so it is only informational.
    first_block = next((t for t in tokens if t.type.endswith("_open") or t.type in ("fence", "code_block", "hr", "html_block")), None)
    leading_h1 = bool(h1s) and first_block is not None and first_block.type == "heading_open" \
        and first_block.tag == "h1" and h1s[0]["line"] == first_block.map[0] + 1 + offset
    if h1s and leading_h1 and section in ("posts", "tools"):
        add("info", "leading-h1", h1s[0]["line"],
            "Content starts with '# Title'; dropped by the template, so the page keeps one H1")
    elif h1s:
        add("warning", "content-h1", h1s[0]["line"],
            f"{len(h1s)} H1 in content that the template does not drop; the page has {len(h1s) + 1} H1 elements")
    if h1s:
        if len(h1s) > 1:
            for h in h1s[1:]:
                add("error", "extra-h1", h["line"],
                    f"Additional H1 '{h['text'][:60]}' mid-document; sections under it lose their H1 parent")
        if h1s[0] is not headings[0]:
            add("warning", "h1-not-first", h1s[0]["line"], "H1 is not the first heading")
        if title and slug(h1s[0]["text"]) != slug(title):
            add("info", "h1-title-mismatch", h1s[0]["line"],
                f"H1 '{h1s[0]['text'][:60]}' differs from front matter title '{title[:60]}'")

    prev = 1  # the layout's title is the H1
    for h in headings:
        if h["setext"]:
            add("error", "setext-heading", h["line"],
                f"'{h['text'][:60]}' became an H{h['level']} because the next line is "
                f"{'===' if h['level'] == 1 else '---'} (setext heading); likely meant as text + rule")
        if not h["text"]:
            add("error", "empty-heading", h["line"], "Empty heading")
        if h["level"] >= 2 and h["level"] > prev + 1:
            add("error", "level-skip", h["line"],
                f"H{prev} -> H{h['level']} skips a level ('{h['text'][:60]}'); "
                f"the TOC gets an empty entry")
        if h["level"] == 6:
            add("warning", "h6", h["line"], f"H6 '{h['text'][:60]}' is below endLevel 5, not in the TOC")
        prev = h["level"]

    # sibling series consistency: Part 7 (H2) followed by Part 8 (H3) is one
    # sequence split across two levels. A series restarting at 1 under a new
    # parent is allowed to sit at a different level.
    def seq_key(text):
        m = SERIES.match(text)
        if m:
            v = m.group(2).lower()
            return m.group(1).lower(), int(v) if v.isdigit() else ord(v) - 96
        m = NUMBERED.match(text)
        if m:
            return "numbered", int(m.group(1))
        return None

    last = {}
    for h in sub:
        k = seq_key(h["text"])
        if not k:
            continue
        name, num = k
        if name in last:
            p = last[name]
            if num == p["num"] + 1 and h["level"] != p["level"]:
                add("error", "series-level", h["line"],
                    f"'{h['text'][:60]}' is H{h['level']} but '{p['text'][:40]}' before it is "
                    f"H{p['level']}; the TOC {'nests it under' if h['level'] > p['level'] else 'lifts it above'} the previous one")
        last[name] = {"num": num, "level": h["level"], "text": h["text"]}

    # bold paragraphs that look like headings: one summary per file
    if bold_lines:
        series_like = [(ln, t) for ln, t in bold_lines if SERIES.match(t) or NUMBERED.match(t)]
        if series_like:
            ex = "; ".join(f"L{ln} '{t[:40]}'" for ln, t in series_like[:4])
            add("warning", "bold-series", series_like[0][0],
                f"{len(series_like)} bold lines named like sections (Part/Step/Option N) are not headings, "
                f"so they are missing from the TOC: {ex}")
        add("info", "bold-as-heading", bold_lines[0][0],
            f"{len(bold_lines)} short bold-only lines used as labels (not in the TOC)")

    # duplicates
    seen = Counter(slug(h["text"]) for h in sub if h["text"])
    for s, n in seen.items():
        if n > 1:
            first = next(h for h in sub if slug(h["text"]) == s)
            add("info", "duplicate-heading", first["line"],
                f"'{first['text'][:60]}' appears {n} times; Hugo suffixes the anchors (-1, -2)")

    # underline convention (add_heading_underlines.py)
    missing = [h for h in sub if not h["setext"] and not h["underlined"]]
    if sub and missing:
        add("info", "no-underline", missing[0]["line"],
            f"{len(missing)} of {len(sub)} H2+ headings have no '---' rule under them "
            f"(first: '{missing[0]['text'][:50]}')")

    toc_entries = [h for h in sub if 2 <= h["level"] <= 5]
    if renders_toc and toc_on and not toc_entries:
        add("warning", "empty-toc", 1, "toc: true but no H2-H5 headings; the TOC box renders empty")
    if renders_toc and not toc_on and len(toc_entries) >= 4:
        add("info", "toc-off", 1, f"toc not enabled but {len(toc_entries)} H2-H5 headings")
    if section in ("posts", "projects") and sub and not any(REFERENCES.search(h["text"]) for h in sub):
        add("info", "no-references", 1, "No References / Sources section")

    return {
        "file": str(path.relative_to(root.parent)).replace("\\", "/"),
        "section": section, "layout": layout, "toc": toc_on, "renders_toc": renders_toc,
        "title": title, "draft": bool(fm.get("draft")),
        "headings": headings, "findings": sorted(findings, key=lambda f: f["line"]),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("content_dir")
    ap.add_argument("--json")
    a = ap.parse_args()
    root = Path(a.content_dir)
    files = sorted(p for p in root.rglob("*")
                   if p.is_file() and p.suffix.lower() in (".md", ".markdown"))
    results = [audit_file(p, root) for p in files]
    if a.json:
        Path(a.json).write_text(json.dumps(results, indent=1), encoding="utf-8")
    sev = Counter(f["severity"] for r in results for f in r["findings"])
    rules = Counter((f["severity"], f["rule"]) for r in results for f in r["findings"])
    print(f"files: {len(results)}  " + "  ".join(f"{k}: {v}" for k, v in sev.items()))
    for (s, r), n in sorted(rules.items()):
        print(f"  {s:7} {r:20} {n}")


if __name__ == "__main__":
    sys.exit(main())
