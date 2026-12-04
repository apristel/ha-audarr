"""Audarr for Home Assistant: library, queue, ripping and actions for the Audarr music manager.

https://github.com/apristel/ha-audarr — by apristel, GPL-3.0."""
from __future__ import annotations

from dataclasses import dataclass
import logging
import os
import secrets

from aiohttp import web
import voluptuous as vol

from homeassistant.components import webhook, websocket_api
from homeassistant.components.http import HomeAssistantView, StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_API_KEY, CONF_URL, Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import AudarrClient, AudarrError
from .const import CARD_URL, COMMANDS, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN, EVENTS
from .coordinator import AudarrCoordinator
from .buddy import (AudarrBuddyAvatarView, AudarrBuddyCoverView, ws_buddy_browse, ws_buddy_activity,
                    ws_buddy_copy_artists, ws_buddy_copy_tracks, ws_buddy_copy_report, ws_buddy_transfer_action)

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON, Platform.CALENDAR, Platform.TODO, Platform.UPDATE]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
VERSION = "0.1.8"


@dataclass
class AudarrData:
    client: AudarrClient
    coordinator: AudarrCoordinator
    webhook_id: str


type AudarrConfigEntry = ConfigEntry[AudarrData]


# ------------------------------------------------------------------ setup
async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Once per HA start: the card, the cover proxy, websocket data for the card, and the actions."""
    await hass.http.async_register_static_paths([
        StaticPathConfig(CARD_URL, os.path.join(os.path.dirname(__file__), "www", "audarr-card.js"), False)])
    if "frontend" in hass.config.components:
        from homeassistant.components.frontend import add_extra_js_url
        add_extra_js_url(hass, f"{CARD_URL}?v={VERSION}")          # the card is available without adding a resource
    hass.http.register_view(AudarrCoverView())
    hass.http.register_view(AudarrLookupCoverView())
    hass.http.register_view(AudarrBuddyAvatarView())
    hass.http.register_view(AudarrBuddyCoverView())
    websocket_api.async_register_command(hass, ws_buddy_browse)
    for command in (ws_buddy_activity, ws_buddy_copy_artists, ws_buddy_copy_tracks, ws_buddy_copy_report, ws_buddy_transfer_action):
        websocket_api.async_register_command(hass, command)
    websocket_api.async_register_command(hass, ws_summary)
    websocket_api.async_register_command(hass, ws_wanted)
    websocket_api.async_register_command(hass, ws_album)
    websocket_api.async_register_command(hass, ws_artists)
    websocket_api.async_register_command(hass, ws_artist)
    websocket_api.async_register_command(hass, ws_lookup)
    websocket_api.async_register_command(hass, ws_add_options)
    websocket_api.async_register_command(hass, ws_add_artist)
    _register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: AudarrConfigEntry) -> bool:
    client = AudarrClient(async_get_clientsession(hass), entry.data[CONF_URL], entry.data[CONF_API_KEY])
    coordinator = AudarrCoordinator(hass, entry, client, entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
    await coordinator.async_config_entry_first_refresh()

    wid = entry.data.get("webhook_id")
    if not wid:
        wid = secrets.token_hex(16)
        hass.config_entries.async_update_entry(entry, data={**entry.data, "webhook_id": wid})
    entry.runtime_data = AudarrData(client, coordinator, wid)

    # Audarr pushes grabs / imports / failures / rips here the moment they happen
    webhook.async_register(hass, DOMAIN, "Audarr", wid, _handle_webhook, local_only=True)
    try:
        url = webhook.async_generate_url(hass, wid, allow_internal=True, allow_ip=True, prefer_external=False)
        await client.ensure_webhook(url)
    except (AudarrError, Exception) as e:                          # events are a bonus; polling still works
        _LOGGER.warning("Could not set up Audarr's webhook to Home Assistant: %s", e)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload_on_options))
    return True


async def _reload_on_options(hass: HomeAssistant, entry: AudarrConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: AudarrConfigEntry) -> bool:
    webhook.async_unregister(hass, entry.runtime_data.webhook_id)
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: AudarrConfigEntry) -> None:
    """Integration deleted: take Home Assistant's webhook out of Audarr too."""
    try:
        await AudarrClient(async_get_clientsession(hass), entry.data[CONF_URL], entry.data[CONF_API_KEY]).remove_webhook()
    except Exception:                                              # Audarr may be gone already
        pass


