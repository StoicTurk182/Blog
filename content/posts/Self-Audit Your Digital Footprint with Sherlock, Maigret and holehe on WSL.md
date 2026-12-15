---
title: "Self-Audit Your Digital Footprint with Sherlock, Maigret and holehe on WSL"
date: 2026-12-15
draft: false
description: "Install and run Sherlock, Maigret and holehe under WSL 2 with a bootstrap script and wrapper to map where your own usernames and email addresses are registered online, with pre-flight checks, input guidance, a one-page browser view of the results and WSL troubleshooting."
categories: ["Security"]
tags: ["OSINT", "WSL", "Linux", "Bash", "Privacy", "Sherlock", "Maigret", "holehe", "pipx"]
readingTime: true
toc: true
author: "Andrew Jones"
authorBio: "Systems administration and IT infrastructure"
featuredImage: "/images/posts/osi.png"
socialShare: true
---
Complete setup for running `self-audit.sh`, a wrapper around Sherlock, Maigret and holehe, under WSL 2 on Windows. It covers the WSL install, pre-flight checks, a bootstrap script that installs every dependency, the wrapper script itself, how to choose inputs, how to review results from Windows, and troubleshooting for the issues hit during a real first run. Tested on Debian 13 (trixie) under WSL 2; Ubuntu 23.04 or later works the same way.

Run these checks only against usernames and email addresses that belong to you. The purpose is to map your own digital footprint.

Placeholders used throughout:

| Placeholder | Meaning |
|-------------|---------|
| `<linux-user>` | Your Linux username inside WSL |
| `<WindowsUser>` | Your Windows profile folder name under `C:\Users` |
| `<distro>` | Your WSL distribution name, e.g. `Debian` or `Ubuntu` |
| `<handle>` | A username you use online |
| `you@example.com` | One of your email addresses |
| `<run-folder>` | A timestamped results folder, e.g. `2026-12-15_124530` |

## Overview
---

| Component | Installed by | Purpose |
|-----------|--------------|---------|
| WSL 2 + Debian or Ubuntu | `wsl --install` (Windows) | Linux environment |
| python3, python3-venv | apt (setup script) | Runtime for the three tools |
| pipx | apt (setup script) | Installs each Python CLI tool in its own isolated environment |
| Sherlock | pipx (setup script) | Checks whether a username exists across hundreds of sites |
| Maigret | pipx (setup script) | Username check across 10,000+ sites (top 500 by default) with profile parsing and HTML reports |
| holehe | pipx (setup script) | Checks which sites have an account registered to an email address, using each site's password reset function |
| `self-audit` | setup script copies it to `~/.local/bin` | Wrapper that runs all three tools and saves the output |

File locations used in this guide:

```
/home/<linux-user>/
├── osint-tools/
│   ├── setup-self-audit.sh      # bootstrap installer
│   ├── self-audit.sh            # wrapper (source copy you edit)
│   └── results-index.sh         # builds a browser view of a run
├── .local/bin/
│   └── self-audit               # installed copy, on PATH
└── self-audit/                  # results, chmod 700
    └── 2026-12-15_124530/
        ├── index.html           # written by results-index.sh
        ├── sherlock/
        ├── maigret/
        └── holehe/
```

Everything lives in the Linux file system, not under `/mnt/c`.

## Prerequisites
---

| Requirement | Detail |
|-------------|--------|
| Windows version | Windows 10 version 2004+ (build 19041+) or Windows 11 |
| Rights | Administrator PowerShell for the WSL install only |
| Network | Outbound HTTPS to the distribution mirrors, PyPI, and the sites the tools query |
| Distribution | Debian 12+ or Ubuntu 23.04+, where pipx is available from apt |
| Python | 3.10+ inside WSL (Maigret requirement); the setup script checks this |

Check whether WSL is already installed (PowerShell):

```powershell
wsl -l -v
```

