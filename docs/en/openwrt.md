# 🐧 Hikari-clash on OpenWrt

> [← Back to README](../../README.en.md) · [Bahasa Indonesia](../openwrt.md)

Nikki and OpenClash run on OpenWrt, so the generator can be used directly on the router over SSH or LuCI → Services → Terminal (ttyd). There are three ways to install; pick one.

| | Method | Good for |
|---|---|---|
| **A** | Generate on phone/PC, send the result to the router (`scp`) | Small routers, no wish to install Python |
| **B** | `git clone` on the router | Always `git pull` the latest version |
| **C** | **`.ipk`** package via `opkg` | Clean install/remove, one file, no git |

## A. Generate on phone/PC, then send

```sh
# from the hikari-clash folder on the phone/PC (template v2.x: one config.yaml for all operators)
scp -O hasil/full_config_nikki/config.yaml root@192.168.1.1:/etc/nikki/profiles/
scp -O -r hasil/full_config_nikki/proxy/xl root@192.168.1.1:/etc/nikki/run/proxy/
scp -O -r hasil/full_config_nikki/ruleset root@192.168.1.1:/etc/nikki/run/      # only needed once at the start
```

OpenClash: `config.yaml` → `/etc/openclash/config/`; `proxy_provider/<operator>/` and `rule_provider/` → `/etc/openclash/`.

- Use `scp -O`: recent OpenSSH uses SFTP, while OpenWrt's stock dropbear has no sftp-server.
- **Do not copy the whole `proxy/` folder.** Other operator folders and `subs.yaml` contain empty files and would overwrite nodes already on the router. Copy only the operator folder that changed.

## B. `git clone` on the router

```sh
opkg update
opkg install python3 python3-yaml git git-http
git clone --depth 1 https://github.com/nexterade/hikari-clash.git /mnt/sda1/hikari-clash
cd /mnt/sda1/hikari-clash && python3 hikari_converter.py
```

## C. `.ipk` package

One file with architecture `all` (pure Python code), so it suits every OpenWrt router that uses **opkg** (OpenWrt 24.10 and older). It contains the code, templates, and rulesets (about 6 MB installed); `tests/`, `docs/`, `netstat/`, and icons are not included.

**1. Build** (on phone/PC/router, only Python 3 needed; no OpenWrt SDK):

```sh
python3 packaging/openwrt/build_ipk.py          # -> hasil/ipk/hikari-clash_<version>-1_all.ipk
```

**2. Install** on the router:

```sh
scp -O hasil/ipk/hikari-clash_*_all.ipk root@192.168.1.1:/tmp/
ssh root@192.168.1.1 'opkg update && opkg install /tmp/hikari-clash_*_all.ipk'
hikari-clash                                    # run from anywhere
```

`opkg` pulls in `python3` and `python3-yaml` automatically. Optional: `opkg install python3-openssl ca-bundle` (HTTPS), `libzstd zstd` (`.mrs` conversion).

**Location & data**
- Code in `/usr/lib/hikari-clash/`, command in `/usr/bin/hikari-clash`.
- Generated output, `settings.json`, and `template/template.yaml` are created in the same folder (`/usr/lib/hikari-clash/hasil/` etc.). Small router flash? Move them to USB: `mkdir -p /mnt/sda1/hikari-hasil && ln -s /mnt/sda1/hikari-hasil /usr/lib/hikari-clash/hasil`.
- `emoji.json` is registered as a conffile: if you edit it, `opkg upgrade` does not overwrite it.
- **Update:** build a new ipk (bump the revision with `--revision 2` if the version is the same), then `opkg install` again. **Remove:** `opkg remove hikari-clash` (the `hasil/` folder and `settings.json` stay; delete them by hand for a clean slate).
- A firmware upgrade (sysupgrade) that does not keep packages wipes this; install again.

> Not tested on a real router: the package format follows OpenWrt's `ipkg-build` and passes the structure tests, but the first `opkg install` happens on your device. If it fails, send the error message. OpenWrt 25.12 and newer use `apk` (`.apk` format), not `.ipk`; not supported yet.

## Notes

