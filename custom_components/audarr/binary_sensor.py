"""Problem (health), ripping now, ripping station online."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import AudarrEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    c = entry.runtime_data.coordinator
    async_add_entities([AudarrProblem(c), AudarrRipping(c), AudarrStationOnline(c)])


class AudarrProblem(AudarrEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, c) -> None:
        super().__init__(c, "problem")

    @property
    def is_on(self) -> bool:
        return not self.data.get("healthy", True)

    @property
    def extra_state_attributes(self) -> dict:
        return {"issues": [f"{h.get('source')}: {h.get('message')}" for h in self.data.get("health") or []]}


class AudarrRipping(AudarrEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_icon = "mdi:disc"

    def __init__(self, c) -> None:
        super().__init__(c, "ripping")

    @property
    def is_on(self) -> bool:
        return bool((self.data.get("ripping") or {}).get("active"))


class AudarrStationOnline(AudarrEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, c) -> None:
        super().__init__(c, "station_online")

    @property
    def is_on(self) -> bool:
        return any(s.get("online") for s in (self.data.get("ripping") or {}).get("stations") or [])

    @property
    def extra_state_attributes(self) -> dict:
        return {"stations": [{"name": s.get("name"), "online": s.get("online")}
                             for s in (self.data.get("ripping") or {}).get("stations") or []]}
