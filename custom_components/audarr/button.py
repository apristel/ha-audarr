"""One-press Audarr tasks."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import AudarrError
from .entity import AudarrEntity

BUTTONS = [  # key, Audarr command, icon, config-category
    ("rss_sync", "RssSync", "mdi:rss", False),
    ("search_missing", "MissingAlbumSearch", "mdi:magnify", False),
    ("refresh_artists", "RefreshAllArtists", "mdi:refresh", True),
    ("rescan_library", "RescanLibrary", "mdi:folder-refresh-outline", True),
    ("backup", "Backup", "mdi:backup-restore", True),
]


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    c = entry.runtime_data.coordinator
    async_add_entities(AudarrButton(c, *b) for b in BUTTONS)


class AudarrButton(AudarrEntity, ButtonEntity):
    def __init__(self, c, key: str, command: str, icon: str, config: bool) -> None:
        super().__init__(c, key)
        self._command = command
        self._attr_icon = icon
        if config:
            self._attr_entity_category = EntityCategory.CONFIG

    async def async_press(self) -> None:
        try:
            await self.coordinator.client.command(self._command)
        except AudarrError as e:
            raise HomeAssistantError(f"Audarr: {e}") from e
        await self.coordinator.async_request_refresh()
