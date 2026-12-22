"""Async local Dielle protocol: verified 2WL reads; experimental 2WC writes.

On the user's Grecale 70, 2WL reads measurements, and 2WC/0310 reads the
actual operating state. The 2WC setpoint write in whole degrees was validated
by a PowerShell test (21 -> 22 with delayed readback); other writes unverified.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
import re
from typing import Any

from .const import PORT, READ_COMMAND, READ_STATUS_COMMAND, FLAME_POWER_ID, FAN_POWER_ID, TARGET_ID, MIN_POWER_LEVEL, MAX_POWER_LEVEL

_HEX = re.compile(r"^[0-9a-fA-F]+$")


class ProtocolError(Exception):
    """Unexpected or malformed 4Heat reply."""


@dataclass(frozen=True)
class Reading:
    value: int
    marker: str
    frame: str
    lower_bound: int | None = None
    upper_bound: int | None = None


def parse_read_reply(response: Any) -> dict[str, Reading]:
    """Parse a `2WL` reply, retaining raw records for diagnosis.

    Field indexes match phendrickx/4heat_dielle. The three hex digits at
    positions 7:10 are the reported integer value; the preceding nibble is
    metadata for certain record types. Don't decode that nibble as the value.
    """
    if not isinstance(response, list) or not response:
        raise ProtocolError("La réponse n'est pas une liste JSON")
    if response[0] == "ERR":
        raise ProtocolError(f"Le module renvoie une erreur: {response!r}")
    if response[0] != "2WL":
        raise ProtocolError(f"Réponse inattendue: {response[0]!r}")
    readings: dict[str, Reading] = {}
    for frame in response[2:]:
        if not isinstance(frame, str) or len(frame) < 10:
            continue
        reg = frame[1:6].lower()
        value_hex = frame[7:10]
        if not (_HEX.fullmatch(reg) and _HEX.fullmatch(value_hex)):
            continue
        bounds = [None, None]
        # Record layouts reported by the Grecale:
        #   2005a: 21 / lower 10 / upper 40 (temperature)
        #   e016c and e023f: current level / lower 1 / upper 6.
        # Bounds are metadata observed in read frames; they do NOT establish
        # that a register accepts writes.
        if reg in (TARGET_ID, FLAME_POWER_ID, FAN_POWER_ID) and len(frame) >= 18:
            try:
                low = int(frame[10:14], 16)
                high = int(frame[14:18], 16)
                if ((reg == TARGET_ID and 5 <= low < high <= 80) or
                        (reg != TARGET_ID and 1 <= low < high <= 10)):
                    bounds = [low, high]
            except ValueError:
                pass
        readings[reg] = Reading(
            value=int(value_hex, 16), marker=frame[0], frame=frame,
            lower_bound=bounds[0], upper_bound=bounds[1],
        )
    if not readings:
        raise ProtocolError("Aucun registre exploitable trouvé dans la réponse")
    return readings


def parse_state_reply(response: Any) -> Reading:
    """Decode operating state from 2WC/0310, not legacy 2WL c8183.

    Owner verified: ["2WC","1","1000010000070004223700140800000008041f"]
    gives state=7 (extinction). Byte 5 = hex characters at indexes 10:12.
    """
    if not isinstance(response, list) or len(response) < 3:
        raise ProtocolError(f"Reponse 0310 incomplete: {response!r}")
    if response[0] == "ERR":
        raise ProtocolError(f"Reponse d'erreur 0310: {response!r}")
    if response[0] not in ("2WC", "2WR") or response[1] != "1":
        raise ProtocolError(f"En-tete 0310 inattendu: {response[:2]!r}")
    frame = response[2]
    if not isinstance(frame, str) or len(frame) < 12 or len(frame) % 2 or not _HEX.fullmatch(frame):
        raise ProtocolError(f"Trame 0310 invalide: {frame!r}")
    if not frame.startswith("1000"):
        raise ProtocolError(f"Type 0310 inattendu: {frame[:4]!r}")
    state = int(frame[10:12], 16)
    return Reading(value=state, marker="2WC/0310", frame=frame)


def make_temperature_command(value: int, lower: int = 10, upper: int = 40) -> str:
    """2WC consigne, EN DEGRES ENTIERS (sans facteur x10).

    Grecale 70: PowerShell a reussi avec la trame pour 22 degres:
      ["2WC","1","0512005a0016000a00280001000100"]
    Ne jamais copier le facteur x10 de certains autres poeles 4Heat Lite.
    """
    if any(type(x) is not int for x in (value, lower, upper)):
        raise ValueError("La consigne et ses limites doivent etre des entiers")
    if not (5 <= lower <= value <= upper <= 80):
        raise ValueError("Consigne hors limites du registre")
    payload = f"0512005a{value:04x}{lower:04x}{upper:04x}0001000100"
    return json.dumps(["2WC", "1", payload], separators=(",", ":"))


def make_level_command(register: str, level: int) -> str:
    """Generate one experimental 2WC level write.

    Flame 0e/016c and fan 0e/023f use the same working command layout.
    On this Grecale 70, P1-P5 are manual levels and P6 is the Auto setting.
    The Dielle controller remains authoritative about applying the command.
    Both writes require explicit opt-in and read-back checking.
    """
    if register not in (FLAME_POWER_ID, FAN_POWER_ID):
        raise ValueError("Registre de puissance non autorisé")
    if type(level) is not int or not MIN_POWER_LEVEL <= level <= MAX_POWER_LEVEL:
        raise ValueError("Réglage entier hors plage 1–6 (6 = Auto)")
    payload = f"050e{register[1:]}{level:04x}0001000700"
    return json.dumps(["2WC", "1", payload], separators=(",", ":"))


class DielleLocalClient:
    """Async TCP transport with connection-per-command and receive loop."""

    def __init__(self, host: str) -> None:
        self.host = host
        self._lock = asyncio.Lock()

    async def request(self, command: str) -> list[Any]:
        async with self._lock:
            return await asyncio.wait_for(self._request(command), timeout=9)

    async def _request(self, command: str) -> list[Any]:
        reader, writer = await asyncio.open_connection(self.host, PORT)
        try:
            writer.write(command.encode("ascii"))
            await writer.drain()
            buf = bytearray()
            while len(buf) < 65536:
                part = await asyncio.wait_for(reader.read(4096), timeout=5)
                if not part:
                    break
                buf.extend(part)
                try:
                    decoded = json.loads(buf.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue
                if not isinstance(decoded, list):
                    raise ProtocolError("La réponse TCP n'est pas une liste")
                return decoded
            raise ProtocolError(f"Réponse TCP vide ou incomplète ({len(buf)} octets)")
        finally:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), timeout=2)
            except (TimeoutError, OSError, ConnectionError):
                pass

    async def read(self) -> dict[str, Reading]:
        return parse_read_reply(await self.request(READ_COMMAND))

    async def read_state(self) -> Reading:
        """Read the real stove state. This command is read-only."""
        return parse_state_reply(await self.request(READ_STATUS_COMMAND))

    async def write(self, command: str) -> list[Any]:
        response = await self.request(command)
        if not response or response[0] == "ERR":
            raise ProtocolError(f"Commande refusée par le module: {response!r}")
        # A non-error TCP acknowledgement is not proof the stove obeyed it.
        return response
