<p align="center"><img src="https://raw.githubusercontent.com/apristel/audarr/main/docs/logo.svg" width="96" alt="Audarr"></p>

<h1 align="center">Audarr for Home Assistant</h1>

<p align="center">
  Your <a href="https://github.com/apristel/audarr">Audarr</a> music library in Home Assistant: sensors, actions, live events and a custom card.<br>
  <sub>by <a href="https://github.com/apristel">apristel</a> · <a href="https://apristel.github.io/audarr/">Audarr website</a></sub>
</p>

<p align="center">
  <a href="https://hacs.xyz"><img src="https://img.shields.io/badge/HACS-custom-19b37a?style=flat-square" alt="HACS custom"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2025.1%2B-3c8fdc?style=flat-square" alt="Home Assistant 2025.1+">
  <img src="https://img.shields.io/badge/license-GPL--3.0-19b37a?style=flat-square" alt="GPL-3.0">
</p>

<p align="center"><img src="docs/screenshots/card.jpg" alt="The Audarr card" width="80%"></p>

## Screenshots

<table>
<tr>
<td width="50%"><img src="docs/screenshots/browse-artists.jpg" alt="Browse artists"><br><b>Browse the library</b> — tap <i>Browse library</i> (or the artists/albums numbers): every artist, with a search box and how many of their albums you have.</td>
<td width="50%"><img src="docs/screenshots/browse-artist.jpg" alt="Artist page"><br><b>An artist's albums</b> — grouped into albums, EPs, singles and live/compilations, newest first. Badges: ✓ complete, 14/18 partial, missing, ↓ downloading. Tap the bio to read all of it.</td>
</tr>
<tr>
<td width="50%"><img src="docs/screenshots/album.jpg" alt="Album track list"><br><b>Tap any album</b> (anywhere in the card) — tracks with length, file quality and a ✓ for each one you have. The artist's name takes you to all their albums; <b>‹ Back</b> or Esc goes back a level.</td>
<td width="50%"><img src="docs/screenshots/album-missing.jpg" alt="Missing album"><br><b>Missing albums</b> — see what's not there yet and <i>Search now</i>.</td>
</tr>
<tr>
<td width="50%"><img src="docs/screenshots/add-search.jpg" alt="Add an artist: search"><br><b>Add an artist</b> — <i>Add artist</i> on the card (or <b>＋ Add</b> in the library browser) searches MusicBrainz. Each match shows its description, type, country and start year, so you can tell same-named bands apart; ones you already have say <i>In library</i>.</td>
<td width="50%"><img src="docs/screenshots/add-artist.jpg" alt="Add an artist: options"><br><b>Choose how</b> — root folder, which albums to monitor, quality and metadata profile, and whether to start searching. It starts with what most of your library uses and remembers your last choice. After adding, you land on the artist as the discography arrives.</td>
</tr>
<tr>
<td width="50%"><img src="docs/screenshots/card-wanted.jpg" alt="Wanted albums"><br><b>Wanted albums with covers</b> (<code>show_wanted</code>) — the 🔍 on a cover searches for it right away.</td>
<td width="50%"><img src="docs/screenshots/card-artists.jpg" alt="All artists"><br><b>All artists</b> (<code>show_artists</code>) — an artist grid with a filter, right on your dashboard.</td>
</tr>
</table>

<p align="center"><img src="docs/screenshots/phones.jpg" alt="The card on a phone" width="100%"><br><b>On a phone</b> — the pop-up becomes a bottom sheet.</p>

## What you get

### Audarr Buddies, entirely in Home Assistant

See each buddy’s chosen avatar and connection status on the card, plus a connected-buddy count and a separate connectivity sensor per buddy. Names update when you rename a connection in Audarr. New buddies appear without reloading the integration; removed buddies become unavailable.

Choose **Browse libraries** to see shared artists from every buddy together, or select one library. Search and page through the collection, open artists, browse their albums, and inspect the track lists. Select several artists, an entire available album, or individual songs, then choose the destination folder and quality/metadata profiles in HA. **Start copy** is the explicit confirmation that queues the transfer. Nothing copies just from browsing or connecting.

**Copy activity** stays inside HA too: follow preparation reports, skips and errors, transfer progress, and completed imports. Retry/resume interrupted copies or cancel with confirmation. An offline buddy does not prevent browsing the others. Own songs and incompatible editions are excluded from track selection. Copy management requires a Home Assistant administrator.

The `show_buddies` card option is on by default, but the section only appears when Buddies is enabled in Audarr. Dashboard actions can open the browser with `audarr: buddies`. Avatar images and shared album/artist artwork pass through HA authentication; the Audarr API key never goes to the browser.

![Buddy avatars and connection status in the Audarr card](docs/screenshots/buddies/status.png)

| Browse and select | Review before copying |
|---|---|
| ![Combined buddy libraries](docs/screenshots/buddies/browser.png) | ![Copy review inside Home Assistant](docs/screenshots/buddies/copy.png) |

Screenshots show the actual integration card with a demo collection.

**Compatibility:** library browsing and album/song copies work with Audarr versions that have Buddies. Artist batch copying requires Audarr 0.9.12+. Profile avatars and the expanded summary require Audarr **0.9.13+**; update both buddies for avatar exchange. Older peers show their initial. Current Audarr Library Only mode hides the card’s acquisition actions. The full integration suite runs on HA 2026.10.4; independent runtime checks on HA 2026.12.0 cover module imports, registration, buddy entities and copy commands.

### Audarr’s icon in the Marketplace

