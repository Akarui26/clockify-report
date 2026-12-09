"""Adaptor Slack Incoming Webhook (tahap uji coba).

Env var: SLACK_WEBHOOK_URL (webhook yang dibuat untuk channel tujuan,
mis. #testing-report-automation).

Catatan: pesan webhook tampil atas nama APLIKASI webhook, bukan akun
pribadi pengirim. Untuk produksi pakai adaptor slack_user.
"""

from __future__ import annotations

from common import HttpError, http_request, require_env

from .base import BaseSender, SenderError, slack_escape

_ALLOWED_PREFIX = "https://hooks.slack.com/"


class SlackWebhookSender(BaseSender):
    name = "slack_webhook"
    label = "Slack (incoming webhook)"
    personal_identity = False

    def __init__(self):
        self._url = require_env("SLACK_WEBHOOK_URL")
        if not self._url.startswith(_ALLOWED_PREFIX):
            raise SenderError("SLACK_WEBHOOK_URL harus diawali https://hooks.slack.com/")

    def check(self) -> dict:
        # Webhook tidak punya endpoint cek; satu-satunya cara memastikan adalah
        # mengirim pesan, jadi di sini hanya validasi format.
        return {
            "ok": True,
            "sender": self.name,
            "catatan": "Format SLACK_WEBHOOK_URL valid. Webhook tidak bisa dicek tanpa mengirim pesan.",
        }

    def identity(self) -> dict:
        return {
            "personal": False,
            "nama": "Aplikasi webhook (bukan akun Slack pribadi)",
        }

    def send(self, text: str, attachment=None) -> dict:
        if attachment is not None:
            raise SenderError(
                "Incoming webhook tidak bisa melampirkan gambar. Pakai REPORT_SENDER=slack_user."
            )
        try:
            status, body, _ = http_request(
                "Slack webhook", "POST", self._url, json_body={"text": slack_escape(text)}
            )
        except HttpError as exc:
            raise SenderError(str(exc)) from None
        if status != 200 or body.strip() != "ok":
            raise SenderError(f"Slack webhook: respons tak terduga (HTTP {status}): {body[:200]}")
        return {"ok": True, "sender": self.name, "dikirim_sebagai": self.identity()["nama"]}
