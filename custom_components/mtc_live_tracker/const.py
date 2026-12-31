"""Constants for Chennai MTC Live Tracker."""

DOMAIN = "mtc_live_tracker"
VERSION = "0.1.0-beta.1"
USER_AGENT = (
    f"mtc-live-tracker/{VERSION} (+https://github.com/Mani13-PM/mtc-live-tracker)"
)
ATTRIBUTION = "Live bus data: MTC, via reclaim.city"
CONF_ALL_STOP_IDS = "all_stop_ids"
CONF_DESTINATIONS = "destinations"
CONF_ROUTES = "routes"
CONF_STOP_IDS = "stop_ids"
DEFAULT_SCAN_INTERVAL = 60
MIN_SCAN_INTERVAL = 30
MAX_SCAN_INTERVAL = 600
SLOTS = 3
