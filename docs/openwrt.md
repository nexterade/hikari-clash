# 🐧 Hikari-clash di OpenWrt

> [← Kembali ke README](../README.md) · [Dokumentasi lainnya](../README.md#-dokumentasi) · [English](en/openwrt.md)

Nikki dan OpenClash berjalan di OpenWrt, jadi generator bisa dipakai langsung di router lewat SSH atau LuCI → Services → Terminal (ttyd). Tiga cara pasang; pilih satu.

| | Cara | Cocok untuk |
|---|---|---|
| **A** | Generate di HP/PC, kirim hasilnya ke router (`scp`) | Router kecil, tidak mau pasang Python |
| **B** | `git clone` di router | Mau selalu `git pull` versi terbaru |
| **C** | Paket **`.ipk`** lewat `opkg` | Pasang/copot rapi, satu file, tanpa git |

## A. Generate di HP/PC lalu kirim

```sh
# dari folder hikari-clash di HP/PC (template v2.x: satu config.yaml untuk semua operator)
scp -O hasil/full_config_nikki/config.yaml root@192.168.1.1:/etc/nikki/profiles/
scp -O -r hasil/full_config_nikki/proxy/xl root@192.168.1.1:/etc/nikki/run/proxy/
scp -O -r hasil/full_config_nikki/ruleset root@192.168.1.1:/etc/nikki/run/      # cukup sekali di awal
```

OpenClash: `config.yaml` → `/etc/openclash/config/`; `proxy_provider/<operator>/` dan `rule_provider/` → `/etc/openclash/`.

- Pakai `scp -O`: OpenSSH baru memakai SFTP, sedangkan dropbear bawaan OpenWrt tidak punya sftp-server.
- **Jangan menyalin seluruh `proxy/`.** Folder operator lain dan `subs.yaml` berisi file kosong; menimpa node yang sudah ada di router. Salin hanya folder operator yang berubah.

## B. `git clone` di router

```sh
opkg update
opkg install python3 python3-yaml git git-http
git clone --depth 1 https://github.com/nexterade/hikari-clash.git /mnt/sda1/hikari-clash
cd /mnt/sda1/hikari-clash && python3 hikari_converter.py
```

## C. Paket `.ipk`

Satu file berarsitektur `all` (kode Python murni), jadi cocok untuk semua router OpenWrt yang memakai **opkg** (OpenWrt 24.10 ke bawah). Isinya kode, template, dan ruleset (±6 MB terpasang); `tests/`, `docs/`, `netstat/`, dan ikon tidak ikut.

**1. Bangun** (di HP/PC/router, cukup Python 3; tanpa OpenWrt SDK):

```sh
python3 packaging/openwrt/build_ipk.py          # -> hasil/ipk/hikari-clash_<versi>-1_all.ipk
```

**2. Pasang** di router:

```sh
scp -O hasil/ipk/hikari-clash_*_all.ipk root@192.168.1.1:/tmp/
ssh root@192.168.1.1 'opkg update && opkg install /tmp/hikari-clash_*_all.ipk'
hikari-clash                                    # jalankan dari mana saja
```

`opkg` menarik `python3` dan `python3-yaml` otomatis. Opsional: `opkg install python3-openssl ca-bundle` (HTTPS), `libzstd zstd` (konversi `.mrs`).

**Lokasi & data**
- Kode di `/usr/lib/hikari-clash/`, perintah di `/usr/bin/hikari-clash`.
- Hasil generate, `settings.json`, dan `template/template.yaml` dibuat di folder yang sama (`/usr/lib/hikari-clash/hasil/` dst). Flash router kecil? Pindahkan ke USB: `mkdir -p /mnt/sda1/hikari-hasil && ln -s /mnt/sda1/hikari-hasil /usr/lib/hikari-clash/hasil`.
- `emoji.json` terdaftar sebagai conffile: kalau kamu edit, `opkg upgrade` tidak menimpanya.
- **Update:** bangun ipk baru (revisi naik dengan `--revision 2` bila versi sama) lalu `opkg install` ulang. **Copot:** `opkg remove hikari-clash` (folder `hasil/` dan `settings.json` tetap ada; hapus manual bila mau bersih).
- Firmware upgrade (sysupgrade) yang tidak menyimpan paket menghapus ini; pasang ulang.

> Belum diuji di router sungguhan: format paket mengikuti `ipkg-build` OpenWrt dan lolos tes struktur, tapi `opkg install` pertamanya di perangkatmu. Kalau gagal, kirim pesan error-nya. OpenWrt 25.12 ke atas memakai `apk` (format `.apk`), bukan `.ipk`; belum didukung.

## Catatan

- Di OpenWrt (terdeteksi dari `/etc/openwrt_release`) pilihan **Box** tidak muncul: menu 6 Box Utilities disembunyikan, dan pilihan platform hanya Nikki dan OpenClash (Enter = Nikki, atau OpenClash bila hanya itu yang terpasang). Di Termux/Android tampilan tidak berubah.
- Paket NetStat terpisah: lihat bagian D.

## D. NetStat (`hikari-netstat`, `.ipk`)

Collector statistik trafik Mihomo sebagai service procd. Binary Go static, jadi **per arsitektur**. Cek punyamu dengan `opkg print-architecture` (contoh NEXTER: `aarch64_generic`). Binary bawaan repo adalah arm64, jadi paket bawaan cocok untuk router `aarch64_*`.

```sh
python3 packaging/openwrt/build_netstat_ipk.py                       # -> hasil/ipk/hikari-netstat_<versi>-1_aarch64_generic.ipk
scp -O hasil/ipk/hikari-netstat_*_aarch64_generic.ipk root@192.168.1.1:/tmp/
ssh root@192.168.1.1 'opkg install /tmp/hikari-netstat_*_aarch64_generic.ipk'
```

- **Arsitektur lain:** build binary-nya dulu (`GOARCH=...` di `netstat/build.sh`), lalu `build_netstat_ipk.py --arch <arsitektur opkg> --binary <file>`. Kalau arsitekturmu `aarch64_cortex-a53` dan opkg menolak, bangun dengan `--arch aarch64_cortex-a53`.
- **Jalan otomatis:** `/etc/init.d/hikari-stats` (procd, restart otomatis bila mati). Perintah: `/etc/init.d/hikari-stats start|stop|restart|status`, log lewat `logread -e hikari-stats`.
- **Config:** `/etc/hikari-stats/stats.conf` (izin 600, tidak ditimpa saat upgrade). `SECRET` kosong = **otomatis** dibaca dari config core yang sedang berjalan (`/etc/nikki/run/config.yaml` atau `/etc/openclash/config.yaml`). Ini penting di Nikki: Mixin Nikki (LuCI > Nikki > Mixin Config > API Secret) menimpa `secret:` dari config profil, jadi `secret: hikari` di `config.yaml` hasil generate belum tentu yang dipakai core. Isi `SECRET` manual hanya kalau deteksi tidak cocok, lalu `restart`.
- **Laporan lewat LuCI:** buka **Services > Hikari NetStat** (`http://<IP-router>/cgi-bin/luci/admin/services/hikari-netstat`), tanpa terminal. Halaman itu menanam laporan NetStat dan menyediakan tautan tab baru. Muat ulang LuCI setelah `opkg install` kalau menu belum muncul. Kalau LuCI dibuka lewat HTTPS, browser memblokir tampilan tertanam (NetStat hanya HTTP), jadi pakai tautan tab baru.
- **Alamat & port:** `LISTEN` kosong (bawaan) = IP LAN router + port **9199** (mis. `192.168.3.1:9199`), bukan 9099 supaya tidak bentrok dengan NetStat Android/Box di HP (kalau 9099 di browser HP terbuka, itu NetStat HP: ada nama paket `com.android.*` dan WiFi/Data). **Halaman NetStat tidak punya login**: siapa pun di LAN yang membuka `http://<IP-router>:9199/` bisa melihat riwayat pemakaian dan mengubah batas/impor data. Firewall bawaan OpenWrt menolak akses dari sisi WAN. Mau tertutup? `LISTEN="127.0.0.1:9199"` (akses lewat `ssh -L 9199:127.0.0.1:9199 root@router`; menu LuCI tidak bisa menampilkannya). **Upgrade dari 0.21.0 ke bawah:** `stats.conf` lama tidak ditimpa, jadi ubah `SECRET=""` dan `LISTEN=""` lalu `/etc/init.d/hikari-stats restart`.
- **Data & flash:** disimpan di `/etc/hikari-stats/stats.json` dan ditulis tiap `FLUSH` (default 10 menit, bukan 30 detik seperti di Android). Reboot mendadak bisa kehilangan sampai selama itu. Flash kecil atau ingin lebih aman: `DATA="/mnt/sda1/hikari-stats/stats.json"`.
- **WiFi vs Data** tidak bermakna di router (semua client LAN berIP 192.168.x.x); manfaatnya total harian/mingguan/bulanan, group, dan jalur keluar.
- **Copot:** `opkg remove hikari-netstat` (config dan data tetap ada).

> Belum diuji di router sungguhan: struktur paket, init script (hanya cek sintaks), dan config lolos tes, tapi `opkg install` dan start procd pertama ada di perangkatmu. Kalau service tidak naik, kirim hasil `logread -e hikari-stats`.
