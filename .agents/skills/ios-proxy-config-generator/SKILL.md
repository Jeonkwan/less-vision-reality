---
name: ios-proxy-config-generator
description: >-
  Generate, audit, and validate credential-free iOS proxy configurations for
  sing-box (1.11.x VT and 1.14.x MT) and Shadowrocket / Clash (Mihomo YAML)
  targeting VLESS + REALITY + Vision, with mainland China / mobile 5G
  anti-leak, IPv6, QUIC, and iOS 50 MB RAM safeguards. Use whenever the user
  asks to create, update, migrate, audit, or deliver iOS sing-box or
  Shadowrocket proxy configs.
---

# iOS Proxy Config Generator

Generate, migrate, audit, and validate iOS configurations for:
- **sing-box 1.11.x** (legacy App Store `sing-box VT`)
- **sing-box 1.14.x** (current App Store `sing-box MT`, ID `6785326793`)
- **Shadowrocket / Clash (Mihomo YAML)**

Use [`scripts/generate_ios_configs.py`](./scripts/generate_ios_configs.py) for deterministic, stdlib-only generation and validation. Read [`references/china-ios-pitfalls.md`](./references/china-ios-pitfalls.md) whenever troubleshooting leaks, stalls, decoy mismatches, or `1.11 -> 1.14` schema errors.

## Credential Boundary (Hard Rules)

1. **Never embed secrets or personal identifiers** (UUIDs, REALITY public/private keys, short IDs, real domains, server IPs, emails, or Drive file IDs) in skills, scripts, docs, or git repositories.
2. **Inject credentials only at runtime** via environment variables:
   - `PROXY_UUID`
   - `REALITY_PUBLIC_KEY`
   - `REALITY_SHORT_ID`
   *(Alternatively, pass `--allow-placeholders` to emit explicit `REPLACE_WITH_*` tokens when generating templates, or extract values transiently in memory from a user-supplied local config file without printing or persisting them.)*
3. **Never write generated configs containing live credentials inside a git repository.** Write them to a scratch/user directory outside tracked repos.
4. **Never share uploaded configs publicly.** If uploading to Google Drive for phone download, keep default private permissions only — never run `gdrive mutate share --type anyone`.

## Inputs to Confirm Before Generating

- **Target format(s):** `sing-box 1.11.x`, `sing-box 1.14.x`, and/or Clash/Shadowrocket YAML.
- **Node list:** `name=host`, `name=host:sni`, or `name=host:sni:port` (default port `443`, default SNI `aws.amazon.com`). Preserve inactive/placeholder node names and group memberships if the user plans to reuse them.
- **Direct bypass domain(s):** Proxy parent domain(s) (e.g., `example.com`) so proxy hostnames resolve via direct DNS and bypass the tunnel.
- **REALITY decoy verification:** Before deploying or pairing a decoy domain, verify it is **foreign, non-redirect, TLS 1.3 + `ALPN: h2` + X25519**, and fast from the VPS (never a Chinese-hosted domain such as a domestic messaging/portal site):
  ```bash
  timeout 8 openssl s_client -connect <server_host>:443 -servername <decoy_sni> -tls1_3 -alpn h2,http/1.1 </dev/null
  ```
- **Safe live rollout:** When changing a REALITY decoy on live servers, update **one node at a time** (keeping a second live node on its old SNI as a lifeline) and match per-node `sni` in the generated client configs.

## Generate Configs

Run [`scripts/generate_ios_configs.py`](./scripts/generate_ios_configs.py) with runtime environment variables:

```bash
PROXY_UUID="<uuid>" \
REALITY_PUBLIC_KEY="<public_key>" \
REALITY_SHORT_ID="<short_id>" \
python3 .agents/skills/ios-proxy-config-generator/scripts/generate_ios_configs.py \
  --node node1=node1.example.com:aws.amazon.com \
  --node node2=node2.example.com:aws.amazon.com \
  --direct-domain example.com \
  --singbox-111-out /path/to/ios_singbox_1.11.json \
  --singbox-114-out /path/to/ios_singbox_1.14.json \
  --clash-out /path/to/ios_clash.yaml
```

For credential-free templates (safe to share or inspect):

```bash
python3 .agents/skills/ios-proxy-config-generator/scripts/generate_ios_configs.py \
  --allow-placeholders \
  --node node1=node1.example.com:aws.amazon.com \
  --node node2=node2.example.com:itunes.apple.com \
  --direct-domain example.com \
  --singbox-111-out /path/to/template_1.11.json \
  --singbox-114-out /path/to/template_1.14.json \
  --clash-out /path/to/template_clash.yaml
```

Optional tuning flags:
- `--mtu 1400` (default `1400` for iOS `NEPacketTunnelProvider` 50 MB RAM stability)
- `--default-sni aws.amazon.com`
- `--singbox-interval 5m` / `--clash-interval 600` / `--tolerance 150`
- Audit existing files without regenerating:
  - `--validate-only-singbox /path/to/config.json --singbox-version 1.11|1.14`
  - `--validate-only-clash /path/to/config.yaml`

## Mandatory Validation Checklist

1. `generate_ios_configs.py` runs strict invariant checks automatically on every generated file (separate `sing-box` rule match fields, `ipv4_only` DNS, pre-sniff UDP/443 `reject` with `no_drop: true`, Google + Apple overrides before `geosite-apple`/`geosite-cn`, no legacy DNS syntax in `1.14`, no `alpn` on Clash VLESS-REALITY proxies, no dangerous `REJECT` keywords, no `-cn`/`akadns.net`/`akamaized.net` leaks, Apple overrides before `apple.com,DIRECT`, Google/AI rules before `DOMAIN-SUFFIX,cn,DIRECT`).
2. Verify syntax with external parsers:
   ```bash
   python3 -m json.tool /path/to/ios_singbox.json > /dev/null
   ruby -ryaml -e 'YAML.load_file("/path/to/ios_clash.yaml"); puts "YAML OK"'
   ```
   *(Or `python3 -c 'import yaml; yaml.safe_load(open("/path/to/ios_clash.yaml"))'` if PyYAML is installed.)*
3. Verify no live credentialed files were written into any git working tree.

## Optional Private Mobile Delivery (Google Drive)

When the user asks to download configs on an iPhone and `gdrive` is connected:
1. Upload privately (first time): `gdrive mutate upload <file> --json`
   OR update in-place (preserving existing private link): `gdrive mutate update <FILE_ID> <file> --json`
2. Fetch URL: `gdrive readonly url <FILE_ID>`
3. Create a `UserFacing: true` `.url.json` bookmark card so the user can open it directly in Google Drive, save to **Files**, and import into `sing-box` / Shadowrocket.
4. **Always remind Shadowrocket iOS users** to verify these UI settings (since Clash YAML import ignores some Mihomo keys):
   - Turn **IPv6 Support = Off**.
   - Verify **QUIC blocking** is enabled (or add native Shadowrocket rule `AND,((PROTOCOL,UDP),(DEST-PORT,443)),REJECT` because Shadowrocket uses `DEST-PORT` rather than Clash's `DST-PORT`).
   - Confirm **remote DNS** is used for proxied domains rather than direct domestic DNS.
