"""Manual refresh button for the local Dielle readings."""
from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory

from .const import DOMAIN
from .entity import DielleEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([DielleRefreshButton(coordinator, entry)])


class DielleRefreshButton(DielleEntity, ButtonEntity):
    _attr_name = "Actualiser les mesures"
    _attr_icon = "mdi:refresh"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{self._device_id}_refresh"

    async def async_press(self):
        await self.coordinator.async_refresh()
