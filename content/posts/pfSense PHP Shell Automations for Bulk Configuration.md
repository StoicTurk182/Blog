---
title: "pfSense PHP Shell Automations for Bulk Configuration"
date: 2026-12-16
draft: false
description: "Reusable pfSsh.php scripts for bulk pfSense configuration: interface and VLAN descriptions, RFC1918 isolation aliases, port aliases, re-addressing networks, adding interfaces and moving a VLAN trunk to a new parent NIC."
categories: ["Networking"]
tags: ["pfSense", "Netgate", "PHP", "Firewall", "VLAN", "Aliases", "Automation"]
readingTime: true
toc: true
author: "Andrew Jones"
authorBio: "Systems administration and IT infrastructure"
featuredImage: "/images/posts/pfsense_logo.png"
socialShare: false
---
## Overview
---

Reusable PHP shell (`pfSsh.php`) scripts for bulk configuration of pfSense. Every script below was run successfully on pfSense Plus 26.03.1 on a Netgate 4200.

Each script follows the same pattern: read or change values in the configuration tree, call `write_config()` to save (this also creates a config history entry), then apply the change to the running system where needed.

Setting up Netgate devices by hand can be tedious. To make it easier, I looked into the automation options that are available and found some useful methods. This guide covers a simple approach that makes creating VLANs and aliases much quicker. 

## Placeholders
---

Replace every placeholder before running a script.

| Placeholder | Meaning | Example format |
|-------------|---------|----------------|
| `<PREFIX>` | Site or client short name used in descriptions and aliases | `SITE` |
| `<NET>` | Network name | `STAFF`, `GUEST`, `IOT`, `VOIP` |
| `<PREFIX>_<NET>` | Interface description | `SITE_STAFF` |
| `optN` | Internal pfSense interface name (opt1, opt2, ...) | `opt3` |
| `10.X.X.0/24` | Any site subnet | `10.X.20.0/24` |
| `<OLD_SUBNET>` / `<NEW_SUBNET>` | Network address before and after a change (no mask) | `10.X.20.0` |
| `<GW_IP>` | Interface (gateway) address on a network | `10.X.20.254` |
| `<MGMT_SUBNET>` | Management network in CIDR | `10.X.10.0/24` |
| `<OOB_SUBNET>` | Out-of-band network in CIDR | `10.X.99.248/29` |
| `<PRINTER_BLOCK>` | Static block reserved for printers | `10.X.40.32/27` |
| `<GUI_PORT>` | Custom webConfigurator port | `8443` |
| `<TRUNK_PARENT>` / `<OLD_PARENT>` | Current VLAN parent NIC | `igc1` |
| `<NEW_PARENT>` | New VLAN parent NIC | `ix0` |
| `<PHYS_IF>` | Physical NIC for a new interface | `igc3` |
| `<PORT_LABEL>` | Front-panel port label | `LAN2` |
| `<SRC>` | Your admin workstation IP (easyrule) | `192.168.X.10` |
| `<WAN_IP>` | Firewall WAN address | `192.168.X.20` |

## General Rules
---

### Opening the PHP Shell
---

| Method | Steps |
|--------|-------|
| Console menu | Option `12) PHP shell + pfSense tools` |
| From a root shell | Console option `8) Shell`, then run `pfSsh.php` |
| SSH | Same as console, if SSH is enabled |

Paste the script at the `pfSense shell:` prompt, then type `exec;` on its own line to run it. Type `exit` to leave. PHP code must not be pasted into the root shell: root's shell is `tcsh`, which will error on PHP syntax.

### Before Every Script
---

1. Take a backup: Diagnostics > Backup & Restore > Download configuration as XML. The PHP shell has no undo other than restoring config history (Diagnostics > Backup & Restore > Config History) or this backup.
2. Paste in a console-safe way: plain ASCII, single quotes, no smart quotes or tabs from word processors. Keep naming consistent (`<PREFIX>_<NET>`) so later scripts that match on names keep working.
3. Run the matching verify step and check the GUI before moving to the next script.
4. End each script with `exec;`.

### Config API Functions Used
---

| Function | Purpose |
|----------|---------|
| `config_get_path('a/b/c', $default)` | Read a value or array from the config tree |
| `config_set_path('a/b/c', $value)` | Write a value or array into the config tree |
| `write_config('description')` | Save config.xml and add a Config History entry |
| `interface_configure('optN')` | Apply interface settings to the running system |
| `interface_vlan_configure($vlan)` | Create the VLAN pseudo-interface in the OS |
| `filter_configure()` | Reload the firewall ruleset and aliases |

