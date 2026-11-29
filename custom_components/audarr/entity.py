"""Shared base: every Audarr entity hangs off one device and reads the coordinator's summary."""
from __future__ import annotations

from homeassistant.const import CONF_URL
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import AudarrCoordinator


class AudarrEntity(CoordinatorEntity[AudarrCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: AudarrCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, manufacturer="apristel", model="Audarr",
            sw_version=(coordinator.data or {}).get("version"), configuration_url=entry.data[CONF_URL],
            entry_type=DeviceEntryType.SERVICE)

    @property
    def data(self) -> dict:
        return self.coordinator.data or {}

    def cover_url(self, kind: str, item_id) -> str | None:
        return f"/api/audarr/{self.coordinator.config_entry.entry_id}/cover/{kind}/{int(item_id)}" if item_id else None
