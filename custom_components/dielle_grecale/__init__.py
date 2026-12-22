"""Local Dielle integration, isolated from the older 4heat domain."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import entity_registry as er
import logging

_LOGGER = logging.getLogger(__name__)

from .const import (
    CONF_ENABLE_POWER, CONF_ENABLE_SETPOINT, CONF_ENABLE_FLAME, CONF_ENABLE_FAN, CONF_ENABLE_2WC, DOMAIN,
)
from .coordinator import DielleCoordinator

PLATFORMS = ["sensor", "number", "select", "climate", "switch", "button"]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    # Preserve prior explicit opt-ins; power writes remain experimental.
    enabled = bool(entry.options.get(CONF_ENABLE_2WC, False))
    coordinator = DielleCoordinator(
        hass,
        entry.data[CONF_HOST],
        allow_setpoint=enabled and bool(entry.options.get(CONF_ENABLE_SETPOINT, False)),
        allow_power=enabled and bool(entry.options.get(CONF_ENABLE_POWER, False)),
        allow_flame=enabled and bool(entry.options.get(CONF_ENABLE_FLAME, False)),
        allow_fan=enabled and bool(entry.options.get(CONF_ENABLE_FAN, False)),
    )
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception as exc:
        raise ConfigEntryNotReady(f"Le module Dielle est inaccessible: {exc}") from exc
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    _remove_stale_raw_register_entities(hass, entry)
    _remove_stale_power_number_entities(hass, entry)
    _remove_stale_pending_buttons(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    success = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if success:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return success


def _remove_stale_raw_register_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove v0.1–0.4 raw register entity IDs from this integration's registry.

    Do not remove the six verified sensors, do not touch other integrations,
    and preserve all thermostat/command IDs. Removing entities from HA's
    registry does not delete historical sensor statistics.
    """
    from .const import ROOM_ID, TARGET_ID, EXHAUST_ID, LEGACY_STATE_SENSOR_ID, FLAME_POWER_ID, FAN_POWER_ID

    allowed = {ROOM_ID, TARGET_ID, EXHAUST_ID, LEGACY_STATE_SENSOR_ID, FLAME_POWER_ID, FAN_POWER_ID}
    registry = er.async_get(hass)
    device_id = entry.unique_id or entry.entry_id
    prefix = f"{device_id}_register_"
    for entity in list(registry.entities.values()):
        if entity.config_entry_id != entry.entry_id:
            continue
        if entity.platform != DOMAIN or not entity.unique_id.startswith(prefix):
            continue
        register = entity.unique_id[len(prefix):]
        if register not in allowed:
            _LOGGER.info("Suppression ancien registre diagnostic: %s", entity.entity_id)
            registry.async_remove(entity.entity_id)


def _remove_stale_power_number_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove only this integration's former numeric power sliders.

    The P1..P6 select entities replace them. Keep the target temperature
    number entity and every unrelated entity intact.
    """
    from .const import FLAME_POWER_ID, FAN_POWER_ID
    registry = er.async_get(hass)
    device_id = entry.unique_id or entry.entry_id
    identifiers = {f"{device_id}_level_command_{reg}" for reg in (FLAME_POWER_ID, FAN_POWER_ID)}
    for entity in list(registry.entities.values()):
        if entity.config_entry_id == entry.entry_id and entity.platform == DOMAIN and entity.unique_id in identifiers:
            _LOGGER.info("Remplacement du curseur par un selecteur P1-P6: %s", entity.entity_id)
            registry.async_remove(entity.entity_id)


def _remove_stale_pending_buttons(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove only the superseded v0.9.2 power queue action entities."""
    from .const import FLAME_POWER_ID, FAN_POWER_ID
    registry = er.async_get(hass)
    device_id = entry.unique_id or entry.entry_id
    obsolete = {
        f"{device_id}_apply_pending_{FLAME_POWER_ID}",
        f"{device_id}_apply_pending_{FAN_POWER_ID}",
        f"{device_id}_cancel_pending_power",
    }
    for entity in list(registry.entities.values()):
        if (entity.config_entry_id == entry.entry_id and
                entity.platform == DOMAIN and entity.unique_id in obsolete):
            _LOGGER.info("Suppression ancien bouton de demande: %s", entity.entity_id)
            registry.async_remove(entity.entity_id)
