"""Native Dielle selectors: Mode de chauffe / Mode de ventilation.

The selections P1-P5 and Auto (level 6) retain the same numeric 2WC writes
as version 0.9.5. HA unique IDs and therefore existing entity IDs are kept.
"""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from .const import (
    DOMAIN, FLAME_POWER_ID, FAN_POWER_ID, MAX_POWER_LEVEL, MIN_POWER_LEVEL,
    POWER_OPTIONS, power_option, power_level,
)
from .entity import DielleEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    entities = []
    if coordinator.allow_flame:
        entities.append(DiellePowerSelect(coordinator, entry, FLAME_POWER_ID))
    if coordinator.allow_fan:
        entities.append(DiellePowerSelect(coordinator, entry, FAN_POWER_ID))
    async_add_entities(entities)


class DiellePowerSelect(DielleEntity, SelectEntity):
    _attr_options = list(POWER_OPTIONS)

    def __init__(self, coordinator, entry, register):
        super().__init__(coordinator, entry)
        self.register = register
        # Do not change the unique_id: preserve existing automations and registry.
        self._attr_unique_id = f"{self._device_id}_power_select_{register}"
        if register == FLAME_POWER_ID:
            self._attr_name = "Mode de chauffe"
            self._attr_icon = "mdi:fire"
        else:
            self._attr_name = "Mode de ventilation"
            self._attr_icon = "mdi:fan"

    @property
    def available(self):
        return super().available and self.register in (self.coordinator.data or {})

    @property
    def current_option(self) -> str | None:
        reading = (self.coordinator.data or {}).get(self.register)
        if reading is None or not MIN_POWER_LEVEL <= reading.value <= MAX_POWER_LEVEL:
            return None
        return power_option(reading.value)

    @property
    def extra_state_attributes(self):
        reading = (self.coordinator.data or {}).get(self.register)
        return {
            "puissance_reelle": power_option(reading.value) if reading else None,
            "ecriture": "Commande 2WC, vérifiée par relecture 2WL",
        }

    async def async_select_option(self, option: str) -> None:
        if option not in self._attr_options:
            raise ValueError(f"Mode de puissance invalide: {option}")
        await self.coordinator.set_power_level(self.register, power_level(option))
