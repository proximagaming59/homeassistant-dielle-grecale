"""Update coordinator; opt-in writes are verified wherever possible."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import logging

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    DOMAIN, OFF_COMMAND, ON_COMMAND, OFF_STATES, STATE_ID, TARGET_ID,
    FLAME_POWER_ID, FAN_POWER_ID, MIN_POWER_LEVEL, MAX_POWER_LEVEL, RUNNING_STATES,
)
from .protocol import (
    DielleLocalClient, ProtocolError, Reading,
    make_temperature_command, make_level_command,
)

_LOGGER = logging.getLogger(__name__)


class DielleCoordinator(DataUpdateCoordinator[dict[str, Reading]]):
    def __init__(
        self,
        hass: HomeAssistant,
        host: str,
        *,
        allow_setpoint: bool = False,
        allow_power: bool = False,
        allow_flame: bool = False,
        allow_fan: bool = False,
    ) -> None:
        self.client = DielleLocalClient(host)
        self.allow_setpoint = allow_setpoint
        self.allow_power = allow_power
        self.allow_flame = allow_flame
        self.allow_fan = allow_fan
        # Serialized writes; never retransmit commands automatically.
        self._level_write_lock = asyncio.Lock()
        self._setpoint_write_lock = asyncio.Lock()
        super().__init__(
            hass, _LOGGER, name=DOMAIN, update_interval=timedelta(seconds=60)
        )

    async def _async_update_data(self) -> dict[str, Reading]:
        try:
            readings = await self.client.read()
            # Do not infer state from legacy c8183. If the 0310 query fails,
            # the state is unknown, rather than incorrectly reported as Marche.
            try:
                readings[STATE_ID] = await self.client.read_state()
            except (OSError, TimeoutError, ProtocolError, ValueError) as exc:
                _LOGGER.warning("Etat réel 0310 indisponible : %s", exc)
            _LOGGER.debug("Dielle local: %s mesures (dont état 0310 si disponible)", len(readings))
            return readings
        except (OSError, TimeoutError, ProtocolError, ValueError) as exc:
            raise UpdateFailed(f"Erreur de lecture locale : {exc}") from exc

    async def set_target(self, temperature: float) -> None:
        """Send one validated 2WC setpoint write; allow delayed readback.

        Never send an automatic second write. Some Grecale 70 modules apply
        the requested setpoint after more than 3 seconds.
        """
        if not self.allow_setpoint:
            raise HomeAssistantError("Ecriture de consigne desactivee")
        if not isinstance(temperature, (int, float)) or not float(temperature).is_integer():
            raise HomeAssistantError("Consigne en degres entiers uniquement")
        target = int(temperature)
        async with self._setpoint_write_lock:
            current = (self.data or {}).get(TARGET_ID)
            if current is None or current.lower_bound is None or current.upper_bound is None:
                raise HomeAssistantError("Limites de consigne non disponibles : ecriture refusee")
            lower, upper = current.lower_bound, current.upper_bound
            if not lower <= target <= upper:
                raise HomeAssistantError(f"Consigne hors limites {lower}–{upper} °C")
            if current.value == target:
                return
            command = make_temperature_command(target, lower, upper)
            _LOGGER.info("Ecriture 2WC Dielle : consigne %d °C", target)
            try:
                ack = await self.client.write(command)
                _LOGGER.debug("Accuse de reception (non definitif) : %r", ack)
            except (OSError, TimeoutError, ProtocolError, ValueError) as exc:
                raise HomeAssistantError(
                    "Commande de consigne incertaine. Verifiez la valeur sur l'application "
                    "Dielle avant de recommencer. " + str(exc)
                ) from exc
            # 12 X 5 s = max. 60 s, read-only. A 2WC ACK is not final proof.
            for attempt in range(12):
                await asyncio.sleep(5)
                try:
                    readings = await self.client.read()
                except (OSError, TimeoutError, ProtocolError, ValueError) as exc:
                    _LOGGER.warning("Relecture de consigne %d/12 impossible: %s", attempt + 1, exc)
                    continue
                observed = readings.get(TARGET_ID)
                if observed is not None and observed.value == target:
                    _LOGGER.info("Consigne %d °C confirmee par 2WL apres %d s", target, 5 * (attempt + 1))
                    # Refresh both 2WL measurements and 2WC/0310 state.
                    await self.async_request_refresh()
                    return
            raise HomeAssistantError(
                "Consigne envoyee mais pas encore confirmee apres 60 s. "
                "Ne repetez pas la commande sans verifier l'application officielle."
            )

    def _power_label_and_permission(self, register: str) -> tuple[str, bool]:
        if register == FLAME_POWER_ID:
            return "flamme", self.allow_flame
        if register == FAN_POWER_ID:
            return "ventilation", self.allow_fan
        raise HomeAssistantError("Registre de puissance non autorisé")

    def _validate_power_level(self, register: str, level: float) -> tuple[str, int]:
        label, allowed = self._power_label_and_permission(register)
        if not allowed:
            raise HomeAssistantError(f"Écriture de puissance {label} désactivée dans les options")
        if not isinstance(level, (int, float)) or not float(level).is_integer():
            raise HomeAssistantError("Puissance P entière requise")
        requested = int(level)
        if not MIN_POWER_LEVEL <= requested <= MAX_POWER_LEVEL:
            raise HomeAssistantError("Seuls P1 à P5 et Auto sont disponibles")
        reading = (self.data or {}).get(register)
        if (reading is None or reading.lower_bound is None or
                reading.upper_bound is None or
                not reading.lower_bound <= requested <= reading.upper_bound):
            raise HomeAssistantError("Limites du registre indisponibles ou choix hors plage")
        return label, requested

    async def _read_state_fresh(self) -> int | None:
        """Return live state; never trust a cached state for a combustion write."""
        try:
            state = await self.client.read_state()
        except (OSError, TimeoutError, ProtocolError, ValueError) as exc:
            _LOGGER.warning("État 0310 illisible ; écriture non envoyée : %s", exc)
            return None
        self.async_set_updated_data({**(self.data or {}), STATE_ID: state})
        return state.value

    async def set_power_level(self, register: str, level: float) -> None:
        """Send the normal 2WC level request immediately regardless of stove phase.

        Only the Home Assistant-specific state gate is removed. The onboard
        Dielle controller still determines whether/how the requested value is
        applied. This integration cannot override any hardware interlock.
        One explicit user request results in at most one outbound write.
        """
        label, requested = self._validate_power_level(register, level)
        async with self._level_write_lock:
            await self._write_level_locked(register, requested, label)

    async def _write_level_locked(self, register: str, requested: int, label: str) -> None:
        """Send one experimental 2WC write, without automatic retries.

        Caller holds the level-write lock. No Home Assistant-specific state
        filter; the Dielle controller alone accepts or refuses its commands.
        """
        reading = (self.data or {}).get(register)
        if reading is None:
            raise HomeAssistantError("Registre indisponible")
        if reading.value == requested:
            self.async_set_updated_data(dict(self.data or {}))
            return
        cmd = make_level_command(register, requested)
        _LOGGER.warning(
            "Essai 2WC EXPÉRIMENTAL %s P%d. L'écriture du registre %s "
            "n'a pas été validée sur le Grecale 70 ; ne pas automatiser.",
            label, requested, register,
        )
        try:
            ack = await self.client.write(cmd)
            _LOGGER.debug("Réponse 2WC %s (non définitive): %r", register, ack)
        except (OSError, TimeoutError, ProtocolError, ValueError) as exc:
            # A network exception does not prove the stove ignored the write.
            raise HomeAssistantError(
                f"Commande {label} incertaine : {exc}. Contrôlez l'application "
                "officielle avant tout nouvel essai."
            ) from exc
        # Never retransmit automatically. 2WL can lag behind by seconds.
        for delay in (3, 5, 7, 10, 10):
            await asyncio.sleep(delay)
            try:
                updated = await self.client.read()
            except (OSError, TimeoutError, ProtocolError, ValueError) as exc:
                _LOGGER.warning("Relecture %s impossible : %s", label, exc)
                continue
            self.async_set_updated_data({**(self.data or {}), **updated})
            observed = updated.get(register)
            if observed is not None and observed.value == requested:
                self.async_set_updated_data(dict(self.data or {}))
                _LOGGER.info("Puissance %s P%d confirmée par lecture", label, requested)
                return
        raise HomeAssistantError(
            f"Commande {label} envoyée, mais P{requested} non confirmé après 35 s. "
            "Contrôlez le poêle avant de renouveler la demande."
        )

    async def _send_power(self, command: str, *, action: str) -> None:
        """One guarded ON/OFF request, with the most recent 0310 stove state.

        User can request ignition in state 7 (Extinction) via the normal
        2WC ON command, so the appliance firmware decides whether to resume.
        No firmware interlock, alarm, or lockout is bypassed.
        """
        if not self.allow_power:
            raise HomeAssistantError("Marche / arrêt expérimental désactivé")

        try:
            current = await self.client.read_state()
        except (OSError, TimeoutError, ProtocolError, ValueError) as exc:
            raise HomeAssistantError("État réel 0310 illisible, commande annulée") from exc
        self.async_set_updated_data({**(self.data or {}), STATE_ID: current})
        state = current.value
        if action == "allumer":
            if state in {0, 7}:
                # Dielle permits fast restart during cooldown on supported models.
                # Send exactly one NORMAL ON request; firmware owns interlocks.
                _LOGGER.info(
                    "Demande de démarrage normal en état %d (0=Arrêt, 7=Extinction)",
                    state,
                )
            elif state in RUNNING_STATES or state in {1, 2, 3, 4, 10}:
                # Already started or starting; don't reissue ignition.
                _LOGGER.info("Ordre ON ignoré : poêle déjà actif (état %d)", state)
                return
            elif state in {8, 9}:
                raise HomeAssistantError(
                    "Sécurité/blocage actif : aucun allumage à distance autorisé."
                )
            else:
                raise HomeAssistantError(
                    f"Allumage depuis l'état {state} non validé sur ce Grecale. "
                    "Utilisez le panneau ou l'application officielle."
                )
        elif action == "éteindre":
            if state in OFF_STATES:
                # Includes cooldown: no duplicate stop command.
                return
        else:
            raise HomeAssistantError("Action inconnue")

        _LOGGER.warning("Commande 2WC expérimentale Dielle : %s (état avant=%d)", action, state)
        try:
            reply = await self.client.write(command)
            _LOGGER.debug("Réponse TCP %s (ne prouve pas l'exécution): %r", action, reply)
        except (OSError, TimeoutError, ProtocolError, ValueError) as exc:
            raise HomeAssistantError(
                "Commande non confirmée, vérifiez l'état du poêle : " + str(exc)
            ) from exc
        # Keep measured state truthful; never flip the switch optimistically.
        try:
            await self.async_request_refresh()
        except Exception as exc:
            _LOGGER.warning("Actualisation après %s échouée: %s", action, exc)

    async def turn_on(self) -> None:
        await self._send_power(ON_COMMAND, action="allumer")

    async def turn_off(self) -> None:
        await self._send_power(OFF_COMMAND, action="éteindre")
