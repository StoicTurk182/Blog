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

Reusable PHP shell (`pfSsh.php`) scripts for bulk configuration of pfSense. Every script below except Script 7 was run successfully on pfSense Plus 26.03.1 on a Netgate 4200. Script 7 was rewritten on 31 December 2026 to fix how it handles DHCP. The new version has so far been tested with stubbed pfSense functions only, so run its preview first. The DHCP restart line in Script 5 was added on the same date and has not been run on hardware yet.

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
5. If you have typed anything else at the prompt first, such as `clear`, enter `reset` on its own line before pasting. The PHP shell adds stray text to the code it will run, which breaks the script.

### Config API Functions Used
---

| Function | Purpose |
|----------|---------|
| `config_get_path('a/b/c', $default)` | Read a value or array from the config tree |
| `config_set_path('a/b/c', $value)` | Write a value or array into the config tree |
| `write_config('description')` | Save config.xml and add a Config History entry |
| `interface_configure('optN')` | Apply interface settings to the running system |
| `interface_vlan_configure($vlan)` | Create the VLAN pseudo-interface in the OS |
| `services_dhcpd_configure()` | Rebuild the DHCP configuration and restart the DHCP server (ISC or Kea) |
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
services_dhcpd_configure();
filter_configure();
exec;
```

Verify:
- Interfaces > (network) shows the new address.
- Services > DHCP Server > (network) shows the new range, and a client on that network gets a new lease from it. Static mappings and DNS servers handed out by DHCP must be checked by hand.
- `pfctl -t RFC1918_STAFF -T show` no longer lists the old subnet.

Notes:
- `services_dhcpd_configure()` restarts the DHCP server so that it uses the new address and range. `interface_configure($if)` on its own does not do this. DHCP stops briefly on every network while it restarts.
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

Purpose: move a VLAN trunk from one parent NIC to another (for example copper to SFP+) without deleting and recreating interfaces or rules. It moves the untagged parent interface, if one is assigned, and every assigned VLAN interface from `<OLD_PARENT>.<tag>` to `<NEW_PARENT>.<tag>`.

### What Changed in This Version
---

The script first published here had three gaps:

- It did not restart DHCP. DHCP servers bind to real interface names such as `igc1.20`, so DHCP could stay on the old port after the move.
- It did not take the old interfaces down first, so the old VLANs could keep their addresses until a reboot.
- It moved VLAN interfaces only, and left an untagged interface (often LAN or management) on the old port.

The order also matters. Kea refuses its whole configuration if one listed interface is missing, and logs an error like this:

```text
DHCP4_INIT_FAIL ... Failed to select interface: interface '<NEW_PARENT>.30' doesn't exist in the system
```

In the pfSense CE source, `interface_configure($name, true)` also reloads the DNS Resolver, which restarts DHCP. A script that calls it while VLANs are still being created can therefore leave DHCP off on every network. This version creates every VLAN first, calls `interface_configure()` with `false`, and starts DHCP once at the end.

### Settings
---

| Setting | Purpose |
|---------|---------|
| `$target` | New trunk NIC, `<NEW_PARENT>`. It must not be assigned or in use |
| `$apply` | `false` = preview only, `true` = make the change |
| `$source` | Current trunk NIC, `<OLD_PARENT>`. Leave blank to auto-detect if all assigned VLANs are on one port |
| `$ha_force` | CARP pairs only. `true` allows apply while this node is CARP MASTER |
| `$need_link` | `true` = refuse to apply unless the new port has link. Set to `false` if you have only one cable |

### The Script
---

```php
// =====================================================================
// Script 7: move a VLAN trunk to a new parent NIC (or LAGG)
// Moves the assigned untagged parent interface (if any) and every assigned
// VLAN interface on it. Rules, DHCP, gateways and aliases follow because
// they are bound to the logical names (lan, optN), not the NIC.
//
// Paste the whole block at the "pfSense shell:" prompt.
//   1. $apply = false: preview the plan. Nothing is changed.
//   2. Cable the new port, set $apply = true, paste again: make the change.
//
// Every VLAN is created on the target BEFORE any interface is pointed at
// it, and DHCP is started once, last, then checked.
//
// CARP pairs: run on each node separately, BACKUP node first. Apply is
// refused while this node is CARP MASTER, unless $ha_force = true.
//
// Needs pfSense CE 2.7+ or Plus 23.01+. Run from the console or an
// out-of-band path: every interface on the trunk drops during the move.
//
// If you edit it: no line may start with "!" or "=", and no line's first
// word may be a pfSsh keyword (exit, exec, reset, record, run, stop, help,
// playback, multiline, quit) apart from the final line. Plain ASCII only.
// =====================================================================
$target = '<NEW_PARENT>';       // new trunk NIC or LAGG, e.g. igc1, ix1, em2, vtnet1, lagg0
$apply  = false;    // false = preview only, true = make the change
$source = '<OLD_PARENT>';       // blank = auto-detect. Set by hand if VLANs are assigned on two ports
$ha_force = false;  // HA only: true = allow apply while this node is CARP MASTER
$need_link = true;  // true = refuse to apply unless the target port has link

