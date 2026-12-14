---
title: "PowerShell Remote Connection Toolkit: One-Word WinRM and RDP Access over LAN and Tailscale"
date: 2026-12-14
draft: false
description: "A replicable PowerShell 7 profile toolkit that connects to Windows hosts by alias, tries the LAN then Tailscale, stores DPAPI-encrypted credentials per host, launches RDP with saved logins, and covers SSH keys for Linux hosts."
categories: ["PowerShell"]
tags: ["PowerShell", "WinRM", "PowerShell Remoting", "RDP", "Tailscale", "Windows Server", "Active Directory", "SSH"]
readingTime: true
toc: true
author: "Andrew Jones"
authorBio: "Systems administration and IT infrastructure"
featuredImage: "/images/posts/rdp.png"
socialShare: true
---
Guide for building a PowerShell profile toolkit that connects to remote Windows hosts by typing a short alias. One command opens a PowerShell remoting session (`HOST01`) or an RDP session (`rdp HOST01`). The toolkit tries each host's LAN address first and falls back to its Tailscale address, keeps one encrypted credential per host and user, and stores the host list in a JSON file so hosts can be added without editing the profile. Also covers SSH key setup for Linux hosts.

All addresses, names and accounts in this guide are placeholders. Replace them with values from your own network.

Written for PowerShell 7 on Windows 10/11 or Windows Server 2019 and later.

## Placeholder Values
---

| Placeholder | Meaning | Example format |
|-------------|---------|----------------|
| `HOST01` | Workgroup or standalone Windows PC | Computer name |
| `SRV01`, `SRV02` | Domain-joined member servers | Computer name |
| `DC01` | Domain controller | Computer name |
| `LINUX01` | Linux host reached over SSH | Hostname |
| `DOMAIN` | NetBIOS domain name | `CONTOSO` |
| `domain.local` | DNS domain name | `contoso.local` |
| `<LAN-IP>` | Host's LAN address | `192.168.1.20` |
| `<TS-IP>` | Host's Tailscale address | `100.x.y.z` |
| `<USER>` | Local account on a workgroup host | `admin` |
| `<LINUX-USER>` | Login account on the Linux host | `debian` |
| `<KEYNAME>` | Label for an SSH key | `LINUX01-KEY` |

## How It Works
---

| Component | Purpose |
|-----------|---------|
| `hosts.json` | List of hosts: alias, computer name, LAN IP, Tailscale IP, default user, domain |
| `<Name>_<User>.xml` | Saved credential for one user on one host, written by `Export-Clixml` |
| `Register-HostFunction` | Creates a global function named after each alias when the profile loads |
| `Connect-Host` | Picks LAN or Tailscale on port 5985, loads (or creates) the credential, runs `Enter-PSSession` |
| `Connect-Rdp` (alias `rdp`) | Same choice on port 3389, stores the credential with `cmdkey`, launches `mstsc` |

Connection flow when you type an alias such as `SRV01`:

```
SRV01
  -> Connect-Host -Name SRV01 -Lan <LAN-IP> -Ts <TS-IP> -User Administrator -Domain DOMAIN
     1. Credential file $HOME\.creds\SRV01_Administrator.xml exists?
          No  -> Get-Credential "DOMAIN\Administrator" | Export-Clixml
                 (without -Domain the prompt is pre-filled "SRV01\Administrator")
     2. -Tailscale given, or no LAN IP?          -> use Tailscale IP
        LAN IP answers on TCP 5985 within 1 s?    -> use LAN IP
        otherwise                                 -> use Tailscale IP
     3. Enter-PSSession -ComputerName <target> -Credential <saved credential>
```

`Export-Clixml` encrypts the password in a credential object with the Windows Data Protection API (DPAPI), so only the same user account on the same computer can decrypt it. This is why the XML files are per user and per machine.

The LAN check uses a .NET `TcpClient` with a 1000 ms wait rather than `Test-NetConnection`, because `Test-NetConnection` has no timeout parameter and can stall for several seconds when an address is offline.

## File Locations
---

