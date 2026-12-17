# 🚀 Usage

> [← Back to README](../../README.en.md) · [Bahasa Indonesia](../usage.md)

```bash
cd /storage/emulated/0/Project/hikari-clash
python3 hikari_converter.py
```

Switch the CLI language with `L` in the main menu, or `HIKARI_LANG=en python3 hikari_converter.py` (see [language](../language.md)).

## Main menu

```text
[1] Convert                 ← link ⇄ Clash YAML, regenerate from saved nodes, import free nodes (sub2yaml)
[2] Edit Configuration      ← port & secret, change template, DNS, node emoji
[3] Check Status            ← template, providers, generated config
[4] Validate / Audit Config ← check the template for all three platforms
[5] Miscellaneous           ← .mrs converter, config / node / route testers, sniffer only, banner info
[6] Box Utilities           ← (root) start/stop/restart Box, install & switch config, dashboard, logs
────────────────────────────
[Q] Exit
```

## Info under the banner

The main menu shows a device info panel right under the banner; other screens use a single compact line.

```text
  IP       : 192.168.1.23 local  ·  36.71.12.34 public
  Location : Jakarta, ID · XL Axiata
  Network  : WiFi  (wlan0)
  Status   : Box Active
  Usage    : ↓ 1.2 GB  ↑ 340 MB  (today)
             Data 840 MB  ·  WiFi 1.4 GB  ·  left 12.3 GB
  Etc      : mihomo v1.19.2  ·  mode rule  ·  42 connections
             uptime 3 hr 12 min  ·  ping 87 ms
```

| Row | Source | Notes |
|---|---|---|
| **IP** | Local IP from the active interface; public IP from `ipwho.is` (fallback `ipinfo.io`) | When Box is active, the public IP is the **exit** IP (the node), not the operator IP |
| **Location** | Same lookup (city, country, ISP) | Needs internet |
| **Network** | Interface name: `wlan*` → WiFi, `rmnet*`/`ccmni*` → Data, `eth*`/`br-*` → LAN | Mobile operator from `getprop`. **Dual-SIM** phones list every SIM (`XL Axiata / by.U`) because non-root Android does not say which SIM carries data; confirm with the **Operator** setting |
| **Status** | Mihomo `external-controller`: `Box Active` / `Nikki Active` / `OpenClash Active`, or `... Inactive` | Checks `127.0.0.1:9090` first, then a router at the gateway `:9090` (Termux on the phone + Nikki on the router). The secret is tried automatically from the template. Controller + secret from the latest generated config and from Live Inspector (during the session) are tried too |
| **Usage** | [NetStat](../netstat.md) (today, WiFi vs Data, remaining quota) → if not running: core session total → interface counters since boot | The source is always written in parentheses |
| **Etc** | Core version, mode, connection count, device uptime, ping to `cp.cloudflare.com` | Rows without data are skipped |

**Settings**: `Miscellaneous → [7] Info Banner` (saved in `settings.json`, key `info`):

- **Display** `full` / `compact` / `off`. This is an upper limit: `compact` makes even the main menu one line.
- **IP masking**: `36.71.12.34` → `36.71.x.x`, location country only. Use it before screenshots.
- **Public IP + location**: turn it off if you do not want the script to contact lookup services (the only outbound call of this feature).
- **Operator**: enter the operator name (e.g. `by.U`) if the phone is dual SIM and auto-detection shows the wrong SIM.
- **Platform** (`auto` / `box` / `nikki` / `openclash`), **controller address** (e.g. `192.168.1.1:9090`), and **secret**: fill these in if auto-detection is wrong.

Equivalent env vars (override the file): `HIKARI_INFO`, `HIKARI_INFO_MASK=1`, `HIKARI_INFO_LOOKUP=0`, `HIKARI_PLATFORM`, `HIKARI_API`, `HIKARI_SECRET`, `HIKARI_STATS`, `HIKARI_OPERATOR`.

Notes: the info is off automatically when the output is not a terminal (pipe/tests), data is cached for a few seconds so the menu stays fast, and the script **never calls `su`**. If the public IP lookup fails, that row shows `-` without delaying the menu by more than a few seconds.

## Convert flow (URI ➜ Clash)

