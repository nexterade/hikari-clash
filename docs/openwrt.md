# 🐧 Hikari-clash di OpenWrt

> [← Kembali ke README](../README.md) · [Dokumentasi lainnya](../README.md#-dokumentasi)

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

- Menu 6 (Box Utilities) khusus Android root; jangan dipakai di router.
- NetStat tidak ikut di paket ini (binary per arsitektur dan installernya khusus Android); lihat [netstat.md](netstat.md).
