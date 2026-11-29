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

    async def _async_update_data(self) -> dict:
        try:
            return await self.client.summary()
        except AudarrAuthError as e:
            raise ConfigEntryAuthFailed(str(e)) from e
        except AudarrError as e:
            raise UpdateFailed(str(e)) from e
