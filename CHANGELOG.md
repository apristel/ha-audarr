# Changelog

## 0.1.8

- Browse all buddy libraries together or one buddy at a time, with artist search, pagination, albums, artwork and song lists.
- Select multiple artists, an available album or individual songs. Review the destination and profiles before explicitly starting a copy.
- Follow copy preparation, progress, skips and errors inside HA. Retry/resume or cancel with confirmation, without opening Audarr.
- Display buddy avatars, live connection status, a connected-buddy count and individual connectivity sensors. New connections appear without reloading; renamed and removed connections update automatically.
- Proxy images through HA authentication. Keep Audarr’s API key out of browser requests and restrict copy management to HA administrators.
- Honor current Audarr Library Only and optional-feature settings in the card.
- Include local Audarr brand icons for the Marketplace and integration pages on HA 2026.3+.

Use Audarr 0.9.13+ on both buddies for avatar exchange; artist batch copying requires Audarr 0.9.12+. Older buddies retain their initial placeholder. Updating this integration requires a Home Assistant restart. If the card remains cached afterward, refresh the dashboard browser.
