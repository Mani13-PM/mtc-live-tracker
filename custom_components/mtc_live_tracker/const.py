"""Constants for Chennai MTC Live Tracker."""

from datetime import timedelta

DOMAIN = "mtc_live_tracker"
VERSION = "0.1.0"
USER_AGENT = (
    f"mtc-live-tracker/{VERSION} (+https://github.com/Mani13-PM/mtc-live-tracker)"
)
ATTRIBUTION = "Live bus data: MTC, via reclaim.city"
CONF_STOP_IDS = "stop_ids"
REFRESH_INTERVAL = timedelta(seconds=60)
SLOTS = 3
