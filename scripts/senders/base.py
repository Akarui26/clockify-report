"""Antarmuka adaptor pengiriman.

Setiap channel (Slack webhook, Slack user token, WhatsApp, ...) adalah satu
kelas turunan BaseSender. Logika laporan tidak perlu tahu channel apa yang
dipakai; cukup memanggil check(), identity(), dan send(text).
"""

from __future__ import annotations

from pathlib import Path


class SenderError(Exception):
    """Pengiriman/cek ke channel gagal (exit code 4)."""


class BaseSender:
    #: nama yang dipakai di REPORT_SENDER / --sender
    name: str = ""
    #: label manusiawi untuk pratinjau, mis. "Slack (#channel lewat webhook)"
    label: str = ""
    #: True bila pesan tampil atas nama akun pribadi pengirim
    personal_identity: bool = False
    #: True bila channel bisa melampirkan gambar di bawah teks laporan
    supports_attachments: bool = False

    def check(self) -> dict:
        """Cek konfigurasi & koneksi TANPA mengirim pesan."""
        raise NotImplementedError

    def identity(self) -> dict:
        """Kembalikan identitas pengirim: {"personal": bool, "nama": str, ...}."""
        raise NotImplementedError

    def send(self, text: str, attachment: Path | None = None) -> dict:
        """Kirim teks laporan, dengan gambar terlampir di bawahnya bila ada.

        Kembalikan ringkasan hasil (tanpa kredensial).
        """
        raise NotImplementedError


def slack_escape(text: str) -> str:
    """Escape karakter kontrol Slack (&, <, >) sesuai format teks Slack."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
