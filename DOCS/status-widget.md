# Service Status Widget

A sidebar widget on the home page that shows the current status of **AWS, Microsoft 365, Azure, Google Workspace, Cloudflare and GitHub**, taken from each provider's own public status feed and refreshed every 5 minutes.

This document explains how the feature works, how to maintain it, and how to rebuild it from scratch.

| | |
|---|---|
| Local build and script | Tested 2026-11-23 (Hugo v0.164, Python 3.13.1) |
| VPS timer | Setup steps below; confirm with the checks in **VPS Setup → Step 5** |

## Contents
---

1. How it works
2. Files
3. Data format (`status.json`)
4. The Python script, section by section
5. The widget (Hugo partial, JavaScript, CSS)
6. Configuration
7. Maintenance tasks
8. Testing
9. VPS setup
10. Day-to-day checks
11. Troubleshooting
12. Known limits
13. Replicating on another Hugo site
14. Removing the feature

## 1. How It Works
---

```
                  every 5 minutes (systemd timer on the VPS)
                                   │
                                   ▼
             scripts/status-fetch.py  ──►  6 provider status feeds (HTTPS)
                                   │
                                   ▼   one normalised file, written atomically
                    /var/www/html/public/status.json
                                   │
                                   ▼   same-site request from the visitor's browser
   home page sidebar  ◄──  assets/js/status-widget.js  (re-checks every 5 min)
```

**Why not fetch it in Hugo like the CVE banner?** The CVE banner changes a few times a week, so fetching at build time is fine. Outages change minute by minute. Rebuilding the whole site every 5 minutes would be wasteful, and Hugo cannot read the AWS feed, which is UTF-16 encoded. Tested: `transform.Unmarshal` fails with `invalid character 'þ'`. Instead a small script refreshes one JSON file and the page reads it directly. **No site rebuild is involved.**

**Why does the browser not call the providers directly?** Most of the feeds (AWS, Microsoft) do not send CORS headers, so browsers would block the requests. The site's Content-Security-Policy is `connect-src 'self'`, which only allows requests to this site. The browser only ever loads `/status.json` from this site.

**Failure behaviour (all tested):**

| Situation | What the visitor sees |
|---|---|
| One provider's feed fails | That row shows **No data**; the others update normally |
| `status.json` missing | **Status unavailable** |
| `status.json` older than `staleMinutes` (30) | Normal rows, plus *Checked HH:MM · data may be out of date* in amber |
| JavaScript disabled | *Enable JavaScript to see live service status.* |

## 2. Files
---

**In the Blog repo:**

| File | Purpose |
|------|---------|
| `scripts/status-fetch.py` | Fetches all feeds, normalises them, writes `status.json`. Python 3 standard library only. Not published by Hugo (`scripts/` is not a mounted folder) |
| `layouts/partials/widgets/status.html` | Widget markup; loads the CSS and JS |
| `assets/js/status-widget.js` | Reads `status.json` and draws the rows |
| `assets/css/status-widget.css` | Layout and status colours |
| `hugo.toml` | `"status"` in `[params.sidebar] widgets`; `[params.statusWidget]` settings |
| `.gitignore` | Ignores `static/status.json` (see section 8) |

**On the VPS only:**

| File | Purpose |
|------|---------|
| `/etc/systemd/system/status-fetch.service` | Runs the script once as `debian` |
| `/etc/systemd/system/status-fetch.timer` | Triggers the service every 5 minutes |
| `/var/www/html/public/status.json` | The live data file (written by the script) |

`deploy` keeps `scripts/status-fetch.py` up to date on the VPS, because it is part of the repo. The live `status.json` survives deploys and Hugo rebuilds: `public/` is git-ignored, so `git clean -fd` leaves it alone, and Hugo does not empty `public/` before building.

## 3. Data Format (`status.json`)
---

