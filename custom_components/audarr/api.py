"""Small async client for Audarr's REST API (https://github.com/apristel/audarr)."""
from __future__ import annotations

import json as _json
from typing import Any

import aiohttp


class AudarrError(Exception):
    """Audarr could not be reached or answered with an error."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class AudarrAuthError(AudarrError):
    """The API key was refused."""


class AudarrClient:
    def __init__(self, session: aiohttp.ClientSession, url: str, api_key: str) -> None:
        self._s = session
        self.url = url.rstrip("/")
        self._key = api_key

    async def request(self, method: str, path: str, json: Any = None, params: dict | None = None,
                      raw: bool = False, timeout: int = 30) -> Any:
        try:
            async with self._s.request(method, f"{self.url}/api/v1{path}", json=json, params=params,
                                       headers={"X-Api-Key": self._key, "Accept": "application/json"},
                                       timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                if r.status in (401, 403):
                    raise AudarrAuthError("Audarr refused the API key")
                if raw:
                    if r.status != 200:
                        raise AudarrError(f"HTTP {r.status}")
                    return await r.read(), r.headers.get("Content-Type", "image/jpeg")
                raw_body = await r.read()
                try:
                    body = _json.loads(raw_body) if raw_body else None
                except ValueError:
                    body = None
                if r.status >= 400:
                    msg = body.get("error") if isinstance(body, dict) else None
                    raise AudarrError(msg or f"HTTP {r.status}", status=r.status)
                return body
        except aiohttp.ClientError as e:
            raise AudarrError(f"cannot reach Audarr at {self.url}: {e}") from e
        except TimeoutError as e:
            raise AudarrError(f"Audarr at {self.url} did not answer in time") from e

    # ---- reads
    async def status(self) -> dict:
        return await self.request("GET", "/system/status")

    async def summary(self) -> dict:
        return await self.request("GET", "/summary")

    async def calendar(self, start: str, end: str) -> list:
        return await self.request("GET", "/calendar", params={"start": start, "end": end})

    async def wanted(self, limit: int = 100) -> list:
        r = await self.request("GET", "/wanted/missing", params={"pageSize": limit})
        return r.get("records", r) if isinstance(r, dict) else r

    async def lookup(self, term: str) -> list:
        return await self.request("GET", "/artist/lookup", params={"term": term})

    async def cover(self, kind: str, item_id: int) -> tuple[bytes, str]:
        return await self.request("GET", f"/mediacover/{kind}/{int(item_id)}", raw=True)

    async def lookup_cover(self, name: str) -> tuple[bytes, str]:
        return await self.request("GET", "/mediacover/lookup", params={"name": name}, raw=True)

    # ---- writes
    async def command(self, name: str, **body) -> dict:
        return await self.request("POST", "/command", json={"name": name, **body})

    async def add_artist(self, body: dict) -> dict:
        return await self.request("POST", "/artist", json=body)

    async def defaults(self) -> dict:
        roots = await self.request("GET", "/rootfolder")
        qp = await self.request("GET", "/qualityprofile")
        mp = await self.request("GET", "/metadataprofile")
        return {"roots": roots, "quality_profiles": qp, "metadata_profiles": mp}

    async def monitor_albums(self, ids: list[int], monitored: bool) -> dict:
        return await self.request("PUT", "/album/monitor", json={"ids": ids, "monitored": monitored})

    async def artist_albums(self, artist_ids: list[int], mode: str) -> dict:
        return await self.request("PUT", "/artist/editor", json={"ids": artist_ids, "albums": mode})

    async def remove_from_queue(self, queue_id: int, blocklist: bool) -> dict:
        return await self.request("DELETE", f"/queue/{int(queue_id)}",
                                  params={"blocklist": "true" if blocklist else "false", "removeFromClient": "true"})

    async def import_anyway(self, queue_id: int) -> dict:
        return await self.request("POST", f"/queue/{int(queue_id)}/import", json={"force": True}, timeout=300)

    async def notifications(self) -> list:
        return await self.request("GET", "/notification")

    async def ensure_webhook(self, url: str, name: str = "Home Assistant") -> None:
        """Point one Audarr webhook connection at Home Assistant (created once, updated if the URL changed)."""
        body = {"name": name, "kind": "webhook", "enabled": True, "on_grab": True, "on_import": True,
                "on_failure": True, "settings": {"url": url, "method": "POST"}}
        for n in await self.notifications():
            if n.get("name") == name and n.get("kind") == "webhook":
                if (n.get("settings") or {}).get("url") != url or not n.get("enabled"):
                    await self.request("PUT", f"/notification/{n['id']}", json=body)
                return
        await self.request("POST", "/notification", json=body)

    async def remove_webhook(self, name: str = "Home Assistant") -> None:
        for n in await self.notifications():
            if n.get("name") == name and n.get("kind") == "webhook":
                await self.request("DELETE", f"/notification/{n['id']}")
