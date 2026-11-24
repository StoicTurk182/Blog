# Status Widget Shows "No data": DNS Troubleshooting

A step-by-step guide for when the sidebar service status widget shows **No data** for providers. It covers how to tell which part has failed, how to diagnose DNS problems on the VPS, and the fix for the Tailscale MagicDNS issue found on 2026-11-24.

For how the widget itself works, see [status-widget.md](status-widget.md).

| | |
|---|---|
| Incident | 2026-11-24, all six providers showed **No data** |
| Root cause | Tailscale MagicDNS took over all DNS on the VPS (`~.` routing domain) and its upstream was failing |
| Fix | `tailscale set --accept-dns=false` + systemd-resolved split DNS for the tailnet only |
| Status | Fix documented; confirm with **Step 6: Verify** |

## Contents
---

1. Quick triage: which part has failed?
2. Step 1: Check the live data file (no SSH)
3. Step 2: Read the script's errors on the VPS
4. Step 3: Confirm DNS is the problem
5. Step 4: Find which resolver is answering
6. Step 5: Fix
7. Step 6: Verify
8. Rolling back
9. Preventing it happening again
10. Incident record: 2026-11-24
11. Reference: error messages

## 1. Quick Triage: Which Part Has Failed?
---

The widget shows a different message for each kind of failure. Start here, because it tells you where to look before you log in anywhere.

| Widget shows | Meaning | Look at |
|---|---|---|
| **No data** on one row | That provider's feed failed or changed format | Step 2: `WARN <id>:` line in the journal |
| **No data** on **every** row, no staleness warning | Script runs on time, but every fetch fails. Almost always **network or DNS on the VPS** | Steps 2–5 of this guide |
| Normal rows + amber *data may be out of date* | The timer stopped or the script is crashing | `systemctl list-timers status-fetch.timer`, see status-widget.md §11 |
| **Status unavailable** | `status.json` is missing or unreadable | status-widget.md §11 |
| Widget missing | Config (`hugo.toml`) or not on the home page | status-widget.md §11 |

**Key point:** "No data" on every row does **not** mean the script didn't run. The script catches every fetch error, marks that provider `unknown`, and still writes the file. Check the `generated` timestamp (Step 1) to see whether it's running.

## 2. Step 1: Check the Live Data File (no SSH)
---

From any machine:

```bash
curl -s https://blog.ajolnet.com/status.json | head -c 400; echo
```

**Read two things:**

| Field | Healthy | Problem |
|---|---|---|
| `"generated"` | Within the last 5–10 minutes (UTC) | Older than 30 minutes = the timer or script has stopped. Not a DNS issue, see status-widget.md |
| `"summary"` per provider | Real text, e.g. `"All Systems Operational"` | `"Status feed unavailable"` = the fetch failed. Continue to Step 2 |

**Example from the incident:** fresh timestamp, every provider failed:

```json
{"generated":"2026-11-24T12:05:23Z","providers":[{"id":"aws","name":"AWS","url":"","status":"unknown","summary":"Status feed unavailable","incidents":[]}, ...
```

### Optional: prove the script itself is fine
---

Run it on your PC. It needs **one argument**, the output file path; without it you only get the `usage:` line.

```powershell
& C:\Python314\python.exe C:\Users\Administrator\Dev\Blog\scripts\status-fetch.py "$env:TEMP\status-test.json"
```

If this prints `wrote ...` with real statuses and no `WARN` lines, the code and feeds are fine and the problem is on the VPS.

> Do not write the test file to `static\status.json` unless you want local preview data. See status-widget.md §8.

## 3. Step 2: Read the Script's Errors on the VPS
---

SSH to the web VPS (`vps-web`, Tailscale IP `100.75.228.108`), then:

```bash
journalctl -u status-fetch.service -n 15 --no-pager -l | grep -E 'WARN|wrote|Failed'
```

Each failed provider logs one line: `WARN <id>: <ErrorType>: <message>`. Use **Section 11** to translate the message.

**What it looked like during the incident:**

```
WARN cloudflare: URLError: <urlopen error [Errno -2] Name or service not known>
WARN m365: URLError: <urlopen error [Errno -2] Name or service not known>
...
wrote /var/www/html/public/status.json: aws=unknown, m365=unknown, azure=unknown, gws=unknown, cloudflare=unknown, github=unknown
```

