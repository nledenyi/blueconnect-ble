"""Constants for the Zodiac Blue Connect (BLE) integration."""

from datetime import timedelta

DOMAIN = "blueconnect_ble"

# The sensor measures about once an hour. Older readings are not shown as current.
MAX_AGE = timedelta(hours=6)

MANUFACTURER = "Zodiac"
# Covers the whole 2026 "BC3" family. The Gold/Silver split is not stated in the
# advert: the only tell is a missing conductivity cell, which a Gold with a
# failed cell would also show, so it is not safe to name the variant from it.
MODEL = "Blue Connect 3"

# Config-entry data keys.
CONF_ADDRESS = "address"
CONF_SERIAL = "serial"
CONF_NAME = "name"

# Calibration: a single-point additive offset per reading (like the app), stored in
# the config entry's options. sensor key -> (step, min, max, unit) for the options form.
CALIBRATION_FIELDS: dict[str, tuple[float, float, float, str]] = {
    "temperature": (0.1, -5.0, 5.0, "°C"),
    "ph": (0.1, -2.0, 2.0, "pH"),
    "orp": (1.0, -500.0, 500.0, "mV"),
    "conductivity": (10.0, -5000.0, 5000.0, "µS/cm"),
    "salinity": (0.1, -5.0, 5.0, "g/L"),
}


def offset_key(sensor_key: str) -> str:
    """Option key holding the calibration offset for a given sensor key."""
    return f"{sensor_key}_offset"
