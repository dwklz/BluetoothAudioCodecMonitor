"""Pure-Python parsing of Bluetooth A2DP ETW events.

Windows exposes the negotiated A2DP codec through the Bluetooth audio
telemetry providers.  This module deliberately has no Qt or ETW dependency
so the parsing and negotiation state machine can be unit tested with plain
objects.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from .i18n import deferred, tr

# Provider GUIDs of Microsoft's Bluetooth audio telemetry providers.
PROVIDER_GUIDS = (
    "8776ad1e-5022-4451-a566-f47e708b9075",
    "ddb6da39-08a7-4579-8d0c-68011146e205",
)

# Stable identifiers stored on CodecObservation.source.  They are localized
# only when displayed so switching the UI language also updates existing
# readings.
SOURCE_STREAM_SUMMARY = "stream_summary"
SOURCE_CONFIG_STREAM = "config_stream"
ALT_A2DP_SOURCE = "alt_driver"
_SOURCE_KEYS = {
    SOURCE_STREAM_SUMMARY: "source.stream_summary",
    SOURCE_CONFIG_STREAM: "source.config_stream",
    ALT_A2DP_SOURCE: "source.alt_driver",
}


def source_label(source: str) -> str:
    """Return the localized label for a stored observation source."""

    key = _SOURCE_KEYS.get(source)
    return tr(key) if key else source

# ETW property names that carry the active codec configuration.
_P_STANDARD = "a2dpstandardcodecid"
_P_VENDOR = "a2dpvendorid"
_P_VENDOR_CODEC = "a2dpvendorcodecid"
_P_SINK = "a2dpissink"
_P_ADDR = "btdeviceaddress"
_P_ADDR_REMOTE = "btdeviceaddressremote"
_P_RESULT = "resultcode"


@dataclass(frozen=True)
class ParsedCodecEvent:
    """Result of inspecting a single ETW event."""

    kind: str
    # stream_summary | stream_start | configuration | ignored | other
    # | invalid | metadata_missing
    address: str | None = None
    standard: int | None = None
    vendor: int | None = None
    vendor_codec: int | None = None
    result: int | None = None
    event_id: int = 0
    task: int = 0
    detail: str = ""


@dataclass(frozen=True)
class CodecObservation:
    """A confirmed, currently active codec for one Bluetooth address."""

    address: str
    standard: int
    vendor: int
    vendor_codec: int
    source: str
    timestamp: float
    event_id: int = 0
    task: int = 0
    # Optional negotiated parameters, only populated when the source states
    # them explicitly (currently the AltA2DP driver; ETW leaves this empty).
    detail: str = ""

    @property
    def identity(self) -> tuple[int, int, int]:
        return (self.standard, self.vendor, self.vendor_codec)

    @property
    def is_alt_driver(self) -> bool:
        return self.source == ALT_A2DP_SOURCE


@dataclass(frozen=True)
class InterpreterResult:
    observation: CodecObservation | None = None
    notice: str | None = None


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
        if 0 < len(raw) <= 8:
            return int.from_bytes(raw, "little")
        return None
    if isinstance(value, str):
        text = value.strip().rstrip("\x00")
        if not text:
            return None
        try:
            return int(text, 0)
        except ValueError:
            try:
                return int(text, 16)
            except ValueError:
                return None
    return None


def format_address(value: Any) -> str | None:
    """Normalise a Bluetooth device address to 12 upper-case hex digits."""

    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip().rstrip("\x00").replace(":", "").replace("-", "")
        if text.lower().startswith("0x"):
            text = text[2:]
        if text and all(c in "0123456789abcdefABCDEF" for c in text):
            if len(text) <= 12:
                return text.upper().zfill(12)
            # A 64-bit value with an always-zero upper half.
            if len(text) == 16 and text[:4] == "0000":
                return text[4:].upper()
        return None
    number = _int_value(value)
    if number is None or number < 0:
        return None
    return f"{number & 0xFFFFFFFFFFFF:012X}"


def _event_timestamp(event: Any) -> float:
    ns = getattr(event, "timestamp_ns", None)
    if isinstance(ns, int) and ns > 0:
        return ns / 1_000_000_000.0
    unix = getattr(event, "timestamp_unix", None)
    if isinstance(unix, (int, float)) and unix > 0:
        return float(unix)
    return time.time()


def _event_info(event: Any) -> tuple[int, int, float]:
    event_id = _int_value(getattr(event, "event_id", 0)) or 0
    task = _int_value(getattr(event, "task", 0)) or 0
    return event_id, task, _event_timestamp(event)


def parse_event(event: Any) -> ParsedCodecEvent:
    """Classify one ETW event purely from its decoded properties.

    Event names are intentionally not used: the provider's display names
    differ between Windows builds, while the payload field names are stable.
    """

    event_id, task, _ = _event_info(event)
    props = getattr(event, "properties", None)
    # A decoded event whose schema resolved fine but carries none of the A2DP
    # fields is just an unrelated event (kind "other"), not a decode failure.
    schema_available = getattr(event, "schema_available", None) is True
    if not isinstance(props, dict) or (not props and not schema_available):
        return ParsedCodecEvent(
            "metadata_missing", event_id=event_id, task=task,
            detail="event has no usable field metadata",
        )
    folded = {str(key).strip().lower(): value for key, value in props.items()}

    has_codec = all(k in folded for k in (_P_STANDARD, _P_VENDOR, _P_VENDOR_CODEC))
    has_addr_stream = _P_ADDR in folded
    has_addr_config = _P_ADDR_REMOTE in folded
    has_sink = _P_SINK in folded

    def invalid(detail: str) -> ParsedCodecEvent:
        return ParsedCodecEvent("invalid", event_id=event_id, task=task, detail=detail)

    if has_codec and has_addr_config:
        address = format_address(folded.get(_P_ADDR_REMOTE))
        if address is None:
            return invalid("invalid Bluetooth address in configuration event")
        if _P_RESULT not in folded:
            return invalid("configuration event lacks ResultCode")
        result = _int_value(folded.get(_P_RESULT))
        standard = _int_value(folded.get(_P_STANDARD))
        vendor = _int_value(folded.get(_P_VENDOR))
        vendor_codec = _int_value(folded.get(_P_VENDOR_CODEC))
        if None in (result, standard, vendor, vendor_codec):
            return invalid("configuration event fields could not be parsed")
        assert result is not None and standard is not None
        assert vendor is not None and vendor_codec is not None
        if standard > 0xFF or vendor > 0xFFFFFFFF or vendor_codec > 0xFFFF:
            return invalid("configuration event codec ID out of range")
        return ParsedCodecEvent(
            "configuration", address=address, standard=standard,
            vendor=vendor, vendor_codec=vendor_codec, result=result,
            event_id=event_id, task=task,
        )

    if has_codec and has_addr_stream and has_sink:
        address = format_address(folded.get(_P_ADDR))
        if address is None:
            return invalid("invalid Bluetooth address in stream event")
        sink = _int_value(folded.get(_P_SINK))
        standard = _int_value(folded.get(_P_STANDARD))
        vendor = _int_value(folded.get(_P_VENDOR))
        vendor_codec = _int_value(folded.get(_P_VENDOR_CODEC))
        if None in (sink, standard, vendor, vendor_codec):
            return invalid("stream event fields could not be parsed")
        assert sink is not None and standard is not None
        assert vendor is not None and vendor_codec is not None
        if sink not in (0, 1):
            return invalid("invalid A2dpIsSink value")
        if standard > 0xFF or vendor > 0xFFFFFFFF or vendor_codec > 0xFFFF:
            return invalid("stream event codec ID out of range")
        if sink == 1:
            # Audio flowing from a remote source into this PC is not the
            # host-to-headset playback path we report on.
            return ParsedCodecEvent("ignored", address=address, event_id=event_id, task=task,
                                    detail="sink-direction event")
        return ParsedCodecEvent(
            "stream_summary", address=address, standard=standard,
            vendor=vendor, vendor_codec=vendor_codec, result=None,
            event_id=event_id, task=task,
        )

    if has_addr_stream and has_sink and not has_codec:
        address = format_address(folded.get(_P_ADDR))
        sink = _int_value(folded.get(_P_SINK))
        if address is None or sink not in (0, 1):
            return invalid("stream-start event fields could not be parsed")
        if sink == 1:
            return ParsedCodecEvent("ignored", address=address, event_id=event_id, task=task,
                                    detail="sink-direction event")
        return ParsedCodecEvent(
            "stream_start", address=address, event_id=event_id, task=task,
        )

    # Capability lists and unrelated events from these providers never prove
    # which codec is active, so they are ignored rather than guessed.
    return ParsedCodecEvent("other", event_id=event_id, task=task)


class CodecEventInterpreter:
    """Turns A2DP events into confirmed codec observations.

    Evidence rules (matching how Windows announces A2DP codec negotiation):

    * A stream summary (``A2dpStreaming``) carries the configured codec and is
      accepted immediately for the playback direction.
    * A successful configuration event (``AvdtpSetConfigInfo``) is only a
      pending negotiation.  It becomes a confirmed observation once the
      matching stream-start event follows within ``pending_ttl`` seconds.
    * A failed configuration clears any pending negotiation.
    * A stream-start event without a fresh configuration cannot establish a
      codec and is ignored.
    """

    def __init__(self, pending_ttl: float = 12.0) -> None:
        self.pending_ttl = float(pending_ttl)
        self._pending: dict[str, tuple[int, int, int, float, float]] = {}

    def reset(self) -> None:
        self._pending.clear()

    def prune(self, now_monotonic: float | None = None, addresses: set[str] | None = None) -> None:
        now = time.monotonic() if now_monotonic is None else now_monotonic
        expired = [
            address for address, entry in self._pending.items()
            if now - entry[4] > self.pending_ttl
        ]
        for address in expired:
            self._pending.pop(address, None)
        if addresses is not None:
            for address in list(self._pending):
                if address not in addresses:
                    self._pending.pop(address, None)

    def feed(
        self,
        parsed: ParsedCodecEvent,
        now_wall: float | None = None,
        now_monotonic: float | None = None,
    ) -> InterpreterResult:
        if parsed.kind not in ("configuration", "stream_start", "stream_summary"):
            return InterpreterResult()
        address = parsed.address
        if not address:
            return InterpreterResult()
        wall = time.time() if now_wall is None else float(now_wall)
        mono = time.monotonic() if now_monotonic is None else float(now_monotonic)
        self.prune(mono)

        if parsed.kind == "configuration":
            assert parsed.standard is not None and parsed.vendor is not None
            assert parsed.vendor_codec is not None
            if parsed.result == 0:
                self._pending[address] = (
                    parsed.standard, parsed.vendor, parsed.vendor_codec, wall, mono,
                )
                return InterpreterResult(notice=deferred("notice.config_pending"))
            self._pending.pop(address, None)
            return InterpreterResult(notice=deferred("notice.config_failed"))

        if parsed.kind == "stream_start":
            pending = self._pending.get(address)
            if pending is None or mono - pending[4] > self.pending_ttl:
                self._pending.pop(address, None)
                return InterpreterResult()
            return InterpreterResult(observation=CodecObservation(
                address=address,
                standard=pending[0],
                vendor=pending[1],
                vendor_codec=pending[2],
                source=SOURCE_CONFIG_STREAM,
                timestamp=wall,
                event_id=parsed.event_id,
                task=parsed.task,
            ))

        # stream_summary
        assert parsed.standard is not None and parsed.vendor is not None
        assert parsed.vendor_codec is not None
        self._pending[address] = (
            parsed.standard, parsed.vendor, parsed.vendor_codec, wall, mono,
        )
        return InterpreterResult(observation=CodecObservation(
            address=address,
            standard=parsed.standard,
            vendor=parsed.vendor,
            vendor_codec=parsed.vendor_codec,
            source=SOURCE_STREAM_SUMMARY,
            timestamp=wall,
            event_id=parsed.event_id,
            task=parsed.task,
        ))

    def feed_event(self, event: Any) -> tuple[ParsedCodecEvent, InterpreterResult]:
        parsed = parse_event(event)
        if parsed.kind in ("configuration", "stream_start", "stream_summary"):
            _, _, wall = _event_info(event)
            return parsed, self.feed(parsed, now_wall=wall or time.time())
        return parsed, InterpreterResult()
