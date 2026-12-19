#!/usr/bin/env python3
"""Generate and validate credential-free iOS proxy configs (stdlib only).

Supports:
  - sing-box 1.11.x (legacy App Store sing-box VT)
  - sing-box 1.14.x (current App Store sing-box MT)
  - Shadowrocket / Clash (Mihomo YAML)

Credentials are never hardcoded. Supply PROXY_UUID, REALITY_PUBLIC_KEY, and
REALITY_SHORT_ID via environment variables, or pass --allow-placeholders.
"""

import argparse
import json
import os
import pathlib
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

PLACEHOLDER_UUID = "REPLACE_WITH_UUID"
PLACEHOLDER_PUBLIC_KEY = "REPLACE_WITH_PUBLIC_KEY"
PLACEHOLDER_SHORT_ID = "REPLACE_WITH_SHORT_ID"

MOBILE_ROUTE_EXCLUDE_ADDRESS = [
    "192.168.0.0/16",
    "10.0.0.0/8",
    "172.16.0.0/12",
    "100.64.0.0/10",
    "17.0.0.0/8",
    "169.254.0.0/16",
    "fe80::/10",
    "fc00::/7",
]

SINGBOX_DIRECT_CIDRS = [
    "127.0.0.0/8",
    "192.168.0.0/16",
    "10.0.0.0/8",
    "172.16.0.0/12",
    "100.64.0.0/10",
    "169.254.0.0/16",
    "fe80::/10",
    "fc00::/7",
    "17.0.0.0/8",
]

APPLE_PROXY_DOMAINS = [
    "apple-relay.apple.com",
    "apple-relay.mask.apple-dns.net",
    "apple-relay.cloudflare.com",
    "apple-relay.fastly-edge.com",
    "gspe1-ssl.ls.apple.com",
    "apps.apple.com",
    "hls.itunes.apple.com",
]

# No leading dots so sing-box matches both apex domains and subdomains.
GOOGLE_INLINE_SUFFIXES = [
    "google.com",
    "google.cn",
    "googleapis.com",
    "googleapis.cn",
    "gstatic.com",
    "gstatic.cn",
    "gstatic-cn.com",
    "googleusercontent.com",
    "googlevideo.com",
    "youtube.com",
    "youtu.be",
    "yt.be",
    "ytimg.com",
    "ggpht.com",
    "ggpht.cn",
    "gvt0.com",
    "gvt1.com",
    "gvt1-cn.com",
    "gvt2.com",
    "gvt2-cn.com",
    "gvt3.com",
    "g.co",
    "goog",
    "google",
    "recaptcha.net",
    "recaptcha-cn.net",
    "deepmind.com",
    "withgoogle.com",
    "firebaseio.com",
    "firebaseapp.com",
    "app-measurement.com",
    "app-analytics-services.com",
    "doubleclick.net",
]

SINGBOX_RULE_SETS = [
    {
        "tag": "geosite-google",
        "type": "remote",
        "format": "binary",
        "url": "https://raw.githubusercontent.com/SagerNet/sing-geosite/rule-set/geosite-google.srs",
        "download_detour": "Proxy",
        "update_interval": "3d",
    },
    {
        "tag": "geosite-apple",
        "type": "remote",
        "format": "binary",
        "url": "https://raw.githubusercontent.com/SagerNet/sing-geosite/rule-set/geosite-apple.srs",
        "download_detour": "Proxy",
        "update_interval": "3d",
    },
    {
        "tag": "geosite-cn",
        "type": "remote",
        "format": "binary",
        "url": "https://raw.githubusercontent.com/SagerNet/sing-geosite/rule-set/geosite-cn.srs",
        "download_detour": "Proxy",
        "update_interval": "3d",
    },
    {
        "tag": "geoip-cn",
        "type": "remote",
        "format": "binary",
        "url": "https://raw.githubusercontent.com/SagerNet/sing-geoip/rule-set/geoip-cn.srs",
        "download_detour": "Proxy",
        "update_interval": "3d",
    },
]

CLASH_FAKE_IP_FILTER = [
    "*.lan",
    "*.local",
    "*.home.arpa",
    "192.168.0.0/16",
    "127.0.0.0/8",
    "+.apple.com",
    "+.icloud.com",
    "+.icloud-content.com",
    "+.me.com",
    "+.mzstatic.com",
    "+.cdn-apple.com",
    "+.aaplimg.com",
    "+.itunes.com",
    "+.apple-cloudkit.com",
    "+.apple-livephotoskit.com",
    "+.oscdn.apple.com",
    "+.swcdn.apple.com",
    "+.swdownload.apple.com",
    "+.swdist.apple.com",
    "+.swscan.apple.com",
    "+.mesu.apple.com",
    "+.gdmf.apple.com",
    "+.tts.apple.com",
    "+.speech.apple.com",
    "+.appldnld.apple.com",
    "+.appldnld.apple.com.edgesuite.net",
    "+.ap-apple.com.akadns.net",
    "+.itunes-apple.com.akadns.net",
    "+.apple.com.cn",
    "+.icloud.com.cn",
    "17.0.0.0/8",
    "localhost.ptlogin2.qq.com",
]

