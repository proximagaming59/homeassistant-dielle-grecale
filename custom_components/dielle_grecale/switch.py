"""Opt-in power control only. Do not map standby to off automatically."""
from homeassistant.components.switch import SwitchEntity

from .const import DOMAIN, OFF_STATES, STATE_ID
from .entity import DielleEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if coordinator.allow_power:
        async_add_entities([DielleSwitch(coordinator, entry)])


class DielleSwitch(DielleEntity, SwitchEntity):
    _attr_name = "Marche / arrêt (test local)"
    _attr_icon = "mdi:power"

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{self._device_id}_switch_experimental"

    @property
    def available(self):
        return super().available and STATE_ID in (self.coordinator.data or {})

    @property
    def is_on(self):
        reading = (self.coordinator.data or {}).get(STATE_ID)
        return reading is not None and reading.value not in OFF_STATES

    async def async_turn_on(self, **kwargs):
        await self.coordinator.turn_on()

    async def async_turn_off(self, **kwargs):
        await self.coordinator.turn_off()
