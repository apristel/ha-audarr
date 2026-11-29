"""Tells you when a newer Audarr release is out on GitHub (installing is done the usual way: Docker pull / installer)."""
from __future__ import annotations

from datetime import timedelta
import logging

import aiohttp

from homeassistant.components.update import UpdateEntity, UpdateEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import GITHUB_LATEST
from .entity import AudarrEntity

_LOGGER = logging.getLogger(__name__)
SCAN_INTERVAL = timedelta(hours=6)


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([AudarrUpdate(entry.runtime_data.coordinator)], update_before_add=True)


class AudarrUpdate(AudarrEntity, UpdateEntity):
    _attr_supported_features = UpdateEntityFeature.RELEASE_NOTES
    _attr_title = "Audarr"
    _attr_name = None                              # the device's own name: update.audarr

    def __init__(self, c) -> None:
        super().__init__(c, "update")
        self._attr_translation_key = None
        self._latest: str | None = None
        self._notes: str | None = None
        self._url: str | None = None

    @property
    def should_poll(self) -> bool:                 # checks GitHub on its own schedule (SCAN_INTERVAL), not Audarr's
        return True

    @property
    def installed_version(self) -> str | None:
        return self.data.get("version")

    @property
    def latest_version(self) -> str | None:
        return self._latest or self.installed_version

    @property
    def release_url(self) -> str | None:
        return self._url

    async def async_release_notes(self) -> str | None:
        return self._notes

    async def async_update(self) -> None:
        try:
            async with async_get_clientsession(self.hass).get(
                    GITHUB_LATEST, headers={"Accept": "application/vnd.github+json"}, timeout=aiohttp.ClientTimeout(total=20)) as r:
                if r.status != 200:
                    return
                j = await r.json()
        except (aiohttp.ClientError, TimeoutError) as e:
            _LOGGER.debug("GitHub check failed: %s", e)
            return
        self._latest = str(j.get("tag_name") or "").lstrip("v") or None
        self._notes = j.get("body")
        self._url = j.get("html_url")