`config_get_path()` and `config_set_path()` exist in pfSense CE 2.7.0 and later and pfSense Plus 23.01 and later. On older releases the same paths must be edited through the global `$config` array instead.

The Kea DHCP backend still stores its settings under the same `dhcpd/optN/...` paths as ISC DHCP, so the DHCP lines below work with either backend.

## Script 1: Bulk Rename Interface Descriptions
---

Purpose: give every interface a consistent `<PREFIX>_<NET>` description in one pass.

Check the internal names first at Interfaces > Assignments (hover each interface) or with the review chain in Script 9.

```php
$map = [
    'lan'  => '<PREFIX>_MGMT',
    'opt1' => '<PREFIX>_STAFF',
    'opt2' => '<PREFIX>_GUEST',
    'opt3' => '<PREFIX>_IOT',
    'opt4' => '<PREFIX>_VOIP',
];
foreach ($map as $if => $descr) {
    if (config_get_path("interfaces/{$if}") === null) { echo "skip {$if}: not found\n"; continue; }
    config_set_path("interfaces/{$if}/descr", $descr);
    echo "{$if} => {$descr}\n";
}
write_config('Bulk rename interface descriptions');
exec;
```

Verify: Interfaces > Assignments shows the new names. Firewall rule tabs and the dashboard pick them up after a page refresh.

Notes:
- Descriptions are labels only. Rules reference interfaces by internal name (`optN`), so renaming does not break rules.
- Aliases and rules that use the interface macros (for example `<PREFIX>_STAFF address`) follow automatically.

## Script 2: Bulk VLAN Descriptions by Parent
---

Purpose: label every VLAN on a trunk parent with the port and network, for example `TRUNK LAN2 - <PREFIX>_STAFF`.

```php
$parent = '<TRUNK_PARENT>';
$label  = '<PORT_LABEL>';
$names  = [
    20 => 'STAFF',
    30 => 'GUEST',
    40 => 'IOT',
    50 => 'VOIP',
];
$vlans = config_get_path('vlans/vlan', []);
foreach ($vlans as $i => $v) {
    if ($v['if'] != $parent || !isset($names[$v['tag']])) { continue; }
    $d = "TRUNK {$label} - <PREFIX>_" . $names[$v['tag']];
    config_set_path("vlans/vlan/{$i}/descr", $d);
    echo "{$v['vlanif']} => {$d}\n";
}
write_config('Bulk VLAN descriptions');
exec;
```

Verify: Interfaces > VLANs shows the new descriptions.

Notes:
- The loop matches on parent and tag, so VLANs on other parents are untouched.
- No apply step is needed; the description is not pushed to the OS.

## Script 3: RFC1918_NET Alias Generator
---

Purpose: create one network alias per network, containing every other site subnet. Rules then pass internet traffic with destination `!RFC1918_<NET>`, which blocks lateral movement between networks while still allowing the internet.

```php
$nets = [
    'MGMT'  => '10.X.10.0/24',
    'STAFF' => '10.X.20.0/24',
    'GUEST' => '10.X.30.0/24',
    'IOT'   => '10.X.40.0/24',
    'VOIP'  => '10.X.50.0/24',
];
$aliases = config_get_path('aliases/alias', []);
foreach ($nets as $name => $own) {
    $others = array_values(array_diff($nets, [$own]));
    $aliases[] = [
        'name'    => "RFC1918_{$name}",
        'type'    => 'network',
        'address' => implode(' ', $others),
        'descr'   => "All site subnets except {$name}",
        'detail'  => implode('||', array_fill(0, count($others), '')),
    ];
    echo "RFC1918_{$name}: " . implode(' ', $others) . "\n";
}
config_set_path('aliases/alias', $aliases);
write_config('Add RFC1918_<NET> aliases');
filter_configure();
exec;
```

Verify: Firewall > Aliases > IP shows each alias. In a root shell, `pfctl -t RFC1918_STAFF -T show` lists the loaded entries.

Notes:
- `address` is space-separated. `detail` holds one per-entry description per address, joined with `||`; it must have the same number of entries as `address`, even if blank.
- Run once only. A second run appends duplicate aliases with the same name; delete the duplicates in the GUI if that happens.
- Despite the name, the alias holds only the site's own subnets, not the whole RFC1918 space. Add other private ranges (for example a VPN pool) if they must also be blocked.

## Script 4: Port and Network Aliases
---

Purpose: create the standard port aliases and the static printer block in one run.

