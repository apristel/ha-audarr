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

## What you get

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
| **Card** | `custom:audarr-card`: library numbers, live downloads with covers, CD rip progress, recently added, upcoming releases, one-tap actions. Tap any album for a pop-up with its track list (what you have, what's missing, file quality); tap **Browse library** (or the artists/albums numbers) to go through every artist › their albums › tracks. Optional inline grid of all artists (`show_artists: true`). Included and loaded automatically, with a visual editor |

Covers load through Home Assistant's own login, so your Audarr API key never reaches the browser.

## Install

1. **HACS** › ⋮ › **Custom repositories** › add `https://github.com/apristel/ha-audarr`, type **Integration**.
2. Find **Audarr** in HACS, **Download**, then restart Home Assistant.
3. **Settings › Devices & services › Add integration › Audarr**. Enter Audarr's address (`http://192.168.1.10:8690`) and its
   API key (Audarr › Settings › General).

Then add the card: edit a dashboard › **Add card** › **Audarr**.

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

Needs Audarr **0.9.4 or newer** (for the one-call summary and richer events).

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