| Pattern | Meaning |
|---|---|
| One provider failing | That feed's problem. See status-widget.md §11 |
| **All** providers failing with the **same** error | Something they all share: DNS, firewall, CA certificates, or routing. Continue to Step 3 |
| Some runs succeed for a provider and others fail | Intermittent. Often one good resolver and one bad one (Step 4) |

## 4. Step 3: Confirm DNS Is the Problem
---

```bash
python3 /var/www/html/scripts/status-fetch.py /tmp/status-test.json
curl -sS -o /dev/null -w '%{http_code}\n' https://www.githubstatus.com/api/v2/status.json
getent hosts www.githubstatus.com; echo "getent exit=$?"
```

| Result | Conclusion |
|---|---|
| `curl: (6) Could not resolve host` and `getent` prints nothing | **System-wide DNS failure.** Not Python, not the systemd sandbox. Continue to Step 4 |
| `curl` returns `200` but the script fails | Python environment problem (proxy variables, CA bundle). Not covered here |
| `curl` times out | Outbound firewall. Check `sudo ufw status verbose` and the OVH control panel firewall |

## 5. Step 4: Find Which Resolver Is Answering
---

Run this read-only block on the VPS. It changes nothing.

```bash
echo "== resolver";   ls -l /etc/resolv.conf; grep -v '^#' /etc/resolv.conf
echo "== resolved";   resolvectl status 2>&1 | grep -E 'Link|Current DNS|DNS Servers|DNS Domain'
echo "== tailscale";  tailscale version | head -1; tailscale debug prefs 2>/dev/null | grep -i corpdns
echo "== boots";      journalctl --list-boots --no-pager | tail -3
echo "== apt today";  grep -h "$(date +%F)" /var/log/dpkg.log 2>/dev/null | grep -E ' upgrade | install ' | awk '{print $4,$5,$6}' | head -20
echo "== dns log";    journalctl --since today -u systemd-resolved -u tailscaled --no-pager | grep -iE 'dns|resolv|nameserver' | tail -15
echo "== test";       for i in 1 2 3; do getent hosts www.githubstatus.com >/dev/null && echo ok || echo FAIL; done
```

> `last` is not installed on this VPS, so the boots line uses `journalctl --list-boots` instead.

### How to read the output
---

**`/etc/resolv.conf`**

On this VPS it is a symlink to systemd-resolved's stub, so the real configuration is in `resolvectl`:

```
/etc/resolv.conf -> ../run/systemd/resolve/stub-resolv.conf
nameserver 127.0.0.53
```

**`resolvectl status`**: the important part

```
Link 2 (ens3)        DNS Servers: 213.186.33.99                       ← OVH resolver (public interface)
Link 4 (tailscale0)  DNS Servers: 100.100.100.100 fd7a:115c:a1e0::53  ← Tailscale MagicDNS
                     DNS Domain: tail311029.ts.net ~.                  ← "~." = send ALL lookups here
```

systemd-resolved chooses a DNS server for each query by **routing domain**:

| Routing domain on a link | Meaning |
|---|---|
| `~tail311029.ts.net` | Only names ending in `tail311029.ts.net` go to this link's server |
| `~.` | **Every** name goes to this link's server |
| none | Used only for names that no other link claims |

If `tailscale0` has `~.`, every lookup, including `www.githubstatus.com`, goes to MagicDNS (`100.100.100.100`). MagicDNS then forwards public names to the tailnet's **global nameservers**. If those are unset or unreachable, lookups fail with `Name or service not known` while OVH's working resolver sits unused.

Tailscale only adds `~.` when **"Override local DNS"** is enabled in the tailnet DNS settings and the machine accepts tailnet DNS (`"CorpDNS": true`).

**Other sections**

| Section | What to look for |
|---|---|
| `tailscale` | `"CorpDNS": true` = this machine accepts DNS settings from the tailnet |
| `boots` / `apt today` | A reboot or a `tailscale` / `systemd` upgrade today points to what changed. Nothing in either points to a change in the **Tailscale admin console** |
| `dns log` | `Using degraded feature set UDP instead of UDP+EDNS0 for DNS server 100.100.100.100` means resolved is retrying because the upstream isn't answering properly. A symptom, not the cause |
| `test` | `FAIL FAIL FAIL` = consistent failure. A mix of `ok`/`FAIL` = one good and one bad resolver |

