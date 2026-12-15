"""Bahasa antarmuka (Indonesia / English) untuk CLI Hikari /.CLASH.

Pakai:
    from i18n import t
    print(t("menu.exit"))                  # teks sesuai bahasa aktif
    print(t("bye.error", err=e))           # {err} diisi dari argumen

Aturan:
- Bahasa aktif: env HIKARI_LANG, lalu "lang" di settings.json, lalu default "id".
- Kunci yang belum diterjemahkan jatuh ke Indonesia, lalu ke nama kuncinya sendiri (tidak pernah crash).
- Migrasi bertahap: teks yang belum punya kunci tetap tampil Indonesia.
- Setiap kunci harus ada di kedua bahasa dengan placeholder {..} yang sama (dijaga tests/test_i18n.py).
"""
import os

LANGS = ("id", "en")
DEFAULT = "id"
LANG_NAMES = {"id": "Indonesia", "en": "English"}

MESSAGES = {
    "id": {
        # ---- menu utama
        "menu.title": "MENU UTAMA",
        "menu.convert": "Convert",
        "menu.edit": "Edit Configuration",
        "menu.status": "Check Status",
        "menu.validate": "Validasi / Audit Config",
        "menu.misc": "Miscellaneous",
        "menu.box": "Box Utilities",
        "menu.box_hint": "(root: start/stop, pasang config, dashboard)",
        "menu.language": "Bahasa / Language",
        "menu.exit": "Exit",
        "menu.prompt": "Pilih menu ❯",
        "menu.invalid": "Pilihan tidak valid.",
        # ---- pilih bahasa
        "lang.title": "BAHASA / LANGUAGE",
        "lang.current": "Bahasa sekarang: {name}",
        "lang.prompt": "Pilih bahasa ❯",
        "lang.changed": "Bahasa diubah ke {name}.",
        "lang.env_note": "HIKARI_LANG={val} sedang diset di lingkungan dan menang atas pilihan ini; hapus variabelnya agar pilihan tersimpan dipakai.",
        "lang.save_failed": "Pilihan tidak bisa disimpan ke settings.json: {err}",
        # ---- keluar / error awal
        "bye.thanks": "Terima kasih sudah pakai Hikari /.CLASH!",
        "bye.stopped": "Program dihentikan.",
        "start.mkdir_failed": "Tidak bisa membuat folder hasil/: {err}",
        "start.mkdir_hint": "Pindahkan folder script ke /storage/emulated/0/ (jalankan `termux-setup-storage` dulu).",
        # ---- input umum
        "ask.invalid_choice": "Pilihan '{raw}' tidak valid. Pilih: {opts}{enter}.",
        "ask.or_enter": " (atau Enter)",
        "ask.not_yn": "'{raw}' bukan jawaban y/n.",
        "ask.pause": "Tekan Enter untuk kembali...",
    },
    "en": {
        "menu.title": "MAIN MENU",
        "menu.convert": "Convert",
        "menu.edit": "Edit Configuration",
        "menu.status": "Check Status",
        "menu.validate": "Validate / Audit Config",
        "menu.misc": "Miscellaneous",
        "menu.box": "Box Utilities",
        "menu.box_hint": "(root: start/stop, install config, dashboard)",
        "menu.language": "Bahasa / Language",
        "menu.exit": "Exit",
        "menu.prompt": "Choose a menu ❯",
        "menu.invalid": "Invalid choice.",
        "lang.title": "BAHASA / LANGUAGE",
        "lang.current": "Current language: {name}",
        "lang.prompt": "Choose a language ❯",
        "lang.changed": "Language changed to {name}.",
        "lang.env_note": "HIKARI_LANG={val} is set in the environment and takes priority over this choice; unset it to use the saved choice.",
        "lang.save_failed": "Could not save the choice to settings.json: {err}",
        "bye.thanks": "Thanks for using Hikari /.CLASH!",
        "bye.stopped": "Program stopped.",
        "start.mkdir_failed": "Cannot create the hasil/ folder: {err}",
        "start.mkdir_hint": "Move the script folder to /storage/emulated/0/ (run `termux-setup-storage` first).",
        "ask.invalid_choice": "Choice '{raw}' is not valid. Choose: {opts}{enter}.",
        "ask.or_enter": " (or Enter)",
        "ask.not_yn": "'{raw}' is not a y/n answer.",
        "ask.pause": "Press Enter to go back...",
    },
}

_lang = DEFAULT


def normalize(code):
    """'EN', 'en_US.UTF-8', ' id ' -> 'en' / 'id'; selain itu None."""
    if not isinstance(code, str):
        return None
    c = code.strip().lower().replace("-", "_").split("_")[0].split(".")[0]
    return c if c in LANGS else None


def env_lang():
    """Bahasa dari env HIKARI_LANG (None bila kosong / tidak valid)."""
    return normalize(os.environ.get("HIKARI_LANG", ""))


def set_lang(code):
    """Set bahasa aktif. Kode tidak valid diabaikan. Return bahasa aktif."""
    global _lang
    c = normalize(code)
    if c:
        _lang = c
    return _lang


def get_lang():
    return _lang


def init(saved=None):
    """Tentukan bahasa awal: env HIKARI_LANG > nilai tersimpan > default. Return bahasa aktif."""
    global _lang
    _lang = env_lang() or normalize(saved) or DEFAULT
    return _lang


def t(key, **kw):
    """Teks untuk `key` di bahasa aktif; jatuh ke Indonesia, lalu ke `key`. {placeholder} diisi dari kw."""
    s = MESSAGES.get(_lang, {}).get(key)
    if s is None:
        s = MESSAGES[DEFAULT].get(key, key)
    if kw:
        try:
            return s.format(**kw)
        except (KeyError, IndexError, ValueError):
            return s
    return s
