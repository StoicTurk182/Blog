# Blog Scripts

Maintenance scripts for the Hugo blog at blog.ajolnet.com. Run them from the repository root against `content\`, never the root itself, so `themes\`, `node_modules\` and `public\` are not touched.

**Table of Contents**

1. [heading_audit.py](#heading_auditpy)
	1. [Requirements](#requirements)
	2. [Usage](#usage)
	3. [Reading the Output](#reading-the-output)
	4. [Rules Checked](#rules-checked)
	5. [Workflow](#workflow)
2. [Related: add_heading_underlines.py](#related-add_heading_underlinespy)
3. [References](#references)

## heading_audit.py
---

Read-only audit of the heading structure in every Markdown file under `content\`. It parses each file with a CommonMark parser, so code fences, setext headings and HTML blocks are read the way Hugo's Goldmark renderer reads them, then checks the heading outline against the site rules.

It was written to find the causes of table of contents problems: sections nested under the wrong parent (pfSense lab, Part 8 under Part 7), empty TOC entries from skipped heading levels, and pages with more than one H1.

The only file it writes is the JSON report, and only when `--json` is given.

### Requirements
---

- Python 3.11 or later (uses `tomllib`)
- PyYAML and markdown-it-py

```powershell
python -m pip install PyYAML markdown-it-py
```

If you use a virtual environment, call that environment's `python.exe` for both the install and the run.

### Usage
---

```powershell
python .\scripts\heading_audit.py .\content
python .\scripts\heading_audit.py .\content --json .\heading-audit.json
```

| Argument | Required | Purpose |
|----------|----------|---------|
| `content_dir` | Yes | Folder to audit, normally `.\content` |
| `--json` | No | Path to write every finding with its file and line number |

Keep the JSON out of Git:

```powershell
Add-Content .\.gitignore 'heading-audit.json'
```

### Reading the Output
---

The console shows totals by severity, then a count per rule. Example from a single test file:

```text
files: 1  info: 2
  info    no-references        1
  info    no-underline         1
```

| Severity | Meaning |
|----------|---------|
| error | Breaks the rendered page or TOC; fix it |
| warning | Probably wrong; check it |
| info | Style or convention note; fix if wanted |

To list the errors and warnings with file and line from the JSON:

```powershell
(Get-Content .\heading-audit.json -Raw | ConvertFrom-Json) | ForEach-Object {
    $f = $_.file
    $_.findings | Where-Object severity -ne 'info' | ForEach-Object {
        '{0}:{1} [{2}] {3}' -f $f, $_.line, $_.rule, $_.message
    }
}
```

### Rules Checked
---

| Rule | Severity | What it catches |
|------|----------|-----------------|
| `level-skip` | error | H2 straight to H4; Hugo inserts an empty TOC entry for the missing level |
| `series-level` | error | Part 7 at H2 followed by Part 8 at H3; the TOC nests one under the other |
| `extra-h1` | error | A second H1 mid-document |
| `setext-heading` | error | A text line directly above `---` or `===`, which becomes a heading |
| `heading-no-space` | error | `##Heading` with no space renders as text |
| `empty-heading` | error | Heading with no text |
| `content-h1` | warning | H1 in content that the template does not drop |
| `h1-not-first` | warning | H1 appears after other headings |
| `h6` | warning | H6 is below the TOC `endLevel` of 5 |
| `bold-series` | warning | Bold lines named like sections (Step 1, Part 2) that are missing from the TOC |
| `manual-toc` | warning | A hand-written contents block; Hugo already generates one |
| `empty-toc` | warning | `toc: true` with no H2 to H5 headings |
| `leading-h1` | info | Content opens with `# Title`; the template drops it |
| `h1-title-mismatch` | info | H1 differs from the front matter `title` |
| `no-underline` | info | H2+ headings without the `---` rule (site convention) |
| `duplicate-heading` | info | Same heading text twice; Hugo suffixes the anchors |
| `bold-as-heading` | info | Short bold-only lines used as labels |
| `raw-html-heading` | info | `<h2>` tags in raw HTML, not included in the TOC |
| `toc-off` | info | Four or more headings but `toc` not enabled |
| `no-references` | info | Post or project with no References or Sources section |

Notes:

- Inner content of `{{< name >}}...{{< /name >}}` shortcodes (for example `codemirror`) is skipped, because Goldmark never renders it as Markdown. `{{% %}}` shortcodes are still checked.
- `#` comment lines inside fenced code blocks are not counted as headings.

### Workflow
---

1. Run the audit with `--json`.
2. Fix the errors first, then the warnings, using the file and line numbers from the JSON.
3. Check the affected pages on `hugo server --disableFastRender`, looking at the TOC.
4. Re-run the audit until it reports no errors or warnings.
5. Commit and deploy.

## Related: add_heading_underlines.py
---

Adds the `---` rule under H2+ headings, which is the convention the `no-underline` rule checks. It writes to files, so preview first:

```powershell
python .\add_heading_underlines.py .\content --dry-run
python .\add_heading_underlines.py .\content
```

It skips fenced code blocks and the `themes`, `node_modules`, `public`, `resources`, `.git` and `.obsidian` folders, but not shortcode blocks. Check the diff on any post that uses `{{< codemirror >}}` before committing.

## References
---

- markdown-it-py: https://markdown-it-py.readthedocs.io/
- PyYAML: https://pypi.org/project/PyYAML/
- Python `tomllib`: https://docs.python.org/3/library/tomllib.html
- CommonMark spec 0.31.2, ATX and setext headings: https://spec.commonmark.org/0.31.2/#atx-headings
- Hugo, table of contents configuration: https://gohugo.io/configuration/markup/#table-of-contents
- MDN, heading elements (one H1, no skipped levels): https://developer.mozilla.org/en-US/docs/Web/HTML/Element/Heading_Elements
- PowerShell `ConvertFrom-Json`: https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/convertfrom-json
