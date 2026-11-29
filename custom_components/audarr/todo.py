"""Wanted albums as a to-do list. Ticking an album off asks Audarr to search for it right away."""
from __future__ import annotations

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import AudarrError
from .entity import AudarrEntity

LIMIT = 100


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([AudarrWanted(entry.runtime_data.coordinator)])


class AudarrWanted(AudarrEntity, TodoListEntity):
    _attr_icon = "mdi:playlist-music"
    _attr_supported_features = TodoListEntityFeature.UPDATE_TODO_ITEM

    def __init__(self, c) -> None:
        super().__init__(c, "wanted")
        self._items: list[TodoItem] = []
        self._searching: set[str] = set()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        await self._load()

    @callback
    def _handle_coordinator_update(self) -> None:
        self.hass.async_create_task(self._load())
        super()._handle_coordinator_update()

    async def _load(self) -> None:
        try:
            rows = await self.coordinator.client.wanted(LIMIT)
        except AudarrError:
            return
        items = []
        for a in rows or []:
            uid = str(a.get("id"))
            year = (a.get("release_date") or "")[:4]
            items.append(TodoItem(uid=uid, summary=f"{a.get('artist_name')} – {a.get('title')}" + (f" ({year})" if year else ""),
                                  status=TodoItemStatus.COMPLETED if uid in self._searching else TodoItemStatus.NEEDS_ACTION,
                                  description="Searching…" if uid in self._searching else (a.get("album_type") or None)))
        self._items = items
        self.async_write_ha_state()

    @property
    def todo_items(self) -> list[TodoItem]:
        return self._items

    async def async_update_todo_item(self, item: TodoItem) -> None:
        if item.status == TodoItemStatus.COMPLETED and item.uid:
            try:
                await self.coordinator.client.command("AlbumSearch", album_ids=[int(item.uid)])
            except AudarrError as e:
                raise HomeAssistantError(f"Audarr: {e}") from e
            self._searching.add(item.uid)          # stays ticked ("Searching…") until it's imported and leaves the list
        elif item.uid in self._searching:
            self._searching.discard(item.uid)
        await self._load()
