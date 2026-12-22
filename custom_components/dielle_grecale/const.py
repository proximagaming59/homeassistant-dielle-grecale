"""Constants for the Dielle Grecale local integration."""

DOMAIN = "dielle_grecale"
CONF_ENABLE_SETPOINT = "enable_experimental_setpoint"
CONF_ENABLE_POWER = "enable_experimental_power"
CONF_ENABLE_FLAME = "enable_experimental_flame"
CONF_ENABLE_FAN = "enable_experimental_fan"
CONF_ENABLE_2WC = "enable_2wc_commands_v070"
# v0.1 option is intentionally NOT migrated automatically: each write mode
# requires separate informed opt-in in the new version.
CONF_LEGACY_ENABLE_CONTROL = "enable_experimental_control"
DEFAULT_NAME = "Dielle Grecale 70"
DEFAULT_HOST = "192.168.1.100"
PORT = 80
READ_COMMAND = '["2WL","0"]'
READ_STATUS_COMMAND = '["2WC","1","0310"]'

# 2WC commands match the published 4heatlite TCP examples. These have
# not been validated on this specific Grecale 70. Never enable without
# supervision, and never use in unattended automations.
ON_COMMAND = '["2WC","1","0504000000"]'
OFF_COMMAND = '["2WC","1","0505000000"]'

# Etat reel = octet 5 de la trame 0310 lue avec 2WC.
# L'ancien registre c8183 contient des informations differents et ne code PAS
# l'etat de marche. Ne plus s'en servir pour afficher l'etat du poele.
STATE_ID = "stove_state"
LEGACY_STATE_SENSOR_ID = "c8183"  # conserver unique_id de l'entite HA
ROOM_ID = "2fff7"    # Confirmed by user against the official Dielle app.
EXHAUST_ID = "2ffff" # Confirmed by user against the official Dielle app.
TARGET_ID = "2005a"  # Confirmed read-only via official app changing 21 -> 23.
FLAME_POWER_ID = "e016c"  # Flame, including P6 = automatic (confirmed on the Dielle).
FAN_POWER_ID = "e023f"    # Ventilation, including P6 = automatic (confirmed on the Dielle).

# Codes confirms: 7 = extinction sur ce Grecale 70 (test PowerShell).
# Les autres libelles sont bases sur le protocole 4Heat Lite, et devront etre
# confrontes a l'application Dielle si une ambiguite est constatee.
STATE_NAMES = {
    0: "Arrêt", 1: "Contrôle initial", 2: "Allumage", 3: "Allumage",
    4: "Allumage", 5: "Chauffe", 6: "Modulation", 7: "Extinction",
    8: "Sécurité", 9: "Blocage", 10: "Reprise d'allumage", 11: "Veille",
    13: "Chauffe",
}
OFF_STATES = frozenset({0, 7, 8, 9})
RUNNING_STATES = frozenset({5, 6, 13})

# The Grecale 70 reports bounds 1..6 on both power registers.
# Owner confirmed P6 is the automatic setting for flame and ventilation.
# Display Auto in Home Assistant, but encode it as the numeric level 6 in 2WC.
MIN_POWER_LEVEL = 1
MAX_POWER_LEVEL = 6


# Public UI options, numeric level 6 is the native Dielle automatic mode.
POWER_AUTO_LABEL = "Auto"
POWER_OPTIONS = tuple(f"P{level}" for level in range(1, MAX_POWER_LEVEL)) + (POWER_AUTO_LABEL,)


def power_option(level: int) -> str:
    """Human-readable setting; never change numeric Dielle register values."""
    return POWER_AUTO_LABEL if level == MAX_POWER_LEVEL else f"P{level}"


def power_level(option: str) -> int:
    """Decode HA selection to the same numeric 2WC value as v0.9.5."""
    if option == POWER_AUTO_LABEL:
        return MAX_POWER_LEVEL
    if option in POWER_OPTIONS:
        return int(option[1:])
    raise ValueError(f"Mode de puissance inconnu: {option!r}")