1. **Paste** links (`vless://` / `vmess://` / `trojan://`), one per line. Press Enter twice to finish.
   No need to paste again: at the same prompt you can type
   - `last` (`terakhir`) — use the last paste;
   - `history` (`riwayat`) — choose from the last 20 pastes (saved automatically in `hasil/uri-history/*.txt`);
   - a `.txt` file path — one link per line, blank lines and `#comments` ignored, base64 subscription content also works (max 5 MB).
   All of these can be combined with pasted links, and also apply to the `[T]` add node action. `cancel` (`batal`) cancels the input.
2. **Preview**: see the node list. Actions: `[T]` add · `[H]` delete (e.g. `1,3`) · `[U]` **bug test / custom SNI·Host·Address** (many at once, TCP/Mihomo/V2Ray modes; see [bugtest.md](../bugtest.md)) · `[L]` continue · `[B]` cancel.
   Failed lines are shown with the reason (empty UUID, unsupported transport, etc). Variants that pass the test appear as `VARIAN` rows and are processed on `[L]`.
3. **Pick the platform**: `B` Box · `N` Nikki · `O` OpenClash.
4. **Pick the provider**: `active.yaml` or `trial.yaml`.
5. **Operator / ISP**: pick `[1]` xl · `[2]` axis · `[3]` smartfren · `[4]` telkomsel · `[5]` byu · `[6]` indosat · `[7]` three, or `[8]` type your own. The operator decides the provider file and folder names:
   - config → `hasil/full_config_<platform>/<operator>.yaml` (e.g. `xl.yaml`, `byu.yaml`), **not** `config.yaml`, so each generate does not overwrite the previous one;
   - node provider → `proxy/<operator>/active.yaml` (OpenClash: `proxy_provider/<operator>/`), and the path inside the config follows automatically (`/proxy/xl/`, `/proxy/axis/`, `/proxy/smartfren/`, `/proxy/telkomsel/`, `/proxy/byu/`, `/proxy/indosat/`, `/proxy/three/`);
   - Enter = the last operator used (saved in `settings.json`); none yet → required;
   - `xl` automatically installs the XL ISP DNS (Nikki/OpenClash); other operators have no ISP DNS.
   - **Template v2.0** (one config for all operators): the result is a single `config.yaml`; the operator only decides the node folder (`proxy/<operator>/`), the operator choice is limited to the list in the template (no custom name), and the ISP DNS profile does not follow the operator (set it through the DNS menu).
   If `<operator>/<provider>` already holds nodes, pick **Replace** or **Append**. `free.yaml` and `subs.yaml` stay shared in `proxy/` (not per operator).
6. **Rule-provider mode**: follow the template (auto-update from GitHub) or **Offline** (local files only).
7. **Dashboard secret**: `[1]` follow the template (default: `hikari`) or `[2]` random.
8. Done. The script shows where the output is, the validation result, and the secret used.

> **Invalid input is rejected.** Every choice in this flow is validated: an answer outside the options (e.g. `x`, `g`) shows a message and asks again, instead of being silently treated as Enter/default. Enter only counts at prompts that show `Enter=...`.

## Regenerate from saved nodes

Menu `1 → 3`. You changed the template, DNS, ISP profile, emoji, or secret and want a new config **without pasting URIs again**? The script reads nodes from `hasil/full_config_*/proxy*/<operator>/active.yaml` and `trial.yaml` (also the old layout `proxy/active.yaml`), then rebuilds `<operator>.yaml` + rulesets from the active template.

- **`[1]…[n]`**: pick one source (e.g. `nikki/xl/active.yaml`, with node count & modified time). The operator comes from the source folder (Enter), or pick another operator to copy the nodes there. Enter = stay on the same platform/provider, so the node file is **not** asked replace/append. Pick another platform to copy the nodes there (node format is the same on every platform).
- **`[A]`**: rebuild all sources at once with the default choices: rule-provider & secret follow the template, operator from each source folder.
- Node names are used as they are; only nodes that do **not** yet start with an emoji (e.g. new variants from the bug test) get an emoji for their method. Nodes in other providers are not touched.
- After picking a single source there is a **`[U]` Bug test / custom** action (SNI · Host · Address) before `[L]` Continue. Passing variants are added (or replace the original node) and then written to the provider. See [bugtest.md](../bugtest.md).

## Box Utilities

Main menu `6` (rooted Android + Box for Root): start/stop/restart, install generated output to `/data/adb/box/clash/`, switch the active config, view/list configs, dashboard, logs, update. Every change asks for approval. Details: [box.md](../box.md).

