#!/usr/bin/env python3
"""
Fetch public status feeds for major cloud providers and write one normalised
JSON file for the blog's sidebar status widget.

Usage:
    python3 status-fetch.py /var/www/html/public/status.json

Runs on the VPS from a systemd timer (see DOCS/status-widget.md).
Standard library only - no pip packages needed.

Output format:
    {
      "generated": "2026-11-23T14:05:00Z",
      "providers": [
        {"id": "aws", "name": "AWS", "url": "...", "status": "operational",
         "summary": "No current events", "incidents": [{"title": "...", "url": "..."}]}
      ]
    }

status is one of: operational, maintenance, degraded, outage, unknown
"""

import json
import os
import re
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# SETTINGS
# ---------------------------------------------------------------------------
TIMEOUT = 15                      # seconds per HTTP request
USER_AGENT = "blog-status-widget/1.0"
MAX_INCIDENTS = 3                 # per provider, shown as hover text
MAX_TITLE = 140                   # characters

# AWS keeps some regional events open for months. Events that started more
# than this many days ago are ignored. 0 = show every open event.
AWS_IGNORE_OLDER_THAN_DAYS = 14

SEVERITY = {"operational": 0, "maintenance": 1, "unknown": 2, "degraded": 3, "outage": 4}


# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------
def get(url):
    """Return raw bytes from url."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read()


def get_json(url):
    raw = get(url)
    # AWS serves UTF-16 with a BOM; everyone else UTF-8
    if raw[:2] in (b"\xfe\xff", b"\xff\xfe"):
        text = raw.decode("utf-16")
    else:
        text = raw.decode("utf-8-sig")
    return json.loads(text)


def clip(text, limit=MAX_TITLE):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def worst(statuses):
    return max(statuses, key=lambda s: SEVERITY[s]) if statuses else "operational"


def result(pid, name, url, status, summary, incidents=None):
    return {
        "id": pid,
        "name": name,
        "url": url,
        "status": status,
        "summary": clip(summary, 80),
        "incidents": (incidents or [])[:MAX_INCIDENTS],
    }


# ---------------------------------------------------------------------------
# PROVIDERS
# ---------------------------------------------------------------------------
def statuspage(pid, name, base):
    """Atlassian Statuspage sites (Cloudflare, GitHub, ...)."""
    indicator_map = {"none": "operational", "minor": "degraded", "major": "outage",
                     "critical": "outage", "maintenance": "maintenance"}
    status = get_json(f"{base}/api/v2/status.json")["status"]
    unresolved = get_json(f"{base}/api/v2/incidents/unresolved.json").get("incidents", [])
    incidents = [{"title": clip(i.get("name")), "url": i.get("shortlink") or base} for i in unresolved]
    return result(pid, name, base, indicator_map.get(status.get("indicator"), "unknown"),
                  status.get("description", ""), incidents)


def aws():
    page = "https://health.aws.amazon.com/health/status"
    events = get_json("https://health.aws.amazon.com/public/currentevents")
    # The feed's numeric "status" is undocumented. 3 has been seen on major regional events.
    # Treated as: 3 = outage, any other non-zero value = degraded.
    code_map = {"3": "outage"}
    cutoff = time.time() - AWS_IGNORE_OLDER_THAN_DAYS * 86400 if AWS_IGNORE_OLDER_THAN_DAYS else 0
    active = [e for e in events if str(e.get("status")) != "0" and float(e.get("date") or 0) >= cutoff]
    if not active:
        return result("aws", "AWS", page, "operational", "No current events")
    statuses = [code_map.get(str(e.get("status")), "degraded") for e in active]
    regions = sorted({e.get("region_name") or "Global" for e in active})
    incidents = [{"title": clip(f"{e.get('service_name')} ({e.get('region_name')}): {e.get('summary')}"), "url": page}
                 for e in active]
    return result("aws", "AWS", page, worst(statuses),
                  f"{len(active)} event{'s' if len(active) != 1 else ''}: {', '.join(regions)}", incidents)


def _ms_status(value):
    v = str(value or "").lower()
    if v in ("available", "operational", ""):
        return "operational"
    if "outage" in v or "interruption" in v or "unavailable" in v:
        return "outage"
    return "degraded"


def microsoft365():
    page = "https://status.cloud.microsoft/"
    admin = get_json("https://status.cloud.microsoft/api/posts/mac")          # business tenants (admin center)
    consumer = get_json("https://status.cloud.microsoft/api/posts/m365Consumer")
    statuses, incidents = [], []

    admin_status = _ms_status(admin.get("Status"))
    statuses.append(admin_status)
    if admin_status != "operational":
        incidents.append({"title": clip(admin.get("Title") or "Microsoft 365 admin center reports an issue"), "url": page})

    for svc in consumer if isinstance(consumer, list) else []:
        s = _ms_status(svc.get("Status"))
        statuses.append(s)
        if s != "operational":
            incidents.append({"title": clip(f"{svc.get('ServiceDisplayName')}: {svc.get('Title') or svc.get('Status')}"),
                              "url": page})

    status = worst(statuses)
    summary = "All services available" if status == "operational" else f"{len(incidents)} issue{'s' if len(incidents) != 1 else ''} reported"
    return result("m365", "Microsoft 365", page, status, summary, incidents)


def azure():
    page = "https://azure.status.microsoft/en-us/status"
    post = get_json("https://status.cloud.microsoft/api/posts/azure")
    status = _ms_status(post.get("Status"))
    if status == "operational":
        return result("azure", "Azure", page, status, "No issues detected")
    return result("azure", "Azure", page, status, post.get("Title") or "Issue reported",
                  [{"title": clip(post.get("Title") or post.get("Message")), "url": page}])


def google_workspace():
    page = "https://www.google.com/appsstatus/dashboard/"
    impact_map = {"SERVICE_OUTAGE": "outage", "SERVICE_DISRUPTION": "degraded", "SERVICE_INFORMATION": "degraded"}
    active = [i for i in get_json("https://www.google.com/appsstatus/dashboard/incidents.json") if not i.get("end")]
    if not active:
        return result("gws", "Google Workspace", page, "operational", "No active incidents")
    incidents = []
    for i in active:
        desc = i.get("external_desc") or ""
        m = re.search(r"\*\*Summary:\*\*\s*\n?(.+)", desc)
        text = m.group(1) if m else desc.replace("*", "")
        products = ", ".join(p.get("title", "") for p in i.get("affected_products", []))
        incidents.append({"title": clip(f"{products}: {text}" if products else text), "url": page + (i.get("uri") or "")})
    statuses = [impact_map.get(i.get("status_impact"), "degraded") for i in active]
    return result("gws", "Google Workspace", page, worst(statuses),
                  f"{len(active)} active incident{'s' if len(active) != 1 else ''}", incidents)


# Order here = order in the widget
PROVIDERS = [
    ("aws", "AWS", aws),
    ("m365", "Microsoft 365", microsoft365),
    ("azure", "Azure", azure),
    ("gws", "Google Workspace", google_workspace),
    ("cloudflare", "Cloudflare", lambda: statuspage("cloudflare", "Cloudflare", "https://www.cloudflarestatus.com")),
    ("github", "GitHub", lambda: statuspage("github", "GitHub", "https://www.githubstatus.com")),
]


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------
def run(pid, name, fn):
    try:
        return fn()
    except Exception as exc:  # one broken feed must not take down the others
        print(f"WARN {pid}: {type(exc).__name__}: {exc}", file=sys.stderr)
        return result(pid, name, "", "unknown", "Status feed unavailable")


def main():
    if len(sys.argv) != 2:
        print("usage: status-fetch.py <output.json>", file=sys.stderr)
        return 2
    out_path = os.path.abspath(sys.argv[1])

    with ThreadPoolExecutor(max_workers=len(PROVIDERS)) as pool:
        providers = list(pool.map(lambda p: run(*p), PROVIDERS))

    data = {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "providers": providers,
    }

    # Write to a temp file in the same folder, then rename: readers never see a half-written file
    out_dir = os.path.dirname(out_path)
    fd, tmp = tempfile.mkstemp(prefix=".status-", suffix=".json", dir=out_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        os.chmod(tmp, 0o644)
        os.replace(tmp, out_path)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise

    summary = ", ".join(f"{p['id']}={p['status']}" for p in providers)
    print(f"wrote {out_path}: {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
