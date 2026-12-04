"""Read-only buddy browsing and authenticated artwork proxies for the card."""
from __future__ import annotations

from aiohttp import web
import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.components.http import HomeAssistantView
from .api import AudarrError

POSITIVE = vol.All(vol.Coerce(int), vol.Range(min=1))


async def browse(client, view, bid, item_id=1, page=1, search=""):
    """Whitelist metadata fields so sharing tokens and disk paths never reach the card."""
    prefix = f"/buddies/{int(bid)}"
    if view == "catalog":
        data = await client.request("GET", prefix + "/catalog", params={"page": page, "search": search})
        keys = ("id", "name", "country", "disambiguation")
        return {"records": [{k: a.get(k) for k in keys} for a in data.get("records", [])],
                "total": data.get("total", 0), "page": page}
    if view == "artist":
        data = await client.request("GET", prefix + f"/artist/{int(item_id)}")
        keys = ("id", "name", "country", "disambiguation")
        out = {k: (data.get("artist") or {}).get(k) for k in keys}
        out["albums"] = [{k: a.get(k) for k in ("id", "title", "release_date", "album_type", "track_count")} for a in data.get("albums", [])]
        return out
    data = await client.request("GET", prefix + f"/album/{int(item_id)}")
    out = {k: data.get(k) for k in ("id", "title", "release_date", "album_type")}
    out.update(artist_id=(data.get("artist") or {}).get("id"), artist_name=(data.get("artist") or {}).get("name"))
    out["tracks"] = [{k: t.get(k) for k in ("id", "title", "number", "medium", "duration", "quality", "available", "owned", "edition_mismatch")} for t in data.get("tracks", [])]
    return out


@websocket_api.websocket_command({vol.Required("type"): "audarr/buddy_browse", vol.Optional("entry_id"): str,
    vol.Required("buddy_id"): POSITIVE, vol.Required("view"): vol.In(["catalog", "artist", "album"]),
    vol.Optional("item_id", default=1): POSITIVE, vol.Optional("page", default=1): vol.All(POSITIVE, vol.Range(max=100000)),
    vol.Optional("search", default=""): vol.All(str, vol.Length(max=200))})
@websocket_api.async_response
async def ws_buddy_browse(hass, connection, msg):
    from . import _entry
    entry = _entry(hass, msg.get("entry_id"))
    if not entry:
        connection.send_error(msg["id"], "not_found", "No Audarr is set up"); return
    try:
        data = await browse(entry.runtime_data.client, msg["view"], msg["buddy_id"], msg["item_id"], msg["page"], msg["search"])
    except AudarrError as error:
        connection.send_error(msg["id"], "audarr_error", str(error)); return
    connection.send_result(msg["id"], data)


SETTINGS = {vol.Required(key): POSITIVE for key in ("root_folder_id", "quality_profile_id", "metadata_profile_id")}
ARTIST = {vol.Required("buddy_id"): POSITIVE, vol.Required("artist_id"): POSITIVE}


async def _perform(hass, connection, msg, method, path, body=None, write=False):
    from . import _entry
    if write and not connection.user.is_admin:
        connection.send_error(msg["id"], "unauthorized", "Administrator access is required to manage buddy copies"); return
    entry = _entry(hass, msg.get("entry_id"))
    if not entry:
        connection.send_error(msg["id"], "not_found", "No Audarr is set up"); return
    try:
        result = await entry.runtime_data.client.request(method, path, json=body)
    except AudarrError as error:
        connection.send_error(msg["id"], "audarr_error", str(error)); return
    if write: await entry.runtime_data.coordinator.async_request_refresh()
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command({vol.Required("type"): "audarr/buddy_copy_artists", vol.Optional("entry_id"): str,
    vol.Required("artists"): vol.All([ARTIST], vol.Length(min=1,max=100)), **SETTINGS})
@websocket_api.async_response
async def ws_buddy_copy_artists(hass, connection, msg):
    await _perform(hass, connection, msg, "POST", "/buddies/copy-artists",
        {k: msg[k] for k in ("artists","root_folder_id","quality_profile_id","metadata_profile_id")}, write=True)