| Item | Path |
|------|------|
| PowerShell 7 profile (current user, current host) | `$HOME\Documents\PowerShell\Microsoft.PowerShell_profile.ps1` |
| Windows PowerShell 5.1 profile | `$HOME\Documents\WindowsPowerShell\Microsoft.PowerShell_profile.ps1` |
| Credential and host store | `$HOME\.creds\` |
| Host list | `$HOME\.creds\hosts.json` |
| Credential files | `$HOME\.creds\<Name>_<User>.xml` (for example `SRV01_Administrator.xml`) |
| SSH keys and config | `$HOME\.ssh\` |

Show your exact profile path:

```powershell
$PROFILE
```

## Prerequisites
---

### Client (the machine you connect from)
---

| Requirement | Command / Notes |
|-------------|-----------------|
| PowerShell 7 | `$PSVersionTable.PSVersion` should show 7.x. See note below on 5.1 |
| Execution policy allows the profile | `Get-ExecutionPolicy` should be `RemoteSigned` or less strict |
| WinRM client TrustedHosts | Every target IP must be listed. Set from an elevated prompt (Step 5) |
| OpenSSH client (Linux hosts only) | Built into Windows 10 1809+ and Server 2019+ (`ssh -V`) |
| Tailscale (optional) | Installed and signed in to the same tailnet as the hosts |

Windows PowerShell 5.1 note: `ConvertFrom-Json` in 5.1 does not unroll a JSON array into separate objects (this behaviour changed in PowerShell 7, which added `-NoEnumerate`). With more than one host in `hosts.json`, `Get-Hosts` would most likely return the whole array as one object under 5.1, so the aliases would not register correctly. Use PowerShell 7.

If the profile is blocked from running:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

### Target Hosts
---

Run on each Windows host from an elevated prompt.

| Requirement | Command |
|-------------|---------|
| PowerShell remoting enabled | `Enable-PSRemoting -Force` |
| WinRM listener present | `winrm enumerate winrm/config/listener` |
| Account allowed to use remoting | Member of local Administrators or Remote Management Users. On domain members, `DOMAIN\Domain Admins` is normally in local Administrators |
| Remote Desktop enabled (RDP only) | `Set-ItemProperty 'HKLM:\System\CurrentControlSet\Control\Terminal Server' -Name fDenyTSConnections -Value 0` |
| RDP firewall rule enabled (RDP only) | `Enable-NetFirewallRule -DisplayGroup "Remote Desktop"` |
| Account allowed to RDP (RDP only) | Member of local Administrators or Remote Desktop Users |
| Firewall allows the Tailscale range | See [Tailscale Address Times Out](#tailscale-address-times-out) |

Check domain membership and local admin membership on a member server:

```powershell
(Get-CimInstance Win32_ComputerSystem) | Select-Object Name, Domain, PartOfDomain
Get-LocalGroupMember Administrators
```

### Tailscale (optional)
---

Tailscale assigns each device an address in `100.64.0.0/10`. List devices and their addresses from any machine on the tailnet:

```powershell
tailscale status
```

Use the `100.x.y.z` address for `-Ts`. Hosts with no Tailscale client can be added with `-Lan` only.

## The Script
---

Paste this block into the profile. It is also provided as `RemoteConnect.ps1`.

```powershell
<#
.SYNOPSIS
    Remote connection toolkit for the PowerShell profile: PowerShell remoting (WinRM)
    and RDP (mstsc) to saved hosts, LAN first with Tailscale fallback.
.NOTES
    Requires PowerShell 7 on Windows. Paste into $PROFILE, then add hosts with Add-Host.
    Hosts:       $HOME\.creds\hosts.json
    Credentials: $HOME\.creds\<Name>_<User>.xml (DPAPI, per user and per machine)
#>
# ===== Remote host connections =====
$Script:CredDir   = Join-Path $HOME '.creds'
$Script:HostsFile = Join-Path $Script:CredDir 'hosts.json'