```json
{
  "generated": "2026-11-23T14:05:00Z",
  "providers": [
    {
      "id": "cloudflare",
      "name": "Cloudflare",
      "url": "https://www.cloudflarestatus.com",
      "status": "degraded",
      "summary": "Partially Degraded Service",
      "incidents": [
        { "title": "Cloudflare Workers API – Delayed or Inconsistent Responses",
          "url": "https://www.cloudflarestatus.com/incidents/00dp7cliyqqt" }
      ]
    }
  ]
}
```

| Field | Meaning |
|---|---|
| `generated` | UTC time the script ran. The widget uses it for "Checked HH:MM" (shown in the visitor's local time) and the stale check |
| `providers` | One entry per provider, in widget order |
| `id` | Short identifier, used in log lines |
| `name` | Display name |
| `url` | The provider's status page (row link). Empty if the feed failed |
| `status` | One of the five values below |
| `summary` | Short text, max 80 characters (first line of the hover text) |
| `incidents` | Up to 3 `{title, url}` items; titles max 140 characters |

**Status values** (from best to worst, the order used by `worst()`):

| Value | Widget label | Colour |
|---|---|---|
| `operational` | Operational | green `#1a7f37` |
| `maintenance` | Maintenance | blue `#0969da` |
| `unknown` | No data | grey `#8a8f94` |
| `degraded` | Degraded | amber `#b35900` |
| `outage` | Outage | red `#ff0000`, pulsing dot |

## 4. The Python Script, Section by Section
---

`scripts/status-fetch.py`, about 240 lines. Requires Python 3.6 or newer (uses f-strings); tested on 3.13.1.

### 4.1 Settings
---

| Setting | Value | Purpose |
|---|---|---|
| `TIMEOUT` | `15` | Seconds to wait for each HTTP request |
| `USER_AGENT` | `blog-status-widget/1.0` | Sent with every request. Generic, with no personal details |
| `MAX_INCIDENTS` | `3` | Incidents kept per provider |
| `MAX_TITLE` | `140` | Max length of an incident title |
| `AWS_IGNORE_OLDER_THAN_DAYS` | `14` | AWS events that **started** more than this many days ago are ignored. `0` = show all. See 4.3 |
| `SEVERITY` | dict | Ranks the five status values so `worst()` can pick the most serious |

### 4.2 Helpers
---

| Function | What it does |
|---|---|
| `get(url)` | Downloads a URL with `urllib` (built into Python) and returns the raw bytes |
| `get_json(url)` | Calls `get()`, picks the text encoding, parses JSON. If the first two bytes are a UTF-16 byte-order mark (`FE FF` or `FF FE`) it decodes as UTF-16. That is the AWS feed. Otherwise it decodes as UTF-8 |
| `clip(text, limit)` | Collapses whitespace/newlines to single spaces and shortens to `limit` characters with `…` |
| `worst(statuses)` | Returns the most serious status in a list (using `SEVERITY`); `operational` for an empty list |
| `result(...)` | Builds one provider entry in the format from section 3, applying the 80-character summary limit and the 3-incident limit |

### 4.3 Providers
---

Each provider is one function that returns a `result(...)` entry. All feeds below were checked against the live endpoints on 2026-11-23.

**`statuspage(pid, name, base)`: Cloudflare and GitHub**

Both use Atlassian Statuspage, which has a documented public API. Two requests:

- `{base}/api/v2/status.json` → `status.indicator` and `status.description`
- `{base}/api/v2/incidents/unresolved.json` → open incidents (`name`, `shortlink`)

| Statuspage `indicator` | Widget status |
|---|---|
| `none` | operational |
| `minor` | degraded |
| `major`, `critical` | outage |
| `maintenance` | maintenance |
| anything else | unknown |

`summary` = the page's own description (e.g. "All Systems Operational").

**`aws()`: AWS**

- Feed: `https://health.aws.amazon.com/public/currentevents`, a JSON list of open events, **UTF-16 encoded** (handled by `get_json`).
- Fields used: `status` (number as text), `date` (Unix time the event started), `region_name`, `service_name`, `summary`.
- Events with `status` `0` are dropped, and so are events that started more than `AWS_IGNORE_OLDER_THAN_DAYS` ago.
- `status` codes are **not documented by AWS**. `3` has been seen on major regional events (UAE and Bahrain "Region Availability"). The script treats `3` as **outage** and any other non-zero value as **degraded**.
- `summary` = "N events: region, region". Each incident title = "Service (Region): summary". Links go to the AWS Health Dashboard.
- Why 14 days: the UAE and Bahrain events have been open since March 2026. Without the filter the AWS row would be red permanently. New outages still show for their first 14 days.

**`microsoft365()`: Microsoft 365**

Two feeds from `status.cloud.microsoft`, combined into one row (the worst of the two):

- `/api/posts/mac`: one object for business tenants (Microsoft 365 admin center), field `Status`
- `/api/posts/m365Consumer`: a list of consumer services, each with `ServiceDisplayName` and `Status`

**`azure()`: Azure**

- `status.cloud.microsoft/api/posts/azure`: one object, field `Status`. `Title`/`Message` are used as the incident text if not available.

**Microsoft status values (`_ms_status`)**, shared by both functions above:

| `Status` text | Widget status |
|---|---|
| `Available`, `Operational`, empty | operational |
| contains `outage`, `interruption` or `unavailable` | outage |
| anything else | degraded |

Only `Available` and `Operational` have been seen so far. The other rows are what the script will do if Microsoft posts an incident.

**`google_workspace()`: Google Workspace**

- Feed: `https://www.google.com/appsstatus/dashboard/incidents.json`, a list of recent incidents.
- An incident is **open** when it has no `end` time.
- Title: affected product names, plus the line after `**Summary:**` in `external_desc`. Link = dashboard + the incident's `uri`.

| `status_impact` (all three seen in the feed) | Widget status |
|---|---|
| `SERVICE_OUTAGE` | outage |
| `SERVICE_DISRUPTION` | degraded |
| `SERVICE_INFORMATION` | degraded |

### 4.4 `PROVIDERS`
---

```python
PROVIDERS = [
    ("aws", "AWS", aws),
    ("m365", "Microsoft 365", microsoft365),
    ...
]
```

Each entry is `(id, display name, function)`. **The order here is the order in the widget.** The id and name are also used if the function fails (see 4.5).

### 4.5 `run()`: error isolation
---

Calls one provider function. If it raises anything (timeout, DNS failure, HTTP error, unexpected JSON), it:

1. prints `WARN <id>: <error type>: <message>` to stderr (visible in `journalctl`)
2. returns that provider with status `unknown` and summary "Status feed unavailable"

So one broken feed never stops the others. Tested by pointing Cloudflare at a non-existent domain: the run still succeeded, Cloudflare showed `unknown`, and the other five were normal.

### 4.6 `main()`
---

1. Checks there is exactly one argument (the output path). If not, it prints usage and exits with code `2`.
2. Fetches all providers **in parallel** (`ThreadPoolExecutor`, one thread per provider), so a run takes about as long as the slowest feed rather than the sum of all of them.
3. Adds `generated` (current UTC time).
4. **Atomic write:** writes to a temporary file (`.status-XXXX.json`) in the same folder, sets permissions to `644` (readable by nginx), then renames it over `status.json`. A rename is a single operation, so a visitor can never load a half-written file. If writing fails, the temp file is deleted and the script exits non-zero.
5. Prints one line, e.g. `wrote /var/www/html/public/status.json: aws=operational, m365=operational, ...`

**Exit codes:** `0` = file written (even if some feeds failed; check for `WARN` lines), `2` = wrong arguments, `1` = could not write the file.

## 5. The Widget
---

### 5.1 Partial: `layouts/partials/widgets/status.html`
---

Mainroad's sidebar renders every name in `[params.sidebar] widgets` as `layouts/partials/widgets/<name>.html`, so the widget is enabled by adding `"status"` to that list. The partial:

- does nothing unless `[params.statusWidget] enabled = true`
- loads `status-widget.css` and `status-widget.js` as minified, fingerprinted files with `integrity` hashes, the same pattern as the site's other scripts. Nothing is inline, so it works under the site's strict CSP
- outputs the heading (`widget__title`, so it matches "Recent Posts"), an empty list showing *Checking…*, and a `<noscript>` message
- passes settings to the JS as attributes: `data-status-src` (from `source`, run through `relURL` → `/status.json`) and `data-stale-minutes`

### 5.2 Script: `assets/js/status-widget.js`
---

1. Finds `.widget-status`. If the browser has no `fetch`, it shows *Status unavailable*.
2. `load()` requests `status.json` with `cache: 'no-cache'`, so the browser always checks the server for a newer copy.
3. `render()` builds one row per provider:
   - unknown status values fall back to `unknown`
   - the row is a link only if `url` starts with `https://`
   - hover text = summary plus up to 3 incident titles
   - for `degraded`, `outage` and `maintenance`, the first incident title is shown under the name
4. Footer: *Checked HH:MM*; adds *· data may be out of date* when `generated` is older than `staleMinutes`.
5. `load()` runs again every 5 minutes (`REFRESH_MS`) while the page is open.

**Security:** all feed text is inserted with `textContent`, never `innerHTML`, so text from a third-party feed cannot inject HTML or scripts into the page.

### 5.3 Styles: `assets/css/status-widget.css`
---

| Selector | Controls |
|---|---|
| `.widget-status` | Colour variables: `--status-ok`, `--status-maint`, `--status-warn`, `--status-down`, `--status-unknown` |
| `.status-item` | One provider row; thin divider between rows |
| `.status-row` | Dot + name + label in a line (the link) |
| `.status-dot` | The 9px status dot |
| `.status-name` | Provider name; turns red on hover |
| `.status-state` | Uppercase status label on the right |
| `.status-detail` | Incident line under the name |
| `.status-item--<status>` | Colours the dot and label per status |
| `@keyframes status-pulse` | Pulse on the outage dot (off for visitors who've asked their system for reduced motion) |
| `.status-msg` | *Checking…* / *Status unavailable* text |
| `.status-meta`, `.status-meta--stale` | "Checked" footer; amber when stale |

To change a colour, edit the variable in `.widget-status` at the top of the file.

## 6. Configuration
---

`hugo.toml`:

```toml
[params.sidebar]
  home = true                                   # sidebar (and widget) on the home page
  widgets = ["status", "recent", "categories"]  # order = order in the sidebar

[params.statusWidget]
  enabled = true          # false = widget not rendered
  source = "status.json"  # data file, relative to the site root
  staleMinutes = 30       # show "data may be out of date" after this many minutes
```

Script settings are at the top of `scripts/status-fetch.py` (section 4.1).

## 7. Maintenance Tasks
---

All script changes reach the VPS through the normal `git push` → `deploy`. The timer picks up the new script on its next run; no systemd changes are needed.

### Add a Statuspage provider (one line)
---

Check the site uses Statuspage. This should return JSON with an `indicator`:

```bash
curl -s https://status.example.com/api/v2/status.json
```

Then add a line to `PROVIDERS` where you want it to appear:

```python
("atlassian", "Atlassian", lambda: statuspage("atlassian", "Atlassian", "https://status.atlassian.com")),
```

(Tested with Atlassian on 2026-11-23.)

### Add a provider with its own format
---

Write a function that returns `result(...)`, and add it to `PROVIDERS`:

```python
def example():
    page = "https://status.example.com"
    data = get_json("https://status.example.com/api/status")   # raises on failure → run() handles it
    if data["ok"]:
        return result("example", "Example", page, "operational", "All good")
    return result("example", "Example", page, "degraded", "Issue reported",
                  [{"title": clip(data["message"]), "url": page}])

# in PROVIDERS:
("example", "Example", example),
```

The returned `status` must be one of the five values in section 3.

### Remove a provider
---

Delete its line from `PROVIDERS`. The function can stay or go.

### Change the AWS filter
---

Edit `AWS_IGNORE_OLDER_THAN_DAYS`. `0` shows every open AWS event.

### Change the refresh interval
---

Three settings work together:

| Where | Setting | Now |
|---|---|---|
| VPS timer | `OnCalendar=*:0/5` | every 5 min |
| `status-widget.js` | `REFRESH_MS` | 5 min |
| `hugo.toml` | `staleMinutes` | 30 |

Keep `staleMinutes` several times the timer interval, so one slow or missed run does not trigger the warning. After editing the timer on the VPS: `sudo systemctl daemon-reload && sudo systemctl restart status-fetch.timer`.

## 8. Testing
---

### Script on the VPS
---

```bash
python3 /var/www/html/scripts/status-fetch.py /tmp/status-test.json
python3 -m json.tool /tmp/status-test.json | head -40
```

### Widget locally
---

`hugo server` shows *Status unavailable* because there is no data file locally. To preview with data, put a `status.json` in `static/`. Copy one from the VPS, or run the script if Python is installed locally:

```powershell
scp debian@<vps>:/var/www/html/public/status.json static\status.json
hugo server
```

`static/status.json` is git-ignored on purpose. If it were committed, every Hugo build on the VPS would copy that old snapshot over the live file until the next timer run. The widget will show *data may be out of date* once the copy is older than 30 minutes; that is expected. Delete it when you have finished testing.

## 9. VPS Setup
---

Deploy the Blog changes first, so `scripts/status-fetch.py` is on the server.

### Step 1: Check Python and ownership
---

```bash
command -v python3                       # path for ExecStart (normally /usr/bin/python3)
python3 --version                        # 3.6 or newer
stat -c '%U:%G' /var/www/html/public     # user:group for User=/Group= (debian:debian)
```

### Step 2: Run the script by hand
---

```bash
python3 /var/www/html/scripts/status-fetch.py /var/www/html/public/status.json
curl -s https://blog.ajolnet.com/status.json | head -c 300; echo
```

Expect `wrote ...: aws=..., m365=..., ...`, then the start of the JSON as the public sees it.

### Step 3: Create the service
---

```bash
sudo tee /etc/systemd/system/status-fetch.service > /dev/null <<'EOF'
[Unit]
Description=Fetch cloud provider status for the blog sidebar widget
Documentation=file:///var/www/html/DOCS/status-widget.md
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
User=debian
Group=debian
ExecStart=/usr/bin/python3 /var/www/html/scripts/status-fetch.py /var/www/html/public/status.json
UMask=0022
TimeoutStartSec=2min

# Hardening: can only write to the site's public folder
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=read-only
PrivateTmp=true
ReadWritePaths=/var/www/html/public
EOF
```

| Line | Why |
|---|---|
| `Type=oneshot` | Runs, finishes, exits; the timer starts it again |
| `User=debian` / `Group=debian` | Same owner as `public/`, so the deploy script and this service never conflict over file ownership |
| `TimeoutStartSec=2min` | Kills a hung run (each request already times out after 15 s) |
| `ProtectSystem=strict` + `ReadWritePaths` | The whole filesystem is read-only to this service except `/var/www/html/public` |
| `ProtectHome=read-only`, `PrivateTmp`, `NoNewPrivileges` | Extra hardening: no writing to home folders, a private `/tmp`, no gaining privileges |

### Step 4: Create the timer
---

```bash
sudo tee /etc/systemd/system/status-fetch.timer > /dev/null <<'EOF'
[Unit]
Description=Fetch cloud provider status every 5 minutes

[Timer]
OnCalendar=*:0/5
RandomizedDelaySec=30s

[Install]
WantedBy=timers.target
EOF
```

`*:0/5` = every hour, at minute 0 and every 5 minutes after. `RandomizedDelaySec=30s` spreads requests slightly.

### Step 5: Verify, test, enable
---

```bash
sudo systemd-analyze verify /etc/systemd/system/status-fetch.service /etc/systemd/system/status-fetch.timer   # no output = valid
sudo systemctl daemon-reload
sudo systemctl start status-fetch.service
journalctl -u status-fetch.service -n 5 --no-pager -l     # expect "wrote ..." and "Finished"
sudo systemctl enable --now status-fetch.timer
systemctl list-timers status-fetch.timer --no-pager | cat # NEXT within 5 minutes
```

## 10. Day-to-Day Checks
---

```bash
systemctl list-timers status-fetch.timer --no-pager | cat     # next / last run
journalctl -u status-fetch.service -n 20 --no-pager -l        # recent runs; WARN lines = failed feeds
python3 -m json.tool /var/www/html/public/status.json | head -40
```

## 11. Troubleshooting
---

| Symptom | Cause / Fix |
|---------|-------------|
| Widget says **Status unavailable** | `status.json` missing or unreadable. Check the timer and journal; run Step 2 by hand |
| One provider shows **No data** | That feed failed or changed format. `journalctl` has a `WARN <id>:` line with the error |
| **Every** provider shows **No data** (fresh `generated` time) | Usually DNS on the VPS. See [status-widget-dns-troubleshooting.md](status-widget-dns-troubleshooting.md) |
| *data may be out of date* | Timer stopped or the script is failing. `systemctl list-timers status-fetch.timer` |
| `permission denied` in the journal | `public/` no longer owned by `debian`. `stat -c '%U:%G' /var/www/html/public`; fix ownership or update `User=`/`Group=` |
| `status=203/EXEC` | Wrong path in `ExecStart`. Check `command -v python3` |
| Widget missing entirely | `"status"` not in `[params.sidebar] widgets`, `enabled = false`, or you are not on the home page (the sidebar is home-only) |
| CSP error in the browser console | The site CSP must keep `connect-src 'self'` and `script-src 'self'` (both present as of 2026-11-23) |
| AWS shows an old event | It started less than `AWS_IGNORE_OLDER_THAN_DAYS` ago. It will drop off after 14 days, or lower the setting |

## 12. Known Limits
---

- **Self-reported status.** These are the providers' own status pages, not crowd-sourced reports like Downdetector (which has no free API and does not allow scraping).
- **Microsoft 365** shows the public status site only: large incidents, consumer services, and admin-center availability. Tenant-specific health (Exchange Online, Teams, etc. for one organisation) needs the Microsoft Graph API with an app registration, and is not included.
- **AWS status codes** are undocumented (see 4.3). The 14-day filter can also hide a genuinely long outage after two weeks.
- **Microsoft non-available values** have not yet been seen in the live feed; the mapping in 4.3 is the script's rule for them.

## 13. Replicating on Another Hugo Site
---

1. Copy `scripts/status-fetch.py`, `layouts/partials/widgets/status.html`, `assets/js/status-widget.js`, `assets/css/status-widget.css`.
2. Add the `[params.statusWidget]` block and `"status"` to the sidebar widgets in the site config. The partial follows Mainroad's widget convention; for other themes, call `{{ partial "widgets/status.html" . }}` wherever the widget should appear.
3. Add `static/status.json` to `.gitignore`.
4. On the server, follow section 9, changing paths (`/var/www/html`), the user and the site URL.
5. If the site has a CSP, it must allow `connect-src 'self'` and `script-src 'self'`.

## 14. Removing the Feature
---

1. Remove `"status"` from `[params.sidebar] widgets` (or set `enabled = false`), commit, deploy.
2. On the VPS:
   ```bash
   sudo systemctl disable --now status-fetch.timer
   sudo rm /etc/systemd/system/status-fetch.service /etc/systemd/system/status-fetch.timer
   sudo systemctl daemon-reload
   rm /var/www/html/public/status.json
   ```
3. Delete the repo files listed in section 2 and the `.gitignore` line.

## Change Log
---

| Date | Change |
|------|--------|
| 2026-11-23 | Widget added: six providers, 5-minute VPS timer, AWS 14-day filter |

## References
---

- Statuspage public API: https://developer.statuspage.io/
- AWS Health Dashboard: https://health.aws.amazon.com/health/status
- Microsoft service status: https://status.cloud.microsoft/
- Google Workspace status: https://www.google.com/appsstatus/dashboard/
- Mainroad theme (widgets are in `layouts/partials/widgets/`): https://github.com/vimux/mainroad
- systemd timers: https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html
- systemd sandboxing (`ProtectSystem` etc.): https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html