CLASH_CN_DIRECT_RULES = [
    "DOMAIN-SUFFIX,cn,DIRECT",
    "DOMAIN-SUFFIX,126.com,DIRECT",
    "DOMAIN-SUFFIX,126.net,DIRECT",
    "DOMAIN-SUFFIX,127.net,DIRECT",
    "DOMAIN-SUFFIX,163.com,DIRECT",
    "DOMAIN-SUFFIX,360buyimg.com,DIRECT",
    "DOMAIN-SUFFIX,36kr.com,DIRECT",
    "DOMAIN-KEYWORD,alicdn,DIRECT",
    "DOMAIN-KEYWORD,alipay,DIRECT",
    "DOMAIN-KEYWORD,taobao,DIRECT",
    "DOMAIN-SUFFIX,amap.com,DIRECT",
    "DOMAIN-SUFFIX,autonavi.com,DIRECT",
    "DOMAIN-KEYWORD,baidu,DIRECT",
    "DOMAIN-SUFFIX,bdimg.com,DIRECT",
    "DOMAIN-SUFFIX,bdstatic.com,DIRECT",
    "DOMAIN-SUFFIX,bilibili.com,DIRECT",
    "DOMAIN-SUFFIX,ctrip.com,DIRECT",
    "DOMAIN-SUFFIX,dianping.com,DIRECT",
    "DOMAIN-SUFFIX,douban.com,DIRECT",
    "DOMAIN-SUFFIX,doubanio.com,DIRECT",
    "DOMAIN-SUFFIX,ele.me,DIRECT",
    "DOMAIN-SUFFIX,gtimg.com,DIRECT",
    "DOMAIN-SUFFIX,iqiyi.com,DIRECT",
    "DOMAIN-SUFFIX,jd.com,DIRECT",
    "DOMAIN-SUFFIX,meituan.com,DIRECT",
    "DOMAIN-SUFFIX,meituan.net,DIRECT",
    "DOMAIN-SUFFIX,mi.com,DIRECT",
    "DOMAIN-SUFFIX,miui.com,DIRECT",
    "DOMAIN-SUFFIX,netease.com,DIRECT",
    "DOMAIN-SUFFIX,qcloud.com,DIRECT",
    "DOMAIN-SUFFIX,qiniu.com,DIRECT",
    "DOMAIN-SUFFIX,qiniucdn.com,DIRECT",
    "DOMAIN-SUFFIX,qq.com,DIRECT",
    "DOMAIN-SUFFIX,sogou.com,DIRECT",
    "DOMAIN-SUFFIX,sogoucdn.com,DIRECT",
    "DOMAIN-SUFFIX,sohu.com,DIRECT",
    "DOMAIN-SUFFIX,taobao.com,DIRECT",
    "DOMAIN-SUFFIX,tencent.com,DIRECT",
    "DOMAIN-SUFFIX,tenpay.com,DIRECT",
    "DOMAIN-SUFFIX,tmall.com,DIRECT",
    "DOMAIN-SUFFIX,weibo.com,DIRECT",
    "DOMAIN-SUFFIX,ximalaya.com,DIRECT",
    "DOMAIN-SUFFIX,xmcdn.com,DIRECT",
    "DOMAIN-SUFFIX,youku.com,DIRECT",
    "DOMAIN-SUFFIX,zhihu.com,DIRECT",
    "DOMAIN-SUFFIX,zhimg.com,DIRECT",
]

CLASH_SAFE_AD_REJECT_RULES = [
    "DOMAIN-KEYWORD,admarvel,REJECT",
    "DOMAIN-KEYWORD,admaster,REJECT",
    "DOMAIN-KEYWORD,adsage,REJECT",
    "DOMAIN-KEYWORD,adsmogo,REJECT",
    "DOMAIN-KEYWORD,adsrvmedia,REJECT",
    "DOMAIN-KEYWORD,domob,REJECT",
    "DOMAIN-KEYWORD,duomeng,REJECT",
    "DOMAIN-KEYWORD,dwtrack,REJECT",
    "DOMAIN-KEYWORD,guanggao,REJECT",
    "DOMAIN-KEYWORD,lianmeng,REJECT",
    "DOMAIN-SUFFIX,mmstat.com,REJECT",
    "DOMAIN-KEYWORD,omgmta,REJECT",
    "DOMAIN-KEYWORD,openx,REJECT",
    "DOMAIN-KEYWORD,pingfore,REJECT",
    "DOMAIN-KEYWORD,supersonicads,REJECT",
    "DOMAIN-KEYWORD,uedas,REJECT",
    "DOMAIN-KEYWORD,umeng,REJECT",
    "DOMAIN-KEYWORD,wlmonitor,REJECT",
    "DOMAIN-KEYWORD,zjtoolbar,REJECT",
]

