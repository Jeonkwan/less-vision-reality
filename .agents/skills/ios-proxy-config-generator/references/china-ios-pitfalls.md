# China / iOS Proxy Configuration Pitfalls Reference

Technical findings behind every rule and validation invariant in `scripts/generate_ios_configs.py`.

## 1. `geosite-cn.srs` Leaks Google Subdomains to `DIRECT`
- Upstream `SagerNet/sing-geosite` merges `google@cn` entries from `v2fly/domain-list-community` into `geosite-cn.srs` (124+ Google/YouTube/reCAPTCHA/PKI/Firebase domains plus two `googlevideo.com` regexes).
- When `geosite-cn` routes to domestic DNS (`223.5.5.5`) and `DIRECT`, those domains resolve to Google China IPs (`203.208.x.x`) or poisoned IPs and hang/stall Gemini, YouTube, and voice dictation.
- **Why `sniff` alone is insufficient:** In `sing-box`, `action: "sniff"` populates `metadata.Domain` for routing rules, but does **not** rewrite `metadata.Destination` when DNS already resolved to a China IP. Therefore, **both** `dns.rules` and `route.rules` must put `geosite-google` + inline Google suffixes **before** `geosite-apple`/`geosite-cn`.

## 2. `sing-box` Rule-Object Logical AND Trap
- Multiple matcher keys in the **same** rule object (e.g., `{"domain": [...], "domain_suffix": [...]}`) are evaluated as logical **AND**, not OR — silently preventing the rule from ever matching.
- Always keep `rule_set`, `domain`, and `domain_suffix` in **separate** rule objects.

## 3. China 5G Dual-Stack IPv6 Leak (`prefer_ipv4` vs. `ipv4_only`)
- On China Unicom 5G (native dual-stack IPv6) with an IPv4-only TUN, `dns.strategy: "prefer_ipv4"` still returns `AAAA` records and `HTTPS` (type 65) `ipv6hint` values.
- iOS Happy Eyeballs v2 then sends IPv6 SYNs out `pdp_ip0`, bypassing the IPv4-only TUN and stalling on GFW resets/timeouts.
- Always use `"strategy": "ipv4_only"` in `sing-box` DNS (strips `AAAA` and `SVCB_IPV6HINT`) and disable IPv6 in Shadowrocket UI settings.

## 4. `sing-box` PreMatch `sniff` Ordering & `reject` Silent Drop
- `Router.PreMatch()` stops evaluating as soon as it encounters `{"action": "sniff"}`. Put `{"network": "udp", "port": 443, "action": "reject", "no_drop": true}` **before** `sniff` so QUIC fails fast with ICMP Port Unreachable.
- Without `"no_drop": true`, `sing-box` switches from reject to silent `drop` after 50 triggers in 30s (easily hit by YouTube/Safari/Google apps), causing multi-second QUIC-to-TCP fallback stalls.

## 5. iOS 50 MB `NEPacketTunnelProvider` Memory Limit
- `sing-box` defaults TUN MTU to `9000` when unset. Explicitly set `"mtu": 1400` in both `sing-box` and Clash YAML to avoid memory pressure and silent extension restarts during sustained uploads or video streams.
- Avoid `geosite-geolocation-!cn.srs` (~168 KB raw, larger unpacked in RAM); pair `geosite-google.srs` (~8 KB), `geosite-apple.srs` (~16 KB), `geosite-cn.srs` (~61 KB), and `geoip-cn.srs` (~36 KB).

## 6. Clash / Shadowrocket YAML Pitfalls
- **Omit `alpn`** on VLESS + REALITY + Vision proxies so it never clashes with uTLS / decoy ALPN negotiation.
- **No overly broad `REJECT` keywords:** `adservice` substring-matches `uploadservice`/`downloadservice`; `tracking` and `usage` break legitimate APIs/couriers; `adwords`/`partnerad` are noisy.
- **No broad `DIRECT` leaks:** Avoid `DOMAIN-KEYWORD,-cn,DIRECT`, bare `akadns.net,DIRECT`, `akamaized.net,DIRECT`, and misplaced `app-analytics-services.com,DIRECT` (Google Firebase).
- **Rule ordering:** Put Apple proxy overrides (`apps.apple.com`, `hls.itunes.apple.com`, `apple-relay.*`, `gspe1-ssl.ls.apple.com`) **above** `apple.com,DIRECT`, and put Google/YouTube/AI `Proxy` rules **above** `DOMAIN-SUFFIX,cn,DIRECT`.
- **Valid flags:** Do not attach `,no-resolve` to `DOMAIN-SUFFIX` rules; ensure duplicate `IP-CIDR,17.0.0.0/8,DIRECT` without `,no-resolve` is absent before `GEOIP,CN,DIRECT`.
- **Shadowrocket import caveats:** Shadowrocket ignores several Mihomo-only keys (`tun:`, `nameserver-policy` with `geosite:`/`#Proxy`) and expects `DEST-PORT` (not Clash's `DST-PORT`) inside compound `AND` rules. Always verify IPv6 off, QUIC block on, and remote DNS in the Shadowrocket UI.

## 7. REALITY Decoy & Xray / `sing-box` Compatibility
- **Decoy criteria:** Foreign (non-Chinese) website, **TLS 1.3 + `ALPN: h2` + X25519**, non-redirect, low RTT from VPS, ideally same cloud/ASN as the VPS (e.g., `aws.amazon.com` on AWS Lightsail). Avoid Chinese domains (SNI/ASN mismatch, missing `h2`, slow overseas fallback).
- **Xray `>= 26.9.8` PQ trap:** Xray `>= 26.9.8` requires `X25519MLKEM768` in ClientHello `key_share`, breaking `sing-box 1.11.4–1.14.4`. Upgrade iOS `sing-box` to `sing-box MT >= 1.14.5` before upgrading Xray past `26.9.7`.
- **Client `xtls-rprx-vision` caveats:** Standard Vision drops UDP/443 (so blocking QUIC explicitly is required). Older `sing-box 1.11.4` (`sing-vmess v0.2.0`) lacks 2025–2026 Vision fixes.

## 8. `sing-box VT` (1.11.x) -> `sing-box MT` (1.14.x) Migration Summary
- `sing-box` returned to the iOS App Store as **`sing-box MT`** (developer: Metamerism LLC, ID `6785326793`) — a separate app requiring fresh profile import.
- Legacy `1.11` fields removed/deprecated in `1.12–1.14`:
  - `dns.servers[].address` -> `type: "https"`, `server`, `server_port`, `path`.
  - `dns.rules[].outbound: "any"` -> remove; use `route.default_domain_resolver: {"server": "dns_direct", "strategy": "ipv4_only"}`.
  - Per-outbound `domain_strategy` -> remove (handled by `route.default_domain_resolver`).
  - Use explicit `"action": "route"` on `1.14` DNS rules.

## 9. Safe Live Decoy Rollout
- Redeploy **one server node at a time**, keeping a second live node on the previous SNI as a working VPN lifeline.
- Verify `openssl s_client -connect <node_ip>:443 -servername <new_sni> -tls1_3 -alpn h2,http/1.1` returns `TLSv1.3`, `ALPN protocol: h2`, and the decoy certificate quickly before regenerating client configs.
- Update only the redeployed node's `server_name`/`servername` in the client configs, test end-to-end on both Wi-Fi and 5G cellular, then proceed to the next node.
