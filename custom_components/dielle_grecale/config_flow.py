"""UI setup and independent experimental-write opt-ins."""
from __future__ import annotations

import asyncio

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_NAME

from .const import (
    CONF_ENABLE_POWER, CONF_ENABLE_SETPOINT, CONF_ENABLE_FLAME, CONF_ENABLE_FAN, CONF_ENABLE_2WC,
    DEFAULT_HOST, DEFAULT_NAME, DOMAIN,
)
from .protocol import DielleLocalClient, ProtocolError


class DielleGrecaleConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            await self.async_set_unique_id(host)
            self._abort_if_unique_id_configured()
            try:
                await DielleLocalClient(host).read()
            except (OSError, TimeoutError, asyncio.TimeoutError, ProtocolError, ValueError):
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(
                    title=user_input[CONF_NAME].strip() or DEFAULT_NAME,
                    data={CONF_HOST: host, CONF_NAME: user_input[CONF_NAME].strip()},
                )
        schema = vol.Schema({
            vol.Required(CONF_NAME, default=(user_input or {}).get(CONF_NAME, DEFAULT_NAME)): str,
            vol.Required(CONF_HOST, default=(user_input or {}).get(CONF_HOST, DEFAULT_HOST)): str,
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    def async_get_options_flow(config_entry):
        return DielleOptionsFlow(config_entry)


class DielleOptionsFlow(config_entries.OptionsFlow):
    def __init__(self, config_entry):
        self._entry = config_entry

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Required(
                    CONF_ENABLE_2WC,
                    default=bool(self._entry.options.get(CONF_ENABLE_2WC, False)),
                ): bool,
                vol.Required(
                    CONF_ENABLE_SETPOINT,
                    default=bool(self._entry.options.get(CONF_ENABLE_SETPOINT, False)),
                ): bool,
                vol.Required(
                    CONF_ENABLE_POWER,
                    default=bool(self._entry.options.get(CONF_ENABLE_POWER, False)),
                ): bool,
                vol.Required(
                    CONF_ENABLE_FLAME,
                    default=bool(self._entry.options.get(CONF_ENABLE_FLAME, False)),
                ): bool,
                vol.Required(
                    CONF_ENABLE_FAN,
                    default=bool(self._entry.options.get(CONF_ENABLE_FAN, False)),
                ): bool,
            }),
        )