do {
    // 0. Release check: every pfSense function used below must exist
    $need = ['config_get_path', 'config_set_path', 'config_del_path', 'config_path_enabled',
             'write_config', 'does_interface_exist', 'interface_bring_down', 'interface_configure',
             'interface_vlan_configure', 'services_dhcpd_configure', 'filter_configure'];
    $missing = array_filter($need, function ($f) { return function_exists($f) == false; });
    if (count($missing) > 0) {
        echo "ABORT: missing pfSense functions: " . implode(', ', $missing) . "\n";
        echo "       Needs pfSense CE 2.7+ or Plus 23.01+.\n";
        break;
    }
    $cfg = function ($path) { $v = config_get_path($path, []); return is_array($v) ? $v : []; };
    $ifaces = $cfg('interfaces');
    $vlans  = $cfg('vlans/vlan');
    $laggs  = $cfg('laggs/lagg');
    $qinqs  = $cfg('qinqs/qinqentry');
    $ppps   = $cfg('ppps/ppp');
    $gwifs  = array_column($cfg('gateways/gateway_item'), 'interface');
    $vips   = $cfg('virtualip/vip');
    $vlanifs = array_column($vlans, 'vlanif');
    $real = [];
    foreach ($ifaces as $name => $ifc) { $real[$name] = $ifc['if'] ?? ''; }

    // 1. Map every NIC that something already uses, and list the unused ones
    $inuse = [];
    foreach ($real as $name => $r) {
        if ($r != '') { $inuse[explode('.', $r)[0]][] = "assigned as {$name} ({$r})"; }
    }
    foreach ($laggs as $l) {
        foreach (explode(',', $l['members'] ?? '') as $m) {
            if ($m != '') { $inuse[$m][] = "member of " . ($l['laggif'] ?? 'a LAGG'); }
        }
    }
    foreach ($ppps as $p) {
        foreach (explode(',', $p['ports'] ?? '') as $m) {
            if ($m != '') { $inuse[explode('.', $m)[0]][] = "PPP port of " . ($p['if'] ?? 'a PPP link'); }
        }
    }
    foreach ($qinqs as $q) {
        if (($q['if'] ?? '') != '') { $inuse[$q['if']][] = "QinQ parent of " . ($q['vlanif'] ?? '?'); }
    }
    $virtual = '/^(lo|pflog|pfsync|enc|gif|gre|bridge|ovpn[cs]?|tun|tap|wg|ipsec|ppp|pppoe|pptp|l2tp|ng|stf|wlan|vti)\d+$/';
    $free = [];
    foreach (preg_split('/\s+/', trim((string) shell_exec('/sbin/ifconfig -l'))) as $n) {
        if ($n == '' || strpos($n, '.') !== false || preg_match($virtual, $n)) { continue; }
        if (isset($inuse[$n]) == false) { $free[] = $n; }
    }
    $hint = "Unused NICs (advisory): " . (count($free) > 0 ? implode(', ', $free) : 'none found') . "\n";

    // Read-only helpers for the link and DHCP checks
    $ifc_out = function ($i) { return (string) shell_exec('/sbin/ifconfig ' . escapeshellarg($i) . ' 2>/dev/null'); };
    $haslink = function ($i) use ($ifc_out) {
        $o = $ifc_out($i);
        if ($o == '') { return false; }
        return strpos($o, 'status:') === false || preg_match('/status: (active|associated)/', $o) == 1;
    };
    $dhcpproblems = function () use ($cfg) {
        $want = [];        // real interface => static IPv4 address, for every interface with DHCP on
        $now = $cfg('interfaces');
        foreach ($cfg('dhcpd') as $name => $d) {
            if (is_array($d) == false || isset($d['enable']) == false || isset($now[$name]['enable']) == false) { continue; }
            $ip = $now[$name]['ipaddr'] ?? '';
            if (filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_IPV4)) { $want[$now[$name]['if']] = $ip; }
        }
        if (count($want) == 0) { return null; }
        $bad = [];
        $kea = function_exists('dhcp_get_backend') && dhcp_get_backend() == 'kea';
        $proc = $kea ? 'kea-dhcp4' : 'dhcpd';
        $ps = (string) shell_exec('/bin/ps -axww -o pid= -o command= 2>/dev/null');
        $procs = preg_grep('#^\s*\d+\s+\S*/' . $proc . '(\s|$)#', explode("\n", $ps));
        if (count($procs) != 1) { $bad[] = count($procs) . " {$proc} processes running, expected 1"; }
        if ($kea) {
            $j = json_decode((string) @file_get_contents('/usr/local/etc/kea/kea-dhcp4.conf'), true);
            $have = $j['Dhcp4']['interfaces-config']['interfaces'] ?? [];
            $sock = (string) shell_exec('/usr/bin/sockstat -4 -l -P udp -p 67 2>/dev/null');
            foreach ($want as $i => $ip) {
                if (in_array($i, $have, true) == false) { $bad[] = "{$i} is missing from the Kea config"; }
                if (preg_match('/kea-dhcp4.*\s' . preg_quote($ip, '/') . ':67\s/', $sock) != 1) { $bad[] = "Kea is not listening on {$i} ({$ip})"; }
            }
            foreach (array_diff($have, array_keys($want)) as $i) { $bad[] = "Kea config still lists {$i}"; }
        } else {
            $args = preg_split('/\s+/', implode(' ', $procs));
            foreach ($want as $i => $ip) {
                if (in_array($i, $args, true) == false) { $bad[] = "dhcpd was not started on {$i}"; }
            }
        }
        return $bad;
    };
    $dhcpwait = function ($secs) use ($dhcpproblems) {
        $good = 0;         // must stay clean for 5 checks in a row, one second apart
        for ($t = 0; ; $t++) {
            $b = $dhcpproblems();
            if ($b === null) { return null; }
            $good = count($b) == 0 ? $good + 1 : 0;
            if ($good >= 5) { return []; }
            if ($t >= $secs && $good == 0) { return $b; }
            sleep(1);
        }
    };
    $keafails = function () { return (int) trim((string) shell_exec('/usr/bin/grep -c DHCP4_INIT_FAIL /var/log/dhcpd.log 2>/dev/null')); };

    // 2. Work out the current trunk NIC from the assigned VLAN interfaces
    if ($source == '') {
        $parents = [];
        foreach ($vlans as $v) {
            if (in_array($v['vlanif'] ?? '', $real, true)) { $parents[$v['if']] = true; }
        }
        if (count($parents) != 1) {
            $list = count($parents) > 0 ? ' (' . implode(', ', array_keys($parents)) . ')' : '';
            echo "ABORT: assigned VLANs found on " . count($parents) . " parent NIC(s){$list}. Set \$source by hand.\n";
            break;
        }
        $source = array_keys($parents)[0];
    }
    echo "Current trunk NIC : {$source}\n";
    echo "Target trunk NIC  : " . ($target == '' ? '(not set)' : $target) . "\n";

    // 3. Safety checks on the target
    if ($target == '') { echo "ABORT: set \$target to the new trunk NIC.\n" . $hint; break; }
    if (strpos($target, '.') !== false) { echo "ABORT: target must be a NIC or LAGG, not a VLAN.\n"; break; }
    if ($target == $source) { echo "ABORT: {$target} is already the trunk NIC.\n"; break; }
    if (does_interface_exist($target) == false) { echo "ABORT: {$target} does not exist on this box.\n" . $hint; break; }
    if (isset($inuse[$target])) {
        echo "ABORT: {$target} is in use: " . implode('; ', array_unique($inuse[$target])) . "\n" . $hint;
        break;
    }

    // 4. Config on the trunk NIC that this script does not move
    $stop = '';
    foreach ($ppps as $p) {
        foreach (explode(',', $p['ports'] ?? '') as $m) {
            if ($m == $source || strpos($m, "{$source}.") === 0) { $stop .= "  PPP link " . ($p['if'] ?? '?') . " uses port {$m}\n"; }
        }
    }
    foreach ($qinqs as $q) {
        if (($q['if'] ?? '') == $source) { $stop .= "  QinQ " . ($q['vlanif'] ?? '?') . " is on {$source}\n"; }
    }
    if ($stop != '') { echo "ABORT: {$source} carries config this script does not move:\n{$stop}Move or remove it by hand first.\n"; break; }

    // 5. Build the plan
    $move = [];        // logical name => new real interface
    foreach ($real as $name => $r) {
        if ($r == $source) { $move[$name] = $target; }
        elseif (strpos($r, "{$source}.") === 0) { $move[$name] = $target . substr($r, strlen($source)); }
    }
    if (count($move) == 0) { echo "ABORT: nothing is assigned on {$source}.\n"; break; }
    $create = [];
    foreach ($vlans as $v) {
        if (($v['if'] ?? '') != $source) { continue; }
        $nv = "{$target}.{$v['tag']}";
        if (in_array($nv, $vlanifs, true)) { continue; }      // already exists on the target: reuse it
        $n = $v;                                                // keeps tag, pcp and any other fields
        $n['if']     = $target;
        $n['vlanif'] = $nv;
        $n['descr']  = str_replace($source, $target, $v['descr'] ?? '');
        $create[] = $n;
    }
    $newifs = array_merge($vlanifs, array_column($create, 'vlanif'));
    $gap = false;
    foreach ($move as $name => $to) {
        if ($to != $target && in_array($to, $newifs, true) == false) {
            echo "ABORT: {$name} needs {$to} but no matching VLAN exists on {$source}.\n";
            $gap = true;
        }
    }
    if ($gap) { break; }

    // 6. Print the plan, with notes on anything NIC specific
    $routing = false;
    echo "\nInterfaces to repoint:\n";
    foreach ($move as $name => $to) {
        $d = $ifaces[$name]['descr'] ?? '';
        echo sprintf("  %-7s %-14s %-14s => %s\n", $name, $d, $real[$name], $to);
        foreach (['media', 'mediaopt'] as $k) {
            if (($ifaces[$name][$k] ?? '') != '') { echo "          note: {$k}='{$ifaces[$name][$k]}' is NIC specific and will be cleared\n"; }
        }
        $mtu = (int) ($ifaces[$name]['mtu'] ?? 0);
        if ($mtu > 1500) { echo "          note: MTU {$mtu} is kept; check {$target} supports it\n"; }
        if (in_array($name, $gwifs, true)) { $routing = true; echo "          note: has a gateway; routing and gateway monitoring will be reloaded\n"; }
        $nv = count(array_filter($vips, function ($x) use ($name) { return ($x['interface'] ?? '') == $name; }));
        if ($nv > 0) { echo "          note: {$nv} virtual IP(s) (CARP/alias); re-added on the new NIC by interface_configure, check them after apply\n"; }
    }
    echo "\nVLANs to create on {$target}:\n";
    if (count($create) == 0) { echo "  none (all already present)\n"; }
    foreach ($create as $n) { echo "  {$n['vlanif']}  tag {$n['tag']}  '{$n['descr']}'\n"; }
    echo "\nVLANs on {$source} are kept, unassigned, for rollback.\n";

    // 6b. High availability: CARP state, maintenance mode and pfsync
    $carp = array_values(array_filter($vips, function ($x) { return ($x['mode'] ?? '') == 'carp'; }));
    $hasync = $cfg('hasync');
    $syncif = $hasync['pfsyncinterface'] ?? '';
    $syncon = isset($hasync['pfsyncenabled']) && $syncif != '';
    $syncmoves = $syncon && isset($move[$syncif]);
    $maint = false;
    $hablock = '';
    $carpstate = function ($c) {
        $st = function_exists('get_carp_interface_status') ? get_carp_interface_status('_vip' . ($c['uniqid'] ?? '')) : '';
        return $st == '' ? 'unknown' : $st;
    };
    if (count($carp) > 0) {
        $maint = config_path_enabled('', 'virtualip_carp_maintenancemode');
        echo "\nHigh availability (CARP) detected on this node:\n";
        echo "  Maintenance mode : " . ($maint ? 'ON (peer should be MASTER)' : 'off') . "\n";
        $masters = [];
        foreach ($carp as $c) {
            $ci = $c['interface'] ?? '?';
            $st = $carpstate($c);
            if ($st == 'MASTER') { $masters[] = "{$ci} vhid " . ($c['vhid'] ?? '?'); }
            echo sprintf("  VIP %-18s on %-7s vhid %-3s %-8s%s\n", $c['subnet'] ?? '?', $ci, $c['vhid'] ?? '?', $st,
                         isset($move[$ci]) ? ' (moves)' : '');
        }
        if ($syncon) {
            echo "  pfsync interface : {$syncif} " . ($syncmoves ? "(moves; pfsync will be re-pointed after apply)" : "(not on this trunk, unchanged)") . "\n";
        } else {
            echo "  pfsync           : not enabled on this node\n";
        }
        echo "  Config sync does not copy interfaces or VLANs: migrate the peer separately.\n";
        if (function_exists('get_carp_interface_status') == false) {
            $hablock = "cannot read CARP state (get_carp_interface_status missing)";
        } elseif (count($masters) > 0) {
            $hablock = "this node is CARP MASTER for " . implode(', ', $masters);
        }
        if ($hablock != '') {
            echo "  WARNING: {$hablock}.\n";
            echo "           Migrate the BACKUP node first. Then on this node enter Persistent CARP\n";
            echo "           Maintenance Mode (Status > CARP), wait for BACKUP, and paste again.\n";
            echo "           To apply anyway (traffic will drop until failover), set \$ha_force = true.\n";
        }
    }

    // 6c. Link on the target (an unassigned port can read as down until apply brings it up)
    $linknow = $haslink($target);
    echo "\nLink on {$target}: " . ($linknow ? "active\n" : "NOT active\n");
    if ($linknow == false) {
        echo "  Cable it to a switch port with the same VLANs, then check: ifconfig {$target} up; ifconfig {$target}\n";
        echo $need_link ? "  Apply will be refused if there is still no link.\n" : "  \$need_link = false: apply will continue without link.\n";
    }

    if ($apply == false) {
        echo "\nPREVIEW ONLY. Nothing changed. Set \$apply = true to make the change.\n";
        if ($hablock != '' && $ha_force == false) { echo "Apply will be refused while the HA WARNING above stands.\n"; }
        break;
    }
    if ($hablock != '' && $ha_force == false) { echo "\nABORT: {$hablock}. Nothing changed. See the HA WARNING above.\n"; break; }
    if ($hablock != '') { echo "\nHA override: \$ha_force = true, continuing although {$hablock}.\n"; }

    // Link gate: nothing in the config has changed yet
    if ($need_link) {
        if (function_exists('interfaces_bring_up')) { interfaces_bring_up($target); }
        for ($t = 0; $t < 15 && $haslink($target) == false; $t++) { sleep(1); }
        if ($haslink($target) == false) { echo "\nABORT: no link on {$target} after 15 s. Config not changed.\n"; break; }
        echo "\nLink on {$target} is active\n";
    }

    // 7. Apply: backup first
    $bk = '/root/config-pre-trunk-' . date('Ymd-His') . '.xml';
    if (copy('/cf/conf/config.xml', $bk) == false) { echo "ABORT: could not write backup {$bk}\n"; break; }
    echo "\nBackup written: {$bk}\n";

    $failsbefore = $keafails();

    // Create the VLAN devices first, while nothing is assigned to them. The old trunk is
    // still up and DHCP is still running on it, so a failure here costs nothing.
    foreach ($create as $n) { interface_vlan_configure($n); echo "created {$n['vlanif']}\n"; }
    foreach ($vlans as $v) {
        if (in_array($v['vlanif'] ?? '', $move, true) && does_interface_exist($v['vlanif'], true) == false) {
            interface_vlan_configure($v);
            echo "re-created {$v['vlanif']}\n";
        }
    }
    $absent = array_filter($move, function ($to) { return does_interface_exist($to, true) == false; });
    if (count($absent) > 0) { echo "ABORT: could not create " . implode(', ', $absent) . ". Config not changed, trunk still on {$source}.\n"; break; }
    if ($need_link) {
        for ($t = 0; $t < 15 && $haslink($target) == false; $t++) { sleep(1); }
        if ($haslink($target) == false) { echo "ABORT: {$target} lost link while VLANs were created. Config not changed, trunk still on {$source}.\n"; break; }
    }

    // Bring the moving interfaces down while the config still names the old NIC (VLANs first, parent last)
    $order = array_keys($move);
    usort($order, function ($a, $b) use ($move, $target) { return ($move[$a] == $target) - ($move[$b] == $target); });
    foreach ($order as $name) { interface_bring_down($name); echo "down {$name}\n"; }

    // Rewrite the config in one save (also creates a Config History entry)
    foreach ($create as $n) { $vlans[] = $n; }
    config_set_path('vlans/vlan', $vlans);
    foreach ($move as $name => $to) {
        config_set_path("interfaces/{$name}/if", $to);
        config_del_path("interfaces/{$name}/media");
        config_del_path("interfaces/{$name}/mediaopt");
    }
    write_config("Move trunk {$source} to {$target}");

    // Parent first, then the VLAN interfaces. The second argument is false on purpose: true
    // also reloads the DNS Resolver, which restarts DHCP every time. Reloads follow below.
    if (in_array($target, $move, true) == false && function_exists('interfaces_bring_up')) { interfaces_bring_up($target); echo "up {$target} (unassigned parent)\n"; }
    foreach (array_reverse($order) as $name) { interface_configure($name, false); echo "up {$name} on {$move[$name]}\n"; }

    // Wait until every moved interface is ready, so DHCP does not start too early
    $notready = [];
    for ($t = 0; $t <= 20; $t++) {
        $notready = [];
        foreach ($move as $name => $to) {
            if (isset($ifaces[$name]['enable']) == false) { continue; }
            $o = $ifc_out($to);
            $ip = $ifaces[$name]['ipaddr'] ?? '';
            $okip = filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_IPV4) ? strpos($o, "inet {$ip} ") !== false : true;
            $okflag = preg_match('/<([^>]*)>/', $o, $m) == 1 && count(array_intersect(['UP', 'RUNNING'], explode(',', $m[1]))) == 2;
            if ($okip == false || $okflag == false || ($need_link && $haslink($to) == false)) { $notready[] = $to; }
        }
        if (count($notready) == 0) { break; }
        if ($t < 20) { sleep(1); }
    }
    echo count($notready) == 0 ? "Moved interfaces ready after {$t} s\n" : "WARNING: not ready after 20 s: " . implode(', ', $notready) . "\n";

    // Reloads that interface_configure(name, true) would have done, once each, without touching DHCP
    if (function_exists('system_routing_configure')) {
        foreach ($order as $name) { system_routing_configure($name); }
        echo "Routing reloaded\n";
    }
    if ($routing && function_exists('setup_gateways_monitor')) { setup_gateways_monitor(); echo "Gateway monitoring restarted\n"; }
    if (function_exists('send_event')) {
        send_event('service reload ipsecdns');
        foreach ($order as $name) { send_event("service reload dyndns {$name}"); }
    }
    if (config_path_enabled('unbound') && function_exists('services_unbound_configure')) { services_unbound_configure(false); echo "DNS Resolver restarted\n"; }
    if (config_path_enabled('dnsmasq') && function_exists('services_dnsmasq_configure')) { services_dnsmasq_configure(false); echo "DNS Forwarder restarted\n"; }
    filter_configure();
    echo "Firewall reloaded\n";

    // HA: pfsync syncdev is a real interface name set only at boot, on HA save, or when
    // a moved interface with a CARP VIP is configured (and that can run before the new
    // VLAN device exists). Re-point it explicitly once everything is up.
    if ($syncmoves && function_exists('interfaces_sync_setup')) {
        echo "Re-pointing pfsync (waits up to 30 s for pfsync to settle)...\n";
        interfaces_sync_setup();
        echo "pfsync syncdev now " . get_real_interface($syncif) . "\n";
    }
    if (count($carp) > 0) {
        echo "\nCARP state after the move (INIT for a few seconds, or until the cable moves, is normal):\n";
        foreach ($carp as $c) {
            $ci = $c['interface'] ?? '?';
            if (isset($move[$ci])) { echo sprintf("  %-7s vhid %-3s %s\n", $ci, $c['vhid'] ?? '?', $carpstate($c)); }
        }
    }

    // DHCP last and once, now that every interface it will name exists and is up
    services_dhcpd_configure();
    echo "\nDHCP started (ISC or Kea, whichever is active)\n";

    // Check that DHCP followed. Evidence is saved before anything is restarted again.
    $bad = $dhcpwait(10);
    if ($bad === null) {
        echo "\nDHCP CHECK: skipped, no interface has the DHCP server on with a static address\n";
    } elseif (count($bad) == 0) {
        echo "\nDHCP CHECK: PASS on the first start\n";
    } else {
        echo "\nDHCP CHECK: FAILED on the first start:\n  " . implode("\n  ", $bad) . "\n";
        $ev = '/root/trunk-dhcp-' . date('Ymd-His') . '.txt';
        $txt = "Trunk {$source} to {$target}\n" . implode("\n", $bad) . "\n\n";
        foreach (['/sbin/ifconfig', '/bin/ps -axww', '/usr/bin/sockstat -4 -l -P udp', '/usr/bin/tail -n 60 /var/log/dhcpd.log'] as $c) {
            $txt .= "### {$c}\n" . shell_exec($c . ' 2>&1') . "\n";
        }
        $saved = file_put_contents($ev, $txt) !== false;
        echo $saved ? "  Evidence saved: {$ev}\n" : "  WARNING: could not save evidence to {$ev}\n";
        echo "  Restarting DHCP once...\n";
        services_dhcpd_configure();
        $bad = $dhcpwait(10);
        echo count($bad) == 0 ? "DHCP CHECK: PASS after a second restart (the first start failed)\n"
                              : "DHCP CHECK: STILL FAILING:\n  " . implode("\n  ", $bad) . "\n";
    }
    $newfails = max(0, $keafails() - $failsbefore);
    echo "Kea start failures logged during this move: {$newfails} (expected 0)\n";
    echo "This checks the server only. Prove it with ipconfig /release and /renew on a client in each VLAN.\n";
    if ($need_link == false) { echo "Applied without a link requirement: restart DHCP and retest once the cable is in.\n"; }

    echo "\nDONE. Move the trunk cable to {$target} now if not already done.\n";
    echo "Rollback: paste again with \$target = '{$source}' and \$source = '{$target}', or restore {$bk}\n";
    if (count($carp) > 0) {
        echo "HA next: check Status > CARP and Status > Filter Reload; then paste on the peer with its own \$target.\n";
        if ($maint) { echo "HA next: leave Persistent CARP Maintenance Mode on this node once both nodes check out.\n"; }
    }
} while (false);
exec;
```

### Running It
---

1. Connect to the console or an out-of-band port. Everything on the trunk drops during the move.
2. Cable the new port to a switch port with the same untagged network and tagged VLANs. Keep the new port unassigned and out of any bridge.
3. Paste with `$apply = false`. Check that the trunk interfaces are listed, and that WAN and anything else on another port are not.
4. Set `$apply = true`, paste again and wait for `DONE`. Note the backup file name it prints.

Any `ABORT` in the preview means nothing was changed.

Verify:
- The output shows `DHCP CHECK: PASS on the first start` and `Kea start failures logged during this move: 0`.
- Interfaces > Assignments shows each interface on `<NEW_PARENT>`.
- Interfaces > VLANs lists both sets; the old set is now unassigned.
- A client on each VLAN gets a new lease. On Windows run `ipconfig /release` then `ipconfig /renew`, because an existing lease proves nothing.

Notes:
- Rules, DHCP settings, aliases and descriptions stay attached to `lan` and `optN`, so nothing else needs editing.
- If DHCP did not follow, the script saves the evidence to `/root/trunk-dhcp-<date>-<time>.txt`, restarts DHCP once and says so.
- To restart Kea by hand, use Status > Services, or run `pfSsh.php playback svc restart kea-dhcp4` in the root shell.
- If you applied with `$need_link = false`, move the cable, restart DHCP, then test the clients.
- After the move is proven, delete the old unassigned VLANs in Interfaces > VLANs, or keep them for rollback.

### Rollback
---

Run the same script with the values swapped, preview first:

```php
$target = '<OLD_PARENT>';
$source = '<NEW_PARENT>';
```

The VLANs still exist on the original parent, so none are created and the interfaces are pointed back. The original port must have link, unless `$need_link = false`. The script also writes a copy of the configuration to `/root/config-pre-trunk-<date>-<time>.xml` before every apply.

## Script 8: Pre-Stage VLANs Only
---

Purpose: create the VLANs on the new parent ahead of time (for example before the SFP modules arrive) without moving any traffic. Script 7 also creates any VLANs that are missing, so this step is optional.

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

Verify: Interfaces > VLANs shows the new set on `<NEW_PARENT>`, unassigned. Later, either run Script 7 (it reuses VLANs that already exist) or swap each interface in the Interfaces > Assignments dropdown by hand. After a swap by hand, restart the DHCP server in Status > Services and check that clients get new leases.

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
| Script fails or prints nothing after typing `clear` or other text | Stray text was added to the PHP shell buffer | Enter `reset`, then paste again |
| No DHCP on any network after a trunk move | Kea failed to start. Look for `DHCP4_INIT_FAIL` in `/var/log/dhcpd.log` | Restart `kea-dhcp4` in Status > Services |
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
- pfSense source - services.inc (services_dhcpd_configure, services_unbound_configure): https://github.com/pfsense/pfsense/blob/master/src/etc/inc/services.inc
- pfSense source - pfSsh.php (command buffer and `reset`): https://github.com/pfsense/pfsense/blob/master/src/usr/local/sbin/pfSsh.php
- pfSense source - svc playback script: https://github.com/pfsense/pfsense/blob/master/src/etc/phpshellsessions/svc
- pfSense source - easyrule (usage and syntax): https://github.com/pfsense/pfsense/blob/master/src/usr/local/bin/easyrule
