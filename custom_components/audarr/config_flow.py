"""UI setup: Audarr's address + API key, checked before saving."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import AudarrAuthError, AudarrClient, AudarrError
from .const import CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN


def _norm(url: str) -> str:
    url = (url or "").strip().rstrip("/")
    if url and "://" not in url:
        url = "http://" + url
    return url


class AudarrConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _check(self, url: str, key: str) -> tuple[dict | None, dict]:
        errors: dict[str, str] = {}
        try:
            st = await AudarrClient(async_get_clientsession(self.hass), url, key).status()
            if not isinstance(st, dict) or st.get("appName") != "Audarr":
                errors["base"] = "not_audarr"
                return None, errors
            return st, errors
        except AudarrAuthError:
            errors["base"] = "invalid_auth"
        except AudarrError:
            errors["base"] = "cannot_connect"
        return None, errors

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            url = _norm(user_input[CONF_URL])
            st, errors = await self._check(url, user_input[CONF_API_KEY])
            if st:
                await self.async_set_unique_id(url.lower())
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=st.get("instanceName") or "Audarr",
                                               data={CONF_URL: url, CONF_API_KEY: user_input[CONF_API_KEY]})
        schema = vol.Schema({
            vol.Required(CONF_URL, default=(user_input or {}).get(CONF_URL, "http://")): str,
            vol.Required(CONF_API_KEY): str,
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            st, errors = await self._check(entry.data[CONF_URL], user_input[CONF_API_KEY])
            if st:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_API_KEY: user_input[CONF_API_KEY]})
        return self.async_show_form(step_id="reauth_confirm", data_schema=vol.Schema({vol.Required(CONF_API_KEY): str}),
                                    errors=errors)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            url = _norm(user_input[CONF_URL])
            st, errors = await self._check(url, user_input[CONF_API_KEY])
            if st:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_URL: url,
                                                                               CONF_API_KEY: user_input[CONF_API_KEY]})
        schema = vol.Schema({vol.Required(CONF_URL, default=entry.data[CONF_URL]): str,
                             vol.Required(CONF_API_KEY, default=entry.data[CONF_API_KEY]): str})
        return self.async_show_form(step_id="reconfigure", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return AudarrOptionsFlow()


class AudarrOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        cur = self.config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        return self.async_show_form(step_id="init", data_schema=vol.Schema({
            vol.Required(CONF_SCAN_INTERVAL, default=cur): vol.All(vol.Coerce(int), vol.Range(min=10, max=600)),
        }))