CLASH_PROXY_RULES = [
    "DOMAIN-KEYWORD,oaistatic,Proxy",
    "DOMAIN-KEYWORD,chatgpt,Proxy",
    "DOMAIN-KEYWORD,openai,Proxy",
    "DOMAIN-SUFFIX,oaistatic.com,Proxy",
    "DOMAIN-SUFFIX,oaiusercontent.com,Proxy",
    "DOMAIN-SUFFIX,anthropic.com,Proxy",
    "DOMAIN-SUFFIX,claude.ai,Proxy",
    "DOMAIN-SUFFIX,claude.com,Proxy",
    "DOMAIN-SUFFIX,x.ai,Proxy",
    "DOMAIN-SUFFIX,grok.com,Proxy",
    "DOMAIN-SUFFIX,perplexity.ai,Proxy",
    "DOMAIN-KEYWORD,amazon,Proxy",
    "DOMAIN-KEYWORD,google,Proxy",
    "DOMAIN-KEYWORD,gmail,Proxy",
    "DOMAIN-KEYWORD,youtube,Proxy",
    "DOMAIN-KEYWORD,facebook,Proxy",
    "DOMAIN-SUFFIX,fb.me,Proxy",
    "DOMAIN-SUFFIX,fbcdn.net,Proxy",
    "DOMAIN-KEYWORD,twitter,Proxy",
    "DOMAIN-SUFFIX,x.com,Proxy",
    "DOMAIN-SUFFIX,t.co,Proxy",
    "DOMAIN-KEYWORD,instagram,Proxy",
    "DOMAIN-KEYWORD,dropbox,Proxy",
    "DOMAIN-SUFFIX,twimg.com,Proxy",
    "DOMAIN-KEYWORD,blogspot,Proxy",
    "DOMAIN-SUFFIX,youtu.be,Proxy",
    "DOMAIN-SUFFIX,yt.be,Proxy",
    "DOMAIN-SUFFIX,ytimg.com,Proxy",
    "DOMAIN-SUFFIX,ggpht.com,Proxy",
    "DOMAIN-SUFFIX,ggpht.cn,Proxy",
    "DOMAIN-SUFFIX,google.cn,Proxy",
    "DOMAIN-SUFFIX,googleapis.cn,Proxy",
    "DOMAIN-SUFFIX,gstatic.com,Proxy",
    "DOMAIN-SUFFIX,gstatic.cn,Proxy",
    "DOMAIN-SUFFIX,gstatic-cn.com,Proxy",
    "DOMAIN-SUFFIX,goog,Proxy",
    "DOMAIN-SUFFIX,google,Proxy",
    "DOMAIN-SUFFIX,recaptcha.net,Proxy",
    "DOMAIN-SUFFIX,recaptcha-cn.net,Proxy",
    "DOMAIN-SUFFIX,gvt0.com,Proxy",
    "DOMAIN-SUFFIX,gvt1.com,Proxy",
    "DOMAIN-SUFFIX,gvt1-cn.com,Proxy",
    "DOMAIN-SUFFIX,gvt2.com,Proxy",
    "DOMAIN-SUFFIX,gvt2-cn.com,Proxy",
    "DOMAIN-SUFFIX,gvt3.com,Proxy",
    "DOMAIN-SUFFIX,gvt5.com,Proxy",
    "DOMAIN-SUFFIX,gvt6.com,Proxy",
    "DOMAIN-SUFFIX,gvt7.com,Proxy",
    "DOMAIN-SUFFIX,gvt9.com,Proxy",
    "DOMAIN-SUFFIX,pki.goog,Proxy",
    "DOMAIN-SUFFIX,withgoogle.com,Proxy",
    "DOMAIN-SUFFIX,deepmind.com,Proxy",
    "DOMAIN-SUFFIX,doubleclick.net,Proxy",
    "DOMAIN-SUFFIX,app-measurement.com,Proxy",
    "DOMAIN-SUFFIX,app-analytics-services.com,Proxy",
    "DOMAIN-SUFFIX,firebaseapp.com,Proxy",
    "DOMAIN-SUFFIX,firebaseio.com,Proxy",
    "DOMAIN-SUFFIX,web.app,Proxy",
    "DOMAIN-SUFFIX,web.dev,Proxy",
    "DOMAIN-SUFFIX,run.app,Proxy",
    "DOMAIN-KEYWORD,github,Proxy",
    "DOMAIN-SUFFIX,ghcr.io,Proxy",
    "DOMAIN-SUFFIX,githubusercontent.com,Proxy",
    "DOMAIN-SUFFIX,cloudflare.com,Proxy",
    "DOMAIN-SUFFIX,cloudfront.net,Proxy",
    "DOMAIN-SUFFIX,discord.com,Proxy",
    "DOMAIN-SUFFIX,discord.gg,Proxy",
    "DOMAIN-SUFFIX,reddit.com,Proxy",
    "DOMAIN-SUFFIX,t.me,Proxy",
    "DOMAIN-SUFFIX,telegra.ph,Proxy",
    "DOMAIN-SUFFIX,telegram.org,Proxy",
    "DOMAIN-KEYWORD,whatsapp,Proxy",
    "DOMAIN-SUFFIX,whatsapp.net,Proxy",
    "DOMAIN-SUFFIX,linkedin.com,Proxy",
    "DOMAIN-SUFFIX,wikipedia.org,Proxy",
    "DOMAIN-SUFFIX,wikimedia.org,Proxy",
    "DOMAIN-SUFFIX,stackoverflow.com,Proxy",
    "DOMAIN-SUFFIX,medium.com,Proxy",
    "DOMAIN-SUFFIX,bing.com,Proxy",
    "DOMAIN-SUFFIX,microsoft.com,DIRECT",
    "DOMAIN-SUFFIX,mcr.microsoft.com,Proxy",
]

FORBIDDEN_CLASH_REJECT_KEYWORDS = {"adservice", "tracking", "usage", "adwords", "partnerad"}


def parse_node_spec(spec: str, default_sni: str) -> Dict[str, Any]:
    if "=" not in spec:
        raise ValueError(f"Invalid --node '{spec}': expected name=host[:sni[:port]]")
    name, rest = spec.split("=", 1)
    name = name.strip()
    parts = [p.strip() for p in rest.split(":")]
    if not name or not parts[0] or len(parts) > 3:
        raise ValueError(f"Invalid --node '{spec}': expected name=host[:sni[:port]]")
    host = parts[0]
    sni = parts[1] if len(parts) >= 2 and parts[1] else default_sni
    port = int(parts[2]) if len(parts) == 3 and parts[2] else 443
    if not (1 <= port <= 65535):
        raise ValueError(f"Invalid port {port} in --node '{spec}'")
    return {"name": name, "server": host, "sni": sni, "port": port}


def load_credentials(allow_placeholders: bool) -> Tuple[str, str, str]:
    env_map = {
        "PROXY_UUID": PLACEHOLDER_UUID,
        "REALITY_PUBLIC_KEY": PLACEHOLDER_PUBLIC_KEY,
        "REALITY_SHORT_ID": PLACEHOLDER_SHORT_ID,
    }
    values = {}
    missing = []
    for env_key, placeholder in env_map.items():
        val = os.environ.get(env_key, "").strip()
        if not val:
            if allow_placeholders:
                val = placeholder
            else:
                missing.append(env_key)
        values[env_key] = val
    if missing:
        raise ValueError(
            "Missing required environment variable(s): "
            + ", ".join(missing)
            + ". Set them in the environment or pass --allow-placeholders."
        )
    return (
        values["PROXY_UUID"],
        values["REALITY_PUBLIC_KEY"],
        values["REALITY_SHORT_ID"],
    )


