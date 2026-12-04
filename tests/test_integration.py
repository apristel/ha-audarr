"""Config flow, setup with a realistic Audarr summary, entities, actions, webhook events, card data."""
from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

from custom_components.audarr.const import DOMAIN

URL = "http://audarr.test:8690"
SUMMARY = {
    "version": "0.9.4", "instance": "Audarr", "healthy": False,
    "health": [{"type": "warning", "source": "Queue", "message": "1 download(s) need attention"}],
    "library": {"artists": 73, "albums": 1415, "monitored": 826, "files": 9972, "size": 410883536282, "queue": 1,
                "blocked": 1, "missing": 295, "cutoff_unmet": 1, "wrong_files": 0},
    "queue": [{"id": 7, "album_id": 128, "artist_id": 3, "artist_name": "Eric Clapton", "album_title": "Clapton",
               "title": "Eric Clapton-Clapton-2010-FLAC", "status": "downloading", "progress": 42.5, "eta": "3m",
               "quality_title": "FLAC"},
              {"id": 8, "album_id": 29, "artist_id": 4, "artist_name": "Beyoncé", "album_title": "BEYONCÉ",
               "title": "x", "status": "blocked", "status_message": "only 13 of 32"}],
    "downloading": 1,
    "recent": [{"date": 1795990000, "event": "imported", "album_id": 29, "artist_id": 4, "album": "BEYONCÉ",
                "artist": "Beyoncé", "year": "2013", "quality": "flac"}],
    "upcoming": [{"id": 1405, "artist_id": 74, "title": "10 Days in China", "artist_name": "Wham!",
                  "release_date": "2026-12-04", "album_type": "EP"}],
    "ripping": {"active": True, "stations": [{"id": 1, "name": "X1 Carbon", "online": True, "outdated": False, "progress": 40,
                                              "job": {"id": 25, "state": "ripping", "message": "track 5", "album_id": 1367}}]},
}


def mock_audarr(aioclient_mock, summary=SUMMARY, status=200):
    aioclient_mock.get(f"{URL}/api/v1/system/status", status=status,
                       json={"appName": "Audarr", "instanceName": "Audarr", "version": "0.9.4"})
    aioclient_mock.get(f"{URL}/api/v1/summary", json=summary)
    aioclient_mock.get(f"{URL}/api/v1/buddies", status=404)
    aioclient_mock.get(f"{URL}/api/v1/notification", json=[])
    aioclient_mock.post(f"{URL}/api/v1/notification", json={"id": 1})
    aioclient_mock.get(f"{URL}/api/v1/wanted/cutoff", json={"records": [
        {"id": 1427, "title": "The Best Of Wham", "artist_name": "Wham!", "quality_title": "MP3-VBR", "quality_profile_id": 5}], "total": 1})
    aioclient_mock.get(f"{URL}/api/v1/wanted/missing", json={"records": [
        {"id": 128, "title": "Clapton", "artist_name": "Eric Clapton", "release_date": "2010-09-27", "album_type": "Album"}], "total": 1})
    aioclient_mock.post(f"{URL}/api/v1/command", json={"id": 99, "status": "queued"})
    aioclient_mock.get(f"{URL}/api/v1/artist/lookup", json=[
        {"mbid": "aa62b28e-b6d4-4086-91d4-e5fac1ed56f3", "name": "Royal Blood", "disambiguation": "Brighton UK two piece rock band",
         "type": "Group", "country": "GB", "score": 100, "begin": "2013", "in_library": None, "sort_name": "Royal Blood"}])
    aioclient_mock.get(f"{URL}/api/v1/rootfolder", json=[{"id": 1, "path": "/music", "free_space": 1}])
    aioclient_mock.get(f"{URL}/api/v1/qualityprofile", json=[{"id": 1, "name": "Any", "items": []}, {"id": 5, "name": "Prefer Lossless", "cutoff": "flac"}])
    aioclient_mock.get(f"{URL}/api/v1/metadataprofile", json=[{"id": 1, "name": "Studio Albums"}])
    aioclient_mock.post(f"{URL}/api/v1/artist", json={"id": 80, "name": "Royal Blood", "path": "/music/Royal Blood"})
    aioclient_mock.get(f"{URL}/api/v1/artist/4", json={"id": 4, "name": "Beyoncé", "sort_name": "Beyoncé", "overview": "Singer.",
                                                     "path": "/music/Beyoncé"})
    aioclient_mock.get(f"{URL}/api/v1/artist", json=[
        {"id": 4, "name": "Beyoncé", "sort_name": "Beyoncé", "album_count": 8, "albums_with_files": 8, "path": "/music/Beyoncé",
         "root_folder_id": 1, "quality_profile_id": 5, "metadata_profile_id": 1},
        {"id": 3, "name": "Eric Clapton", "sort_name": "Clapton, Eric", "album_count": 37, "albums_with_files": 32}])
    aioclient_mock.get(f"{URL}/api/v1/album", json=[
        {"id": 29, "title": "BEYONCÉ", "release_date": "2013-12-13", "album_type": "Album", "monitored": 1, "track_count": 14,
         "tracks_have": 14, "size_on_disk": 1000},
        {"id": 30, "title": "4", "release_date": "2011-06-24", "album_type": "Album", "monitored": 1, "track_count": 18,
         "tracks_have": 0, "size_on_disk": 0, "download_status": "downloading"}])
    aioclient_mock.get(f"{URL}/api/v1/album/29", json={"id": 29, "title": "BEYONCÉ", "artist_name": "Beyoncé", "artist_id": 4,
        "release_date": "2013-12-13", "album_type": "Album", "quality_title": "FLAC", "track_count": 2, "tracks_have": 1,
        "download_status": None, "folder": "/music/Beyoncé/BEYONCÉ (2013)", "tracks": [
            {"medium": 1, "number": 1, "title": "Pretty Hurts", "duration": 257, "track_file_id": 5,
             "file_quality_title": "FLAC", "bits": 16, "bitrate": 900, "file_path": "/music/x.flac"},
            {"medium": 1, "number": 2, "title": "Haunted", "duration": 369, "track_file_id": None}]})
    aioclient_mock.get("https://api.github.com/repos/apristel/audarr/releases/latest",
                       json={"tag_name": "v0.9.5", "body": "notes", "html_url": "https://github.com/apristel/audarr/releases/tag/v0.9.5"})