The integration includes Audarr’s own icon in standard and high resolution, using Home Assistant’s local `brand/` folder support (HA 2026.3+). No separate icon download is needed. After updating the integration, restart HA and refresh the browser if an old placeholder remains cached. Older HACS versions can still show a placeholder in their store even when HA’s integration page displays the correct icon.

| | |
|---|---|
| **Sensors** | Artists · Albums · Monitored albums · Tracks · Library size · Missing albums · Upgrades wanted · Wrong files · Downloading (with progress) · Blocked downloads · Health issues · Last added (with cover) · Next release · CD ripping (with progress) · Version |
| **Binary sensors** | Problem · Ripping · Ripping station online |
| **Buttons** | RSS sync · Search all missing · Refresh all artists · Rescan library · Back up now |
| **Calendar** | Album releases of your artists |
| **To-do list** | Wanted albums. Tick one off and Audarr searches for it right away |
| **Update** | Tells you when a new Audarr release is out |
| **Events** | `audarr_grab`, `audarr_import`, `audarr_failure`, `audarr_rip`, pushed the moment they happen (the integration sets up Audarr's webhook for you) |
| **Actions** | `audarr.search_artist` · `audarr.add_artist` · `audarr.search_album` · `audarr.monitor_album` · `audarr.monitor_artist_albums` · `audarr.remove_from_queue` · `audarr.import_anyway` · `audarr.run_command` · `audarr.get_summary` |
| **Card** | `custom:audarr-card`: library numbers, live downloads with covers, CD rip progress, recently added, upcoming releases, one-tap actions. Tap any album for a pop-up with its track list (what you have, what's missing, file quality); tap **Browse library** (or the artists/albums numbers) to go through every artist › their albums › tracks. Optional inline grid of all artists (`show_artists: true`). The missing number and the health/blocked/downloading chips open pop-up lists. **Add artist** searches MusicBrainz and adds one with your choice of folder, monitoring and profiles. Included and loaded automatically, with a visual editor |

Covers load through Home Assistant's own login, so your Audarr API key never reaches the browser.

## Install

1. Add this repository:
   - **Home Assistant 2026.11 and newer:** **Settings › Marketplace › ⋮ › Add from link**, paste
     `https://github.com/apristel/ha-audarr`, type **Integration** (custom links need a GitHub account connected in the
     Marketplace).
   - **Older versions with HACS:** **HACS** › ⋮ › **Custom repositories** › add `https://github.com/apristel/ha-audarr`,
     type **Integration**.
2. Find **Audarr** in the list, **Download**, then restart Home Assistant. (Manual install: copy
   `custom_components/audarr` into your `config/custom_components/` folder and restart.)
3. **Settings › Devices & services › Add integration › Audarr**. Enter Audarr's address (`http://192.168.1.10:8690`) and its
   API key (Audarr › Settings › General).

Then add the card: edit a dashboard › **Add card** › **Audarr**.

**Update button disabled after an older installation?** Some early installs were tracked by a commit such as `2683424` instead of a release number. Marketplace can show the new release while HA’s update dialog incorrectly says **Up-to-date**. Open Audarr’s Marketplace page → **⋮ → Install another version**, select **v0.1.8** (or the current named release), and choose **Update** in that version dialog. Restart HA afterward. The installation is then tracked by a release version for future updates; no removal or reconfiguration is needed.

```yaml
type: custom:audarr-card
# optional:
title: Music
show_upcoming: false
recent_count: 6
```

**Wanted albums with covers:** a second card showing only that section, with a 🔍 on each cover to search for it now:

```yaml
type: custom:audarr-card
show_header: false
show_stats: false
show_downloads: false
show_ripping: false
show_recent: false
show_upcoming: false
show_actions: false
show_wanted: true
wanted_count: 24
```

**All artists:** a card with just the artist grid (tap one to browse their albums):

```yaml
type: custom:audarr-card
show_header: false
show_stats: false
show_downloads: false
show_ripping: false
show_recent: false
show_upcoming: false
show_actions: false
show_artists: true
```

Needs Audarr **0.9.5 or newer** (for the one-call summary and richer events): [get Audarr](https://github.com/apristel/audarr#quick-start).

**Pop-up lists from your own tiles.** The card's numbers and chips open pop-up lists (missing albums, upgrades
wanted, downloads, health). Tiles elsewhere on the same dashboard can open them too, with a `fire-dom-event` tap action:

```yaml
type: tile
entity: sensor.audarr_missing_albums
tap_action:
  action: fire-dom-event
  audarr: missing      # missing · cutoff (upgrades wanted) · mismatch (wrong files) · queue · health · recent · upcoming · browse · add
hold_action:
  action: more-info    # long-press still shows the sensor's history
```

The dashboard needs an Audarr card on it (any section, any options) to show the pop-up.

## Automation ideas

```yaml
# Announce new albums on a speaker
triggers:
  - trigger: event
    event_type: audarr_import
actions:
  - action: tts.speak
    target: {entity_id: tts.home_assistant_cloud}
    data:
      media_player_entity_id: media_player.office
      message: "New in the library: {{ trigger.event.data.album }} by {{ trigger.event.data.artist }}"
```

```yaml
# "Add Royal Blood" from a script or Assist
action: audarr.add_artist
data: {name: Royal Blood, monitor: all, search: true}
```

```yaml
# Flash a light when a CD rip finishes
triggers:
  - trigger: event
    event_type: audarr_rip
actions:
  - action: light.turn_on
    target: {entity_id: light.office}
    data: {flash: short}
```

## Development

```bash
pip install pytest-homeassistant-custom-component
pytest            # config flow, entities, actions, webhook events, card data
```

## License

GPL-3.0, like Audarr itself. Made by [apristel](https://github.com/apristel).