def normalize_domains(domains: List[str]) -> List[str]:
    cleaned = []
    for d in domains:
        d = d.strip().lstrip(".")
        if d and d not in cleaned:
            cleaned.append(d)
    return cleaned


def build_singbox_outbounds(
    nodes: List[Dict[str, Any]],
    uuid: str,
    public_key: str,
    short_id: str,
    interval: str,
    tolerance: int,
    include_domain_strategy: bool,
) -> List[Dict[str, Any]]:
    node_names = [n["name"] for n in nodes]
    outbounds: List[Dict[str, Any]] = [
        {
            "type": "selector",
            "tag": "Proxy",
            "outbounds": ["auto", *node_names, "DIRECT"],
            "default": "auto",
        },
        {
            "type": "urltest",
            "tag": "auto",
            "outbounds": node_names,
            "url": "https://cp.cloudflare.com/generate_204",
            "interval": interval,
            "tolerance": tolerance,
            "idle_timeout": "30m",
            "interrupt_exist_connections": False,
        },
    ]
    for node in nodes:
        entry: Dict[str, Any] = {
            "type": "vless",
            "tag": node["name"],
            "server": node["server"],
            "server_port": node["port"],
            "uuid": uuid,
            "flow": "xtls-rprx-vision",
            "packet_encoding": "xudp",
            "tls": {
                "enabled": True,
                "server_name": node["sni"],
                "utls": {"enabled": True, "fingerprint": "chrome"},
                "reality": {
                    "enabled": True,
                    "public_key": public_key,
                    "short_id": short_id,
                },
            },
        }
        if include_domain_strategy:
            entry["domain_strategy"] = "ipv4_only"
        outbounds.append(entry)
    outbounds.append({"type": "direct", "tag": "DIRECT"})
    return outbounds


def build_singbox_route_rules(direct_domains: List[str]) -> List[Dict[str, Any]]:
    rules: List[Dict[str, Any]] = [
        {"network": "udp", "port": 443, "action": "reject", "no_drop": True},
        {"action": "sniff"},
        {"protocol": "dns", "action": "hijack-dns"},
        {"ip_is_private": True, "outbound": "DIRECT"},
        {"ip_cidr": SINGBOX_DIRECT_CIDRS, "outbound": "DIRECT"},
    ]
    if direct_domains:
        rules.append({"domain_suffix": direct_domains, "outbound": "DIRECT"})
    # Keep each match key in its own rule object (sing-box ANDs keys inside one rule).
    rules.extend(
        [
            {"rule_set": ["geosite-google"], "outbound": "Proxy"},
            {"domain": APPLE_PROXY_DOMAINS, "outbound": "Proxy"},
            {"domain_suffix": GOOGLE_INLINE_SUFFIXES, "outbound": "Proxy"},
            {
                "rule_set": ["geosite-apple", "geosite-cn", "geoip-cn"],
                "outbound": "DIRECT",
            },
        ]
    )
    return rules


def build_singbox_111(
    nodes: List[Dict[str, Any]],
    direct_domains: List[str],
    uuid: str,
    public_key: str,
    short_id: str,
    mtu: int,
    interval: str,
    tolerance: int,
) -> Dict[str, Any]:
    dns_rules: List[Dict[str, Any]] = [{"outbound": "any", "server": "dns_direct"}]
    if direct_domains:
        dns_rules.append({"domain_suffix": direct_domains, "server": "dns_direct"})
    dns_rules.extend(
        [
            {"rule_set": ["geosite-google"], "server": "dns_proxy"},
            {"domain": APPLE_PROXY_DOMAINS, "server": "dns_proxy"},
            {"domain_suffix": GOOGLE_INLINE_SUFFIXES, "server": "dns_proxy"},
            {"rule_set": ["geosite-apple", "geosite-cn"], "server": "dns_direct"},
        ]
    )
    return {
        "log": {"level": "info", "timestamp": True},
        "dns": {
            "servers": [
                {
                    "tag": "dns_direct",
                    "address": "https://223.5.5.5/dns-query",
                    "detour": "DIRECT",
                },
                {
                    "tag": "dns_proxy",
                    "address": "https://1.1.1.1/dns-query",
                    "detour": "Proxy",
                },
            ],
            "rules": dns_rules,
            "final": "dns_proxy",
            "strategy": "ipv4_only",
        },
        "inbounds": [
            {
                "type": "tun",
                "tag": "tun-in",
                "address": ["172.19.0.1/30"],
                "stack": "system",
                "mtu": mtu,
                "auto_route": True,
                "route_exclude_address": MOBILE_ROUTE_EXCLUDE_ADDRESS,
            }
        ],
        "outbounds": build_singbox_outbounds(
            nodes, uuid, public_key, short_id, interval, tolerance, True
        ),
        "route": {
            "rule_set": SINGBOX_RULE_SETS,
            "rules": build_singbox_route_rules(direct_domains),
            "final": "Proxy",
        },
        "experimental": {"cache_file": {"enabled": True, "store_fakeip": False}},
    }