async def setup(hass, aioclient_mock):
    mock_audarr(aioclient_mock)
    entry = MockConfigEntry(domain=DOMAIN, title="Audarr", data={CONF_URL: URL, CONF_API_KEY: "k"}, unique_id=URL)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_config_flow(hass: HomeAssistant, aioclient_mock) -> None:
    mock_audarr(aioclient_mock)
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert r["type"] is FlowResultType.FORM
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_URL: "audarr.test:8690", CONF_API_KEY: "k"})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert r["data"][CONF_URL] == URL


async def test_config_flow_bad_key(hass: HomeAssistant, aioclient_mock) -> None:
    mock_audarr(aioclient_mock, status=401)
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_URL: URL, CONF_API_KEY: "nope"})
    assert r["type"] is FlowResultType.FORM and r["errors"] == {"base": "invalid_auth"}


async def test_entities(hass: HomeAssistant, aioclient_mock) -> None:
    await setup(hass, aioclient_mock)
    st = lambda e: hass.states.get(e)
    assert st("sensor.audarr_artists").state == "73"
    assert st("sensor.audarr_missing_albums").state == "295"
    assert float(st("sensor.audarr_library_size").state) > 300
    assert st("sensor.audarr_downloading").attributes["items"][0]["progress"] == 42.5
    assert st("sensor.audarr_last_added").state == "Beyoncé – BEYONCÉ"
    assert st("sensor.audarr_next_release").state == "2026-12-04"
    assert st("sensor.audarr_cd_ripping").state == "ripping"
    assert st("sensor.audarr_tracks").state == "9972"
    assert st("binary_sensor.audarr_problem").state == "on"
    assert st("binary_sensor.audarr_ripping").state == "on"
    assert st("button.audarr_search_all_missing") is not None
    assert st("calendar.audarr_releases") is not None
    assert st("todo.audarr_wanted_albums").state == "1"
    assert st("update.audarr").attributes["latest_version"] == "0.9.5"
    assert st("update.audarr").state == "on"


