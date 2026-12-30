---
title: "Building a Private AI Server at Home"
date: 2026-12-28
draft: true
description: "Run an open AI model on a Windows PC with llama.cpp and Open WebUI, reach it privately over Tailscale, and add search, tools and a second model"
categories: ["AI"]
tags: ["ai", "llm", "self-hosted", "llama-cpp", "open-webui", "tailscale", "powershell", "windows", "mfa", "mcp", "wireshark", "obsidian", "homelab"]
readingTime: true
toc: true
author: "Andrew Jones"
authorBio: "Systems administration and IT infrastructure"
featuredImage: "/images/posts/output_ascii_final.png"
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

A Windows PC runs an open AI model on its own graphics card. Other devices reach it over a private Tailscale network, so nothing is opened to the internet and chats stay on your own devices, apart from any web searches.

| Part | Job |
|------|-----|
| [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) | Runs the model, with a basic chat page and an API |
| [Open WebUI](https://docs.openwebui.com/getting-started/quick-start/) | A fuller chat page with accounts, file uploads and web search |
| [Tailscale](https://tailscale.com/docs/concepts/tailscale-ip-addresses) | Private, encrypted access from other devices |
| Task Scheduler | Runs both servers in the background |

Steps 1 to 7 give a working, private server. Steps 8 to 19 are optional and can be added later, in any order unless a step says otherwise.

## What You Need
---

- A Windows PC with a graphics card that has a current driver.
- A Windows account that is itself an administrator, and that is used to sign in to the PC.
- PowerShell 7, the Visual C++ runtime and Tailscale. [Install These First](#install-these-first) covers all three.
- Tailscale on each device that will use the server, signed in to the same account.
- Enough free disk space. Open WebUI takes several GB, and each model takes the size shown on its page.
- A model in GGUF format that fits the graphics card's memory, with some to spare for the conversation. Hugging Face lists the size of each version on the model's page. [Choosing a Model](#choosing-a-model) explains how to pick one.
- No scheduled tasks called `LLM server` or `Open WebUI` that belong to something else. The scripts check for this.

### Install These First
---

llama.cpp's Windows download does not include the Visual C++ runtime files that it needs, and a new PC may not have them. The first line installs PowerShell's standard installer package ([Microsoft](https://learn.microsoft.com/powershell/scripting/install/install-powershell-on-windows)). Run this in **Terminal (Admin)**, from a right-click on the Start button:

```powershell
winget install --id Microsoft.PowerShell -e --source winget --installer-type wix
winget install --id Microsoft.VCRedist.2015+.x64 -e --source winget
winget install --id Tailscale.Tailscale -e --source winget
```

A message that a program is already installed is fine. Without `winget`, use the [Visual C++ download page](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist), the PowerShell page above and [Tailscale's site](https://tailscale.com/download). Open Tailscale and sign in before going further.

### Which Window to Use
---

**Set-up blocks:** search for **PowerShell 7** in the Start menu, right-click it and choose **Run as administrator**. Use that window for every block in this post, unless it says otherwise.

**Everyday commands:** once set up, use an ordinary window for `ai`, `webui`, `llm-bench` and `gpu-apps`.

| Needs an administrator window | Why |
|-------------------------------|-----|
| Step 4, and removing the firewall rules | Changes Windows Firewall |
| The task blocks in Steps 5, 6 and 9, and removing the tasks | Creates, changes or removes a scheduled task |
| Installing programs with `winget` | Windows may ask for approval |

Two kinds of account need care:

- **A standard account.** If Windows asks for a different account's password, the window opens as that other account. The settings, tasks and commands would then belong to the wrong user. Sign in to Windows with an administrator account instead.
- **The built-in account called Administrator.** By default, Windows gives every program that it runs full rights ([Microsoft](https://learn.microsoft.com/windows/security/application-security/application-control/user-account-control/settings-and-configuration)), so the servers would have them too. An ordinary administrator account is safer.

### What Has Been Tested
---

These scripts are a general version of a working set-up, rewritten so that they don't depend on one PC. They have not yet been run from start to finish on a clean Windows PC in this form, so run one step at a time and check each result.

| Part | How far it has been tested |
|------|----------------------------|
| The method in Steps 1 to 7, 10, 12 and 16 | In use on Windows, with scripts written for those PCs |
| Two models from one server, the `live` link and an own build | Working on one Windows PC with an AMD card |
| A model on one PC using a model on another ([Step 15](#step-15-let-one-model-use-the-other)) | Worked with the capture tools, after one retry |
| Starting `ai` and `webui` from a window without administrator rights | Not confirmed. All the testing on Windows was done with administrator rights |
| The general scripts in this post | Checked for errors. The start, `ai`, build-switching and `llm-bench` logic was also run on Linux with a real llama.cpp server, using stand-ins for the Windows-only parts |
| The build script in Step 19 | Its checks, download and merge were run on Linux with the real llama.cpp source. The compile step was a stand-in |
| NVIDIA, Intel, processor-only and ARM set-ups with these scripts | Not tested. They follow llama.cpp's own documentation |
| Steps marked **Not tested yet** | Not run at all |

## How the Scripts Fit Together
---

Every script reads its settings from one file, `config.ps1`. Nothing else holds an address, port, folder or model name, so the same scripts work on a different PC once that file is filled in.

```text
config.ps1            settings for this PC, read by every script

ai      > scheduled task "LLM server" > start-llm.ps1   > live > builds\<version>\llama-server.exe
webui   > scheduled task "Open WebUI" > start-webui.ps1 > Open WebUI
                                                        > start-captures.ps1  (only if Step 12 was done)
                                                        > start-notes.ps1     (only if Step 16 was done)
```

They all follow the same pattern:

1. **Check first.** A script looks for the things that it needs, and stops with a reason before changing anything if one is missing.
2. **Detect where possible.** Addresses, installed programs and existing keys are looked up. Anything that can't be looked up is a setting in `config.ps1`.
3. **Safe to run again.** Existing keys, chats and settings are kept. Scripts, tasks and firewall rules are replaced by a fresh copy.
4. **Easy to undo.** Each breakdown ends with how to reverse that step, and [Undo It](#undo-it) removes everything.

Most blocks are wrapped in `& { ... }`. This makes PowerShell treat the block as one unit, so an error stops the whole block and not just one line of it.

### Check the PC First
---

This block only reads. It shows what the later steps will find:

```powershell
& {
  $me    = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
  $ports = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object LocalPort -in 8080, 8081, 8090, 8091
  [pscustomobject]@{
    PowerShell    = "$($PSVersionTable.PSVersion)"
    Account       = $me.Identity.Name
    Administrator = $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    Processor     = $env:PROCESSOR_ARCHITECTURE
    MemoryGB      = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
    TailscaleIP   = if (Get-Command tailscale -ErrorAction SilentlyContinue) { tailscale ip -4 | Select-Object -First 1 } else { 'Tailscale not found' }
    VisualCpp     = Test-Path "$env:SystemRoot\System32\vcruntime140_1.dll"
    Winget        = [bool](Get-Command winget -ErrorAction SilentlyContinue)
    PortsInUse    = ($ports.LocalPort | Sort-Object -Unique) -join ', '
    TaskClash     = (Get-ScheduledTask -TaskName 'LLM server', 'Open WebUI' -ErrorAction SilentlyContinue).TaskName -join ', '
    CommandClash  = (Get-Command ai, webui -ErrorAction SilentlyContinue).Name -join ', '
  } | Format-List

  Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0*' -ErrorAction SilentlyContinue |
    Where-Object { $_.'HardwareInformation.qwMemorySize' } |
    Select-Object @{n='GraphicsCard';e={$_.DriverDesc}}, @{n='MemoryGB';e={[math]::Round($_.'HardwareInformation.qwMemorySize' / 1GB, 1)}} | Format-Table

  Get-PSDrive -PSProvider FileSystem | Where-Object Free | Select-Object Name, @{n='FreeGB';e={[math]::Round($_.Free / 1GB)}} | Format-Table
}
```

| Result | What to do |
|--------|------------|
| `PowerShell` is below 7 | Install PowerShell 7 and open that instead |
| `Administrator` is `False` | Open the window again with **Run as administrator** |
| `Account` is not the account you sign in with | See [Which Window to Use](#which-window-to-use) before going further |
| `VisualCpp` is `False` | Install the Visual C++ runtime, as in [Install These First](#install-these-first) |
| `Processor` is `ARM64` | Use an `arm64` package in Step 2. This has not been tested |
| `TailscaleIP` is empty or not found | Install Tailscale and connect before Step 1 |
| `PortsInUse` lists a number | Choose a different port for that setting in Step 1 |
| `TaskClash` or `CommandClash` lists a name | Something on the PC already uses it. Steps 5 and 6 refuse to replace a task that belongs to another folder |
| `Winget` is `False` | Install the programs from their own websites instead |

The card's memory is read from its driver entry in the registry, because the usual Windows query cannot report more than 4 GB. An old driver entry may also be listed.

## Choosing a Model
---

The model decides most of what the PC can do, so it is worth getting right before installing anything. Three things compete for the graphics card's memory:

| What uses memory | What controls it |
|------------------|------------------|
| The model itself | Its size and version. The file size on Hugging Face is a good guide to how much it needs |
| The conversation, called the context | `Context` in `config.ps1`. A longer context takes more memory |
| Windows and other programs | Close games and other heavy programs before starting the model |

### Find a Model
---

Models that llama.cpp can run are in GGUF format, and [Hugging Face can list only those](https://huggingface.co/models?library=gguf). The `Model` setting in Step 1 is the page's name, a colon and the version, such as `publisher/model-GGUF:Q4_K_M`. If the version is left out, llama.cpp looks for `Q4_K_M` ([llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)).

| Purpose | `Model` | `Context` | `Extra` |
|---------|---------|-----------|---------|
| Prove that the set-up works, on almost any PC | `ggml-org/gemma-3-1b-it-GGUF:Q4_K_M`, about 0.8 GB ([Hugging Face](https://huggingface.co/ggml-org/gemma-3-1b-it-GGUF)) | `8192` | `@()` |
| The first model measured in Step 17, on a 16 GB card | `unsloth/Muse-Glimmer-1.5-30B-GGUF:UD-IQ3_XXS` | `65536` | `@('-fitt', '256', '--temp', '1.0', '--top-p', '0.95', '--top-k', '64')` |

Starting with the small one is quicker, because a mistake shows up before a large download. Its answers are not good enough for real work, so change `Model` once everything runs, then run `ai stop` and `ai`.

### File Size and Quality
---

Models are published in several compressed versions, with names such as `Q4_K_M`. This is called quantization. It lowers the precision of the model to make the file smaller, and it can also make it faster ([llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/quantize/README.md)). A smaller version usually loses some accuracy, so a sensible starting point is the largest version that still leaves room for the context.

### Context
---

Everything in a chat has to fit in the context: the instructions, the questions, any files, every tool result and the model's own answers. It is counted in tokens, which are short pieces of text.

By default, llama.cpp keeps this memory on the graphics card with the model ([llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)). That is why adding more system memory does not, on its own, give a longer context. The `-ctk q8_0` and `-ctv q8_0` options in Step 3 store it in a smaller format than the default `f16`, in exchange for a little precision.

How much a longer context costs depends on the model. On the PC described in [Step 17](#what-made-a-difference), doubling the context of a mixture-of-experts model from 65,536 to 131,072 took about 1 GB more graphics memory, and the speed only fell from 91.5 to 89.5 tokens per second. On the other model, a larger version with the longer context no longer fitted on the card and ran at less than half the speed. Measure each one with `llm-bench`.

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

Change the `$Root` line if the files should go on another drive. Models are stored separately, in the Hugging Face or llama.cpp cache, unless the `LLAMA_CACHE` environment variable says otherwise.

```powershell
& {
  $ErrorActionPreference = 'Stop'
  $Root = 'C:\AI'   # any drive and folder, without spaces

  if ($Root -match '\s') { throw 'Choose a folder without spaces.' }
  New-Item "$Root\bin", "$Root\builds" -ItemType Directory -Force | Out-Null
  [Environment]::SetEnvironmentVariable('AI_ROOT', $Root, 'User')
  $env:AI_ROOT = $Root

  $ip = if (Get-Command tailscale -ErrorAction SilentlyContinue) { tailscale ip -4 | Select-Object -First 1 }
  if (-not $ip) { $ip = '100.x.y.z'; Write-Warning 'No Tailscale address found. Fill in TailIP by hand.' }

  if (Test-Path "$Root\config.ps1") { Write-Warning 'config.ps1 already exists, so it was kept.' }
  else {
@'
$Lab = @{
  Root        = $PSScriptRoot
  Tools       = "$HOME\.local\bin"               # where uv puts programs, from: uv tool dir --bin
  TailIP      = 'TAILSCALE-IP'                   # this PC's address, from: tailscale ip -4
  ModelPort   = 8081                             # any free port
  WebPort     = 8080                             # any free port
  CapturePort = 8090                             # any free port, only used in Step 12
  NotesPort   = 8091                             # any free port, only used in Step 16
  Vault       = 'C:\path\to\vault'               # the Obsidian vault folder, only used in Step 16
  Build       = 'bNNNNN'                         # a llama.cpp release number
  Package     = 'vulkan-x64'                     # the build that suits the graphics card
  Model       = 'publisher/model-GGUF:version'   # from the model's Hugging Face page
  Context     = 32768                            # how much text it can work from, in tokens
  Extra       = @()                              # extra options for this model, such as @('--temp', '1.0')
}
'@.Replace('TAILSCALE-IP', $ip) | Set-Content "$Root\config.ps1" -Encoding utf8BOM
  }
  notepad "$Root\config.ps1"
}
```

Fill in the values and save. Then load them and check what was read:

```powershell
. "$env:AI_ROOT\config.ps1"
$Lab
```

Run the first of those lines again whenever you open a new window during the set-up.

### How to Choose Each Value
---

| Setting | How to find the right value |
|---------|-----------------------------|
| `Root` | Set by the script. It is always the folder that holds `config.ps1` |
| `Tools` | Where uv puts the programs that it installs. Leave it, unless `uv tool dir --bin` prints a different folder after Step 6 |
| `TailIP` | Filled in automatically. Each PC has its own |
| The four ports | Leave them, unless the check above listed one as in use |
| `Vault` | Only needed for Step 16 |
| `Build`, `Package` | See [Step 2](#step-2-install-llamacpp) |
| `Model`, `Context` | See [Choosing a Model](#choosing-a-model). Start with a small context and raise it later |
| `Extra` | The options that the model's page recommends. Each option and each value is a separate item in quotes |

### How the Set-Up Script Works
---

1. It refuses a folder name with spaces, because some of the later commands pass paths as plain text.
2. It creates the folders and saves the location as `AI_ROOT`, a setting for that Windows user. Every later block starts from `AI_ROOT`, which is why none of them names a drive.
3. It asks Tailscale for this PC's address and puts it in the new file.
4. It writes `config.ps1` only if there isn't one, so running it again never loses settings. The file is saved in a format that both PowerShell 7 and the older Windows PowerShell read correctly, even if a folder name has accented letters.

**To undo it:** delete the folder and remove `AI_ROOT`, as shown in [Undo It](#undo-it).

## Step 2: Install llama.cpp
---

llama.cpp publishes several Windows builds of each release. Pick the one that suits the graphics card:

| Graphics card | `Package` | Notes |
|---------------|-----------|-------|
| AMD, Intel or NVIDIA | `vulkan-x64` | Works across vendors, so it is the simplest place to start |
| NVIDIA | `cuda-13.5-x64` or `cuda-12.4-x64` | The script also downloads the matching CUDA files. The numbers change over time |
| None | `cpu-x64` | Slow, but useful for testing the rest of the set-up |

This lists the newest release and its Windows packages. The same list is on the [releases page](https://github.com/ggml-org/llama.cpp/releases):

```powershell
$release = (Invoke-RestMethod 'https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=1')[0]
$release.tag_name
$release.assets.name -match '^llama-.*-bin-win-' -replace '^llama-.*-bin-win-(.+)\.zip$', '$1'
```

Put the release number in `Build` and the package name in `Package`, save `config.ps1`, then run this block. It creates two small scripts, installs the build and puts it in use:

```powershell
& {
  $ErrorActionPreference = 'Stop'
  . "$env:AI_ROOT\config.ps1"

@'
. "$PSScriptRoot\config.ps1"
$ErrorActionPreference = 'Stop'
$ProgressPreference    = 'SilentlyContinue'
if ($Lab.Build -notmatch '^b\d+$') { throw 'Set Build in config.ps1 to a release number, such as b12345.' }

$name = "$($Lab.Build)-$($Lab.Package)"
$dest = "$($Lab.Root)\builds\$name"
if (Test-Path "$dest\llama-server.exe") { "Already downloaded: $name" }
else {
  $files = @("llama-$($Lab.Build)-bin-win-$($Lab.Package).zip")
  if ($Lab.Package -like 'cuda-*') { $files += "cudart-llama-bin-win-$($Lab.Package).zip" }
  if (Test-Path "$dest.new") { Remove-Item "$dest.new" -Recurse -Force }
  foreach ($file in $files) {
    "Downloading $file"
    $zip = Join-Path ([IO.Path]::GetTempPath()) $file
    Invoke-WebRequest "https://github.com/ggml-org/llama.cpp/releases/download/$($Lab.Build)/$file" -OutFile $zip
    Expand-Archive $zip "$dest.new" -Force
    Remove-Item $zip
  }
  if (-not (Test-Path "$dest.new\llama-server.exe")) { throw 'The download has no llama-server.exe. Nothing was installed.' }
  Rename-Item "$dest.new" $name
  "Installed: $name"
}
'@ | Set-Content "$($Lab.Root)\install-llama.ps1"

@'
param([string]$Name)
. "$PSScriptRoot\config.ps1"
$ErrorActionPreference = 'Stop'
$builds = "$($Lab.Root)\builds"
$link   = "$($Lab.Root)\live"
$saved  = "$($Lab.Root)\previous-build.txt"

$item = Get-Item $link -ErrorAction SilentlyContinue
if ($item -and $item.LinkType -ne 'Junction') { throw "$link is a real folder, not a link. Nothing was changed." }
$now  = if ($item) { Split-Path "$($item.Target)" -Leaf }
$prev = if (Test-Path $saved) { Get-Content $saved | Select-Object -First 1 }

if (-not $Name) {
  Get-ChildItem $builds -Directory | ForEach-Object {
    [pscustomobject]@{ Build = $_.Name; Status = if ($_.Name -eq $now) { 'in use' } elseif ($_.Name -eq $prev) { 'previous' } else { '' } }
  }
  return
}

if ($Name -eq 'previous') { if ($prev) { $Name = $prev } else { throw 'No earlier build is recorded.' } }
if (-not (Test-Path "$builds\$Name\llama-server.exe")) { throw "There is no build called $Name. Run this without a name to list them." }
if ($Name -eq $now) { "Already in use: $Name"; return }
if (Get-Process llama-server -ErrorAction SilentlyContinue | Where-Object Path -like "$($Lab.Root)\*") { throw 'The model is running. Run: ai stop' }

if ($item) { [IO.Directory]::Delete($link) }
try { New-Item -ItemType Junction -Path $link -Target "$builds\$Name" | Out-Null }
catch {
  if ($now) { New-Item -ItemType Junction -Path $link -Target "$builds\$now" | Out-Null }
  throw "Could not switch, so nothing has changed. $_"
}
if ($now) { Set-Content $saved $now }
"Now in use: $Name"
'@ | Set-Content "$($Lab.Root)\use-build.ps1"

  & "$($Lab.Root)\install-llama.ps1"
  & "$($Lab.Root)\use-build.ps1" "$($Lab.Build)-$($Lab.Package)"
  & "$($Lab.Root)\live\llama-server.exe" --list-devices
}
```

The last line should list the graphics card. With the `cpu-x64` package, no card is listed. If nothing at all is printed, or Windows reports a missing `VCRUNTIME140` or `MSVCP140` file, install the Visual C++ runtime from [Install These First](#install-these-first) and run the last line again.

### How the Install Scripts Work
---

`install-llama.ps1` downloads a build:

1. It checks that `Build` looks like a release number, then builds the download address from `Build` and `Package`.
2. It unpacks into a temporary folder ending in `.new`, and renames it only when `llama-server.exe` is really there. A broken download is never mistaken for a working build.
3. Each version gets its own folder under `builds`, so installing a new one never overwrites the one in use.

`use-build.ps1` chooses which build runs:

1. `live` is a junction, which is a folder that points to another folder ([Microsoft](https://learn.microsoft.com/windows/win32/fileio/hard-links-and-junctions)). The start script always uses `live`, so changing version never means editing a script.
2. It checks that the build exists, that `live` really is a link and that the model has stopped.
3. It removes the link, creates the new one and records the old name. Only the link is deleted, never the build behind it. If the new link can't be made, it puts the old one back.

**To undo it:** `& "$env:AI_ROOT\use-build.ps1" previous` returns to the earlier build. Without a name, the script lists every build.

## Step 3: Create the Key and Start Script
---

The key stops other devices on the network from using the model without permission.

```powershell
& {
  $ErrorActionPreference = 'Stop'
  . "$env:AI_ROOT\config.ps1"
  $keys = "$($Lab.Root)\api-key.txt"
  if (-not (Test-Path $keys)) { [guid]::NewGuid().ToString('N') | Set-Content $keys -Encoding Ascii }

@'
. "$PSScriptRoot\config.ps1"
$log = "$($Lab.Root)\llm.log"
function Stop-WithReason($Text) { Set-Content $log $Text; Write-Warning $Text; exit 1 }

if (-not (Test-Path "$($Lab.Root)\live\llama-server.exe")) { Stop-WithReason 'No llama.cpp build is in use. Repeat Step 2.' }

foreach ($i in 1..30) {
  $ready = Get-NetIPAddress -IPAddress $Lab.TailIP -ErrorAction SilentlyContinue
  if ($ready) { break }
  Start-Sleep 2
}
if (-not $ready) { Stop-WithReason "This PC does not have the address $($Lab.TailIP). Connect Tailscale, or correct TailIP in config.ps1." }

Get-Process llama-server -ErrorAction SilentlyContinue | Where-Object Path -like "$($Lab.Root)\*" | Stop-Process -Force

if (Test-Path "$($Lab.Root)\models.ini") { $model = @('--models-preset', "$($Lab.Root)\models.ini", '--models-max', '1') }
else { $model = @('-hf', $Lab.Model, '--no-mmproj', '-np', '1', '-c', $Lab.Context, '-ctk', 'q8_0', '-ctv', 'q8_0') + $Lab.Extra }

& "$($Lab.Root)\live\llama-server.exe" $model `
  --cors-origins localhost --host "127.0.0.1,$($Lab.TailIP)" --port $Lab.ModelPort `
  --api-key-file "$($Lab.Root)\api-key.txt" --log-file $log
'@ | Set-Content "$($Lab.Root)\start-llm.ps1"
}

powershell -ExecutionPolicy Bypass -File "$env:AI_ROOT\start-llm.ps1"
```

The first start downloads the model, so it can take a while. It is ready when it shows `listening on`. Open `http://127.0.0.1:8081` on the same PC, or use your own `ModelPort`, enter the key from `api-key.txt` in the page's settings and send a message.

Then press Ctrl+C to stop it, before going on. Otherwise this copy keeps running with administrator rights, and `ai stop` in an ordinary window may not be able to close it.

### How the Start Script Works
---

1. It checks that a build is in use, then waits up to a minute for this PC's Tailscale address. That matters at sign-in, when Tailscale may still be connecting.
2. If a check fails, it writes the reason to `llm.log`, because nobody sees the window when a scheduled task runs it. The `ai` command shows that log.
3. It stops an earlier copy of the model, but only one that was started from this folder. Other programs that use llama.cpp are left alone.
4. It starts one model from `config.ps1`. If a `models.ini` file exists, it offers the models in that file instead. [Step 18](#step-18-offer-two-models-from-one-pc) uses this.

| Option | Why it is there |
|--------|-----------------|
| `-hf` | Downloads the model from Hugging Face the first time, then uses the saved copy |
| `--no-mmproj` | Turns off image input, which saves graphics memory |
| `-np 1` | Handles one request at a time, so the whole context is available to it |
| `-c` | The context size, from `Context` |
| `-ctk q8_0`, `-ctv q8_0` | Compress the conversation memory, which also saves graphics memory |
| `--cors-origins localhost` | Stops other websites open in a browser from using the server |
| `--host` | Listens on this PC and its Tailscale address only, not on the home network |
| `--api-key-file` | Refuses requests that don't have a key from the file |

Every option is described in the [llama.cpp server guide](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md). The key is only created if there isn't one, so running the block again does not lock out existing devices.

**To undo it:** delete `start-llm.ps1`. To replace a key, delete its line in `api-key.txt`, add a new one and restart the model.

## Step 4: Allow Access over Tailscale
---

```powershell
& {
  $ErrorActionPreference = 'Stop'
  . "$env:AI_ROOT\config.ps1"
  if ($Lab.TailIP -notmatch '^100\.\d+\.\d+\.\d+$') { throw 'TailIP in config.ps1 is not a Tailscale address. Nothing was changed.' }

  Get-NetFirewallRule -DisplayName 'AI server * over Tailscale' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
  foreach ($port in $Lab.ModelPort, $Lab.WebPort) {
    New-NetFirewallRule -DisplayName "AI server $port over Tailscale" -Direction Inbound -Protocol TCP -LocalPort $port -LocalAddress $Lab.TailIP -RemoteAddress 100.64.0.0/10 -Action Allow | Out-Null
  }
  tailscale set --unattended=true
  Get-NetFirewallRule -DisplayName 'AI server * over Tailscale' | Select-Object DisplayName, Enabled, Action
}
```

It should list two rules, one for each port.

`100.64.0.0/10` is the range Tailscale gives to every network, so these rules do not accept ordinary home network addresses. The `--unattended` line keeps Tailscale connected when nobody is signed in to Windows. If Windows Firewall asks about either program, choose **Allow**.

### How the Firewall Script Works
---

1. It checks that `TailIP` looks like a Tailscale address, because a rule for the wrong address would not work.
2. It removes its own earlier rules by name, so running it again after changing a port leaves no old openings behind.
3. It adds one rule for each port. Each rule names both ends: this PC's Tailscale address, and the Tailscale range that may connect.

It makes no change to the router and does not depend on the home network's addresses, so the same rules work anywhere that the PC can reach Tailscale.

**To undo it:** `Get-NetFirewallRule -DisplayName 'AI server * over Tailscale' | Remove-NetFirewallRule`

## Step 5: Add the ai Command
---

This adds `ai`, `ai stop` and `ai status`. The model runs as a scheduled task, and `ai.cmd` makes the command work in any shell, including over SSH.

```powershell
& {
  $ErrorActionPreference = 'Stop'
  . "$env:AI_ROOT\config.ps1"
  $old = Get-ScheduledTask -TaskName 'LLM server' -ErrorAction SilentlyContinue
  if ($old -and "$($old.Actions.Arguments)" -notlike "*$($Lab.Root)\*") { throw 'A task called LLM server already belongs to another set-up. Nothing was changed.' }

  $action   = New-ScheduledTaskAction -Execute powershell.exe -Argument "-WindowStyle Minimized -ExecutionPolicy Bypass -File `"$($Lab.Root)\start-llm.ps1`""
  $who      = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
  $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
  Register-ScheduledTask -TaskName 'LLM server' -Action $action -Principal $who -Settings $settings -Force | Out-Null

@'
. "$PSScriptRoot\config.ps1"
function ai {
  param([ValidateSet('start','stop','status')][string]$Action = 'start')
  $url  = "http://$($Lab.TailIP):$($Lab.ModelPort)"
  $ini  = "$($Lab.Root)\models.ini"
  $wait = (Test-Path $ini) -and (Select-String $ini -Pattern '^\s*load-on-startup\s*=\s*true' -Quiet)

  $up     = { [bool]((curl.exe -s -m 3 "$url/health") -match '"ok"') }
  $models = {
    $key = Get-Content "$($Lab.Root)\api-key.txt" | Where-Object { $_ -and $_ -notlike '#*' } | Select-Object -First 1
    try { (Invoke-RestMethod "$url/v1/models" -Headers @{ Authorization = "Bearer $key" } -TimeoutSec 5).data } catch { }
  }
  $loaded = { (& $models | Where-Object { -not $_.status -or $_.status.value -eq 'loaded' }).id -join ', ' }

  if ($Action -eq 'status') { if (& $up) { "Running: $url ($(& $loaded))" } else { 'Not running' }; return }
  if ($Action -eq 'stop') {
    Stop-ScheduledTask -TaskName 'LLM server' -ErrorAction SilentlyContinue
    Get-Process llama-server -ErrorAction SilentlyContinue | Where-Object Path -like "$($Lab.Root)\*" | Stop-Process -Force
    Start-Sleep 2
    'Stopped'; return
  }

  if (& $up) { "Already running: $url ($(& $loaded))"; return }
  try { Start-ScheduledTask -TaskName 'LLM server' -ErrorAction Stop }
  catch { Write-Warning "Windows could not start the task. $($_.Exception.Message)"; return }
  foreach ($i in 1..300) {
    Start-Sleep 1
    if ((& $up) -and (-not $wait -or (& $loaded))) { "Ready: $url ($(& $loaded))"; return }
    if ($wait -and (& $models | Where-Object { $_.status.failed })) { break }
    if ($i -gt 5 -and "$((Get-ScheduledTask -TaskName 'LLM server').State)" -ne 'Running') { break }
  }
  Write-Warning 'The model is not ready. Last lines of the log:'
  Get-Content "$($Lab.Root)\llm.log" -Tail 8
}
'@ | Set-Content "$($Lab.Root)\ai.ps1"

  '@powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -Command ". ''%~dp0..\ai.ps1''; ai %*"' | Set-Content "$($Lab.Root)\bin\ai.cmd" -Encoding Ascii

  $path = [Environment]::GetEnvironmentVariable('Path', 'User')
  if ("$path" -notlike "*$($Lab.Root)\bin*") { [Environment]::SetEnvironmentVariable('Path', "$path;$($Lab.Root)\bin".TrimStart(';'), 'User') }
}
```

Open a new, ordinary PowerShell 7 window and run `ai`. When it says `Ready`, open the address it shows and enter the key from `api-key.txt`.

If it says that access is denied, run `ai` in an administrator window instead. Windows gives the account that a task runs as its own entry in the task's permissions ([Microsoft](https://learn.microsoft.com/windows/win32/api/taskschd/ne-taskschd-task_creation)), so an ordinary window should work, but this has not been confirmed.

The task runs only while that Windows user is signed in. Locking the screen is fine.

### How the ai Command Works
---

The block that installs it:

1. Looks for an existing `LLM server` task, and stops if it belongs to a different folder.
2. Creates the task for whichever Windows user is running the block, with no time limit. By default, Windows can stop a task that has run for three days ([Microsoft](https://learn.microsoft.com/windows/win32/taskschd/tasksettings-executiontimelimit)).
3. Runs the task with ordinary rights (`-RunLevel Limited`) and lets it run on battery power. By default, Windows does not start a task on a laptop that is unplugged ([Microsoft](https://learn.microsoft.com/windows/win32/taskschd/tasksettings-disallowstartifonbatteries)).
4. Writes the command, then adds the `bin` folder to that user's `Path` if it isn't there yet.

What each command does:

| Command | Logic |
|---------|-------|
| `ai` | Asks the server whether it is healthy. If not, starts the task and asks again every second for up to 5 minutes. It gives up early if Windows refuses to start the task, the task has ended or the model failed to load, and shows the end of the log |
| `ai status` | Asks the server directly instead of looking for a process, so `Running` means that it answers. It also names the loaded model |
| `ai stop` | Ends the task, then stops any copy of the model that was started from this folder |

A slow disk or a first download can take longer than 5 minutes. The model keeps loading in that case, so run `ai status` later.

**To undo it:** run `ai stop`, then `Unregister-ScheduledTask -TaskName 'LLM server'`, and delete `ai.ps1` and `bin\ai.cmd`.

### Why It Uses a Scheduled Task
---

A program started from an SSH session on Windows normally closes when the session ends, because OpenSSH groups everything the session started and closes it together ([OpenSSH for Windows source](https://github.com/PowerShell/openssh-portable/blob/latestw_all/contrib/win32/win32compat/w32-doexec.c)). Task Scheduler runs the model outside that session, so it should stay up after disconnecting.

Windows OpenSSH also opens the Command Prompt by default ([Microsoft](https://learn.microsoft.com/windows-server/administration/openssh/openssh-server-configuration)), so commands saved in a PowerShell profile are not available there. `ai.cmd` avoids that.

## Step 6: Add Open WebUI
---

This installs [uv](https://docs.astral.sh/uv/getting-started/installation/) if it is missing, then Open WebUI. The download is several GB.

```powershell
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  powershell -ExecutionPolicy Bypass -c "irm https://astral.sh/uv/install.ps1 | iex"
  $env:Path += ";$HOME\.local\bin"
}
uv tool install --python 3.12 open-webui
uv tool dir --bin
```

The last line prints the folder that uv puts programs in. If it is not the same as `Tools` in `config.ps1`, change `Tools` to match.

Then give Open WebUI its own key, a start script, a task and a `webui` command:

```powershell
& {
  $ErrorActionPreference = 'Stop'
  . "$env:AI_ROOT\config.ps1"
  if (-not (Test-Path "$($Lab.Tools)\open-webui.exe")) { throw "open-webui.exe is not in $($Lab.Tools). Correct Tools in config.ps1. Nothing was changed." }
  $old = Get-ScheduledTask -TaskName 'Open WebUI' -ErrorAction SilentlyContinue
  if ($old -and "$($old.Actions.Arguments)" -notlike "*$($Lab.Root)\*") { throw 'A task called Open WebUI already belongs to another set-up. Nothing was changed.' }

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
foreach ($i in 1..30) {
  if (Get-NetIPAddress -IPAddress $Lab.TailIP -ErrorAction SilentlyContinue) { break }
  Start-Sleep 2
}
if (Test-Path "$PSScriptRoot\start-captures.ps1") { & "$PSScriptRoot\start-captures.ps1" }
if (Test-Path "$PSScriptRoot\start-notes.ps1") { & "$PSScriptRoot\start-notes.ps1" }
& "$($Lab.Tools)\open-webui.exe" serve --host $Lab.TailIP --port $Lab.WebPort 2>&1 | Tee-Object "$($Lab.Root)\webui.log"
'@ | Set-Content "$($Lab.Root)\start-webui.ps1"

  $action   = New-ScheduledTaskAction -Execute powershell.exe -Argument "-WindowStyle Minimized -ExecutionPolicy Bypass -File `"$($Lab.Root)\start-webui.ps1`""
  $who      = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
  $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
  Register-ScheduledTask -TaskName 'Open WebUI' -Action $action -Principal $who -Settings $settings -Force | Out-Null

@'
. "$PSScriptRoot\config.ps1"
function webui {
  param([ValidateSet('start','stop')][string]$Action = 'start')
  if ($Action -eq 'stop') {
    Stop-ScheduledTask -TaskName 'Open WebUI' -ErrorAction SilentlyContinue
    Get-NetTCPConnection -LocalPort $Lab.WebPort, $Lab.CapturePort, $Lab.NotesPort -State Listen -ErrorAction SilentlyContinue |
      Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { Get-Process -Id $_ -ErrorAction SilentlyContinue } |
      Where-Object ProcessName -match '^(python|open-webui|mcpo)' | Stop-Process -Force
    'Stopped'; return
  }
  try { Start-ScheduledTask -TaskName 'Open WebUI' -ErrorAction Stop }
  catch { Write-Warning "Windows could not start the task. $($_.Exception.Message)"; return }
  "Starting: http://$($Lab.TailIP):$($Lab.WebPort)"
}
'@ | Set-Content "$($Lab.Root)\webui.ps1"

  '@powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -Command ". ''%~dp0..\webui.ps1''; webui %*"' | Set-Content "$($Lab.Root)\bin\webui.cmd" -Encoding Ascii
}
```

Open a new, ordinary window. Run `ai stop`, then `ai`, so the server reads the new key. Then run `webui`. It shows the address straight away, but the first start can take a few minutes. If the page still doesn't open, look at the end of `webui.log` in the `Root` folder.

Open the address it shows and **create an account straight away**, because the first person to sign up becomes the administrator. Then start a new chat, pick the model at the top and send a message. An answer shows that both servers are working together.

### How the Open WebUI Scripts Work
---

The block that installs it:

1. Checks that Open WebUI is where `Tools` says, and that no other set-up owns the task name.
2. Creates two secrets, only if they don't exist. `webui-key.txt` lets Open WebUI use the model. `webui-secret.txt` protects sign-ins and MFA data, so it must stay the same for good.
3. Adds the key to the model's list once. Open WebUI has its own key, so it can be removed without affecting other devices.
4. Writes the start script, the task and the command, in the same way as Step 5.

`start-webui.ps1` runs each time Open WebUI starts:

1. It sets where data is kept, which model server to use and which address browsers may connect from. All of them come from `config.ps1`.
2. The four `GENERATION` lines turn off automatic titles, tags, follow-up questions and autocomplete, because each one gives the model extra work.
3. It waits up to a minute for this PC's Tailscale address, because Tailscale may still be connecting at sign-in.
4. It starts the capture tools from [Step 12](#step-12-analyse-packet-captures) and the notes tools from [Step 16](#step-16-search-an-obsidian-vault), but only if those scripts exist.
5. It starts Open WebUI on the Tailscale address only.

Some of these settings are saved in Open WebUI's own database on the first start. After that, change them on its admin pages, because the saved value is used instead of the script's ([Open WebUI](https://docs.openwebui.com/reference/env-configuration/)).

`webui stop` ends the task, then closes what is still listening on the three ports, but only if the program is Python, Open WebUI or mcpo. An unrelated Python program on one of those ports would be closed too, but any other program is left alone.

**To undo it:** run `webui stop`, then `Unregister-ScheduledTask -TaskName 'Open WebUI'`, `uv tool uninstall open-webui`, and delete `webui.ps1`, `start-webui.ps1` and `bin\webui.cmd`. Chats stay in `webui-data` until that folder is deleted.

## Step 7: Secure the Sign-In
---

Open WebUI has multi-factor sign-in built in ([Open WebUI](https://docs.openwebui.com/features/authentication-access/mfa/)).

1. Save a copy of `webui-secret.txt` in a password manager. If it is lost or changed later, the stored authenticator cannot be read.
2. In the admin **Settings > Authentication**, switch on **Require an authenticator for all users** and save.
3. Sign in again, scan the QR code and save the recovery codes in the password manager.

Tailscale has no MFA of its own, so turn it on for the account used to sign in to Tailscale ([Tailscale](https://tailscale.com/docs/multifactor-auth)).

The recovery codes each work once. Keep them somewhere other than the phone that holds the authenticator.

## Check That It Works
---

Run this on the server PC while the model is running:

```powershell
. "$env:AI_ROOT\config.ps1"
$url = "http://$($Lab.TailIP):$($Lab.ModelPort)"
$key = Get-Content "$($Lab.Root)\api-key.txt" | Where-Object { $_ -and $_ -notlike '#*' } | Select-Object -First 1
$list = (Invoke-RestMethod "$url/v1/models" -Headers @{ Authorization = "Bearer $key" }).data
$name = ($list | Where-Object { -not $_.status -or $_.status.value -eq 'loaded' } | Select-Object -First 1).id
$ask = @{ model = $name; messages = @(@{ role = 'user'; content = 'Reply with the word ready.' }) } | ConvertTo-Json -Depth 5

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

## Step 8: Use It from a Phone
---

1. Install Tailscale on the phone, sign in to the same account and connect.
2. Open the address that `webui` shows, starting with `http://`. An `https://` address will not work with this set-up.
3. Sign in with the Open WebUI account and an authenticator code.

Use the IP address rather than the PC's Tailscale name. `CORS_ALLOW_ORIGIN` in `start-webui.ps1` lists the addresses that may connect, and only the IP address is in it. Other addresses can be added, separated by semicolons ([Open WebUI](https://docs.openwebui.com/troubleshooting/broken-page-or-replies)).

The browser may show "Not secure". Tailscale encrypts the traffic between the devices, but the browser cannot see that ([Tailscale](https://tailscale.com/docs/how-to/set-up-https-certificates)).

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

Restart the PC, sign in, wait a minute or two and run `ai status` to check it.

A PC that goes to sleep can't be reached from a phone or another PC. To stop it sleeping while plugged in ([Microsoft](https://learn.microsoft.com/windows-hardware/design/device-experiences/powercfg-command-line-options)):

```powershell
powercfg /change standby-timeout-ac 0
```

`0` means never. To undo that, run it again with a number of minutes, such as `30`.

**How it works:** the block doesn't create anything new. It adds a sign-in trigger to the two tasks from Steps 5 and 6, for whichever Windows user runs it. The last line reads the tasks back to show that the change was saved.

**To undo it:** run the task blocks in Steps 5 and 6 again. They create both tasks without a trigger.

## Step 10: Turn On Web Search
---

A local model only knows what was in its training data. Open WebUI can search for it, and the DDGS option needs no API key ([Open WebUI](https://docs.openwebui.com/features/web-search/)).

1. As the administrator, open the admin **Settings > Web Search** and switch on **Web Search**.
2. Set **Web Search Engine** to **DDGS**.
3. Leave **DDGS Backend** on **Auto (Random)**, which is the default. It spreads searches across several search engines. Choosing one engine limits who sees them, but searches fail if that engine refuses them.
4. Set **Concurrent Requests** to `1`, which should make it less likely that searches are refused for being too fast.
5. Switch on **Web Search Confirmation** if it is shown, so it asks before the first search in a chat.
6. Save.

To use it, start a new chat, click **+** by the message box and switch on **Web Search**. It applies to that chat only. Ask about something recent: the answer should list the pages that it used.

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
3. In a chat, type `$`, pick `ticket-notes` and paste some rough notes. The reply should use the four headings.

To have a skill ready in every new chat with a model, open **Workspace > Models**, edit the model and select it under **Skills**.

Three things make a skill work better:

- **A clear description.** The model uses it to decide when to load the skill.
- **An example or a fixed layout.** Smaller models tend to copy a pattern more reliably than they follow a general rule.
- **A stated level of detail.** If the skill only says what to leave out, expect short answers.

Read any skill from someone else before importing it, because the model will follow what it says.

## Step 12: Analyse Packet Captures
---

[PcapIQ](https://pypi.org/project/pcapiq/) lets a model ask questions of a saved capture through `tshark`, the command-line version of Wireshark. The capture is read on the PC and is not uploaded. The project describes itself as alpha, so treat its answers as leads to check.

PcapIQ is a local program that uses the Model Context Protocol (MCP), a common way to give models tools. Open WebUI cannot start that kind of program itself ([Open WebUI](https://docs.openwebui.com/features/tools/mcp)), so [mcpo](https://github.com/open-webui/mcpo) sits between them:

```text
Open WebUI  >  mcpo (this PC only, with a key)  >  PcapIQ  >  tshark  >  the capture file
```

### Install the Tools
---

```powershell
. "$env:AI_ROOT\config.ps1"
webui stop
winget install --id WiresharkFoundation.Wireshark -e
uv tool install pcapiq
uv tool install mcpo
& "$($Lab.Tools)\pcapiq.exe" doctor
```

`doctor` should report that `tshark` was found. A silent Wireshark install leaves out Npcap, the driver that records traffic, but saved captures can still be opened ([Wireshark](https://www.wireshark.org/docs/wsug_html_chunked/ChBuildInstallWinInstall.html)).

### Create the Start Script
---

```powershell
. "$env:AI_ROOT\config.ps1"
$capKey = "$($Lab.Root)\captures-key.txt"
if (-not (Test-Path $capKey)) { [guid]::NewGuid().ToString('N') | Set-Content $capKey -NoNewline -Encoding Ascii }

@'
. "$PSScriptRoot\config.ps1"
Get-NetTCPConnection -LocalPort $Lab.CapturePort -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object { Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue } |
  Where-Object ProcessName -match '^(python|mcpo)' | Stop-Process -Force
$env:MCPO_API_KEY    = Get-Content "$($Lab.Root)\captures-key.txt"
$env:PCAPIQ_TOOLSETS = 'core,packets'
$options = "--host 127.0.0.1 --port $($Lab.CapturePort) --strict-auth --name Captures -- `"$($Lab.Tools)\pcapiq.exe`""
Start-Process "$($Lab.Tools)\mcpo.exe" -ArgumentList $options -NoNewWindow -RedirectStandardOutput "$($Lab.Root)\captures-out.log" -RedirectStandardError "$($Lab.Root)\captures.log"
Remove-Item Env:MCPO_API_KEY
'@ | Set-Content "$($Lab.Root)\start-captures.ps1"

webui
```

`start-webui.ps1` runs this script when it exists, so the capture tools start and stop with `webui`.

The script keeps mcpo on this PC only and gives it a key, so other devices cannot use it. `MCPO_API_KEY` sets the key without showing it on the command line, and `--strict-auth` makes every page need it ([mcpo source](https://github.com/open-webui/mcpo/blob/main/src/mcpo/__init__.py)).

Check that it is running, and copy the key:

```powershell
$k = Get-Content "$($Lab.Root)\captures-key.txt"
(Invoke-RestMethod "http://127.0.0.1:$($Lab.CapturePort)/openapi.json" -Headers @{ Authorization = "Bearer $k" }).paths.PSObject.Properties.Name.Count
$k | Set-Clipboard
```

It should print the number of tools, which was 20 with PcapIQ 0.2.0. If it fails, look in `captures.log`.

**How the script works:**

1. It closes an earlier copy of the capture tools if one is still holding the port. Only Python and mcpo programs are closed.
2. It passes the key through an environment variable and removes it straight after, so the key never shows on a command line.
3. `PCAPIQ_TOOLSETS` limits the tools to the basic and packet groups. Fewer tools means less text for the model to read in every chat.
4. It starts mcpo on `127.0.0.1` only, and mcpo starts PcapIQ.

**To undo it:** delete the **Captures** connector in Open WebUI, run `webui stop`, delete `start-captures.ps1` and `captures-key.txt`, then run `uv tool uninstall pcapiq`. Also uninstall `mcpo` if Step 16 isn't used.

### Connect It in Open WebUI
---

1. Open the admin **Settings > Integrations**. Next to **Connectors**, click **+** and choose **OpenAPI** ([Open WebUI](https://docs.openwebui.com/features/tools/openapi-servers)).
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
$ts  = "$env:ProgramFiles\Wireshark\tshark.exe"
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

Fix what fills the chat first, because a longer context only delays the problem. Open WebUI allows each tool result up to 100,000 characters by default ([Open WebUI](https://docs.openwebui.com/features/tools/)), and does not shorten long chats unless told to ([Open WebUI](https://docs.openwebui.com/troubleshooting/slow-or-cut-off/)). Both can be changed in the admin **Settings > Features**:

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

Each model can also have its own threshold, set on the model in **Workspace > Models**. Use about 60% of that model's own context: about `40000` for 65,536, or `80000` for 131,072.

Tool results from one long answer can still overfill the context, and sub-agents add to it. In testing, such jobs reached between 68,000 and 72,000 tokens against a limit of 65,536. If that happens:

1. Lower **Tool Output Limit** to `12000`, and ask for fewer packets or pages at a time.
2. If it still happens, double `Context` for that model, or `c` in `models.ini` after Step 18. Restart it and run `llm-bench`. Keep the change only if the model loads and the speed holds up.
3. Raise the model's threshold to match the new context.

How the work is split makes as much difference as the settings:

1. Start a new chat for each capture or document.
2. Ask for an overview first, then one narrow question at a time.
3. Put a limit in the request, such as `Return at most 50 packets per call`.

## Step 14: Add a Second PC
---

A second PC can run its own model and appear in the same Open WebUI list. Only the main PC needs Open WebUI.

**On the second PC**, install the programs in [Install These First](#install-these-first), then follow Steps 1 to 5 with its own values in `config.ps1`. Then make a key for the main PC to use:

```powershell
. "$env:AI_ROOT\config.ps1"
$key = [guid]::NewGuid().ToString('N')
Add-Content "$($Lab.Root)\api-key.txt" -Value '# Open WebUI on the main PC', $key -Encoding Ascii
$key | Set-Clipboard
ai stop
ai
```

This block adds a separate key for the main PC and restarts the model, because the server reads its keys only when it starts. To cut the main PC off later, delete that key and restart. The key is now on the second PC's clipboard. Move it to the main PC in a private way, such as a password manager.

**On the main PC**, check that it can be reached. Replace the address and port with the second PC's values:

```powershell
curl.exe -sS http://100.x.y.z:8081/health
```

It should print `{"status":"ok"}`. This only asks whether the server is healthy, which needs no key.

Then add the second PC in Open WebUI ([Open WebUI](https://docs.openwebui.com/getting-started/quick-start/connect-a-provider/starting-with-llama-cpp/)):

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

Open WebUI can let a model hand part of a job to a second model run, called a sub-agent, and use the result ([Open WebUI](https://docs.openwebui.com/features/chat/agent-tools/)). With two PCs, one model can lead while the other does the searching.

This has worked once in testing: a model on one PC used a model on another, and the helper read a capture correctly. The first attempt had no capture tools and a retry worked, for a reason that was not found. Treat it as experimental.

1. Switch it on in the admin **Settings > Subagents**. It is off by default.
2. In **Workspace > Models**, edit the lead model. Check that **Builtin Tools** is on, that **Subagents** is ticked under it, and that function calling is not set to **Legacy**.
3. Add the helper model to its **Subagents** list, and note the helper's model ID.
4. Add instructions to the lead model's **System Prompt**. Replace `HELPER-MODEL-ID` with that ID:

```text
You can start sub-agents with delegate_task. Use one for long documents, packet captures or work that splits into parts. Always set model_id to HELPER-MODEL-ID and background to false. Run one at a time and give it one narrow task, the file path and at most 10 tool calls. If it reports a missing tool, try once more. Check its findings yourself before answering, and say which ones you could not confirm. If you are a sub-agent, ignore this paragraph and do the task you were given.
```

Two of those settings matter most. Without `model_id`, the sub-agent runs on the lead's own model, even when the list holds another. With `background` left on, which is the default, the lead carries on without waiting for the result.

To check that the helper is really used, switch on **Captures** in a new chat, ask the lead to have a sub-agent count the packets in a capture, and watch **Task Manager** on the second PC. Its graphics card should become busy, and the count should match Wireshark.

Ask for one sub-agent at a time, because each server handles one request at a time.

## Step 16: Search an Obsidian Vault
---

This lets either model search and read an Obsidian vault from Open WebUI. It uses [MCPVault](https://github.com/bitbonsai/mcpvault) in read-only mode, behind mcpo in the same way as the capture tools in [Step 12](#step-12-analyse-packet-captures).

Open WebUI can also hold notes in its own **Knowledge** library. The two suit different jobs:

| | MCPVault connector | Open WebUI Knowledge |
|---|---|---|
| Notes used | The live vault | A copy, which has to be synced again after changes |
| Set-up time | No indexing | Every note is indexed first |
| How it searches | By keyword, so use words that appear in the notes | By meaning, and by exact text |
| Best for | A whole vault that changes often | A smaller set of documents |

Indexing a large vault can be slow, because the default engine handles one piece of text at a time ([Open WebUI](https://docs.openwebui.com/features/knowledge/document-settings/)). Knowledge bases are described in the [Open WebUI guide](https://docs.openwebui.com/features/knowledge/knowledge-bases/).

### Install MCPVault
---

Set `Vault` in `config.ps1` to the folder that holds the notes.

MCPVault needs Node.js:

```powershell
winget install --id OpenJS.NodeJS.LTS -e
```

Open a new administrator window, then:

```powershell
. "$env:AI_ROOT\config.ps1"
npm install -g @bitbonsai/mcpvault
uv tool install mcpo

$node   = (Get-Command node).Source
$server = "$(npm root -g)\@bitbonsai\mcpvault\dist\server.js"
Test-Path $server, $Lab.Vault
```

It should end with `True` twice. If the vault is in OneDrive, right-click its folder in File Explorer and choose **Always keep on this device**, so searches do not wait for downloads.

### Create the Notes Script
---

Run this in the same window, because it uses `$node` and `$server`:

```powershell
webui stop
$noteKey = "$($Lab.Root)\notes-key.txt"
if (-not (Test-Path $noteKey)) { [guid]::NewGuid().ToString('N') | Set-Content $noteKey -NoNewline -Encoding Ascii }

@'
. "$PSScriptRoot\config.ps1"
Get-NetTCPConnection -LocalPort $Lab.NotesPort -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object { Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue } |
  Where-Object ProcessName -match '^(python|mcpo)' | Stop-Process -Force
$env:MCPO_API_KEY = Get-Content "$($Lab.Root)\notes-key.txt"
$vault   = $Lab.Vault.TrimEnd('\')
$options = "--host 127.0.0.1 --port $($Lab.NotesPort) --strict-auth --name Notes -- `"NODEPATH`" `"SERVERPATH`" `"$vault`" --read-only"
Start-Process "$($Lab.Tools)\mcpo.exe" -ArgumentList $options -NoNewWindow -RedirectStandardOutput "$($Lab.Root)\notes-out.log" -RedirectStandardError "$($Lab.Root)\notes.log"
Remove-Item Env:MCPO_API_KEY
'@.Replace('NODEPATH', $node).Replace('SERVERPATH', $server) | Set-Content "$($Lab.Root)\start-notes.ps1" -Encoding utf8BOM

webui
```

`--read-only` matters, because MCPVault can otherwise edit and delete notes. The tools start and stop with `webui`, listen only on this PC and need their own key.

**How the script works:** it follows the same order as the capture script in [Step 12](#step-12-analyse-packet-captures), with one difference. The locations of Node.js and MCPVault are looked up when the script is created, and written into it. A scheduled task may not have the same `Path` as an open window, so full locations are safer. If Node.js is moved or reinstalled somewhere else, run the block again.

Check that they are running, and copy the key:

```powershell
$k = Get-Content "$($Lab.Root)\notes-key.txt"
(Invoke-RestMethod "http://127.0.0.1:$($Lab.NotesPort)/openapi.json" -Headers @{ Authorization = "Bearer $k" }).paths.PSObject.Properties.Name.Count
$k | Set-Clipboard
```

It should print the number of tools, which was 11 with MCPVault 0.20.0. If it fails, wait a minute and try again, then look in `notes.log`.

### Connect and Use It
---

1. Open the admin **Settings > Integrations**. Next to **Connectors**, click **+** and choose **OpenAPI** ([Open WebUI](https://docs.openwebui.com/features/tools/openapi-servers)).
2. Set the URL to `http://127.0.0.1:` followed by the `NotesPort` value, such as `http://127.0.0.1:8091`.
3. Set **Auth** to **Bearer**, paste the key and name it `Notes`.
4. Leave **Access** private, so only administrators can use it. Click **Verify Connection**, then **Save**.
5. Start a new chat, switch on **Notes** under **+ > Tools** and leave web search off.

```text
Search my notes for VPN setup. Summarise the steps and name each note you used.
```

Open one of the notes it names and check that the summary matches.

Open WebUI has its own notes feature, which is separate from Obsidian. If a model searches that instead, edit the model in **Workspace > Models** and switch off **Notes** under **Builtin Tools** ([Open WebUI](https://docs.openwebui.com/features/tools/built-in-tools)).

### Let the Second Model Do the Searching
---

**Not tested yet.** With two PCs, the lead model can be told to pass note searches to the helper. Set up [Step 15](#step-15-let-one-model-use-the-other) first, then add this to the lead model's **System Prompt**, with the helper's model ID:

```text
When a request needs my Obsidian notes, delegate the search to one sub-agent, with model_id set to HELPER-MODEL-ID and background set to false. Ask it to search with the Notes tools, read the matching notes and return the path of each note with the key steps. Wait for its result, then answer and name the notes used. If the sub-agent fails or is unavailable, say so and search the notes yourself.
```

This is an instruction and not a guarantee, so the lead model may sometimes search by itself. The second PC needs nothing extra, because Open WebUI runs the search.

### Remove the Notes Tools
---

Delete the **Notes** connector in Open WebUI first, then run the block below. It does not touch the vault or the capture tools.

```powershell
. "$env:AI_ROOT\config.ps1"
webui stop
Remove-Item "$($Lab.Root)\start-notes.ps1", "$($Lab.Root)\notes-key.txt", "$($Lab.Root)\notes.log", "$($Lab.Root)\notes-out.log" -ErrorAction SilentlyContinue
npm uninstall -g @bitbonsai/mcpvault
webui
```

Skip the `npm` line if MCPVault is also used from the llama.cpp chat page.

## Step 17: Measure and Fix Slow Answers
---

A model that doesn't quite fit on the graphics card still runs, but much more slowly. This step adds three commands that show whether that is happening:

| Command | What it shows or does |
|---------|-----------------------|
| `llm-bench` | Answer speed, load time, and how much of the model is on the card or in system memory |
| `gpu-apps` | Which programs are using the card's memory |
| `gpu-prefer` | Asks Windows to run a program on the built-in graphics instead, on a PC that has both |

```powershell
& {
  $ErrorActionPreference = 'Stop'
  . "$env:AI_ROOT\config.ps1"
@'
. "$PSScriptRoot\config.ps1"

function llm-bench {
  param([string]$Model, [ValidateRange(1, 20)][int]$Runs = 3)
  $url  = "http://127.0.0.1:$($Lab.ModelPort)"
  $key  = Get-Content "$($Lab.Root)\api-key.txt" | Where-Object { $_ -and $_ -notlike '#*' } | Select-Object -First 1
  $head = @{ Authorization = "Bearer $key" }
  try { $list = (Invoke-RestMethod "$url/v1/models" -Headers $head -TimeoutSec 10 -ErrorAction Stop).data }
  catch { Write-Warning 'The model server is not answering. Run ai first.'; return }

  if (-not $Model) { $Model = ($list | Where-Object { -not $_.status -or $_.status.value -eq 'loaded' } | Select-Object -First 1).id }
  if (-not ($list | Where-Object { $_.id -eq $Model -or $_.aliases -contains $Model })) { Write-Warning "Choose a model from this list: $($list.id -join ', ')"; return }

  $ask = {
    param($Text, $Max)
    $body = @{ model = $Model; max_tokens = $Max; messages = @(@{ role = 'user'; content = $Text }) } | ConvertTo-Json -Depth 5
    Invoke-RestMethod "$url/v1/chat/completions" -Method Post -ContentType 'application/json' -Headers $head -Body $body -ErrorAction Stop
  }
  $test  = 'Write a PowerShell function that pings a list of hosts and returns a table.'
  $first = Measure-Command { & $ask 'Say hi.' 1 | Out-Null }
  & $ask $test 500 | Out-Null
  $speed = 1..$Runs | ForEach-Object { (& $ask $test 500).timings.predicted_per_second }

  $ids = (Get-Process llama-server -ErrorAction SilentlyContinue | Where-Object Path -like "$($Lab.Root)\*").Id
  $mem = (Get-Counter '\GPU Process Memory(*)\Dedicated Usage', '\GPU Process Memory(*)\Shared Usage' -ErrorAction SilentlyContinue).CounterSamples |
    Where-Object { $_.InstanceName -match '^pid_(\d+)_' -and [int]$Matches[1] -in $ids }
  $gb  = { param($Kind) [math]::Round(($mem | Where-Object Path -like "*$Kind*" | Measure-Object CookedValue -Sum).Sum / 1GB, 2) }
  [pscustomobject]@{
    Model    = $Model
    LoadSec  = [math]::Round($first.TotalSeconds, 1)
    TokPerS  = [math]::Round(($speed | Measure-Object -Average).Average, 1)
    OnCardGB = & $gb 'dedicated'
    InRamGB  = & $gb 'shared'
    Build    = Split-Path "$((Get-Item "$($Lab.Root)\live").Target)" -Leaf
  }
}

function gpu-apps {
  $names = @{}
  Get-Process | ForEach-Object { $names[$_.Id] = $_.ProcessName }
  $rows = (Get-Counter '\GPU Process Memory(*)\Dedicated Usage', '\GPU Process Memory(*)\Shared Usage' -ErrorAction SilentlyContinue).CounterSamples | ForEach-Object {
    if ($_.InstanceName -match '^pid_(\d+)_luid_(0x\w+_0x\w+)') {
      [pscustomobject]@{ App = $names[[int]$Matches[1]]; Gpu = $Matches[2]; Shared = $_.Path -like '*shared usage'; MB = $_.CookedValue / 1MB }
    }
  }
  if (-not $rows) { Write-Warning 'Windows returned no graphics memory counters.'; return }
  $main = ($rows | Where-Object { $_.App -eq 'llama-server' -and -not $_.Shared } | Sort-Object MB -Descending | Select-Object -First 1).Gpu
  if (-not $main) { Write-Warning 'The model is not running, so it is not possible to tell which device it uses. Run ai first.'; return }
  $rows | Group-Object App, Gpu | ForEach-Object {
    [pscustomobject]@{
      Device = if ($_.Group[0].Gpu -eq $main) { 'Model card' } else { 'Other' }
      App    = $_.Group[0].App
      CardMB = [math]::Round(($_.Group | Where-Object { -not $_.Shared } | Measure-Object MB -Sum).Sum)
      RamMB  = [math]::Round(($_.Group | Where-Object Shared | Measure-Object MB -Sum).Sum)
    }
  } | Where-Object { $_.CardMB -gt 30 -or $_.RamMB -gt 100 } | Sort-Object Device, @{ e = 'CardMB'; Descending = $true }
}

function gpu-prefer {
  param([string[]]$App, [ValidateSet('builtin', 'card', 'reset')][string]$To = 'builtin')
  $key = 'HKCU:\Software\Microsoft\DirectX\UserGpuPreferences'
  if (-not (Test-Path $key)) { New-Item $key -Force | Out-Null }
  $reg = Get-Item $key
  if (-not $App) {
    foreach ($name in $reg.GetValueNames()) {
      if ([string]$reg.GetValue($name) -match 'GpuPreference=(\d)') {
        [pscustomobject]@{ Gpu = @{ '0' = 'Windows decides'; '1' = 'Built-in'; '2' = 'Card' }[$Matches[1]]; App = $name }
      }
    }
    return
  }
  foreach ($a in $App) {
    if ($a -like '*llama-server*') { Write-Warning 'Skipped llama-server, because the model should stay on the card.'; continue }
    $paths = if ($a -like '*.exe') { if (Test-Path -LiteralPath $a) { $a } }
             else { Get-Process -Name $a -ErrorAction SilentlyContinue | Where-Object Path | Select-Object -ExpandProperty Path -Unique }
    if (-not $paths) { Write-Warning "$a is not open. Open it first, or give the full path to its .exe file."; continue }
    foreach ($p in $paths) {
      if ($p -like '*\WindowsApps\*') { Write-Warning "$a is a Store app. Set it in Windows Settings instead."; continue }
      $rest = ([string]$reg.GetValue($p)) -replace 'GpuPreference=\d;?', ''
      $new  = switch ($To) { 'builtin' { $rest + 'GpuPreference=1;' } 'card' { $rest + 'GpuPreference=2;' } 'reset' { $rest } }
      if ($new) { Set-ItemProperty $key -Name $p -Value $new -Type String }
      elseif ($reg.GetValueNames() -contains $p) { Remove-ItemProperty $key -Name $p }
      "${To}: $p"
    }
  }
}
'@ | Set-Content "$($Lab.Root)\speed.ps1"
}
```

Load the commands and take a first measurement while the model is running:

```powershell
. "$env:AI_ROOT\speed.ps1"
llm-bench
gpu-apps
```

### How to Read the Result
---

| Result | Meaning | What to try |
|--------|---------|-------------|
| `InRamGB` near 0 | The model fits on the card | Nothing to fix. Compare other models or builds if more speed is needed |
| `InRamGB` of 0.5 or more, on a model that should fit | Part of it has probably spilled into slower system memory | Free card memory, as below |
| `InRamGB` high with `--cpu-moe` | Expected, because that option keeps part of the model there on purpose | See [Step 18](#step-18-offer-two-models-from-one-pc) |

To free card memory, change one thing at a time and measure after each:

1. Run `gpu-apps`, and close whatever is high on the list and not needed.
2. Run `ai stop`, then `ai`, before measuring again. In testing, freeing memory made no difference until the model had been fully restarted.
3. If the processor has built-in graphics, move everyday programs to it: `gpu-prefer notepad++, code`. Close and reopen each program afterwards.
4. Lower `Context` in `config.ps1`.
5. Choose a smaller version of the model.

llama.cpp leaves some card memory free by default. Its `-fitt` option sets how much, in MiB, so `Extra = @('-fitt', '256')` lets the model use more of the card ([llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)). A low figure leaves less for everything else.

### How the Speed Commands Work
---

`llm-bench` only sends requests and reads counters:

1. It checks that the server answers and that the model name is on its list.
2. It times one tiny request. If the model wasn't loaded yet, that is the load time.
3. It runs the same question once as a warm-up that isn't counted, then three times, and averages the speed that the server reports.
4. It reads Windows' own counters for the memory used by this set-up's model.

`gpu-apps` reads the same counters for every program, and works out which graphics device is the model's by finding the one that `llama-server` uses. No card name is written into it, so it works with any vendor.

`gpu-prefer` saves the same per-program choice as **Settings > System > Display > Graphics**, in the current user's registry. It only takes effect when the program is next started. The setting is a preference, and it was saved correctly in testing, but whether each program then moved was not confirmed.

The counter names are in English. On Windows in another language they may be translated, in which case the memory columns show 0 and `gpu-apps` gives a warning (most likely outcome, not tested). If the memory columns show 0 in an ordinary window, try an administrator window. These commands were only tested with administrator rights.

**To undo it:** `gpu-prefer <program> -To reset` removes a preference. Deleting `speed.ps1` removes the commands.

### What Made a Difference
---

These figures are from one PC with a 16 GB AMD Radeon RX 9070 and 96 GB of system memory. They show which changes were worth making, and are not a prediction for other hardware.

| Change, on Muse Glimmer 1.5 30B | Tokens per second |
|---------------------------------|-------------------|
| `UD-Q3_K_XL` version with a context of 131,072. About 2.2 GB was in system memory | 13.8 |
| Smaller `UD-IQ3_XXS` version with a context of 65,536 | 16.8 |
| The same, after freeing card memory and a full restart | 35.2 |

Only about 1 GB was in system memory in the second row, but moving it to the card doubled the speed.

A different build was tested on the same card, in one session:

| Model | Vulkan, release b13735 | ROCm, Lemonade build b1421 |
|-------|------------------------|----------------------------|
| Muse Glimmer 1.5 30B | 35.7 | 32.9 |
| Qwen4 35B-A3B | 61.3 | 49.0 |

ROCm is AMD's own platform for this kind of work, and Vulkan is a general one that works across vendors. Vulkan was faster here, so it is worth measuring before assuming that a vendor's own build wins.

## Step 18: Offer Two Models from One PC
---

One server can offer two models under one address and load whichever is asked for. Only one is loaded at a time, so each can use the whole card. Changing model takes as long as loading it.

This uses llama.cpp's router mode, where a settings file lists the models ([llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)). The start script from Step 3 switches to it by itself when `models.ini` exists.

### Set the Model List in Open WebUI First
---

The server will report the first model under a new name, `main`. A custom model in Open WebUI could then lose its base, so fix the list before the change:

1. Open the admin **Settings > Connections** and edit the connection to this PC.
2. Under **Model IDs**, add the exact `Model` value from `config.ps1` and press **Enter**. Then add `second` and press **Enter** ([Open WebUI](https://docs.openwebui.com/getting-started/quick-start/connect-a-provider/starting-with-openai-compatible)).
3. Save. Don't use `second` until the next part is done, because until then the first model would answer under that name.

### Create the Model List
---

Change the first two lines, then run the block:

```powershell
& {
  $second        = 'publisher/second-model-GGUF:version'
  $secondContext = 32768

  $ErrorActionPreference = 'Stop'
  . "$env:AI_ROOT\config.ps1"
  $ini = "$($Lab.Root)\models.ini"
  if ($second -like 'publisher/*') { throw 'Set $second to a real model first. Nothing was changed.' }
  if (Test-Path $ini) { throw "$ini already exists. Edit that file instead. Nothing was changed." }

  # Turn @('--temp', '1.0', '--jinja') into lines such as: temp = 1.0
  $extra = for ($i = 0; $i -lt $Lab.Extra.Count; $i++) {
    $name = $Lab.Extra[$i] -replace '^--?', ''
    if ($i + 1 -lt $Lab.Extra.Count -and $Lab.Extra[$i + 1] -notmatch '^--?[a-zA-Z]') { $i++; "$name = $($Lab.Extra[$i])" } else { "$name = true" }
  }

@"
version = 1

[*]
dedup-cache-models = true
no-mmproj = true
np = 1
ctk = q8_0
ctv = q8_0

[main]
hf-repo = $($Lab.Model)
alias = $($Lab.Model)
load-on-startup = true
c = $($Lab.Context)
$($extra -join "`n")

[second]
hf-repo = $second
c = $secondContext
"@ | Set-Content $ini -Encoding Ascii
  Get-Content $ini
}
```

Then restart, and measure both:

```powershell
ai stop
ai
. "$env:AI_ROOT\speed.ps1"
llm-bench main
llm-bench second
```

The first request to `second` downloads that model, so it can take a long time. To get a real load time afterwards, run `llm-bench main` and then `llm-bench second` again. A model that is already loaded shows almost no load time.

### How the Model List Works
---

1. The block refuses to replace an existing `models.ini`, because that file is meant to be edited by hand once it exists.
2. `[*]` holds the options that both models share. `dedup-cache-models` stops the downloaded copy of each model from being listed a second time. `[main]` is built from `config.ps1`, including anything in `Extra`.
3. `alias` keeps the first model's old name working, so existing chats and connections still find it.
4. `load-on-startup` loads the first model straight away. The `ai` command sees that line and waits until the model is really loaded. In router mode the server reports itself healthy before that.
5. `--models-max 1` in the start script unloads one model before loading the other.

Three things to expect:

- Every request must now name a model. Programs that never did so need a model name in their settings.
- `Model`, `Context` and `Extra` in `config.ps1` are no longer used. Change `models.ini` instead.
- Two chats with different models make the server swap back and forth. For the same reason, don't use one as the other's sub-agent on the same PC, and leave the compaction model in Step 13 on **Current Model**.

In testing on the PC described above, the first model took 7.6 seconds to load and the swap to a larger second model took 44. Both ran from one server at full speed, and the second one has been used from Open WebUI.

**To undo it:** run `ai stop`, rename `models.ini` to `models.ini.off`, then run `ai`. The server goes back to the one model in `config.ps1`. Clear the **Model IDs** list as well.

### Run a Mixture-of-Experts Model Larger than the Card
---

A mixture-of-experts (MoE) model uses only a small part of itself for each word. Most of it can wait in system memory, with the busiest parts copied to the card. These lines go under `[second]`, and only suit a model of this type:

| Line | What it does |
|------|--------------|
| `cmoe = true` | Keeps the expert weights in system memory |
| `moe-cache-mib = 6000` | Sets aside this much card memory, in MiB, for the busiest ones |
| `lm = none` | Loads the model fully into memory instead of reading it from the disk as needed |

Set the cache to what is left on the card after everything else, and measure. On the 16 GB card above, `6000` worked and `8000` failed to load. Newer releases also have `--moe-cache-fit`, which picks the cache settings from the free memory ([llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)). The names and limits of these options may change between releases, so check them with `llama-server.exe --help` in the `live` folder.

These models need plenty of free system memory as well, before the model starts. On a second test PC, other programs had used up the memory and the model fell from about 98 tokens per second to between 10 and 15. The log said that the weights did not fit in the available RAM. After closing virtual machines, it loaded normally again. The speed after that was not measured.

## Step 19: Update or Build llama.cpp
---

### Update to a Newer Release
---

New releases are frequent. Because each one goes in its own folder, trying one is low risk:

1. Run `llm-bench` and note the speed.
2. Put the new release number in `Build` in `config.ps1`.
3. Run this block. It reads the new number from `config.ps1`:

```powershell
. "$env:AI_ROOT\config.ps1"
ai stop
& "$($Lab.Root)\install-llama.ps1"
& "$($Lab.Root)\use-build.ps1" "$($Lab.Build)-$($Lab.Package)"
ai
. "$($Lab.Root)\speed.ps1"
llm-bench
```

If it is slower or fails, go back:

```powershell
ai stop
& "$env:AI_ROOT\use-build.ps1" previous
ai
```

### Build It from Source
---

This is only worth doing to try a change that is not in a release yet. Such a change is offered as a **pull request**, and nobody may have reviewed it. It runs as a program on the PC, so read it first and only build one that you trust.

It needs these tools, and about 10 GB of free space is a safe allowance:

| Tool | Where from |
|------|------------|
| Git | `winget install --id Git.Git -e` |
| Visual Studio or its Build Tools, with **Desktop development with C++** | [Microsoft](https://learn.microsoft.com/cpp/overview/acquire-msvc) |
| Vulkan SDK, for a Vulkan build | [LunarG](https://vulkan.lunarg.com/doc/view/latest/windows/getting_started.html) |
| CUDA Toolkit, for a CUDA build | [llama.cpp build guide](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md) |

Open a new window after installing them, then create the build script:

```powershell
& {
  $ErrorActionPreference = 'Stop'
  . "$env:AI_ROOT\config.ps1"
@'
param(
  [string]$Tag,
  [int]$Pull,
  [string]$Commit,
  [ValidateSet('vulkan', 'cuda')][string]$Backend = 'vulkan'
)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\config.ps1"
if (-not $Tag) { $Tag = $Lab.Build }
$src = "$($Lab.Root)\src"
function Invoke-Checked([string]$What, [scriptblock]$Command) { & $Command; if ($LASTEXITCODE) { throw "$What failed. The build in use was not changed." } }

# 1. Check everything before downloading
if ($Tag -notmatch '^b\d+$') { throw 'Tag must be a release number, such as b12345.' }
if ([bool]$Pull -ne [bool]$Commit) { throw 'Give -Pull and -Commit together, so that the exact code you read is what gets built.' }
if ($Commit -and $Commit -notmatch '^[0-9a-f]{40}$') { throw 'Commit must be the full 40-character id.' }
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'Git was not found.' }
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
if (-not (Test-Path $vswhere)) { throw 'Visual Studio or its Build Tools were not found.' }
$vs = & $vswhere -products * -latest -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -format json | ConvertFrom-Json | Select-Object -First 1
if (-not $vs) { throw 'The C++ tools are not installed. Add Desktop development with C++.' }
$generator = switch (([version]$vs.installationVersion).Major) { 17 { 'Visual Studio 17 2022' } 18 { 'Visual Studio 18 2026' } default { throw "Visual Studio version $_ is not known to this script." } }
$cmake = "$($vs.installationPath)\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe"
if (-not (Test-Path $cmake)) { $cmake = (Get-Command cmake -ErrorAction SilentlyContinue).Source }
if (-not $cmake) { throw 'CMake was not found.' }
if ($Backend -eq 'vulkan' -and -not $env:VULKAN_SDK) { throw 'The Vulkan SDK was not found. Open a new window if it was just installed.' }
if ($Backend -eq 'cuda' -and -not $env:CUDA_PATH) { throw 'The CUDA Toolkit was not found. Open a new window if it was just installed.' }

# 2. Get the release, and add the pull request if there is one
if (-not (Test-Path "$src\.git")) { Invoke-Checked 'Download' { git clone --filter=blob:none https://github.com/ggml-org/llama.cpp $src } }
if (git -C $src status --porcelain --untracked-files=no) { throw "There are unsaved changes in $src." }
Invoke-Checked 'Finding the release' { git -C $src fetch origin tag $Tag --no-tags }
Invoke-Checked 'Checkout' { git -C $src checkout --quiet --detach $Tag }
$name = "$Tag-$Backend-own"
if ($Pull) {
  Invoke-Checked 'Finding the pull request' { git -C $src fetch origin "refs/pull/$Pull/head" }
  Invoke-Checked 'Finding the commit' { git -C $src merge-base --is-ancestor $Commit FETCH_HEAD }
  git -C $src -c user.name=local -c user.email=local@localhost merge --no-edit $Commit
  if ($LASTEXITCODE) { git -C $src merge --abort; throw "Pull request $Pull does not fit $Tag. Try another release." }
  $name = "$Tag-$Backend-pr$Pull-$($Commit.Substring(0, 9))"
}
$dest = "$($Lab.Root)\builds\$name"
if (Test-Path $dest) { throw "$name already exists." }

# 3. Compile, then copy the result to its own folder
$work = "$($Lab.Root)\work\$Backend"
Invoke-Checked 'Configure' { & $cmake -S $src -B $work -G $generator -A x64 "-DCMAKE_GENERATOR_INSTANCE=$($vs.installationPath.Replace('\', '/'))" "-DGGML_$($Backend.ToUpper())=ON" -DLLAMA_BUILD_BORINGSSL=ON -DLLAMA_BUILD_EXAMPLES=OFF }
if (Test-Path "$work\bin\Release") { Remove-Item "$work\bin\Release" -Recurse -Force }
Invoke-Checked 'Compile' { & $cmake --build $work --config Release --parallel --target llama-server }
if (-not (Test-Path "$work\bin\Release\llama-server.exe")) { throw 'No llama-server.exe was produced.' }
Copy-Item "$work\bin\Release" $dest -Recurse
"Built: $name. To use it: ai stop, then use-build.ps1 $name"
'@ | Set-Content "$($Lab.Root)\build-llama.ps1"
}
```

Stop the model first, so the PC has its memory and processor free. The pull request number and commit are both on its GitHub page:

```powershell
ai stop
& "$env:AI_ROOT\build-llama.ps1" -Tag b12345 -Pull 12345 -Commit FULL-40-CHARACTER-ID
& "$env:AI_ROOT\use-build.ps1"
```

The last line lists the builds. Switch with `use-build.ps1` and the new name, then compare it using `llm-bench`.

### How the Build Script Works
---

1. **Checks.** It looks for Git, the compiler, CMake and the right graphics SDK, and stops with the name of the missing one before downloading anything. It asks Visual Studio's own `vswhere` tool where the compiler is, so any drive or edition works.
2. **Source.** It downloads the code once, then only fetches the release asked for. A pull request is pinned to one commit, so changes that the author adds later can't slip in unread.
3. **Conflicts.** If the change doesn't fit that release, the merge is cancelled and nothing is built.
4. **Compile.** The work happens in its own folder. The result is copied to `builds` with the release, pull request and commit in its name.
5. **No switch.** It never touches the build in use. Changing over is a separate step, and `use-build.ps1 previous` reverses it.

**To undo it:** switch back, then delete the build's folder. The `src` and `work` folders can go too when no more builds are planned.

### What One Change Was Worth
---

[Pull request 34984](https://github.com/ggml-org/llama.cpp/pull/34984) speeds up the MoE cache from Step 18 on Vulkan cards. It was still a draft when this was tested, and had not been merged by 29 December 2026. Setting the environment variable `LLAMA_MOE_CACHE_IN_GRAPH` to `0` turns the change off. On the PC described above, with Qwen4 35B-A3B:

| Build | Tokens per second |
|-------|-------------------|
| Release b13735 | 56.0 |
| Own build, with the change turned off | 55.9 |
| Own build, with the change turned on | 92.4 |

The middle row matters. It shows that the gain came from the change itself, and not from compiling it at home. Compiling took under 5 minutes. The first model, which isn't an MoE model, ran at the same speed as before.

### Automating the Update
---

The set-up behind this post uses a longer script that joins these parts together. Its logic is a useful pattern for updating anything:

1. Find the newest release, and check whether it already contains the wanted change.
2. Build or download into a new folder, never over the old one.
3. Run the build in use and the new one through the same questions, and compare speed and answers.
4. Ask before switching, and only if the new one passed.
5. Record the old build for a one-command rollback, and restart whatever was running, even after a failure.

Only its check of the newest release has been run on Windows so far. The full update and the rollback have been tried with stand-in programs only, so the script is not included here.

## Optional Extras
---

| Extra | What it adds |
|-------|--------------|
| [MCPVault](https://github.com/bitbonsai/mcpvault) | Search of an Obsidian vault from the llama.cpp chat page. Add `--read-only`, because it can otherwise edit and delete notes. [Step 16](#step-16-search-an-obsidian-vault) uses it from Open WebUI instead |
| [OpenCode](https://opencode.ai/docs/) | Lets the model work on a folder of scripts from the terminal |

For the llama.cpp chat page, MCPVault is started by llama.cpp itself, through a settings file named with `--mcp-servers-config`. That option is experimental and should not be used where untrusted people can reach the server ([llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)).

## Quick Reference
---

| Command | What it does |
|---------|--------------|
| `ai` | Starts the model and waits until it is ready |
| `ai status` | Shows whether the model is running |
| `ai stop` | Stops the model and frees the graphics card |
| `webui` | Starts Open WebUI, and the capture and notes tools if they are set up |
| `webui stop` | Stops all of them |
| `llm-bench` | Measures speed and memory use. Load it first with `. "$env:AI_ROOT\speed.ps1"` |
| `gpu-apps`, `gpu-prefer` | Show and move programs that use graphics memory. Loaded the same way |
| `& "$env:AI_ROOT\use-build.ps1"` | Lists the llama.cpp builds, or switches when given a name or `previous` |
| `tailscale status` | Lists the connected devices |

To update Open WebUI:

```powershell
. "$env:AI_ROOT\config.ps1"
webui stop
Copy-Item "$($Lab.Root)\webui-data" "$($Lab.Root)\webui-data-backup-$(Get-Date -Format yyyyMMdd-HHmm)" -Recurse
uv tool upgrade open-webui
webui
```

| File in the `Root` folder | Purpose |
|---------------------------|---------|
| `config.ps1` | All the settings |
| `start-llm.ps1`, `start-webui.ps1`, `start-captures.ps1`, `start-notes.ps1` | Start scripts |
| `ai.ps1`, `webui.ps1`, `bin` | The two commands |
| `install-llama.ps1`, `use-build.ps1`, `build-llama.ps1` | Download, choose or compile a llama.cpp build |
| `speed.ps1` | The speed commands |
| `builds`, `live`, `previous-build.txt` | The llama.cpp builds, the link to the one in use, and the name of the one before |
| `models.ini` | The model list, only if Step 18 was done |
| `src`, `work` | llama.cpp source and compiler output, only if a build was compiled |
| `api-key.txt` | Keys that may use the model |
| `webui-key.txt`, `captures-key.txt`, `notes-key.txt` | Keys used by Open WebUI |
| `webui-secret.txt` | Protects the MFA data. Never change it |
| `webui-data` | Accounts, chats and uploaded files |
| `llm.log`, `webui.log`, `captures.log`, `notes.log` | Logs |

### What Each Step Changes on the PC
---

Everything else stays inside the `Root` folder.

| Step | Change outside the folder |
|------|---------------------------|
| 1 | The `AI_ROOT` environment variable, for this Windows user |
| 3 | The downloaded model, in the model cache |
| 4 | Two firewall rules, and Tailscale's unattended setting |
| 5 | The `LLM server` task, and the `bin` folder added to this user's `Path` |
| 6 | uv, Open WebUI and the `Open WebUI` task |
| 9 | A sign-in trigger on both tasks, and the sleep setting if it was changed |
| 12 and 16 | Wireshark, PcapIQ, mcpo, Node.js and MCPVault |
| 17 | Registry preferences, only if `gpu-prefer` is used |
| 19 | Git and the compiler tools, only for building from source |

## Troubleshooting
---

### A Block Says It Cannot Find config.ps1
---

`AI_ROOT` is empty in that window, most likely because the window was open before Step 1. Close every terminal window and open a new one. To check the value, run `$env:AI_ROOT`. If it is still empty, run the Step 1 block again with the same folder. It keeps the existing settings.

If the message is that running scripts is disabled, the window is most likely the older Windows PowerShell. Open **PowerShell 7** instead. If it still appears there, run `Set-ExecutionPolicy RemoteSigned -Scope CurrentUser`.

If the message is that `AI_ROOT` is missing only in an administrator window, that window is running as a different account. See [Which Window to Use](#which-window-to-use).

### The Request Exceeds the Context Size
---

The chat has grown larger than the model can hold, most likely because of large tool results. Start a new chat, then apply [Step 13](#step-13-stop-long-chats-overfilling-the-model).

### Invalid API Key
---

The key is not in that PC's `api-key.txt`, or the model has not been restarted since it was added. Run `ai stop`, then `ai`. Each PC has its own key file. A few of these lines in the log are normal when a new device opens the page, because it asks for data before a key has been entered.

### The Model Does Not Start
---

`ai` shows the end of `llm.log`. The common reasons:

| Message or sign | What to do |
|-----------------|------------|
| `This PC does not have the address` | Connect Tailscale. If the address has changed, correct `TailIP` and run Step 4 again |
| `No llama.cpp build is in use` | Run Step 2 again |
| `Windows could not start the task` | If access is denied, use an administrator window. If the task is missing, run Step 5 again |
| `couldn't bind HTTP server socket` | Another program has the port. See [A Port Is Already in Use](#a-port-is-already-in-use) |
| A missing `VCRUNTIME140` or `MSVCP140` file | Install the Visual C++ runtime, as in [Install These First](#install-these-first) |
| An error about memory or a buffer | Lower `Context`, choose a smaller version, or free card memory as in [Step 17](#step-17-measure-and-fix-slow-answers) |
| An error about an argument | An option in `Extra` or `models.ini` is misspelled, or that release doesn't have it |
| The log is old or empty | Nobody is signed in to Windows, or the task was not created. Run Step 5 again |

### Answers Became Slow
---

Run `llm-bench` and look at `InRamGB`. A figure that has grown since the last measurement points to other programs filling the card. [Step 17](#step-17-measure-and-fix-slow-answers) shows how to free it.

For a mixture-of-experts model, also check free system memory in **Task Manager > Performance > Memory** before starting it. Close virtual machines and other large programs, then run `ai stop` and `ai`.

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
. "$env:AI_ROOT\config.ps1"
Get-NetTCPConnection -LocalPort $Lab.ModelPort, $Lab.WebPort, $Lab.CapturePort, $Lab.NotesPort -State Listen -ErrorAction SilentlyContinue |
  Select-Object LocalPort, @{n='Program';e={(Get-Process -Id $_.OwningProcess).ProcessName}}
```

The program can be an unexpected one. In testing, Obsidian was holding the model's port, most likely because of a plugin.

If another program holds a port, close it or change that value in `config.ps1`. For `ModelPort` or `WebPort`, run Step 4 again as well. A saved Open WebUI connection keeps its old port, so change that under the admin **Settings > Connections** or **Settings > Integrations**.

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
. "$env:AI_ROOT\config.ps1"
$env:DATA_DIR         = "$($Lab.Root)\webui-data"
$env:WEBUI_SECRET_KEY = Get-Content "$($Lab.Root)\webui-secret.txt"
$env:FROM_INIT_PY     = 'true'
$env:PYTHONUTF8       = '1'
& "$($Lab.Tools)\open-webui.exe" mfa reset 'you@example.com' --reason 'Lost phone'
```

It prints a recovery token that works once and lasts 30 minutes. The `FROM_INIT_PY` line avoids a `Static asset source directory not found` error in version 0.14.3. This command has been tested on Linux only.

## Undo It
---

If `gpu-prefer` from Step 17 was used, load the commands with `. "$env:AI_ROOT\speed.ps1"` first. Run `gpu-prefer` to list the saved preferences, and `gpu-prefer <program> -To reset` to remove each one.

The block below removes the tasks, firewall rules, commands and add-on programs, but keeps the folder with the chats and keys. Run it in an administrator PowerShell 7 window:

```powershell
. "$env:AI_ROOT\config.ps1"
webui stop
ai stop
Unregister-ScheduledTask -TaskName 'LLM server','Open WebUI' -Confirm:$false
Get-NetFirewallRule -DisplayName 'AI server * over Tailscale' | Remove-NetFirewallRule
foreach ($tool in 'open-webui','mcpo','pcapiq') { uv tool uninstall $tool }
if (Get-Command npm -ErrorAction SilentlyContinue) { npm uninstall -g @bitbonsai/mcpvault }

$path = [Environment]::GetEnvironmentVariable('Path', 'User') -split ';' | Where-Object { $_ -and $_ -ne "$($Lab.Root)\bin" }
[Environment]::SetEnvironmentVariable('Path', ($path -join ';'), 'User')
[Environment]::SetEnvironmentVariable('AI_ROOT', $null, 'User')
```

- `uv` prints an error for any tool that was never installed, which can be ignored.
- To stop Tailscale running while nobody is signed in, use `tailscale set --unattended=false`.
- Remove Wireshark, Node.js and Tailscale in **Settings > Apps** if they are no longer needed.
- PowerShell 7, the Visual C++ runtime and uv are left in place, because other programs may use them.
- If Step 9 changed the sleep setting, set it back with `powercfg /change standby-timeout-ac 30`.
- Downloaded models are kept outside this folder and can be large. `llama-server.exe --cache-list` in the `live` folder lists them.

Deleting the `Root` folder is the last step. Remove the `live` link first with `[IO.Directory]::Delete("$($Lab.Root)\live")`. Deleting the folder permanently removes every chat, uploaded file and key, so copy anything worth keeping first.

## Security Notes
---

- Do not forward any of these ports to the internet.
- Never publish or commit `config.ps1`, `api-key.txt`, `webui-key.txt`, `captures-key.txt`, `notes-key.txt` or `webui-secret.txt`.
- A model with the notes tools can read everything in the vault. Point `Vault` at a safer subfolder if some notes should stay out of reach, and keep web search off in the same chat.
- Web searches leave the PC. Keep private details out of any chat that uses them.
- Packet captures can hold passwords, addresses and names. Keep the capture connector private to administrators, and web search off in the same chat.
- The `Root` folder takes its permissions from the drive, so other accounts on the same PC can most likely read the keys and chats in it. Use a PC that is not shared, or limit the folder's permissions.
- Give each device or service its own key, so one can be removed without changing the others.
- A llama.cpp build made from a pull request runs code that may not have been reviewed. Pin it to a commit that has been read.
- Use MFA on both Open WebUI and the Tailscale account. The llama.cpp page is protected only by its key and Tailscale.
- A local model can still be confidently wrong. Check its answers before acting on them.

## References
---

- llama.cpp - Server guide: https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md
- llama.cpp - Quantization: https://github.com/ggml-org/llama.cpp/blob/master/tools/quantize/README.md
- llama.cpp - Releases: https://github.com/ggml-org/llama.cpp/releases
- llama.cpp - Build guide: https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md
- llama.cpp - Pull request 34984, MoE cache on Vulkan: https://github.com/ggml-org/llama.cpp/pull/34984
- LunarG - Vulkan SDK for Windows: https://vulkan.lunarg.com/doc/view/latest/windows/getting_started.html
- Hugging Face - GGUF models: https://huggingface.co/models?library=gguf
- Hugging Face - Gemma 3 1B GGUF: https://huggingface.co/ggml-org/gemma-3-1b-it-GGUF
- Astral - Installing uv: https://docs.astral.sh/uv/getting-started/installation/
- Open WebUI - Quick start: https://docs.openwebui.com/getting-started/quick-start/
- Open WebUI - Two-factor sign-in: https://docs.openwebui.com/features/authentication-access/mfa/
- Open WebUI - Web search: https://docs.openwebui.com/features/web-search/
- Open WebUI - Skills: https://docs.openwebui.com/features/skills/
- Open WebUI - Tools: https://docs.openwebui.com/features/tools/
- Open WebUI - MCP: https://docs.openwebui.com/features/tools/mcp
- Open WebUI - OpenAPI connectors: https://docs.openwebui.com/features/tools/openapi-servers
- Open WebUI - Slow or cut-off replies: https://docs.openwebui.com/troubleshooting/slow-or-cut-off/
- Open WebUI - Page or replies broken: https://docs.openwebui.com/troubleshooting/broken-page-or-replies
- Open WebUI - Connect llama.cpp: https://docs.openwebui.com/getting-started/quick-start/connect-a-provider/starting-with-llama-cpp/
- Open WebUI - Model IDs on a connection: https://docs.openwebui.com/getting-started/quick-start/connect-a-provider/starting-with-openai-compatible
- Open WebUI - Environment variables: https://docs.openwebui.com/reference/env-configuration/
- Open WebUI - Document settings: https://docs.openwebui.com/features/knowledge/document-settings/
- Open WebUI - Knowledge bases: https://docs.openwebui.com/features/knowledge/knowledge-bases/
- Open WebUI - Built-in tools: https://docs.openwebui.com/features/tools/built-in-tools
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
- Microsoft - Installing PowerShell 7: https://learn.microsoft.com/powershell/scripting/install/install-powershell-on-windows
- Microsoft - Visual C++ Redistributable: https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist
- Microsoft - User Account Control settings: https://learn.microsoft.com/windows/security/application-security/application-control/user-account-control/settings-and-configuration
- Microsoft - Task permissions: https://learn.microsoft.com/windows/win32/api/taskschd/ne-taskschd-task_creation
- Microsoft - Tasks on battery power: https://learn.microsoft.com/windows/win32/taskschd/tasksettings-disallowstartifonbatteries
- Microsoft - powercfg options: https://learn.microsoft.com/windows-hardware/design/device-experiences/powercfg-command-line-options
- Microsoft - New-NetFirewallRule: https://learn.microsoft.com/powershell/module/netsecurity/new-netfirewallrule
- Microsoft - Windows Firewall rules: https://learn.microsoft.com/windows/security/operating-system-security/network-security/windows-firewall/rules
- Microsoft - Register-ScheduledTask: https://learn.microsoft.com/powershell/module/scheduledtasks/register-scheduledtask
- Microsoft - Set-ScheduledTask: https://learn.microsoft.com/powershell/module/scheduledtasks/set-scheduledtask
- Microsoft - Task time limit: https://learn.microsoft.com/windows/win32/taskschd/tasksettings-executiontimelimit
- Microsoft - Hard links and junctions: https://learn.microsoft.com/windows/win32/fileio/hard-links-and-junctions
- Microsoft - Installing the C++ tools: https://learn.microsoft.com/cpp/overview/acquire-msvc
- Microsoft - Sign-in trigger delay: https://learn.microsoft.com/windows/win32/taskschd/logontrigger-delay
- Microsoft - OpenSSH server configuration: https://learn.microsoft.com/windows-server/administration/openssh/openssh-server-configuration
- Microsoft - Graphics card timeout and recovery: https://learn.microsoft.com/windows-hardware/drivers/display/timeout-detection-and-recovery
- Microsoft Q&A - nvlddmkm event 153: https://learn.microsoft.com/en-us/answers/questions/1855498/game-crashes-and-system-lock-ups-related-to-nvlddm
- OpenSSH for Windows - Session source code: https://github.com/PowerShell/openssh-portable/blob/latestw_all/contrib/win32/win32compat/w32-doexec.c
- Tailscale - Download: https://tailscale.com/download
- Tailscale - IP addresses: https://tailscale.com/docs/concepts/tailscale-ip-addresses
- Tailscale - Run unattended: https://tailscale.com/docs/how-to/run-unattended
- Tailscale - HTTPS certificates: https://tailscale.com/docs/how-to/set-up-https-certificates
- Tailscale - Multifactor authentication: https://tailscale.com/docs/multifactor-auth