def build_singbox_114(
    nodes: List[Dict[str, Any]],
    direct_domains: List[str],
    uuid: str,
    public_key: str,
    short_id: str,
    mtu: int,
    interval: str,
    tolerance: int,
) -> Dict[str, Any]:
    dns_rules: List[Dict[str, Any]] = []
    if direct_domains:
        dns_rules.append(
            {"domain_suffix": direct_domains, "action": "route", "server": "dns_direct"}
        )
    dns_rules.extend(
        [
            {"rule_set": ["geosite-google"], "action": "route", "server": "dns_proxy"},
            {"domain": APPLE_PROXY_DOMAINS, "action": "route", "server": "dns_proxy"},
            {
                "domain_suffix": GOOGLE_INLINE_SUFFIXES,
                "action": "route",
                "server": "dns_proxy",
            },
            {
                "rule_set": ["geosite-apple", "geosite-cn"],
                "action": "route",
                "server": "dns_direct",
            },
        ]
    )
    return {
        "log": {"level": "info", "timestamp": True},
        "dns": {
            "servers": [
                {
                    "type": "https",
                    "tag": "dns_direct",
                    "server": "223.5.5.5",
                    "server_port": 443,
                    "path": "/dns-query",
                },
                {
                    "type": "https",
                    "tag": "dns_proxy",
                    "server": "1.1.1.1",
                    "server_port": 443,
                    "path": "/dns-query",
                    "detour": "Proxy",
                },
            ],
            "rules": dns_rules,
            "final": "dns_proxy",
            "strategy": "ipv4_only",
        },
        "inbounds": [
            {
                "type": "tun",
                "tag": "tun-in",
                "address": ["172.19.0.1/30"],
                "stack": "system",
                "mtu": mtu,
                "auto_route": True,
                "route_exclude_address": MOBILE_ROUTE_EXCLUDE_ADDRESS,
            }
        ],
        "outbounds": build_singbox_outbounds(
            nodes, uuid, public_key, short_id, interval, tolerance, False
        ),
        "route": {
            "default_domain_resolver": {
                "server": "dns_direct",
                "strategy": "ipv4_only",
            },
            "rule_set": SINGBOX_RULE_SETS,
            "rules": build_singbox_route_rules(direct_domains),
            "final": "Proxy",
        },
        "experimental": {"cache_file": {"enabled": True, "store_fakeip": False}},
    }


