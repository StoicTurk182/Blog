---
title: "Hardened Webmin VPS Build"
date: 2026-12-14
draft: false
author: "Andrew Jones"
description: "A Debian 13 VPS administered through Webmin over Tailscale only, wrapped in a default-deny UFW policy with MFA on SSH and Webmin, fail2ban, CrowdSec and WireGuard and IPsec VPN access."
category: "SysOps"
thumbnail: "/images/posts/Webmin_VPS_Project.png"
tags: ["Webmin", "Debian", "Tailscale", "UFW", "CrowdSec", "WireGuard", "Hardening"]

---
# Webmin Hardened VPS Build Guide

Build guide for a single Debian 13 (trixie) VPS administered through Webmin 2.x, where Webmin is reachable only over Tailscale and the host is wrapped in a default-deny (inbound and outbound) UFW policy, MFA on SSH and Webmin, fail2ban, CrowdSec, and private VPN access via Tailscale, WireGuard and strongSwan IPsec. It also covers the supporting services: nginx with certbot, a Postfix relay to Microsoft 365, Docker with Uptime Kuma, Netdata, Glances, vnStat, ntfy, ClamAV and a VPN-only Samba share. All addresses, names and ports in this guide are placeholders; see [Placeholder Reference](#placeholder-reference).

**Table of Contents**

1. [Architecture Overview](#architecture-overview)
	1. [Component Summary](#component-summary)
	2. [Placeholder Reference](#placeholder-reference)
	3. [Access Model](#access-model)
2. [Base OS Preparation](#base-os-preparation)
	1. [Update and Create the Admin Account](#update-and-create-the-admin-account)
	2. [Unattended Upgrades](#unattended-upgrades)
	3. [Time Synchronisation](#time-synchronisation)
3. [SSH Hardening with PAM MFA](#ssh-hardening-with-pam-mfa)
	1. [Install the TOTP PAM Module](#install-the-totp-pam-module)
	2. [Enrol the Admin Account](#enrol-the-admin-account)
	3. [Configure PAM for sshd](#configure-pam-for-sshd)
	4. [Configure sshd](#configure-sshd)
4. [Tailscale](#tailscale)
5. [UFW Default-Deny Firewall](#ufw-default-deny-firewall)
	1. [Set Default Policies](#set-default-policies)
	2. [Outbound Allow Rules](#outbound-allow-rules)
	3. [Inbound Allow Rules](#inbound-allow-rules)
	4. [Enable and Review](#enable-and-review)
	5. [Rule Summary Table](#rule-summary-table)
6. [Webmin](#webmin)
	1. [Install Webmin from the Official Repository](#install-webmin-from-the-official-repository)
	2. [Bind Webmin to the Tailscale Address](#bind-webmin-to-the-tailscale-address)
	3. [SSL Enforcement and HSTS](#ssl-enforcement-and-hsts)
	4. [Two-Factor Authentication for Webmin](#two-factor-authentication-for-webmin)
	5. [Failed Login Blocking](#failed-login-blocking)
	6. [Reference miniserv Configuration](#reference-miniserv-configuration)
7. [fail2ban](#fail2ban)
8. [CrowdSec and Firewall Bouncer](#crowdsec-and-firewall-bouncer)
	1. [Install the CrowdSec Engine](#install-the-crowdsec-engine)
	2. [Install the Firewall Bouncer](#install-the-firewall-bouncer)
	3. [Add Collections and Verify](#add-collections-and-verify)
9. [WireGuard](#wireguard)
	1. [Server Keys and Interface](#server-keys-and-interface)
	2. [Client Peer Configuration](#client-peer-configuration)
10. [strongSwan IPsec IKEv2](#strongswan-ipsec-ikev2)
11. [nginx Reverse Proxy and certbot](#nginx-reverse-proxy-and-certbot)
	1. [Install nginx and certbot](#install-nginx-and-certbot)
	2. [Default Server and Site Configuration](#default-server-and-site-configuration)
	3. [Issue Certificates](#issue-certificates)
12. [Postfix Relay to Microsoft 365](#postfix-relay-to-microsoft-365)
	1. [Choose a Relay Method](#choose-a-relay-method)
	2. [Option A SMTP AUTH Client Submission](#option-a-smtp-auth-client-submission)
	3. [Option B Connector-Based SMTP Relay](#option-b-connector-based-smtp-relay)
	4. [Test Mail Flow](#test-mail-flow)
13. [Docker and Uptime Kuma](#docker-and-uptime-kuma)
	1. [Install Docker Engine](#install-docker-engine)
	2. [Docker and UFW Interaction](#docker-and-ufw-interaction)
	3. [Deploy Uptime Kuma](#deploy-uptime-kuma)
14. [Monitoring and Notifications](#monitoring-and-notifications)
	1. [Netdata](#netdata)
	2. [Glances and vnStat](#glances-and-vnstat)
	3. [ntfy](#ntfy)
15. [ClamAV](#clamav)
16. [Samba Restricted to VPN](#samba-restricted-to-vpn)
17. [Verification and Audit Script](#verification-and-audit-script)
18. [Troubleshooting](#troubleshooting)
	1. [Locked Out of SSH](#locked-out-of-ssh)
	2. [Webmin Not Listening After Reboot](#webmin-not-listening-after-reboot)
	3. [Webmin 2FA Will Not Save](#webmin-2fa-will-not-save)
	4. [fail2ban Not Counting Failures](#fail2ban-not-counting-failures)
	5. [Tailscale Only Uses DERP Relays](#tailscale-only-uses-derp-relays)
	6. [Docker Port Reachable Despite UFW](#docker-port-reachable-despite-ufw)
	7. [Samba Only Listening on Loopback](#samba-only-listening-on-loopback)
	8. [Postfix Authentication Failures](#postfix-authentication-failures)
	9. [Outbound Connections Failing](#outbound-connections-failing)
19. [References](#references)


## Architecture Overview
---

### Component Summary
---

| Layer | Component | Purpose | Exposure |
|-------|-----------|---------|----------|
| OS | Debian 13 (trixie), cloud kernel | Base system | n/a |
| Patching | unattended-upgrades | Automatic security updates | n/a |
| Admin UI | Webmin 2.x (authentic-theme) | Web-based administration | Tailscale only |
| Remote shell | OpenSSH on `<SSH_PORT>` | Shell access | Public, key + TOTP enforced |
| Overlay VPN | Tailscale | Primary admin path | Outbound only |
| VPN | WireGuard | Client access to private services | UDP 51820 public |
| VPN | strongSwan (swanctl, IKEv2) | Native OS VPN clients | UDP 500/4500 public |
| Firewall | UFW | Default deny in, out and routed | n/a |
| Intrusion response | fail2ban (sshd jail) | Local log-based bans | n/a |
| Intrusion response | CrowdSec + firewall bouncer | Behaviour detection and shared blocklists | n/a |
| Web | nginx + certbot | Public sites over HTTPS | TCP 80/443 public |
| Mail | Postfix (loopback only) | Outbound alerts relayed via Microsoft 365 | Loopback |
| Containers | Docker + Uptime Kuma | Service monitoring | Tailscale and WireGuard |
| Monitoring | Netdata, Glances, vnStat | Metrics and traffic accounting | Tailscale / loopback |
| Notifications | ntfy | Push notifications | Tailscale only |
| AV | ClamAV daemon + freshclam | On-demand scanning | n/a |
| File share | Samba | Backup share | WireGuard only |

### Placeholder Reference
---

Replace every value below with your own before running any command.

| Placeholder | Example value used in this guide | Meaning |
|-------------|----------------------------------|---------|
| `203.0.113.10` | Documentation range (RFC 5737) | VPS public IPv4 |
| `100.64.0.10` | Tailscale CGNAT range | VPS Tailscale IPv4 |
| `100.64.0.0/10` | Tailscale CGNAT range | Whole tailnet range |
| `10.8.0.0/24` | WireGuard subnet | Server is `10.8.0.1`, first client `10.8.0.2` |
| `10.9.0.0/24` | IPsec virtual IP pool | Addresses handed to IKEv2 clients |
| `172.30.0.0/16` | Docker user-defined network | Fixed subnet for the monitoring container network |
| `198.51.100.66` | Documentation range (RFC 5737) | Example abusive host to block |
| `example.com` | Reserved domain (RFC 2606) | Your domain |
| `www.example.com` | | Public website behind nginx |
| `smtp-out.example.com` | | Hostname used for the Postfix TLS certificate |
| `vpn.example.com` | | IKEv2 server identity |
| `vps01` | | Server hostname |
| `admin-user` | | Linux and Webmin admin account |
| `<SSH_PORT>` | Any unused high TCP port | Non-standard SSH port |
| `<NTFY_PORT>` | Any unused TCP port | ntfy listener on the Tailscale address |
| `<APP_PORT>` | Any unused TCP port | Backend application behind nginx |
| `alerts@example.com` | | Microsoft 365 mailbox used to send alerts |

### Access Model
---

```
Internet
  |-- TCP 80/443 ---------> nginx (public sites, certbot HTTP-01)
  |-- TCP <SSH_PORT> -----> sshd (public key + TOTP via PAM)
  |-- UDP 51820 ----------> WireGuard (wg0, 10.8.0.0/24)
  |-- UDP 500/4500 -------> strongSwan IKEv2 (pool 10.9.0.0/24)
  |
Tailscale (tailscale0, 100.64.0.10)
  |-- TCP 10000 ----------> Webmin (bound to Tailscale IP only)
  |-- TCP 3001 -----------> Uptime Kuma (Docker, published on Tailscale IP)
  |-- TCP 19999 ----------> Netdata
  |-- TCP <NTFY_PORT> ----> ntfy
  |
WireGuard (wg0)
  |-- TCP 139/445 --------> Samba
  |-- TCP 3001 -----------> Uptime Kuma
  |-- TCP <SSH_PORT> -----> sshd
```

Design principle: every administrative interface is bound to a private address (Tailscale or loopback) at the application level, and UFW is a second, independent layer. An application bound to a private IP is not reachable from the internet even if a UFW rule is wrong.

## Base OS Preparation
---

### Update and Create the Admin Account
---

```bash
apt update && apt full-upgrade -y
hostnamectl set-hostname vps01

adduser admin-user
usermod -aG sudo admin-user
```

Copy your SSH public key to the new account from your workstation before changing SSH settings:

```bash
ssh-copy-id -p 22 admin-user@203.0.113.10
```

### Unattended Upgrades
---

```bash
apt install -y unattended-upgrades apt-listchanges
dpkg-reconfigure -plow unattended-upgrades
```

Confirm the timer and a dry run:

```bash
systemctl status unattended-upgrades
unattended-upgrade --dry-run --debug
```

Configuration lives in `/etc/apt/apt.conf.d/50unattended-upgrades` and `/etc/apt/apt.conf.d/20auto-upgrades`. By default only the Debian security origin is enabled.

Note: Third-party repositories added later in this guide (Webmin, CrowdSec, Docker, Tailscale, ntfy) are not covered by the default origins. Either add their origins to `Unattended-Upgrade::Origins-Pattern` or patch them manually; Webmin's own package updates are also visible in the Webmin "Software Package Updates" module.

### Time Synchronisation
---

Debian cloud images use `systemd-timesyncd`. Accurate time is mandatory because both SSH TOTP and Webmin TOTP codes are time-based.

```bash
timedatectl status
timedatectl set-ntp true
```

UFW must allow outbound UDP 123 (covered in [Outbound Allow Rules](#outbound-allow-rules)).

## SSH Hardening with PAM MFA
---

The target state is: public key authentication followed by a TOTP code, on a non-standard port. Keep an existing root or sudo session open throughout this section.

### Install the TOTP PAM Module
---

```bash
apt install -y libpam-google-authenticator
```

### Enrol the Admin Account
---

Run as `admin-user` (not root):

```bash
google-authenticator -t -d -f -r 3 -R 30 -w 3
```

| Flag | Effect |
|------|--------|
| `-t` | Time-based (TOTP) tokens |
| `-d` | Disallow token reuse |
| `-f` | Write `~/.google_authenticator` without prompting |
| `-r 3 -R 30` | Rate limit to 3 logins per 30 seconds |
| `-w 3` | Accept a window of 3 codes to tolerate small clock skew |

Scan the QR code into an authenticator app and store the emergency scratch codes offline.

### Configure PAM for sshd
---

Edit `/etc/pam.d/sshd`. Add at the end:

```
auth required pam_google_authenticator.so
```

To enforce key + TOTP only (no password prompt), comment out the common-auth include near the top:

```
# @include common-auth
```

### Configure sshd
---

Use a drop-in so package updates do not overwrite your settings. Create `/etc/ssh/sshd_config.d/10-hardening.conf`:

```
Port <SSH_PORT>
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication yes
UsePAM yes
AuthenticationMethods publickey,keyboard-interactive
AllowUsers admin-user
MaxAuthTries 3
LoginGraceTime 30
X11Forwarding no
```

Validate and apply:

```bash
sshd -t
systemctl restart ssh
```

Before closing your existing session, open UFW for the new port (see [Inbound Allow Rules](#inbound-allow-rules)) and test from a second terminal:

```bash
ssh -p <SSH_PORT> admin-user@203.0.113.10
```

You should be prompted for the verification code after the key is accepted.

## Tailscale
---

Install with the official script and join the tailnet:

```bash
curl -fsSL https://tailscale.com/install.sh | sh
tailscale up
```

Open the printed URL to authenticate the node. Then record the node's address:

```bash
tailscale ip -4
tailscale status
```

Recommended in the Tailscale admin console for a server:

- Disable key expiry for this node so administrative access does not lapse.
- Use tailnet ACLs or grants to restrict which users and devices can reach `100.64.0.10` on ports 10000, 3001, 19999 and `<NTFY_PORT>`.

## UFW Default-Deny Firewall
---

Debian 13 does not install UFW by default:

```bash
apt install -y ufw
```

Do not enable UFW until the SSH rule is in place.

### Set Default Policies
---

```bash
ufw default deny incoming
ufw default deny outgoing
ufw default deny routed
ufw logging low
```

### Outbound Allow Rules
---

With outbound denied, every service that initiates connections needs an explicit rule.

```bash
# DNS, HTTP, HTTPS (apt, certbot, Docker pulls, freshclam, CrowdSec hub, Tailscale control/DERP)
ufw allow out 53/udp
ufw allow out 53/tcp
ufw allow out 80/tcp
ufw allow out 443/tcp

# NTP
ufw allow out 123/udp

# Tailscale direct (peer-to-peer) connections and STUN
ufw allow out 41641/udp comment 'Tailscale direct'
ufw allow out 3478/udp comment 'Tailscale STUN'

# Traffic inside the VPN tunnels
ufw allow out on tailscale0
ufw allow out on wg0

# Mail relay to Microsoft 365 (keep only the one matching your relay method)
ufw allow out 587/tcp comment 'M365 SMTP AUTH'
ufw allow out 25/tcp comment 'M365 connector relay'
```

Replies to inbound connections (for example SSH sessions, WireGuard handshakes) are permitted by UFW's connection tracking and do not need outbound rules.

### Inbound Allow Rules
---

```bash
# SSH - public, MFA enforced by PAM (add this FIRST)
ufw allow in <SSH_PORT>/tcp comment 'SSH public (key + TOTP)'

# Web
ufw allow in 80/tcp
ufw allow in 443/tcp

# VPN endpoints
ufw allow in 51820/udp comment 'WireGuard'
ufw allow in 500/udp comment 'IPsec IKE'
ufw allow in 4500/udp comment 'IPsec NAT-T'

# Admin services, Tailscale interface only
ufw allow in on tailscale0 to any port 10000 proto tcp comment 'Webmin via Tailscale'
ufw allow in on tailscale0 to any port 19999 proto tcp comment 'Netdata via Tailscale'
ufw allow in on tailscale0 to any port <NTFY_PORT> proto tcp comment 'ntfy via Tailscale'

# Uptime Kuma from both VPNs
ufw allow in from 100.64.0.0/10 to any port 3001 proto tcp comment 'Uptime Kuma Tailscale'
ufw allow in from 10.8.0.0/24 to any port 3001 proto tcp comment 'Uptime Kuma WireGuard'

# Samba from WireGuard only
ufw allow in on wg0 from 10.8.0.0/24 to any port 139,445 proto tcp comment 'Samba via WireGuard'

# SSH from IPsec clients and the Docker monitoring network
ufw allow in from 10.9.0.0/24 to any port <SSH_PORT> proto tcp comment 'SSH from IPsec pool'
ufw allow in from 172.30.0.0/16 to any port <SSH_PORT> proto tcp comment 'Uptime Kuma TCP check'

# Block a specific abusive host (insert at top so it wins)
ufw insert 1 deny from 198.51.100.66
```

IPsec note: strongSwan uses policy-based routing, so decrypted traffic from IKEv2 clients arrives on the public interface with a source in `10.9.0.0/24`. Rules for IPsec clients must therefore match on source subnet, not on an interface.

Optional tightening: if all admins have Tailscale or WireGuard, replace the public SSH rule with `ufw allow in on tailscale0 to any port <SSH_PORT> proto tcp` and `ufw allow in on wg0 to any port <SSH_PORT> proto tcp`. Per-IP SSH rules are redundant while the public rule exists.

### Enable and Review
---

```bash
ufw enable
ufw status numbered
ufw status verbose
```

### Rule Summary Table
---

| Direction | Port / Proto | Source / Interface | Purpose |
|-----------|--------------|--------------------|---------|
| In | `<SSH_PORT>`/tcp | Anywhere | SSH (key + TOTP) |
| In | 80, 443/tcp | Anywhere | nginx, certbot |
| In | 51820/udp | Anywhere | WireGuard |
| In | 500, 4500/udp | Anywhere | IKEv2 / NAT-T |
| In | 10000/tcp | tailscale0 | Webmin |
| In | 19999/tcp | tailscale0 | Netdata |
| In | `<NTFY_PORT>`/tcp | tailscale0 | ntfy |
| In | 3001/tcp | 100.64.0.0/10, 10.8.0.0/24 | Uptime Kuma |
| In | 139, 445/tcp | wg0 (10.8.0.0/24) | Samba |
| In | `<SSH_PORT>`/tcp | 10.9.0.0/24, 172.30.0.0/16 | SSH from IPsec and Docker |
| Out | 53 tcp/udp, 80, 443/tcp, 123/udp | Anywhere | DNS, web, NTP |
| Out | 41641, 3478/udp | Anywhere | Tailscale direct and STUN |
| Out | any | tailscale0, wg0 | Tunnel traffic |
| Out | 587 or 25/tcp | Anywhere | Microsoft 365 relay |

## Webmin
---

### Install Webmin from the Official Repository
---

The Webmin project provides a repository setup script for Debian and Ubuntu:

```bash
curl -o webmin-setup-repo.sh https://raw.githubusercontent.com/webmin/webmin/master/webmin-setup-repo.sh
sh webmin-setup-repo.sh
apt-get install webmin --install-recommends
```

Confirm:

```bash
dpkg -l webmin
systemctl status webmin
ls /etc/apt/sources.list.d/ | grep -i webmin
```

At this point Webmin listens on port 10000 on all addresses. Do not open 10000 publicly; complete the next step over SSH or Tailscale.

### Bind Webmin to the Tailscale Address
---

GUI path (reach Webmin temporarily with an SSH tunnel: `ssh -p <SSH_PORT> -L 10000:127.0.0.1:10000 admin-user@203.0.113.10`, then browse to `https://localhost:10000`):

```
Webmin > Webmin Configuration > Port and Address
  Listen on IP address: 100.64.0.10
  Listen on port: 10000
```

Save. The browser is redirected; reconnect at `https://100.64.0.10:10000` from a Tailscale-connected device.

Equivalent CLI change in `/etc/webmin/miniserv.conf`:

```
port=10000
bind=100.64.0.10
```

```bash
systemctl restart webmin
ss -tlnp | grep 10000
```

The `ss` output should show only `100.64.0.10:10000`.

### SSL Enforcement and HSTS
---

```
Webmin > Webmin Configuration > SSL Encryption
```

Ensure SSL is enabled, enable redirection of non-SSL requests and HSTS, and replace the self-signed certificate if you want a trusted one (for a Tailscale-only service, `tailscale cert` can issue a certificate for the node's MagicDNS name if HTTPS is enabled for the tailnet).

Resulting `miniserv.conf` keys observed on a working Webmin 2.680 system:

```
ssl=1
no_ssl2=1
no_ssl3=1
ssl_honorcipherorder=1
no_sslcompression=1
ssl_enforce=1
ssl_hsts=1
```

### Two-Factor Authentication for Webmin
---

Webmin's TOTP provider requires the Perl `Authen::OATH` module:

```bash
apt install -y libauthen-oath-perl
```

Enable the provider:

```
Webmin > Webmin Configuration > Two-Factor Authentication
  Authentication provider: Google Authenticator
```

Enrol each user:

```
Webmin > Webmin Users > admin-user > Two-Factor Authentication
```

Scan the QR code, then log out and test. The resulting key is `twofactor_provider=totp` in `miniserv.conf`.

Rename or create the Webmin login so that it is not a guessable name such as `admin` or `root`:

```
Webmin > Webmin Users > Create a new Webmin user  (or Clone the existing one)
```

### Failed Login Blocking
---

```
Webmin > Webmin Configuration > Authentication
  Enable password timeouts: Yes
  Block hosts with more than 5 failed logins for 60 seconds
```

`miniserv.conf` keys: `blockhost_failures=5` and `blockhost_time=60`. Increase `blockhost_time` (for example to 600) for a stricter policy.

Optional: restrict by source address as a third layer:

```
Webmin > Webmin Configuration > IP Access Control
  Only allow from listed addresses: 100.64.0.0/10 127.0.0.1
```

### Reference miniserv Configuration
---

Non-secret keys from a working build (Webmin 2.680, authentic-theme):

```
port=10000
bind=100.64.0.10
ssl=1
ssl_enforce=1
ssl_hsts=1
no_ssl2=1
no_ssl3=1
ssl_honorcipherorder=1
no_sslcompression=1
session=1
blockhost_failures=5
blockhost_time=60
twofactor_provider=totp
denyfile=\.pl$
```

From `/etc/webmin/config`:

```
theme=authentic-theme
referers_none=1
```

## fail2ban
---

Debian 12 and later do not install rsyslog by default, so `/var/log/auth.log` may not exist and the sshd jail must read the systemd journal.

```bash
apt install -y fail2ban
```

Create `/etc/fail2ban/jail.local`:

```ini
[DEFAULT]
backend   = systemd
banaction = ufw
bantime   = 1h
findtime  = 10m
maxretry  = 5
ignoreip  = 127.0.0.1/8 ::1 100.64.0.0/10 10.8.0.0/24 10.9.0.0/24

[sshd]
enabled = true
port    = <SSH_PORT>
```

```bash
systemctl enable --now fail2ban
fail2ban-client status
fail2ban-client status sshd
```

`ignoreip` prevents admins on Tailscale or the VPNs from banning themselves while testing.

## CrowdSec and Firewall Bouncer
---

fail2ban and CrowdSec can run side by side. fail2ban reacts to local log patterns; CrowdSec adds behaviour scenarios and the community blocklist.

### Install the CrowdSec Engine
---

```bash
apt install -y debian-archive-keyring curl gnupg apt-transport-https
mkdir -p /etc/apt/keyrings
curl -fsSL https://packagecloud.io/crowdsec/crowdsec/gpgkey | gpg --dearmor > /etc/apt/keyrings/crowdsec_crowdsec-archive-keyring.gpg

cat > /etc/apt/sources.list.d/crowdsec_crowdsec.list <<'EOF'
deb [signed-by=/etc/apt/keyrings/crowdsec_crowdsec-archive-keyring.gpg] https://packagecloud.io/crowdsec/crowdsec/any any main
EOF

apt update
apt install -y crowdsec
```

The CrowdSec local API listens on `127.0.0.1:8080` by default. Do not bind any other service to `127.0.0.1:8080`.

### Install the Firewall Bouncer
---

```bash
apt install -y crowdsec-firewall-bouncer-nftables
```

The CrowdSec documentation example uses `crowdsec-firewall-bouncer-iptables`; both packages are published in the same repository. Debian 13 uses the nftables framework, so the nftables variant is the logical fit. When CrowdSec is installed on the same host, the bouncer registers itself with the local API automatically. Local overrides go in `/etc/crowdsec/bouncers/crowdsec-firewall-bouncer.yaml.local`.

```bash
systemctl status crowdsec-firewall-bouncer
cscli bouncers list
```

### Add Collections and Verify
---

```bash
cscli collections list
cscli collections install crowdsecurity/nginx
systemctl reload crowdsec

cscli metrics
cscli decisions list
cscli alerts list
```

Manually ban or unban an address:

```bash
cscli decisions add --ip 198.51.100.66 --duration 24h --reason "manual"
cscli decisions delete --ip 198.51.100.66
```

Whitelist your own admin ranges so a scenario never blocks Tailscale or VPN clients. Create `/etc/crowdsec/parsers/s02-enrich/admin-whitelist.yaml`:

```yaml
name: local/admin-whitelist
description: "Never ban admin networks"
whitelist:
  reason: "admin networks"
  cidr:
    - "100.64.0.0/10"
    - "10.8.0.0/24"
    - "10.9.0.0/24"
```

```bash
systemctl reload crowdsec
```

## WireGuard
---

### Server Keys and Interface
---

```bash
apt install -y wireguard
umask 077
wg genkey | tee /etc/wireguard/server.key | wg pubkey > /etc/wireguard/server.pub
```

Create `/etc/wireguard/wg0.conf`:

```ini
[Interface]
Address    = 10.8.0.1/24
ListenPort = 51820
PrivateKey = <SERVER_PRIVATE_KEY>

[Peer]
# laptop-01
PublicKey  = <CLIENT_PUBLIC_KEY>
AllowedIPs = 10.8.0.2/32
```

```bash
systemctl enable --now wg-quick@wg0
wg show
```

This design only lets clients reach services on the VPS itself. IP forwarding and NAT are not required and the UFW routed policy stays at deny. If clients must route beyond the VPS, enable `net.ipv4.ip_forward=1` and add `ufw route` rules explicitly.

### Client Peer Configuration
---

```ini
[Interface]
Address    = 10.8.0.2/32
PrivateKey = <CLIENT_PRIVATE_KEY>

[Peer]
PublicKey           = <SERVER_PUBLIC_KEY>
Endpoint            = 203.0.113.10:51820
AllowedIPs          = 10.8.0.1/32
PersistentKeepalive = 25
```

`AllowedIPs = 10.8.0.1/32` is a split tunnel: only traffic for the VPS goes through WireGuard.

## strongSwan IPsec IKEv2
---

From strongSwan 6.0 in Debian, the `strongswan` metapackage uses `swanctl` (VICI) rather than the legacy `ipsec.conf` starter, and configuration lives in `/etc/swanctl/conf.d/`.

```bash
apt install -y strongswan
systemctl status strongswan
```

Minimal road-warrior example, `/etc/swanctl/conf.d/rw.conf` (pre-shared key shown for brevity; certificate or EAP authentication is preferable for production):

```
connections {
  rw {
    version = 2
    proposals = aes256gcm16-prfsha384-ecp384
    local_addrs = %any
    pools = rw_pool
    encap = yes
    local {
      auth = psk
      id = vpn.example.com
    }
    remote {
      auth = psk
    }
    children {
      host {
        local_ts = dynamic
        esp_proposals = aes256gcm16-ecp384
      }
    }
  }
}

pools {
  rw_pool {
    addrs = 10.9.0.0/24
  }
}

secrets {
  ike-rw {
    secret = "<LONG_RANDOM_PSK>"
  }
}
```

| Setting | Reason |
|---------|--------|
| `encap = yes` | Forces UDP encapsulation on 4500, so no raw ESP (IP protocol 50) rule is needed in UFW |
| `local_ts = dynamic` | Clients can reach only the VPS's own address, matching the no-forwarding design |
| `pools` | Clients receive an address from `10.9.0.0/24`, which UFW rules match on |

Load and inspect:

```bash
swanctl --load-all
swanctl --list-conns
swanctl --list-sas
```

Generate a strong PSK with `openssl rand -base64 48`.

## nginx Reverse Proxy and certbot
---

### Install nginx and certbot
---

```bash
apt install -y nginx certbot python3-certbot-nginx
```

Debian 13 ships certbot 4.x. The package installs a systemd timer for renewal.

### Default Server and Site Configuration
---

Drop requests that do not match a configured hostname. Replace `/etc/nginx/sites-available/default` with:

```nginx
server {
    listen 80 default_server;
    listen [::]:80 default_server;
    server_name _;
    return 444;
}
```

Site file `/etc/nginx/sites-available/www.example.com`:

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name www.example.com;

    location / {
        proxy_pass http://127.0.0.1:<APP_PORT>;
        proxy_set_header Host              $host;
        proxy_set_header X-Real-IP         $remote_addr;
        proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Hostname-only block for the Postfix certificate, `/etc/nginx/sites-available/smtp-out.example.com`:

```nginx
server {
    listen 80;
    server_name smtp-out.example.com;
    location / { return 404; }
}
```

```bash
ln -s /etc/nginx/sites-available/www.example.com /etc/nginx/sites-enabled/
ln -s /etc/nginx/sites-available/smtp-out.example.com /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx
```

Disable the Apache package if it was pulled in as a dependency so it does not compete for ports 80/443:

```bash
systemctl disable --now apache2 2>/dev/null
```

### Issue Certificates
---

```bash
certbot --nginx -d www.example.com
certbot certonly --nginx -d smtp-out.example.com
```

Verify renewal:

```bash
systemctl list-timers | grep certbot
certbot renew --dry-run
```

Reload Postfix after renewals with a deploy hook, `/etc/letsencrypt/renewal-hooks/deploy/reload-postfix.sh`:

```bash
#!/bin/sh
systemctl reload postfix
```

```bash
chmod +x /etc/letsencrypt/renewal-hooks/deploy/reload-postfix.sh
```

## Postfix Relay to Microsoft 365
---

Postfix listens on loopback only and forwards all mail (Webmin alerts, unattended-upgrades reports, fail2ban notices) to Exchange Online.

```bash
apt install -y postfix libsasl2-modules mailutils
```

Choose "Satellite system" or "Internet with smarthost" in the debconf prompt, then edit `/etc/postfix/main.cf` as below.

### Choose a Relay Method
---

| Method | Port | Authentication | Delivers externally | Notes |
|--------|------|----------------|---------------------|-------|
| SMTP AUTH client submission | 587 | Mailbox credentials | Yes | Needs a licensed mailbox; sender must match the mailbox or have Send As |
| SMTP relay via connector | 25 | Inbound connector (certificate or static IP) | Yes | No mailbox required; needs SPF |
| Direct send | 25 | None | Internal recipients only | Microsoft recommends only for advanced cases |

Important timeline: Microsoft has announced that Basic authentication for SMTP AUTH client submission is disabled by default at the end of December 2026 (tenant admins can re-enable it), with a final removal date to be announced in the second half of 2027. Postfix's standard SASL setup uses Basic authentication, so Option A should be treated as temporary. Option B is the more durable choice.

### Option A SMTP AUTH Client Submission
---

`/etc/postfix/main.cf` (relevant lines):

```
myhostname = vps01.example.com
inet_interfaces = loopback-only
mydestination = localhost
relayhost = [smtp.office365.com]:587

smtp_sasl_auth_enable = yes
smtp_sasl_password_maps = hash:/etc/postfix/sasl_passwd
smtp_sasl_security_options = noanonymous
smtp_tls_security_level = encrypt
smtp_tls_CAfile = /etc/ssl/certs/ca-certificates.crt

# Rewrite all local senders to the authenticated mailbox
smtp_generic_maps = regexp:/etc/postfix/generic
```

`/etc/postfix/sasl_passwd`:

```
[smtp.office365.com]:587 alerts@example.com:<MAILBOX_PASSWORD>
```

`/etc/postfix/generic`:

```
/.+/ alerts@example.com
```

```bash
chmod 600 /etc/postfix/sasl_passwd
postmap /etc/postfix/sasl_passwd
systemctl restart postfix
```

SMTP AUTH must be enabled for the mailbox in Exchange Online (Microsoft 365 admin center > Users > Mail > Manage email apps > Authenticated SMTP).

### Option B Connector-Based SMTP Relay
---

1. In the Exchange admin center create an inbound connector from "Your organization's email server" to Office 365, authenticated either by certificate subject (`smtp-out.example.com`, which must be an accepted domain or subdomain of one) or by the VPS static public IP `203.0.113.10`.
2. Add the VPS to SPF, for example `v=spf1 ip4:203.0.113.10 include:spf.protection.outlook.com -all`.
3. Configure Postfix:

```
myhostname = smtp-out.example.com
inet_interfaces = loopback-only
mydestination = localhost
relayhost = [example-com.mail.protection.outlook.com]:25

smtp_tls_security_level = encrypt
smtp_tls_CAfile = /etc/ssl/certs/ca-certificates.crt
smtp_tls_cert_file = /etc/letsencrypt/live/smtp-out.example.com/fullchain.pem
smtp_tls_key_file  = /etc/letsencrypt/live/smtp-out.example.com/privkey.pem
smtp_generic_maps = regexp:/etc/postfix/generic
```

The MX endpoint value comes from your domain's MX record in Microsoft 365. Many VPS providers block outbound TCP 25 by default; confirm with your provider before choosing this method.

### Test Mail Flow
---

```bash
echo "Relay test from vps01" | mail -s "Postfix relay test" someone@example.com
journalctl -u postfix@- -n 50 --no-pager
postqueue -p
```

Set the Webmin notification address under `Webmin > Webmin Configuration > Sending Email` to use the local Postfix (`localhost`, port 25).

## Docker and Uptime Kuma
---

### Install Docker Engine
---

Docker's documentation lists Debian 13 (trixie) as supported.

```bash
apt install -y ca-certificates curl
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc

tee /etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: https://download.docker.com/linux/debian
Suites: $(. /etc/os-release && echo "$VERSION_CODENAME")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF

apt update
apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

### Docker and UFW Interaction
---

Docker's documentation states that ufw and Docker are incompatible for published ports: traffic to a published container port is handled in the `nat` table before UFW's INPUT rules are evaluated, so UFW rules do not protect it.

Mitigation used in this build: never publish container ports on `0.0.0.0`. Publish only on the Tailscale address or loopback, so the port is not bound on the public interface at all.

### Deploy Uptime Kuma
---

`/opt/uptime-kuma/compose.yaml`:

```yaml
services:
  uptime-kuma:
    image: louislam/uptime-kuma:2
    container_name: uptime-kuma
    restart: always
    ports:
      - "100.64.0.10:3001:3001"
    volumes:
      - uptime-kuma:/app/data
    networks:
      - monitoring

volumes:
  uptime-kuma:

networks:
  monitoring:
    ipam:
      config:
        - subnet: 172.30.0.0/16
```

```bash
cd /opt/uptime-kuma
docker compose up -d
docker ps
ss -tlnp | grep 3001
```

The fixed `172.30.0.0/16` subnet makes the UFW rule that lets Uptime Kuma run a TCP check against `<SSH_PORT>` on the host predictable.

To reach Uptime Kuma from WireGuard clients as well, add a second mapping `"10.8.0.1:3001:3001"` (the wg0 interface must be up before Docker starts; see [Webmin Not Listening After Reboot](#webmin-not-listening-after-reboot) for the same ordering issue).

## Monitoring and Notifications
---

### Netdata
---

```bash
wget -O /tmp/netdata-kickstart.sh https://get.netdata.cloud/kickstart.sh && sh /tmp/netdata-kickstart.sh
```

Restrict the web server to loopback and Tailscale. Edit with `/etc/netdata/edit-config netdata.conf`:

```ini
[web]
    bind to = 127.0.0.1 100.64.0.10
```

```bash
systemctl restart netdata
ss -tlnp | grep 19999
```

### Glances and vnStat
---

```bash
apt install -y glances vnstat
systemctl enable --now vnstat
```

```bash
glances            # interactive
vnstat -i eth0     # traffic totals
vnstat -i eth0 -d  # daily
```

If Glances runs as a service, keep it bound to `127.0.0.1` and reach it over an SSH tunnel.

### ntfy
---

```bash
mkdir -p /etc/apt/keyrings
curl -L -o /etc/apt/keyrings/ntfy.gpg https://archive.ntfy.sh/apt/keyring.gpg
echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/ntfy.gpg] https://archive.ntfy.sh/apt stable main" > /etc/apt/sources.list.d/ntfy.list
apt update
apt install -y ntfy
```

`/etc/ntfy/server.yml`:

```yaml
base-url: "http://100.64.0.10:<NTFY_PORT>"
listen-http: "100.64.0.10:<NTFY_PORT>"
cache-file: "/var/cache/ntfy/cache.db"
auth-file: "/var/lib/ntfy/user.db"
auth-default-access: "deny-all"
```

```bash
systemctl enable --now ntfy
ntfy user add --role=admin admin-user
curl -u admin-user:<PASSWORD> -d "ntfy test from vps01" http://100.64.0.10:<NTFY_PORT>/alerts
```

Uptime Kuma has a native ntfy notification type; point it at `http://100.64.0.10:<NTFY_PORT>` with topic `alerts`.

## ClamAV
---

```bash
apt install -y clamav clamav-daemon clamav-freshclam
systemctl status clamav-freshclam clamav-daemon
```

On-demand scan through the daemon:

```bash
clamdscan --fdpass --multiscan /srv/data
```

freshclam downloads signatures over HTTPS (covered by outbound 443). The daemon holds the signature database in memory; size the VPS accordingly.

## Samba Restricted to VPN
---

```bash
apt install -y samba
```

`/etc/samba/smb.conf` global section:

```ini
[global]
   interfaces = lo wg0
   bind interfaces only = yes
   hosts allow = 127.0.0.1 10.8.0.0/24
   hosts deny = 0.0.0.0/0
   server min protocol = SMB3
   smb encrypt = required
   map to guest = never

[backup]
   path = /srv/data
   valid users = admin-user
   read only = no
   browseable = no
```

```bash
smbpasswd -a admin-user
testparm -s
systemctl restart smbd
ss -tlnp | grep -E ':139|:445'
```

`ss` should show `10.8.0.1:139` and `10.8.0.1:445` in addition to loopback. Access from a WireGuard client at `\\10.8.0.1\backup`.

## Verification and Audit Script
---

Run after the build, and periodically, to confirm the state. The final `sed` masks IPv4 addresses so output can be shared safely.

```bash
#!/bin/bash
{
echo "== OS =="; grep -E 'PRETTY_NAME|VERSION_ID' /etc/os-release; uname -r
echo "== Webmin =="; dpkg -l webmin | tail -1
grep -E '^(port|bind|ssl|ssl_enforce|ssl_hsts|blockhost_failures|blockhost_time|twofactor_provider)=' /etc/webmin/miniserv.conf
echo "== Listening =="; ss -tlnp
echo "== UFW =="; ufw status verbose
echo "== fail2ban =="; fail2ban-client status
echo "== CrowdSec =="; cscli bouncers list; cscli decisions list | head -20
echo "== Tailscale =="; tailscale status | head -5
echo "== WireGuard =="; wg show | grep -E 'interface|listening|peer' 
echo "== IPsec =="; swanctl --list-conns 2>/dev/null | head -5
echo "== Certs =="; certbot certificates 2>/dev/null | grep -E 'Certificate Name|Expiry'
echo "== Services =="; systemctl list-units --type=service --state=running --no-pager | grep -E 'webmin|ssh|fail2ban|crowdsec|tailscale|wg-quick|strongswan|nginx|postfix|docker|netdata|ntfy|clamav|smbd'
} 2>&1 | sed -E 's/([0-9]{1,3}\.){3}[0-9]{1,3}/x.x.x.x/g'
```

Expected results:

| Check | Expected |
|-------|----------|
| Webmin bind | Tailscale address only, `ssl_enforce=1`, `twofactor_provider=totp` |
| `ss` on 10000, 19999, `<NTFY_PORT>`, 3001 | Tailscale (or loopback) address only |
| `ss` on 25, 139, 445 | Loopback (and wg0 address for Samba) |
| UFW defaults | deny incoming, deny outgoing, deny routed |
| fail2ban | `sshd` jail present |
| CrowdSec | Firewall bouncer listed and valid |

## Troubleshooting
---

### Locked Out of SSH
---

- Use the provider's serial or VNC console.
- Check `sshd -t` for syntax errors and `journalctl -u ssh -n 50`.
- If TOTP fails, verify the clock with `timedatectl`; a skew of more than about 90 seconds causes failures with `-w 3`.
- Temporarily remove `AuthenticationMethods` from the drop-in and restart `ssh` to recover, then fix PAM.
- Confirm the UFW rule exists for `<SSH_PORT>`: `ufw status | grep <SSH_PORT>`.

### Webmin Not Listening After Reboot
---

Inferred cause: Webmin (or Docker or Samba) starts before `tailscaled` has assigned `100.64.0.10`, so binding to that address fails. Two fixes:

Order the unit after Tailscale:

```bash
systemctl edit webmin
```

```ini
[Unit]
After=tailscaled.service
Wants=tailscaled.service
```

Or allow binding to addresses not yet present:

```bash
echo 'net.ipv4.ip_nonlocal_bind = 1' > /etc/sysctl.d/90-nonlocal-bind.conf
sysctl --system
```

### Webmin 2FA Will Not Save
---

Error "The Perl module Authen::OATH needed for two-factor authentication is not installed": install `libauthen-oath-perl` and retry.

### fail2ban Not Counting Failures
---

```bash
fail2ban-client status sshd
fail2ban-regex systemd-journal sshd
journalctl -u ssh --since "10 min ago"
```

If `Total failed` stays at 0 after a deliberate failed login, confirm `backend = systemd` is set and that the jail's `port` matches `<SSH_PORT>`.

### Tailscale Only Uses DERP Relays
---

`tailscale status` shows `relay "xxx"` instead of `direct`. With outbound default deny, UDP 41641 and 3478 must be allowed out (see [Outbound Allow Rules](#outbound-allow-rules)). Check with:

```bash
tailscale netcheck
tailscale ping 100.64.0.11
```

### Docker Port Reachable Despite UFW
---

Expected behaviour per Docker documentation. Re-publish the container on a private address (`100.64.0.10:3001:3001` or `127.0.0.1:3001:3001`) rather than relying on UFW.

### Samba Only Listening on Loopback
---

With `bind interfaces only = yes`, `smbd` binds to interfaces present when it starts. If it started before `wg0`, only loopback is bound (this is the most likely cause when `ss` shows `127.0.0.1:445` but not `10.8.0.1:445`). Fix the order:

```bash
systemctl edit smbd
```

```ini
[Unit]
After=wg-quick@wg0.service
Wants=wg-quick@wg0.service
```

### Postfix Authentication Failures
---

| Error | Likely cause |
|-------|--------------|
| `535 5.7.139 Authentication unsuccessful, SmtpClientAuthentication is disabled` | SMTP AUTH disabled for the tenant or mailbox |
| `535 5.7.139 ... basic authentication is disabled` | Basic auth for SMTP AUTH turned off (see December 2026 change); use Option B |
| `5.7.60 Client does not have permissions to send as this sender` | `smtp_generic_maps` not rewriting the sender to the mailbox address |
| Connection timeout to port 587 or 25 | UFW outbound rule missing, or provider blocks port 25 |

### Outbound Connections Failing
---

With `deny outgoing`, any new tool that phones home will fail silently. Identify blocked traffic:

```bash
journalctl -k | grep 'UFW BLOCK' | grep 'OUT=' | tail -20
```

Add a scoped `ufw allow out` rule for the destination port, with a comment.

## References
---

- Webmin - Download and repository setup: https://webmin.com/download/
- Webmin - Webmin Configuration module (ports, SSL, 2FA, IP access, authentication): https://webmin.com/docs/modules/webmin-configuration/
- Debian - libauthen-oath-perl (trixie): https://packages.debian.org/trixie/libauthen-oath-perl
- Debian Wiki - UnattendedUpgrades: https://wiki.debian.org/UnattendedUpgrades
- Debian Wiki - WireGuard: https://wiki.debian.org/WireGuard
- Debian - wg-quick(8) manual (trixie): https://manpages.debian.org/trixie/wireguard-tools/wg-quick.8.en.html
- Debian - strongSwan NEWS (swanctl as default from 6.0): https://metadata.ftp-master.debian.org/changelogs/main/s/strongswan/stable_NEWS
- Debian Bug 1037437 - fail2ban sshd jail without rsyslog: https://groups.google.com/g/linux.debian.bugs.dist/c/nOsQs2RW1bA
- Ubuntu Server - Two factor authentication with TOTP/HOTP (libpam-google-authenticator): https://ubuntu.com/server/docs/how-to/security/two-factor-authentication-with-totp-or-hotp/
- Tailscale - Install on Linux: https://tailscale.com/kb/1031/install-linux
- Tailscale - Firewall ports: https://tailscale.com/kb/1082/firewall-ports
- Tailscale - Use UFW to lock down a server: https://tailscale.com/kb/1077/secure-server-ubuntu
- CrowdSec - Install on Linux: https://docs.crowdsec.net/u/getting_started/installation/linux
- Debian - crowdsec-firewall-bouncer README.Debian: https://metadata-backend.ftp-master.debian.org/changelogs/main/c/crowdsec-firewall-bouncer/stable_README.Debian
- fail2ban - Project repository and documentation: https://github.com/fail2ban/fail2ban
- strongSwan - swanctl.conf documentation: https://docs.strongswan.org/docs/latest/swanctl/swanctlConf.html
- Certbot - Instructions (nginx on Linux): https://certbot.eff.org/instructions
- nginx - Reverse proxy documentation: https://docs.nginx.com/nginx/admin-guide/web-server/reverse-proxy/
- Postfix - SASL README: https://www.postfix.org/SASL_README.html
- Postfix - Address rewriting (generic maps): https://www.postfix.org/ADDRESS_REWRITING_README.html
- Microsoft Learn - Send email from a device or application using Microsoft 365: https://learn.microsoft.com/exchange/mail-flow-best-practices/how-to-set-up-a-multifunction-device-or-application-to-send-email-using-microsoft-365-or-office-365
- Microsoft Learn - Fix issues with devices and apps that send email using Microsoft 365: https://learn.microsoft.com/troubleshoot/exchange/email-delivery/fix-issues-with-printers-scanners-and-lob-applications-that-send-email-using-off
- Microsoft Tech Community - Updated SMTP AUTH Basic authentication deprecation timeline: https://techcommunity.microsoft.com/blog/exchange/updated-exchange-online-smtp-auth-basic-authentication-deprecation-timeline/4489835
- Office 365 for IT Pros - SMTP AUTH client submission retirement delayed: https://office365itpros.com/2026/01/29/smtp-auth-basic-retirement/
- Docker - Install Docker Engine on Debian: https://docs.docker.com/engine/install/debian/
- Docker - Packet filtering and firewalls: https://docs.docker.com/engine/network/packet-filtering-firewalls/
- Uptime Kuma - README (Docker install, localhost binding): https://github.com/louislam/uptime-kuma
- Netdata - Install on Linux (kickstart): https://learn.netdata.cloud/docs/netdata-agent/installation/linux
- Netdata - Web server configuration reference: https://learn.netdata.cloud/docs/netdata-agent/configuration/securing-agents/web-server-reference
- ntfy - Installation: https://docs.ntfy.sh/install/
- ntfy - Configuration (access control): https://docs.ntfy.sh/config/
- ClamAV - Documentation: https://docs.clamav.net/
- Samba Wiki - Configure Samba to bind to specific interfaces: https://wiki.samba.org/index.php/Configure_Samba_to_Bind_to_Specific_Interfaces
- RFC 5737 - IPv4 address blocks reserved for documentation: https://www.rfc-editor.org/rfc/rfc5737
- RFC 2606 - Reserved top level DNS names: https://www.rfc-editor.org/rfc/rfc2606
