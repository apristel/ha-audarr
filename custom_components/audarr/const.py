"""Constants for the Audarr integration."""
DOMAIN = "audarr"
DEFAULT_SCAN_INTERVAL = 30          # seconds
CONF_SCAN_INTERVAL = "scan_interval"
CARD_URL = "/audarr_static/audarr-card.js"
GITHUB_LATEST = "https://api.github.com/repos/apristel/audarr/releases/latest"
EVENTS = ("grab", "import", "failure", "rip", "test")
# action option (lower-case, as Home Assistant requires) -> Audarr command name
COMMANDS = {"rss_sync": "RssSync", "missing_album_search": "MissingAlbumSearch", "refresh_all_artists": "RefreshAllArtists",
            "rescan_library": "RescanLibrary", "backup": "Backup", "housekeeping": "Housekeeping",
            "check_downloads": "CheckDownloads", "organize_all": "OrganizeAll"}