## Free nodes (☘️ FREE NODE)

Menu `1 → 4` fills `proxy/free.yaml`, the `📄 Free` provider used by the **☘️ FREE NODE** group, from `sub2yaml` output. Full steps and `sub2yaml.py` options: [sub2yaml.md](../sub2yaml.md).

## Convert Clash ➜ URI

Menu `1 → 2`: paste YAML, or pick a generated provider file. The result can be saved to `hasil/URI_<date>.txt`.

## Edit Configuration

- **Port & Secret**: type `random` (`acak`) at Secret to generate one. Ports are validated 1–65535.
- **Change Template**: pick from the existing `template/config_v*.yaml`, or your own file path (validated before use).
- **DNS & Nameserver** (`2 → 3`): shows each field with its type (`[DoH]`, `[DoT]`, `[UDP]`, …), then:
  - **Presets**, in this order: **BebasDNS (default)**, Cloudflare+Google, Quad9, NextDNS, AdGuard. Pick a provider + protocol (DoH/DoT/DoQ; DoQ only for providers that offer it). **BebasDNS** has 4 variants: Default, Security (anti-malware), Unfiltered, Family. Only DoH/DoT, and since BebasDNS has no public plain IP, the IP fields are filled with 1.1.1.1 & 8.8.8.8. Choosing BebasDNS sets `nameserver` = BebasDNS and `fallback` = Cloudflare + Google automatically. `nameserver`/`fallback` get encrypted addresses, while `default-`/`proxy-server-`/`direct-nameserver` get plain IPs from the same provider.
  - **Custom manual**: pick the target fields (several allowed, e.g. `1,3`), then type free-format entries, one per line or comma-separated. Examples: `1.1.1.1`, `8.8.8.8:53`, `https://dns.google/dns-query`, `tls://1.1.1.1`, `quic://dns.adguard-dns.com`, `tcp://1.1.1.1`, `system`, `dhcp://wlan0`, `https://1.1.1.1/dns-query#GroupName`. **Replace** or **Append** mode.
  - **Restore to master**: copy the DNS values from the latest master template.
  - **ISP profile**: see [DNS leak & XL Axiata provider](../tips.md) (Indonesian).
  - **Anti-Block mode** (`2 → 3 → 5`): turns `nameserver`, `fallback`, `proxy-server-nameserver`, `direct-nameserver` into IP-based DoH (Cloudflare/Google), so no plain port-53 DNS query can be hijacked by the ISP. Option `[2]` leaves `proxy-server-nameserver` as it is (if nodes time out). Idempotent: if already the same, nothing changes.
  - Per-field rules: `default-nameserver` **must be an IP** (rejected otherwise); `nameserver`/`fallback` warn if unencrypted; `proxy-server-nameserver` warns if everything is encrypted. There is always a `-`/`+` preview and a confirmation before writing, plus a `.bak` backup.
- **Node Emoji**: the emoji **follows the node method** (not random). `[E]` change the emoji for one method (number + new emoji), `[T]` turn on/off, `[R]` reset to defaults. Saved in `emoji.json` (`{"enabled": true, "methods": {...}}`; the old `emojis: [...]` format is ignored with a warning).

  | Emoji | Method | Emoji | Method |
  |---|---|---|---|
  | 🌠 | original node, no custom | 🏙️ | `wildcard` |
  | 🌌 | original CloudFront node, no custom | 🌇 | `wildcard-sni` (also used by `wildcard-ip`) |
  | 🎬 | `bug-sni` | 🌁 | `host-bug` |
  | 💭 | `bug-addr` | 🌃 | `host-bug-sni` |
  | 🐬 | `ip-edge` | 🧸 | `ganti-path` (every `path-*`) |
  | ☕ | `sni-ip` (also `host-ip`) | 🏞️ | `bug-addr-sni` |
  | 🏖️ | `ip-bug-sni` | | |

  The method is read from the tag in the node name produced by the bug test (`Name [bug-sni:instagram.com:443]`). CloudFront nodes are recognized by `*.cloudfront.net` in server/SNI/Host or a name containing "cloudfront". `http-*` variants follow their parent method; the tags `[port:…]`, `[alpn:…]`, `[fp:…]`, `[combo]` are still treated as the original node.