```php
$new = [
    ['name' => 'Printer_Ports', 'type' => 'port',    'address' => '9100 631 443',        'descr' => 'RAW, IPP, IPPS/web'],
    ['name' => 'VOIP_Ports',    'type' => 'port',    'address' => '5060 5061 10000:20000', 'descr' => 'SIP, SIP-TLS, RTP (confirm with provider)'],
    ['name' => 'DNS_Ports',     'type' => 'port',    'address' => '53',                  'descr' => 'DNS'],
    ['name' => 'Admin_Ports',   'type' => 'port',    'address' => '<GUI_PORT> 22',       'descr' => 'webConfigurator and SSH'],
    ['name' => 'Printer_Block', 'type' => 'network', 'address' => '<PRINTER_BLOCK>',     'descr' => 'Static printer range'],
];
$aliases = config_get_path('aliases/alias', []);
$have = array_column($aliases, 'name');
foreach ($new as $a) {
    if (in_array($a['name'], $have)) { echo "skip {$a['name']}: exists\n"; continue; }
    $a['detail'] = implode('||', array_fill(0, count(explode(' ', $a['address'])), ''));
    $aliases[] = $a;
    echo "added {$a['name']}\n";
}
config_set_path('aliases/alias', $aliases);
write_config('Add port and network aliases');
filter_configure();
exec;
```

Verify: Firewall > Aliases > Ports and > IP.

Notes:
- Port ranges use a colon (`10000:20000`), the same format the GUI accepts.
- The SIP and RTP ranges vary by VoIP provider; confirm before relying on `VOIP_Ports`.
- A typical printer rule on the staff network: pass TCP from `<PREFIX>_STAFF subnets` to `Printer_Block` port `Printer_Ports`, placed above the isolation rule.

## Script 5: Change a Network's Subnet in Place
---

Purpose: re-address one network without rebuilding it. Changes the interface address, the DHCP range, and every `RFC1918_` alias that contains the old subnet.

```php
$if   = 'optN';
$old  = '10.X.20.0';        // old network address, no mask
$new  = '10.X.21.0';        // new network address, no mask
$gw   = '10.X.21.254';
$mask = '24';
$from = '10.X.21.10';
$to   = '10.X.21.200';

config_set_path("interfaces/{$if}/ipaddr", $gw);
config_set_path("interfaces/{$if}/subnet", $mask);
if (config_get_path("dhcpd/{$if}") !== null) {
    config_set_path("dhcpd/{$if}/range/from", $from);
    config_set_path("dhcpd/{$if}/range/to", $to);
}
$aliases = config_get_path('aliases/alias', []);
foreach ($aliases as $i => $a) {
    if (strpos($a['name'], 'RFC1918_') !== 0) { continue; }
    $aliases[$i]['address'] = str_replace("{$old}/", "{$new}/", $a['address']);
}
config_set_path('aliases/alias', $aliases);
write_config("Re-address {$if} {$old} to {$new}");
interface_configure($if);
filter_configure();
exec;
```

Verify:
- Interfaces > (network) shows the new address.
- Services > DHCP Server > (network) shows the new range. Static mappings and DNS servers handed out by DHCP must be checked by hand.
- `pfctl -t RFC1918_STAFF -T show` no longer lists the old subnet.

Notes:
- Matching on `"{$old}/"` (with the slash) avoids partial matches such as `10.X.2.0` inside `10.X.20.0`.
- DHCP static mappings, gateway overrides, DNS host overrides and any rules that use literal addresses are not changed by this script.
- If you are connected through the network being changed, you will lose the session; run it from the console or another network.
- Clients keep old leases until renewal; reconnect or renew them.

## Script 6: Add a New Physical Interface (OOB Example)
---

Purpose: assign a spare NIC as a new static network (here an out-of-band management network with no DHCP) and add it to every `RFC1918_` alias.

```php
$if  = 'optN';              // next free optN
$nic = '<PHYS_IF>';
$net = '10.X.99.248/29';    // <OOB_SUBNET>
config_set_path("interfaces/{$if}", [
    'if'     => $nic,
    'descr'  => '<PREFIX>_OOB',
    'enable' => '',
    'ipaddr' => '10.X.99.254',
    'subnet' => '29',
]);
$aliases = config_get_path('aliases/alias', []);
foreach ($aliases as $i => $a) {
    if (strpos($a['name'], 'RFC1918_') !== 0) { continue; }
    $aliases[$i]['address'] .= " {$net}";
    $aliases[$i]['detail']  .= '||';
}
config_set_path('aliases/alias', $aliases);
write_config('Add OOB interface');
interface_configure($if);
filter_configure();
exec;
```