def yaml_quote(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def build_clash_yaml(
    nodes: List[Dict[str, Any]],
    direct_domains: List[str],
    uuid: str,
    public_key: str,
    short_id: str,
    mtu: int,
    interval: int,
    tolerance: int,
) -> str:
    lines: List[str] = [
        "# ==============================================================================",
        "# Mobile Clash / Shadowrocket Configuration (iOS)",
        "# Generated by ios-proxy-config-generator (VLESS + REALITY + Vision)",
        "# ==============================================================================",
        "",
        "mixed-port: 7890",
        "ipv6: false",
        "allow-lan: false",
        'bind-address: "127.0.0.1"',
        "mode: rule",
        "log-level: warning",
        "unified-delay: true",
        "tcp-concurrent: false",
        "",
        "tun:",
        "  enable: true",
        "  stack: system",
        "  auto-route: true",
        "  auto-detect-interface: true",
        "  dns-hijack:",
        "    - any:53",
        f"  mtu: {mtu}",
        "  route-exclude-address:",
    ]
    for addr in MOBILE_ROUTE_EXCLUDE_ADDRESS:
        lines.append(f"    - {addr}")
    lines.extend(
        [
            "",
            "dns:",
            "  enable: true",
            "  ipv6: false",
            "  enhanced-mode: fake-ip",
            "  fake-ip-range: 198.18.0.1/16",
            "  fake-ip-filter:",
        ]
    )
    for item in CLASH_FAKE_IP_FILTER:
        lines.append(f"    - {yaml_quote(item)}")
    lines.extend(
        [
            "",
            "  nameserver-policy:",
            '    "geosite:cn,private":',
            "      - https://dns.alidns.com/dns-query",
            "      - 223.5.5.5",
            '    "geosite:apple":',
            "      - https://dns.alidns.com/dns-query",
            "      - 223.5.5.5",
            '    "geosite:google,youtube,telegram,github":',
            "      - https://1.1.1.1/dns-query#Proxy",
            "",
            "  default-nameserver:",
            "    - 223.5.5.5",
            "    - 119.29.29.29",
            "",
            "  nameserver:",
            "    - https://dns.alidns.com/dns-query",
            "    - 223.5.5.5",
            "",
            "  fallback:",
            "    - https://1.1.1.1/dns-query#Proxy",
            "",
            "  fallback-filter:",
            "    geoip: true",
            "    geoip-code: CN",
            "    ipcidr:",
            "      - 240.0.0.0/4",
            "      - 0.0.0.0/32",
            "",
            "  proxy-server-nameserver:",
            "    - 223.5.5.5",
            "    - 119.29.29.29",
            "",
            "proxies:",
        ]
    )
    # Omit alpn on VLESS + REALITY + Vision proxies to avoid mismatching uTLS/decoy ALPN.
    for node in nodes:
        lines.extend(
            [
                f"  - name: {yaml_quote(node['name'])}",
                "    type: vless",
                f"    server: {node['server']}",
                f"    port: {node['port']}",
                f"    uuid: {uuid}",
                "    tls: true",
                "    network: tcp",
                "    flow: xtls-rprx-vision",
                "    udp: true",
                f"    servername: {node['sni']}",
                "    reality-opts:",
                f"      public-key: {public_key}",
                f"      short-id: {short_id}",
                "    client-fingerprint: chrome",
                "",
            ]
        )

    lines.extend(
        [
            "proxy-groups:",
            '  - name: "Proxy"',
            "    type: select",
            "    proxies:",
            '      - "auto"',
        ]
    )
    for node in nodes:
        lines.append(f"      - {yaml_quote(node['name'])}")
    lines.extend(
        [
            '      - "DIRECT"',
            "",
            '  - name: "auto"',
            "    type: url-test",
            "    proxies:",
        ]
    )
    for node in nodes:
        lines.append(f"      - {yaml_quote(node['name'])}")
    lines.extend(
        [
            '    url: "https://cp.cloudflare.com/generate_204"',
            f"    interval: {interval}",
            f"    tolerance: {tolerance}",
            "",
            "rules:",
            "  # 1. Reject QUIC (UDP 443) to prevent QUIC-over-TCP stalls and force TCP fallback.",
            "  # Shadowrocket iOS note: verify QUIC blocking is enabled in Shadowrocket UI, or add",
            "  # `AND,((PROTOCOL,UDP),(DEST-PORT,443)),REJECT` if the Clash importer ignores DST-PORT.",
            "  - AND,((PROTOCOL,UDP),(DST-PORT,443)),REJECT",
            "",
            "  # 2. Local network, cellular CGNAT, and Apple APNs bypass",
            "  - IP-CIDR,127.0.0.0/8,DIRECT,no-resolve",
            "  - IP-CIDR,192.168.0.0/16,DIRECT,no-resolve",
            "  - IP-CIDR,10.0.0.0/8,DIRECT,no-resolve",
            "  - IP-CIDR,172.16.0.0/12,DIRECT,no-resolve",
            "  - IP-CIDR,100.64.0.0/10,DIRECT,no-resolve",
            "  - IP-CIDR,169.254.0.0/16,DIRECT,no-resolve",
            "  - IP-CIDR6,fe80::/10,DIRECT,no-resolve",
            "  - IP-CIDR6,fc00::/7,DIRECT,no-resolve",
            "  - IP-CIDR,17.0.0.0/8,DIRECT,no-resolve",
            "",
            "  # 3. Proxy node domain direct bypass",
        ]
    )
    for domain in direct_domains:
        lines.append(f"  - DOMAIN-SUFFIX,{domain},DIRECT")
    lines.extend(
        [
            "",
            "  # 4. WeChat domestic direct bypass",
            "  - DOMAIN-SUFFIX,wechat.com,DIRECT",
            "  - DOMAIN-SUFFIX,weixin.qq.com,DIRECT",
            "  - DOMAIN-SUFFIX,qpic.cn,DIRECT",
            "  - DOMAIN-SUFFIX,tenpay.com,DIRECT",
            "  - DOMAIN-SUFFIX,servicewechat.com,DIRECT",
            "  - DOMAIN-KEYWORD,wechat,DIRECT",
            "  - DOMAIN-KEYWORD,weixin,DIRECT",
            "",
            "  # 5. Apple proxy overrides (MUST precede apple.com,DIRECT)",
            "  - DOMAIN-SUFFIX,apps.apple.com,Proxy",
            "  - DOMAIN,hls.itunes.apple.com,Proxy",
            "  - DOMAIN,apple-relay.apple.com,Proxy",
            "  - DOMAIN,apple-relay.mask.apple-dns.net,Proxy",
            "  - DOMAIN,gspe1-ssl.ls.apple.com,Proxy",
            "  - DOMAIN-SUFFIX,apple.com,DIRECT",
            "  - DOMAIN-SUFFIX,apple.com.cn,DIRECT",
            "  - DOMAIN-SUFFIX,icloud.com,DIRECT",
            "  - DOMAIN-SUFFIX,icloud.com.cn,DIRECT",
            "  - DOMAIN-SUFFIX,icloud-content.com,DIRECT",
            "  - DOMAIN-SUFFIX,ls.apple.com,DIRECT",
            "  - DOMAIN-SUFFIX,me.com,DIRECT",
            "  - DOMAIN-SUFFIX,mzstatic.com,DIRECT",
            "  - DOMAIN-SUFFIX,apple.com.akadns.net,DIRECT",
            "  - DOMAIN-SUFFIX,itunes-apple.com.akadns.net,DIRECT",
            "  - DOMAIN-SUFFIX,cdn-apple.com.akadns.net,DIRECT",
            "  - DOMAIN-SUFFIX,aaplimg.com,DIRECT",
            "  - DOMAIN-SUFFIX,cdn-apple.com,DIRECT",
            "  - DOMAIN-SUFFIX,apple-cloudkit.com,DIRECT",
            "  - DOMAIN-SUFFIX,music.apple.com,DIRECT",
            "",
            "  # 6. Anti-DNS-pollution / Google / YouTube / AI (MUST precede DOMAIN-SUFFIX,cn,DIRECT)",
        ]
    )
    # Keep microsoft.com,DIRECT after mcr.microsoft.com,Proxy in its original order.
    for rule in CLASH_PROXY_RULES:
        if rule not in ("DOMAIN-SUFFIX,microsoft.com,DIRECT", "DOMAIN-SUFFIX,mcr.microsoft.com,Proxy"):
            lines.append(f"  - {rule}")
    lines.extend(
        [
            "  - DOMAIN-SUFFIX,mcr.microsoft.com,Proxy",
            "  - DOMAIN-SUFFIX,microsoft.com,DIRECT",
            "",
            "  # 7. Domestic sites direct",
        ]
    )
    for rule in CLASH_CN_DIRECT_RULES:
        lines.append(f"  - {rule}")
    lines.extend(["", "  # 8. Safe ad-block rules (broad keywords excluded)"])
    for rule in CLASH_SAFE_AD_REJECT_RULES:
        lines.append(f"  - {rule}")
    lines.extend(
        [
            "",
            "  # 9. Telegram IP ranges",
            "  - IP-CIDR,91.108.56.0/22,Proxy,no-resolve",
            "  - IP-CIDR,91.108.4.0/22,Proxy,no-resolve",
            "  - IP-CIDR,91.108.8.0/22,Proxy,no-resolve",
            "  - IP-CIDR,109.239.140.0/24,Proxy,no-resolve",
            "  - IP-CIDR,149.154.160.0/20,Proxy,no-resolve",
            "  - IP-CIDR,149.154.164.0/22,Proxy,no-resolve",
            "",
            "  # 10. Local and final rules",
            "  - DOMAIN-SUFFIX,local,DIRECT",
            "  - GEOIP,CN,DIRECT",
            "  - MATCH,Proxy",
            "",
        ]
    )
    return "\n".join(lines)


def _check_single_match_key(rules: List[Dict[str, Any]], action_keys: set, label: str) -> None:
    for idx, rule in enumerate(rules):
        match_keys = [k for k in rule.keys() if k not in action_keys]
        # Avoid combining unrelated domain/domain_suffix/rule_set keys in one rule object.
        if len(match_keys) > 1 and any(k in match_keys for k in ("domain", "domain_suffix", "rule_set")):
            raise AssertionError(
                f"{label} rule[{idx}] combines match keys {match_keys} (sing-box treats them as AND): {rule}"
            )


def validate_singbox(config: Dict[str, Any], version: str) -> None:
    dns = config.get("dns", {})
    if dns.get("strategy") != "ipv4_only":
        raise AssertionError(f"dns.strategy must be 'ipv4_only', got {dns.get('strategy')!r}")

    servers = dns.get("servers", [])
    if version == "1.14":
        for srv in servers:
            if "address" in srv:
                raise AssertionError(f"1.14 DNS server must not use legacy 'address': {srv.get('tag')}")
            if srv.get("type") not in {"https", "udp", "tcp", "tls", "quic", "h3", "local", "dhcp", "fakeip"}:
                raise AssertionError(f"1.14 DNS server missing valid 'type': {srv}")
        for r in dns.get("rules", []):
            if "outbound" in r:
                raise AssertionError(f"1.14 dns.rules must not use legacy 'outbound' matcher: {r}")
        for ob in config.get("outbounds", []):
            if "domain_strategy" in ob:
                raise AssertionError(f"1.14 outbound '{ob.get('tag')}' must not set deprecated domain_strategy")
        if "default_domain_resolver" not in config.get("route", {}):
            raise AssertionError("1.14 route.default_domain_resolver is required")

    dns_rules = dns.get("rules", [])
    _check_single_match_key(dns_rules, {"server", "action", "strategy", "rcode"}, "dns.rules")
    idx_dns_cn = next(
        (i for i, r in enumerate(dns_rules) if "geosite-cn" in (r.get("rule_set") or [])),
        None,
    )
    if idx_dns_cn is None:
        raise AssertionError("dns.rules missing geosite-cn rule")
    for desc, pred in [
        ("geosite-google", lambda r: r.get("rule_set") == ["geosite-google"] and r.get("server") == "dns_proxy"),
        ("apple overrides", lambda r: "apps.apple.com" in (r.get("domain") or []) and r.get("server") == "dns_proxy"),
        ("google suffixes", lambda r: "google.com" in (r.get("domain_suffix") or []) and r.get("server") == "dns_proxy"),
    ]:
        idx = next((i for i, r in enumerate(dns_rules) if pred(r)), None)
        if idx is None or idx >= idx_dns_cn:
            raise AssertionError(f"dns.rules missing {desc} before geosite-cn")

    tun = next((ib for ib in config.get("inbounds", []) if ib.get("type") == "tun"), None)
    if not tun or not isinstance(tun.get("mtu"), int) or not (1200 <= tun["mtu"] <= 1500):
        raise AssertionError(f"tun inbound must specify integer mtu in 1200..1500, got {tun and tun.get('mtu')}")

    rr = config.get("route", {}).get("rules", [])
    _check_single_match_key(rr, {"outbound", "action", "no_drop", "method", "sniffer", "timeout"}, "route.rules")
    idx_sniff = next((i for i, r in enumerate(rr) if r.get("action") == "sniff"), None)
    idx_quic = next(
        (
            i
            for i, r in enumerate(rr)
            if r.get("network") == "udp"
            and r.get("port") == 443
            and r.get("action") == "reject"
            and r.get("no_drop") is True
        ),
        None,
    )
    if idx_sniff is None or idx_quic is None or idx_quic >= idx_sniff:
        raise AssertionError("route.rules must reject udp/443 with no_drop:true BEFORE sniff")

    idx_route_cn = next(
        (i for i, r in enumerate(rr) if "geosite-cn" in (r.get("rule_set") or [])),
        None,
    )
    if idx_route_cn is None:
        raise AssertionError("route.rules missing geosite-cn rule")
    for desc, pred in [
        ("geosite-google", lambda r: r.get("rule_set") == ["geosite-google"] and r.get("outbound") == "Proxy"),
        ("apple overrides", lambda r: "apps.apple.com" in (r.get("domain") or []) and r.get("outbound") == "Proxy"),
        ("google suffixes", lambda r: "google.com" in (r.get("domain_suffix") or []) and r.get("outbound") == "Proxy"),
    ]:
        idx = next((i for i, r in enumerate(rr) if pred(r)), None)
        if idx is None or idx >= idx_route_cn:
            raise AssertionError(f"route.rules missing {desc} before geosite-cn")

    for r in dns_rules + rr:
        for suf in r.get("domain_suffix") or []:
            if suf in GOOGLE_INLINE_SUFFIXES and suf.startswith("."):
                raise AssertionError(f"Unexpected leading dot on Google suffix {suf}")

    rs_tags = [x.get("tag") for x in config.get("route", {}).get("rule_set", [])]
    if "geosite-google" not in rs_tags:
        raise AssertionError("route.rule_set missing geosite-google")
    if "geosite-geolocation-!cn" in rs_tags:
        raise AssertionError("Avoid geosite-geolocation-!cn on iOS 50 MB RAM limit")


def validate_clash_text(text: str) -> None:
    lines = text.splitlines()
    # Extract top-level sections by indentation.
    rules: List[str] = []
    in_rules = False
    in_proxies = False
    in_vless_proxy = False
    for line in lines:
        if re.match(r"^[a-zA-Z0-9_-]+:", line):
            in_rules = line.startswith("rules:")
            in_proxies = line.startswith("proxies:")
            in_vless_proxy = False
            continue
        if in_proxies:
            if line.startswith("  - name:"):
                in_vless_proxy = False
            elif line.strip() == "type: vless":
                in_vless_proxy = True
            elif in_vless_proxy and line.strip().startswith("alpn:"):
                raise AssertionError("Clash VLESS+REALITY+Vision proxy must not define alpn")
        if in_rules and line.strip().startswith("- "):
            rules.append(line.strip()[2:].strip())

    mtu_match = re.search(r"(?m)^  mtu:\s*(\d+)\s*$", text)
    if not mtu_match or not (1200 <= int(mtu_match.group(1)) <= 1500):
        raise AssertionError("Clash tun.mtu must be between 1200 and 1500")
    if "fallback-filter:" not in text:
        raise AssertionError("Clash dns.fallback-filter is required")
    if "https://1.1.1.1/dns-query#Proxy" not in text:
        raise AssertionError("Clash Cloudflare DoH must use #Proxy")

    for kw in FORBIDDEN_CLASH_REJECT_KEYWORDS:
        if f"DOMAIN-KEYWORD,{kw},REJECT" in rules:
            raise AssertionError(f"Dangerous REJECT keyword present: {kw}")
    for forbidden in [
        "DOMAIN-KEYWORD,-cn,DIRECT",
        "DOMAIN-SUFFIX,akadns.net,DIRECT",
        "DOMAIN-SUFFIX,akamaized.net,DIRECT",
        "DOMAIN-SUFFIX,app-analytics-services.com,DIRECT",
        "IP-CIDR,17.0.0.0/8,DIRECT",
    ]:
        if forbidden in rules:
            raise AssertionError(f"Forbidden/leaky rule present: {forbidden}")
    for r in rules:
        if r.startswith("DOMAIN-SUFFIX,") and r.endswith(",no-resolve"):
            raise AssertionError(f"Invalid ,no-resolve on DOMAIN-SUFFIX rule: {r}")

    def _idx(target: str) -> Optional[int]:
        try:
            return rules.index(target)
        except ValueError:
            return None

    idx_apps = _idx("DOMAIN-SUFFIX,apps.apple.com,Proxy")
    idx_apple = _idx("DOMAIN-SUFFIX,apple.com,DIRECT")
    if idx_apps is None or idx_apple is None or idx_apps >= idx_apple:
        raise AssertionError("apps.apple.com,Proxy must precede apple.com,DIRECT")

    idx_google = _idx("DOMAIN-KEYWORD,google,Proxy")
    idx_cn = _idx("DOMAIN-SUFFIX,cn,DIRECT")
    if idx_google is None or idx_cn is None or idx_google >= idx_cn:
        raise AssertionError("DOMAIN-KEYWORD,google,Proxy must precede DOMAIN-SUFFIX,cn,DIRECT")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--node",
        action="append",
        default=[],
        help="Node spec: name=host or name=host:sni or name=host:sni:port (repeatable).",
    )
    parser.add_argument("--default-sni", default="aws.amazon.com")
    parser.add_argument(
        "--direct-domain",
        action="append",
        default=[],
        help="Proxy parent domain suffix routed/resolved DIRECT (repeatable).",
    )
    parser.add_argument("--mtu", type=int, default=1400)
    parser.add_argument("--singbox-interval", default="5m")
    parser.add_argument("--clash-interval", type=int, default=600)
    parser.add_argument("--tolerance", type=int, default=150)
    parser.add_argument("--singbox-111-out", type=pathlib.Path)
    parser.add_argument("--singbox-114-out", type=pathlib.Path)
    parser.add_argument("--clash-out", type=pathlib.Path)
    parser.add_argument("--allow-placeholders", action="store_true")
    parser.add_argument("--validate-only-singbox", type=pathlib.Path)
    parser.add_argument("--singbox-version", choices=("1.11", "1.14"), default="1.11")
    parser.add_argument("--validate-only-clash", type=pathlib.Path)
    args = parser.parse_args()

    if args.validate_only_singbox or args.validate_only_clash:
        if args.validate_only_singbox:
            data = json.loads(args.validate_only_singbox.read_text(encoding="utf-8"))
            validate_singbox(data, args.singbox_version)
            print(f"SING-BOX {args.singbox_version} VALIDATION OK: {args.validate_only_singbox}")
        if args.validate_only_clash:
            text = args.validate_only_clash.read_text(encoding="utf-8")
            validate_clash_text(text)
            print(f"CLASH YAML VALIDATION OK: {args.validate_only_clash}")
        return 0

    if not args.node:
        parser.error("At least one --node spec is required when generating configs.")
    if not (args.singbox_111_out or args.singbox_114_out or args.clash_out):
        parser.error("Specify at least one output path (--singbox-111-out, --singbox-114-out, --clash-out).")

    nodes = [parse_node_spec(spec, args.default_sni) for spec in args.node]
    direct_domains = normalize_domains(args.direct_domain)
    uuid, public_key, short_id = load_credentials(args.allow_placeholders)

    if args.singbox_111_out:
        cfg_111 = build_singbox_111(
            nodes, direct_domains, uuid, public_key, short_id, args.mtu, args.singbox_interval, args.tolerance
        )
        validate_singbox(cfg_111, "1.11")
        args.singbox_111_out.parent.mkdir(parents=True, exist_ok=True)
        args.singbox_111_out.write_text(json.dumps(cfg_111, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote validated sing-box 1.11 config: {args.singbox_111_out}")

    if args.singbox_114_out:
        cfg_114 = build_singbox_114(
            nodes, direct_domains, uuid, public_key, short_id, args.mtu, args.singbox_interval, args.tolerance
        )
        validate_singbox(cfg_114, "1.14")
        args.singbox_114_out.parent.mkdir(parents=True, exist_ok=True)
        args.singbox_114_out.write_text(json.dumps(cfg_114, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote validated sing-box 1.14 config: {args.singbox_114_out}")

    if args.clash_out:
        yaml_text = build_clash_yaml(
            nodes, direct_domains, uuid, public_key, short_id, args.mtu, args.clash_interval, args.tolerance
        )
        validate_clash_text(yaml_text)
        args.clash_out.parent.mkdir(parents=True, exist_ok=True)
        args.clash_out.write_text(yaml_text, encoding="utf-8")
        print(f"Wrote validated Clash/Shadowrocket YAML config: {args.clash_out}")

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, AssertionError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
