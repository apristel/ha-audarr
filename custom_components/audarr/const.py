"""Constants for the Audarr integration."""
DOMAIN = "audarr"
DEFAULT_SCAN_INTERVAL = 30          # seconds
CONF_SCAN_INTERVAL = "scan_interval"
CARD_URL = "/audarr_static/audarr-card.js"
GITHUB_LATEST = "https://api.github.com/repos/apristel/audarr/releases/latest"
EVENTS = ("grab", "import", "failure", "rip", "test")
COMMANDS = ["RssSync", "MissingAlbumSearch", "RefreshAllArtists", "RescanLibrary", "Backup", "Housekeeping",
            "CheckDownloads", "OrganizeAll"]