@websocket_api.websocket_command({vol.Required("type"): "audarr/buddy_copy_tracks", vol.Optional("entry_id"): str,
    vol.Required("buddy_id"): POSITIVE, vol.Required("album_id"): POSITIVE,
    vol.Required("track_ids"): vol.All([POSITIVE],vol.Length(min=1,max=500)), **SETTINGS})
@websocket_api.async_response
async def ws_buddy_copy_tracks(hass, connection, msg):
    await _perform(hass, connection, msg, "POST", f"/buddies/{msg['buddy_id']}/transfer",
        {k: msg[k] for k in ("album_id","track_ids","root_folder_id","quality_profile_id","metadata_profile_id")}, write=True)


@websocket_api.websocket_command({vol.Required("type"): "audarr/buddy_activity", vol.Optional("entry_id"): str})
@websocket_api.async_response
async def ws_buddy_activity(hass, connection, msg):
    from . import _entry
    entry = _entry(hass, msg.get("entry_id"))
    if not entry:
        connection.send_error(msg["id"], "not_found", "No Audarr is set up"); return
    try:
        state = await entry.runtime_data.client.request("GET", "/buddies")
    except AudarrError as error:
        connection.send_error(msg["id"], "audarr_error", str(error)); return
    keep=("id","buddy_id","status","message","done","total","title","created","updated","artist_id","album_id")
    connection.send_result(msg["id"], {"transfers":[{k:t.get(k) for k in keep} for t in state.get("transfers",[])]})


@websocket_api.websocket_command({vol.Required("type"): "audarr/buddy_copy_report", vol.Optional("entry_id"): str,
    vol.Required("report_id"): vol.Match(r"^[0-9a-f]{32}$")})
@websocket_api.async_response
async def ws_buddy_copy_report(hass, connection, msg):
    await _perform(hass,connection,msg,"GET",f"/buddies/copy-report/{msg['report_id']}")


@websocket_api.websocket_command({vol.Required("type"): "audarr/buddy_transfer_action", vol.Optional("entry_id"): str,
    vol.Required("transfer_id"): POSITIVE, vol.Required("action"): vol.In(["retry","cancel"])})
@websocket_api.async_response
async def ws_buddy_transfer_action(hass, connection, msg):
    retry=msg["action"]=="retry"
    await _perform(hass,connection,msg,"POST" if retry else "DELETE",
        f"/buddies/transfers/{msg['transfer_id']}"+("/retry" if retry else ""),write=True)


class AudarrBuddyAvatarView(HomeAssistantView):
    url = "/api/audarr/{entry_id}/buddy/{buddy_id}/avatar"
    name = "api:audarr:buddy_avatar"
    requires_auth = True

    async def get(self, request, entry_id, buddy_id):
        from . import _entry
        entry = _entry(request.app["hass"], entry_id)
        if not entry or not buddy_id.isdigit() or int(buddy_id) < 1:
            return web.Response(status=404)
        try:
            body, ctype = await entry.runtime_data.client.request("GET", f"/buddies/{int(buddy_id)}/avatar", raw=True)
        except AudarrError:
            return web.Response(status=404)
        if ctype.split(";")[0] != "image/jpeg" or len(body) > 65536:
            return web.Response(status=404)
        return web.Response(body=body, content_type="image/jpeg", headers={"Cache-Control": "private, no-cache"})


class AudarrBuddyCoverView(HomeAssistantView):
    url = "/api/audarr/{entry_id}/buddy/{buddy_id}/cover/{kind}/{item_id}"
    name = "api:audarr:buddy_cover"
    requires_auth = True

    async def get(self, request, entry_id, buddy_id, kind, item_id):
        from . import _entry
        entry = _entry(request.app["hass"], entry_id)
        if not entry or not buddy_id.isdigit() or not item_id.isdigit() or kind not in ("artist", "album") or min(int(buddy_id),int(item_id)) < 1:
            return web.Response(status=404)
        try:
            body, ctype = await entry.runtime_data.client.request("GET", f"/buddies/{int(buddy_id)}/cover/{kind}/{int(item_id)}", raw=True)
        except AudarrError:
            return web.Response(status=404)
        if ctype.split(";")[0] != "image/jpeg" or len(body) > 900000:
            return web.Response(status=404)
        return web.Response(body=body, content_type="image/jpeg", headers={"Cache-Control": "private, max-age=60"})