Verify: Interfaces > Assignments lists the new interface; Interfaces > `<PREFIX>_OOB` shows it enabled with the static address; each `RFC1918_` alias includes the new subnet.

Notes:
- Check that `optN` is genuinely free first (`config_get_path('interfaces/optN')` returns null), otherwise you overwrite an existing interface.
- `enable => ''` is how config.xml stores a ticked checkbox.
- A new interface has no pass rules, so all traffic into it is blocked by default until rules are added (for example OOB to This Firewall on `Admin_Ports`, and OOB to `<MGMT_SUBNET>`).
- The new network does not get its own `RFC1918_<NET>` alias; create one with Script 3's logic if it needs internet access.

## Script 7: Move the VLAN Trunk to a New Parent
---

Purpose: move every VLAN from one parent NIC to another (for example copper to SFP+) without deleting and recreating interfaces or rules. It mirrors each VLAN on the new parent, then repoints each assigned interface from `<OLD_PARENT>.<tag>` to `<NEW_PARENT>.<tag>`.

```php
$old = '<OLD_PARENT>';
$new = '<NEW_PARENT>';

// Part A: mirror VLANs on the new parent
$vlans = config_get_path('vlans/vlan', []);
$have  = array_column($vlans, 'vlanif');
foreach ($vlans as $v) {
    if ($v['if'] != $old) { continue; }
    $n = $v;
    $n['if']     = $new;
    $n['vlanif'] = "{$new}.{$v['tag']}";
    if (in_array($n['vlanif'], $have)) { echo "skip {$n['vlanif']}: exists\n"; continue; }
    $n['descr']  = str_replace($old, $new, $v['descr']);
    $vlans[] = $n;
    interface_vlan_configure($n);
    echo "created {$n['vlanif']}\n";
}
config_set_path('vlans/vlan', $vlans);

// Part B: repoint assigned interfaces
foreach (config_get_path('interfaces', []) as $name => $ifc) {
    if (strpos($ifc['if'], "{$old}.") === 0) {
        $to = $new . substr($ifc['if'], strlen($old));
        config_set_path("interfaces/{$name}/if", $to);
        echo "{$name}: {$ifc['if']} => {$to}\n";
    }
}
write_config("Move VLAN trunk {$old} to {$new}");
foreach (config_get_path('interfaces', []) as $name => $ifc) {
    if (strpos($ifc['if'], "{$new}.") === 0) { interface_configure($name); }
}
filter_configure();
exec;
```

Verify:
- Interfaces > Assignments shows each VLAN interface on `<NEW_PARENT>`.
- Interfaces > VLANs lists both sets; the old set is now unassigned.
- Move the switch uplink to the new port and test DHCP and internet from a client on each VLAN.

Notes:
- Rules, DHCP, aliases and descriptions stay attached to `optN`, so nothing else needs editing.
- Expect a short outage on every VLAN while the interfaces are reconfigured. Run from the console or the untagged MGMT port, not over a VLAN being moved.
- After the move is proven, delete the old unassigned VLANs in Interfaces > VLANs, or keep them for rollback.

### Rollback
---

Run the same script with the values swapped:

```php
$old = '<NEW_PARENT>';
$new = '<OLD_PARENT>';
```

Part A skips VLANs that already exist on the original parent, and Part B repoints the interfaces back.

## Script 8: Pre-Stage VLANs Only
---

Purpose: create the VLANs on the new parent ahead of time (for example before the SFP modules arrive) without moving any traffic. This is Part A of Script 7 on its own.

```php
$old = '<OLD_PARENT>';
$new = '<NEW_PARENT>';
$vlans = config_get_path('vlans/vlan', []);
$have  = array_column($vlans, 'vlanif');
foreach ($vlans as $v) {
    if ($v['if'] != $old) { continue; }
    $n = $v;
    $n['if']     = $new;
    $n['vlanif'] = "{$new}.{$v['tag']}";
    if (in_array($n['vlanif'], $have)) { echo "skip {$n['vlanif']}: exists\n"; continue; }
    $n['descr']  = str_replace($old, $new, $v['descr']);
    $vlans[] = $n;
    interface_vlan_configure($n);
    echo "created {$n['vlanif']}\n";
}
config_set_path('vlans/vlan', $vlans);
write_config("Pre-stage VLANs on {$new}");
exec;
```

Verify: Interfaces > VLANs shows the new set on `<NEW_PARENT>`, unassigned. Later, either run Script 7 (Part A will skip them) or swap each interface in the Interfaces > Assignments dropdown by hand.

## Script 9: Supporting Shell Commands
---

