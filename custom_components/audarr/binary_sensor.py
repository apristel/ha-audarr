"""Problem (health), ripping now, ripping station online."""
from __future__ import annotations
from datetime import timedelta
import re
import time

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.components.http.auth import async_sign_path
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import AudarrEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    c = entry.runtime_data.coordinator
    async_add_entities([AudarrProblem(c), AudarrRipping(c), AudarrStationOnline(c)])
    known = set()

    @callback
    def add_buddies():
        entities = []
        for buddy in ((c.data or {}).get("buddies") or {}).get("connections", []):
            if buddy["id"] not in known:
                known.add(buddy["id"]); entities.append(AudarrBuddyConnected(c, buddy))
        if entities: async_add_entities(entities)
    add_buddies()
    entry.async_on_unload(c.async_add_listener(add_buddies))


class AudarrBuddyConnected(AudarrEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_icon = "mdi:account-music"

    def __init__(self, coordinator, buddy):
        super().__init__(coordinator, f"buddy_{buddy['id']}_connected")
        self._bid = buddy["id"]
        self._attr_translation_key = None
        self._last_name = buddy.get("name") or "Buddy"
        self._picture = None; self._picture_key = None; self._picture_expiry = 0

    @property
    def buddy(self):
        return next((b for b in (self.data.get("buddies") or {}).get("connections", []) if b["id"] == self._bid), None)

    @property
    def name(self):
        if self.buddy: self._last_name = self.buddy.get("name") or self._last_name
        return self._last_name + " connected"

    @property
    def available(self):
        return super().available and bool(self.buddy) and bool((self.data.get("buddies") or {}).get("enabled"))

    @property
    def is_on(self):
        return bool(self.buddy and self.buddy.get("status") == "active" and self.buddy.get("online"))

    @property
    def entity_picture(self):
        version = (self.buddy or {}).get("avatar_hash")
        if not isinstance(version,str) or not re.fullmatch(r"[0-9a-f]{64}",version) or not self.hass: return None
        if version != self._picture_key or time.monotonic() >= self._picture_expiry:
            path = f"/api/audarr/{self.coordinator.config_entry.entry_id}/buddy/{self._bid}/avatar?v={version}"
            self._picture = async_sign_path(self.hass, path, timedelta(hours=2))
            self._picture_key = version; self._picture_expiry = time.monotonic() + 3600
        return self._picture

    @property
    def extra_state_attributes(self):
        buddy = self.buddy or {}
        return {k: buddy.get(k) for k in ("id", "status", "last_seen", "connection_message", "peer_name")}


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