# ------------------------------------------------------------------ webhook -> events
async def _handle_webhook(hass: HomeAssistant, webhook_id: str, request: web.Request) -> None:
    try:
        data = await request.json()
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    etype = str(data.get("eventType") or "").lower()
    entry = next((e for e in hass.config_entries.async_entries(DOMAIN)
                  if e.state is ConfigEntryState.LOADED and e.runtime_data.webhook_id == webhook_id), None)
    if etype in EVENTS:
        album, artist = data.get("album") or {}, data.get("artist") or {}
        hass.bus.async_fire(f"{DOMAIN}_{etype}", {
            "artist": artist.get("name"), "artist_id": artist.get("id"), "album": album.get("title"),
            "album_id": album.get("id"), "year": album.get("year"), "title": data.get("title"),
            "quality": data.get("quality"), "reason": data.get("reason"), "verdict": data.get("verdict"),
            "config_entry_id": entry.entry_id if entry else None})
    if entry:
        await entry.runtime_data.coordinator.async_request_refresh()
    return None


# ------------------------------------------------------------------ card data + covers
@websocket_api.websocket_command({vol.Required("type"): "audarr/summary", vol.Optional("entry_id"): str})
@websocket_api.async_response
async def ws_summary(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    entry = _entry(hass, msg.get("entry_id"))
    if not entry:
        connection.send_error(msg["id"], "not_found", "No Audarr is set up")
        return
    data = dict(entry.runtime_data.coordinator.data or {})
    data.update(entry_id=entry.entry_id, url=entry.data[CONF_URL])
    connection.send_result(msg["id"], data)


@websocket_api.websocket_command({vol.Required("type"): "audarr/wanted", vol.Optional("entry_id"): str,
                                  vol.Optional("kind", default="missing"): vol.In(["missing", "cutoff", "mismatch"]),
                                  vol.Optional("limit", default=48): vol.All(int, vol.Range(min=1, max=500))})
@websocket_api.async_response
async def ws_wanted(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Missing albums, upgrades wanted (cutoff not met) or wrong files, for the card's lists (ids for covers and search)."""
    entry = _entry(hass, msg.get("entry_id"))
    if not entry:
        connection.send_error(msg["id"], "not_found", "No Audarr is set up")
        return
    client = entry.runtime_data.client
    try:
        r = await client.request("GET", f"/wanted/{msg['kind']}", params={"pageSize": msg["limit"]})
        profiles = await client.request("GET", "/qualityprofile") if msg["kind"] == "cutoff" else []
    except AudarrError as e:
        connection.send_error(msg["id"], "audarr_error", str(e))
        return
    rows = r.get("records", []) if isinstance(r, dict) else (r or [])
    total = r.get("total") if isinstance(r, dict) else len(rows)
    # what it's waiting for: the profile's cutoff quality ("FLAC"), with the profile name for context
    wants = {p.get("id"): f"{str(p.get('cutoff') or '').upper() or 'better'} ({p.get('name')})" for p in profiles or []}
    keep = ("id", "title", "artist_name", "artist_id", "release_date", "album_type", "last_search", "quality_title",
            "tracks_have", "track_count", "file_count", "monitored")
    connection.send_result(msg["id"], {"kind": msg["kind"], "total": total, "albums": [
        dict({k: a.get(k) for k in keep}, wanted_profile=wants.get(a.get("quality_profile_id"))) for a in rows]})


@websocket_api.websocket_command({vol.Required("type"): "audarr/album", vol.Required("album_id"): int,
                                  vol.Optional("entry_id"): str})
@websocket_api.async_response
async def ws_album(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """One album with its track list (what you have, what's missing, file quality) for the card's album popup."""
    entry = _entry(hass, msg.get("entry_id"))
    if not entry:
        connection.send_error(msg["id"], "not_found", "No Audarr is set up")
        return
    try:
        a = await entry.runtime_data.client.request("GET", f"/album/{int(msg['album_id'])}")
    except AudarrError as e:
        connection.send_error(msg["id"], "audarr_error", str(e))
        return
    keep = ("id", "title", "artist_name", "artist_id", "release_date", "album_type", "secondary_types", "disambiguation",
            "quality_title", "file_count", "track_count", "tracks_have", "size_on_disk", "status", "monitored", "cutoff_met")
    out = {k: a.get(k) for k in keep}
    out["tracks"] = [{"medium": t.get("medium"), "number": t.get("number"), "title": t.get("title"), "duration": t.get("duration"),
                      "have": bool(t.get("track_file_id")), "quality": t.get("file_quality_title"), "bits": t.get("bits"),
                      "bitrate": t.get("bitrate")} for t in a.get("tracks") or []]          # no disk paths in the browser
    out["downloading"] = bool(a.get("download_status"))
    connection.send_result(msg["id"], out)


_ARTIST_KEYS = ("id", "name", "sort_name", "disambiguation", "artist_type", "country", "monitored", "album_count",
                "monitored_count", "albums_with_files", "track_count", "track_file_count", "size_on_disk", "last_album")


@websocket_api.websocket_command({vol.Required("type"): "audarr/artists", vol.Optional("entry_id"): str})
@websocket_api.async_response
async def ws_artists(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Every artist in the library (for the card's artist grid and library browser)."""
    entry = _entry(hass, msg.get("entry_id"))
    if not entry:
        connection.send_error(msg["id"], "not_found", "No Audarr is set up")
        return
    try:
        rows = await entry.runtime_data.client.request("GET", "/artist")
    except AudarrError as e:
        connection.send_error(msg["id"], "audarr_error", str(e))
        return
    out = [{k: a.get(k) for k in _ARTIST_KEYS} for a in rows or []]
    out.sort(key=lambda a: str(a.get("sort_name") or a.get("name") or "").casefold())
    connection.send_result(msg["id"], {"artists": out})


@websocket_api.websocket_command({vol.Required("type"): "audarr/artist", vol.Required("artist_id"): int,
                                  vol.Optional("entry_id"): str})
@websocket_api.async_response
async def ws_artist(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """One artist with all of its albums (what's in the library, partly there, missing or not monitored)."""
    entry = _entry(hass, msg.get("entry_id"))
    if not entry:
        connection.send_error(msg["id"], "not_found", "No Audarr is set up")
        return
    aid = int(msg["artist_id"])
    client = entry.runtime_data.client
    try:
        artist = await client.request("GET", f"/artist/{aid}")
        albums = await client.request("GET", "/album", params={"artistId": aid})
    except AudarrError as e:
        connection.send_error(msg["id"], "audarr_error", str(e))
        return
    out = {k: (artist or {}).get(k) for k in _ARTIST_KEYS}
    out["overview"] = (artist or {}).get("overview")
    out["albums"] = [{"id": a.get("id"), "title": a.get("title"), "release_date": a.get("release_date"),
                      "album_type": a.get("album_type"), "secondary_types": a.get("secondary_types") or [],
                      "monitored": bool(a.get("monitored")), "track_count": a.get("track_count"),
                      "tracks_have": a.get("tracks_have"), "quality_title": a.get("quality_title"),
                      "downloading": bool(a.get("download_status"))} for a in albums or []]
    al = out["albums"]                  # /artist/{id} has no totals, so count them from the albums
    out.update(album_count=len(al), monitored_count=sum(a["monitored"] for a in al),
               albums_with_files=sum(1 for a in al if a["tracks_have"]),
               track_count=sum(a["track_count"] or 0 for a in al), track_file_count=sum(a["tracks_have"] or 0 for a in al),
               size_on_disk=sum(x.get("size_on_disk") or 0 for x in albums or []))
    connection.send_result(msg["id"], out)


@websocket_api.websocket_command({vol.Required("type"): "audarr/lookup", vol.Required("term"): vol.All(str, vol.Length(min=1, max=200)),
                                  vol.Optional("entry_id"): str})
@websocket_api.async_response
async def ws_lookup(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Search MusicBrainz (through Audarr) for an artist to add; says which ones are already in the library."""
    entry = _entry(hass, msg.get("entry_id"))
    if not entry:
        connection.send_error(msg["id"], "not_found", "No Audarr is set up")
        return
    try:
        rows = await entry.runtime_data.client.lookup(msg["term"].strip())
    except AudarrError as e:
        connection.send_error(msg["id"], "audarr_error", str(e))
        return
    keep = ("mbid", "name", "disambiguation", "type", "country", "score", "begin", "in_library")
    connection.send_result(msg["id"], {"artists": [{k: a.get(k) for k in keep} for a in (rows or [])[:15]]})


@websocket_api.websocket_command({vol.Required("type"): "audarr/add_options", vol.Optional("entry_id"): str})
@websocket_api.async_response
async def ws_add_options(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Root folders and profiles to choose from when adding an artist."""
    entry = _entry(hass, msg.get("entry_id"))
    if not entry:
        connection.send_error(msg["id"], "not_found", "No Audarr is set up")
        return
    try:
        d = await entry.runtime_data.client.defaults()
        artists = await entry.runtime_data.client.request("GET", "/artist")
    except AudarrError as e:
        connection.send_error(msg["id"], "audarr_error", str(e))
        return

    def usual(key: str):                       # what most of the library already uses: the sensible default
        ids = [a.get(key) for a in artists or [] if a.get(key)]
        return max(set(ids), key=ids.count) if ids else None

    connection.send_result(msg["id"], {
        "defaults": {"root_folder_id": usual("root_folder_id"), "quality_profile_id": usual("quality_profile_id"),
                     "metadata_profile_id": usual("metadata_profile_id")},
        "roots": [{"id": r.get("id"), "path": r.get("path")} for r in d["roots"] or []],
        "quality_profiles": [{"id": p.get("id"), "name": p.get("name")} for p in d["quality_profiles"] or []],
        "metadata_profiles": [{"id": p.get("id"), "name": p.get("name")} for p in d["metadata_profiles"] or []]})


@websocket_api.websocket_command({
    vol.Required("type"): "audarr/add_artist", vol.Required("mbid"): vol.All(str, vol.Length(min=36, max=36)),
    vol.Required("root_folder_id"): int, vol.Required("quality_profile_id"): int, vol.Required("metadata_profile_id"): int,
    vol.Optional("monitor", default="all"): vol.In(["all", "future", "missing", "existing", "latest", "first", "none"]),
    vol.Optional("monitor_new", default="all"): vol.In(["all", "none"]),
    vol.Optional("search", default=True): bool, vol.Optional("entry_id"): str})
@websocket_api.async_response
async def ws_add_artist(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Add an artist from the card (the same as the audarr.add_artist action, with every choice spelled out)."""
    entry = _entry(hass, msg.get("entry_id"))
    if not entry:
        connection.send_error(msg["id"], "not_found", "No Audarr is set up")
        return
    body = {k: msg[k] for k in ("mbid", "root_folder_id", "quality_profile_id", "metadata_profile_id", "monitor",
                                "monitor_new", "search")}
    try:
        a = await entry.runtime_data.client.add_artist(body)
    except AudarrError as e:
        connection.send_error(msg["id"], "audarr_error", str(e))
        return
    await entry.runtime_data.coordinator.async_request_refresh()
    connection.send_result(msg["id"], {"artist_id": (a or {}).get("id"), "name": (a or {}).get("name")})


class AudarrLookupCoverView(HomeAssistantView):
    """Photo for an add-artist search result (by name), through Home Assistant's login."""
    url = "/api/audarr/{entry_id}/lookupcover"
    name = "api:audarr:lookupcover"
    requires_auth = True

    async def get(self, request: web.Request, entry_id: str) -> web.Response:
        entry = _entry(request.app["hass"], entry_id)
        name = (request.query.get("name") or "").strip()
        if not entry or not name or len(name) > 200:
            return web.Response(status=404)
        try:
            body, ctype = await entry.runtime_data.client.lookup_cover(name)
        except AudarrError:
            return web.Response(status=404)
        return web.Response(body=body, content_type=ctype.split(";")[0],
                            headers={"Cache-Control": "private, max-age=86400"})


class AudarrCoverView(HomeAssistantView):
    """Album / artist art through Home Assistant's own login — the Audarr API key never reaches the browser."""
    url = "/api/audarr/{entry_id}/cover/{kind}/{item_id}"
    name = "api:audarr:cover"
    requires_auth = True

    async def get(self, request: web.Request, entry_id: str, kind: str, item_id: str) -> web.Response:
        hass = request.app["hass"]
        entry = _entry(hass, entry_id)
        if not entry or kind not in ("album", "artist") or not item_id.isdigit():
            return web.Response(status=404)
        try:
            body, ctype = await entry.runtime_data.client.cover(kind, int(item_id))
        except AudarrError:
            return web.Response(status=404)
        return web.Response(body=body, content_type=ctype.split(";")[0],
                            headers={"Cache-Control": "private, max-age=86400"})


# ------------------------------------------------------------------ actions
def _entry(hass: HomeAssistant, entry_id: str | None) -> AudarrConfigEntry | None:
    entries = [e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED]
    if entry_id:
        return next((e for e in entries if e.entry_id == entry_id), None)
    return entries[0] if entries else None


def _client(hass: HomeAssistant, call: ServiceCall) -> tuple[AudarrClient, AudarrConfigEntry]:
    entry = _entry(hass, call.data.get("config_entry_id"))
    if not entry:
        raise ServiceValidationError("Audarr is not set up (or not loaded)")
    return entry.runtime_data.client, entry


ENTRY = {vol.Optional("config_entry_id"): cv.string}


def _register_services(hass: HomeAssistant) -> None:
    async def run(coro):
        try:
            return await coro
        except AudarrError as e:
            raise HomeAssistantError(f"Audarr: {e}") from e

    async def search_artist(call: ServiceCall) -> ServiceResponse:
        c, _ = _client(hass, call)
        res = await run(c.lookup(call.data["name"]))
        return {"artists": [{k: a.get(k) for k in ("mbid", "name", "disambiguation", "type", "country", "in_library", "score")}
                            for a in (res or [])[: call.data.get("limit", 5)]]}

    async def add_artist(call: ServiceCall) -> ServiceResponse:
        c, entry = _client(hass, call)
        mbid = call.data.get("mbid")
        name = None
        if not mbid and not call.data.get("name"):
            raise ServiceValidationError("Give the artist's name or MusicBrainz id")
        if not mbid:
            found = await run(c.lookup(call.data["name"]))
            if not found:
                raise ServiceValidationError(f"No artist called '{call.data['name']}' on MusicBrainz")
            mbid, name = found[0]["mbid"], found[0]["name"]
        d = await run(c.defaults())
        if not d["roots"]:
            raise ServiceValidationError("Add a root folder in Audarr first")
        body = {"mbid": mbid, "root_folder_id": d["roots"][0]["id"],
                "quality_profile_id": call.data.get("quality_profile_id") or d["quality_profiles"][0]["id"],
                "metadata_profile_id": call.data.get("metadata_profile_id") or d["metadata_profiles"][0]["id"],
                "monitor": call.data.get("monitor", "all"), "search": call.data.get("search", True)}
        a = await run(c.add_artist(body))
        await entry.runtime_data.coordinator.async_request_refresh()
        return {"artist_id": a.get("id"), "name": a.get("name") or name, "mbid": mbid}

    async def search_album(call: ServiceCall) -> None:
        c, _ = _client(hass, call)
        await run(c.command("AlbumSearch", album_ids=[int(x) for x in call.data["album_id"]]))

    async def monitor_album(call: ServiceCall) -> None:
        c, entry = _client(hass, call)
        await run(c.monitor_albums([int(x) for x in call.data["album_id"]], call.data.get("monitored", True)))
        await entry.runtime_data.coordinator.async_request_refresh()

    async def monitor_artist_albums(call: ServiceCall) -> None:
        c, entry = _client(hass, call)
        await run(c.artist_albums([int(x) for x in call.data["artist_id"]], call.data["albums"]))
        await entry.runtime_data.coordinator.async_request_refresh()

    async def remove_from_queue(call: ServiceCall) -> None:
        c, entry = _client(hass, call)
        await run(c.remove_from_queue(call.data["queue_id"], call.data.get("blocklist", True)))
        await entry.runtime_data.coordinator.async_request_refresh()

    async def import_anyway(call: ServiceCall) -> ServiceResponse:
        c, entry = _client(hass, call)
        r = await run(c.import_anyway(call.data["queue_id"]))
        await entry.runtime_data.coordinator.async_request_refresh()
        return {"ok": bool(r and r.get("ok")), "result": (r or {}).get("result") or (r or {}).get("reason")}

    async def run_command(call: ServiceCall) -> None:
        c, entry = _client(hass, call)
        cmd = call.data["command"]
        await run(c.command(COMMANDS.get(cmd, cmd)))      # also takes Audarr's own names (RssSync…), as 0.1.x did
        await entry.runtime_data.coordinator.async_request_refresh()

    async def get_summary(call: ServiceCall) -> ServiceResponse:
        _, entry = _client(hass, call)
        await entry.runtime_data.coordinator.async_request_refresh()
        return dict(entry.runtime_data.coordinator.data or {})

    ids = vol.All(cv.ensure_list, [vol.Coerce(int)])
    reg = hass.services.async_register
    reg(DOMAIN, "search_artist", search_artist, vol.Schema({**ENTRY, vol.Required("name"): cv.string,
                                                            vol.Optional("limit", default=5): vol.Range(min=1, max=25)}),
        supports_response=SupportsResponse.ONLY)
    reg(DOMAIN, "add_artist", add_artist, vol.Schema({**ENTRY, vol.Exclusive("name", "who"): cv.string,
                                                      vol.Exclusive("mbid", "who"): cv.string,
                                                      vol.Optional("monitor", default="all"): vol.In(["all", "future", "missing", "existing", "latest", "first", "none"]),
                                                      vol.Optional("search", default=True): cv.boolean,
                                                      vol.Optional("quality_profile_id"): vol.Coerce(int),
                                                      vol.Optional("metadata_profile_id"): vol.Coerce(int)}),
        supports_response=SupportsResponse.OPTIONAL)
    reg(DOMAIN, "search_album", search_album, vol.Schema({**ENTRY, vol.Required("album_id"): ids}))
    reg(DOMAIN, "monitor_album", monitor_album, vol.Schema({**ENTRY, vol.Required("album_id"): ids,
                                                            vol.Optional("monitored", default=True): cv.boolean}))
    reg(DOMAIN, "monitor_artist_albums", monitor_artist_albums, vol.Schema({**ENTRY, vol.Required("artist_id"): ids,
                                                                            vol.Required("albums"): vol.In(["all", "missing", "none"])}))
    reg(DOMAIN, "remove_from_queue", remove_from_queue, vol.Schema({**ENTRY, vol.Required("queue_id"): vol.Coerce(int),
                                                                    vol.Optional("blocklist", default=True): cv.boolean}))
    reg(DOMAIN, "import_anyway", import_anyway, vol.Schema({**ENTRY, vol.Required("queue_id"): vol.Coerce(int)}),
        supports_response=SupportsResponse.OPTIONAL)
    reg(DOMAIN, "run_command", run_command, vol.Schema({**ENTRY, vol.Required("command"): vol.In([*COMMANDS, *COMMANDS.values()])}))
    reg(DOMAIN, "get_summary", get_summary, vol.Schema(ENTRY), supports_response=SupportsResponse.ONLY)