These run in the root shell (console option 8), not the PHP shell.

### Temporary WAN Access with easyrule
---

Adds a WAN pass rule so an admin workstation upstream of WAN can reach the GUI during provisioning.

```sh
easyrule pass wan tcp <SRC> <WAN_IP> <GUI_PORT>
```

Syntax is `easyrule pass <interface> <protocol> <source> <destination> [port]`. `'(self)'` can be used as the destination for This Firewall. Delete the rule (Firewall > Rules > WAN) once provisioning is done; WAN should have no pass rules in production.

### Read-Only Review Chain
---

Dumps the current state to one file for review. Root's shell is `tcsh`, so wrap it in `sh -c` to get POSIX loops and redirection.

```sh
sh -c '
{
echo "== ifconfig"; ifconfig
echo "== interfaces";  grep -A12 "<interfaces>" /cf/conf/config.xml
echo "== vlans";       grep -A8 "<vlan>" /cf/conf/config.xml
echo "== aliases";     grep -A6 "<alias>" /cf/conf/config.xml
echo "== pf tables";   for t in $(pfctl -sT); do echo "-- $t"; pfctl -t "$t" -T show; done
echo "== pf rules";    pfctl -sr
echo "== kea";         grep -E "\"subnet\"|\"pools\"|\"pool\"|data" /usr/local/etc/kea/kea-dhcp4.conf
echo "== limiters";    dnctl pipe show
echo "== unbound";     cat /var/unbound/unbound.conf
echo "== routes";      netstat -rn
} > /tmp/review.txt 2>&1
'
```

Read it with `less /tmp/review.txt`, or download it via Diagnostics > Command Prompt > Download.

Notes:
- `grep -A3` on `<vlan>` stops before the `<descr>` line; use `-A8` or larger.
- The chain changes nothing, so it is safe on a live box. `/tmp` is cleared on reboot.
- The file contains addresses and names; sanitise it before sharing.

## What Not to Script
---

| Area | Reason |
|------|--------|
| Limiters (`dnshaper`) | The config structure is undocumented and inter-linked with rules; build limiters in Firewall > Traffic Shaper > Limiters |
| Firewall rules | Order, trackers and interface tabs are easy to get wrong; build in the GUI or use easyrule for one-offs |
| Packages | Install from System > Package Manager so dependencies are handled |

## Troubleshooting
---

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| `Call to undefined function config_set_path()` | Release older than CE 2.7 / Plus 23.01 | Upgrade, or use the `$config` array |
| Syntax errors on paste in the console | Pasted into `tcsh` instead of the PHP shell, or smart quotes | Open option 12 and paste plain ASCII |
| Nothing happens after paste | `exec;` not entered | Type `exec;` on its own line |
| Alias saved but rules not matching | Ruleset not reloaded | `filter_configure();` or Status > Filter Reload |
| Duplicate aliases | Script 3 or 4 run twice | Delete duplicates in Firewall > Aliases |
| VLAN interface shows no link after trunk move | Switch uplink still on old port, or tags missing on new switch port | Move the cable; check tagged VLANs on the switch port |
| Bad change | Script error | Diagnostics > Backup & Restore > Config History, restore the previous entry |

## References
---

- Netgate - PHP Shell (pfSsh.php): https://docs.netgate.com/pfsense/en/latest/development/php-shell.html
- Netgate - Console Menu: https://docs.netgate.com/pfsense/en/latest/config/console-menu.html
- Netgate - Aliases: https://docs.netgate.com/pfsense/en/latest/firewall/aliases.html
- Netgate - VLAN Configuration: https://docs.netgate.com/pfsense/en/latest/vlan/configuration.html
- Netgate - Assigning Interfaces: https://docs.netgate.com/pfsense/en/latest/interfaces/assign.html
- Netgate - Easy Rule: https://docs.netgate.com/pfsense/en/latest/firewall/easy-rule.html
- Netgate - Backup and Recovery: https://docs.netgate.com/pfsense/en/latest/backup/index.html
- Netgate - Limiters: https://docs.netgate.com/pfsense/en/latest/trafficshaper/limiters.html
- pfSense source - config.lib.inc (config_get_path, config_set_path, write_config): https://github.com/pfsense/pfsense/blob/master/src/etc/inc/config.lib.inc
- pfSense source - interfaces.inc (interface_configure, interface_vlan_configure): https://github.com/pfsense/pfsense/blob/master/src/etc/inc/interfaces.inc
- pfSense source - easyrule (usage and syntax): https://github.com/pfsense/pfsense/blob/master/src/usr/local/bin/easyrule
