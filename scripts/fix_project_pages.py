#!/usr/bin/env python3
"""
Fix the heading audit warnings on Hugo project pages.

For each file:
    - removes the first '# Title' H1 in the content (the template shows the
      front matter title as the page H1)
    - removes hand-written 'Table of Contents' blocks (a bold label followed
      by a list of anchor links); Hugo generates the TOC
    - sets 'toc: true' in the front matter

Dry run by default. Line endings, encoding and BOM are preserved.

Usage:
    python fix_project_pages.py <file> [<file> ...]           # preview
    python fix_project_pages.py <file> [<file> ...] --apply   # write
"""
import argparse
import re
import sys
from pathlib import Path

FENCE = re.compile(r"^\s*(```|~~~)")
H1 = re.compile(r"^#\s+\S")
TOC_LABEL = re.compile(
    r"^\s*(\*\*|__)\s*(table of contents|contents|toc)\s*:?\s*(\*\*|__)\s*:?\s*$", re.I)
TOC_ITEM = re.compile(r"^\s*(\d+[.)]|[-*+])\s+\[[^\]]*\]\(#[^)]*\)\s*$")
TOC_KEY = re.compile(r"^(\s*toc\s*[:=]\s*)(.*?)(\s*)$", re.I)


def eol_of(line):
    if line.endswith("\r\n"):
        return "\r\n"
    if line.endswith("\n"):
        return "\n"
    return ""


def is_blank(line):
    return line.strip() == ""


def front_matter_end(lines):
    """Index of the closing front matter delimiter, or None."""
    if not lines:
        return None
    first = lines[0].strip()
    if first not in ("---", "+++"):
        return None
    for i in range(1, len(lines)):
        if lines[i].strip() == first:
            return i
    return None


def fix(lines):
    """Return (new_lines, report) for one file."""
    report = []
    fm_end = front_matter_end(lines)
    if fm_end is None:
        return lines, ["no front matter found; file skipped"]
    delim = lines[0].strip()
    eol = eol_of(lines[0]) or "\n"

    # ---- body: find the first H1 and every manual TOC block ----
    remove = set()
    in_fence = False
    h1_done = False
    i = fm_end + 1
    while i < len(lines):
        line = lines[i]
        if FENCE.match(line):
            in_fence = not in_fence
            i += 1
            continue
        if in_fence:
            i += 1
            continue

        if not h1_done and H1.match(line):
            remove.add(i)
            report.append(f"remove H1        L{i + 1}: {line.strip()[:70]}")
            if i + 1 < len(lines) and is_blank(lines[i + 1]):
                remove.add(i + 1)
            h1_done = True
            i += 1
            continue

        if TOC_LABEL.match(line):
            j = i + 1
            items = 0
            last_item = None
            while j < len(lines):
                if TOC_ITEM.match(lines[j]):
                    items += 1
                    last_item = j
                elif not is_blank(lines[j]):
                    break
                j += 1
            if items == 0:
                report.append(f"skip TOC label   L{i + 1}: no anchor list follows, left in place")
                i += 1
                continue
            end = last_item
            # take one trailing blank line with the block
            if end + 1 < len(lines) and is_blank(lines[end + 1]):
                end += 1
            remove.update(range(i, end + 1))
            report.append(f"remove TOC block L{i + 1}-L{end + 1}: {items} entries")
            i = end + 1
            continue
        i += 1

    if in_fence:
        report.append("warning: unclosed code fence; check the file by hand")

    # ---- front matter: toc true ----
    new = []
    toc_set = False
    for idx, line in enumerate(lines):
        if idx in remove:
            continue
        if 0 < idx < fm_end and not toc_set:
            m = TOC_KEY.match(line.rstrip("\r\n"))
            if m:
                if m.group(2).strip().lower() != "true":
                    new.append(f"{m.group(1)}true{eol_of(line)}")
                    report.append(f"set toc          L{idx + 1}: {line.strip()} -> toc true")
                else:
                    new.append(line)
                    report.append("toc already true")
                toc_set = True
                continue
        if idx == fm_end and not toc_set:
            sep = ": " if delim == "---" else " = "
            new.append(f"toc{sep}true{eol}")
            report.append(f"add toc          before L{idx + 1}: toc{sep}true")
            toc_set = True
        new.append(line)

    if not h1_done:
        report.append("no H1 found")
    return new, report


def main():
    ap = argparse.ArgumentParser(description="Fix H1, manual TOC and toc flag on Hugo pages")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--apply", action="store_true", help="write the changes (default is a dry run)")
    a = ap.parse_args()

    failed = False
    for name in a.files:
        path = Path(name)
        if not path.is_file():
            print(f"[missing] {name}")
            failed = True
            continue
        raw = path.read_bytes()
        bom = raw.startswith(b"\xef\xbb\xbf")
        text = raw.decode("utf-8-sig")
        lines = text.splitlines(keepends=True)
        new, report = fix(lines)

        print(f"\n{path}")
        for r in report:
            print(f"  {r}")
        print(f"  lines: {len(lines)} -> {len(new)}")

        if new == lines:
            print("  no change")
            continue
        if a.apply:
            data = "".join(new).encode("utf-8")
            path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + data)
            print("  written")
        else:
            print("  dry run, nothing written (add --apply)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
