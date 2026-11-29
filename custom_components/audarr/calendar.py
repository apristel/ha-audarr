"""Upcoming (and recent) album releases of the artists in Audarr."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import AudarrError
from .entity import AudarrEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([AudarrCalendar(entry.runtime_data.coordinator)])


def _event(a: dict) -> CalendarEvent | None:
    try:
        d = date.fromisoformat((a.get("release_date") or "")[:10])
    except ValueError:
        return None
    kind = a.get("album_type") or "Album"
    return CalendarEvent(start=d, end=d + timedelta(days=1), summary=f"{a.get('artist_name')} – {a.get('title')}",
                         description=f"{kind}{' (monitored)' if a.get('monitored') else ''}", uid=f"audarr-album-{a.get('id')}")


class AudarrCalendar(AudarrEntity, CalendarEntity):
    _attr_icon = "mdi:calendar-music"

    def __init__(self, c) -> None:
        super().__init__(c, "releases")

    @property
    def event(self) -> CalendarEvent | None:
        nxt = (self.data.get("upcoming") or [None])[0]
        return _event(nxt) if nxt else None

    async def async_get_events(self, hass: HomeAssistant, start_date: datetime, end_date: datetime) -> list[CalendarEvent]:
        try:
            rows = await self.coordinator.client.calendar(start_date.date().isoformat(), end_date.date().isoformat())
        except AudarrError:
            return []
        return [e for e in (_event(a) for a in rows or []) if e]
