"""State reader for the third-party Alternative A2DP Driver (AltA2DP).

The Luculent Systems driver replaces Microsoft's ``BthA2dp.sys`` for the
A2DP profile.  When it is active, the Microsoft ``BthA2DP`` ETW provider emits
no events at all (verified on a live 45 s capture: 0 raw events while music was
playing), so codec information has to come from the driver's own state.

AltA2DP publishes per-device state under::

    HKLM\\SYSTEM\\CurrentControlSet\\Services\\AltA2DP\\Parameters\\Devices\\
        Current\\<device key>

The device key is ``"0000" + Bluetooth address`` (lower-case hex), and the
values are written live by the driver.  ``Opened`` is 1 while the A2DP stream
is open, ``Bitrate`` carries the current bitrate in bit/s while audio flows,
and ``Codec`` is a bit flag identifying the negotiated codec.

The enum values below were verified against the AltA2DP configuration UI by
selecting each supported codec and reading the registry:

* ``1`` -> SBC, ``2`` -> AAC, ``4`` -> LDAC (each selected individually).
* The device capability mask uses the same bit positions: the test headset
  (SBC + AAC + LDAC) reports ``Capability\\...\\Codec = 7 = 1 | 2 | 4``, and
  the UI disables aptX / aptX HD / aptX LL for it.  The aptX family flags are
  therefore ``8`` (aptX), ``16`` (aptX HD) and ``32`` (aptX LL), in the order
  the UI lists them; these three could not be selected on this headset and
  have not been observed live.

For LDAC, the per-parameter values were also checked against the UI's
"Current status" panel: ``LdacSamplingFrequency`` 4 -> 96 kHz and 16 -> 48 kHz,
``LdacChannelMode`` 1 -> Stereo, ``LdacSampleFormat`` 2 -> 24 bit and
``Bitrate`` 330000 -> 330 kbps.  Values outside this verified table are left
out of the parameter summary instead of being guessed.
"""

from __future__ import annotations

import re
import time
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from .codec_events import ALT_A2DP_SOURCE, CodecObservation
from .i18n import tr

try:  # pragma: no cover - platform dependent
    import winreg
except ImportError:  # pragma: no cover
    winreg = None  # type: ignore[assignment]

_DEVICES_KEY = r"SYSTEM\CurrentControlSet\Services\AltA2DP\Parameters\Devices"
_ENUM_BTH_KEY = r"SYSTEM\CurrentControlSet\Enum\BTHENUM"
_A2DP_SERVICE_PREFIX = "{0000110B-"
_ALT_SERVICE_NAME = "alta2dp"


@dataclass(frozen=True)
class AltDeviceState:
    """Values read from one AltA2DP registry group for one device."""

    address: str
    codec: int | None = None
    opened: int | None = None
    bitrate: int | None = None
    raw: dict[str, Any] | None = None


# Codec flag -> (standard codec id, vendor id, vendor codec id)
ALT_CODEC_IDENTITIES: dict[int, tuple[int, int, int]] = {
    1: (0x00, 0x0000, 0x0000),           # SBC
    2: (0x02, 0x0000, 0x0000),           # AAC
    4: (0xFF, 0x012D, 0x00AA),           # LDAC
    8: (0xFF, 0x004F, 0x0001),           # aptX
    16: (0xFF, 0x00D7, 0x0024),          # aptX HD
    32: (0xFF, 0x000A, 0x0002),          # aptX Low Latency
}

# Only values whose meaning was confirmed against the AltA2DP UI are listed.
_LDAC_CHANNEL_MODES = {1: "param.stereo"}
_LDAC_SAMPLING_FREQUENCIES = {4: "96 kHz", 16: "48 kHz"}
_LDAC_SAMPLE_FORMATS = {2: "param.bits_24"}


def format_bitrate(bitrate_bps: int | None) -> str:
    """Format a bit/s value as kbps without inventing precision."""

    if bitrate_bps is None or bitrate_bps <= 0:
        return ""
    kbps = Decimal(bitrate_bps) / Decimal(1000)
    rounded = kbps.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    if rounded == rounded.to_integral_value():
        return f"{int(rounded)} kbps"
    return f"{rounded} kbps"


def build_alt_detail(codec: int | None, values: dict[str, Any]) -> str:
    """Build a localized parameter summary from verified mappings only."""

    parts: list[str] = []
    if codec == 4:  # LDAC
        channel_key = _LDAC_CHANNEL_MODES.get(_as_int(values.get("LdacChannelMode")))
        if channel_key:
            parts.append(tr(channel_key))
        sampling = _LDAC_SAMPLING_FREQUENCIES.get(_as_int(values.get("LdacSamplingFrequency")))
        if sampling:
            parts.append(sampling)
        sample_key = _LDAC_SAMPLE_FORMATS.get(_as_int(values.get("LdacSampleFormat")))
        if sample_key:
            parts.append(tr(sample_key))
    bitrate = format_bitrate(_as_int(values.get("Bitrate")))
    if bitrate:
        parts.append(bitrate)
    return " · ".join(parts)


