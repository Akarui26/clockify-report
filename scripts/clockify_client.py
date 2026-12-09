"""Klien Clockify API v1 (read-only).

Endpoint yang dipakai:
  GET /user
  GET /workspaces/{workspaceId}/user/{userId}/time-entries
      ?start=..&end=..&hydrated=true&page=N&page-size=M
"""

from __future__ import annotations

from datetime import datetime

from common import HttpError, http_request, parse_json, require_env, to_utc_z

BASE_URL = "https://api.clockify.me/api/v1"
PAGE_SIZE = 200
MAX_PAGES = 10  # pengaman: 10 x 200 entri jauh di atas kebutuhan satu hari


class ClockifyClient:
    SERVICE = "Clockify"

    def __init__(self, api_key: str, base_url: str = BASE_URL):
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    @classmethod
    def from_env(cls) -> "ClockifyClient":
        return cls(require_env("CLOCKIFY_API_KEY"))

    def _get(self, path: str, params: dict[str, object] | None = None):
        _, body, _ = http_request(
            self.SERVICE,
            "GET",
            f"{self._base_url}{path}",
            headers={"X-Api-Key": self._api_key},
            params=params,
        )
        return parse_json(self.SERVICE, body)

    def get_user(self) -> dict:
        user = self._get("/user")
        if not isinstance(user, dict) or not user.get("id"):
            raise HttpError(self.SERVICE, None, "respons /user tidak berisi id")
        return user

    @staticmethod
    def workspace_id(user: dict) -> str:
        ws = user.get("activeWorkspace") or user.get("defaultWorkspace")
        if not ws:
            raise HttpError(ClockifyClient.SERVICE, None, "user tidak punya activeWorkspace")
        return ws

    def get_time_entries(
        self, workspace_id: str, user_id: str, start: datetime, end: datetime
    ) -> list[dict]:
        """Ambil semua time entry (hydrated) dalam rentang, dengan paginasi.

        Paginasi berhenti saat halaman kosong atau lebih kecil dari ukuran
        halaman pertama, sehingga tetap aman bila server membatasi page-size.
        """
        path = f"/workspaces/{workspace_id}/user/{user_id}/time-entries"
        entries: list[dict] = []
        first_page_len: int | None = None
        for page in range(1, MAX_PAGES + 1):
            batch = self._get(
                path,
                {
                    "start": to_utc_z(start),
                    "end": to_utc_z(end),
                    "hydrated": "true",
                    "page": page,
                    "page-size": PAGE_SIZE,
                },
            )
            if not isinstance(batch, list):
                raise HttpError(self.SERVICE, None, "respons time-entries bukan daftar")
            if not batch:
                break
            entries.extend(batch)
            if first_page_len is None:
                first_page_len = len(batch)
            if len(batch) < first_page_len or len(batch) < min(PAGE_SIZE, 50):
                break
        # Buang duplikat bila server mengabaikan parameter page.
        seen: set[str] = set()
        unique = []
        for item in entries:
            key = item.get("id") or id(item)
            if key in seen:
                continue
            seen.add(key)
            unique.append(item)
        return unique
