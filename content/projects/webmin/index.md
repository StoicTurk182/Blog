---
title: "Webmin - Server Dashboard MGMT"
date: 2026-01-01
draft: false
author: "Andrew Jones"
description: "Browser-based admin panel for the OVH Debian VPS fleet, covering users, cron jobs, package updates, firewall rules and service status, behind an Nginx reverse proxy with Let's Encrypt TLS."
category: "SysOps"
status: "Active"
weight: 30
thumbnail: "/images/posts/Webmin_project.png"
tags: ["Webmin", "Debian", "Nginx", "Let's Encrypt", "VPS", "Linux"]
warning: "Must be secured when deployed. Do not expose on the open web. Wrap the primary interface behind a VPN and TLS."
---


Direct Management front end for Linux

## Overview
---

Browser-based admin panel for managing the OVH Debian VPS fleet without dropping to the CLI for every task. Covers user management, cron jobs, package updates, firewall rules, and service status across hosts. Useful as a quick-glance dashboard when Ansible/Semaphore is overkill for a one-off change.

---



## Stack
---

- Webmin
- Debian 12 (OVH VPS)
- Nginx reverse proxy
- Let's Encrypt TLS