- On OpenWrt (detected from `/etc/openwrt_release`) the **Box** options are hidden: menu 6 Box Utilities is not shown, and the platform choice is only Nikki and OpenClash (Enter = Nikki, or OpenClash if it is the only one installed). On Termux/Android nothing changes.
- The NetStat package is separate: see section D.
- The CLI language can be switched with `L` in the main menu or `HIKARI_LANG=en hikari-clash` (see [language](../language.md)).

## D. NetStat (`hikari-netstat`, `.ipk`)

Mihomo traffic statistics collector as a procd service. A static Go binary, so it is **per architecture**. Check yours with `opkg print-architecture` (NEXTER example: `aarch64_generic`). The binary shipped in the repo is arm64, so the default package suits `aarch64_*` routers.

```sh
python3 packaging/openwrt/build_netstat_ipk.py                       # -> hasil/ipk/hikari-netstat_<version>-1_aarch64_generic.ipk
scp -O hasil/ipk/hikari-netstat_*_aarch64_generic.ipk root@192.168.1.1:/tmp/
ssh root@192.168.1.1 'opkg install /tmp/hikari-netstat_*_aarch64_generic.ipk'
```

- **Other architectures:** build the binary first (`GOARCH=...` in `netstat/build.sh`), then `build_netstat_ipk.py --arch <opkg architecture> --binary <file>`. If your architecture is `aarch64_cortex-a53` and opkg refuses, build with `--arch aarch64_cortex-a53`.
- **Autostart:** `/etc/init.d/hikari-stats` (procd, restarts automatically if it dies). Commands: `/etc/init.d/hikari-stats start|stop|restart|status`, logs via `logread -e hikari-stats`.
- **Config:** `/etc/hikari-stats/stats.conf` (mode 600, not overwritten on upgrade). An empty `SECRET` means it is **automatically** read from the running core's config (`/etc/nikki/run/config.yaml` or `/etc/openclash/config.yaml`). This matters on Nikki: Nikki's Mixin (LuCI > Nikki > Mixin Config > API Secret) overrides the `secret:` from the profile config, so `secret: hikari` in the generated `config.yaml` is not necessarily what the core uses. Fill `SECRET` by hand only if detection does not match, then `restart`.
- **Report through LuCI:** open **Services > Hikari NetStat** (`http://<router-IP>/cgi-bin/luci/admin/services/hikari-netstat`), no terminal needed. The page embeds the NetStat report and offers a new-tab link. Reload LuCI after `opkg install` if the menu does not show. If LuCI is opened over HTTPS, the browser blocks the embedded view (NetStat is HTTP only), so use the new-tab link.
- **Address & port:** an empty `LISTEN` (default) = router LAN IP + port **9199** (e.g. `192.168.3.1:9199`), not 9099, to avoid clashing with the Android/Box NetStat on the phone (if 9099 opens in the phone browser, that is the phone's NetStat: it has `com.android.*` package names and WiFi/Data). **The NetStat page has no login**: anyone on the LAN who opens `http://<router-IP>:9199/` can see usage history and change limits/import data. OpenWrt's default firewall rejects access from the WAN side. Want it closed? `LISTEN="127.0.0.1:9199"` (reach it with `ssh -L 9199:127.0.0.1:9199 root@router`; the LuCI menu cannot show it). **Upgrading from 0.21.0 or older:** the old `stats.conf` is not overwritten, so set `SECRET=""` and `LISTEN=""` then `/etc/init.d/hikari-stats restart`.
- **Data & flash:** stored in `/etc/hikari-stats/stats.json` and written every `FLUSH` (default 10 minutes, not 30 seconds as on Android). A sudden reboot can lose up to that long. Small flash or want more safety: `DATA="/mnt/sda1/hikari-stats/stats.json"`.
- **WiFi vs Data** is meaningless on a router (every LAN client has a 192.168.x.x IP). On OpenWrt the page shows a router dashboard instead (interfaces such as `usb0`/`eth1`, top clients, system); see [netstat](../netstat.md) (Indonesian).
- **Remove:** `opkg remove hikari-netstat` (config and data stay).

> Not tested on a real router: package structure, the init script (syntax check only), and config pass the tests, but `opkg install` and the first procd start happen on your device. If the service does not come up, send the output of `logread -e hikari-stats`.
