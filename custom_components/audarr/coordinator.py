"""Keeps one Audarr summary fresh for every entity and the card."""
from __future__ import annotations

from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import AudarrAuthError, AudarrClient, AudarrError
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


class AudarrCoordinator(DataUpdateCoordinator[dict]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: AudarrClient, interval: int) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry, update_interval=timedelta(seconds=interval))
        self.client = client
        self._legacy_buddies = True
        self._audarr_version = None

    async def _async_update_data(self) -> dict:
        try:
            data = await self.client.summary()
            if data.get("version") != self._audarr_version:
                self._legacy_buddies = True
                self._audarr_version = data.get("version")
            if "buddies" not in data and self._legacy_buddies:
                try:
                    state = await self.client.request("GET", "/buddies", timeout=10)
                    data["buddies"] = {"enabled": True, "connections": state.get("buddies", [])}
                except AudarrAuthError:
                    raise
                except AudarrError as error:
                    if error.status == 404:
                        self._legacy_buddies = False
                    data["buddies"] = {"enabled": False, "connections": []}
            return data
        except AudarrAuthError as e:
            raise ConfigEntryAuthFailed(str(e)) from e
        except AudarrError as e:
            raise UpdateFailed(str(e)) from e
