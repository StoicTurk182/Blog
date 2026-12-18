---
title: "pfSense Serial Console Lockout Recovery"
date: 2026-12-18
draft: false
description: "Regain GUI or SSH access to a pfSense CE / Plus firewall over the serial console: USB-serial drivers and COM ports, triage from the admin PC and the firewall, filter log analysis, sshguard, EasyRule, config restore and the floating rule Quick trap."
categories: ["Networking"]
tags: ["pfSense", "Netgate", "Firewall", "Serial Console", "Troubleshooting", "pf", "EasyRule", "Floating Rules"]
readingTime: true
toc: true
author: "Andrew Jones"
authorBio: "Systems administration and IT infrastructure"
featuredImage: "/images/posts/pfsense_logo.png"
socialShare: false
---
# pfSense Serial Console Lockout Recovery

Quick reference for regaining GUI or SSH access to a pfSense CE / pfSense Plus firewall (including Netgate appliances) using the serial console, when a firewall rule, sshguard lockout, routing problem or bad configuration change has cut off network management access. Network agnostic: every address and name is a placeholder unless it is explicitly labelled as an example.

As I have been working with firewalls a lot over the last few months and in particular NetGate devices. I wanted to find different methods of interaction and the below is a collection some of the really useful commands I have discovered thus far. These would be very useful in the event that you did not have access to Putty. Or wanted better functionality.

There is also a collection of general tips and references to support any engineer using the console / serial terminal. These commands can help undo bad configurations to gain access. Another recommendation would be a variation of console cable. 

**Table of Contents**

