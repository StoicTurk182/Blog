---
title: "Centralised Logging with Graylog"
date: 2026-12-14
draft: false
author: "Andrew Jones"
description: "A single Graylog node now collects and parses pfSense firewall logs and Windows Server security events from the homelab, with one combined dashboard and alerts."
category: "SysOps"
tags: ["Graylog", "pfSense", "Windows Server", "Logging"]
---

The homelab now has centralised logging. A single Graylog 7.2 node in Docker collects firewall and Windows security events, parses them into searchable fields, and shows them on one dashboard.

[Read the full project guide]({{< relref "/projects/graylog" >}})

## What It Does
---

- Parses pfSense firewall logs into fields: action, interface, source, destination, port and protocol
- Collects Windows Server Application, System and Security logs through Graylog Sidecar and Winlogbeat
- One dashboard for live blocked and passed traffic, top blocked IPs and ports, active hosts per network, failed and successful logons, account lockouts and group membership changes
- Alerts on account lockouts, privileged group changes and failed-logon bursts
- Separate index sets per source, with retention sized from measured daily growth

## Stack
---

| Component | Role |
|-----------|------|
| Graylog 7.2 | Ingest, parse, search, dashboards, alerts |
| Graylog Data Node | Managed OpenSearch storage |
| MongoDB 7.0 | Configuration and metadata |
| pfSense | Firewall log source (syslog) |
| Graylog Sidecar + Winlogbeat | Windows log shipping |

The full build guide, including the compose file, parsing pipeline, Sidecar setup, dashboard queries and troubleshooting, is on the project page: [Graylog Log Management](/projects/graylog-log-management/)

## References
---

- Graylog system architecture: https://go2docs.graylog.org/current/planning_your_deployment/graylog_system_architecture.htm
- Netgate - Remote logging with syslog: https://docs.netgate.com/pfsense/en/latest/monitoring/logs/remote.html
