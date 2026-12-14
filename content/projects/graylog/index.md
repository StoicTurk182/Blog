---
title: "Graylog Log Management"
date: 2026-01-01
draft: false
author: "Andrew Jones"
description: "Centralised log ingestion and search for the homelab estate with Graylog, Graylog Data Node (OpenSearch) and MongoDB in Docker, collecting parsed pfSense firewall logs and Windows Server security events."
category: "SysOps"
status: "Active"
weight: 10
thumbnail: "/images/posts/Graylogs_Project.png"
tags: ["Graylog", "OpenSearch", "MongoDB", "Docker", "pfSense", "Windows Server", "Sidecar", "Logging"]
---


# Graylog Log Management

**Table of Contents**

1. [Overview](#overview)
2. [Architecture](#architecture)
3. [Prerequisites and Placeholders](#prerequisites-and-placeholders)
4. [Deploy the Graylog Stack](#deploy-the-graylog-stack)
	1. [Step 1: Prepare the Host](#step-1-prepare-the-host)
	2. [Step 2: Create the Secrets File](#step-2-create-the-secrets-file)
	3. [Step 3: Create the Compose File](#step-3-create-the-compose-file)
	4. [Step 4: Start and Complete Preflight](#step-4-start-and-complete-preflight)
	5. [Step 5: Create an API Token](#step-5-create-an-api-token)
5. [Host Firewall and Docker](#host-firewall-and-docker)
6. [pfSense Firewall Logs](#pfsense-firewall-logs)
	1. [Step 1: Syslog UDP Input](#step-1-syslog-udp-input)
	2. [Step 2: Enable pfSense Remote Logging](#step-2-enable-pfsense-remote-logging)
	3. [Step 3: Index Set and Stream](#step-3-index-set-and-stream)
	4. [Step 4: Parsing Pipeline](#step-4-parsing-pipeline)
	5. [Step 5: Friendly Interface Names](#step-5-friendly-interface-names)
7. [Windows Event Logs with Sidecar](#windows-event-logs-with-sidecar)
	1. [Step 1: Beats Input](#step-1-beats-input)
	2. [Step 2: Network Access](#step-2-network-access)
	3. [Step 3: Install Sidecar](#step-3-install-sidecar)
	4. [Step 4: Winlogbeat Configuration](#step-4-winlogbeat-configuration)
	5. [Step 5: Assign the Configuration](#step-5-assign-the-configuration)
8. [Dashboard](#dashboard)
9. [Alerts](#alerts)
10. [Retention and Storage Sizing](#retention-and-storage-sizing)
11. [Optional: Internal DNS for the Graylog Host](#optional-internal-dns-for-the-graylog-host)
12. [Troubleshooting](#troubleshooting)
13. [Verification Checklist](#verification-checklist)
14. [References](#references)

Build guide for a single-node Graylog 7.2 deployment in Docker that ingests and parses pfSense firewall logs and Windows Server event logs, with a combined security dashboard, alerts and sized retention.


## Overview
---

| Component | Purpose |
|-----------|---------|
| Graylog 7.2 | Ingest, parse, search, dashboards, alerts |
| Graylog Data Node 7.2 | Managed OpenSearch backend that stores the messages |
| MongoDB 7.0 | Graylog configuration and metadata |
| pfSense | Sends filter (firewall) logs over syslog |
| Graylog Sidecar + Winlogbeat | Ships Windows Application, System and Security logs |

The result is two separate log pipelines, each with its own index set and retention, plus one dashboard covering firewall and Windows security events.

## Architecture
---

```
pfSense  --syslog UDP 1514-->  Graylog input --> stream "pfSense" --> pipeline (parse) --> index set pfsense_*
Windows  --Beats TCP 5044--->  Graylog input --> stream "Windows" ------------------------> index set windows_*
Sidecar  --HTTP 9000 (API)-->  Graylog (collector configuration)
Graylog  --9200/8999-------->  Data Node (inside the Docker network)
Graylog  --27017------------>  MongoDB  (inside the Docker network)
```

## Prerequisites and Placeholders
---

| Requirement | Used in this build |
|-------------|--------------------|
| Linux host with Docker Engine and Compose plugin | Debian 13, 4 vCPU, 11 GiB RAM, 59 GB disk |
| pfSense with shell or GUI access | pfSense 2.9.2 |
| Windows Servers to monitor | Windows Server 2022 (domain controllers and member servers) |

Replace these placeholders throughout:

| Placeholder | Meaning |
|-------------|---------|
| `<GRAYLOG_IP>` | IP of the Docker host running Graylog |
| `<FW_IP>` | pfSense interface address that sends syslog |
| `<SERVER_NET>` | Subnet of the Windows servers, e.g. `192.168.40.0/24` |
| `<DC_IPS>` | Domain controller IPs (only for the optional DNS section) |
| `<TOKEN>` | Graylog API token (never store it in documentation) |

Graylog's own sizing guidance should be checked against expected volume. This build measured roughly 1.25 GB per day of pfSense logs at about 25 messages per second.

## Deploy the Graylog Stack
---

### Step 1: Prepare the Host
---

Data Node runs OpenSearch, which requires a higher memory map limit:

```bash
echo "vm.max_map_count=262144" | sudo tee -a /etc/sysctl.conf
sudo sysctl -p
sudo apt install -y pwgen jq
sudo mkdir -p /opt/graylog && cd /opt/graylog
```

### Step 2: Create the Secrets File
---

```bash
PW_SECRET=$(pwgen -N 1 -s 96)
read -s -p "Graylog admin password: " ADMINPW; echo
ADMIN_SHA=$(echo -n "$ADMINPW" | sha256sum | cut -d' ' -f1)
printf 'GRAYLOG_PASSWORD_SECRET="%s"\nGRAYLOG_ROOT_PASSWORD_SHA2="%s"\n' "$PW_SECRET" "$ADMIN_SHA" | sudo tee .env >/dev/null
sudo chmod 600 .env
```

`GRAYLOG_PASSWORD_SECRET` must be the same for Graylog and Data Node. Changing it later invalidates sessions and encrypted values such as access tokens.

### Step 3: Create the Compose File
---

Based on the official Graylog open-core compose file. Only the ports actually used are published, and they are bound to all interfaces so remote sources can reach them (the official example binds to `127.0.0.1`).

```yaml
# /opt/graylog/docker-compose.yml
services:
  mongodb:
    image: "mongo:7.0"
    restart: "on-failure"
    networks: [graylog]
    volumes:
      - "mongodb_data:/data/db"
      - "mongodb_config:/data/configdb"

  datanode:
    image: "graylog/graylog-datanode:7.2"
    hostname: "datanode"
    environment:
      GRAYLOG_DATANODE_NODE_ID_FILE: "/var/lib/graylog-datanode/node-id"
      GRAYLOG_DATANODE_PASSWORD_SECRET: "${GRAYLOG_PASSWORD_SECRET}"
      GRAYLOG_DATANODE_MONGODB_URI: "mongodb://mongodb:27017/graylog"
    ulimits:
      memlock: {soft: -1, hard: -1}
      nofile: {soft: 65536, hard: 65536}
    networks: [graylog]
    volumes:
      - "graylog-datanode:/var/lib/graylog-datanode"
    restart: "on-failure"

  graylog:
    image: "graylog/graylog:7.2"
    hostname: "server"
    depends_on: [mongodb, datanode]
    entrypoint: "/usr/bin/tini -- /docker-entrypoint.sh"
    environment:
      GRAYLOG_NODE_ID_FILE: "/usr/share/graylog/data/data/node-id"
      GRAYLOG_PASSWORD_SECRET: "${GRAYLOG_PASSWORD_SECRET}"
      GRAYLOG_ROOT_PASSWORD_SHA2: "${GRAYLOG_ROOT_PASSWORD_SHA2}"
      GRAYLOG_HTTP_BIND_ADDRESS: "0.0.0.0:9000"
      GRAYLOG_HTTP_EXTERNAL_URI: "http://<GRAYLOG_IP>:9000/"
      GRAYLOG_MONGODB_URI: "mongodb://mongodb:27017/graylog"
    ports:
      - "9000:9000/tcp"   # Web UI and API (also used by Sidecar)
      - "1514:1514/udp"   # Syslog UDP (pfSense)
      - "5044:5044/tcp"   # Beats (Winlogbeat)
    networks: [graylog]
    volumes:
      - "graylog_data:/usr/share/graylog/data"
    restart: "on-failure"

networks:
  graylog:
    driver: "bridge"

volumes:
  mongodb_data:
  mongodb_config:
  graylog-datanode:
  graylog_data:
```

Syslog uses 1514 rather than 514 because Graylog in the container does not run as root, and ports below 1024 are privileged.

### Step 4: Start and Complete Preflight
---

```bash
cd /opt/graylog
sudo docker compose up -d
sudo docker compose logs graylog | grep -i "initial configuration"
```

1. Browse to `http://<GRAYLOG_IP>:9000`
2. Log in to the preflight page as `admin` with the one-time password printed in the Graylog log
3. Follow the wizard to provision the Data Node certificate authority and finish
4. Log in again as `admin` with the password used to build `GRAYLOG_ROOT_PASSWORD_SHA2`

Confirm the stack is healthy:

```bash
sudo docker ps --format "table {{.Names}}\t{{.Image}}\t{{.Ports}}"
```

### Step 5: Create an API Token
---

Several steps use the REST API to avoid long manual UI entry.

```
System > Users and Teams > admin > Edit Tokens > Create Token
```

Use it in the shell for the current session only:

```bash
read -s -p "Token: " TOKEN; echo
curl -s -u "$TOKEN:token" -H 'Accept: application/json' "http://localhost:9000/api/system?pretty=true"
```

The password field is the literal word `token`. Any write request (POST, PUT) also needs the header `X-Requested-By: cli`.

## Host Firewall and Docker
---

Ports published by Docker bypass UFW, because Docker inserts its own iptables rules ahead of UFW. A UFW rule such as "allow 1514 only from the firewall" is not enforced for a published container port. Restrict sources at the network firewall (pfSense) instead, or follow Docker's guidance on the `DOCKER-USER` chain.

## pfSense Firewall Logs
---

### Step 1: Syslog UDP Input
---

```
System > Inputs > Select input: Syslog UDP > Launch new input
```

| Field | Value |
|-------|-------|
| Global | Ticked |
| Title | `pfSense syslog UDP 1514` |
| Bind address | `0.0.0.0` |
| Port | `1514` |
| Store full message | Ticked |

In Graylog 7 the Input Setup Wizard opens. Route to a new stream named `pfSense` (see Step 3 for the index set), then Launch.

### Step 2: Enable pfSense Remote Logging
---

```
Status > System Logs > Settings > Remote Logging Options
```

| Field | Value |
|-------|-------|
| Enable Remote Logging | Ticked |
| Source Address | The interface facing Graylog |
| IP Protocol | IPv4 |
| Remote log servers | `<GRAYLOG_IP>:1514` |
| Remote Syslog Contents | Firewall Events (or Everything) |
| Log Message Format | syslog (RFC 5424) |

Verify packets arrive on the Graylog host:

```bash
sudo timeout 30 tcpdump -ni any udp port 1514 -c 5
```

### Step 3: Index Set and Stream
---

Create the index set first, from a template. Creating it from inside the input wizard can fail with a retention error (see Troubleshooting).

```
System > Indices > Create index set > Select Template > 7 Days Hot > Apply template
```

| Field | Value |
|-------|-------|
| Title | `pfSense` |
| Index prefix | `pfsense` |
| Shards / Replica | `1` / `0` (single Data Node) |

Then attach the stream to it:

```
Streams > pfSense > Edit stream
```

- Index set: `pfSense`
- Tick "Remove matches from Default Stream"

### Step 4: Parsing Pipeline
---

pfSense filter logs are CSV. Field positions follow the Netgate raw filter log format: 0 to 8 are common, 9 to 19 are IPv4 header fields, and ports follow at 20 and 21 for TCP and UDP only.

| Index | Field | Example |
|-------|-------|---------|
| 3 | Tracker (rule ID) | `1000000103` |
| 4 | Real interface | `hn0` |
| 5 | Reason | `match` |
| 6 | Action | `block` |
| 7 | Direction | `in` |
| 8 | IP version | `4` |
| 16 | Protocol | `udp` |
| 18 / 19 | Source / destination IP | `10.1.10.1` |
| 20 / 21 | Source / destination port | `48554` / `10001` |

Two rules are used. Stage 0 only matches IPv4 lines, so IPv6 lines with a different layout are not mis-parsed. Stage 1 only adds ports for TCP and UDP, so ICMP fields are not stored as ports. Ports are stored as numbers so range queries work.

Create the rules and pipeline via the API:

```bash
cat > /tmp/pf_parse.rule <<'EOF'
rule "pfSense filterlog parse"
when
  to_string($message.application_name) == "filterlog" &&
  regex("^(?:[^,]*,){8}4,", to_string($message.message)).matches == true
then
  let f = split(",", to_string($message.message));
  set_field("pf_rule_id", f[3]);
  set_field("pf_interface", f[4]);
  set_field("pf_reason", f[5]);
  set_field("pf_action", f[6]);
  set_field("pf_direction", f[7]);
  set_field("pf_ip_version", f[8]);
  set_field("pf_proto", f[16]);
  set_field("pf_src_ip", f[18]);
  set_field("pf_dst_ip", f[19]);
end
EOF

cat > /tmp/pf_ports.rule <<'EOF'
rule "pfSense filterlog ports"
when
  to_string($message.pf_proto) == "tcp" || to_string($message.pf_proto) == "udp"
then
  let f = split(",", to_string($message.message));
  set_field("pf_src_port", to_long(f[20]));
  set_field("pf_dst_port", to_long(f[21]));
end
EOF

for R in pf_parse pf_ports; do
  jq -n --rawfile src /tmp/$R.rule '{title:($src|capture("rule \"(?<t>[^\"]+)\"").t), description:"pfSense", source:$src}' > /tmp/$R.json
  curl -s -o /dev/null -w "$R HTTP %{http_code}\n" -u "$TOKEN:token" \
    -H 'Content-Type: application/json' -H 'X-Requested-By: cli' \
    -X POST -d @/tmp/$R.json "http://localhost:9000/api/system/pipelines/rule"
done
```

Create the pipeline in the UI (the API equivalent is a POST to `/api/system/pipelines/pipeline`):

```
System > Pipelines > Add new pipeline: "pfSense filterlog parse"
  Stage 0: rule "pfSense filterlog parse"
  Stage 1: rule "pfSense filterlog ports" (plus the interface rules from Step 5)
Edit connections > connect to stream "pfSense"
```

### Step 5: Friendly Interface Names
---

pfSense logs the real interface (`hn0`, `hn2.103`), not its name. List the mapping from the pfSense console banner or:

```sh
ifconfig -a | grep -E "^[a-z]|inet "
```

Edit the list below to match, then create one small rule per interface:

```bash
while read -r IF NAME; do
cat > /tmp/r.rule <<EOF
rule "pfSense iface $NAME"
when
  to_string(\$message.pf_interface) == "$IF"
then
  set_field("pf_interface_name", "$NAME");
end
EOF
jq -n --rawfile src /tmp/r.rule --arg t "pfSense iface $NAME" '{title:$t, description:"pfSense interface name map", source:$src}' > /tmp/r.json
curl -s -o /dev/null -w "$NAME HTTP %{http_code}\n" -u "$TOKEN:token" \
  -H 'Content-Type: application/json' -H 'X-Requested-By: cli' \
  -X POST -d @/tmp/r.json "http://localhost:9000/api/system/pipelines/rule"
done <<'LIST'
hn0 WAN
hn1 LAN
hn2.102 CLIENTS
hn2.103 SERVERS
enc0 IPsec
ovpns1 OpenVPN
LIST
```

Add each `pfSense iface ...` rule to Stage 1 of the pipeline. Check a new message shows `pf_action`, `pf_src_ip`, `pf_dst_port` and `pf_interface_name`.

## Windows Event Logs with Sidecar
---

### Step 1: Beats Input
---

```
System > Inputs > Select input: Beats > Launch new input
```

| Field | Value |
|-------|-------|
| Global | Ticked |
| Title | `Windows Beats 5044` |
| Bind address / Port | `0.0.0.0` / `5044` |
| TLS | Off (lab). Enable TLS for production |

In the wizard, route to a new stream `Windows`. Create a `Windows` index set first from the 14 Days Hot template (prefix `windows`, 1 shard, 0 replica), select it on the stream and tick "Remove matches from Default Stream".

### Step 2: Network Access
---

Windows hosts must reach Graylog on TCP 5044 (log data) and TCP 9000 (Sidecar fetches its configuration from the API). On pfSense, using aliases:

```
Firewall > Aliases > Ports: GRAYLOG_PORTS = 5044, 9000
Firewall > Aliases > IP:    HOST_GRAYLOG  = <GRAYLOG_IP>
Firewall > Rules > <server interface> > Add (top):
  Pass, TCP, Source <SERVER_NET>, Destination HOST_GRAYLOG, Port GRAYLOG_PORTS
```

Test from a server:

```powershell
Test-NetConnection <GRAYLOG_IP> -Port 5044
Test-NetConnection <GRAYLOG_IP> -Port 9000
```

Both should return `TcpTestSucceeded : True`.

### Step 3: Install Sidecar
---

Create the Sidecar token:

```
System > Sidecars > Overview > Create or reuse a token for the graylog-sidecar user
```

On each server, download the latest `graylog_sidecar_installer_<version>.exe` from the Sidecar releases page and run it as administrator:

| Field | Value |
|-------|-------|
| URL to your Graylog API | `http://<GRAYLOG_IP>:9000/api/` |
| Name of this instance | Blank (uses hostname) |
| Server API token | The Sidecar token |

The .exe registers and starts the `graylog-sidecar` service. The servers appear under `System > Sidecars > Overview`.

### Step 4: Winlogbeat Configuration
---

```
System > Sidecars > Configuration > Create Configuration
```

Select the Collector `winlogbeat on Windows` first (selecting it loads a template), then replace the configuration:

```yaml
output.logstash:
  hosts: ["<GRAYLOG_IP>:5044"]
path:
  data: ${sidecar.spoolDir!"C:\\Program Files\\Graylog\\sidecar\\cache\\winlogbeat"}\data
  logs: ${sidecar.spoolDir!"C:\\Program Files\\Graylog\\sidecar"}\logs
tags:
  - windows
winlogbeat:
  event_logs:
    - name: Application
      ignore_older: 72h
    - name: System
      ignore_older: 72h
    - name: Security
      ignore_older: 72h
```

`ignore_older` stops the first run from sending months of history.

### Step 5: Assign the Configuration
---

```
System > Sidecars > Administration > tick each server's winlogbeat row > Assign Configurations
```

Select the new configuration only. If the built-in `winlogbeat-default` is also assigned and cannot be unticked, it is assigned by tag: edit it under Configuration, clear its Assignment Tags, save, then unassign. Two configurations on one collector would send every event twice.

Windows fields arrive prefixed with `winlogbeat_`:

| Field | Content |
|-------|---------|
| `winlogbeat_winlog_event_id` | Event ID |
| `winlogbeat_winlog_computer_name` | Server name |
| `winlogbeat_winlog_event_data_TargetUserName` | Account acted on (or group name for group events) |
| `winlogbeat_winlog_event_data_SubjectUserName` | Account that performed the action |
| `winlogbeat_winlog_event_data_LogonType` | Logon type |
| `winlogbeat_winlog_event_data_IpAddress` | Source IP of a logon |

Confirm the field names on your build:

```bash
curl -s -u "$TOKEN:token" "http://localhost:9000/api/system/fields" | jq -r '.fields[]' | grep winlogbeat_winlog | sort
```

## Dashboard
---

One dashboard holds both firewall and Windows widgets. Leave the dashboard-level stream filter empty and set the stream on each widget.

```
Dashboards > Create new dashboard > Add > Aggregation (or Message Table)
```

| Widget | Type | Stream | Query | Group by |
|--------|------|--------|-------|----------|
| Blocks by interface | Data Table | pfSense | `pf_action:block` | `pf_interface_name` |
| Top blocked destination ports | Bar Chart | pfSense | `pf_action:block AND _exists_:pf_dst_port` | `pf_dst_port` |
| Top 50 blocked source IPs | Data Table | pfSense | `pf_action:block` | `pf_src_ip` (limit 50) |
| Pass vs block over time | Line Chart | pfSense | `_exists_:pf_action` | `timestamp` (Row), `pf_action` (Column) |
| Active hosts by network | Data Table | pfSense | `_exists_:pf_src_ip AND pf_direction:in` | `pf_interface_name`, `pf_src_ip` |
| Live traffic | Message Table | pfSense | `pf_action:(block OR pass)` | Fields: `pf_action`, `pf_interface_name`, `pf_src_ip`, `pf_dst_ip`, `pf_dst_port`, `pf_proto`, `pf_rule_id` |
| Failed logons by user | Data Table | Windows | `winlogbeat_winlog_event_id:4625` | `..._TargetUserName` |
| Account lockouts | Data Table | Windows | `winlogbeat_winlog_event_id:4740` | `..._TargetUserName`, `..._TargetDomainName` (caller computer) |
| Successful interactive logons | Data Table | Windows | see below | `..._TargetUserName`, `winlogbeat_winlog_computer_name`, `..._LogonType` |
| Group membership changes | Message Table | Windows | `winlogbeat_winlog_event_id:(4728 OR 4729 OR 4732 OR 4733 OR 4756 OR 4757)` | Fields: event ID, SubjectUserName, TargetUserName, computer name |

All aggregations use Metric `Count`, sorted by `count()` descending. Interactive logon query (types 2, 7, 10, 11, excluding Windows' own DWM and font driver accounts):

```
winlogbeat_winlog_event_id:4624 AND winlogbeat_winlog_event_data_LogonType:(2 OR 7 OR 10 OR 11) AND NOT winlogbeat_winlog_event_data_TargetDomainName:("Window Manager" OR "Font Driver Host")
```

Finishing touches:

- Highlighting (left sidebar, pilcrow icon): `pf_action == block` red, `pf_action == pass` green. This colours the value, not the whole row
- Refresh: top right, "Not updating" to every 5 or 10 seconds for a live view
- Save the dashboard after each change

## Alerts
---

```
Alerts > Event Definitions > Create event definition > Condition: Filter & Aggregation
```

| Alert | Query (stream Windows) | Search within / every | Condition |
|-------|------------------------|-----------------------|-----------|
| AD account locked out | `winlogbeat_winlog_event_id:4740` | 1 min / 1 min | Filter has results |
| Privileged group change | `winlogbeat_winlog_event_id:(4728 OR 4732 OR 4756)` | 1 min / 1 min | Filter has results |
| Failed logon burst | `winlogbeat_winlog_event_id:4625` | 5 min / 1 min | Aggregation: group by `..._TargetUserName`, `count() > 10` |

Events appear under `Alerts > Alerts & Events`. Email notifications additionally require SMTP settings in the Graylog configuration (`GRAYLOG_TRANSPORT_EMAIL_*` environment variables).

## Retention and Storage Sizing
---

Graylog deletes whole indices once they pass the index set's retention. It does not delete individual messages. With the templates used:

| Index set | Template | Kept at least | Deleted after |
|-----------|----------|---------------|---------------|
| pfSense | 7 Days Hot | 7 days | about 9 days |
| Windows | 14 Days Hot | 14 days | about 18 days |

Measure real usage after a day and size from that:

```bash
df -h /
curl -s -u "$TOKEN:token" -H 'Accept: application/json' \
  "http://localhost:9000/api/system/indices/index_sets?stats=true" | \
  jq -r '.stats as $st | .index_sets[] | "\(.title)\t\((($st[.id].size // 0) / 1048576) | floor) MB\t\($st[.id].documents // 0) docs"'
```

Peak storage per index set is roughly the daily growth multiplied by the "deleted after" days. Measured in this build:

| Index set | Daily growth | Peak |
|-----------|--------------|------|
| pfSense | about 1.25 GB | about 11 GB |
| Windows (3 servers) | about 0.1 GB | about 2 GB |

If the disk fills, the Data Node stops accepting writes at the OpenSearch flood-stage watermark (95% by default) and Graylog buffers in its journal. Keep the host under 80% used.

## Optional: Internal DNS for the Graylog Host
---

If the host's resolver does not know internal names (for example, Tailscale MagicDNS overwrites `/etc/resolv.conf`), point it at the domain controllers. First allow TCP and UDP 53 from `<GRAYLOG_IP>` to the DCs on any firewall in the path, then:

```bash
dig @<DC1_IP> <dc1-hostname>.<domain> +short
sudo tailscale set --accept-dns=false        # only if Tailscale is installed
sudo tee /etc/resolv.conf <<'EOF'
search <domain>
nameserver <DC1_IP>
nameserver <DC2_IP>
EOF
cd /opt/graylog && sudo docker compose restart graylog
sudo docker exec graylog-graylog-1 getent hosts <dc1-hostname>.<domain>
```

## Troubleshooting
---

### No messages on an input
---

```bash
sudo timeout 30 tcpdump -ni any udp port 1514 -c 5     # pfSense
sudo timeout 30 tcpdump -ni any tcp port 5044 -c 5     # Beats
```

No packets means a network or firewall problem. Packets but no messages means an input or port mapping problem: confirm the port is under `ports:` in the compose file.

### Traffic blocked by pfSense
---

```sh
grep "<GRAYLOG_IP>" /var/log/filter.log | tail -5
```

A `block` line names the interface (for example `enc0` for IPsec), which tells you where to add a pass rule.

### "Could not create index set" in the input wizard
---

```
The duration between index_lifetime_max and index_lifetime_min <PT0S> cannot be shorter than time_size_optimizing_rotation_period <P1D>
```

The wizard left both retention values at 0. Create the index set under System > Indices from a template, then select it in the wizard.

### Messages in graylog_0 and the Default Stream
---

The stream is not assigned to its index set, or "Remove matches from Default Stream" is unticked. Edit the stream.

### Cannot unassign winlogbeat-default
---

It is assigned by tag. Clear the configuration's Assignment Tags, then unassign.

### Dashboard widget empty
---

- A "Reset Global Override" button means the dashboard's time range is overriding the widget
- The dashboard-level stream filter hides other streams
- The metric "Latest" on `timestamp` can return nothing. Use "Max" of `timestamp` for a last-seen column

### Line chart labels unreadable
---

Both Group By fields are on the same axis. Set `pf_action` to Column direction.

### Constant UDP 41641 blocks
---

UDP 41641 is Tailscale's default port. Hosts running Tailscale try direct peer connections that internal rules block. Filter with `AND NOT pf_dst_port:41641`.

## Verification Checklist
---

- [ ] `docker ps` shows graylog, datanode and mongodb running
- [ ] Both inputs show RUNNING under System > Inputs
- [ ] pfSense messages show `pf_` fields and are stored in `pfsense_*`
- [ ] All Windows Sidecars show Running with one Winlogbeat configuration
- [ ] Windows messages are stored in `windows_*` and only in the Windows stream
- [ ] Dashboard widgets populate for both streams
- [ ] A test lockout creates an alert event
- [ ] Index set sizes checked after 24 hours and retention adjusted

## References
---

- Graylog Docker Compose (official): https://github.com/Graylog2/docker-compose
- Graylog system architecture and default ports: https://go2docs.graylog.org/current/planning_your_deployment/graylog_system_architecture.htm
- Graylog REST API access tokens: https://go2docs.graylog.org/current/setting_up_graylog/rest_api_access_tokens.htm
- Graylog pipeline rules: https://go2docs.graylog.org/current/making_sense_of_your_log_data/rules.html
- Graylog pipeline functions: https://go2docs.graylog.org/current/making_sense_of_your_log_data/functions.html
- Graylog index model: https://go2docs.graylog.org/current/setting_up_graylog/index_model.html
- Graylog data tiering: https://go2docs.graylog.org/current/setting_up_graylog/data_tiering.htm
- Graylog Sidecar install and collectors: https://go2docs.graylog.org/current/getting_in_log_data/set_up_sidecar_collectors.htm
- Graylog Sidecar releases: https://github.com/Graylog2/collector-sidecar/releases
- Graylog event definitions: https://go2docs.graylog.org/current/interacting_with_your_log_data/event_definitions.html
- Netgate - Remote logging with syslog: https://docs.netgate.com/pfsense/en/latest/monitoring/logs/remote.html
- Netgate - Raw filter log format: https://docs.netgate.com/pfsense/en/latest/monitoring/logs/raw-filter-format.html
- Netgate - Aliases: https://docs.netgate.com/pfsense/en/latest/firewall/aliases.html
- Docker - Packet filtering and firewalls: https://docs.docker.com/engine/network/packet-filtering-firewalls/
- OpenSearch - Cluster settings (disk watermarks): https://docs.opensearch.org/latest/install-and-configure/configuring-opensearch/cluster-settings/
- Elastic - Winlogbeat configuration: https://www.elastic.co/guide/en/beats/winlogbeat/current/configuration-winlogbeat-options.html
- Microsoft - Event 4624: https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4624
- Microsoft - Event 4625: https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4625
- Microsoft - Event 4740: https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4740
- Microsoft - Event 4728: https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4728
- Tailscale - resolv.conf overwrite: https://tailscale.com/docs/reference/faq/dns-resolv-conf
