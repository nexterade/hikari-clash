<div align="center">

<img src="docs/img/banner.png" alt="HIKARI /.CLASH — Offline Mihomo Config Toolkit" width="100%">

**Offline CLI toolkit to convert & generate Mihomo (Clash Meta) configs**
one template → ready for **Box for Root**, **Nikki**, and **OpenClash**

<sub>Formerly named *Hikari Subclash* / Hikari-SC.</sub>

[Bahasa Indonesia](README.md) · **English**

![Python](https://img.shields.io/badge/Python-3.8%2B-3776AB?logo=python&logoColor=white)
![Core](https://img.shields.io/badge/Core-Mihomo%20%E2%89%A5%201.19-7c3aed)
![Platform](https://img.shields.io/badge/Platform-Box%20%7C%20Nikki%20%7C%20OpenClash-ec4899)
![Mode](https://img.shields.io/badge/Mode-Offline%20%2F%20Termux-22c55e)

</div>

> **Language status:** the CLI main menu can be switched to English (menu `L`, or `HIKARI_LANG=en`); the other screens are being translated step by step and still show Indonesian until then. This README is complete in English; `docs/en/` has English versions of usage, OpenWrt, and FAQ, and the other pages under `docs/` are still in Indonesian. See [docs/language.md](docs/language.md).

---

## 📖 Table of Contents

- [Why Hikari?](#-why-hikari)
- [Features](#-features)
- [How It Works](#-how-it-works)
- [Installation](#-installation)
- [Folder Layout](#-folder-layout)
- [Usage](#-usage)
- [Hikari NetStat](#-hikari-netstat)
- [Documentation](#-documentation)
- [Roadmap](#-roadmap)
- [Disclaimer](#%EF%B8%8F-disclaimer)

---

## 🌐 Web version
Serve the repository root (GitHub Pages or `python3 -m http.server`) and open `web/`.

## 💡 Why Hikari?

Managing a Mihomo config across three platforms is a hassle: different ports, different paths, Android features (tun, per-app) clash with OpenWrt, and almost every converter needs the internet. Hikari /.CLASH solves that:

- **One neutral template**; the parts that differ per platform are injected automatically.
- **Offline**: paste links, get a config. No online subscription converter.
- **Built-in validator**: wrong group/rule/provider references are caught *before* the config is installed.

---

## ✨ Features

| | |
|---|---|
| 🔄 **Both directions** | `vless://` `vmess://` `trojan://` ⇄ Clash YAML. Supports WS, gRPC, HTTPUpgrade, H2, TLS, **Reality + flow/fingerprint**, ALPN, `allowInsecure`, IPv6 |
| 🎯 **Preview & edit** | Preview table, delete/add nodes, failed lines shown **with the reason** |
| 🧬 **De-duplication** | Duplicate node names automatically become `Name (2)`, `Name (3)` |
| 🌠 **Emoji per method** | Node emoji follows the method, not random: `Singapore` → `🌠 Singapore` (original), `🌌` (CloudFront), `🎬` bug-sni, `💭` bug-addr, … Editable in the menu |
| 🛠️ **Platform auto-patch** | Ports, DNS listen, `tun`, provider paths, controller, WIFI rules adjusted per platform |
| ✅ **Validator** | Checks groups/rules/providers, provider files, port conflicts, controller without secret, risky DNS, etc. |
| 🔌 **Offline mode** | Turns every `http` rule-provider into `file` (no GitHub updates) |
| 🧪 **Bug test / Custom** | In Convert Preview (`[U]`) & Regenerate: test **many SNI / Host / Address at once**, or **Lazy mode** (**Fast** main methods / **Full** all methods; enter only the bug, address/port/host/SNI are tried automatically; path bugs like `www.line.me/en` also get path swaps) and **Phantom** for PhantomNG (TCP/TLS, Mihomo, V2Ray/Xray modes); passing ones become variant nodes + `custom-*.yaml` & URI links. Includes a **recommendation** (best 1 per node), **bug history per operator** (flagged when it used to pass but now fails), and a `report.md` — see [bugtest](docs/bugtest.md) |
| ♻️ **Regenerate** | Change template/DNS/ISP profile and rebuild the config from saved nodes — **no need to paste URIs again** (`1 → 3`) |
| ➕ **Replace / Append** | Overwrite or add nodes to an existing provider |
| 🌐 **DNS menu** | Presets (Cloudflare+Google, Quad9, NextDNS, AdGuard, [BebasDNS](https://github.com/bebasid/bebasdns)) with **DoH / DoT / DoQ**, or **manual custom** (IP, DoH, DoH3, DoT, DoQ, UDP/TCP, `system`, `dhcp://`, `#proxy` suffix) per field — validated, with diff preview; template format & comments preserved |
| 📦 **Box Utilities** | Rooted Android + Box for Root: start / stop / restart, install generated output to `/data/adb/box/clash/` (with approval), switch the active config via `settings.ini`, view config, dashboard, logs, update — see [docs/box.md](docs/box.md) |
| 🧪 **Miscellaneous** | `.mrs` ⇄ `.yaml`/`.txt` rule-provider converter, config tester (+ `mihomo -t`), node tester (offline / via core), route tester, **sniffer only** (connection-sniffing config + inspector) — see [menu 5](docs/misc-tools.md) |
| 🪪 **User info** | Under the banner: IP (local + public), location, **WiFi/Data** network, **core status** (`Box Active` / `Nikki Active`), usage, core version, ping. IP masking for screenshots — see [usage](docs/en/usage.md#info-under-the-banner) |
| 📊 **NetStat** | **Standalone** traffic statistics collector: daily/weekly/monthly, WiFi vs Data, top apps, data plan quota — see [NetStat](#-hikari-netstat) |
| 🛡️ **Safe** | Automatic `.bak` backups, validated input, `PermissionError` handled, dashboard secret choice (default `hikari` / random) |

---

## 🧠 How It Works

```mermaid
flowchart LR
    A[URI link<br/>vless / vmess / trojan] --> B[hikari_converter.py]
    T[template/config_v2.2.yaml<br/>neutral template] --> B
    R[ruleset/] --> B
    B --> P{Choose platform}
    P --> X[📱 Box<br/>hasil/full_config_box/]
    P --> Y[🐧 Nikki<br/>hasil/full_config_nikki/]
    P --> Z[🐧 OpenClash<br/>hasil/full_config_openclash/]
    X --> V[✅ Validator]
    Y --> V
    Z --> V
```

Pipeline: `template → parse YAML → patch per platform → validate → write <operator>.yaml` (e.g. `xl.yaml`, `byu.yaml`); template v2.0+ writes a single `config.yaml` for all operators.

---

## 📦 Installation

**Termux (Android):**

1. Allow storage access (tap Allow in the popup):

```bash
termux-setup-storage
```

2. Install; HIKARI /.CLASH opens right away:

```bash
pkg update && pkg install python git -y
git clone https://github.com/nexterade/hikari-clash.git /storage/emulated/0/Project/hikari-clash
cd /storage/emulated/0/Project/hikari-clash
pip install -r requirements.txt
printf '#!/bin/sh\ncd /storage/emulated/0/Project/hikari-clash && exec python3 hikari_converter.py "$@"\n' > "$PREFIX/bin/hikari-clash"
chmod +x "$PREFIX/bin/hikari-clash"
hikari-clash
```

To open it again, type `hikari-clash` from any folder. Update: `git pull` in the project folder.

**Linux / OpenWrt / PC:**

```bash
git clone https://github.com/nexterade/hikari-clash.git
cd hikari-clash
pip install -r requirements.txt
python3 hikari_converter.py
```

> In Termux do not clone into `~` (you will hit `PermissionError`).

**OpenWrt (`.ipk` package):** one file for every opkg-based router. Build, then install: `python3 packaging/openwrt/build_ipk.py`, copy to the router (`scp -O`), `opkg install`, run `hikari-clash`. NetStat has its own `.ipk` (`build_netstat_ipk.py`, default `aarch64_generic`); build both if you want both. On OpenWrt the Box options are hidden. Full steps + methods A/B: [docs/en/openwrt.md](docs/en/openwrt.md).

Optional: `.mrs` conversion (menu 5 → 1) needs zstd. Python 3.14+ includes it; otherwise: `pkg install zstd` (Termux), `pip install zstandard`, or `opkg install libzstd zstd` (OpenWrt). Check in menu `5 → 5`.

---

## 📂 Folder Layout

```text
hikari-clash/
├── hikari_converter.py          # Main script (menus & generator)
├── i18n.py                      # CLI language (Indonesian / English)
├── sub2yaml.py                  # Subscription ➜ Clash YAML (free nodes)
├── bugtest.py                   # Bug test: SNI/Host/Address/Phantom candidates or Lazy mode ➜ TCP / Mihomo / V2Ray tests ➜ passing variants
├── VERSION  CHANGELOG.md        # App version (SemVer) & change history
├── CLAUDE.md                    # Working rules for Claude/contributors (semantic version bump required)
├── mrs_codec.py  nodetest.py  nodeclean.py  routetest.py  sniffer.py  httpcatch.py  banner.py  sysinfo.py   # menu 5 tools & helpers
├── template/                    # Master templates config_v*.yaml (+ sniffer_only.yaml)
├── ruleset/                     # Rulesets (REQUIRED): *.yaml & *.mrs
├── netstat/                     # Hikari NetStat: traffic statistics collector (standalone)
├── docs/                        # Full documentation + img/ (screenshots)
├── tests/                       # Automated tests: python3 -m unittest discover -s tests
└── hasil/                       # (automatic) generated output
```

The full tree with a description of each file is in [docs/structure.md](docs/structure.md).

---

## 🚀 Usage

```bash
cd /storage/emulated/0/Project/hikari-clash
python3 hikari_converter.py
```

```text
[1] Convert                 ← link ⇄ Clash YAML, regenerate from saved nodes, import free nodes (sub2yaml)
[2] Edit Configuration      ← ports & secret, switch template, DNS, node emoji
[3] Check Status            ← template, providers, finished configs
[4] Validate / Audit Config ← check the template for all three platforms
[5] Miscellaneous           ← .mrs converter, config / node / route testers, sniffer only
[6] Box Utilities           ← (root) start/stop/restart Box, install & switch config, dashboard, logs
[L] Bahasa / Language       ← switch the CLI language (Indonesian / English)
────────────────────────────
[Q] Exit
```

Quick flow: **paste links** → **preview** → choose **platform** (`B` Box · `N` Nikki · `O` OpenClash), provider, and **operator** (xl, axis, smartfren, telkomsel, byu, indosat, three, or your own name) → copy the output from `hasil/` to the device. Template v1.x: each operator has its own file (`xl.yaml`) and its own provider folder (`proxy/xl/`). Template v2.0: one `config.yaml` for all operators, the operator is chosen in the dashboard via **🪲 OPERATOR**; the operator you pick during Convert only decides the node folder (`proxy/xl/`), and other operators' output is never overwritten.

| Platform | Output folder | Copy to |
|---|---|---|
| 📱 Box | `hasil/full_config_box/` (everything) | `/data/adb/box/clash/` |
| 🐧 Nikki | `hasil/full_config_nikki/` | `<operator>.yaml` (v2.0: `config.yaml`) → `/etc/nikki/profiles/`; `proxy/` + `ruleset/` → `/etc/nikki/run/` |
| 🐧 OpenClash | `hasil/full_config_openclash/` | `<operator>.yaml` (v2.0: `config.yaml`) → `/etc/openclash/config/`; `proxy_provider/` + `rule_provider/` → `/etc/openclash/` |

Detailed steps for each menu: [docs/en/usage.md](docs/en/usage.md). Install details & per-platform output differences: [docs/platforms.md](docs/platforms.md).

---

## 📊 Hikari NetStat

A **standalone** Mihomo traffic statistics collector (folder [`netstat/`](netstat/)): **daily / weekly / monthly** usage, split into **WiFi vs mobile data**, plus top apps, groups, and exit routes (Direct / Proxy / Reject), live speed, and data plan quota monitoring. History is stored permanently in `stats.json`; the report is a lightweight web page at `http://127.0.0.1:9099/`. On OpenWrt the page becomes a Vantage-style router dashboard (interfaces, clients, CPU, memory, storage).

- **Does not need** the Hikari config, rulesets, or proxy folder. Only a reachable Mihomo external-controller, so it also works with your own configs.
- One static Go binary (arm64, no dependencies), starts automatically on every boot via `service.d`.
- Only *reads* `/connections`; never changes the config or core behavior.

```bash
cd netstat
sh install.sh                                    # rooted Android (Box for Root)
vi /data/adb/hikari-stats/stats.conf             # SECRET = controller secret (Hikari template default: hikari)
sh /data/adb/hikari-stats/stats-ctl.sh restart
```

Then open `http://127.0.0.1:9099/` in the phone browser. Configuration, how WiFi/Data classification works, the API, backup, and security: [docs/netstat.md](docs/netstat.md) (Indonesian). The NetStat page itself already has EN/ID.

---

## 📚 Documentation

The pages below are currently in Indonesian.

| Document | Contents |
|---|---|
| [docs/en/usage.md](docs/en/usage.md) | Convert, Regenerate, Clash ➜ URI flows, Edit Configuration (ports, template, DNS, emoji) |
| [docs/bugtest.md](docs/bugtest.md) | Bug test / Custom: many SNI · Host · Address at once, Lazy mode (all methods automatically), Phantom, TCP / Mihomo / V2Ray modes, output |
| [CHANGELOG.md](CHANGELOG.md) | Change history per app version (SemVer) |
| [docs/language.md](docs/language.md) | CLI language: how to switch, status, how to add texts |
| [docs/sub2yaml.md](docs/sub2yaml.md) | Free nodes: import into ☘️ FREE NODE and `sub2yaml.py` |
| [docs/misc-tools.md](docs/misc-tools.md) | Menu 5: `.mrs` converter, config / node / route testers |
| [docs/sniffer.md](docs/sniffer.md) | Sniffer Only: connection-sniffing config + inspector + HTTP path catcher (bug catcher) |
| [docs/box.md](docs/box.md) | Box Utilities (menu 6, root): start/stop/restart, install & switch config, dashboard, logs |
| [docs/platforms.md](docs/platforms.md) | Installing output into Box / Nikki / OpenClash, per-platform differences |
| [docs/template.md](docs/template.md) | Template contents, rule order, node groups, rulesets |
| [docs/template-changelog.md](docs/template-changelog.md) | Differences between template versions (v0.3 → v1.3) |
| [docs/netstat.md](docs/netstat.md) | Hikari NetStat: install, configuration, API, security |
| [docs/tips.md](docs/tips.md) | Tips & tricks, including DNS, secret, debugging |
| [docs/troubleshooting.md](docs/troubleshooting.md) | Symptom → cause → fix |
| [docs/en/faq.md](docs/en/faq.md) | Frequently asked questions |
| [docs/structure.md](docs/structure.md) | Full folder tree |
| [AUDIT.md](AUDIT.md) | Template comparison, audit findings, suggestions |

---

## 🗺️ Roadmap

- [x] Local config tester + `mihomo -t` (menu 5 → 2) · [ ] Automated tests with the real core in CI
- [x] English CLI main menu · [ ] Translate the remaining CLI texts and the other `docs/` pages (usage, OpenWrt, FAQ done)
- [ ] Platform overlays as files (`platforms/*.yaml`) instead of inside the code
- [ ] Protocols: `ss://`, `hy2://`, TUIC, `xhttp`
- [ ] Non-interactive mode (`--platform nikki --input nodes.txt --offline`)
- [ ] Subscription URL import + node filter/rename + per-country groups
- [ ] CDN mirror for rule-providers
- [ ] UDP-only GAMING rule, split per game

Details and reasoning are in the *Development Suggestions* section of [`AUDIT.md`](AUDIT.md).

---

## ⚠️ Disclaimer

This project is made to make managing personal configurations easier. Make sure your use complies with the laws and regulations in your region regarding proxy/VPN networks. The author is not responsible for misuse.

*Don't be stupid, use it wisely.* 🫰

<div align="center">

Hikari /.CLASH · Made with 🌸 for Box · Nikki · OpenClash

</div>
