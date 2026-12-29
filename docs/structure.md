# 📂 Struktur Folder

> [← Kembali ke README](../README.md) · [Dokumentasi lainnya](../README.md#-dokumentasi)

```text
hikari-clash/
├── hikari_converter.py          # Script utama (menu & generator)
├── banner.py                    # Banner Hikari /.CLASH (+ info pengguna di bawahnya bila diminta)
├── i18n.py                      # Bahasa CLI id/en: t("kunci"), pilihan di settings.json / HIKARI_LANG (docs/language.md)
├── netstat_install.py           # Menu Misc > Install NetStat: deteksi arsitektur, cari .ipk/binary, perintah pasang & kontrol (docs/misc-tools.md)
├── sysinfo.py                   # Info di bawah banner: IP, lokasi, WiFi/Data, status Box/Nikki, usage (docs/usage.md)
├── VERSION                      # Versi aplikasi (SemVer, satu baris) — terpisah dari versi template
├── CHANGELOG.md                 # Riwayat perubahan per versi aplikasi
├── CLAUDE.md                    # Aturan kerja untuk Claude/kontributor (termasuk version bump semantik)
├── mrs_codec.py                 # Codec rule-set .mrs ⇄ .yaml/.txt   (menu 5)
├── sub2yaml.py                  # Subscription (base64) ➜ YAML Clash, dites & diurut; hasilnya diimpor ke ☘️ FREE NODE (menu 1 → 4)
├── src/                         # Sumber subscription untuk sub2yaml: barry-far.txt, 0xRadikal.txt, roosterkid.txt (update lewat menu [8] sub2yaml)
├── bin/                         # (otomatis, tidak di-commit) core mihomo hasil unduh sub2yaml; di /sdcard dipasang di ~/.hikari-clash/bin
├── bugtest.py                   # Uji Bug / Custom: tes banyak SNI·Host·Address, Phantom, mode Lazy (TCP/Mihomo/V2Ray)   (menu 1 → [U])
├── nodetest.py                  # Tester node proxy                  (menu 5)
├── nodeclean.py                 # Pembersih node (dedupe, karantina)   (menu 5 → 8)
├── routetest.py                 # Tester route domain/IP             (menu 5)
├── boxutil.py                   # Logika Box Utilities: service, pasang/ganti config, dashboard lewat su   (menu 6)
├── sniffer.py                   # Inspector koneksi (Sniffer Only)   (menu 5)
├── httpcatch.py                 # Penangkap path HTTP ("bug catcher"): proxy lokal, catat path/redirect/status   (menu 5 → 5 → 4)
├── template/
│   ├── sniffer_only.yaml        # Config pengintai: tanpa node, semua DIRECT (bukan template konversi; tidak ikut glob config_v*.yaml)
│   ├── config_v2.1.yaml         # Template master terbaru (satu config semua operator; auto mode lebih ringan)
│   ├── config_v2.0.yaml         # Template master lama (satu config semua operator; dibiarkan utuh)
│   ├── config_v1.3.yaml         # Template master lama (💫 FALLBACK, 🗃️ UPDATER; dibiarkan utuh)
│   ├── config_v1.2.yaml         # Template master lama (dibiarkan utuh)
│   ├── config_v1.1.yaml         # Template master lama (dibiarkan utuh)
│   ├── config_v1.0.yaml         # Template master lama (dibiarkan utuh)
│   ├── config_v0.9.yaml         # Template master lama (dibiarkan utuh)
│   ├── config_v0.8.yaml         # Template master lama (dibiarkan utuh)
│   ├── config_v0.7.yaml         # Template master lama (dibiarkan utuh)
│   ├── config_v0.6.yaml         # Template master lama (dibiarkan utuh)
│   ├── config_v0.5.yaml         # Template master lama (dibiarkan utuh)
│   ├── config_v0.4.yaml         # Template master lama (dibiarkan utuh)
│   ├── config_v0.3.yaml         # Template master lama (dibiarkan utuh)
│   └── template.yaml            # (otomatis) salinan kerja, dibuat saat kamu edit lewat menu
├── subscription.yaml            # Node gratis (100 node, dibuat sub2yaml.py) — URL raw-nya dipakai provider 📑 Keyring
├── emoji.json                   # Emoji nama node per metode ({"enabled", "methods"}; edit lewat menu atau langsung di file)
├── settings.json                # (otomatis, tidak di-commit) pengaturan pengguna: profil ISP, operator terakhir
├── ruleset/                     # Ruleset (WAJIB): *.yaml & *.mrs
├── archive/                     # Template lama v0.1/v0.2 + port-games versi penuh
├── tests/                       # Tes otomatis: python3 -m unittest discover -s tests
├── packaging/openwrt/build_ipk.py  # Pembuat paket OpenWrt .ipk (arsitektur all; docs/openwrt.md)
├── packaging/openwrt/build_netstat_ipk.py  # Paket .ipk NetStat per arsitektur (default aarch64_generic; openwrt.md D)
├── netstat/                     # Hikari NetStat: collector statistik trafik, standalone (docs/netstat.md); system.go = dasbor OpenWrt, ui/index.html = halaman
│   ├── bin/hikari-stats         #   binary arm64
│   ├── src/                     #   kode Go + ui/index.html + tes
│   ├── install.sh  stats-ctl.sh  stats.conf.example  build.sh
├── docs/                        # Dokumentasi lengkap (usage, faq, tips, …)
│   ├── en/                      #   Versi English: usage, openwrt, faq (docs/language.md)
│   └── img/                     #   Banner + screenshot untuk README
├── AUDIT.md                     # Perbandingan template, temuan audit, saran
└── hasil/                       # (otomatis) hasil generate; uri-history/ = riwayat paste URI
    ├── full_config_<platform>/  # box / nikki / openclash: <operator>.yaml (xl.yaml, byu.yaml, …), proxy/<operator>/active.yaml + trial.yaml, proxy/free.yaml + subs.yaml, ruleset/
    ├── sniffer/                 # config sniffer: <platform>/sniffer-<nama>.yaml (atau config.yaml); hasil: <nama>_<tanggal>_<jam>.csv/.json/.md, <nama>_path_….jsonl/.md
    ├── bugprofile/<operator>.json   # passed bug values per operator (+ <operator>.stats.json: test statistics)
    ├── bugtest/<tanggal_jam>/   # hasil Uji Bug: custom-*.yaml (termasuk custom-lazy / custom-phantom), bug-ok.yaml, bug-ok-uri.txt, bug-ok-phantom-uri.txt, bug-best.yaml, report.md
    └── rules/                   # hasil Rule-Provider Converter (menu 5)
```

Template yang dipakai: **`template/template.yaml`** bila ada, kalau tidak **`template/config_v*.yaml` terbaru**. Edit lewat menu selalu mengubah `template/template.yaml`; template master tidak pernah disentuh. Template baru ditambahkan sebagai file baru (`config_v0.5.yaml`, dst.), versi lama tidak ditimpa.

> Upgrade dari layout lama? Saat dijalankan, script otomatis memindahkan `Hasil/` → `hasil/` dan `template.yaml` (root) → `template/template.yaml`.