## 6. Step 5: Fix
---

Two parts: fix the tailnet setting (root cause, affects every Tailscale device), then stop the VPS depending on tailnet DNS for public names (so this can't take the widget down again).

### 5a. Check the Tailscale admin console (root cause)
---

1. Open https://login.tailscale.com/admin/dns
2. Look at **Global nameservers** and **Override local DNS**.
3. If the override is on and the nameserver list is **empty** or points at something **unreachable** (a Pi-hole/AdGuard that's down, a NextDNS profile, a tailnet IP that's offline):
   - add public resolvers (`1.1.1.1`, `9.9.9.9`), **or**
   - turn **Override local DNS** off.
4. Note any change made there around the time the widget broke (2026-11-24 from about 08:20 UTC for this incident).

### 5b. Make the VPS use OVH DNS for public names, MagicDNS only for the tailnet
---

Run on vps-web:

```bash
# 1. Stop Tailscale taking over the system resolver (removes the "~." catch-all)
sudo tailscale set --accept-dns=false

# 2. Keep *.tail311029.ts.net names resolvable through MagicDNS (split DNS)
sudo mkdir -p /etc/systemd/resolved.conf.d
sudo tee /etc/systemd/resolved.conf.d/tailscale-split.conf >/dev/null <<'EOF'
[Resolve]
DNS=100.100.100.100
Domains=~tail311029.ts.net
EOF

# 3. Apply
sudo systemctl restart systemd-resolved
```

| Line | Why |
|---|---|
| `tailscale set --accept-dns=false` | Tailscale stops configuring `tailscale0` with `~.`. Tailscale **networking** is unchanged. Only DNS is affected |
| `DNS=100.100.100.100` | MagicDNS resolver, kept for tailnet names |
| `Domains=~tail311029.ts.net` | Routing domain: **only** tailnet names go to MagicDNS. Everything else goes to OVH's resolver on `ens3` |
| `resolved.conf.d/` drop-in | Survives package upgrades. `resolved.conf` itself is left untouched |

**Safe for remote access:** SSH and Ansible connect to `100.75.228.108` by **IP**, so they are not affected by DNS changes. Keep your current SSH session open until Step 6 passes anyway.

## 7. Step 6: Verify
---

```bash
# DNS routing: tailscale0 should no longer show "~."
resolvectl status | grep -E 'Link|DNS Servers|DNS Domain'

# Public names resolve
for i in 1 2 3; do getent hosts www.githubstatus.com >/dev/null && echo ok || echo FAIL; done

# Tailnet names still resolve (use one of your own machine names)
getent hosts <machine-name>.tail311029.ts.net

# Refresh the widget now instead of waiting for the timer
sudo systemctl start status-fetch.service
journalctl -u status-fetch.service -n 3 --no-pager -l
```

**Expected:**

| Check | Pass |
|---|---|
| `resolvectl` | `DNS Domain: ~tail311029.ts.net` (global section), no `~.` on `tailscale0` |
| Public lookup | `ok ok ok` |
| Tailnet lookup | Prints a `100.x.x.x` address |
| Journal | `wrote /var/www/html/public/status.json: aws=operational, ...` with **no `WARN` lines** |

Then from your PC:

```bash
curl -s https://blog.ajolnet.com/status.json | head -c 400; echo
```

Real summaries instead of `Status feed unavailable`, and the home page widget shows coloured statuses after a reload.

## 8. Rolling Back
---

If tailnet names stop resolving or something else depends on MagicDNS taking over all DNS:

```bash
sudo rm /etc/systemd/resolved.conf.d/tailscale-split.conf
sudo tailscale set --accept-dns=true
sudo systemctl restart systemd-resolved
resolvectl status | grep -E 'Link|DNS Servers|DNS Domain'
```

This puts back the original setup. Only do this once the tailnet's global nameservers (Step 5a) are working, or the widget will fail again.

## 9. Preventing It Happening Again
---

| Measure | Where | Effect |
|---|---|---|
| Manage the DNS fix with Ansible | `ansible-infrastructure`: task for `vps_servers` running `tailscale set --accept-dns=false` and deploying `tailscale-split.conf` | A rebuilt or reconfigured VPS gets the same DNS setup. No drift |
| DNS check after patching | `ansible-infrastructure/playbooks/patches/update-system.yml`, next to "Verify critical services running": `getent hosts deb.debian.org` | A patch or reboot that breaks DNS fails the playbook loudly |
| Clearer script error | `scripts/status-fetch.py`: if every provider fails with `Errno -2`/`-3`, log one `ERROR: DNS resolution failing for all providers` line | The cause is obvious in `journalctl` at a glance |
| Remote freshness check | `curl -s https://blog.ajolnet.com/status.json \| head -c 60` | Confirms the script is running without SSH |
| Tailnet DNS changes | Tailscale admin console | Remember that "Override local DNS" affects servers too, not just laptops and phones |

## 10. Incident Record: 2026-11-24
---

| Time (UTC) | Event |
|---|---|
| 2026-11-23 | Widget deployed; working |
| 2026-11-24 ~08:20 | systemd-resolved starts logging degraded-mode retries for Tailscale DNS (`100.100.100.100`, `fd7a:115c:a1e0::53`) |
| 2026-11-24 12:00, 12:05 | Timer runs. All or nearly all providers fail with `[Errno -2] Name or service not known`. Google Workspace occasionally succeeds (intermittent resolution) |
| 2026-11-24 | Widget shows **No data** for every provider |

**Findings**

- Timer and script were running normally: `generated` was current, and every run ended with `wrote ...`.
- `curl` and `getent` also failed, so the whole system was affected, not just Python.
- `tailscale0` held the `~.` routing domain (`"CorpDNS": true`), so all lookups went to MagicDNS instead of OVH's resolver (`213.186.33.99` on `ens3`).
- No packages were installed or upgraded on the VPS that day. The change most likely came from the tailnet DNS settings or their upstream. This is inferred, not confirmed from the admin console.

**Ruled out:** script bug (works locally), widget/nginx (file served correctly), systemd sandbox (file was written), timer (fired on schedule), patch playbooks (no DNS tasks, no apt activity that day).

**Unrelated issue found during the investigation:** local `hugo` builds failed with `can't evaluate field Locale in type *langs.Language`. Commit `013c514b` uses `.Site.Language.Locale` / `locale`, which need Hugo ≥ 0.158; the winget install was 0.154.5. Fix: `winget upgrade --id Hugo.Hugo.Extended --exact` (stop any running `hugo server` first; Windows locks the running exe). Also check `hugo version` on the VPS.

## 11. Reference: Error Messages
---

What the `WARN` text in the journal means:

| Message | Cause | Next step |
|---|---|---|
| `[Errno -2] Name or service not known` | The resolver answered "this name doesn't exist" | DNS configuration: Step 4 |
| `[Errno -3] Temporary failure in name resolution` | No DNS server could be reached | Check `resolvectl status`, outbound UDP/TCP 53 |
| `timed out` / `Connection refused` | DNS works but HTTPS is blocked | `sudo ufw status verbose`, OVH firewall |
| `Network is unreachable` with an IPv6 address | IPv6 routing broken | Fix IPv6 or disable it on the interface |
| `CERTIFICATE_VERIFY_FAILED` | CA bundle missing or out of date | `sudo apt install --reinstall ca-certificates` |
| `HTTP Error 4xx/5xx` | The provider's feed is down or has moved | Check the URL in status-widget.md §4.3 |
| `JSONDecodeError` / `KeyError` | Feed format changed | Update that provider's function |

## References
---

- Service status widget: [status-widget.md](status-widget.md)
- Tailscale DNS settings: https://tailscale.com/kb/1054/dns
- Tailscale with systemd-resolved: https://tailscale.com/kb/1235/resolv-conf
- `tailscale set` options: https://tailscale.com/kb/1080/cli#set
- systemd-resolved routing domains: https://www.freedesktop.org/software/systemd/man/latest/resolved.conf.html
- `resolvectl`: https://www.freedesktop.org/software/systemd/man/latest/resolvectl.html
