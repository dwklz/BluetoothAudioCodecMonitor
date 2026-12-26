"""Discovery of Bluetooth audio endpoints and the system default output.

Windows stores every Core Audio render endpoint under
``HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\MMDevices\\Audio\\Render``.
For each endpoint we inspect the PnP device path to identify Bluetooth
Classic A2DP (service UUID 0x110B), Hands-Free (HFP) and LE Audio endpoints.
The registry is only read here; nothing is modified.
"""

from __future__ import annotations

import re
import time
import warnings
from dataclasses import dataclass, field
from typing import Any

from .i18n import tr

try:  # pragma: no cover - platform dependent
    import winreg
except ImportError:  # pragma: no cover
    winreg = None  # type: ignore[assignment]

_MM_RENDER = r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render"
_BT_ENUM = r"SYSTEM\CurrentControlSet\Enum\BTHENUM"

# PKEY_Device_FriendlyName (endpoint), PKEY_Device_DeviceDesc,
# PKEY_DeviceInterface_Bluetooth_DeviceAddress not required: the endpoint
# path carries the remote address for A2DP endpoints.
_PKEY_ENDPOINT_NAME = r"{b3f8fa53-0004-438e-9003-51a46e139bfc},6"
_PKEY_ENDPOINT_DESC = r"{a45c254e-df1c-4efd-8020-67d146a850e0},2"
_PKEY_DEVICE_PATH = r"{b3f8fa53-0004-438e-9003-51a46e139bfc},2"
_PKEY_SERVICE = r"{a8b865dd-2e3d-4094-ad97-e593a70c75d6},6"

_KIND_LABEL_KEYS = {
    "a2dp": "kind.a2dp",
    "hfp": "kind.hfp",
    "le_audio": "kind.le_audio",
    "bt_other": "kind.bt_other",
    "other": "kind.other",
}


@dataclass(frozen=True)
class AudioEndpoint:
    guid: str
    raw_name: str
    display_name: str
    state: int
    active: bool
    kind: str
    address: str | None
    device_path: str
    service: str


@dataclass(frozen=True)
class BtAudioDevice:
    address: str | None
    name: str
    endpoint_id: str
    kind: str
    raw_name: str = ""


@dataclass(frozen=True)
class DefaultOutput:
    endpoint_id: str
    guid: str
    name: str
    kind: str = "other"
    address: str | None = None
    is_a2dp: bool = False


@dataclass(frozen=True)
class DeviceSnapshot:
    active_a2dp: tuple[BtAudioDevice, ...] = ()
    active_other_bt: tuple[BtAudioDevice, ...] = ()
    paired_names: tuple[str, ...] = ()
    default_output: DefaultOutput | None = None
    scanned_at: float = field(default_factory=time.time)


def format_address(address: str | None) -> str:
    if not address:
        return ""
    text = re.sub(r"[^0-9A-Fa-f]", "", address).upper()
    if len(text) != 12:
        return address
    return ":".join(text[i:i + 2] for i in range(0, 12, 2))


def kind_label(kind: str) -> str:
    return tr(_KIND_LABEL_KEYS.get(kind, "kind.bluetooth_audio"))


def _reg_str(value: Any) -> str:
    if isinstance(value, str):
        return value.rstrip("\x00").strip()
    if isinstance(value, (bytes, bytearray)):
        raw = bytes(value)
        for encoding in ("utf-16-le", "utf-8", "mbcs"):
            try:
                text = raw.decode(encoding).rstrip("\x00").strip()
                if text and "\x00" not in text:
                    return text
            except (UnicodeDecodeError, LookupError):
                continue
    return ""


def _read_values(key: Any) -> dict[str, Any]:
    values: dict[str, Any] = {}
    try:
        count = winreg.QueryInfoKey(key)[1]
    except OSError:
        return values
    for index in range(count):
        try:
            name, value, _ = winreg.EnumValue(key, index)
            values[name] = value
        except OSError:
            continue
    return values