1. [Placeholders Used in This Document](#placeholders-used-in-this-document)
2. [Decision Table](#decision-table)
3. [Connecting to the Serial Console](#connecting-to-the-serial-console)
	1. [Terminal Settings](#terminal-settings)
	2. [Windows: Identify the USB-Serial Chip](#windows-identify-the-usb-serial-chip)
	3. [Windows: Install the Driver Manually](#windows-install-the-driver-manually)
	4. [Windows: Find the COM Port](#windows-find-the-com-port)
	5. [Windows: Connect with PuTTY or plink](#windows-connect-with-putty-or-plink)
	6. [macOS and Linux](#macos-and-linux)
4. [Console Orientation](#console-orientation)
	1. [Recognising Where You Are](#recognising-where-you-are)
	2. [Key Console Menu Options](#key-console-menu-options)
	3. [Confirm You Are on the Right Device](#confirm-you-are-on-the-right-device)
5. [Triage from the Admin PC](#triage-from-the-admin-pc)
	1. [Port and Route Checks](#port-and-route-checks)
	2. [Out-of-Band Liveness Check (Tailscale)](#out-of-band-liveness-check-tailscale)
	3. [Gotcha: Phone USB Tether Hijacking the Default Route](#gotcha-phone-usb-tether-hijacking-the-default-route)
6. [Triage on the Firewall](#triage-on-the-firewall)
	1. [Interface and Upstream Checks](#interface-and-upstream-checks)
	2. [Inspect the Loaded Ruleset](#inspect-the-loaded-ruleset)
	3. [sshguard Login Protection Table](#sshguard-login-protection-table)
	4. [Watch the Filter Log Live](#watch-the-filter-log-live)
	5. [Reading a filterlog Line](#reading-a-filterlog-line)
7. [Recovery Actions](#recovery-actions)
	1. [EasyRule Temporary Pass](#easyrule-temporary-pass)
	2. [Disable and Re-enable pf](#disable-and-re-enable-pf)
	3. [Restore a Previous Configuration](#restore-a-previous-configuration)
	4. [Other Console Fixes](#other-console-fixes)
8. [Floating Rules and the Quick Option](#floating-rules-and-the-quick-option)
9. [Cleanup Checklist](#cleanup-checklist)
10. [Example Incident Summary](#example-incident-summary)
11. [References](#references)

## Placeholders Used in This Document
---

| Placeholder | Meaning |
|-------------|---------|
| `<ADMIN_PC_IP>` | IP address of the workstation you manage the firewall from |
| `<FW_IP>` | Firewall interface IP you are trying to reach (GUI/SSH target) |
| `<INTERFACE>` | pfSense interface name as used by EasyRule (for example `wan`, `lan`, `opt1`) |
| `<IF_DEVICE>` | FreeBSD device name of the interface (for example `igc0`, `ix0`, `igc2.60`) |
| `<GUI_PORT>` | Web GUI port (default 443) |
| `<SSH_PORT>` | SSH port (default 22) |
| `<UPSTREAM_GW>` | Next-hop gateway upstream of the firewall |
| `<COMx>` | Windows COM port assigned to the USB-serial adapter |
| `<TS_NODE>` | Tailscale machine name or 100.x address of the firewall |

All firewall shell commands in this document avoid `#` comments and the `!` character so they are safe to paste into tcsh (the default pfSense shell) as well as sh.

## Decision Table
---

Work top to bottom. Stop at the first row that matches.

| Symptom | Likely cause | Go to |
|---------|--------------|-------|
| No route or wrong interface chosen on admin PC (`Find-NetRoute` shows unexpected interface) | Client-side routing, VPN or tether route | [Triage from the Admin PC](#triage-from-the-admin-pc) |
| Tailscale ping to firewall works, GUI/SSH port times out | Firewall alive; filter rule or sshguard blocking | [Triage on the Firewall](#triage-on-the-firewall) |
| Port connection refused (RST) rather than timeout | Service down, wrong port, or nothing listening | [Key Console Menu Options](#key-console-menu-options) (option 11 / 14) |
| Source IP present in sshguard table | Failed login lockout | [sshguard Login Protection Table](#sshguard-login-protection-table) |
| filter.log shows `block` from `<ADMIN_PC_IP>` with a default deny tracker | No pass rule matched (or pass rule is non-quick floating) | [EasyRule Temporary Pass](#easyrule-temporary-pass), then [Floating Rules](#floating-rules-and-the-quick-option) |
| filter.log shows nothing for `<ADMIN_PC_IP>` | Traffic not reaching firewall (upstream route, NAT, wrong interface) | [Interface and Upstream Checks](#interface-and-upstream-checks) |
| Lockout started right after a GUI change | Bad configuration change | [Restore a Previous Configuration](#restore-a-previous-configuration) |
| Nothing else works and you need access now | Unknown | [Disable and Re-enable pf](#disable-and-re-enable-pf) (last resort) |

## Connecting to the Serial Console
---

### Terminal Settings
---

Netgate documents the same settings across its appliances:

| Setting | Value |
|---------|-------|
| Speed | 115200 |
| Data bits | 8 |
| Parity | None |
| Stop bits | 1 |
| Flow control | Off (or XON/XOFF). Hardware flow control (RTS/CTS) must be disabled |

If the screen is blank after connecting, press Enter once or twice to redraw the menu.

Port type varies by model. For example, the Netgate 4200 has a USB Micro-B console using a Silicon Labs CP210x bridge, plus an RJ45 console that needs a third-party adapter. Check the "Connecting to the Console" page for the specific model (see References).

### Windows: Identify the USB-Serial Chip
---

The USB Vendor ID (VID) in the hardware ID tells you which driver is needed.

On the admin PC (PowerShell):

```powershell
Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match 'VID_(0403|10C4|067B)' } |
    Select-Object Status, Class, FriendlyName, InstanceId
```

A device with Status `Error` or `Unknown` and Class `Other` / blank usually means no driver is bound.

| VID | Vendor | Typical chips | Driver |
|-----|--------|---------------|--------|
| `0403` | FTDI | FT232R, FT231X, FT2232 | https://ftdichip.com/drivers/vcp-drivers/ |
| `10C4` | Silicon Labs | CP2102, CP2104, CP210x | https://www.silabs.com/developers/usb-to-uart-bridge-vcp-drivers |
| `067B` | Prolific | PL2303 | https://www.prolific.com.tw/ (PL2303 driver downloads) |

VID assignments are from the public USB ID repository (linux-usb.org usb.ids).

### Windows: Install the Driver Manually
---

Windows 10/11 normally installs FTDI and CP210x drivers through Windows Update automatically (Netgate notes this can take up to 3 minutes for the CP210x). If it does not, extract the vendor driver package and install the INF.

On the admin PC (elevated PowerShell or cmd):

```powershell
pnputil /add-driver "C:\Drivers\CP210x\*.inf" /subdirs /install
```

Then unplug and replug the cable, and re-run the `Get-PnpDevice` check. The device should now appear under Class `Ports` with Status `OK`.

### Windows: Find the COM Port
---

On the admin PC (PowerShell):

```powershell
Get-CimInstance Win32_SerialPort | Select-Object DeviceID, Name, PNPDeviceID
```

Some USB-serial drivers do not register with `Win32_SerialPort`. If the list is empty, use the PnP view instead:

```powershell
Get-PnpDevice -Class Ports -PresentOnly | Select-Object FriendlyName, Status
```

The friendly name ends with the port, for example `Silicon Labs CP210x USB to UART Bridge (COM11)`.

### Windows: Connect with PuTTY or plink
---

PuTTY GUI:

| Field | Value |
|-------|-------|
| Connection type | Serial |
| Serial line | `<COMx>` |
| Speed | 115200 |
| Connection > Serial > Data bits / Stop bits / Parity | 8 / 1 / None |
| Connection > Serial > Flow control | None |

plink (command line, ships with PuTTY). On the admin PC (PowerShell or cmd):

```powershell
plink -serial <COMx> -sercfg 115200,8,n,1,N
```

In `-sercfg`, the final `N` means no flow control (`X` = XON/XOFF, `R` = RTS/CTS, `D` = DSR/DTR). Close the session with Ctrl+C or by closing the window. Only one program can hold a COM port at a time, so close PuTTY before using plink and vice versa.

### macOS and Linux
---

On macOS (Terminal):

```bash
ls -l /dev/cu.*
sudo screen /dev/cu.usbserial-<id> 115200
```

On Linux (shell):

```bash
sudo dmesg | tail -20
ls -l /dev/ttyUSB*
sudo screen /dev/ttyUSB0 115200
```

Alternatives and options:

| Need | Command |
|------|---------|
| Garbled characters | `sudo screen -U <device> 115200` |
| Explicitly disable flow control | `sudo screen <device> 115200,-ixon` |
| minicom (Linux) | `minicom -D /dev/ttyUSB0 -b 115200` |
| Exit screen | Ctrl+A then `\` |

CP210x adapters on macOS may enumerate as `/dev/cu.SLAB_USBtoUART` when the Silicon Labs driver is used rather than the built-in driver (inference from vendor driver naming; confirm with `ls -l /dev/cu.*`).

## Console Orientation
---

### Recognising Where You Are
---

| What you see | Where you are | How to get back to the menu |
|--------------|---------------|------------------------------|
| Numbered menu ending `Enter an option:` | Console menu | Already there |
| Prompt like `[26.07.2-RELEASE][admin@fw01.example]/root:` | tcsh shell started from option 8 | `exit` |
| Bare `#` prompt | Root shell, most likely `sh` (pfSense's tcsh prompt normally shows version and hostname; inference) | `exit`, or run `/etc/rc.initial` to draw the menu inside the current shell |
| `login:` | Console password protection is enabled | Log in with an admin account |

Netgate documents that the option 8 shell is tcsh and that `sh` is the only other shell available. Running `/etc/rc.initial` starts the menu script directly; observed behaviour is that exiting the shell returns you to the menu.

### Key Console Menu Options
---

Verified against the Netgate console menu documentation:

| Option | Name | Use during a lockout |
|--------|------|----------------------|
| 2 | Set interface(s) IP address | Re-address an interface, switch GUI from HTTPS to HTTP, and re-enable the LAN anti-lockout rule |
| 3 | Reset admin account and password | Restore the `admin` account and set a new password (no longer resets to a default password) |
| 7 | Ping host | Quick reachability test without dropping to the shell |
| 8 | Shell | All the triage and recovery commands below |
| 10 | Filter Logs | Live raw filter log (same data as `filter.log`) |
| 11 | Restart GUI | Restart the web configurator (nginx) if the GUI hangs or refuses connections |
| 14 | Enable/Disable Secure Shell (sshd) | Turn SSH on if it was disabled |
| 15 | Restore recent configuration | List and restore an earlier `config.xml` from Config History |
| 16 | Restart PHP-FPM | GUI returns 502/504 errors |

Avoid option 4 (factory reset) unless you have a backup; it wipes the configuration.

### Confirm You Are on the Right Device
---

Before changing anything, confirm which firewall the cable is plugged into. On the firewall console shell:

```sh
hostname
uname -a
uptime
cat /etc/version
```

Uptime is useful for spotting an unexpected reboot (for example a power issue or a crash) as the real cause of the outage.

## Triage from the Admin PC
---

### Port and Route Checks
---

On the admin PC (PowerShell):

```powershell
Test-NetConnection <FW_IP> -Port <GUI_PORT>
Test-NetConnection <FW_IP> -Port <SSH_PORT>
Find-NetRoute -RemoteIPAddress <FW_IP> | Select-Object InterfaceAlias, IPAddress, NextHop, RouteMetric, InterfaceMetric
tracert -d <FW_IP>
```

| Result | Interpretation |
|--------|----------------|
| `TcpTestSucceeded : True` | Port reachable; problem is in the browser, certificate, or credentials |
| TCP fails after a delay (timeout) | Packet silently dropped: firewall rule, sshguard, or routing |
| TCP fails immediately | RST received: nothing listening, wrong port, or service stopped |
| `Find-NetRoute` shows an unexpected `InterfaceAlias` | Traffic leaving the wrong adapter (VPN, Tailscale subnet route, tether) |
| `tracert` stops before the firewall | Upstream router or route missing |

### Out-of-Band Liveness Check (Tailscale)
---

If the firewall runs the Tailscale package, a Tailscale ping proves the box is alive and reachable even when the normal path is broken. On the admin PC (PowerShell):

```powershell
tailscale ping <TS_NODE>
tailscale status
```

A pong confirms the firewall is up and its Tailscale daemon is working, which narrows the fault to the filter rules or the normal routed path rather than a dead device. Be aware that a Tailscale subnet route can also be the cause of a lockout if it captures the subnet you are trying to reach on the LAN path; check `Find-NetRoute` for the Tailscale interface.

### Gotcha: Phone USB Tether Hijacking the Default Route
---

Plugging in a phone (for example to charge it) with USB tethering enabled creates a "Remote NDIS" network adapter. Windows assigns interface metrics automatically based on link speed, and in the incident this document was based on, the tether adapter installed a default route with a lower metric than the wired adapter, so traffic to the firewall left via the phone's mobile network instead.

Detect it. On the admin PC (PowerShell):

```powershell
Get-NetRoute -DestinationPrefix 0.0.0.0/0 | Sort-Object { $_.RouteMetric + (Get-NetIPInterface -InterfaceIndex $_.ifIndex -AddressFamily IPv4).InterfaceMetric } |
    Select-Object InterfaceAlias, NextHop, RouteMetric, ifIndex
Get-NetAdapter | Where-Object InterfaceDescription -match 'NDIS' | Select-Object Name, InterfaceDescription, Status
```

Fix it by raising the tether adapter's metric so the wired adapter wins (elevated PowerShell):

```powershell
Set-NetIPInterface -InterfaceAlias "<TETHER_ADAPTER_NAME>" -InterfaceMetric 500
```

Or simply disable USB tethering on the phone. Setting a manual metric turns off automatic metric for that interface; revert with `Set-NetIPInterface -InterfaceAlias "<TETHER_ADAPTER_NAME>" -AutomaticMetric Enabled`.

## Triage on the Firewall
---

All commands in this section run on the firewall console shell (option 8).

### Interface and Upstream Checks
---

```sh
ifconfig <IF_DEVICE>
netstat -rn -f inet
ping -c 3 <UPSTREAM_GW>
ping -c 3 <ADMIN_PC_IP>
```

Check that the interface is `UP`, has `status: active`, and carries the expected `inet` address. If the firewall cannot ping the admin PC, the return path (routing, upstream NAT, or a missing static route on an upstream router) is the more likely fault than an inbound rule.

### Inspect the Loaded Ruleset
---

The GUI rules are compiled into a pf ruleset. To see what is actually loaded:

```sh
pfctl -sr | grep -E "<GUI_PORT>|<SSH_PORT>"
pfctl -sr | grep -E "ridentifier 100000010[3-6]"
pfctl -sr | grep "<INTERFACE_DEVICE_OR_DESCRIPTION>"
```

Look for the word `quick` in each matching rule. A `pass` without `quick` can be overridden by any later matching rule, including the default deny (see [Floating Rules and the Quick Option](#floating-rules-and-the-quick-option)). The compiled ruleset file is `/tmp/rules.debug` if you need the full text with comments:

```sh
grep -n "<GUI_PORT>" /tmp/rules.debug
```

### sshguard Login Protection Table
---

pfSense adds clients that repeatedly fail GUI or SSH logins to the `sshguard` pf table.

```sh
pfctl -t sshguard -T show
pfctl -t sshguard -T delete <ADMIN_PC_IP>
pfctl -t sshguard -T flush
```

Netgate documents `pfctl -T flush -t sshguard` from the shell, or Diagnostics > Tables > sshguard in the GUI. Prefer `delete` for a single address over `flush`, which also releases genuine attackers.

### Watch the Filter Log Live
---

pfSense CE 2.5.0 / Plus 21.02 and later write plain text logs, so standard tools work. `clog` only exists on older builds.

```sh
tail -F /var/log/filter.log | grep <ADMIN_PC_IP>
```

Then retry the connection from the admin PC and watch for lines. Press Ctrl+C to stop. Console menu option 10 shows the same feed unfiltered.

### Reading a filterlog Line
---

Format: `<Timestamp> <Hostname> filterlog[pid]: <CSV data>`. For IPv4 TCP the CSV fields are, in order:

| # | Field | # | Field |
|---|-------|---|-------|
| 1 | Rule number | 16 | Protocol ID |
| 2 | Sub rule number | 17 | Protocol text |
| 3 | Anchor | 18 | Length |
| 4 | Tracker (rule ID) | 19 | Source IP |
| 5 | Real interface | 20 | Destination IP |
| 6 | Reason | 21 | Source port |
| 7 | Action | 22 | Destination port |
| 8 | Direction | 23 | Data length |
| 9 | IP version | 24 | TCP flags |
| 10 | TOS | 25 | Sequence number |
| 11 | ECN | 26 | ACK |
| 12 | TTL | 27 | Window |
| 13 | ID | 28 | URG |
| 14 | Offset | 29 | Options |
| 15 | Flags | | |

Illustrative example (constructed, not from a real log):

```
Dec 13 11:20:01 fw01 filterlog[4321]: 72,,,1000000103,igc3,match,block,in,4,0x0,,63,12345,0,DF,6,tcp,52,<ADMIN_PC_IP>,<FW_IP>,51522,<GUI_PORT>,0,S,1234567890,,64240,,mss;nop;wscale;nop;nop;sackOK
```

| Field value | Meaning |
|-------------|---------|
| `1000000103` | Tracker: the IPv4 inbound default deny rule |
| `igc3` | Real interface the packet arrived on |
| `block` / `in` | Blocked, inbound |
| `S` | TCP SYN: a new connection attempt |

Default deny tracker IDs (from the pfSense ruleset, Redmine #12872):

| Tracker | Rule |
|---------|------|
| 1000000103 | Default deny rule IPv4, inbound |
| 1000000104 | Default deny rule IPv4, outbound |
| 1000000105 | Default deny rule IPv6, inbound |
| 1000000106 | Default deny rule IPv6, outbound |

Any other tracker can be traced to a specific rule: in the GUI it appears in the rule's details, and on the shell `grep <TRACKER> /tmp/rules.debug` shows the matching line and its label.

## Recovery Actions
---

### EasyRule Temporary Pass
---

EasyRule adds a real pass rule to the interface tab and reloads the filter. Syntax (Netgate docs):

```sh
easyrule
easyrule pass <INTERFACE> tcp <ADMIN_PC_IP> <FW_IP> <GUI_PORT>
easyrule pass <INTERFACE> tcp <ADMIN_PC_IP> <FW_IP> <SSH_PORT>
```

Running `easyrule` with no arguments prints the usage text. Notes:

- Source and destination must be the same address family. Use `any` for any port.
- `<INTERFACE>` is the pfSense interface name. The documented examples use `wan`; for other interfaces, if a friendly name is rejected, try the internal name (`lan`, `opt1`, `opt2` ...) shown in the `<interfaces>` section of the config (`grep -n "<opt" /cf/conf/config.xml`). This fallback is inference, not documented behaviour.
- The rule is persistent. It must be removed in the GUI afterwards (see [Cleanup Checklist](#cleanup-checklist)).
- `easyrule block` / `unblock` / `showblock` exist for blocking source addresses; `unblock` only removes blocks EasyRule created.

### Disable and Re-enable pf
---

Last resort. On the firewall console shell:

```sh
pfctl -d
pfctl -si | grep Status
```

Warnings from Netgate documentation and pf behaviour:

| Effect of `pfctl -d` | Consequence |
|----------------------|-------------|
| Disables all filter rules | Every interface is open, including WAN if it is internet facing |
| Disables NAT | Outbound internet for clients behind NAT stops working |
| Temporary | Almost any GUI save or Apply Changes reloads the ruleset and re-enables pf, so the GUI may lock you out again the moment you click Apply |

Fix the offending rule in the GUI immediately, then confirm pf is back on:

```sh
pfctl -e
pfctl -si | grep Status
```

`Status: Enabled` confirms filtering is active. Never leave pf disabled; disconnect untrusted interfaces physically if you must work with pf off for more than a minute or two.

### Restore a Previous Configuration
---

If the lockout followed a configuration change:

| Method | Where |
|--------|-------|
| Console | Option 15, Restore recent configuration, then pick the entry before the change |
| GUI (once you have temporary access) | Diagnostics > Backup & Restore > Config History |

In the GUI, select the older entry in the left radio column and the newer entry in the right column, then click Compare (Plus) or Diff (CE) to see exactly what changed. Restoring does not reboot automatically; reboot or re-apply the affected area if the change does not take effect. The active configuration file is `/cf/conf/config.xml`.

### Other Console Fixes
---

| Problem | Fix |
|---------|-----|
| Forgotten admin password | Option 3 |
| GUI certificate problem | `pfSsh.php playback generateguicert` on the shell |
| HTTPS broken, need HTTP | Option 2, re-enter the LAN IP; the script offers to revert the GUI to HTTP |
| LAN anti-lockout disabled | Option 2 offers to re-enable it |
| SSH allowed but GUI blocked | SSH local port forward to the GUI port, then browse to `https://localhost:<local_port>` |

Netgate also documents `pfSsh.php playback enableallowallwan`, which adds an allow-all rule on WAN. It is dangerous on an internet-facing WAN and should be avoided in favour of a scoped EasyRule.

## Floating Rules and the Quick Option
---

Key facts from the Netgate Floating Rules documentation:

- Floating rules are processed before interface group rules and interface tab rules.
- With Quick ticked, a match stops processing (first match wins).
- With Quick unticked, the rule only takes effect if no later rule matches; processing becomes "last match wins".
- Netgate's guidance: in most situations, tick Quick.

The trap: a non-quick floating pass rule is evaluated first but does not stop evaluation. If an interface tab rule further down also matches, for example an explicit quick "default deny" block at the bottom of the tab, the interface rule wins and the traffic is blocked even though the floating pass appears to allow it. The filter log will show the interface block rule's tracker, not the floating rule's.

| Floating pass | Interface tab rule | Result |
|---------------|--------------------|--------|
| Quick ticked | Anything | Passed by the floating rule |
| Quick unticked | No matching rule | Passed by the floating rule |
| Quick unticked | Matching quick block | Blocked |

Why use floating rules for management access at all: a floating rule can match on one or more interfaces regardless of which tab is "WAN", which is useful when the upstream interface is expected to change, for example a firewall staged behind a transit link with a PPPoE WAN pre-configured for a later cutover. Recommended pattern for a management-access floating rule:

| Field | Value |
|-------|-------|
| Action | Pass |
| Quick | Ticked |
| Interface | The interface(s) the admin traffic arrives on |
| Direction | In |
| Protocol | TCP |
| Source | Alias of admin workstation addresses |
| Destination | This Firewall (self) |
| Destination port | Alias containing `<GUI_PORT>` and `<SSH_PORT>` |

Using "This Firewall (self)" as the destination matches every address on the firewall, so the rule keeps working if interface addresses change.

## Cleanup Checklist
---

After access is restored, undo every temporary measure:

| Step | Action | Verify |
|------|--------|--------|
| 1 | Fix the root cause in the GUI (for example tick Quick, correct the alias, restore config) | Change applied, filter reloaded |
| 2 | Delete the EasyRule pass rule from the interface tab | Firewall > Rules > `<INTERFACE>`: no "Easy Rule" entry remains |
| 3 | Confirm pf is enabled | `pfctl -si \| grep Status` shows `Enabled` |
| 4 | Re-test access from the admin PC without the temporary rule | `Test-NetConnection <FW_IP> -Port <GUI_PORT>` succeeds |
| 5 | Check the filter log for unexpected blocks or passes | `tail -F /var/log/filter.log \| grep <ADMIN_PC_IP>` |
| 6 | Review sshguard and remove only your own address if still listed | `pfctl -t sshguard -T show` |
| 7 | Revert client-side workarounds (tether metric, disabled VPN, static routes) | `Find-NetRoute` shows the expected interface |
| 8 | Take a fresh configuration backup | Diagnostics > Backup & Restore |
| 9 | Disconnect the console cable and record the incident | Notes updated |

The commands in step 3 and 5 include a pipe; the backslash before `|` is only Markdown table escaping and must not be typed.

## Example Incident Summary
---

Labelled example, from the lab incident on 2026-12-13 that prompted this document. Addresses are lab-specific and for illustration only.

| Item | Detail |
|------|--------|
| Symptom | Admin workstation (example 10.1.10.30) lost GUI access to the firewall on its transit interface (example 172.31.255.2, GUI on a custom port) |
| Out-of-band | Tailscale ping to the firewall succeeded, proving it was alive |
| Client-side factor | A phone USB tether (Remote NDIS) had added a preferred default route; fixed with `Set-NetIPInterface -InterfaceMetric` |
| Console access | FTDI USB-serial adapter on COM11, 115200 8N1, plink |
| Root cause | Floating pass rule "workstation GUI access via transit" had Quick unticked, so the quick default deny on the transit interface tab won |
| Temporary fix | `easyrule pass` for the workstation to the GUI port on the transit interface |
| Permanent fix | Tick Quick on the floating rule |
| Cleanup | Delete the EasyRule entry, confirm `pfctl -si` shows Enabled |

## References
---

- Netgate - Console Menu: https://docs.netgate.com/pfsense/en/latest/config/console-menu.html
- Netgate - Connect to the Console (generic serial guide): https://docs.netgate.com/pfsense/en/latest/hardware/connecting-to-the-serial-console.html
- Netgate - Netgate 4200 USB Console: https://docs.netgate.com/pfsense/en/latest/solutions/netgate-4200/connect-to-console.html
- Netgate - Netgate 4200 RJ45 Console: https://docs.netgate.com/pfsense/en/latest/solutions/netgate-4200/connect-to-rj45-console.html
- Netgate - Troubleshooting Access when Locked Out of the Firewall: https://docs.netgate.com/pfsense/en/latest/troubleshooting/locked-out.html
- Netgate - Using EasyRule to Manage Firewall Rules: https://docs.netgate.com/pfsense/en/latest/firewall/easyrule.html
- Netgate - Floating Rules: https://docs.netgate.com/pfsense/en/latest/firewall/floating-rules.html
- Netgate - Raw Filter Log Format: https://docs.netgate.com/pfsense/en/latest/monitoring/logs/raw-filter-format.html
- Netgate - Working with Log Files: https://docs.netgate.com/pfsense/en/latest/monitoring/logs/manage.html
- Netgate - Firewall Table Contents: https://docs.netgate.com/pfsense/en/latest/firewall/sshlockout.html
- Netgate - Restoring from Backups (Config History): https://docs.netgate.com/pfsense/en/latest/backup/restore.html
- pfSense Redmine #12872 (default deny rule identifiers): https://redmine.pfsense.org/issues/12872
- FreeBSD - pfctl(8) manual page: https://man.freebsd.org/cgi/man.cgi?query=pfctl&sektion=8
- Microsoft - pnputil command syntax: https://learn.microsoft.com/windows-hardware/drivers/devtest/pnputil-command-syntax
- Microsoft - Get-PnpDevice: https://learn.microsoft.com/en-us/powershell/module/pnpdevice/get-pnpdevice
- Microsoft - Win32_SerialPort class: https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-serialport
- Microsoft - Test-NetConnection: https://learn.microsoft.com/en-us/powershell/module/nettcpip/test-netconnection
- Microsoft - Find-NetRoute: https://learn.microsoft.com/en-us/powershell/module/nettcpip/find-netroute
- Microsoft - Set-NetIPInterface: https://learn.microsoft.com/en-us/powershell/module/nettcpip/set-netipinterface
- Microsoft - Configure the Order of Network Interfaces (automatic metric): https://learn.microsoft.com/en-us/windows-server/networking/technologies/network-subsystem/net-sub-interface-metric
- PuTTY - -sercfg serial configuration option: https://documentation.help/PuTTY/using-cmdline-sercfg.html
- plink(1) manual page: https://man.archlinux.org/man/plink.1.en
- FTDI - Virtual COM Port Drivers: https://ftdichip.com/drivers/vcp-drivers/
- Silicon Labs - CP210x USB to UART Bridge VCP Drivers: https://www.silabs.com/developers/usb-to-uart-bridge-vcp-drivers
- Prolific - PL2303 drivers: https://www.prolific.com.tw/
- USB ID Repository (vendor IDs): http://www.linux-usb.org/usb.ids
- Tailscale - CLI reference (tailscale ping): https://tailscale.com/kb/1080/cli
