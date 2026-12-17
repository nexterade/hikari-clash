# 🌐 Bahasa antarmuka (Indonesia / English)

CLI bisa memakai bahasa Indonesia (default) atau English. Penerjemahan dikerjakan bertahap.

## Cara ganti

- Di menu utama tekan **`L`** (Bahasa / Language), pilih bahasa. Pilihan disimpan di `settings.json` (`"lang": "en"`).
- Atau lewat env, berlaku sesi itu saja dan **menang atas pilihan tersimpan**: `HIKARI_LANG=en python3 hikari_converter.py`.
- Urutan: env `HIKARI_LANG` → `settings.json` → Indonesia.

## Status terjemahan

| Bagian | EN |
|---|---|
| Menu utama, pemilih bahasa, pesan keluar/awal, pesan input umum (pilihan salah, y/n, "Tekan Enter") | ✅ |
| Convert (URI ➜ Clash, Regenerate, Clash ➜ URI, impor node gratis), Edit Configuration (Port & Secret, template, DNS, profil ISP, Anti-Blokir, Emoji Node), Check Status | ✅ |
| Validate / Audit, Box Utilities, Misc (Rule-Provider Converter, Config Tester, Proxy Node Tester, Info Lingkungan, Info Banner, Bersih-bersih Node, menu Sniffer) | ✅ |
| Layar Uji Bug, Route Tester, layar dalam Sniffer (generate, inspector, CIDR, penangkap path), pilihan DNS operator | ✅ tahap 3b |
| Misc > Install NetStat | ✅ |
| Teks hasil dari `bugtest.py` (alasan varian, laporan), status `nodetest` | ⏳ belum, tetap Indonesia |
| Pesan dari modul lain (validator, label preset DNS, contoh format DNS) | ⏳ belum, tetap Indonesia |
| README | ✅ [README.en.md](../README.en.md) |
| `docs/en/usage.md`, `docs/en/openwrt.md`, `docs/en/faq.md` | ✅ |
| `docs/*.md` lainnya | ⏳ belum, tetap Indonesia |
| Halaman NetStat | ✅ (EN/ID sejak awal) |

Teks yang belum diterjemahkan tidak error: ia tetap tampil Indonesia.

## Menambah teks baru (untuk kontributor)

Semua teks ada di `i18n.py` (`MESSAGES["id"]` dan `MESSAGES["en"]`). Pakai `t("kunci", nama=nilai)` (di `hikari_converter.py` aliasnya `_t`). Kunci wajib ada di **kedua** bahasa dengan placeholder `{...}` yang sama; `tests/test_i18n.py` menggagalkan tes kalau tidak. Modul baru yang diimpor `hikari_converter.py` harus masuk `RUNTIME_PY` di `packaging/openwrt/build_ipk.py` agar ikut paket `.ipk`.

## Dokumen English

Versi English ada di `docs/en/` (nama file sama dengan versi Indonesia). Tiap file memuat tautan ke versi Indonesia dan sebaliknya. Saat mengubah `docs/usage.md`, `docs/openwrt.md`, atau `docs/faq.md`, ubah juga versi `docs/en/`-nya.

## Changelog

`CHANGELOG.md` ditulis dalam bahasa Inggris mulai 0.32.1 (entri lama tetap Indonesia). Aturannya ada di `CLAUDE.md`.