def build_alt_observation(
    address: str | None,
    values: dict[str, Any] | None,
    now: float | None = None,
) -> CodecObservation | None:
    """Turn AltA2DP ``Current`` values into an observation, if a stream is open.

    ``Opened`` must be 1: the driver stores the last chosen codec even while
    the device is disconnected (``Opened = 0``), which does not prove that the
    codec is currently in use.
    """

    if not address or not isinstance(values, dict):
        return None
    if _as_int(values.get("Opened")) != 1:
        return None
    codec = _as_int(values.get("Codec"))
    identity = ALT_CODEC_IDENTITIES.get(codec) if codec is not None else None
    if identity is None:
        return None
    standard, vendor, vendor_codec = identity
    return CodecObservation(
        address=normalize_address(address) or address,
        standard=standard,
        vendor=vendor,
        vendor_codec=vendor_codec,
        source=ALT_A2DP_SOURCE,
        timestamp=time.time() if now is None else float(now),
        detail=build_alt_detail(codec, values),
    )


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, bytes) and len(value) == 4:
        return int.from_bytes(value, "little")
    return None


def normalize_address(address: str | None) -> str | None:
    if not address:
        return None
    text = re.sub(r"[^0-9A-Fa-f]", "", str(address)).upper()
    return text if len(text) == 12 else None


def device_key(address: str) -> str:
    """Return the AltA2DP per-device registry key for a Bluetooth address."""

    clean = normalize_address(address)
    if clean is None:
        raise ValueError(f"invalid Bluetooth address: {address!r}")
    return "0000" + clean.lower()


def _read_values(key_path: str) -> dict[str, Any] | None:
    if winreg is None:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
            count = winreg.QueryInfoKey(key)[1]
            values: dict[str, Any] = {}
            for index in range(count):
                try:
                    name, value, _ = winreg.EnumValue(key, index)
                    values[name] = value
                except OSError:
                    continue
            return values
    except OSError:
        return None


def read_device_values(address: str, group: str = "Current") -> dict[str, Any] | None:
    """Read one AltA2DP registry group for a device (read-only)."""

    try:
        key = device_key(address)
    except ValueError:
        return None
    return _read_values(f"{_DEVICES_KEY}\\{group}\\{key}")


def read_device_state(address: str, group: str = "Current") -> AltDeviceState | None:
    values = read_device_values(address, group)
    if values is None:
        return None
    clean = normalize_address(address)
    if clean is None:
        return None
    return AltDeviceState(
        address=clean,
        codec=_as_int(values.get("Codec")),
        opened=_as_int(values.get("Opened")),
        bitrate=_as_int(values.get("Bitrate")),
        raw=values,
    )


def read_alt_observation(address: str, now: float | None = None) -> CodecObservation | None:
    return build_alt_observation(address, read_device_values(address, "Current"), now)


def is_alt_driver_active(address: str | None) -> bool:
    """Return True when the A2DP device node is serviced by ``AltA2DP``."""

    if winreg is None or not address:
        return False
    clean = normalize_address(address)
    if clean is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _ENUM_BTH_KEY) as root:
            hw_count = winreg.QueryInfoKey(root)[0]
            for hw_index in range(hw_count):
                try:
                    hw_name = winreg.EnumKey(root, hw_index)
                except OSError:
                    continue
                if not hw_name.upper().startswith(_A2DP_SERVICE_PREFIX):
                    continue
                try:
                    with winreg.OpenKey(root, hw_name) as hw_key:
                        inst_count = winreg.QueryInfoKey(hw_key)[0]
                        for inst_index in range(inst_count):
                            try:
                                inst_name = winreg.EnumKey(hw_key, inst_index)
                            except OSError:
                                continue
                            # Instance names end with "<address>_C00000000".
                            if clean not in inst_name.upper():
                                continue
                            try:
                                with winreg.OpenKey(hw_key, inst_name) as inst_key:
                                    service, _ = winreg.QueryValueEx(inst_key, "Service")
                            except OSError:
                                continue
                            if str(service).strip().lower() == _ALT_SERVICE_NAME:
                                return True
                except OSError:
                    continue
    except OSError:
        return False
    return False


def poll_alt_devices(devices: Iterable[Any], now: float | None = None) -> tuple[set[str], list[CodecObservation]]:
    """Inspect active A2DP devices; return (AltA2DP addresses, observations).

    Read-only.  ``devices`` are objects with ``address`` attributes from
    :func:`core.devices.scan_snapshot`.
    """

    alt_addresses: set[str] = set()
    observations: list[CodecObservation] = []
    for device in devices:
        address = normalize_address(getattr(device, "address", None))
        if address is None:
            continue
        if not is_alt_driver_active(address):
            continue
        alt_addresses.add(address)
        observation = build_alt_observation(address, read_device_values(address, "Current"), now)
        if observation is not None:
            observations.append(observation)
    return alt_addresses, observations
