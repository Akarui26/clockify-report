"""Adaptor Slack dengan User Token (produksi: terkirim atas nama akun sendiri).

Env var:
  SLACK_USER_TOKEN  - user token (xoxp-...) milik orang yang melapor.
                      User Token Scopes: chat:write, files:write, users:read, users:read.email
Channel tujuan: lihat common.channel_setting() — env SLACK_CHANNEL_ID >
pengaturan pribadi (~/.daily-report/config.json, diisi --set-channel) > config.json tim.

API: auth.test (tanpa scope), users.info (users:read + users:read.email),
     chat.postMessage (chat:write).
"""

from __future__ import annotations

import json
from pathlib import Path

from common import (
    HttpError,
    channel_setting,
    describe_channel,
    http_request,
    parse_json,
    require_env,
)

from .base import BaseSender, SenderError, slack_escape

API_BASE = "https://slack.com/api"
REQUIRED_SCOPES = {"chat:write", "files:write", "users:read", "users:read.email"}


class SlackUserSender(BaseSender):
    name = "slack_user"
    label = "Slack (user token, atas nama akun sendiri)"
    personal_identity = True
    supports_attachments = True

    def __init__(self):
        self._token = require_env("SLACK_USER_TOKEN")
        self._channel_info = channel_setting()
        self._channel = self._channel_info["id"]
        # xoxe.xoxp- = user token dari app dengan token rotation (kedaluwarsa ~12 jam).
        self.rotating = self._token.startswith("xoxe.xoxp-")
        if not (self._token.startswith("xoxp-") or self.rotating):
            raise SenderError(
                "SLACK_USER_TOKEN harus user token (diawali xoxp-). "
                "Bot token (xoxb-) akan mengirim atas nama bot, bukan akun Anda."
            )
        self._identity_cache: dict | None = None
        self._scopes: set[str] | None = None

    # -- helper -------------------------------------------------------------
    def _call(self, method: str, http_method: str = "POST", **kwargs) -> dict:
        try:
            _, body, headers = http_request(
                f"Slack {method}",
                http_method,
                f"{API_BASE}/{method}",
                headers={"Authorization": f"Bearer {self._token}"},
                **kwargs,
            )
        except HttpError as exc:
            raise SenderError(str(exc)) from None
        scopes = {k.lower(): v for k, v in headers.items()}.get("x-oauth-scopes")
        if scopes is not None:
            self._scopes = {s.strip() for s in scopes.split(",") if s.strip()}
        data = parse_json(f"Slack {method}", body)
        if not data.get("ok"):
            raise SenderError(f"Slack {method}: {data.get('error', 'unknown_error')}")
        return data

    # -- interface ----------------------------------------------------------
    def identity(self) -> dict:
        if self._identity_cache is not None:
            return self._identity_cache
        auth = self._call("auth.test")
        identity = {
            "personal": True,
            "user_id": auth.get("user_id"),
            "handle": auth.get("user"),
            "workspace": auth.get("team"),
            "nama": auth.get("user") or "",
            "nama_lengkap": "",
            "email": "",
        }
        try:
            info = self._call("users.info", "GET", params={"user": auth.get("user_id")})
            user = info.get("user") or {}
            profile = user.get("profile") or {}
            real_name = (profile.get("real_name") or user.get("real_name") or "").strip()
            if real_name:
                identity["nama"] = real_name
                identity["nama_lengkap"] = real_name
            # email butuh scope users:read.email
            identity["email"] = (profile.get("email") or "").strip()
        except SenderError as exc:
            identity["catatan"] = (
                f"Profil Slack tidak terbaca ({exc}); pastikan scope users:read dan users:read.email."
            )
        self._identity_cache = identity
        return identity

    def check(self) -> dict:
        identity = self.identity()
        missing = sorted(REQUIRED_SCOPES - (self._scopes or set()))
        if missing:
            raise SenderError(
                "Token Slack belum punya scope: " + ", ".join(missing)
                + ". Tambahkan di User Token Scopes lalu Reinstall app."
            )
        return {
            "ok": True,
            "scope": sorted(self._scopes or []),
            "sender": self.name,
            "workspace": identity.get("workspace"),
            "akun": identity.get("nama"),
            "channel": describe_channel(self._channel_info),
            "catatan": "Token valid. Pastikan akun ini sudah bergabung ke channel tujuan.",
            "peringatan": (
                "Token rotation aktif (xoxe.xoxp-): token kedaluwarsa sekitar 12 jam. "
                "Pakai app tanpa token rotation agar token tidak perlu diperbarui."
            )
            if self.rotating
            else None,
        }

    def send(self, text: str, attachment: Path | None = None) -> dict:
        if attachment is not None:
            return self._send_with_image(text, attachment)
        data = self._call(
            "chat.postMessage",
            json_body={
                "channel": self._channel,
                "text": slack_escape(text),
                "unfurl_links": False,
                "unfurl_media": False,
            },
        )
        return {
            "ok": True,
            "sender": self.name,
            "channel": data.get("channel"),
            "ts": data.get("ts"),
            "dikirim_sebagai": self.identity().get("nama"),
        }

    def _send_with_image(self, text: str, image: Path) -> dict:
        """Satu pesan: teks laporan di atas, gambar terlampir di bawahnya.

        Alur Slack Files API (scope files:write):
          1. files.getUploadURLExternal  -> upload_url, file_id
          2. POST isi file ke upload_url
          3. files.completeUploadExternal (channel_id + initial_comment = teks laporan)
        """
        content = image.read_bytes()
        step1 = self._call(
            "files.getUploadURLExternal",
            form_body={"filename": image.name, "length": str(len(content))},
        )
        upload_url, file_id = step1.get("upload_url"), step1.get("file_id")
        if not upload_url or not file_id:
            raise SenderError("Slack files.getUploadURLExternal: upload_url/file_id tidak ada")

        try:
            status, body, _ = http_request(
                "Slack upload", "POST", upload_url, raw_body=content, timeout=60
            )
        except HttpError as exc:
            raise SenderError(str(exc)) from None
        if status != 200:
            raise SenderError(f"Slack upload: HTTP {status}: {body[:200]}")

        title = f"Screenshot Clockify - {image.name}"
        self._call(
            "files.completeUploadExternal",
            form_body={
                "files": json.dumps([{"id": file_id, "title": title}]),
                "channel_id": self._channel,
                "initial_comment": slack_escape(text),
            },
        )
        return {
            "ok": True,
            "sender": self.name,
            "channel": describe_channel(self._channel_info),
            "lampiran": image.name,
            "dikirim_sebagai": self.identity().get("nama"),
        }
