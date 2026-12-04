"""Library numbers, queue, health, last import, next release and ripping as sensors."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfInformation
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import AudarrEntity


@dataclass(frozen=True, kw_only=True)
class AudarrSensorDescription(SensorEntityDescription):
    value: Callable[[dict], Any]
    attrs: Callable[[dict], dict] | None = None


def _lib(k):
    return lambda d: (d.get("library") or {}).get(k)


def _last(d: dict) -> dict:
    return (d.get("recent") or [{}])[0] or {}


def _next(d: dict) -> dict:
    return (d.get("upcoming") or [{}])[0] or {}


def _date(s: str | None) -> date | None:
    try:
        return date.fromisoformat((s or "")[:10]) if s and len(s) >= 10 else None
    except ValueError:
        return None


def _rip(d: dict) -> dict:
    st = (d.get("ripping") or {}).get("stations") or []
    busy = next((s for s in st if s.get("job") and s["job"].get("state") in ("queued", "ripping", "rereading", "finalizing")), None)
    return busy or (st[0] if st else {})


COUNT = {"state_class": SensorStateClass.MEASUREMENT}
SENSORS: tuple[AudarrSensorDescription, ...] = (
    AudarrSensorDescription(key="buddies_connected", icon="mdi:account-multiple-check", native_unit_of_measurement="buddies",
                            value=lambda d: sum(bool(b.get("online") and b.get("status")=="active") for b in (d.get("buddies") or {}).get("connections", [])), **COUNT),
    AudarrSensorDescription(key="artists", icon="mdi:account-music", native_unit_of_measurement="artists", value=_lib("artists"), **COUNT),
    AudarrSensorDescription(key="albums", icon="mdi:album", native_unit_of_measurement="albums", value=_lib("albums"), **COUNT),
    AudarrSensorDescription(key="monitored_albums", icon="mdi:bookmark-music", native_unit_of_measurement="albums",
                            value=_lib("monitored"), **COUNT),
    AudarrSensorDescription(key="track_files", icon="mdi:music-note", native_unit_of_measurement="tracks", value=_lib("files"), **COUNT),
    AudarrSensorDescription(key="library_size", device_class=SensorDeviceClass.DATA_SIZE,
                            native_unit_of_measurement=UnitOfInformation.BYTES,
                            suggested_unit_of_measurement=UnitOfInformation.GIGABYTES, suggested_display_precision=1,
                            value=_lib("size"), **COUNT),
    AudarrSensorDescription(key="missing_albums", icon="mdi:album-off", native_unit_of_measurement="albums",
                            value=_lib("missing"), **COUNT),
    AudarrSensorDescription(key="cutoff_unmet", icon="mdi:arrow-up-bold-circle-outline", native_unit_of_measurement="albums",
                            value=_lib("cutoff_unmet"), **COUNT),
    AudarrSensorDescription(key="wrong_files", icon="mdi:file-alert-outline", native_unit_of_measurement="albums",
                            value=_lib("wrong_files"), **COUNT),
    AudarrSensorDescription(key="downloading", icon="mdi:download", native_unit_of_measurement="downloads",
                            value=lambda d: d.get("downloading"),
                            attrs=lambda d: {"items": [{k: q.get(k) for k in ("id", "artist_name", "album_title", "title", "status",
                                                                              "progress", "eta", "quality_title")}
                                                       for q in (d.get("queue") or []) if q.get("status") in ("queued", "downloading")][:10]},
                            **COUNT),
    AudarrSensorDescription(key="blocked_downloads", icon="mdi:download-off", native_unit_of_measurement="downloads",
                            value=_lib("blocked"),
                            attrs=lambda d: {"items": [{k: q.get(k) for k in ("id", "artist_name", "album_title", "title", "status_message")}
                                                       for q in (d.get("queue") or []) if q.get("status") == "blocked"][:10]},
                            **COUNT),
    AudarrSensorDescription(key="health_issues", icon="mdi:stethoscope", native_unit_of_measurement="issues",
                            value=lambda d: len(d.get("health") or []),
                            attrs=lambda d: {"issues": [f"{h.get('source')}: {h.get('message')}" for h in d.get("health") or []]},
                            **COUNT),
    AudarrSensorDescription(key="last_import", icon="mdi:album",
                            value=lambda d: (f"{_last(d).get('artist')} – {_last(d).get('album')}"[:250] if _last(d).get("album") else None),
                            attrs=lambda d: {"artist": _last(d).get("artist"), "album": _last(d).get("album"),
                                             "year": _last(d).get("year"), "quality": _last(d).get("quality"),
                                             "how": "CD rip" if _last(d).get("event") == "ripped" else "download",
                                             "album_id": _last(d).get("album_id"),
                                             "imported_at": datetime.fromtimestamp(_last(d)["date"], timezone.utc).isoformat()
                                             if _last(d).get("date") else None}),
    AudarrSensorDescription(key="next_release", device_class=SensorDeviceClass.DATE,
                            value=lambda d: _date(_next(d).get("release_date")),
                            attrs=lambda d: {"artist": _next(d).get("artist_name"), "album": _next(d).get("title"),
                                             "type": _next(d).get("album_type"), "album_id": _next(d).get("id")}),
    AudarrSensorDescription(key="rip_status", icon="mdi:disc-player",
                            value=lambda d: ((_rip(d).get("job") or {}).get("state") or ("online" if _rip(d).get("online") else "offline"))
                            if _rip(d) else None,
                            attrs=lambda d: {"station": _rip(d).get("name"), "progress": _rip(d).get("progress"),
                                             "message": (_rip(d).get("job") or {}).get("message"),
                                             "album_id": (_rip(d).get("job") or {}).get("album_id")}),
    AudarrSensorDescription(key="version", icon="mdi:information-outline", entity_category=EntityCategory.DIAGNOSTIC,
                            value=lambda d: d.get("version")),
)


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    coord = entry.runtime_data.coordinator
    async_add_entities(AudarrSensor(coord, d) for d in SENSORS)


class AudarrSensor(AudarrEntity, SensorEntity):
    entity_description: AudarrSensorDescription

    def __init__(self, coordinator, description: AudarrSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self):
        return self.entity_description.value(self.data)

    @property
    def extra_state_attributes(self) -> dict | None:
        a = self.entity_description.attrs(self.data) if self.entity_description.attrs else None
        if a and self.entity_description.key in ("last_import", "next_release", "rip_status") and a.get("album_id"):
            a["entity_picture"] = self.cover_url("album", a["album_id"])
        return a

    @property
    def entity_picture(self) -> str | None:
        if self.entity_description.key in ("last_import", "next_release"):
            a = self.entity_description.attrs(self.data)
            return self.cover_url("album", a.get("album_id")) if a.get("album_id") else None
        return None