def extract_bluetooth_address(device_path: str) -> str | None:
    """Extract the 48-bit remote address from an endpoint device path.

    Typical A2DP interface path::

        {1}.BTHENUM\\{0000110b-...}\\7&28455384&2&402E4ABB8F68_C00000000
    """

    if not device_path:
        return None
    text = device_path.upper()
    match = re.search(r"BTHENUM\\DEV_([0-9A-F]{12})", text)
    if match:
        return match.group(1)
    matches = re.findall(r"(?:^|[&_\\])([0-9A-F]{12})(?=_|$)", text)
    return matches[-1] if matches else None


def clean_device_name(raw_name: str) -> str:
    """Turn an endpoint/device friendly name into a clean device name."""

    text = (raw_name or "").strip()
    if not text:
        return ""
    text = re.sub(r"\s+Hands-Free(?:\s+AG)?$", "", text, flags=re.IGNORECASE).strip()
    match = re.match(
        r"^(?:Headphones|Speakers|Stereo|Headset|Hands-Free|耳机|扬声器|头戴式耳机|免提)\s*[（(](.+)[）)]$",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        text = match.group(1).strip()
    return text


def lookup_pnp_name(address: str) -> str | None:
    """Read the PnP friendly name of a paired Bluetooth device."""

    if not address or len(address) != 12:
        return None
    key_path = f"{_BT_ENUM}\\DEV_{address.upper()}"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as dev_key:
            sub_count = winreg.QueryInfoKey(dev_key)[0]
            names: list[str] = []
            for index in range(sub_count):
                try:
                    sub_name = winreg.EnumKey(dev_key, index)
                    with winreg.OpenKey(dev_key, sub_name) as inst_key:
                        name = _reg_str(_read_values(inst_key).get("FriendlyName", ""))
                        if name:
                            names.append(name)
                except OSError:
                    continue
            if names:
                # Prefer the shortest name; some stacks append profile hints.
                names.sort(key=len)
                return clean_device_name(names[0])
    except OSError:
        return None
    return None


def classify_endpoint(raw_name: str, device_path: str, service: str) -> str | None:
    """Return the endpoint kind, or None for non-Bluetooth endpoints."""

    path_low = (device_path or "").lower()
    service_low = (service or "").lower()
    name_low = (raw_name or "").lower()
    haystack = f"{path_low} {service_low} {name_low}"
    if not any(token in haystack for token in ("bth", "a2dp", "bluetooth", "bthenum", "bthhf")):
        return None
    if "bthhfenum" in path_low or "bthhfaudio" in path_low or "bthhf" in service_low or "hands-free" in name_low:
        return "hfp"
    if "0000110b" in path_low or "a2dp" in service_low or "a2dp" in path_low or "a2dp" in name_low:
        return "a2dp"
    if any(token in haystack for token in ("bthle", "leaudio", "le audio", "le_audio", "le-audio")):
        return "le_audio"
    if "bth" in haystack:
        return "bt_other"
    return None


def scan_audio_endpoints() -> list[AudioEndpoint]:
    """Read all Bluetooth-related render endpoints from the registry."""

    if winreg is None:
        return []
    endpoints: list[AudioEndpoint] = []
    try:
        render_key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _MM_RENDER)
    except OSError:
        return endpoints
    with render_key:
        try:
            sub_count = winreg.QueryInfoKey(render_key)[0]
        except OSError:
            return endpoints
        for index in range(sub_count):
            try:
                guid = winreg.EnumKey(render_key, index)
                with winreg.OpenKey(render_key, guid) as ep_key:
                    state = int(_read_values(ep_key).get("DeviceState", 0) or 0)
                    try:
                        with winreg.OpenKey(ep_key, "Properties") as prop_key:
                            props = _read_values(prop_key)
                    except OSError:
                        props = {}
            except OSError:
                continue
            raw_name = _reg_str(props.get(_PKEY_ENDPOINT_NAME, ""))
            device_path = _reg_str(props.get(_PKEY_DEVICE_PATH, ""))
            service = _reg_str(props.get(_PKEY_SERVICE, ""))
            kind = classify_endpoint(raw_name, device_path, service)
            if kind is None:
                continue
            address = extract_bluetooth_address(device_path) if kind == "a2dp" else None
            desc = _reg_str(props.get(_PKEY_ENDPOINT_DESC, ""))
            base_name = raw_name or desc or tr("device.unknown")
            endpoints.append(AudioEndpoint(
                guid=guid.strip("{}").lower(),
                raw_name=base_name,
                display_name=clean_device_name(base_name) or base_name,
                state=state,
                active=(state == 1),
                kind=kind,
                address=address,
                device_path=device_path,
                service=service,
            ))
    return endpoints


