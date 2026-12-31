# Changelog

Versi aplikasi mengikuti [Semantic Versioning](https://semver.org/lang/id/); aturan bump ada di [CLAUDE.md](CLAUDE.md).
Entri dari 0.32.1 ditulis dalam bahasa Inggris; entri sebelumnya tetap dalam bahasa Indonesia.
Penomoran template (`config_v*.yaml`) terpisah — lihat [docs/template-changelog.md](docs/template-changelog.md).

## [0.39.0] - 2027-01-01

### Changed
- Web: dark neuro noise theme (WebGL shader, follows touch and scroll) replaces the starfield and scenery. A dark gradient is shown without WebGL.

## [0.38.0] - 2026-12-31

### Added
- Web: ZIP download, advanced options, lean/merged/full proxy providers and remote/bundled/removed rule providers.

### Changed
- Web: starfield background replaces the matrix rain; the carousel arrow buttons are gone.

## [0.37.0] - 2026-12-31

### Added
- Web: engine loading percentage, terminal-style redesign, animated background, diagonal menu, marquee, "How it works" carousel, YAML highlighting and a wrap toggle. Motion is reduced when the system asks for it.

## [0.36.0] - 2026-12-31

### Added
- **Web version** (`web/`): convert vless, vmess and trojan links into a config for Box, Nikki or OpenClash in the browser, using the CLI engine, with optional SNI and WS Host override.

## [0.35.0] - 2026-12-31

### Fixed
- **Mihomo warned "It is recommended to use HTTPS" on start:** new template v2.2 uses HTTPS for every group and provider health-check URL. Switch your working template (menu `2 → 2`), regenerate (`1 → 3`) and reinstall.

## [0.34.0] - 2026-12-29

### Added
- **Node Cleanup detects likely expired accounts:** when every variant of an account fails, you can remove the account together with all its variants (moved to `dead.yaml`, not permanently deleted). The default removes nothing.
- **Node Cleanup offers to install to Box** (root) after the test (Y/n).

### Changed
- **Node Cleanup tests with a real Mihomo URL-test** instead of DNS/TCP/TLS only, which could pass an expired account. Failures are retried once. Without a core the old test is available on request.
- The "Are you on this SIM/network?" question now defaults to yes.
- **Bug history (`hasil/bugprofile/<operator>.json`)** now lists only the values that passed (SNI, host, address, edge IP, ...). Test statistics moved to `<operator>.stats.json`. An old file is converted on the next save and kept as `.bak`.

### Fixed
- **Inspector with the path catcher produced thousands of connections:** the catcher's own traffic was sent back to the catcher. Generated sniffer configs now exclude Termux and Python; **regenerate and reinstall your sniffer config.** The catcher also refuses runaway connections and reports the loop.
- **`ValueError: filedescriptor out of range in select()`** in the path catcher.

## [0.33.0] - 2026-12-17

### Added
- **NetStat on OpenWrt, per-interface usage:** a new "Interfaces" list (usb0, br-lan, eth0, nikki, ...) shows daily, weekly and monthly traffic, with download/upload in the detail view. It is counted from `/proc/net/dev` every 3 seconds, so it keeps working while Mihomo is stopped.
- **Uninstall** in Miscellaneous > Install NetStat. OpenWrt runs `opkg remove hikari-netstat`; Android stops the service and removes its files. `stats.conf` and `stats.json` are kept, and the confirmation defaults to "no".

### Changed
- **More accurate "All time" numbers and ranks:** each period now keeps more of its biggest entries (apps and clients 20, routes 12, interfaces 16, exit paths 8, chains 20, up from 8). The page still lists the top 8; the detail view uses the full list.

### Notes
- Interface data starts accumulating once this version runs; earlier periods have none. `br-lan` includes the traffic of its member ports, so do not add it to `eth0`.

## [0.32.1] - 2026-12-17

### Changed
- **Changelog language:** `CHANGELOG.md` entries are now written in English, starting with this one. Older entries (up to 0.32.0) stay in Indonesian. Section headings are `Added` / `Changed` / `Fixed` / `Removed`; the version test accepts both the English and the old Indonesian headings.
- `CLAUDE.md` documents the new changelog rule. Documentation and CLI messages remain Indonesian, with English available through the CLI language switch.

## [0.32.0] - 2026-12-17

### Ditambahkan
- **NetStat, rincian route dan exit path:** mengetuk route (Top routes) atau exit path (Direct/Proxy/Reject/DNS) kini menampilkan **5 chain outbound teratas**, lengkap seperti dashboard Mihomo (`group → ... → node`), dengan pemakaian dan porsi tiap chain. Berlaku di Android dan OpenWrt.
- Collector mencatat dimensi baru `chain` (jalur outbound lengkap per koneksi). Tiap periode menyimpan 20 chain terbesar.

### Catatan
- Data chain baru terkumpul sejak versi ini jalan; periode sebelumnya menampilkan pesan "belum ada data chain". Data lama tetap terbaca, dan ekspor/impor tetap kompatibel.

## [0.31.0] - 2026-12-17

### Diperbaiki
- **`SyntaxError` di Python 3.11** (OpenWrt 24.10 memakai 3.11): dua baris di menu Rule-Provider Converter memakai f-string bersarang yang hanya valid di Python 3.12+, sehingga `hikari-clash` gagal start di router dengan pesan `f-string: unmatched '('`. Bug ini masuk sejak 0.25.0. Seluruh modul kini dites kompilasi di Python lama (`tests/test_py_compat.py`).

### Diubah
- **NetStat, tabel pemakaian (harian/mingguan/bulanan):** default hanya menampilkan 7 periode terbaru, dengan tombol "Tampilkan N lagi" / "Ringkas" supaya halaman tidak panjang. Jika periode yang dipilih lebih lama dari 7 baris, tabel otomatis terbuka. Berlaku di Android dan OpenWrt.

## [0.30.0] - 2026-12-17

### Ditambahkan
- **Menu baru Miscellaneous > [9] Install NetStat:** memasang Hikari NetStat otomatis sesuai arsitektur perangkat, dengan aksi Install, Status, Start, Restart, dan Stop.
  - **OpenWrt:** arsitektur dibaca dari `opkg print-architecture`, lalu paket `hikari-netstat_*.ipk` yang cocok dicari dan dipasang lewat `opkg`. Kalau paketnya belum ada dan repo lengkap, paket dibangun dulu. Kontrol lewat `/etc/init.d/hikari-stats`.
  - **Android (root):** menjalankan `netstat/install.sh` lewat `su`, kontrol lewat `stats-ctl.sh`. Binary bawaan hanya arm64.
  - Perintah yang akan dijalankan selalu ditampilkan dan meminta persetujuan (kecuali Status).
- Modul `netstat_install.py` (ikut paket `.ipk` hikari-clash) dan tes `tests/test_netstat_install.py`.

## [0.29.0] - 2026-12-17

### Ditambahkan
- **NetStat Android (Box), rincian app:** mengetuk app kini membuka tabel total pemakaian (hari ini, minggu ini, bulan ini, keseluruhan; porsi dan peringkat), pembagian WiFi/Seluler, serta perbandingan dengan app lain per periode, sama seperti rincian klien di OpenWrt.
- **Favicon** untuk halaman NetStat (inline, jadi tidak ada file tambahan).

### Diubah
- **NetStat OpenWrt:** bagian "Rincian per periode" (tab, ringkasan, tabel/grafik, daftar teratas, kartu) dipindah ke atas kartu "Semuanya sehat". Dasbor router mengikuti di bawahnya.
- **Nama tampilan** NetStat jadi **HIKARI ./NETSTAT** (judul tab dan header, Android dan OpenWrt). Nama menu LuCI, paket, dan service tidak berubah.

## [0.28.0] - 2026-12-17

### Ditambahkan
- **NetStat OpenWrt, rincian klien:** mengetuk klien kini membuka tabel total pemakaian (hari ini, minggu ini, bulan ini, keseluruhan) lengkap dengan porsi dan peringkat, plus tabel perbandingan dengan klien lain per periode (pemakaian, porsi, selisih, dan rata-rata klien lain). Klien yang belum punya pemakaian hari ini juga bisa diketuk. Dari tabel perbandingan, ketuk klien lain untuk berpindah.

### Catatan
- Tiap periode hanya menyimpan 8 klien teratas, jadi angka "Keseluruhan" dan peringkat adalah perkiraan. Tampilan Android (Box) tidak berubah.

## [0.27.1] - 2026-12-17

### Ditambahkan
- **Dokumen English** di `docs/en/`: `usage.md`, `openwrt.md`, dan `faq.md`. Tiap file punya tautan ke versi Indonesia, dan sebaliknya. `README.en.md` kini menaut ke versi English tersebut.

## [0.27.0] - 2026-12-16

### Diubah
- **Bahasa English tahap 3b:** layar **Uji Bug** (pilih node, field, mode, Lazy, hasil, perubahan), **Route Tester**, layar dalam **Sniffer** (generate, inspector, update CIDR, penangkap path), pilihan DNS operator, dan catatan config sniffer kini mengikuti pilihan bahasa.
- `cancel` diterima selain `batal` di input daftar baris dan prompt Uji Bug.
- Teks yang dihasilkan modul `bugtest.py` (alasan varian, laporan `.md`/`.txt`), status hasil tes node, pesan validator, label preset DNS, dan `docs/*.md` masih Indonesia.

## [0.26.0] - 2026-12-16

### Diubah
- **Bahasa English tahap 3a:** **Validate / Audit Config**, **Box Utilities** (status, pasang/ganti config, dashboard, log, update), dan menu **Miscellaneous** (Rule-Provider Converter, Config Tester, Proxy Node Tester, Info Lingkungan, Info Banner, Bersih-bersih Node, menu Sniffer) kini mengikuti pilihan bahasa. Uji Bug, Route Tester, dan layar dalam Sniffer masih Indonesia (tahap 3b).
- Prompt umum "Pilih ❯", "Pilih menu ❯", "Kembali", dan pesan "Gagal: …" di layar yang belum diterjemahkan ikut mengikuti bahasa.
- `cancel` diterima selain `batal` di input node/URI.

### Ditambahkan
- Tes: label alat Box terjemahan lengkap, serta layar Misc dan Bersih-bersih Node tampil English.

## [0.25.0] - 2026-12-16

### Diubah
- **Bahasa English tahap 2:** layar **Convert** (paste URI, preview, aksi, operator, pilih output/target/mode, hasil, Regenerate, Clash ➜ URI, impor node gratis), **Edit Configuration** (Port & Secret, Ganti Template, DNS & Nameserver, profil ISP, Anti-Blokir, Emoji Node), dan **Check Status** kini mengikuti pilihan bahasa. Bagian lain (Uji Bug, Box Utilities, Misc, Validate) masih Indonesia.
- Kata batal/selesai diterima dua bahasa: `cancel` / `done` selain `batal` / `selesai`; `random` selain `acak` untuk secret.
- Deskripsi field DNS, label profil ISP, dan label metode emoji ikut diterjemahkan saat tampil; data aslinya tidak berubah.

### Ditambahkan
- Tes katalog: setiap kunci `_t("...")` di kode wajib ada di katalog, dan tabel data (emoji, field DNS, profil ISP) wajib punya terjemahan.

## [0.24.0] - 2026-12-15

### Ditambahkan
- **Bahasa antarmuka Indonesia / English** (tahap 1). Menu utama punya `[L] Bahasa / Language`; pilihan disimpan di `settings.json`. Env `HIKARI_LANG=en` menimpa pilihan tersimpan untuk sesi itu. Default tetap Indonesia.
- Modul `i18n.py` (`t("kunci")`): teks yang belum diterjemahkan jatuh ke Indonesia, jadi tidak ada layar yang rusak selama migrasi bertahap.
- `README.en.md` (README lengkap berbahasa Inggris) dan `docs/language.md` (cara ganti, status terjemahan, cara menambah teks). Link bahasa di bagian atas kedua README.

### Diubah
- Menu utama, pesan keluar/awal, dan pesan input umum (pilihan tidak valid, jawaban y/n, "Tekan Enter") mengikuti bahasa terpilih. Layar lain (Convert, Edit Configuration, Uji Bug, Box Utilities, Misc) dan `docs/` masih Indonesia.
- Paket `.ipk` hikari-clash ikut menyertakan `i18n.py`.

## [0.23.0] - 2026-12-14

### Diubah
- Halaman NetStat bertema **Vantage** (luci-theme-vantage): netral hangat + aksen lime, otomatis terang/gelap mengikuti perangkat, tombol tema di pojok kanan atas (pilihan diingat).
- Rincian per periode (Harian/Mingguan/Bulanan) kini **default tabel**, bukan grafik, di OpenWrt maupun Box. Tombol Grafik/Tabel tetap ada dan pilihan terakhir diingat.
- Di OpenWrt, kartu yang tidak relevan diganti: WiFi/Data seluler jadi **Unduh/Unggah**, "App teratas" jadi **Klien teratas** (per IP klien), kartu Penyimpanan HP/Alamat IP/Uptime HP dibuang, batas data selalu menghitung semua trafik. Tampilan Box (Android) tetap WiFi/Seluler/App.

### Ditambahkan
- Dasbor router di OpenWrt seperti Vantage: status sehat/perlu perhatian, ubin Uplink/CPU/Memori/Penyimpanan, jalur jaringan (gateway, DNS, perangkat ini, LAN), **tabel interface** (usb0, eth0, eth1, wwan0, dll: tipe, status link, kecepatan, alamat, laju ↓/↑, total diterima/terkirim), daftar klien (DHCP + ARP, filter, pemakaian hari ini), klien teratas, grafik kecepatan 5 menit, dan kartu Sistem (CPU per core, beban, suhu, memori, root/tmp, versi OpenWrt/kernel/board, jumlah koneksi).
- Endpoint `/api/system` dan flag `-platform auto|openwrt|box` (auto = openwrt bila ada `/etc/openwrt_release`). Dimensi baru `client` pada data harian (data lama tetap terbaca).

## [0.22.0] - 2026-12-12

### Ditambahkan
- Menu LuCI **Services > Hikari NetStat** di paket OpenWrt: laporan NetStat bisa dibuka langsung dari LuCI (`/cgi-bin/luci/admin/services/hikari-netstat`) tanpa terminal. Berisi menu.d, ACL rpcd, dan view JS; postinst menyegarkan cache LuCI dan rpcd.
- Secret controller dideteksi otomatis di OpenWrt: bila `SECRET` kosong, init script membaca `secret:` dari config core yang berjalan (`/etc/nikki/run/config.yaml`, lalu `/etc/openclash/config.yaml`). Mixin Nikki menimpa secret config profil, penyebab `HTTP 401 (secret salah?)`.

### Diubah
- Bawaan baru di OpenWrt: `SECRET=""` (otomatis) dan `LISTEN=""` = IP LAN router:9199 (sebelumnya `127.0.0.1:9199`) supaya menu LuCI bisa menampilkannya. Halaman tanpa login, jadi terbuka untuk seluruh LAN; mau tertutup, set `LISTEN="127.0.0.1:9199"`. `stats.conf` lama tidak ditimpa saat upgrade.

## [0.21.0] - 2026-12-12

### Diubah
- NetStat di OpenWrt sekarang mendengarkan `127.0.0.1:9199` (sebelumnya 9099), supaya tidak bentrok dengan NetStat Android/Box di HP. Tunnel: `ssh -L 9199:127.0.0.1:9199 root@router`. `stats.conf` yang sudah ada tidak ditimpa saat upgrade, jadi ubah `LISTEN` manual lalu `/etc/init.d/hikari-stats restart`.

## [0.20.1] - 2026-12-12

### Diperbaiki
- Pasang paket NetStat OpenWrt tidak lagi menampilkan "Command failed: Not found" (itu pesan `restart` pada service procd yang belum berjalan; sekarang `stop` disenyapkan lalu `start`).
- Petunjuk akses laporan NetStat di router memakai port lokal 9199 (`ssh -L 9199:127.0.0.1:9099`), karena port 9099 di HP bisa sudah dipakai NetStat HP sendiri (Box), sehingga yang terbuka malah laporan Android, bukan router. Dijelaskan juga opsi `LISTEN` ke IP LAN router.

## [0.20.0] - 2026-12-12

### Ditambahkan
- Mode Lazy punya dua versi: **`L` Lazy Fast** (metode utama; tanpa `host-ip`, `sni-ip`, `ip-bug-sni`, `wildcard-ip` dan padanan `http-`-nya, yaitu metode yang memasangkan bug dengan IP edge) dan **`F` Lazy Full** (semua metode, seperti sebelumnya). Contoh 50 bug × 79 IP: Full ±12.700 varian per node, Fast kurang dari 1.000. Mode tercatat di `report.md`.
- Terminal dan `report.md` menampilkan daftar **Bug yang lolos** per node (bug, IP edge, nilai field) dengan nama lengkap, tercepat dulu, beserta metode, port, jumlah varian, dan waktu tercepat.

### Diubah
- Pilihan `L` di menu Uji Bug kini berarti Lazy **Fast** (sebelumnya semua metode); gunakan `F` untuk perilaku lama.
- Tampilan hasil Uji Bug tidak lagi memotong nama dengan `...` (nama node, address, host, SNI, path, dan nilai field).

## [0.19.0] - 2026-12-12

### Diubah
- Uji Bug: daftar hasil sniffer sekarang menampilkan **laporan `.md`** (satu entri per rekaman), bukan `.json`. Kandidat dibaca dari blok `SNI`, `Address`, `Host di IP milik operator`, dan `Kandidat bug berpath`; IP edge diambil dari kolom IP tabel hanya untuk host yang masih ada di blok SNI. File `.md` boleh disunting dulu (hapus host yang tidak mau diuji, IP dan port-nya ikut hilang). Rekaman lama tanpa `.md` tetap muncul sebagai `.json`/`.csv`/`.jsonl`.
- Urutan uji: config asli dulu, lalu bergiliran antar node, metode termurah lebih dulu.
- Peringatan "jumlah tes besar" di Mode Lazy sekarang menyebut penyebabnya (bug × IP edge × port, per node) dan cara menguranginya.

### Ditambahkan
- Ctrl+C saat uji tidak lagi membuang hasil: varian yang sudah selesai tetap dihasilkan (hasil, `bug-ok.yaml`, `report.md`, profil, menu "Pakai varian yang lolos"). Yang belum diuji tidak dihitung gagal dan tidak masuk laporan/profil; `report.md` menandai "Uji dihentikan (hasil sementara)". Berlaku untuk mode TCP, Mihomo, dan V2Ray/Xray.

## [0.18.0] - 2026-12-12

### Ditambahkan
- Paket OpenWrt untuk NetStat: `python3 packaging/openwrt/build_netstat_ipk.py` menghasilkan `hikari-netstat_<versi>-1_aarch64_generic.ipk` (opsi `--arch` dan `--binary` untuk arsitektur lain). Isinya binary, service procd `/etc/init.d/hikari-stats` (jalan otomatis, restart bila mati), dan config `/etc/hikari-stats/stats.conf` (izin 600, tidak ditimpa saat upgrade). Panduan di `docs/openwrt.md` bagian D.
- NetStat: flag `-flush` untuk mengatur jeda simpan ke file (default tetap 30 detik; paket OpenWrt memakai 10 menit supaya flash router tidak cepat aus).

### Diubah
- Di OpenWrt (terdeteksi dari `/etc/openwrt_release`) pilihan Box disembunyikan: menu 6 Box Utilities tidak tampil, dan semua pilihan platform (output config, Route Tester, Bersih-bersih Node, sniffer, impor free.yaml, Check Status, Validasi) hanya menawarkan Nikki dan OpenClash. Enter memilih Nikki (atau OpenClash bila hanya itu yang terpasang). Di Termux/Android tidak ada perubahan.
- `bin/hikari-stats` dibangun ulang dari sumber terbaru (linux/arm64 static).

## [0.17.0] - 2026-12-11

### Ditambahkan
- Convert (URI ➜ Clash): di prompt paste bisa mengetik `terakhir` (pakai paste terakhir), `riwayat` (pilih dari 20 paste terakhir), atau path file `.txt` berisi link, jadi tidak perlu paste ulang. Berlaku juga di aksi `[T]` tambah node dan di sumber node "paste" pada menu lain yang memakai input yang sama.
- Riwayat paste disimpan otomatis di `hasil/uri-history/` (satu file `.txt` per paste, isi sama tidak digandakan, izin 600 bila didukung). File berisi UUID/password, jadi jangan dibagikan.
- File `.txt` boleh berisi komentar `#`, baris kosong, atau satu blob base64 hasil subscription.

## [0.16.0] - 2026-12-11

### Ditambahkan
- **Paket OpenWrt `.ipk`** (opsi C): `python3 packaging/openwrt/build_ipk.py` membangun `hasil/ipk/hikari-clash_<versi>-1_all.ipk` tanpa OpenWrt SDK (cukup Python 3). Satu file berarsitektur `all` untuk semua router ber-opkg; memasang kode ke `/usr/lib/hikari-clash/` dan perintah `hikari-clash` ke `/usr/bin/`, menarik `python3` + `python3-yaml` otomatis, `emoji.json` jadi conffile (tidak ditimpa saat upgrade). Tests, docs, icon, netstat, dan `hc_test.py` tidak ikut paket. Panduan cara A/B/C: [docs/openwrt.md](docs/openwrt.md).

## [0.15.1] - 2026-12-09

### Diperbaiki
- Menu 3 (Check Status) dan Misc → Info Lingkungan crash `KeyError: 'emojis'` karena masih membaca format emoji lama (daftar acak) padahal emoji kini per metode (`methods`, sejak 0.10.0). Sekarang menampilkan jumlah metode ("N metode"). `emoji.json` bawaan yang dibuat otomatis juga memakai format `methods` langsung.

## [0.15.0] - 2026-12-09

### Ditambahkan
- **Template v2.1** (`template/config_v2.1.yaml`, kini master terbaru): auto mode lebih ringan agar tidak "bengong" saat node banyak. 🪲 OPERATOR jadi pilihan pertama di 🧩 INJECT (url-test hanya mengetes node operator aktif), 🗃️ UPDATER mencoba 🪲 OPERATOR → 💫 AUTO MODE → 🎮 DIRECT, grup AUTO/FALLBACK memakai interval 600, timeout 3000, tolerance 100, dan health-check provider interval 1800. Angka ini tebakan awal, belum diuji di perangkat. Rincian di [docs/template-changelog.md](docs/template-changelog.md).
- **Bersih-bersih Node** (menu 5 → 8, `nodeclean.py`): per operator, buang node duplikat, karantina node yang tak terjangkau ke `proxy/<operator>/dead.yaml` (setelah gagal N kali, default 3, kegagalan berjarak ≥ 30 menit), kembalikan node karantina yang lolos lagi, dan opsi simpan hanya N node tercepat. Pratinjau dulu, cadangan `.bak`, konfirmasi SIM/jaringan operator, dan opsi hapus permanen karantina. Lihat [docs/misc-tools.md](docs/misc-tools.md).

### Diubah
- Pada template multi-operator, 🧩 INJECT sekarang default ke 🪲 OPERATOR (v2.0: 💫 AUTO MODE). Pilih operator sekali di dashboard setelah ganti SIM. Template v2.0 tetap utuh.

## [0.14.0] - 2026-12-09

### Ditambahkan
- **Template v2.0: satu config untuk semua operator** (`template/config_v2.0.yaml`, kini master terbaru). Grup **🪲 OPERATOR** memilih BYU, TELKOMSEL, XL AXIATA, AXIS, SMARTFREN, THREE, INDOSAT, atau OTHER; tiap operator punya provider Active/Trial sendiri (`proxy/<operator>/`) dan grup auto-nya. Ringkasan di [docs/template.md](docs/template.md), rincian di [docs/template-changelog.md](docs/template-changelog.md).
- Operator **Other** di menu operator (folder `proxy/other/`).

### Diubah
- **Generate dengan template multi-operator** menghasilkan `config.yaml` tunggal (bukan `<operator>.yaml`); operator yang dipilih hanya menentukan folder node. File provider semua operator dibuat otomatis (kosong, tidak menimpa yang ada). Pilihan operator dibatasi ke daftar di template (tanpa nama sendiri); profil DNS ISP tidak lagi ikut operator. Template v1.x tidak berubah perilakunya.
- **Box Utilities** memasang `config.yaml` multi-operator: `proxy/<operator>/` terpilih disalin, folder operator lain hanya untuk file yang belum ada di perangkat.
- Emoji default metode `host-bug-sni`: 🪲 → 🌃 (🪲 kini dipakai nama grup operator). `emoji.json` milikmu yang masih 🪲 sebaiknya diganti.

## [0.13.0] - 2026-11-27

### Diubah
- **Box Utilities: semua pertanyaan y/n default Ya** (`Setuju? (Y/n)`, tawaran restart/start, "Tampilkan teks penuh?", "Pasang dashboard UI?", dan "Pasang ke Box sekarang?" setelah generate). Enter = setuju; perintah root tetap ditampilkan sebelum ditanya.
- **`report.md` dimulai dengan "Hasil Uji" yang sama persis dengan tampilan terminal** (config asli, lolos per field, varian tercepat, tabel per metode Lazy), baru diikuti ringkasan, rekomendasi, perubahan dari riwayat, dan rincian lengkap per node.

## [0.12.1] - 2026-11-27

### Diperbaiki
- Banner menyatakan "Box Tidak Aktif" padahal Box jalan, setelah memakai Inspector Live. Status hanya dicek ke `127.0.0.1:9090` dengan secret template; kalau Box memakai controller/secret lain (mis. config sniffer), core dianggap mati (di Termux tanpa root proses core tidak terlihat). Sekarang controller yang dipakai di Inspector Live diingat selama sesi, dan `external-controller` + `secret` dari config hasil generate terbaru (`hasil/**/*.yaml`) ikut dicoba.

## [0.12.0] - 2026-11-27

### Ditambahkan
- **Rekomendasi otomatis** di Uji Bug: satu varian terbaik per node (paling stabil di riwayat, lalu paling cepat). Tampil di layar, di `report.md`, dan disimpan di `bug-best.yaml`. Menu "Pakai varian yang lolos" punya opsi **[R]** untuk memakai rekomendasi saja.
- **Profil bug per operator** (`hasil/bugprofile/<operator>.json`): Uji Bug menanyakan operator (Enter = operator terakhir) dan mencatat bug yang pernah lolos. Bug yang status terakhirnya lolos ditawarkan sebagai kandidat di uji berikutnya.
- **Penanda "dulu lolos, sekarang gagal"** di layar dan laporan, serta daftar "baru lolos" di laporan.

### Diubah
- **`report.json` diganti `report.md`**: tabel ringkasan, rekomendasi, perubahan dari riwayat, tabel metode Lazy, dan rincian per node; varian gagal dikelompokkan per alasan supaya laporan tetap ringkas.
- Uji Bug kini menanyakan operator sebelum memilih apa yang diuji (satu prompt tambahan).

## [0.11.4] - 2026-11-27

### Diubah
- README: instalasi Termux jadi dua langkah (izin penyimpanan, lalu satu blok install yang sekaligus membuat shortcut `hikari-clash` dan membuka aplikasi). Izin dipisah karena popup `termux-setup-storage` tidak ditunggu perintah berikutnya.

## [0.11.3] - 2026-11-27

### Diubah
- README: panduan instalasi disederhanakan jadi satu blok perintah per platform (tanpa komentar `#`), memakai `pip install -r requirements.txt`, plus perintah pembuat shortcut `hikari-clash`.

## [0.11.2] - 2026-11-27

### Diubah
- Panduan instalasi: di Termux, `git clone` langsung ke `/storage/emulated/0/Project/hikari-clash` (tanpa memindah manual dari `Documents`), plus catatan `cd` harus memakai `/` di depan dan solusi *dubious ownership*. Path contoh di `docs/usage.md` dan shortcut di `docs/tips.md` ikut disesuaikan.

## [0.11.1] - 2026-11-27

### Diubah
- README: banner `docs/img/banner.png` dipasang di bagian atas (menggantikan judul teks).
- README: bagian "📸 Tampilan" kini bisa dilipat (collapse), tertutup secara default.

## [0.11.0] - 2026-11-27

### Ditambahkan
- **Menu 6: Box Utilities** (Android berroot + Box for Root, lewat `su`): Start, Stop, Restart, Status rinci, Pasang config hasil generate,
  Ganti config aktif, Lihat/daftar config, Buka dashboard, Log, dan Update (`box.tool geox` / `subs` / `upkernel` / `upxui`).
  Setiap perubahan menampilkan perintah root-nya dan meminta persetujuan (default tidak). Dokumentasi: `docs/box.md`.
- **Pasang ke Box langsung dari hasil generate**: salin `<operator>.yaml`, `proxy/<operator>/`, dan `ruleset/` ke `/data/adb/box/clash/`
  (cadangan `.bak`; `free.yaml`/`subs.yaml` perangkat tidak ditimpa), lalu opsional jadikan aktif dan restart. Ditawarkan otomatis di akhir
  Convert/Regenerate untuk platform Box (hanya di Android dengan `su`).
- **Nama config bebas di Box**: config aktif dipilih lewat `name_clash_config` di `/data/adb/box/settings.ini` (diubah dengan cadangan
  `settings.ini.hikari.bak` dan diverifikasi ulang), jadi `xl.yaml` tidak perlu diganti jadi `config.yaml`.
- Peringatan bila `tproxy-port`/`redir-port` config beda dengan `settings.ini`.
- File baru: `boxutil.py`, `tests/test_box.py` (31 tes dengan "perangkat" tiruan), `tests/fixtures/box_settings.ini`.

### Diubah
- Petunjuk pasang Box di akhir generate dan `docs/platforms.md` mengarah ke Box Utilities (tidak lagi menyuruh mengganti nama jadi `config.yaml`).

### Batasan
- Belum diuji di perangkat/Box asli. Belum terbukti: format keluaran `box.service status`, arti `box.pid` untuk deteksi "berjalan",
  akses `su` ke `/data/media/0` (path `/storage/emulated/0` dipetakan ke sana), dan perilaku `termux-open-url`/`am start`.
- Folder tujuan memakai `/data/adb/box/clash/` (sesuai `clash_config` di settings.ini), bukan `/data/adb/clash/`.

## [0.10.0] - 2026-11-27

### Ditambahkan
- **Operator/ISP saat generate** (Convert & Regenerate): setelah memilih platform dan provider, kamu ditanya operator
  (xl, axis, smartfren, telkomsel, byu, indosat, three, atau nama sendiri). Config disimpan sebagai `<operator>.yaml`
  (`xl.yaml`, `byu.yaml`, …) — tidak lagi selalu `config.yaml`, jadi generate berikutnya tidak saling menimpa. Enter = operator
  terakhir (disimpan di `settings.json`).
- **Nama config sniffer**: Generate Config (Sniffer Only) menanyakan nama; `three` → `sniffer-three.yaml`, kosong → `config.yaml`.
- **Nama hasil sniffer**: sebelum menyimpan, Inspector Live dan Penangkap Path menanyakan nama; `instagram` →
  `instagram_<tanggal>_<jam>.csv/.json/.md` (log path: `instagram_path_<tanggal>_<jam>.*`). Kosong → `koneksi_…` / `path_…` seperti sebelumnya.
- **Daftar file hasil sniffer di Uji Bug** (Mode Lazy dan field biasa): tiap prompt kandidat menampilkan file di
  `hasil/sniffer/` yang bisa dipilih (boleh beberapa) dan digabung dengan kandidat yang ditempel. Hanya koneksi yang menerima data
  yang diambil (domain, IP, port, path sesuai field).
- **Emoji per metode node** menggantikan emoji acak: 🌠 asli, 🌌 CloudFront asli, 🎬 bug-sni, 💭 bug-addr, 🐬 ip-edge, ☕ sni-ip,
  🏞️ bug-addr-sni, 🏖️ ip-bug-sni, 🏙️ wildcard, 🌇 wildcard-sni, 🌁 host-bug, 🪲 host-bug-sni, 🧸 ganti-path. Metode dibaca dari tag
  nama varian Uji Bug. Menu Emoji Node kini mengubah emoji per metode.

### Diubah
- **Folder provider per operator**: `proxy/<operator>/active.yaml` dan `trial.yaml` (OpenClash: `proxy_provider/<operator>/`); path
  `proxy-providers` di dalam config ikut (`/proxy/xl/`, `/proxy/axis/`, …). `free.yaml` dan `subs.yaml` tetap bersama di `proxy/`.
  Layout lama (`proxy/active.yaml` + `config.yaml`) tetap terbaca dan bisa di-regenerate.
- **Profil ISP** pada alur generate digantikan pertanyaan operator: `xl` memasang DNS ISP XL (Nikki/OpenClash), operator lain tanpa DNS ISP.
- **Laporan Uji Bug** kini `report.json` (JSON berindent, kunci Indonesia, terbaca manusia) — menggantikan `report.txt`.
- **Regenerate** kini juga memberi emoji pada node yang belum berawalan emoji (mis. varian baru dari Uji Bug).
- `emoji.json` berformat `{"enabled", "methods"}`; format lama (`emojis: [...]`) diabaikan dengan peringatan.
- Status Full Config dan Config Tester menampilkan semua `<operator>.yaml`.

### Diperbaiki
- **Input asal tidak lagi diproses diam-diam** (mis. `x`, `e`, `g` pada Mode Rule-Provider/Secret/ISP dulu dianggap Enter): pilihan
  di alur generate, Regenerate, Uji Bug (node/field/mode/timeout/port), Sniffer, DNS, Rule-Provider Converter, dan konfirmasi y/n kini
  menolak jawaban di luar pilihan dan bertanya ulang.
- `[T]` Tambah node di Preview Convert menimpa daftar varian Uji Bug dengan teks sehingga bisa crash saat lanjut.
- Tes `test_operator_pref_overrides_detected_sim` (sysinfo) salah menganggap "XL Axiata" tidak boleh muncul di mana pun, padahal baris
  Lokasi memuat ISP dari lookup IP publik; kini hanya memeriksa baris Jaringan.

### Batasan
- Mapping emoji untuk metode yang tidak ada di daftar pemilik adalah dugaan: `wildcard-ip` → 🌇, `host-ip` → ☕, `http-*` mengikuti
  metode induknya, semua `path-*` → 🧸; tag `[port:…]`/`[alpn:…]`/`[fp:…]`/`[combo]` dianggap node asli. Metode `wildcard-sni` belum ada di
  Mode Lazy (hanya `wildcard` dan `wildcard-ip`). Semua bisa diubah di `emoji.json` / `EMOJI_METHOD_ALIAS`.
- Box membaca `config.yaml`? Tidak diverifikasi di perangkat; kalau ya, ganti nama `<operator>.yaml` saat memasang.
- Belum diuji di perangkat/core nyata; yang teruji: tes otomatis (alur menu dengan input terskrip).

## [0.9.0] - 2026-11-26

### Diperbaiki
- **Info Banner: operator salah di HP dual SIM** (mis. tampil `XL Axiata` padahal data memakai by.U). Sebelumnya hanya SIM slot
  pertama yang dibaca; sekarang semua SIM ditampilkan (`XL Axiata / by.U`).

### Ditambahkan
- Pengaturan **Operator** di `Misc > Info Banner` (juga env `HIKARI_OPERATOR`) untuk menetapkan nama operator secara manual.
  Pratinjau pindah ke `[8]`.

### Batasan
- Android tanpa root tidak memberi tahu SIM mana yang dipakai untuk data, jadi pilihan otomatis untuk dual SIM tidak mungkin
  pasti. Belum diuji di perangkat dual SIM sungguhan; yang teruji: tes dengan keluaran `getprop` tiruan.

## [0.8.0] - 2026-11-26

### Ditambahkan
- **Info pengguna di bawah banner** (`sysinfo.py`): IP (lokal + publik), lokasi + ISP, jaringan **WiFi / Data** (nama
  interface, operator), **status core** (`Status: Box Aktif` / `Nikki Aktif` / `OpenClash Aktif` / `... Tidak Aktif`),
  usage (hari ini dari NetStat; kalau NetStat tidak jalan: sesi core, lalu counter interface) dan info lain (versi core,
  mode, jumlah koneksi, uptime perangkat, ping). Menu utama menampilkan panel penuh; layar lain satu baris ringkas.
- Status core dibaca dari `external-controller` (lokal `127.0.0.1:9090`, lalu router di gateway `:9090` untuk kasus
  Termux di HP + Nikki di router), secret otomatis dari template. Tidak memakai `su`, jadi tidak memicu popup root.
- **Misc > [7] Info Banner**: ubah tampilan (full/compact/off), **sensor IP** (aman untuk screenshot), matikan lookup
  IP publik, paksa platform, alamat/secret controller. Env: `HIKARI_INFO`, `HIKARI_INFO_MASK`, `HIKARI_INFO_LOOKUP`,
  `HIKARI_PLATFORM`, `HIKARI_API`, `HIKARI_SECRET`, `HIKARI_STATS`. Lihat [docs/usage.md](docs/usage.md#info-di-bawah-banner).
- `python3 sysinfo.py` menampilkan panelnya saja (untuk uji cepat).

### Diubah
- `save_settings` tidak lagi menghapus kunci lain di `settings.json` (diperlukan agar pengaturan Info Banner dan profil ISP
  hidup berdampingan).
- Info banner mati otomatis kalau output bukan terminal (pipe, tes) kecuali `HIKARI_INFO` diisi.

### Batasan
- IP publik & lokasi memerlukan internet dan menghubungi `ipwho.is` (cadangan `ipinfo.io`); kalau Box aktif yang tampil
  adalah IP keluar (node). Matikan di Info Banner bila tidak mau.
- Label **Nikki/OpenClash untuk core di router** memakai heuristik halaman LuCI; kalau tidak yakin tampil `Mihomo Aktif`
  (atur Platform di Info Banner untuk memastikan). Belum diuji di perangkat Box/Nikki/OpenClash sungguhan; yang teruji:
  tes lokal dengan controller & NetStat tiruan. Di Android tanpa root sebagian sumber (`/proc`) bisa tidak terbaca →
  nilai tampil `-`.

## [0.7.0] - 2026-11-26

### Ditambahkan
- **Penangkap path HTTP** (`httpcatch.py`, "bug catcher"): proxy lokal yang mencatat **URL path**, metode, Host, User-Agent,
  status, **redirect (`Location`)**, Content-Type/Server dan petunjuk CDN dari HTTP polos, lalu meneruskan byte apa adanya
  (CONNECT maupun URL absolut; keep-alive; handshake TLS hanya dicatat SNI-nya). Mihomo sendiri tidak pernah melihat path.
  Menu baru **Sniffer Only > [4] Penangkap Path**, juga bisa dijalankan sendiri: `python3 httpcatch.py`.
- **Sniffer Only > Generate Config**: opsi *penangkap path* menambahkan proxy `🪤 Catcher` (http), group `🪤 HTTP Catcher`
  dan rule port HTTP polos (80, 8080, 8880, 2052, 2082, 2086, 2095) sebelum rule CDN, sehingga trafik Cloudflare/CloudFront
  ikut tertangkap.
- **Inspector Live** dapat menjalankan penangkap sekaligus; laporan `koneksi_<waktu>.md` mendapat bagian *Path HTTP tertangkap*
  dan **Kandidat bug berpath** (`host/path`) yang bisa langsung ditempel ke Uji Bug > Lazy. Rekaman mentah: `path_<waktu>.jsonl`.
  Lihat [docs/sniffer.md](docs/sniffer.md).

### Batasan
- Path HTTPS **tidak** ditangkap (tanpa MITM/sertifikat palsu); hanya host:port dan SNI. Config dan penangkap belum diuji
  dengan Box/Nikki/OpenClash di perangkat; yang teruji: tes lokal dengan origin tiruan.

## [0.6.0] - 2026-11-26

### Ditambahkan
- **Uji Bug (Lazy) — bug berpath**: bug yang ditulis dengan path (mis. `www.line.me/en`, `xlsmart.co.id/id`) otomatis
  memicu metode **ganti path** (node ws/h2/http): path node jadi awalan bug + path asli (`/en` + `/vless` → `/en/vless`;
  path `/` → `/en`). Metode baru: `path-bug-addr`, `path-bug-addr-sni`, `path-host-bug`, `path-host-bug-sni`, plus
  `http-path-bug-addr` dan `http-path-host-bug` untuk port tanpa TLS. Metode biasa tetap dicoba memakai domain bug-nya.
  Lihat [docs/bugtest.md](docs/bugtest.md).

### Diubah
- Input bug mode Lazy sekarang mempertahankan path (sebelumnya path dibuang). Scheme, port, query dan fragment tetap dibuang.
- Hasil Lazy menampilkan `path` pada kombinasi yang lolos; transport tanpa path (tcp/grpc) melewati metode ganti path dengan alasan.

## [0.5.0] - 2026-11-25

### Ditambahkan
- **Uji Bug — mode Lazy** (`[L]` di menu *Yang mau diuji*): isi bug saja, hikari-clash mencoba semua metode
  address / port / host / SNI otomatis (termasuk bug sebagai address, IP edge CDN, SNI/Host berupa IP, wildcard,
  injeksi Host; port 443 dan 80 secara bawaan) lalu menampilkan metode mana yang cocok. IP edge diambil dari node,
  hasil resolve domain server, dan input tambahan. Keluaran baru: `custom-lazy.yaml` dan bagian *Ringkasan metode Lazy*
  di `report.txt`. Lihat [docs/bugtest.md](docs/bugtest.md).
- **Uji Bug — field Phantom** (PhantomNG): kandidat bug diuji dengan SNI = bug dan Host = domain server, sertifikat
  diverifikasi terhadap domain server (mode TCP/TLS, dan V2Ray/Xray lewat `verifyPeerCertByName`). Link
  `sni=phantom:<server>:<bug>[:rand|:auto]` yang di-paste dinormalkan otomatis. Keluaran baru: `custom-phantom.yaml`
  dan `bug-ok-phantom-uri.txt`.
- `CHANGELOG.md`, `CLAUDE.md` (aturan version bump semantik), dan `tests/test_version.py` yang menegakkannya.

### Diubah
- Uji Bug: `phantom_verify` (opsi `test_variants`) dapat mematikan verifikasi sertifikat varian Phantom.

## [0.4.0]

Versi dasar sebelum changelog ini dibuat (tanpa catatan rinci).
