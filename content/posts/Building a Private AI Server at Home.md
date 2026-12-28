---
title: "Building a Private AI Server at Home"
date: 2026-12-28
draft: false
description: "How to run an open AI model on a Windows PC with llama.cpp and Open WebUI, reach it privately over Tailscale, start it with one command, protect the sign-in with MFA, and add web search, skills, packet capture analysis and a second PC"
categories: ["AI"]
tags: ["ai", "llm", "self-hosted", "llama-cpp", "open-webui", "tailscale", "powershell", "windows", "mfa", "mcp", "wireshark", "homelab"]
readingTime: true
toc: true
author: "Andrew Jones"
authorBio: "Systems administration and IT infrastructure"
featuredImage: ""
socialShare: true
---

## About This Project
---

### Inspiration
---

[WRITE HERE: why you started this and what you wanted it to do]

### My Setup
---

[WRITE HERE: the hardware and model you chose, and any personal details you are happy to publish]

### What I Learned
---

[WRITE HERE: what surprised you, what was hard and what you would do differently]

## What It Does
---

A Windows PC runs an open AI model on its own graphics card. Other devices reach it over a private Tailscale network, so nothing is opened to the internet and chats stay on the PC, apart from any web searches.

| Part | Job |
|------|-----|
| [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) | Runs the model, with a basic chat page and an API |
| [Open WebUI](https://docs.openwebui.com/getting-started/quick-start/) | A fuller chat page with accounts, file uploads and web search |
| [Tailscale](https://tailscale.com/docs/concepts/tailscale-ip-addresses) | Private, encrypted access from other devices |
| Task Scheduler | Runs both servers in the background |

Steps 1 to 7 give a working, private server. Steps 8 to 15 are optional and can be added later, in any order unless a step says otherwise.

## What You Need
---

- A Windows PC with a graphics card that has a current driver.
- PowerShell 7, opened as administrator.
- Tailscale installed and connected on the PC and on each device that will use it.
- A model in GGUF format that fits the graphics card's memory, with some to spare for the conversation. Hugging Face lists the size of each version on the model's page. [Choosing a Model](#choosing-a-model) explains how to pick one.
- No existing scheduled tasks called `LLM server` or `Open WebUI`, because the scripts replace them.

These scripts are a tidied version of a working set-up. They have not yet been run from start to finish on a clean Windows PC in this form, so run one step at a time and check each result.

## Choosing a Model
---

The model decides most of what the PC can do, so it is worth getting right before installing anything. Three things compete for the graphics card's memory:

| What uses memory | What controls it |
|------------------|------------------|
| The model itself | Its size and version. The file size on Hugging Face is a good guide to how much it needs |
| The conversation, called the context | `Context` in `config.ps1`. A longer context takes more memory |
| Windows and other programs | Close games and other heavy programs before starting the model |

### File Size and Quality
---

Models are published in several compressed versions, with names such as `Q4_K_M`. This is called quantization. It lowers the precision of the model to make the file smaller, and it can also make it faster ([llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/quantize/README.md)). A smaller version usually loses some accuracy, so a sensible starting point is the largest version that still leaves room for the context.

### Context
---

Everything in a chat has to fit in the context: the instructions, the questions, any files, every tool result and the model's own answers. It is counted in tokens, which are short pieces of text.

By default, llama.cpp keeps this memory on the graphics card with the model ([llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)). That is why adding more system memory does not, on its own, give a longer context. The `-ctk q8_0` and `-ctv q8_0` options in Step 3 store it in a smaller format than the default `f16`, in exchange for a little precision.

### The Trade-Offs
---

| Choice | Gain | Cost |
|--------|------|------|
| Larger version of the same model | Usually more accurate | Less room for context |
| Longer context | Bigger files and longer chats | More graphics memory, and long prompts take longer to read |
| Part of the model in system memory | Can run a model that is too big for the card | Usually slower |
| Mixture-of-experts model with `--cpu-moe` | Keeps the expert weights in system memory, which suits a smaller card with plenty of system memory | Needs a model of this type, and enough system memory |

To check a choice, start the model and open **Task Manager > Performance > GPU**. If **Dedicated GPU memory** is almost full, lower `Context` or pick a smaller version. Then try the model on a few real tasks where the right answer is already known, because a published score does not show how it will do on a particular job.

## Step 1: Set the Variables
---

Everything specific to one PC lives in a single file, `config.ps1`. The scripts in the later steps read it, so nothing else needs editing.

```powershell
$Root = 'C:\AI'
New-Item "$Root\bin" -ItemType Directory -Force | Out-Null

@'
$Lab = @{
  Root        = $PSScriptRoot
  TailIP      = '100.x.y.z'                      # this PC's address, from: tailscale ip -4
  ModelPort   = 8081                             # any free port
  WebPort     = 8080                             # any free port
  CapturePort = 8090                             # any free port, only used in Step 12
  Build       = 'bNNNNN'                         # a llama.cpp release number
  Package     = 'vulkan-x64'                     # the build that suits the graphics card
  Model       = 'publisher/model-GGUF:version'   # from the model's Hugging Face page
  Context     = 32768                            # how much text it can work from, in tokens
}
'@ | Set-Content "$Root\config.ps1"

notepad "$Root\config.ps1"
```

Fill in the values and save. Then load them:

```powershell
. C:\AI\config.ps1
```

Run that line again whenever you open a new window during the set-up.

## Step 2: Install llama.cpp
---

Pick a build from the [releases page](https://github.com/ggml-org/llama.cpp/releases). The Vulkan build used here suits AMD cards. NVIDIA cards can use a CUDA build, which also needs the matching `cudart` download from the same page.

```powershell
$zip = "llama-$($Lab.Build)-bin-win-$($Lab.Package).zip"
Invoke-WebRequest "https://github.com/ggml-org/llama.cpp/releases/download/$($Lab.Build)/$zip" -OutFile "$env:TEMP\$zip"
Expand-Archive "$env:TEMP\$zip" "$($Lab.Root)\llama.cpp" -Force
& "$($Lab.Root)\llama.cpp\llama-server.exe" --list-devices
```

The last line should list the graphics card.

## Step 3: Create the Key and Start Script
---

The key stops other devices on the network from using the model without permission.

```powershell
$keys = "$($Lab.Root)\api-key.txt"
if (-not (Test-Path $keys)) { [guid]::NewGuid().ToString('N') | Set-Content $keys -Encoding Ascii }

@'
. "$PSScriptRoot\config.ps1"
Stop-Process -Name llama-server -Force -ErrorAction SilentlyContinue
& "$($Lab.Root)\llama.cpp\llama-server.exe" -hf $Lab.Model `
  --no-mmproj -np 1 -c $Lab.Context -ctk q8_0 -ctv q8_0 `
  --cors-origins localhost --host "127.0.0.1,$($Lab.TailIP)" --port $Lab.ModelPort `
  --api-key-file "$($Lab.Root)\api-key.txt" --log-file "$($Lab.Root)\llm.log"
'@ | Set-Content "$($Lab.Root)\start-llm.ps1"

powershell -ExecutionPolicy Bypass -File "$($Lab.Root)\start-llm.ps1"
```

The first start downloads the model, so it can take a while. It is ready when it shows `listening on`. Press Ctrl+C to stop it.

`--no-mmproj` turns off image input and the `-ctk` and `-ctv` options compress the conversation memory. Both save graphics memory. Many model pages also recommend sampling settings, such as `--temp`, which can be added to the same command.

## Step 4: Allow Access over Tailscale
---

```powershell
foreach ($port in $Lab.ModelPort, $Lab.WebPort) {
  New-NetFirewallRule -DisplayName "AI server $port over Tailscale" -Direction Inbound -Protocol TCP -LocalPort $port -LocalAddress $Lab.TailIP -RemoteAddress 100.64.0.0/10 -Action Allow | Out-Null
}
tailscale set --unattended=true
```

`100.64.0.0/10` is the range Tailscale gives to every network, so these rules do not accept ordinary home network addresses. The last line keeps Tailscale connected when nobody is signed in to Windows. If Windows Firewall asks about either program, choose **Allow**.

## Step 5: Add the ai Command
---

This adds `ai`, `ai stop` and `ai status`. The model runs as a scheduled task, and `ai.cmd` makes the command work in any shell, including over SSH.

```powershell
$action   = New-ScheduledTaskAction -Execute powershell.exe -Argument "-WindowStyle Minimized -ExecutionPolicy Bypass -File `"$($Lab.Root)\start-llm.ps1`""
$who      = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName 'LLM server' -Action $action -Principal $who -Settings $settings -Force | Out-Null

@'
. "$PSScriptRoot\config.ps1"
function ai {
  param([ValidateSet('start','stop','status')][string]$Action = 'start')
  $url = "http://$($Lab.TailIP):$($Lab.ModelPort)"
  $up  = { [bool]((curl.exe -s -m 3 "$url/health") -match '"ok"') }

  if ($Action -eq 'status') { if (& $up) { "Running: $url" } else { 'Not running' }; return }
  if ($Action -eq 'stop') {
    Stop-ScheduledTask -TaskName 'LLM server' -ErrorAction SilentlyContinue
    Stop-Process -Name llama-server -Force -ErrorAction SilentlyContinue
    Start-Sleep 2
    'Stopped'; return
  }

  if (& $up) { "Already running: $url"; return }
  Start-ScheduledTask -TaskName 'LLM server'
  foreach ($i in 1..300) {
    Start-Sleep 1
    if (& $up) { "Ready: $url"; return }
    if ($i -gt 5 -and "$((Get-ScheduledTask -TaskName 'LLM server').State)" -ne 'Running') { break }
  }
  Write-Warning 'The model did not start. Last lines of the log:'
  Get-Content "$($Lab.Root)\llm.log" -Tail 8
}
'@ | Set-Content "$($Lab.Root)\ai.ps1"

'@powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -Command ". ''%~dp0..\ai.ps1''; ai %*"' | Set-Content "$($Lab.Root)\bin\ai.cmd" -Encoding Ascii

$path = [Environment]::GetEnvironmentVariable('Path', 'User')
if ("$path" -notlike "*$($Lab.Root)\bin*") { [Environment]::SetEnvironmentVariable('Path', "$path;$($Lab.Root)\bin".TrimStart(';'), 'User') }
```

Open a new window and run `ai`. When it says `Ready`, open the address it shows and enter the key from `api-key.txt`.

The task runs only while that Windows user is signed in. Locking the screen is fine.

### Why It Uses a Scheduled Task
---

A program started from an SSH session on Windows normally closes when the session ends, because OpenSSH groups everything the session started and closes it together ([OpenSSH for Windows source](https://github.com/PowerShell/openssh-portable/blob/latestw_all/contrib/win32/win32compat/w32-doexec.c)). Task Scheduler runs the model outside that session, so it should stay up after disconnecting.

Windows OpenSSH also opens the Command Prompt by default ([Microsoft](https://learn.microsoft.com/windows-server/administration/openssh/openssh-server-configuration)), so commands saved in a PowerShell profile are not available there. `ai.cmd` avoids that.

## Step 6: Add Open WebUI
---

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) first, then Open WebUI. The download is several GB.

```powershell
powershell -ExecutionPolicy Bypass -c "irm https://astral.sh/uv/install.ps1 | iex"
& "$HOME\.local\bin\uv.exe" tool install --python 3.12 open-webui
```

Give it its own key, a start script, a task and a `webui` command:

```powershell
$keyFile = "$($Lab.Root)\webui-key.txt"
$secret  = "$($Lab.Root)\webui-secret.txt"
if (-not (Test-Path $keyFile)) { [guid]::NewGuid().ToString('N') | Set-Content $keyFile -NoNewline -Encoding Ascii }
if (-not (Test-Path $secret))  { "$([guid]::NewGuid().ToString('N'))$([guid]::NewGuid().ToString('N'))" | Set-Content $secret -NoNewline -Encoding Ascii }
$key = Get-Content $keyFile
if ((Get-Content "$($Lab.Root)\api-key.txt") -notcontains $key) { Add-Content "$($Lab.Root)\api-key.txt" -Value '# Open WebUI', $key -Encoding Ascii }

@'
. "$PSScriptRoot\config.ps1"
$env:DATA_DIR             = "$($Lab.Root)\webui-data"
$env:WEBUI_SECRET_KEY     = Get-Content "$($Lab.Root)\webui-secret.txt"
$env:OPENAI_API_BASE_URLS = "http://127.0.0.1:$($Lab.ModelPort)/v1"
$env:OPENAI_API_KEYS      = Get-Content "$($Lab.Root)\webui-key.txt"
$env:CORS_ALLOW_ORIGIN    = "http://$($Lab.TailIP):$($Lab.WebPort)"
$env:ENABLE_OLLAMA_API    = 'false'
$env:ENABLE_TITLE_GENERATION        = 'false'
$env:ENABLE_TAGS_GENERATION         = 'false'
$env:ENABLE_FOLLOW_UP_GENERATION    = 'false'
$env:ENABLE_AUTOCOMPLETE_GENERATION = 'false'
$env:PYTHONUTF8           = '1'
New-Item $env:DATA_DIR -ItemType Directory -Force | Out-Null
if (Test-Path "$PSScriptRoot\start-captures.ps1") { & "$PSScriptRoot\start-captures.ps1" }
& "$HOME\.local\bin\open-webui.exe" serve --host $Lab.TailIP --port $Lab.WebPort 2>&1 | Tee-Object "$($Lab.Root)\webui.log"
'@ | Set-Content "$($Lab.Root)\start-webui.ps1"

$action   = New-ScheduledTaskAction -Execute powershell.exe -Argument "-WindowStyle Minimized -ExecutionPolicy Bypass -File `"$($Lab.Root)\start-webui.ps1`""
$who      = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName 'Open WebUI' -Action $action -Principal $who -Settings $settings -Force | Out-Null

@'
. "$PSScriptRoot\config.ps1"
function webui {
  param([ValidateSet('start','stop')][string]$Action = 'start')
  if ($Action -eq 'stop') {
    Stop-ScheduledTask -TaskName 'Open WebUI' -ErrorAction SilentlyContinue
    Get-NetTCPConnection -LocalPort $Lab.WebPort, $Lab.CapturePort -State Listen -ErrorAction SilentlyContinue |
      Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { Stop-Process -Id $_ -Force }
    'Stopped'; return
  }
  Start-ScheduledTask -TaskName 'Open WebUI'
  "Starting: http://$($Lab.TailIP):$($Lab.WebPort)"
}
'@ | Set-Content "$($Lab.Root)\webui.ps1"

'@powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -Command ". ''%~dp0..\webui.ps1''; webui %*"' | Set-Content "$($Lab.Root)\bin\webui.cmd" -Encoding Ascii
```

The four `GENERATION` lines turn off automatic titles, tags, follow-up questions and autocomplete, because each one gives the model extra work. The `start-captures.ps1` line does nothing until [Step 12](#step-12-analyse-packet-captures).

Run `ai stop`, then `ai`, so the server reads the new key. Then run `webui`. The first start can take a few minutes.

Open the address it shows and **create an account straight away**, because the first person to sign up becomes the administrator.

## Step 7: Secure the Sign-In
---

Open WebUI has multi-factor sign-in built in ([Open WebUI](https://docs.openwebui.com/features/authentication-access/mfa/)).

1. Save a copy of `webui-secret.txt` in a password manager. If it is lost or changed later, the stored authenticator cannot be read.
2. In the admin **Settings > Authentication**, switch on **Require an authenticator for all users** and save.
3. Sign in again, scan the QR code and save the recovery codes in the password manager.

Tailscale has no MFA of its own, so turn it on for the account used to sign in to Tailscale ([Tailscale](https://tailscale.com/docs/multifactor-auth)).

The recovery codes each work once. Keep them somewhere other than the phone that holds the authenticator.

## Step 8: Use It from a Phone
---

1. Install Tailscale on the phone, sign in to the same account and connect.
2. Open the address that `webui` shows, starting with `http://`. An `https://` address will not work with this set-up.
3. Sign in with the Open WebUI account and an authenticator code.

Use the IP address rather than the PC's Tailscale name. `CORS_ALLOW_ORIGIN` in `start-webui.ps1` lists the addresses that may connect, and only the IP address is in it. Other addresses can be added, separated by semicolons ([Open WebUI](https://docs.openwebui.com/troubleshooting/broken-page-or-replies)).

The browser may show "Not secure". Tailscale encrypts the traffic between the devices, but the browser cannot see that ([Tailscale](https://tailscale.com/docs/how-to/set-up-https-certificates.md)).

### If It Says Connection Lost
---

| When it appears | Most likely cause | What to do |
|-----------------|-------------------|------------|
| After switching apps or locking the screen | The phone paused the page to save battery, which closes its live connection ([Open WebUI issue 24293](https://github.com/open-webui/open-webui/issues/24293)) | Wait a few seconds or refresh. Allowing the browser to run in the background may help |
| When moving between Wi-Fi and mobile data | Tailscale is reconnecting | Wait, then refresh |
| Again and again with the page open | A reconnecting fault on plain `http` addresses, fixed in version 0.14.3 ([issue 36701](https://github.com/open-webui/open-webui/issues/36701), [release notes](https://github.com/open-webui/open-webui/blob/main/CHANGELOG.md)) | Update Open WebUI, as shown in [Quick Reference](#quick-reference) |

## Step 9: Start at Sign-In
---

By default, nothing starts until `ai` and `webui` are run. To start both when that Windows user signs in, run this in an administrator window:

```powershell
$trigger = New-ScheduledTaskTrigger -AtLogOn -User ([Security.Principal.WindowsIdentity]::GetCurrent().Name)
$trigger.Delay = 'PT30S'
Set-ScheduledTask -TaskName 'LLM server' -Trigger $trigger | Out-Null
Set-ScheduledTask -TaskName 'Open WebUI' -Trigger $trigger | Out-Null

Get-ScheduledTask -TaskName 'LLM server','Open WebUI' | Select-Object TaskName, State, @{n='Delay';e={$_.Triggers.Delay}}
```

Both rows should show `PT30S`. That is a 30-second wait after sign-in ([Microsoft](https://learn.microsoft.com/windows/win32/taskschd/logontrigger-delay)), which gives Tailscale time to connect, because both servers listen on its address.

- The servers start at sign-in, not when the PC boots.
- The model fills graphics memory every time. Run `ai stop` before playing a game.
- Running the blocks in Step 5 or Step 6 again removes the trigger, so repeat this step afterwards.

## Step 10: Turn On Web Search
---

A local model only knows what was in its training data. Open WebUI can search for it, and the DDGS option needs no API key ([Open WebUI](https://docs.openwebui.com/features/web-search/)).

1. As the administrator, open the admin **Settings > Web Search** and switch on **Web Search**.
2. Set **Web Search Engine** to **DDGS**.
3. Leave **DDGS Backend** on **Auto (Random)**, which is the default and the most reliable choice. It spreads searches across several search engines. Choosing one engine limits who sees them, but searches fail if that engine refuses them ([Open WebUI](https://docs.openwebui.com/features/chat-conversations/web-search/providers/ddgs/)).
4. Set **Concurrent Requests** to `1`, which should make it less likely that searches are refused for being too fast.
5. Switch on **Web Search Confirmation** if it is shown, so it asks before the first search in a chat.
6. Save.

To use it, start a new chat, click **+** by the message box and switch on **Web Search**. It applies to that chat only.

### What It Sends Out
---

| Sent to | What they see |
|---------|---------------|
| The search engine | The search words, and the home connection's public IP address |
| Each site the model opens | The same IP address, and the page requested |

The model writes the search words from the chat, so anything in the chat could end up in a search. Keep web search off in any chat that holds private documents, client details or packet captures. Web pages can also contain hidden text meant to steer a model, so check the links before acting on an answer.

## Step 11: Add a Skill
---

A skill is a set of written instructions for one kind of job. The model loads it when it fits, so the same rules do not have to be typed each time ([Open WebUI](https://docs.openwebui.com/features/skills/)).

This example turns rough notes into a tidy support ticket. Save it as `ticket-notes.md`:

```text
---
name: ticket-notes
description: Use when asked to turn rough notes into a support ticket update.
---

# Ticket Notes

Rewrite the notes using these headings, in this order:

1. Issue: what the user reported, in one sentence.
2. Checks: what was tested and the result of each test.
3. Fix: what was changed, with the exact commands or settings.
4. Next step: who does what, or "None".

Rules:

- Use only facts from the notes. Write "Not recorded" when something is missing.
- Never include passwords, keys or codes. Replace them with "[removed]".
- Keep it under 150 words.
```

1. Go to **Workspace > Skills**, open the menu beside **Create** and choose **Import**.
2. Pick the file, check the preview and create it. The name and description are read from the top of the file.
3. In a chat, type `$`, pick `ticket-notes` and paste some rough notes.

To have a skill ready in every new chat with a model, open **Workspace > Models**, edit the model and select it under **Skills**.

Three things make a skill work better:

- **A clear description.** The model uses it to decide when to load the skill.
- **An example or a fixed layout.** Smaller models tend to copy a pattern more reliably than they follow a general rule.
- **A stated level of detail.** If the skill only says what to leave out, expect short answers.

Read any skill from someone else before importing it, because the model will follow what it says.

## Step 12: Analyse Packet Captures
---

[PcapIQ](https://pypi.org/project/pcapiq/) lets a model ask questions of a saved capture through `tshark`, the command-line version of Wireshark. The capture is read on the PC and is not uploaded. The project describes itself as alpha, so treat its answers as leads to check.

PcapIQ is a local program that uses the Model Context Protocol (MCP), a common way to give models tools. Open WebUI cannot start that kind of program itself ([Open WebUI](https://docs.openwebui.com/features/extensibility/mcp.md)), so [mcpo](https://github.com/open-webui/mcpo) sits between them:

```text
Open WebUI  >  mcpo (this PC only, with a key)  >  PcapIQ  >  tshark  >  the capture file
```

### Install the Tools
---

```powershell
webui stop
winget install --id WiresharkFoundation.Wireshark -e
& "$HOME\.local\bin\uv.exe" tool install pcapiq
& "$HOME\.local\bin\uv.exe" tool install mcpo
& "$HOME\.local\bin\pcapiq.exe" doctor
```

`doctor` should report that `tshark` was found. A silent Wireshark install leaves out Npcap, the driver that records traffic, but saved captures can still be opened ([Wireshark](https://www.wireshark.org/docs/wsug_html_chunked/ChBuildInstallWinInstall.html)).

### Create the Start Script
---

```powershell
. C:\AI\config.ps1
$capKey = "$($Lab.Root)\captures-key.txt"
if (-not (Test-Path $capKey)) { [guid]::NewGuid().ToString('N') | Set-Content $capKey -NoNewline -Encoding Ascii }

@'
. "$PSScriptRoot\config.ps1"
Get-NetTCPConnection -LocalPort $Lab.CapturePort -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
$env:MCPO_API_KEY    = Get-Content "$($Lab.Root)\captures-key.txt"
$env:PCAPIQ_TOOLSETS = 'core,packets'
$options = "--host 127.0.0.1 --port $($Lab.CapturePort) --strict-auth --name Captures -- `"$HOME\.local\bin\pcapiq.exe`""
Start-Process "$HOME\.local\bin\mcpo.exe" -ArgumentList $options -NoNewWindow -RedirectStandardOutput "$($Lab.Root)\captures-out.log" -RedirectStandardError "$($Lab.Root)\captures.log"
Remove-Item Env:MCPO_API_KEY
'@ | Set-Content "$($Lab.Root)\start-captures.ps1"

webui
```

`start-webui.ps1` runs this script when it exists, so the capture tools start and stop with `webui`.

If mcpo runs on the same PC as Open WebUI, start it with `--host 127.0.0.1` and an `--api-key`, so other devices cannot use it. The script does both: `MCPO_API_KEY` sets the key without showing it on the command line, and `--strict-auth` makes every page need it ([mcpo source](https://github.com/open-webui/mcpo/blob/main/src/mcpo/__init__.py)).

Check that it is running, and copy the key:

```powershell
$k = Get-Content "$($Lab.Root)\captures-key.txt"
(Invoke-RestMethod "http://127.0.0.1:$($Lab.CapturePort)/openapi.json" -Headers @{ Authorization = "Bearer $k" }).paths.PSObject.Properties.Name.Count
$k | Set-Clipboard
```

It should print the number of tools, which was 20 with PcapIQ 0.2.0. If it fails, look in `captures.log`.

### Connect It in Open WebUI
---

1. Open the admin **Settings > Integrations**. Next to **Connectors**, click **+** and choose **OpenAPI** ([Open WebUI](https://docs.openwebui.com/features/tools/openapi-servers.md)).
2. Set the URL to `http://127.0.0.1:` followed by the `CapturePort` value, such as `http://127.0.0.1:8090`.
3. Set **Auth** to **Bearer**, paste the key and name it `Captures`.
4. In **Function Name Filter List**, enter `!export_filtered_capture_post`. This removes the only tool that writes files.
5. Leave **Access** private, so only administrators can use it.
6. Click **Verify Connection**, then **Save**.

### Ask About a Capture
---

Start a new chat, switch on **Captures** under **+ > Tools** and leave web search off. Give the path to the file instead of attaching it. The file must be on the PC that runs Open WebUI.

Begin with an overview:

```text
Load C:\path\to\capture.pcapng and give me an overview: how long it covers, the top talkers and the main protocols. Return at most 50 packets per call.
```

Then ask one narrow question at a time:

```text
Using the same capture, list the failed TCP connections. Give the display filter and frame numbers for each finding, and say if something can't be determined.
```

- Asking for the display filter and frame numbers makes each finding quick to check in Wireshark.
- By default, the tools run without asking first. They can open any capture that the Windows account can read.

### Check the Answer
---

`tshark` gives Wireshark's own figures for the same file:

```powershell
$ts  = 'C:\Program Files\Wireshark\tshark.exe'
$cap = 'C:\path\to\capture.pcapng'
& $ts -r $cap -q -z conv,ip | Select-Object -First 15
& $ts -r $cap -Y 'dns.flags.response == 0' | Select-Object -First 20
```

The first command lists the busiest conversations, and the second lists DNS lookups with their frame numbers ([tshark manual](https://www.wireshark.org/docs/man-pages/tshark.html)). Compare both with the model's answer before acting on it.

## Step 13: Stop Long Chats Overfilling the Model
---

Tool results count towards the context as well. Large captures can overfill the model's context, and the model server then refuses the request with a message like this:

```text
request (N tokens) exceeds the available context size (N tokens), try increasing it
```

Raising `Context` is rarely the answer, because it takes more graphics memory. Open WebUI allows each tool result up to 100,000 characters by default ([Open WebUI](https://docs.openwebui.com/features/tools/)), and does not shorten long chats unless told to ([Open WebUI](https://docs.openwebui.com/troubleshooting/slow-or-cut-off/)). Both can be changed in the admin **Settings > Features**:

| Setting | Suggested value | What it does |
|---------|-----------------|--------------|
| **Tool Output Limit** | `20000` | Cuts off any longer tool result, in characters. It applies to every tool, including web pages |
| **Context Compaction** | On | Summarises older messages when a chat gets long |
| **Context Compaction Model** | **Current Model** | Each model summarises its own chats |
| **Token Threshold** | About 60% of `Context`. For `32768`, use `20000` | When to start summarising. With two models, use the smaller context |
| **Token Cap** | About 60% of the largest context in use | The highest threshold that any one model can be given |
| **Retained Messages** | `40` | The percentage of recent messages kept word for word, from 10 to 50. It is not a number of tokens |

If only **Tool Output Limit** is showing, switch on **Context Compaction** first.

The 60% figure and the limit of `20000` are judgements that leave room for the answer, not measured values. A summary can also drop details such as frame numbers, so note the ones that matter.

How the work is split makes as much difference as the settings:

1. Start a new chat for each capture or document.
2. Ask for an overview first, then one narrow question at a time.
3. Put a limit in the request, such as `Return at most 50 packets per call`.

## Step 14: Add a Second PC
---

A second PC can run its own model and appear in the same Open WebUI list. Only the main PC needs Open WebUI.

**On the second PC**, follow Steps 1 to 5 with its own values in `config.ps1`. Then make a key for the main PC to use:

```powershell
. C:\AI\config.ps1
$key = [guid]::NewGuid().ToString('N')
Add-Content "$($Lab.Root)\api-key.txt" -Value '# Open WebUI on the main PC', $key -Encoding Ascii
$key | Set-Clipboard
ai stop
ai
```

**On the main PC**, check that it can be reached. Replace the address and port with the second PC's values:

```powershell
curl.exe -sS http://100.x.y.z:8081/health
```

It should print `{"status":"ok"}`. Then add it in Open WebUI ([Open WebUI](https://docs.openwebui.com/getting-started/quick-start/connect-a-provider/starting-with-llama-cpp/)):

1. Go to the admin **Settings > Connections**, click **+** and choose **OpenAI-Compatible (Chat Completions)**.
2. Set the URL to the second PC's address and port, ending in `/v1`.
3. Set **Auth** to **Bearer**, paste the key and save.
4. Start a new chat and pick the new model from the list.

### How the Two Models Share the Work
---

| Job | Where to send it |
|-----|------------------|
| Work that has to be right | The more accurate model |
| Quick questions, summaries and bulk jobs | The faster model |
| A long job while the main model is busy | The other PC |

Each server handles one request at a time, because `start-llm.ps1` uses `-np 1`. Two PCs can therefore answer two chats at once.

Open WebUI runs the tools itself and passes the results to whichever model is chosen. This means that the model on the second PC can work on a capture stored on the main PC, without copying the file.

## Step 15: Let One Model Use the Other
---

**Not tested yet.** Open WebUI can let a model hand part of a job to a second model run, called a sub-agent, and use the result ([Open WebUI](https://docs.openwebui.com/features/chat/agent-tools/)). With two PCs, the more accurate model could lead while the faster one does the searching.

1. Switch it on in the admin **Settings > Subagents**. It is off by default.
2. In **Workspace > Models**, edit the lead model. Check that **Builtin Tools** is on and function calling is not set to **Legacy**.
3. Add the helper model to its **Subagents** list. If this list and the admin list are both empty, the sub-agent uses the current model.
4. Add instructions to the lead model's **System Prompt**, such as:

```text
You can start sub-agents. Use one for long documents, packet captures or work that splits into parts. Choose the helper model explicitly, run one at a time and give it one narrow task. Check its findings yourself before answering, and say which ones you could not confirm. If you are a sub-agent, ignore this paragraph and do the task you were given.
```

Ask for one sub-agent at a time, because each server handles one request at a time.

## Optional Extras
---

| Extra | What it adds |
|-------|--------------|
| [MCPVault](https://github.com/bitbonsai/mcpvault) | Search of an Obsidian vault from the llama.cpp chat page. Add `--read-only`, because it can otherwise edit and delete notes |
| [OpenCode](https://opencode.ai/docs/) | Lets the model work on a folder of scripts from the terminal |

MCPVault is started by llama.cpp itself, through a settings file named with `--mcp-servers-config`. That option is experimental and should not be used where untrusted people can reach the server ([llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)).

## Check That It Works
---

Run this on the server PC while the model is running:

```powershell
. C:\AI\config.ps1
$url = "http://$($Lab.TailIP):$($Lab.ModelPort)"
$key = Get-Content "$($Lab.Root)\api-key.txt" | Where-Object { $_ -and $_ -notlike '#*' } | Select-Object -First 1
$ask = @{ messages = @(@{ role = 'user'; content = 'Reply with the word ready.' }) } | ConvertTo-Json -Depth 5

curl.exe -sS "$url/health"
(Invoke-RestMethod "$url/v1/chat/completions" -Method Post -ContentType 'application/json' -Headers @{ Authorization = "Bearer $key" } -Body $ask).choices[0].message.content
try { Invoke-RestMethod "$url/v1/chat/completions" -Method Post -ContentType 'application/json' -Body $ask } catch { "Without a key: $($_.Exception.Message)" }
Get-NetFirewallRule -DisplayName 'AI server * over Tailscale' | Select-Object DisplayName, Enabled, Action
```

| Check | Good result |
|-------|-------------|
| Health | `{"status":"ok"}`. This page needs no key ([llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)) |
| Request with a key | A short reply from the model |
| Request without a key | An error that mentions `401` |
| Firewall rules | Two rules, enabled and set to `Allow` |

Then test from another device on Tailscale: open both addresses, sign in and send a message. Last, turn Tailscale off on that device and check that neither address opens.

## Quick Reference
---

| Command | What it does |
|---------|--------------|
| `ai` | Starts the model and waits until it is ready |
| `ai status` | Shows whether the model is running |
| `ai stop` | Stops the model and frees the graphics card |
| `webui` | Starts Open WebUI, and the capture tools if they are set up |
| `webui stop` | Stops both |
| `tailscale status` | Lists the connected devices |

To update Open WebUI:

```powershell
. C:\AI\config.ps1
webui stop
Copy-Item "$($Lab.Root)\webui-data" "$($Lab.Root)\webui-data-backup-$(Get-Date -Format yyyyMMdd-HHmm)" -Recurse
& "$HOME\.local\bin\uv.exe" tool upgrade open-webui
webui
```

| File in the `Root` folder | Purpose |
|---------------------------|---------|
| `config.ps1` | All the settings |
| `start-llm.ps1`, `start-webui.ps1`, `start-captures.ps1` | Start scripts |
| `api-key.txt` | Keys that may use the model |
| `webui-key.txt`, `captures-key.txt` | Keys used by Open WebUI |
| `webui-secret.txt` | Protects the MFA data. Never change it |
| `webui-data` | Accounts, chats and uploaded files |
| `llm.log`, `webui.log`, `captures.log` | Logs |

## Troubleshooting
---

### The Request Exceeds the Context Size
---

The chat has grown larger than the model can hold, most likely because of large tool results. Start a new chat, then apply [Step 13](#step-13-stop-long-chats-overfilling-the-model).

### Invalid API Key
---

The key is not in that PC's `api-key.txt`, or the model has not been restarted since it was added. Run `ai stop`, then `ai`. Each PC has its own key file. A few of these lines in the log are normal when a new device opens the page, because it asks for data before a key has been entered.

### Another Device Cannot Connect
---

Check from the other device first:

```powershell
Test-NetConnection 100.x.y.z -Port 8081
```

If it fails, look for block rules on the server PC. Choosing **Cancel** when Windows Firewall asks about a program creates them, and a block rule overrides an allow rule ([Microsoft](https://learn.microsoft.com/windows/security/operating-system-security/network-security/windows-firewall/rules)).

```powershell
Get-NetFirewallApplicationFilter | Where-Object { $_.Program -like '*\llama-server.exe' -or $_.Program -like '*\python*.exe' } |
  Get-NetFirewallRule | Select-Object DisplayName, Direction, Action
```

Delete any `Block` rule for the model server or for the Python that runs Open WebUI. Also check that the address starts with `http://` and that both devices show in `tailscale status`.

### A Port Is Already in Use
---

```powershell
. C:\AI\config.ps1
Get-NetTCPConnection -LocalPort $Lab.ModelPort, $Lab.WebPort, $Lab.CapturePort -State Listen -ErrorAction SilentlyContinue |
  Select-Object LocalPort, @{n='Program';e={(Get-Process -Id $_.OwningProcess).ProcessName}}
```

If another program holds a port, change that value in `config.ps1`. For `ModelPort` or `WebPort`, run Step 4 again as well. A saved Open WebUI connection keeps its old port, so change that under the admin **Settings > Connections** or **Settings > Integrations**.

### A Custom Model Loses Its Base Model
---

A custom model in **Workspace > Models** is built on a base model from a connection. The base can go missing from the list, most likely because Open WebUI loaded the list while the model server was off or still starting.

1. Run `ai status` and wait for the model to be ready.
2. Open the admin **Settings > Connections**, save the connection again and refresh the page.
3. If it is still missing, run `webui stop`, then `webui`.

Do not pick a different base just to fill the box, because the custom model would then run on that one.

### The Model Stops by Itself
---

If the model closes in the middle of a job, check whether the graphics driver reported a fault. On an NVIDIA card:

```powershell
Get-WinEvent -FilterHashtable @{ LogName='System'; ProviderName='nvlddmkm' } -MaxEvents 5 -ErrorAction SilentlyContinue |
  Select-Object TimeCreated, Id
```

An event at the same time as the crash, such as ID 153, points to the graphics card or its driver and not the model. Windows resets a card that stops responding, and programs lose what they had in its memory ([Microsoft](https://learn.microsoft.com/windows-hardware/drivers/display/timeout-detection-and-recovery)). Common suggestions are to remove any overclock or undervolt, and to check temperatures and the power supply ([Microsoft Q&A](https://learn.microsoft.com/en-us/answers/questions/1855498/game-crashes-and-system-lock-ups-related-to-nvlddm)). Then run `ai` to start the model again.

### The Model Cannot See a Capture
---

Check that **Captures** is switched on under **+ > Tools** for that chat, and that the file is on the PC running Open WebUI. If the path contains spaces, copy the file to a simple path and try again.

### The ai Command Is Not Recognised over SSH
---

The SSH service has most likely not picked up the new `Path` yet. Run `Restart-Service sshd` as an administrator at the PC, then reconnect.

### The Phone with the Authenticator Is Lost
---

Use a recovery code at sign-in. If those are lost too, reset MFA on the server PC with the account's email address ([Open WebUI](https://docs.openwebui.com/features/authentication-access/mfa/)):

```powershell
. C:\AI\config.ps1
$env:DATA_DIR         = "$($Lab.Root)\webui-data"
$env:WEBUI_SECRET_KEY = Get-Content "$($Lab.Root)\webui-secret.txt"
$env:FROM_INIT_PY     = 'true'
$env:PYTHONUTF8       = '1'
& "$HOME\.local\bin\open-webui.exe" mfa reset 'you@example.com' --reason 'Lost phone'
```

It prints a recovery token that works once and lasts 30 minutes. The `FROM_INIT_PY` line avoids a `Static asset source directory not found` error in version 0.14.3. This command has been tested on Linux only.

## Undo It
---

This removes the tasks, firewall rules, commands and programs, but keeps the folder with the chats and keys. Run it in an administrator PowerShell 7 window:

```powershell
. C:\AI\config.ps1
webui stop
ai stop
Unregister-ScheduledTask -TaskName 'LLM server','Open WebUI' -Confirm:$false
Get-NetFirewallRule -DisplayName 'AI server * over Tailscale' | Remove-NetFirewallRule
foreach ($tool in 'open-webui','mcpo','pcapiq') { & "$HOME\.local\bin\uv.exe" tool uninstall $tool }

$path = [Environment]::GetEnvironmentVariable('Path', 'User') -split ';' | Where-Object { $_ -and $_ -ne "$($Lab.Root)\bin" }
[Environment]::SetEnvironmentVariable('Path', ($path -join ';'), 'User')
```

- `uv` prints an error for any tool that was never installed, which can be ignored.
- To stop Tailscale running while nobody is signed in, use `tailscale set --unattended=false`.
- Remove Wireshark and Tailscale in **Settings > Apps** if they are no longer needed.
- Downloaded models are kept outside this folder and can be large. `llama-server.exe --cache-list` lists them.

Deleting the `Root` folder is the last step. It permanently removes every chat, uploaded file and key, so copy anything worth keeping first.

## Security Notes
---

- Do not forward either port to the internet.
- Never publish or commit `config.ps1`, `api-key.txt`, `webui-key.txt`, `captures-key.txt` or `webui-secret.txt`.
- Web searches leave the PC. Keep private details out of any chat that uses them.
- Packet captures can hold passwords, addresses and names. Keep the capture connector private to administrators, and web search off in the same chat.
- Give each device or service its own key, so one can be removed without changing the others.
- Use MFA on both Open WebUI and the Tailscale account. The llama.cpp page is protected only by its key and Tailscale.
- A local model can still be confidently wrong. Check its answers before acting on them.

## References
---

- llama.cpp - Server guide: https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md
- llama.cpp - Quantization: https://github.com/ggml-org/llama.cpp/blob/master/tools/quantize/README.md
- llama.cpp - Releases: https://github.com/ggml-org/llama.cpp/releases
- Astral - Installing uv: https://docs.astral.sh/uv/getting-started/installation/
- Open WebUI - Quick start: https://docs.openwebui.com/getting-started/quick-start/
- Open WebUI - Two-factor sign-in: https://docs.openwebui.com/features/authentication-access/mfa/
- Open WebUI - Web search: https://docs.openwebui.com/features/web-search/
- Open WebUI - DDGS: https://docs.openwebui.com/features/chat-conversations/web-search/providers/ddgs/
- Open WebUI - Skills: https://docs.openwebui.com/features/skills/
- Open WebUI - Tools: https://docs.openwebui.com/features/tools/
- Open WebUI - MCP: https://docs.openwebui.com/features/extensibility/mcp.md
- Open WebUI - OpenAPI connectors: https://docs.openwebui.com/features/tools/openapi-servers.md
- Open WebUI - Slow or cut-off replies: https://docs.openwebui.com/troubleshooting/slow-or-cut-off/
- Open WebUI - Page or replies broken: https://docs.openwebui.com/troubleshooting/broken-page-or-replies
- Open WebUI - Connect llama.cpp: https://docs.openwebui.com/getting-started/quick-start/connect-a-provider/starting-with-llama-cpp/
- Open WebUI - Agent tools and sub-agents: https://docs.openwebui.com/features/chat/agent-tools/
- Open WebUI - Issue 24293, connection lost on mobile: https://github.com/open-webui/open-webui/issues/24293
- Open WebUI - Issue 36701, reconnecting on plain http: https://github.com/open-webui/open-webui/issues/36701
- Open WebUI - Release notes: https://github.com/open-webui/open-webui/blob/main/CHANGELOG.md
- MCPVault: https://github.com/bitbonsai/mcpvault
- OpenCode - Documentation: https://opencode.ai/docs/
- PcapIQ: https://pypi.org/project/pcapiq/
- mcpo: https://github.com/open-webui/mcpo
- mcpo - Command options: https://github.com/open-webui/mcpo/blob/main/src/mcpo/__init__.py
- Wireshark - Windows installation: https://www.wireshark.org/docs/wsug_html_chunked/ChBuildInstallWinInstall.html
- Wireshark - tshark manual: https://www.wireshark.org/docs/man-pages/tshark.html
- Microsoft - New-NetFirewallRule: https://learn.microsoft.com/powershell/module/netsecurity/new-netfirewallrule
- Microsoft - Windows Firewall rules: https://learn.microsoft.com/windows/security/operating-system-security/network-security/windows-firewall/rules
- Microsoft - Register-ScheduledTask: https://learn.microsoft.com/powershell/module/scheduledtasks/register-scheduledtask
- Microsoft - Set-ScheduledTask: https://learn.microsoft.com/powershell/module/scheduledtasks/set-scheduledtask
- Microsoft - Sign-in trigger delay: https://learn.microsoft.com/windows/win32/taskschd/logontrigger-delay
- Microsoft - OpenSSH server configuration: https://learn.microsoft.com/windows-server/administration/openssh/openssh-server-configuration
- Microsoft - Graphics card timeout and recovery: https://learn.microsoft.com/windows-hardware/drivers/display/timeout-detection-and-recovery
- Microsoft Q&A - nvlddmkm event 153: https://learn.microsoft.com/en-us/answers/questions/1855498/game-crashes-and-system-lock-ups-related-to-nvlddm
- OpenSSH for Windows - Session source code: https://github.com/PowerShell/openssh-portable/blob/latestw_all/contrib/win32/win32compat/w32-doexec.c
- Tailscale - IP addresses: https://tailscale.com/docs/concepts/tailscale-ip-addresses
- Tailscale - Run unattended: https://tailscale.com/docs/how-to/run-unattended
- Tailscale - HTTPS certificates: https://tailscale.com/docs/how-to/set-up-https-certificates.md
- Tailscale - Multifactor authentication: https://tailscale.com/docs/multifactor-auth
