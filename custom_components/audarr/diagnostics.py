"""Diagnostics download (Settings › Devices › Audarr › Download diagnostics) — the API key is never included."""
from __future__ import annotations

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant

TO_REDACT = {CONF_API_KEY, "webhook_id", "path"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry) -> dict:
    d = entry.runtime_data
    return {"entry": async_redact_data(dict(entry.data), TO_REDACT), "options": dict(entry.options),
            "summary": async_redact_data(d.coordinator.data or {}, TO_REDACT),
            "last_update_success": d.coordinator.last_update_success}