def _extract_guid(endpoint_id: str) -> str:
    match = re.search(r"\{([0-9a-fA-F-]{36})\}\s*$", endpoint_id or "")
    return match.group(1).lower() if match else ""


def get_default_output(endpoints: list[AudioEndpoint]) -> DefaultOutput | None:
    """Return the current default console render endpoint (best effort)."""

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            from pycaw.pycaw import AudioUtilities

            device = AudioUtilities.GetSpeakers()
        endpoint_id = str(device.id)
        guid = _extract_guid(endpoint_id)
        try:
            friendly_name = str(device.FriendlyName)
        except Exception:
            friendly_name = ""
        matched = next((ep for ep in endpoints if ep.guid == guid), None)
        if matched is not None:
            is_a2dp = bool(matched.active and matched.kind == "a2dp")
            return DefaultOutput(
                endpoint_id=endpoint_id,
                guid=guid,
                name=friendly_name or matched.raw_name,
                kind=matched.kind,
                address=matched.address,
                is_a2dp=is_a2dp,
            )
        return DefaultOutput(
            endpoint_id=endpoint_id,
            guid=guid,
            name=friendly_name or tr("default.unknown_output"),
            kind="other",
            address=None,
            is_a2dp=False,
        )
    except Exception:
        return None


def scan_snapshot() -> DeviceSnapshot:
    """Take a snapshot of connected Bluetooth audio devices."""

    endpoints = scan_audio_endpoints()
    active_a2dp: list[BtAudioDevice] = []
    seen_a2dp: set[str] = set()
    active_other: list[BtAudioDevice] = []
    seen_other: set[tuple[str, str, str | None]] = set()
    paired_names: list[str] = []

    def add_paired(name: str) -> None:
        if name and all(existing.casefold() != name.casefold() for existing in paired_names):
            paired_names.append(name)

    # A2DP endpoints first so their names take priority for paired devices.
    for ep in endpoints:
        if ep.kind != "a2dp":
            continue
        name = (lookup_pnp_name(ep.address) if ep.address else None) or ep.display_name
        if ep.active and ep.address and ep.address not in seen_a2dp:
            seen_a2dp.add(ep.address)
            active_a2dp.append(BtAudioDevice(
                address=ep.address, name=name, endpoint_id=ep.guid,
                kind="a2dp", raw_name=ep.raw_name,
            ))
        add_paired(name)

    active_a2dp_names = {device.name.casefold() for device in active_a2dp}
    for ep in endpoints:
        if ep.kind == "a2dp" or not ep.active:
            if ep.kind != "a2dp":
                add_paired(ep.display_name)
            continue
        name = ep.display_name or ep.raw_name
        if ep.kind == "hfp" and name.casefold() in active_a2dp_names:
            # Same physical headset is already presented as active A2DP.
            continue
        key = (ep.kind, name.casefold(), ep.address)
        if key in seen_other:
            continue
        seen_other.add(key)
        active_other.append(BtAudioDevice(
            address=ep.address, name=name, endpoint_id=ep.guid,
            kind=ep.kind, raw_name=ep.raw_name,
        ))
        add_paired(name)

    # Inactive HFP-only endpoints may add a paired name not present via A2DP.
    for ep in endpoints:
        if ep.kind != "a2dp" and not ep.active:
            add_paired(ep.display_name)

    default_output = get_default_output(endpoints)
    return DeviceSnapshot(
        active_a2dp=tuple(active_a2dp),
        active_other_bt=tuple(active_other),
        paired_names=tuple(paired_names),
        default_output=default_output,
        scanned_at=time.time(),
    )
