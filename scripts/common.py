"""Utilitas bersama: error, HTTP (urllib, tanpa dependensi), dan zona waktu WIB.

Kredensial TIDAK pernah ditulis di file ini; dibaca dari environment variable
(Windows: diisi setup.ps1) atau, di macOS, dari Keychain (diisi setup.sh).
Pesan error sengaja tidak memuat URL/token.
"""

from __future__ import annotations

import getpass
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Indonesia tidak memakai DST, jadi offset tetap UTC+7 lebih andal daripada
# zoneinfo (Windows tidak punya database IANA bawaan).
WIB = timezone(timedelta(hours=7), "WIB")

USER_AGENT = "clockify-daily-report/1.0"
DEFAULT_TIMEOUT = 20


class ConfigError(Exception):
    """Konfigurasi/env var kurang atau tidak valid (exit code 2)."""


class HttpError(Exception):
    """Respons HTTP gagal. Tidak pernah memuat URL lengkap atau kredensial."""

    def __init__(self, service: str, status: int | None, detail: str):
        self.service = service
        self.status = status
        self.detail = detail
        label = f"HTTP {status}" if status else "koneksi gagal"
        super().__init__(f"{service}: {label} - {detail}")


SKILL_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = SKILL_ROOT / "config.json"
_config_cache: dict | None = None


KEYCHAIN_SERVICE_PREFIX = "clockify-report."


def _keychain_lookup(name: str) -> str:
    """macOS: baca rahasia dari Keychain (disimpan oleh setup.sh).

    Dipakai karena aplikasi GUI di macOS (mis. Claude desktop yang dibuka dari
    Dock) tidak membaca env var dari ~/.zshrc.
    """
    if sys.platform != "darwin":
        return ""
    account = os.environ.get("USER") or getpass.getuser()
    try:
        result = subprocess.run(
            ["security", "find-generic-password", "-a", account,
             "-s", KEYCHAIN_SERVICE_PREFIX + name, "-w"],
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def require_env(name: str) -> str:
    """Rahasia: env var dulu; di macOS fallback ke Keychain."""
    value = os.environ.get(name, "").strip() or _keychain_lookup(name)
    if not value:
        setup = "setup.sh" if sys.platform == "darwin" else "setup.ps1"
        raise ConfigError(
            f"{name} belum di-set. Jalankan {setup} di folder skill, "
            "lalu buka ulang aplikasi Claude/terminal."
        )
    return value


def load_config() -> dict:
    """Baca config.json bersama (tanpa rahasia). File tidak ada = {}."""
    global _config_cache
    if _config_cache is None:
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except FileNotFoundError:
            data = {}
        except json.JSONDecodeError as exc:
            raise ConfigError(f"config.json tidak valid: {exc}") from None
        _config_cache = data if isinstance(data, dict) else {}
    return _config_cache


def get_setting(env_name: str, config_key: str, default: str | None = None) -> str | None:
    """Env var (bila di-set) mengalahkan config.json; lalu nilai default."""
    value = os.environ.get(env_name, "").strip()
    if value:
        return value
    value = str(load_config().get(config_key) or "").strip()
    return value or default


def require_setting(env_name: str, config_key: str) -> str:
    value = get_setting(env_name, config_key)
    if not value:
        raise ConfigError(
            f"{env_name} belum di-set (env var) dan '{config_key}' kosong di config.json."
        )
    return value


def work_dir() -> Path:
    """Folder kerja harian (answers.json, salinan screenshot): ~/.daily-report."""
    path = Path.home() / ".daily-report"
    path.mkdir(parents=True, exist_ok=True)
    return path


def http_request(
    service: str,
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    params: dict[str, object] | None = None,
    json_body: object | None = None,
    form_body: dict[str, str] | None = None,
    raw_body: bytes | None = None,
    raw_content_type: str = "application/octet-stream",
    timeout: int = DEFAULT_TIMEOUT,
) -> tuple[int, str, dict[str, str]]:
    """Kirim request dan kembalikan (status, body_text, headers).

    Melempar HttpError untuk status >= 400 atau kegagalan jaringan.
    """
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"

    req_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    req_headers.update(headers or {})

    data = None
    if json_body is not None:
        data = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
        req_headers["Content-Type"] = "application/json; charset=utf-8"
    elif form_body is not None:
        data = urllib.parse.urlencode(form_body).encode("utf-8")
        req_headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif raw_body is not None:
        data = raw_body
        req_headers["Content-Type"] = raw_content_type

    request = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return resp.status, body, dict(resp.headers.items())
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        raise HttpError(service, exc.code, _short(body) or exc.reason) from None
    except urllib.error.URLError as exc:
        detail = str(exc.reason)
        if "CERTIFICATE_VERIFY_FAILED" in detail and sys.platform == "darwin":
            detail += (
                " (macOS + Python dari python.org: jalankan 'Install Certificates.command' "
                "di folder Applications/Python 3.x, lalu coba lagi)"
            )
        raise HttpError(service, None, detail) from None
    except TimeoutError:
        raise HttpError(service, None, f"timeout setelah {timeout} detik") from None


def parse_json(service: str, body: str):
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        raise HttpError(service, None, f"respons bukan JSON: {_short(body)}") from None


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def to_utc_z(dt: datetime) -> str:
    """Format ISO-8601 UTC yang dipakai Clockify: yyyy-MM-ddTHH:mm:ssZ."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now_wib() -> datetime:
    return datetime.now(WIB)


def _short(text: str, limit: int = 300) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[:limit] + "..."
