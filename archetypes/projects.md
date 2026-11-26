---
title: "{{ replace .File.ContentBaseName "-" " " | title }}"
date: {{ .Date | time.Format "2006-01-02" }}
draft: true
author: "Andrew Jones"
description: "One or two sentences on what this project is. Shown to search engines and in site search."
category: "SysOps"
status: "Active"
weight: 100
thumbnail: "/images/posts/CHANGE-ME.png"
tags: []
toc: false
links:
  - label: "GitHub - IT-Scripts Repository"
    url: "https://github.com/StoicTurk182/IT-Scripts"
---

<!--
  Project front matter standard (see DOCS/unified-image-handling_site_layout_changes.md, sections 16 and 17).

  category  card label, one of: SysOps / DevOps / Endpoint / Automation
  status    Active / Paused / Archived
  weight    order on /projects/, lower = first (existing projects use 10-60)
  thumbnail project page + card image (projects use thumbnail, not featuredImage)
  warning   optional, adds a red security-warning box:
            warning: "Must be secured when deployed..."
  toc       true = automatic table of contents from the ## headings
            (use on long projects; do not hand-write a TOC in the text)
  links     optional, shown as a Links list at the bottom; delete if not needed

  Do NOT add:
  categories  would list the project on post category pages and in the counts
  a "# Title" heading in the text: the page already shows the title
-->

Short summary line.

## Overview
---

What it does and why.

## Stack
---

- Item