If a Debian or Ubuntu distribution is listed with `VERSION` 2, skip to [Step 2](#step-2-first-launch-and-pre-flight-checks).

## Resource Requirements
---

These tools are network-bound, not CPU-bound. Each check is a small HTTP request followed by a text match on the response, so most of the run time is spent waiting on remote sites. The figures below are inferred from how the tools work, not benchmarked.

| Resource | Expected load | Reason |
|----------|---------------|--------|
| CPU | Low, with short bursts while responses are parsed | Small web requests and string matching |
| RAM | A few hundred MB at most | Python processes holding request queues and results; Maigret is the heaviest |
| Disk | A few MB per run | Text logs, CSV files and Maigret HTML reports |
| Network | The main factor | Hundreds to thousands of small requests in quick succession |

The wrapper runs the tools one after another, not in parallel. WSL 2 can use up to 50 percent of the host's memory by default, which is far more than these tools need, so no `.wslconfig` change is required.

Run time depends on connection speed and on how quickly the target sites respond. Maigret checks the most sites and takes the longest; `-A` (all sites) is much slower than the default top 500. Some sites rate-limit or block rapid automated requests, which shows up as errors or false negatives in the logs.

## Step 1: Install WSL and a Distribution
---

Open PowerShell as Administrator:

```powershell
wsl --install
```

This enables the required Windows components, installs the WSL kernel, sets WSL 2 as the default and installs Ubuntu. Restart when prompted. To install Debian instead:

```powershell
wsl --list --online
wsl --install -d Debian
```

| Situation | Command |
|-----------|---------|
| `wsl --install` prints help text (WSL present, no distribution) | `wsl --list --online` then `wsl --install -d <distro>` |
| Install hangs at 0.0% | `wsl --install --web-download -d <distro>` |
| Existing distribution is WSL 1 | `wsl --set-version <distro> 2` |

## Step 2: First Launch and Pre-Flight Checks
---

Launch the distribution from the Start menu. On first launch it asks you to create a Linux username and password. This password is what `sudo` asks for in the setup script.

You may see this line when WSL starts:

```
wsl: Failed to create network endpoint with address: '172.x.x.x', assigned new address: '172.y.y.y'
```

This is a warning, not a failure. See [WSL Network Endpoint Warning on Launch](#wsl-network-endpoint-warning-on-launch).

Confirm the release and Python version:

```bash
grep PRETTY_NAME /etc/os-release
python3 --version
```

### Confirm You Are Not Root
---

```bash
whoami
```

This must print your normal Linux username, not `root`. The prompt shows the same thing: `<linux-user>@HOST:~$` is correct, `root@HOST:~#` is not. The setup script refuses to run as root because pipx installs tools per user; installed as root, they would land under `/root` and be unavailable to your normal account. If you are root, run `exit` or `su - <linux-user>`. See [Prompt Shows root Instead of Your User](#prompt-shows-root-instead-of-your-user) if WSL opens as root every time.

### Confirm Network Access
---

```bash
ip -4 addr show eth0                  # WSL VM address
ping -c 2 1.1.1.1                     # raw connectivity
curl -sI https://pypi.org | head -1   # DNS and HTTPS (pipx needs this)
```

Expected: an `inet` address on `eth0`, 0% packet loss, and `HTTP/2 200` from PyPI. If any of these fail, run `wsl --shutdown` from PowerShell, reopen WSL and try again.

### Work in the Linux File System
---

A new WSL terminal often opens in the Windows folder it was launched from, for example `/mnt/c/Users/<WindowsUser>/...`. Move to your Linux home folder before creating anything:

```bash
cd ~
mkdir -p ~/osint-tools && cd ~/osint-tools
pwd    # should print /home/<linux-user>/osint-tools
```

Linux permissions such as `chmod 700` do not apply reliably on `/mnt/c`, and file access across the boundary is slower.

## Step 3: Create the Scripts
---

The scripts are contained in this guide as heredoc blocks: `setup-self-audit.sh` and `self-audit.sh` below, and `results-index.sh` in [Step 10](#step-10-view-results-in-the-browser). Each block writes its file with Linux (LF) line endings.

Do not create these files in a Windows editor and copy them across without converting line endings. A Windows (CRLF) file fails with `/usr/bin/env: 'bash\r': No such file or directory`. In Notepad++ the fix is **Edit > EOL Conversion > Unix (LF)** before saving.

### Option A: Extract from a Saved Markdown Copy
---

This option needs the guide's Markdown source saved as a `.md` file on the Windows side; a page saved from the browser will not work. If you are reading this online, use [Option B](#option-b-paste-the-blocks-manually). With a `.md` copy, WSL can pull all three script blocks out of it directly, which avoids pasting around 280 lines into the terminal.

Find where the guide is saved:

```bash
find /mnt/c/Users/<WindowsUser> -maxdepth 3 -iname 'self-audit-script-wsl-setup*' 2>/dev/null
```

`-maxdepth 3` covers Downloads, Desktop, Documents and OneDrive subfolders. Then run the extraction using the path that `find` printed, in quotes:

```bash
cd ~/osint-tools
GUIDE='/mnt/c/Users/<WindowsUser>/path/to/self-audit-script-wsl-setup.md'
tr -d '\r' < "$GUIDE" \
  | awk '/^cat > ~\/osint-tools\/.*<<.SCRIPT_EOF.$/,/^SCRIPT_EOF$/' \
  | bash
ls -l ~/osint-tools
```

| Stage | Purpose |
|-------|---------|
| `tr -d '\r'` | Strips Windows CR characters, so a guide edited or synced on Windows still works |
| `awk '/^cat > .../,/^SCRIPT_EOF$/'` | Prints only the lines from each `cat > ~/osint-tools/...` line to its closing `SCRIPT_EOF` |
| `bash` | Runs those three `cat` commands, which write the three script files |

Expected result: `setup-self-audit.sh` (about 3.5 KB), `self-audit.sh` (about 4.6 KB) and `results-index.sh` (about 1.6 KB). If `ls` shows `total 0`, check the guide still contains the markers:

```bash
grep -n "SCRIPT_EOF" "$GUIDE"
```

There should be six lines starting `cat >` or `SCRIPT_EOF` at the start of a line. If an editor has reformatted the code blocks, re-download the guide.

### Option B: Paste the Blocks Manually
---

Copy each block below into the terminal, from the `cat >` line through the closing `SCRIPT_EOF` line inclusive. Missing the final `SCRIPT_EOF` line leaves the terminal waiting for more input; type `SCRIPT_EOF` on its own line and press Enter to close it.

### setup-self-audit.sh
---

```bash
cat > ~/osint-tools/setup-self-audit.sh <<'SCRIPT_EOF'
#!/usr/bin/env bash
#
# setup-self-audit.sh
# Installs everything self-audit.sh needs on Ubuntu 23.04+ / Debian 12+ (WSL):
# python3, python3-venv, pipx, Sherlock, Maigret and holehe.
# Also installs self-audit.sh (from the same folder) to ~/.local/bin/self-audit.
# Safe to re-run: re-running reinstalls the tools at their latest versions.
#
# Usage:
#   ./setup-self-audit.sh

set -euo pipefail

log() {
    printf '[%s] [%s] %s\n' "$(date +%H:%M:%S)" "$1" "$2"
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"
RESULTS_DIR="${HOME}/self-audit"

# --- Pre-flight ---------------------------------------------------------------
if [[ ${EUID} -eq 0 ]]; then
    log "ERROR" "Run as your normal user, not root. sudo is used where needed."
    exit 1
fi

if grep -qi microsoft /proc/version 2>/dev/null; then
    log "INFO" "WSL detected"
else
    log "WARNING" "WSL not detected - continuing (Ubuntu/Debian required)"
fi

if ! command -v apt-get >/dev/null 2>&1; then
    log "ERROR" "apt-get not found. This script supports Ubuntu/Debian only."
    exit 1
fi

if [[ -r /etc/os-release ]]; then
    # shellcheck disable=SC1091
    . /etc/os-release
    log "INFO" "Distribution: ${PRETTY_NAME:-unknown}"
fi

# --- System packages ----------------------------------------------------------
log "INFO" "Installing system packages (sudo password required)"
sudo apt-get update
if ! sudo apt-get install -y python3 python3-venv pipx; then
    log "ERROR" "apt install failed. On Ubuntu 22.04 or older see https://pipx.pypa.io for the pip-based pipx install."
    exit 1
fi

if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
    log "ERROR" "Python 3.10+ is required by Maigret. Found: $(python3 --version 2>&1)"
    exit 1
fi
log "INFO" "$(python3 --version 2>&1) OK"

if dpkg -s sherlock >/dev/null 2>&1; then
    log "WARNING" "The apt 'sherlock' package is installed and may shadow the pipx copy."
    log "WARNING" "Sherlock reports some distro packages as broken. Remove it with: sudo apt remove sherlock"
fi

# --- pipx tools ---------------------------------------------------------------
pipx ensurepath
export PATH="${BIN_DIR}:${PATH}"

for pkg in sherlock-project maigret holehe; do
    log "INFO" "Installing ${pkg} (pipx)"
    pipx install --force "${pkg}"
done

# --- Wrapper script -----------------------------------------------------------
mkdir -p "${BIN_DIR}"
if [[ -f "${SCRIPT_DIR}/self-audit.sh" ]]; then
    # Strip any Windows CR characters while copying
    sed 's/\r$//' "${SCRIPT_DIR}/self-audit.sh" > "${BIN_DIR}/self-audit"
    chmod 700 "${BIN_DIR}/self-audit"
    log "INFO" "Installed wrapper: ${BIN_DIR}/self-audit"
else
    log "WARNING" "self-audit.sh not found in ${SCRIPT_DIR} - wrapper not installed"
fi

# --- Results folder -----------------------------------------------------------
mkdir -p "${RESULTS_DIR}"
chmod 700 "${RESULTS_DIR}"
log "INFO" "Results folder: ${RESULTS_DIR} (mode 700)"

# --- Verify -------------------------------------------------------------------
FAILED=0
for bin in sherlock maigret holehe self-audit; do
    if binpath="$(command -v "${bin}")"; then
        log "SUCCESS" "${bin} -> ${binpath}"
    else
        log "ERROR" "${bin} not found on PATH"
        FAILED=1
    fi
done

if [[ ${FAILED} -eq 0 ]]; then
    log "SUCCESS" "Setup complete. Open a new terminal so the PATH change applies everywhere."
else
    log "ERROR" "Setup finished with errors - see above."
fi
exit "${FAILED}"
SCRIPT_EOF
```

### self-audit.sh
---

```bash
cat > ~/osint-tools/self-audit.sh <<'SCRIPT_EOF'
#!/usr/bin/env bash
#
# self-audit.sh
# Runs Sherlock, Maigret and holehe against YOUR OWN usernames and email
# addresses and writes all output to a timestamped folder.
#
# Usage:
#   self-audit -u "handle1,handle2" [-e "you@example.com,old@example.com"] [-o ~/self-audit] [-A]
#
# Requires: sherlock, maigret, holehe on PATH (installed by setup-self-audit.sh)

set -euo pipefail

USERNAMES=""
EMAILS=""
OUTROOT="${HOME}/self-audit"
MAIGRET_ALL=0

usage() {
    cat <<'USAGE'
Usage: self-audit -u user1,user2 [-e email1,email2] [-o output_root] [-A]
  -u  Comma-separated usernames
  -e  Comma-separated email addresses
  -o  Output root (default: ~/self-audit). Keep inside the Linux file system.
  -A  Maigret: check all sites (10,000+) instead of the top 500 (much slower)
  -h  Show this help
USAGE
    exit "${1:-1}"
}

log() {
    printf '[%s] [%s] %s\n' "$(date +%H:%M:%S)" "$1" "$2"
}

# Split a comma-separated list into the named array, trimming spaces, dropping empties
split_list() {
    local input="$1" item
    local -n target="$2"
    local -a parts=()
    target=()
    IFS=',' read -r -a parts <<< "$input"
    for item in "${parts[@]}"; do
        item="${item#"${item%%[![:space:]]*}"}"
        item="${item%"${item##*[![:space:]]}"}"
        if [[ -n "$item" ]]; then
            target+=("$item")
        fi
    done
}

# Make a value safe for use in a file name
safe_name() {
    printf '%s' "${1//[^A-Za-z0-9._-]/_}"
}

while getopts ":u:e:o:Ah" opt; do
    case "$opt" in
        u) USERNAMES="$OPTARG" ;;
        e) EMAILS="$OPTARG" ;;
        o) OUTROOT="$OPTARG" ;;
        A) MAIGRET_ALL=1 ;;
        h) usage 0 ;;
        :) log "ERROR" "Option -$OPTARG needs a value"; usage ;;
        *) log "ERROR" "Unknown option -$OPTARG"; usage ;;
    esac
done

USER_ARR=()
EMAIL_ARR=()
split_list "$USERNAMES" USER_ARR
split_list "$EMAILS" EMAIL_ARR

if [[ ${#USER_ARR[@]} -eq 0 && ${#EMAIL_ARR[@]} -eq 0 ]]; then
    usage
fi

# Expand a leading ~ if the path was passed in quotes
OUTROOT="${OUTROOT/#\~/$HOME}"

if [[ "$OUTROOT" == /mnt/* ]]; then
    log "WARNING" "$OUTROOT is on the Windows file system: slower, and folder permissions may not apply"
fi

for tool in sherlock maigret holehe; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        log "WARNING" "$tool not found on PATH - its step will be skipped"
    fi
done

OUTDIR="${OUTROOT}/$(date +%Y-%m-%d_%H%M%S)"
mkdir -p "$OUTDIR"
chmod 700 "$OUTROOT" "$OUTDIR" 2>/dev/null \
    || log "WARNING" "Could not set mode 700 on $OUTDIR"
log "INFO" "Writing results to $OUTDIR"

# --- Sherlock: all usernames in one run ---------------------------------------
if [[ ${#USER_ARR[@]} -gt 0 ]] && command -v sherlock >/dev/null 2>&1; then
    log "INFO" "Sherlock: ${USER_ARR[*]}"
    mkdir -p "$OUTDIR/sherlock"
    ( cd "$OUTDIR/sherlock" && sherlock --print-found --no-color --csv --folderoutput . "${USER_ARR[@]}" ) \
        2>&1 | tee "$OUTDIR/sherlock/console.log" \
        || log "WARNING" "Sherlock exited with errors"
fi

# --- Maigret: one run per username --------------------------------------------
if [[ ${#USER_ARR[@]} -gt 0 ]] && command -v maigret >/dev/null 2>&1; then
    mkdir -p "$OUTDIR/maigret"
    MAIGRET_OPTS=(--html --no-color --no-progressbar --folderoutput "$OUTDIR/maigret")
    if [[ $MAIGRET_ALL -eq 1 ]]; then
        MAIGRET_OPTS+=(-a)
    fi
    for u in "${USER_ARR[@]}"; do
        log "INFO" "Maigret: $u"
        ( cd "$OUTDIR/maigret" && maigret "$u" "${MAIGRET_OPTS[@]}" ) \
            2>&1 | tee "$OUTDIR/maigret/$(safe_name "$u")_console.log" \
            || log "WARNING" "Maigret exited with errors for $u"
    done
fi

# --- holehe: one run per email ------------------------------------------------
if [[ ${#EMAIL_ARR[@]} -gt 0 ]] && command -v holehe >/dev/null 2>&1; then
    mkdir -p "$OUTDIR/holehe"
    for e in "${EMAIL_ARR[@]}"; do
        log "INFO" "holehe: $e"
        ( cd "$OUTDIR/holehe" && holehe "$e" --no-color --no-clear --csv ) \
            2>&1 | tee "$OUTDIR/holehe/$(safe_name "$e").log" \
            || log "WARNING" "holehe exited with errors for $e"
    done
fi

# --- Summary --------------------------------------------------------------------
log "INFO" "Approximate [+] hit counts per log (confirm each hit manually):"
for f in "$OUTDIR"/*/*.log; do
    [[ -e "$f" ]] || continue
    count="$(grep '^\[+\]' "$f" | grep -vc 'Email used' || true)"
    printf '    %-55s %s\n' "${f#"$OUTDIR"/}" "${count:-0}"
done

log "SUCCESS" "Done. Results: $OUTDIR"
if command -v wslpath >/dev/null 2>&1; then
    log "INFO" "Open in Explorer: explorer.exe \"\$(wslpath -w '$OUTDIR')\""
fi
SCRIPT_EOF
```

Make the scripts executable:

```bash
chmod +x ~/osint-tools/*.sh
```

## Step 4: Run the Setup Script
---

```bash
cd ~/osint-tools
./setup-self-audit.sh
```

What it does, in order:

1. Refuses to run as root, checks for apt, reports the distribution
2. `apt-get install python3 python3-venv pipx`
3. Checks Python is 3.10 or newer
4. Warns if the distribution's `sherlock` package is installed (the Sherlock project reports some third-party distribution packages as broken)
5. `pipx ensurepath`, then `pipx install --force` for `sherlock-project`, `maigret` and `holehe`
6. Copies `self-audit.sh` to `~/.local/bin/self-audit` (stripping any CR characters) with mode 700
7. Creates `~/self-audit` with mode 700
8. Confirms every command resolves on PATH

pipx is used because current Debian and Ubuntu releases block `pip install` into the system Python (PEP 668, `externally-managed-environment` error). pipx gives each tool its own virtual environment and is the install method the Sherlock project lists first.

A successful run ends like this:

```
[12:42:29] [INFO] Installed wrapper: /home/<linux-user>/.local/bin/self-audit
[12:42:29] [INFO] Results folder: /home/<linux-user>/self-audit (mode 700)
[12:42:29] [SUCCESS] sherlock -> /home/<linux-user>/.local/bin/sherlock
[12:42:29] [SUCCESS] maigret -> /home/<linux-user>/.local/bin/maigret
[12:42:29] [SUCCESS] holehe -> /home/<linux-user>/.local/bin/holehe
[12:42:29] [SUCCESS] self-audit -> /home/<linux-user>/.local/bin/self-audit
[12:42:29] [SUCCESS] Setup complete. Open a new terminal so the PATH change applies everywhere.
```

Then reload the shell so the PATH change from `pipx ensurepath` applies:

```bash
source ~/.bashrc
```

Or close the terminal and open a new one.

## Step 5: Verify the Install
---

```bash
command -v sherlock maigret holehe self-audit
sherlock --version
maigret --help | head -5
holehe --help | head -5
self-audit -h
```

Expected: four paths under `/home/<linux-user>/.local/bin/`, version and help output, and the `self-audit` usage text.

## Step 6: Choose Your Inputs
---

### Usernames (-u)
---

A handle is a username used online: the name after the @ or in a profile URL such as `site.com/<handle>`. Sherlock and Maigret do not search for a name; they test whether an account exists at an exact URL for each site. Include:

| Include | Example |
|---------|---------|
| Current usernames | `<handle>` |
| Old or retired usernames | `<old-handle>` |
| Gaming tags and forum names | `<gamertag>` |
| Your email prefix (often reused as a username) | `<email-prefix>` from `<email-prefix>@example.com` |
| Joined-up name variants you may have used | `firstnamelastname`, `firstname.lastname`, `firstname_lastname`, `flastname` |

Distinctive handles give the most reliable results. Name variants are usually common, so treat a hit on them as "check whether this is mine", not as confirmation.

### Email Addresses (-e)
---

holehe checks each address against sites' password reset or registration flows. Include every address you have used, including old ones. Sites store the exact address string you registered with, so if you have used more than one form of the same mailbox (for example the `@gmail.com` and `@googlemail.com` forms of a Google address), include each form; this is a logical inference from how the checks work rather than a documented holehe behaviour.

### Real Names
---

Plain first names (`Firstname`, a nickname) and full names with spaces (`Firstname Lastname`) are poor inputs:

| Input | Problem |
|-------|---------|
| Common first name or nickname | Almost certainly claimed by someone else on most sites, producing hundreds of hits that are not yours |
| Full name with a space | Most sites do not allow spaces in usernames, so the check fails or matches nothing useful |

To find where your real name appears, use a web search for your name in quotes combined with your town, employer or domain, and Google's "Results about you" tool for pages showing your contact details. These are outside the scope of this script.

## Step 7: Run the Audit
---

```bash
self-audit -u "<handle>,<old-handle>,<email-prefix>" \
  -e "you@example.com,old@example.com"
```

| Option | Purpose | Default |
|--------|---------|---------|
| `-u` | Comma-separated usernames | none |
| `-e` | Comma-separated email addresses | none |
| `-o` | Output root folder | `~/self-audit` |
| `-A` | Maigret checks all sites instead of the top 500 | off |
| `-h` | Help | |

At least one of `-u` or `-e` is required. Spaces after commas are tolerated.

Examples:

```bash
# Usernames only
self-audit -u "<handle>"

# Emails only
self-audit -e "you@example.com"

# Full Maigret site list (much slower)
self-audit -u "<handle>" -A
```

Flags passed to each tool:

| Tool | Flags | Effect |
|------|-------|--------|
| Sherlock | `--print-found --no-color --csv --folderoutput .` | Hits only, plain text log, CSV plus per-username text file |
| Maigret | `--html --no-color --no-progressbar --folderoutput <dir>` (`-a` with `-A`) | HTML report into the run folder, clean log |
| holehe | `--no-color --no-clear --csv` | Plain log, no screen clear (keeps `tee` output intact), CSV export |

## Step 8: Review Results
---

Each run creates `~/self-audit/YYYY-MM-DD_HHMMSS/`:

| Path | Contents |
|------|----------|
| `sherlock/console.log` | Sherlock console output |
| `sherlock/<handle>.txt`, `.csv` | Sherlock results per username |
| `maigret/<handle>_console.log` | Maigret console output |
| `maigret/*.html` | Maigret HTML report per username |
| `holehe/<email>.log` | holehe console output (`@` replaced with `_`, e.g. `you_example.com.log`) |
| `holehe/*.csv` | holehe CSV export |

The script prints an approximate count of `[+]` lines per log at the end. A `[+]` line marks a hit in all three tools. Treat each one as a lead to confirm by opening the profile, not as proof the account is yours.

Open the results folder in Windows Explorer from WSL:

```bash
explorer.exe "$(wslpath -w ~/self-audit)"
```

Open a specific Maigret HTML report in the default Windows browser:

```bash
explorer.exe "$(wslpath -w ~/self-audit/<run-folder>/maigret/<report>.html)"
```

From Windows, browse to the folder via:

```
\\wsl.localhost\<distro>\home\<linux-user>\self-audit
```

The `\\wsl.localhost` path only resolves while the distribution is running.

## Step 9: Analyse the Results
---

How to read and act on the output of a run, using the placeholders from the top of this guide.

### Reading the Output
---

Sherlock and Maigret print found sites only. holehe prints every site it checked, each with a status marker:

| Marker | Tool | Meaning |
|--------|------|---------|
| `[+]` | All three | Account found (Sherlock, Maigret) or email registered (holehe) |
| `[-]` | holehe | Email not registered on this site |
| `[x]` | holehe | Rate-limited or blocked; result unknown, check manually |

To have holehe print only `[+]` sites, add `--only-used` to its line in the script. This also hides `[x]` results, so filtering the full log (below) is usually the better option.

### False Positives and the Control Username
---

Some sites return a valid-looking page for any username, so Sherlock and Maigret report a hit regardless of whether the account exists. A hit on a profile-less URL (for example a bare `https://discord.com`) is also not evidence of an account. This is inferred from observed results, not documented tool behaviour.

To identify these sites, include a random control username that nobody will have registered, such as `zq8x7k2m1p`, in `-u`. Any site that reports a hit for the control username is a false positive for every username in that run.

Expect large hit counts for common name variants (`firstnamelastname`, `flastname`). Most of those accounts belong to other people. Distinctive handles and email results are the reliable signals.

### Analysing a Run
---

Work through these in order. Each block can be pasted on its own.

**1. Point a variable at the latest run**

```bash
RUN=$(ls -d ~/self-audit/*/ | tail -1)
echo "$RUN"
ls -R "$RUN" | head -40
```

**2. holehe: sites registered to your email addresses (highest value)**

```bash
grep -H '^\[+\]' "$RUN"/holehe/*.log | grep -v 'Email used'   # skip the legend line
grep -H '^\[x\]' "$RUN"/holehe/*.log    # rate-limited: check by hand
```

**3. Sherlock: hits for one username, with false-positive sites removed**

Populate `NOISE` with the sites that hit for the control username.

```bash
NOISE='SiteA|SiteB|SiteC'
grep -E '^\[\+\]' "$RUN"/sherlock/console.log \
  | grep '<handle>' | grep -Ev "$NOISE"
```

**4. Maigret: console summary and HTML report**

```bash
tail -20 "$RUN"/maigret/<handle>_console.log
ls "$RUN"/maigret/*.html
explorer.exe "$(wslpath -w "$(ls "$RUN"/maigret/*<handle>*.html | head -1)")"
```

The HTML report lists each site found plus any public profile details Maigret extracted (name, bio, location, linked accounts).

**5. Hit counts for every log**

```bash
for f in "$RUN"/*/*.log; do printf '%-60s %s\n' "${f#$RUN}" "$(grep '^\[+\]' "$f" | grep -vc 'Email used')"; done
```

**6. Full re-run of distinctive inputs with a control username**

```bash
self-audit -u "<handle>,<email-prefix>,zq8x7k2m1p" \
  -e "you@example.com,old@example.com" -A
```

### Acting on the Results
---

| Result | Action |
|--------|--------|
| Account is yours and in use | Review its public profile fields; remove address, phone, employer or photos you do not want public; enable MFA |
| Account is yours but unused | Delete or close it through the site's account settings |
| Account is not yours | No action; it is another person using the same name |
| `[x]` in holehe | Check the site manually with that email address |

## Step 10: View Results in the Browser
---

A self-audit run produces a separate log or report per tool and per username, which is slow to review one file at a time. The `results-index.sh` helper builds a single `index.html` page inside the run folder and opens it in the default Windows browser. Run it in WSL as your normal user.

The page contains three sections:

| Section | Content |
|---------|---------|
| holehe | `[+]` (email registered) and `[x]` (rate-limited, check manually) lines per email address |
| Maigret reports | Links to each username's HTML report in the `maigret/` subfolder |
| Sherlock hits | Every `[+]` hit grouped under its `[*] Checking username` heading, with clickable profile URLs |

### Create the Script
---

If you used Option A in Step 3, the script already exists; skip to [Run It](#run-it). Otherwise paste the whole block, from `cat` through the closing `SCRIPT_EOF` line, into the WSL terminal:

```bash
cat > ~/osint-tools/results-index.sh <<'SCRIPT_EOF'
#!/usr/bin/env bash
# results-index.sh - builds index.html for a self-audit run and opens it in the Windows browser.
# Usage: results-index.sh [run-folder]   (default: latest run)
RUN="${1:-$(ls -d "$HOME"/self-audit/*/ 2>/dev/null | tail -1)}"; RUN="${RUN%/}"
[ -d "$RUN" ] || { echo "No self-audit run folder found: ${RUN:-~/self-audit is empty}" >&2; exit 1; }
OUT="$RUN/index.html"
esc() { sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g'; }
links() { esc | sed -E 's#(https?://[^ ]+)#<a href="\1" target="_blank">\1</a>#g'; }
{
echo "<!DOCTYPE html><html><head><meta charset='utf-8'><title>Self-audit $(basename "$RUN")</title>"
echo "<style>body{font-family:sans-serif;max-width:1100px;margin:2em auto}pre{background:#f4f4f4;padding:1em;overflow-x:auto}h2{border-bottom:1px solid #ccc}</style></head><body>"
echo "<h1>Self-audit results: $(basename "$RUN")</h1>"
echo "<h2>holehe: email registered ([+]) and rate-limited ([x])</h2>"
for f in "$RUN"/holehe/*.log; do [ -e "$f" ] || continue
  echo "<h3>$(basename "$f" .log | esc)</h3><pre>"; grep -E '^\[(\+|x)\]' "$f" | grep -v 'Email used' | links; echo "</pre>"; done
echo "<h2>Maigret reports</h2><ul>"
for f in "$RUN"/maigret/*.html; do [ -e "$f" ] || continue
  n=$(basename "$f"); echo "<li><a href=\"maigret/$n\" target=\"_blank\">$(echo "$n" | esc)</a></li>"; done
echo "</ul>"
echo "<h2>Sherlock hits</h2><pre>"
grep -E '^\[(\+|\*)\]' "$RUN"/sherlock/console.log 2>/dev/null | links
echo "</pre></body></html>"
} > "$OUT"
echo "Wrote $OUT"
explorer.exe "$(wslpath -w "$OUT")" || true
SCRIPT_EOF
chmod +x ~/osint-tools/results-index.sh
```

If you download the script from Windows instead, strip the Windows line endings while copying it in:

```bash
tr -d '\r' < /mnt/c/Users/<WindowsUser>/Downloads/results-index.sh > ~/osint-tools/results-index.sh
chmod +x ~/osint-tools/results-index.sh
```

### Run It
---

```bash
# Latest run
~/osint-tools/results-index.sh

# A specific run
~/osint-tools/results-index.sh ~/self-audit/<run-folder>
```

The page is written to `~/self-audit/<run-folder>/index.html`. Because it sits inside the run folder, the relative links to the Maigret reports keep working. To reopen it later without rebuilding:

```bash
explorer.exe "$(wslpath -w ~/self-audit/<run-folder>/index.html)"
```

### How It Works
---

| Step | Command used | Purpose |
|------|--------------|---------|
| Select run | `ls -d ~/self-audit/*/ \| tail -1` | Picks the most recent timestamped folder when no argument is given |
| Filter holehe | `grep -E '^\[(\+\|x)\]'` then `grep -v 'Email used'` | Keeps registered and rate-limited lines, drops `[-]` and holehe's legend line |
| Escape text | `sed` replacing `&`, `<`, `>` | Prevents log content being interpreted as HTML |
| Link URLs | `sed -E 's#(https?://[^ ]+)#<a ...>#g'` | Makes profile URLs clickable |
| Open | `explorer.exe "$(wslpath -w ...)"` | Converts the Linux path to a Windows path and opens it with the default browser |

### Notes
---

- The Sherlock section includes false positives. Sites that report a hit for a random control username should be disregarded for every username in that run.
- The Maigret reports for common name variants can be several MB and slow to open; most of their entries belong to other people.
- `index.html` is overwritten each time the script runs for that folder.

## Maintenance
---

### Update the Tools
---

Site detection rules change often, so update before each run:

```bash
pipx upgrade-all
```

Or re-run `~/osint-tools/setup-self-audit.sh`, which force-reinstalls all three.

### Update the Script After Editing
---

Edit the source copy in `~/osint-tools/self-audit.sh`, then reinstall the PATH copy:

```bash
sed 's/\r$//' ~/osint-tools/self-audit.sh > ~/.local/bin/self-audit && chmod 700 ~/.local/bin/self-audit
```

If you edit from Windows (for example Notepad++ via `\\wsl.localhost\...`), the `sed` step also removes any CRLF line endings.

### Uninstall
---

```bash
pipx uninstall sherlock-project
pipx uninstall maigret
pipx uninstall holehe
rm -f ~/.local/bin/self-audit
rm -rf ~/osint-tools
rm -rf ~/self-audit        # deletes all results
```

## Troubleshooting
---

### WSL Network Endpoint Warning on Launch
---

```
wsl: Failed to create network endpoint with address: '172.x.x.x', assigned new address: '172.y.y.y'
```

Printed by `wsl.exe` while the VM starts, before the shell opens, so it appears even when no command has been run. WSL 2 uses NAT networking by default and tries to reuse the VM's previous address. When that address conflicts with another virtual network on the host (Hyper-V, Docker or a VPN are the usual candidates), a new address is assigned instead. This explanation is inferred from the message text and WSL's documented default of NAT mode.

It only matters if something depends on the old address, such as a hard-coded port proxy or firewall rule. Confirm networking with the checks in [Confirm Network Access](#confirm-network-access); if they pass, carry on.

If the warning recurs and networking breaks:

1. Run `wsl --shutdown` in PowerShell and reopen WSL
2. On Windows 11 22H2 or later, switch to mirrored networking, where WSL shares the host's network interfaces instead of using NAT. Create or edit `%UserProfile%\.wslconfig`:

```ini
[wsl2]
networkingMode=mirrored
```

Then run `wsl --shutdown` and wait about 8 seconds before reopening WSL so the change is picked up.

### Prompt Shows root Instead of Your User
---

If you switched to root during the session (`sudo -i` or `su`), type `exit` to return to your user.

If WSL opens as root every time, set the default user. Inside WSL, as root:

```bash
printf '[user]\ndefault=<linux-user>\n' >> /etc/wsl.conf
```

Then `wsl --shutdown` from PowerShell and reopen.

### Script Files Not Found
---

```
chmod: cannot access 'setup-self-audit.sh': No such file or directory
-bash: ./setup-self-audit.sh: No such file or directory
```

Step 3 has not been completed, so the files do not exist yet. Check with `ls -l ~/osint-tools`, then use [Option A](#option-a-extract-from-a-saved-markdown-copy) or [Option B](#option-b-paste-the-blocks-manually).

### Guide File Not Found from WSL
---

```
-bash: /mnt/c/Users/<WindowsUser>/Downloads/self-audit-script-wsl-setup.md: No such file or directory
```

The guide was saved somewhere else or under a different name, such as `self-audit-script-wsl-setup (1).md` or inside an OneDrive folder. Locate it with the `find` command in Option A. If the file is in OneDrive and the read fails or hangs, it may be a cloud-only placeholder: right-click it in Explorer, choose **Always keep on this device**, and retry.

### Kernel Headers Mount Shows 100 Percent Used
---

`df -h` may show a small device mounted at `/usr/src/linux-headers-<version>-microsoft-standard-WSL2` at 100 percent. This is a fixed-size, read-only image supplied by WSL, so full usage is expected. The figure that matters is the `/` line, which is the distribution's own disk.

### Common Errors
---

| Symptom | Cause | Fix |
|---------|-------|-----|
| `/usr/bin/env: 'bash\r': No such file or directory` | Script saved with Windows CRLF line endings | `sed -i 's/\r$//' <script>` or Notepad++ Edit > EOL Conversion > Unix (LF) |
| `Run as your normal user, not root` | Setup script started from a root shell | `exit` or `su - <linux-user>`, then re-run |
| `command not found: sherlock` (or maigret / holehe / self-audit) after setup | Shell started before `pipx ensurepath` | `source ~/.bashrc` or open a new terminal |
| `error: externally-managed-environment` | `pip install` used against the system Python | Use pipx (the setup script does this) |
| Sherlock behaves oddly or is an old version | Distribution `sherlock` package found before the pipx copy | `sudo apt remove sherlock`, then `command -v sherlock` should show `~/.local/bin` |
| Setup stops with Python version error | Python below 3.10 | Use a current release (`wsl --install -d Debian` or `-d Ubuntu`) |
| Results folder slow, mode 700 not applied | Output root under `/mnt/c` | Use the default `~/self-audit` |
| `-bash: /home/<linux-user>/osint-tools: Is a directory` | A folder path typed on its own as a command | Harmless; use `cd ~/osint-tools` to change into it |
| Terminal shows `>` and waits after pasting a block | Closing `SCRIPT_EOF` line not pasted | Type `SCRIPT_EOF` on its own line and press Enter |
| `\\wsl.localhost\<distro>` not reachable from Windows | Distribution not running | Open the WSL terminal first |
| Many holehe errors or rate-limit results | Sites block automated checks or have changed | Re-run later; check those sites manually; treat results as inconclusive, not negative |
| `wsl --install` shows help text only | WSL present, no distribution | `wsl --list --online`, then `wsl --install -d <distro>` |
| `wsl --install` stuck at 0.0% | Store download issue | `wsl --install --web-download -d <distro>` |

## Script Design Notes
---

`self-audit.sh` started as a basic wrapper that called each tool once with its default options. These are the changes made to it, and why.

| Change | Reason |
|--------|--------|
| Each tool runs from inside its own output folder | Any relative-path output files land in the run folder, not the current directory |
| Maigret uses `--folderoutput <dir>` instead of relying on `./reports` | Explicit report location |
| `--no-color` on all tools, `--no-progressbar` on Maigret, `--no-clear` on holehe | Log files without ANSI escape codes or progress bar noise |
| `2>&1` before `tee` | Errors are captured in the logs as well as shown on screen |
| holehe `--csv` | Machine-readable output alongside the log |
| `split_list` trims spaces and drops empty entries | `-u "a, b"` and trailing commas no longer produce bad arguments |
| `safe_name` for log file names | Replaces anything other than letters, digits, `.`, `_`, `-` with `_` |
| `chmod` failure is a warning, not fatal | `set -e` would otherwise abort on file systems that ignore Linux permissions |
| Warning if output root is under `/mnt/` | Performance and permissions on the Windows file system |
| `-A` option | Opt-in full Maigret site list |
| Seconds added to run folder timestamp | Two runs in the same minute no longer share a folder |
| End-of-run `[+]` count summary | Quick view of where to look first |
| `-h` exits 0, missing option value reported | Clearer usage errors |

## References
---

- Microsoft Learn - How to install Linux on Windows with WSL (`wsl --install`, `--web-download`, `--set-version`, version requirements): https://learn.microsoft.com/windows/wsl/install
- Microsoft Learn - Advanced settings configuration in WSL (`.wslconfig` NAT default and `networkingMode=mirrored`, 50 percent memory default, `wsl.conf` `[user] default`, 8 second restart rule): https://learn.microsoft.com/windows/wsl/wsl-config
- Sherlock Project - GitHub (pipx install, broken third-party packages warning, CLI flags, `--print-found` output format): https://github.com/sherlock-project/sherlock
- Maigret - GitHub (Python 3.10+, 10,000+ sites with top 500 default and `-a`, `--folderoutput`, `--no-color`, `--no-progressbar`, HTML reports): https://github.com/soxoj/maigret
- holehe - GitHub (password reset method, status output, `--no-color`, `--no-clear`, `--csv`, `--only-used` in `holehe/core.py`): https://github.com/megadose/holehe
