"""Slot adaptor WhatsApp (BELUM diimplementasikan).

Rencana ekspansi:
- Teks Daily Report sudah berupa teks polos, jadi bisa dikirim apa adanya
  (tanpa slack_escape).
- Kandidat API: WhatsApp Business Cloud API (Meta). Catatan: pesan terkirim
  dari NOMOR BISNIS, bukan nomor pribadi pelapor.
- Env var yang direncanakan (belum dipakai):
    WHATSAPP_TOKEN, WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_TO
- Cara mengaktifkan nanti: implementasikan check(), identity(), send()
  lalu jalankan dengan REPORT_SENDER=whatsapp atau --sender whatsapp.
"""

from __future__ import annotations

from .base import BaseSender, SenderError


class WhatsAppSender(BaseSender):
    name = "whatsapp"
    label = "WhatsApp (belum tersedia)"
    personal_identity = False

    def __init__(self):
        raise SenderError(
            "Adaptor WhatsApp belum diimplementasikan. "
            "Pakai REPORT_SENDER=slack_webhook atau slack_user."
        )

    def check(self) -> dict:  # pragma: no cover - belum tersedia
        raise SenderError("Adaptor WhatsApp belum diimplementasikan.")

    def identity(self) -> dict:  # pragma: no cover
        raise SenderError("Adaptor WhatsApp belum diimplementasikan.")

    def send(self, text: str, attachment=None) -> dict:  # pragma: no cover
        raise SenderError("Adaptor WhatsApp belum diimplementasikan.")