async def test_actions_and_webhook_and_card_data(hass: HomeAssistant, aioclient_mock, hass_client, hass_ws_client) -> None:
    entry = await setup(hass, aioclient_mock)
    await hass.services.async_call(DOMAIN, "run_command", {"command": "rss_sync"}, blocking=True)
    await hass.services.async_call("button", "press", {"entity_id": "button.audarr_search_all_missing"}, blocking=True)
    posted = [c for c in aioclient_mock.mock_calls if c[0] == "POST" and str(c[1]).endswith("/command")]
    assert [c[2]["name"] for c in posted] == ["RssSync", "MissingAlbumSearch"]
    # Audarr's webhook was registered once, pointing at this HA
    created = [c for c in aioclient_mock.mock_calls if c[0] == "POST" and str(c[1]).endswith("/notification")]
    assert len(created) == 1 and "/api/webhook/" in created[0][2]["settings"]["url"]
    # an import pushed by Audarr becomes an HA event
    events = async_capture_events(hass, "audarr_import")
    client = await hass_client()
    r = await client.post(f"/api/webhook/{entry.runtime_data.webhook_id}", json={
        "eventType": "import", "artist": {"id": 4, "name": "Beyoncé"}, "album": {"id": 29, "title": "BEYONCÉ", "year": "2013"}})
    assert r.status == 200
    await hass.async_block_till_done()
    assert events and events[0].data["album"] == "BEYONCÉ" and events[0].data["artist_id"] == 4
    # the card's websocket feed
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "audarr/summary"})
    msg = await ws.receive_json()
    assert msg["success"] and msg["result"]["library"]["artists"] == 73 and msg["result"]["entry_id"] == entry.entry_id
    await ws.send_json({"id": 2, "type": "audarr/wanted", "limit": 10})
    msg = await ws.receive_json()
    assert msg["success"] and msg["result"]["total"] == 1 and msg["result"]["kind"] == "missing"
    x = msg["result"]["albums"][0]
    assert (x["id"], x["title"], x["artist_name"], x["release_date"]) == (128, "Clapton", "Eric Clapton", "2010-09-27")
    await ws.send_json({"id": 20, "type": "audarr/wanted", "kind": "cutoff"})          # upgrades wanted, with the profile it wants
    msg = await ws.receive_json()
    assert msg["success"], msg
    assert msg["result"]["albums"][0]["quality_title"] == "MP3-VBR"
    assert msg["result"]["albums"][0]["wanted_profile"] == "FLAC (Prefer Lossless)"
    await ws.send_json({"id": 21, "type": "audarr/wanted", "kind": "evil"})
    assert not (await ws.receive_json())["success"]
    await ws.send_json({"id": 33, "type": "audarr/album", "album_id": 29})
    msg = await ws.receive_json()
    assert msg["success"] and msg["result"]["title"] == "BEYONCÉ" and not msg["result"]["downloading"]
    t = msg["result"]["tracks"]
    assert [x["have"] for x in t] == [True, False] and t[0]["quality"] == "FLAC"
    assert "folder" not in msg["result"] and "file_path" not in t[0]        # no disk paths reach the browser
    await ws.send_json({"id": 34, "type": "audarr/artists"})
    msg = await ws.receive_json()
    assert msg["success"] and [a["name"] for a in msg["result"]["artists"]] == ["Beyoncé", "Eric Clapton"]   # by sort name
    assert "path" not in msg["result"]["artists"][0]
    await ws.send_json({"id": 35, "type": "audarr/artist", "artist_id": 4})
    msg = await ws.receive_json()
    r = msg["result"]
    assert msg["success"] and r["name"] == "Beyoncé" and r["album_count"] == 2 and r["albums_with_files"] == 1
    assert r["track_file_count"] == 14 and r["size_on_disk"] == 1000 and "path" not in r
    assert r["albums"][1]["downloading"] and not r["albums"][0]["downloading"]
    # add an artist from the card: search, choices (defaults = what the library already uses), add
    await ws.send_json({"id": 36, "type": "audarr/lookup", "term": "royal blood"})
    msg = await ws.receive_json()
    assert msg["success"] and msg["result"]["artists"][0]["country"] == "GB" and "sort_name" not in msg["result"]["artists"][0]
    await ws.send_json({"id": 37, "type": "audarr/add_options"})
    msg = await ws.receive_json()
    assert msg["success"] and msg["result"]["defaults"]["quality_profile_id"] == 5
    assert msg["result"]["roots"] == [{"id": 1, "path": "/music"}]
    await ws.send_json({"id": 38, "type": "audarr/add_artist", "mbid": "aa62b28e-b6d4-4086-91d4-e5fac1ed56f3",
                        "root_folder_id": 1, "quality_profile_id": 5, "metadata_profile_id": 1, "monitor": "future", "search": False})
    msg = await ws.receive_json()
    assert msg["success"] and msg["result"] == {"artist_id": 80, "name": "Royal Blood"}
    sent = [c[2] for c in aioclient_mock.mock_calls if c[0] == "POST" and str(c[1]).endswith("/api/v1/artist")][-1]
    assert sent == {"mbid": "aa62b28e-b6d4-4086-91d4-e5fac1ed56f3", "root_folder_id": 1, "quality_profile_id": 5,
                    "metadata_profile_id": 1, "monitor": "future", "monitor_new": "all", "search": False}
    await ws.send_json({"id": 39, "type": "audarr/add_artist", "mbid": "not-an-id", "root_folder_id": 1,
                        "quality_profile_id": 5, "metadata_profile_id": 1})
    msg = await ws.receive_json()
    assert not msg["success"]                                              # bad input is refused before reaching Audarr


async def test_unload(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await setup(hass, aioclient_mock)
    assert await hass.config_entries.async_unload(entry.entry_id)