function Test-Admin {
    ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Test-Port {
    param([string]$Ip, [int]$Port = 5985, [int]$TimeoutMs = 1000)
    $c = [System.Net.Sockets.TcpClient]::new()
    try   { $c.ConnectAsync($Ip, $Port).Wait($TimeoutMs) -and $c.Connected }
    catch { $false }
    finally { $c.Dispose() }
}

function Get-CredPath { param([string]$Name, [string]$User) Join-Path $Script:CredDir "${Name}_${User}.xml" }

function Get-Hosts {
    if (Test-Path $Script:HostsFile) { @(Get-Content $Script:HostsFile -Raw | ConvertFrom-Json) } else { @() }
}

function Connect-Host {
    param([string]$Name, [string]$Ts, [string]$Lan, [string]$User, [string]$Domain, [switch]$Tailscale)
    $credPath = Get-CredPath $Name $User
    if (-not (Test-Path $credPath)) {
        New-Item -ItemType Directory -Force $Script:CredDir | Out-Null
        $prefix = if ($Domain) { $Domain } else { $Name }
        Get-Credential "$prefix\$User" | Export-Clixml $credPath
    }
    $target = if ($Tailscale -or -not $Lan) { $Ts } elseif (Test-Port $Lan) { $Lan } else { $Ts }
    $cred = Import-Clixml $credPath
    Write-Host "Connecting to $Name ($target) as $($cred.UserName)"
    Enter-PSSession -ComputerName $target -Credential $cred
}

function Connect-Rdp {
    param([Parameter(Mandatory)][string]$Alias, [string]$User, [switch]$Tailscale)
    $h = Get-Hosts | Where-Object Alias -eq $Alias
    if (-not $h) { Write-Warning "No host '$Alias'"; return }
    if (-not $User) { $User = $h.User }
    $credPath = Get-CredPath $h.Name $User
    if (-not (Test-Path $credPath)) {
        New-Item -ItemType Directory -Force $Script:CredDir | Out-Null
        $prefix = if ($h.Domain) { $h.Domain } else { $h.Name }
        Get-Credential "$prefix\$User" | Export-Clixml $credPath
    }
    $target = if ($Tailscale -or -not $h.Lan) { $h.Ts } elseif (Test-Port $h.Lan 3389) { $h.Lan } else { $h.Ts }
    $cred = Import-Clixml $credPath
    cmdkey /generic:"TERMSRV/$target" /user:"$($cred.UserName)" /pass:"$($cred.GetNetworkCredential().Password)" | Out-Null
    Write-Host "RDP to $($h.Name) ($target) as $($cred.UserName)"
    mstsc /v:$target
}
Set-Alias -Name rdp -Value Connect-Rdp

function Register-HostFunction {
    param($h)
    $body = "param([string]`$User = '$($h.User)', [switch]`$Tailscale, [switch]`$Rdp) " +
            "if (`$Rdp) { Connect-Rdp -Alias '$($h.Alias)' -User `$User -Tailscale:`$Tailscale } " +
            "else { Connect-Host -Name '$($h.Name)' -Lan '$($h.Lan)' -Ts '$($h.Ts)' -Domain '$($h.Domain)' -User `$User -Tailscale:`$Tailscale }"
    Set-Item -Path "Function:global:$($h.Alias)" -Value ([scriptblock]::Create($body))
}

function Add-Host {
    param(
        [Parameter(Mandatory)][string]$Alias,
        [Parameter(Mandatory)][string]$Name,
        [string]$Lan = '',
        [string]$Ts = '',
        [string]$User = 'Administrator',
        [string]$Domain = ''
    )
    New-Item -ItemType Directory -Force $Script:CredDir | Out-Null
    $entry = [pscustomobject]@{ Alias = $Alias; Name = $Name; Lan = $Lan; Ts = $Ts; User = $User; Domain = $Domain }
    $list  = @(Get-Hosts | Where-Object Alias -ne $Alias) + $entry
    ConvertTo-Json @($list) | Set-Content $Script:HostsFile
    Register-HostFunction $entry

    $ips = @($Lan, $Ts) | Where-Object { $_ }
    if (Test-Admin) {
        $current = (Get-Item WSMan:\localhost\Client\TrustedHosts).Value -split ',' | ForEach-Object Trim
        $new = $ips | Where-Object { $_ -notin $current }
        if ($new) { Set-Item WSMan:\localhost\Client\TrustedHosts -Value ($new -join ',') -Concatenate -Force }
        Write-Host "Added '$Alias' and updated TrustedHosts."
    } else {
        Write-Host "Added '$Alias'. Run elevated to add $($ips -join ', ') to TrustedHosts."
    }
}

function Remove-Host {
    param([Parameter(Mandatory)][string]$Alias)
    ConvertTo-Json @(Get-Hosts | Where-Object Alias -ne $Alias) | Set-Content $Script:HostsFile
    Remove-Item "Function:global:$Alias" -ErrorAction SilentlyContinue
}

function Reset-HostCredential {
    param([Parameter(Mandatory)][string]$Alias, [string]$User)
    $h = Get-Hosts | Where-Object Alias -eq $Alias
    if (-not $h) { Write-Warning "No host '$Alias'"; return }
    if (-not $User) { $User = $h.User }
    $prefix = if ($h.Domain) { $h.Domain } else { $h.Name }
    Get-Credential "$prefix\$User" | Export-Clixml (Get-CredPath $h.Name $User) -Force
    Write-Host "Credential saved for $Alias as $prefix\$User"
}

Get-Hosts | ForEach-Object { Register-HostFunction $_ }
# ===== End remote host connections =====
```

## Function Reference
---

| Function | Purpose | Example |
|----------|---------|---------|
| `Test-Admin` | Returns `$true` if the shell is elevated | `Test-Admin` |
| `Test-Port` | TCP connect test with a timeout (default port 5985, 1000 ms) | `Test-Port <LAN-IP> 3389` |
| `Get-CredPath` | Builds the credential file path for a host and user | `Get-CredPath SRV01 Administrator` |
| `Get-Hosts` | Returns the entries in `hosts.json` | `Get-Hosts \| Format-Table Alias, Name, Lan, Ts, User, Domain` |
| `Connect-Host` | PowerShell remoting connect, called by each alias | `Connect-Host -Name SRV01 -Ts <TS-IP> -User Administrator -Domain DOMAIN` |
| `Connect-Rdp` / `rdp` | RDP connect to a saved host using its saved credential | `rdp SRV01` |
| `Register-HostFunction` | Creates the global alias function for one host entry | Runs automatically on profile load |
| `Add-Host` | Adds or overwrites a host, registers its alias, updates TrustedHosts if elevated | See Step 4 |
| `Remove-Host` | Deletes a host from `hosts.json` and removes its alias | `Remove-Host SRV01` |
| `Reset-HostCredential` | Re-prompts for and overwrites a saved credential | `Reset-HostCredential SRV01` |

## Add-Host parameters:
---

| Parameter | Required | Default | Notes |
|-----------|----------|---------|-------|
| `-Alias` | Yes | | The command you type to connect. No spaces |
| `-Name` | Yes | | Computer name. Used in the credential file name and as the username prefix when `-Domain` is empty |
| `-Lan` | No | `''` | LAN IP. Leave empty for Tailscale-only hosts |
| `-Ts` | No | `''` | Tailscale IP. Leave empty for LAN-only hosts |
| `-User` | No | `Administrator` | Default login for the alias. Change the default in the script if most hosts use another account |
| `-Domain` | No | `''` | NetBIOS domain name. Set this for domain-joined hosts so the credential is saved as `DOMAIN\User` |

## Parameters every registered alias accepts:
---

| Parameter | Purpose |
|-----------|---------|
| `-User <name>` | Log in as a different user. Saves a separate XML for that user |
| `-Tailscale` | Skip the LAN check and connect to the Tailscale IP |
| `-Rdp` | Open RDP (mstsc) instead of a PowerShell session. Same as `rdp <alias>` |

## Setup on a New System
---

### Step 1: Create or Back Up the Profile
---

```powershell
if (-not (Test-Path $PROFILE)) { New-Item -ItemType File -Path $PROFILE -Force }
Copy-Item $PROFILE "$PROFILE.bak"
notepad $PROFILE
```

### Step 2: Paste the Script
---

Paste the block from [The Script](#the-script) into the profile. If the profile already contains older versions of `Connect-Host`, `Register-HostFunction`, `Get-Hosts`, `Add-Host`, `Remove-Host` or per-host functions, delete them first. When a function is defined twice in the profile, the one further down the file wins.

Check for leftovers:

```powershell
Select-String -Path $PROFILE -Pattern 'function (Connect-Host|Connect-Rdp|Add-Host|Get-Hosts|Register-HostFunction)'
```

Each function should appear once.

### Step 3: Reload the Profile
---

```powershell
. $PROFILE
```

### Step 4: Add Hosts
---

Running `Add-Host` again with an existing alias overwrites that entry.

```powershell
# Workgroup PC, LAN and Tailscale, local account
Add-Host -Alias HOST01 -Name HOST01 -Lan <LAN-IP> -Ts <TS-IP> -User <USER>

# Domain member servers, Tailscale only, domain account
Add-Host -Alias SRV01 -Name SRV01 -Ts <TS-IP> -User Administrator -Domain DOMAIN
Add-Host -Alias SRV02 -Name SRV02 -Ts <TS-IP> -User Administrator -Domain DOMAIN

# Domain controller (always use -Domain: a DC has no local accounts)
Add-Host -Alias DC01 -Name DC01 -Lan <LAN-IP> -Ts <TS-IP> -User Administrator -Domain DOMAIN
```

Check the list:

```powershell
Get-Hosts | Format-Table Alias, Name, Lan, Ts, User, Domain
```

### Step 5: Add Hosts to TrustedHosts
---

Connecting by IP address requires every target to be in the client's TrustedHosts list, and that list can only be changed from an elevated prompt. If `Add-Host` was run elevated, this is already done. Otherwise, open PowerShell 7 as Administrator and add every IP in `hosts.json` in one go:

```powershell
. $PROFILE
$ips = Get-Hosts | ForEach-Object { $_.Lan; $_.Ts } | Where-Object { $_ }
Set-Item WSMan:\localhost\Client\TrustedHosts -Value ($ips -join ',') -Concatenate -Force
Get-Item WSMan:\localhost\Client\TrustedHosts
```

`-Concatenate` appends to the existing list instead of replacing it. When not elevated, `Add-Host` prints a "Run elevated" reminder each time; it can be ignored once the IPs are trusted.

### Step 6: First Connection
---

```powershell
SRV01
```

The first connection to each host and user prompts for the password, pre-filled with `DOMAIN\User` (or `Name\User` without `-Domain`), and saves the XML. The connect line then prints the username stored in the XML, which confirms which login is in use:

```
Connecting to SRV01 (<TS-IP>) as DOMAIN\Administrator
[<TS-IP>]: PS C:\Users\Administrator.DOMAIN\Documents>
```

Type `exit` to leave the session. To roll back the profile:

```powershell
Copy-Item "$PROFILE.bak" $PROFILE -Force
. $PROFILE
```

## Merging into an Existing Profile
---

Use this when the machine already has a customised profile, such as the Chris Titus Tech PowerShell profile, older per-host connection functions, or a toolkit copied from another PC.

### Where to Paste the Block
---

PowerShell loads up to four profile files in this order, and later files can redefine functions from earlier ones:

| Order | Profile | Variable |
|-------|---------|----------|
| 1 | All users, all hosts | `$PROFILE.AllUsersAllHosts` |
| 2 | All users, current host | `$PROFILE.AllUsersCurrentHost` |
| 3 | Current user, all hosts (`Documents\PowerShell\profile.ps1`) | `$PROFILE.CurrentUserAllHosts` |
| 4 | Current user, current host (`Microsoft.PowerShell_profile.ps1`) | `$PROFILE` / `$PROFILE.CurrentUserCurrentHost` |

The Chris Titus Tech profile installs its own `Microsoft.PowerShell_profile.ps1` and replaces it when `Update-Profile` runs, so anything pasted into that file is lost on update. Its README says to put personal customisations in the current-user all-hosts profile instead, which its `Edit-Profile` (alias `ep`) command opens:

```powershell
# Option 1: all-hosts profile (recommended with the Chris Titus profile)
Edit-Profile                       # or: notepad $PROFILE.CurrentUserAllHosts

# Option 2: CTTcustom.ps1 beside the main profile, also loaded by the Chris Titus profile
notepad (Join-Path (Split-Path $PROFILE) 'CTTcustom.ps1')
```

With any other existing profile, paste the block at the end of `$PROFILE` so nothing later in the file redefines it.

### Check for Name Conflicts
---

A host alias is a global function. If any profile also defines a function or alias with the same name (for example an old hand-written `function HOST01 { ... }`, or a name the existing profile already uses such as `g`, `ff`, `df` or `which` in the Chris Titus profile), whichever is defined last wins. Search every profile file for each alias:

```powershell
$files = @($PROFILE.AllUsersAllHosts, $PROFILE.AllUsersCurrentHost,
           $PROFILE.CurrentUserAllHosts, $PROFILE.CurrentUserCurrentHost,
           (Join-Path (Split-Path $PROFILE) 'CTTcustom.ps1')) | Where-Object { Test-Path $_ }
foreach ($h in Get-Hosts) {
    Select-String -Path $files -Pattern "^\s*(function\s+$($h.Alias)\b|Set-Alias\s+(-Name\s+)?$($h.Alias)\b)"
}
```

Delete any old static definition that matches a host alias, or rename the alias:

```powershell
Remove-Host HOST01
Add-Host -Alias HOST01-PS -Name HOST01 -Lan <LAN-IP> -Ts <TS-IP> -User <USER>
```

After reloading, confirm the alias is the toolkit's version (the definition contains `Connect-Host` and `-Rdp`):

```powershell
(Get-Command HOST01).Definition
```

### Reuse an Existing Credential File
---

An XML saved earlier on the same machine by the same Windows user can be reused under the toolkit's naming scheme `<Name>_<User>.xml`. Copy it rather than re-entering the password:

```powershell
Copy-Item (Join-Path $HOME '.creds\HOST01.xml') (Join-Path $HOME '.creds\HOST01_<USER>.xml')
(Import-Clixml (Join-Path $HOME '.creds\HOST01_<USER>.xml')).UserName   # confirm the saved login
```

This does not work for XML files from another machine or another user account; DPAPI cannot decrypt them (see [Import-Clixml Fails on a New Machine](#import-clixml-fails-on-a-new-machine)).

### Remove the Entry for the Local Machine
---

When `hosts.json` is copied from another PC, it usually contains an entry for the machine you are now on. Remove it so the alias does not point at itself:

```powershell
Remove-Host <alias-of-this-pc>
```

`hosts.json` then differs per machine; keep that in mind before copying it again.

### Use PowerShell 7 for Elevated Steps
---

TrustedHosts changes need an elevated window, and it must be PowerShell 7 (`pwsh`). Windows PowerShell 5.1 reads a different profile (`Documents\WindowsPowerShell\...`), so the toolkit functions do not exist there and you get `Get-Hosts : The term 'Get-Hosts' is not recognized`. Open an elevated PowerShell 7 window with any of:

```powershell
Start-Process pwsh -Verb RunAs
admin            # Chris Titus profile (alias: su); opens pwsh elevated when pwsh is installed
```

Confirm the version in the elevated window:

```powershell
$PSVersionTable.PSVersion   # should be 7.x
```

### Trust Every Host and Connect Once
---

In the elevated PowerShell 7 window, add every address in `hosts.json` to TrustedHosts in one go:

```powershell
$ips = Get-Hosts | ForEach-Object { $_.Lan; $_.Ts } | Where-Object { $_ }
Set-Item WSMan:\localhost\Client\TrustedHosts -Value ($ips -join ',') -Concatenate -Force
Get-Item WSMan:\localhost\Client\TrustedHosts
```

Then, in a normal window, connect to each alias once. On a new PC every host prompts for its password the first time, because the credential XMLs are created per machine. After that, connections use the saved files.

## Daily Use
---

| Task | Command |
|------|---------|
| PowerShell session (LAN first, Tailscale fallback) | `SRV01` |
| Force Tailscale | `HOST01 -Tailscale` |
| Connect as another user | `HOST01 -User Administrator` |
| RDP session | `rdp SRV01` or `SRV01 -Rdp` |
| List hosts | `Get-Hosts \| Format-Table Alias, Name, Lan, Ts, User, Domain` |
| Add a host | `Add-Host -Alias SRV03 -Name SRV03 -Ts <TS-IP> -User Administrator -Domain DOMAIN` |
| Remove a host | `Remove-Host SRV03` |
| Password changed or login wrong | `Reset-HostCredential SRV01` |
| Check which login a file holds | `(Import-Clixml (Get-CredPath SRV01 Administrator)).UserName` |
| List saved credential files | `Get-ChildItem $HOME\.creds` |
| Test a port | `Test-Port <TS-IP> 5985` |
| Leave a session | `exit` |

## RDP (mstsc) Connections
---

RDP uses the same `hosts.json` entries and credential XML files. No extra host setup is needed in the toolkit.

### How the RDP Launcher Works
---

```
rdp SRV01
  -> Connect-Rdp -Alias SRV01
     1. Look up SRV01 in hosts.json
     2. Load (or create) $HOME\.creds\SRV01_Administrator.xml  (same file as the PowerShell alias)
     3. -Tailscale given, or no LAN IP?          -> use Tailscale IP
        LAN IP answers on TCP 3389 within 1 s?    -> use LAN IP
        otherwise                                 -> use Tailscale IP
     4. cmdkey /generic:TERMSRV/<target> /user:<saved user> /pass:<saved password>
     5. mstsc /v:<target>
```

`cmdkey` writes the login into Windows Credential Manager under `TERMSRV/<target>`, which is where mstsc looks for saved credentials for that address, so mstsc connects without prompting. The entry is rewritten on every launch, so a `Reset-HostCredential` is picked up the next time you run `rdp`.

### RDP Usage
---

| Task | Command |
|------|---------|
| RDP to a host (LAN first, Tailscale fallback) | `rdp SRV01` |
| Same, via the host alias | `SRV01 -Rdp` |
| Force Tailscale | `rdp HOST01 -Tailscale` |
| Different user (saves its own XML) | `rdp HOST01 -User Administrator` |

On first connect to each address, expect a certificate warning (see [RDP Certificate Warning](#rdp-certificate-warning)).

### Managing Saved RDP Credentials
---

```powershell
# List RDP entries in Credential Manager
cmdkey /list:TERMSRV/*

# Remove one
cmdkey /delete:TERMSRV/<TS-IP>
```

Credential Manager entries are per user and per machine, like the XML files. They are recreated on the first `rdp` run on a new machine.

## Moving the Toolkit to Another Machine
---

### What Can and Cannot Be Copied
---

| Item | Copy to new machine? | Reason |
|------|---------------------|--------|
| Script block / `RemoteConnect.ps1` | Yes | Plain text |
| `hosts.json` | Yes | Plain JSON, no secrets |
| `<Name>_<User>.xml` credential files | No | DPAPI-encrypted for the original user on the original machine. Recreated on first connect |
| Credential Manager `TERMSRV/*` entries | No | Per user and machine. Recreated on first `rdp` |
| TrustedHosts | No | Local WinRM client setting. Set again from an elevated prompt |
| SSH private keys | Possible, not recommended | Generate a new key per machine so each machine can be revoked separately |

### Migration Steps
---

On the new machine, in PowerShell 7:

```powershell
# 1. Create the profile and paste the script block (Steps 1 to 3 above)
if (-not (Test-Path $PROFILE)) { New-Item -ItemType File -Path $PROFILE -Force }
notepad $PROFILE

# 2. Copy hosts.json from the old machine (USB, OneDrive, file share)
New-Item -ItemType Directory -Force (Join-Path $HOME '.creds') | Out-Null
Copy-Item "<path-to-copy>\hosts.json" (Join-Path $HOME '.creds\hosts.json')

# 3. Reload and check
. $PROFILE
Get-Hosts | Format-Table Alias, Name, Lan, Ts, User, Domain
```

Then run [Step 5: Add Hosts to TrustedHosts](#step-5-add-hosts-to-trustedhosts) from an elevated prompt, and connect to each alias once to create that machine's credential files. If there is no `hosts.json` to copy, run the `Add-Host` commands from [Step 4](#step-4-add-hosts) instead.

## SSH Key Setup for Linux Hosts
---

Linux hosts are reached over SSH, not WinRM, so they are not added with `Add-Host`. Windows includes the OpenSSH client (`ssh`, `scp`, `ssh-keygen`).

### Step 1: Generate the Key
---

```powershell
$key = Join-Path $HOME '.ssh\<KEYNAME>'
New-Item -ItemType Directory -Force (Split-Path $key) | Out-Null
ssh-keygen -t ed25519 -C "<KEYNAME>" -f $key
```

| Flag | Purpose |
|------|---------|
| `-t ed25519` | Key type |
| `-C "<KEYNAME>"` | Comment (label shown at the end of the public key) |
| `-f` | Output file. Creates `<KEYNAME>` (private) and `<KEYNAME>.pub` (public) |

### Step 2: Copy the Public Key to the Server
---

You type the account password twice (once for `scp`, once for `ssh`).

```powershell
scp "$key.pub" <LINUX-USER>@<LAN-IP>:/tmp/<KEYNAME>.pub
ssh <LINUX-USER>@<LAN-IP> "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat /tmp/<KEYNAME>.pub >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys && rm /tmp/<KEYNAME>.pub"
```

`mkdir -p` does nothing if `~/.ssh` already exists, and `>>` appends, so existing keys are kept. Use a normal user account rather than `root`; many distributions set `PermitRootLogin prohibit-password` in `sshd_config`, which refuses root password logins.

### Step 3: Test the Key
---

```powershell
ssh -i $key <LINUX-USER>@<LAN-IP>
```

It should log in without a password prompt. Use `sudo` for root tasks.

### Step 4: Add an SSH Config Entry
---

Add entries to `$HOME\.ssh\config` so a short name selects the address, user and key:

```powershell
Add-Content -Path (Join-Path $HOME '.ssh\config') -Value @"

Host linux01
    HostName <TS-IP>
    User <LINUX-USER>
    IdentityFile ~/.ssh/<KEYNAME>

Host linux01-lan
    HostName <LAN-IP>
    User <LINUX-USER>
    IdentityFile ~/.ssh/<KEYNAME>
"@
```

Connect with:

```powershell
ssh linux01
ssh linux01-lan
```

## Troubleshooting
---

### TrustedHosts Error
---

Symptom:

```
The WinRM client cannot process the request. If the authentication scheme is different from Kerberos,
or if the client computer is not joined to a domain, then HTTPS transport must be used or the
destination machine must be added to the TrustedHosts configuration setting.
```

Connecting by IP address means Kerberos cannot be used, so the target must be in TrustedHosts. Run [Step 5](#step-5-add-hosts-to-trustedhosts) from an elevated prompt.

### Access Is Denied
---

Symptom: `Connecting to remote server <IP> failed ... Access is denied.`

The network path and TrustedHosts are working at this point; the login is wrong or not permitted. Isolate it:

```powershell
# 1. What is saved?
(Import-Clixml (Get-CredPath SRV01 Administrator)).UserName

# 2. Does a fresh login work?
Enter-PSSession -ComputerName <TS-IP> -Credential (Get-Credential "DOMAIN\Administrator")

# 3. If 2 works, overwrite the saved file
Reset-HostCredential SRV01
```

If step 2 also fails, check on the target (console or RDP):

```powershell
(Get-CimInstance Win32_ComputerSystem) | Select-Object Name, Domain, PartOfDomain
Get-LocalGroupMember Administrators
Enable-PSRemoting -Force
```

### Wrong Username Prefix on Domain Hosts
---

Without `-Domain`, the first-run prompt is pre-filled `<Name>\<User>` (for example `SRV01\Administrator`), which is the server's local account, not the domain account. If the local password differs, the result is Access Is Denied. Fix:

```powershell
Add-Host -Alias SRV01 -Name SRV01 -Ts <TS-IP> -User Administrator -Domain DOMAIN
Reset-HostCredential SRV01
```

A sign that a session is using a domain account: the remote profile path is `C:\Users\Administrator.DOMAIN` on member servers. If the connect line shows a username with no prefix (for example `as Administrator`), the XML was saved without one; it may still work, and `Reset-HostCredential` saves it with the correct prefix.

### Function Ignores -User or Uses Old Settings
---

An older definition is loaded. Check and reload:

```powershell
Select-String -Path $PROFILE -Pattern 'function (Connect-Host|Connect-Rdp|Register-HostFunction)'
. $PROFILE
(Get-Command SRV01).Definition
```

The alias definition should contain `-Domain` and `-Rdp`.

### Domain Column Missing from Get-Hosts Output
---

`Format-Table` takes its columns from the first object. If the first host in `hosts.json` was saved before the Domain field existed, the column is hidden. Name the columns explicitly:

```powershell
Get-Hosts | Format-Table Alias, Name, Lan, Ts, User, Domain
```

Re-running `Add-Host` for the first host also adds the field to its entry.

### Tailscale Address Times Out
---

`Enable-PSRemoting` creates a firewall rule for the Public network profile that only allows connections from the local subnet. Tailscale addresses (`100.64.0.0/10`) are not the local subnet, so the Tailscale route may be blocked. Test from the client:

```powershell
Test-Port <TS-IP> 5985   # WinRM
Test-Port <TS-IP> 3389   # RDP
```

If either returns `False`, on the target from an elevated prompt:

```powershell
# Inspect the current WinRM rule scope
Get-NetFirewallRule -Name WINRM-HTTP-In-TCP* | Get-NetFirewallAddressFilter

# Allow WinRM and RDP from the Tailscale range
New-NetFirewallRule -DisplayName "WinRM HTTP from Tailscale" -Direction Inbound -Protocol TCP -LocalPort 5985 -RemoteAddress 100.64.0.0/10 -Action Allow
New-NetFirewallRule -DisplayName "RDP from Tailscale" -Direction Inbound -Protocol TCP -LocalPort 3389 -RemoteAddress 100.64.0.0/10 -Action Allow
```

### Get-LocalGroupMember Fails on a Domain Controller
---

```
Get-LocalGroupMember : Group Administrators was not found.
```

Expected on a DC. Domain controllers have no local accounts or local groups; use the AD cmdlets:

```powershell
Get-ADGroupMember "Domain Admins"
Get-ADGroupMember "Administrators"
```

### Cannot Reach a Second Server from Inside a Session
---

From inside a session on `DC01` you cannot open another session to `SRV02` or reach file shares with your credentials. This is the PowerShell remoting second-hop limit: credentials are not delegated onward by default. Connect to each server directly from your workstation, or pass credentials explicitly in the inner command:

```powershell
Invoke-Command -ComputerName SRV02 -Credential (Get-Credential "DOMAIN\Administrator") -ScriptBlock { hostname }
```

Other options (CredSSP, Kerberos constrained delegation) are covered in the Microsoft second-hop article in the references.

### Import-Clixml Fails on a New Machine
---

An XML copied from another machine or user cannot be decrypted. Delete the copied files and let each alias recreate its own:

```powershell
Remove-Item (Join-Path $HOME '.creds\*.xml')
SRV01
```

### Get-Hosts Is Not Recognized
---

```
Get-Hosts : The term 'Get-Hosts' is not recognized as the name of a cmdlet, function, script file, or operable program.
```

The window did not load the profile that contains the toolkit. Most common cause: the window is Windows PowerShell 5.1 (often an elevated window opened from the Start menu), which reads `Documents\WindowsPowerShell\` rather than `Documents\PowerShell\`. Check and switch:

```powershell
$PSVersionTable.PSVersion      # 5.1 = wrong shell
Start-Process pwsh -Verb RunAs # open elevated PowerShell 7
```

If it is PowerShell 7, check the block is in a profile file that loads (`$PROFILE | Select-Object *`) and reload with `. $PROFILE`, or `. $PROFILE.CurrentUserAllHosts` if it was placed there.

### RDP Prompts for a Password Anyway
---

Check the Credential Manager entry exists and holds the right user:

```powershell
cmdkey /list:TERMSRV/*
```

If the entry is correct but mstsc reports that Windows Defender Credential Guard does not allow using saved credentials, Credential Guard is blocking saved RDP credentials on the client. This is a documented Credential Guard limitation, and Credential Guard is enabled by default on many Windows 11 22H2+ devices. Type the password at the prompt, or use Remote Credential Guard as described in the Microsoft references.

Passwords containing a double quote (`"`) may not pass correctly to `cmdkey` on the command line. Most likely outcome: the saved entry holds a truncated password and the logon fails. Type the password manually for that host in that case.

### RDP Certificate Warning
---

Connecting by IP address means the target's certificate (issued to its computer name) does not match the address, so mstsc shows an identity warning on first connect. Confirm the certificate name is the expected host, tick "Don't ask me again for connections to this computer", and connect.

## Security Notes
---

- DPAPI-protected XML files are only readable by the same user on the same machine, but any process running as that user can decrypt them. Keep `$HOME\.creds` out of shared or synced folders.
- TrustedHosts turns off the client's verification of the remote computer's identity for the listed entries. Avoid `*`; list specific IPs.
- WinRM over HTTP (5985) encrypts session traffic after authentication, but server identity is not verified for TrustedHosts entries. On untrusted networks use HTTPS (5986) or keep traffic inside Tailscale.
- `Connect-Rdp` passes the password to `cmdkey` as a command-line argument, so it is briefly visible to anything on the client that can read process command lines (for example process creation auditing with command-line logging). Acceptable on a personal admin workstation; avoid on shared machines.
- Generate a separate SSH key per client machine so one machine's key can be removed from `authorized_keys` without affecting the others.
- Do not commit `hosts.json` to a public repository; it maps your internal and Tailscale addresses.

## References
---

- Microsoft - Export-Clixml (DPAPI credential encryption): https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/export-clixml
- Microsoft - Import-Clixml: https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/import-clixml
- Microsoft - ConvertFrom-Json: https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/convertfrom-json
- Microsoft - ConvertTo-Json: https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/convertto-json
- Microsoft - about_Profiles: https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_profiles
- Microsoft - about_Execution_Policies: https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_execution_policies
- Microsoft - about_Function_Provider: https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_function_provider
- Microsoft - Enter-PSSession: https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/enter-pssession
- Microsoft - Enable-PSRemoting (firewall rule scope on public networks): https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/enable-psremoting
- Microsoft - about_Remote_Requirements: https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_remote_requirements
- Microsoft - about_Remote_Troubleshooting (TrustedHosts, IP addresses, access denied): https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_remote_troubleshooting
- Microsoft - Security considerations for PowerShell Remoting using WinRM: https://learn.microsoft.com/en-us/powershell/scripting/security/remoting/winrmsecurity
- Microsoft - Making the second hop in PowerShell Remoting: https://learn.microsoft.com/en-us/powershell/scripting/security/remoting/ps-remoting-second-hop
- Microsoft - Test-NetConnection: https://learn.microsoft.com/en-us/powershell/module/nettcpip/test-netconnection
- Microsoft - TcpClient.ConnectAsync: https://learn.microsoft.com/en-us/dotnet/api/system.net.sockets.tcpclient.connectasync
- Microsoft - New-NetFirewallRule: https://learn.microsoft.com/en-us/powershell/module/netsecurity/new-netfirewallrule
- Microsoft - cmdkey: https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/cmdkey
- Microsoft - mstsc: https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/mstsc
- Microsoft - Enable Remote Desktop on your PC: https://learn.microsoft.com/en-us/windows-server/remote/remote-desktop-services/clients/remote-desktop-allow-access
- Microsoft - Considerations and known issues when using Credential Guard: https://learn.microsoft.com/en-us/windows/security/identity-protection/credential-guard/considerations-known-issues
- Microsoft - Remote Credential Guard: https://learn.microsoft.com/en-us/windows/security/identity-protection/remote-credential-guard
- Microsoft - Local accounts: https://learn.microsoft.com/en-us/windows/security/identity-protection/access-control/local-accounts
- Microsoft - Active Directory accounts: https://learn.microsoft.com/en-us/windows-server/identity/ad-ds/manage/understand-default-user-accounts
- Microsoft - Key-based authentication in OpenSSH for Windows: https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_keymanagement
- Tailscale - What are these 100.x.y.z addresses?: https://tailscale.com/kb/1015/100.x-addresses
- Chris Titus Tech - powershell-profile (README, Customize section): https://github.com/ChrisTitusTech/powershell-profile
- OpenBSD - ssh-keygen(1): https://man.openbsd.org/ssh-keygen
- OpenBSD - scp(1): https://man.openbsd.org/scp
- OpenBSD - ssh_config(5): https://man.openbsd.org/ssh_config
- OpenBSD - sshd_config(5): https://man.openbsd.org/sshd_config
