"""Presentation model shared by the UI and the tests.

MonitorModel keeps the device snapshot, the latest confirmed codec reading
per Bluetooth address, and a short activity log.  ``build_view`` converts
that state into a flat ViewState that the window renders without any further
business logic.  All user-visible strings are localized here (or stored as
deferred tokens in history/notices) so switching the language updates the
whole interface consistently.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime

from .codec_events import CodecObservation, source_label
from .codecs import format_raw_ids, resolve_codec
from .devices import DeviceSnapshot, format_address, kind_label
from .i18n import deferred, localize, tr

_STATUS_KEYS = {
    "starting": "status.starting",
    "listening": "status.listening",
    "need_admin": "status.need_admin",
    "stopped": "status.stopped",
    "unavailable": "status.unavailable",
}


@dataclass(frozen=True)
class HistoryEntry:
    timestamp: float
    kind: str       # connect | disconnect | codec | switch | info | warning | tone
    title_token: str
    subtitle_token: str = ""

    @property
    def title(self) -> str:
        return localize(self.title_token)

    @property
    def subtitle(self) -> str:
        return localize(self.subtitle_token)


@dataclass(frozen=True)
class EtwStats:
    seen: int = 0
    relevant: int = 0
    unparsed: int = 0


@dataclass(frozen=True)
class ViewState:
    mode: str
    # active | waiting_stream | waiting_admin | starting | monitor_error
    # | non_a2dp | no_device
    is_demo: bool
    device_name: str
    device_subline: str
    connection_text: str
    connected: bool
    caption: str
    codec_text: str
    codec_full: str
    codec_note: str
    codec_live: bool
    transport_text: str
    codec_params_text: str
    raw_standard: str
    raw_vendor: str
    raw_vendor_codec: str
    capture_source: str
    capture_time: str
    etw_status: str
    event_counter: str
    default_output_text: str
    tone_enabled: bool
    tone_hint: str
    banner_kind: str | None     # admin | error | demo | None
    banner_text: str
    banner_action: str | None   # elevate | restart | None
    pill_tone: str              # ok | warn | error | idle
    pill_text: str
    paired_names: tuple[str, ...]


def clock_text(timestamp: float) -> str:
    try:
        return datetime.fromtimestamp(timestamp).strftime("%H:%M:%S")
    except (OverflowError, OSError, ValueError):
        return "—"


def _codec_subtitle(observation: CodecObservation, device_name: str) -> str:
    if observation.standard == 0xFF:
        return deferred(
            "history.codec_vendor_sub", device_name,
            f"0x{observation.vendor:08X}", f"0x{observation.vendor_codec:04X}",
        )
    return deferred("history.codec_standard_sub", device_name, f"0x{observation.standard:02X}")


class MonitorModel:
    def __init__(self) -> None:
        self.snapshot: DeviceSnapshot = DeviceSnapshot()
        self.observations: dict[str, CodecObservation] = {}
        self.last_identities: dict[str, tuple[int, int, int]] = {}
        self.history: list[HistoryEntry] = []
        self.monitor_status: str = "need_admin"
        self.monitor_message: str = ""
        self.is_admin: bool = False
        self.stats: EtwStats = EtwStats()
        self.pending_notice: tuple[str, str, float] | None = None
        self.demo_mode: bool = False
        # Addresses whose A2DP device node is serviced by AltA2DP instead of
        # Microsoft's BthA2dp.sys.  Their codec state comes from the driver's
        # registry state, not from ETW.
        self.alt_driver_addresses: set[str] = set()
        self._initialized: bool = False

    def add_history(self, kind: str, title: str, subtitle: str = "", timestamp: float | None = None) -> None:
        self.history.append(HistoryEntry(
            timestamp=time.time() if timestamp is None else float(timestamp),
            kind=kind, title_token=title, subtitle_token=subtitle,
        ))
        if len(self.history) > 60:
            del self.history[: len(self.history) - 60]

    def set_admin(self, is_admin: bool) -> None:
        self.is_admin = bool(is_admin)

    def set_monitor_status(self, status: str, message: str = "") -> None:
        previous = self.monitor_status
        previous_message = self.monitor_message
        self.monitor_status = status
        self.monitor_message = message
        if status == previous and message == previous_message:
            return
        if status == "listening" and previous != "listening":
            self.add_history(
                "info",
                deferred("history.monitor_started"),
                deferred("history.monitor_started_sub"),
            )
        elif status == "error" and (previous != "error" or message != previous_message):
            self.add_history(
                "warning",
                deferred("history.monitor_unavailable"),
                localize(message) if message else deferred("history.monitor_error_default"),
            )
        elif status == "unavailable" and previous != "unavailable":
            self.add_history(
                "warning",
                deferred("history.monitor_component_unavailable"),
                localize(message) if message else deferred("history.monitor_component_default"),
            )
        elif status == "stopped" and previous in ("listening", "starting"):
            self.add_history(
                "info",
                deferred("history.monitor_stopped"),
                deferred("history.monitor_stopped_sub"),
            )

    def set_stats(self, seen: int, relevant: int, unparsed: int) -> None:
        self.stats = EtwStats(int(seen), int(relevant), int(unparsed))

    def set_pending_notice(self, address: str, text: str) -> None:
        self.pending_notice = (address, text, time.monotonic() + 6.0)

    def set_alt_driver_addresses(self, addresses) -> None:
        self.alt_driver_addresses = {
            str(address).upper() for address in addresses if address
        }

    def clear_alt_observation(self, address: str) -> None:
        """Drop a stale AltA2DP reading (stream closed or driver changed)."""

        observation = self.observations.get(address)
        if observation is not None and observation.is_alt_driver:
            self.observations.pop(address, None)
            self.last_identities.pop(address, None)

    def active_device_map(self) -> dict[str, object]:
        return {d.address: d for d in self.snapshot.active_a2dp if d.address}

    def set_snapshot(self, snapshot: DeviceSnapshot, now: float | None = None) -> bool:
        now = time.time() if now is None else float(now)
        old_map = {d.address: d for d in self.snapshot.active_a2dp if d.address}
        new_map = {d.address: d for d in snapshot.active_a2dp if d.address}
        changed = snapshot != self.snapshot

        if self._initialized:
            for address in old_map.keys() - new_map.keys():
                device = old_map[address]
                self.observations.pop(address, None)
                self.last_identities.pop(address, None)
                self.add_history(
                    "disconnect",
                    deferred("history.disconnected", device.name),
                    deferred("history.disconnected_sub"),
                    now,
                )
            for address in new_map.keys() - old_map.keys():
                device = new_map[address]
                observation = self.observations.get(address)
                if observation is not None and now - observation.timestamp > 10.0:
                    self.observations.pop(address, None)
                    self.last_identities.pop(address, None)
                    observation = None
                subtitle = deferred("history.connected_sub")
                if observation is not None:
                    self._record_codec_change(address, device.name, observation, now)
                    subtitle = deferred("history.connected_linked")
                self.add_history(
                    "connect", deferred("history.connected", device.name), subtitle, now,
                )
        else:
            self._initialized = True

        # Drop early/stale observations that never matched an active device.
        for address, observation in list(self.observations.items()):
            if address not in new_map and now - observation.timestamp > 10.0:
                self.observations.pop(address, None)
                self.last_identities.pop(address, None)

        self.alt_driver_addresses = {
            address for address in self.alt_driver_addresses if address in new_map
        }
        self.snapshot = snapshot
        return changed

    def _record_codec_change(
        self, address: str, device_name: str, observation: CodecObservation, now: float,
    ) -> None:
        previous = self.last_identities.get(address)
        identity = observation.identity
        if previous == identity:
            return
        info = resolve_codec(*identity)
        subtitle = _codec_subtitle(observation, device_name)
        if previous is None:
            self.add_history(
                "codec",
                deferred("history.codec_detected", info.short),
                subtitle,
                now,
            )
        else:
            previous_info = resolve_codec(*previous)
            self.add_history(
                "switch",
                deferred("history.codec_switched", previous_info.short, info.short),
                subtitle,
                now,
            )
        self.last_identities[address] = identity

    def apply_observation(self, observation: CodecObservation) -> None:
        if not observation.address:
            return
        self.observations[observation.address] = observation
        device = self.active_device_map().get(observation.address)
        if device is not None:
            self._record_codec_change(
                observation.address, device.name, observation, time.time(),
            )

    def build_view(self, now: float | None = None) -> ViewState:
        now = time.time() if now is None else float(now)
        snapshot = self.snapshot
        active = list(snapshot.active_a2dp)
        active_map = {d.address: d for d in active if d.address}
        valid_obs = {
            address: obs for address, obs in self.observations.items()
            if address in active_map
        }
        primary = None
        if valid_obs:
            primary = max(
                (active_map[address] for address in valid_obs),
                key=lambda device: valid_obs[device.address].timestamp,
            )
        elif active:
            primary = active[0]
        observation = valid_obs.get(primary.address) if primary and primary.address else None
        other_bt = snapshot.active_other_bt
        alt_primary = bool(
            active
            and primary is not None
            and primary.address
            and primary.address.upper() in self.alt_driver_addresses
        )

        if active:
            if alt_primary:
                # AltA2DP owns the A2DP link: its registry state is the only
                # source (BthA2DP emits no events under this driver).
                if observation is not None and observation.is_alt_driver:
                    mode = "active"
                else:
                    mode = "waiting_stream"
            elif not self.is_admin or self.monitor_status == "need_admin":
                mode = "waiting_admin"
            elif self.monitor_status in ("error", "unavailable", "stopped"):
                mode = "monitor_error"
            elif self.monitor_status == "starting":
                mode = "starting"
            elif observation is not None:
                mode = "active"
            else:
                mode = "waiting_stream"
        elif other_bt:
            mode = "non_a2dp"
        else:
            mode = "no_device"

        if self.demo_mode:
            pill_tone, pill_text = "ok", tr("pill.demo")
        elif alt_primary:
            pill_tone, pill_text = "ok", tr("pill.alt")
        elif self.monitor_status == "listening":
            pill_tone, pill_text = "ok", tr("pill.live")
        elif self.monitor_status == "starting":
            pill_tone, pill_text = "warn", tr("pill.starting")
        elif self.monitor_status in ("error", "unavailable"):
            pill_tone, pill_text = "error", tr("pill.error")
        elif self.monitor_status == "stopped":
            pill_tone, pill_text = "warn", tr("pill.stopped")
        else:
            pill_tone, pill_text = "idle", tr("pill.idle")

        banner_kind = banner_text = banner_action = None
        if self.demo_mode:
            banner_kind = "demo"
            banner_text = tr("banner.demo")
        elif alt_primary:
            # The AltA2DP driver's state is readable without elevation, so no
            # admin/ETW banner applies.
            pass
        elif not self.is_admin:
            banner_kind = "admin"
            banner_text = tr("banner.admin")
            banner_action = "elevate"
        elif self.monitor_status in ("error", "unavailable", "stopped") or (
            self.monitor_status == "need_admin"
        ):
            banner_kind = "error"
            banner_text = localize(self.monitor_message) or tr("banner.error_fallback")
            banner_action = "restart"

        default = snapshot.default_output
        if active and primary is not None:
            device_name = primary.name
            parts: list[str] = []
            if primary.address:
                parts.append(format_address(primary.address))
                parts.append(kind_label("a2dp"))
                if default is not None and default.is_a2dp and default.address == primary.address:
                    parts.append(tr("device.current_default"))
            else:
                parts.append(kind_label("a2dp"))
            extra = len(active) - 1
            if extra > 0:
                parts.append(tr("device.extra_connected", extra))
            device_subline = " · ".join(parts)
            connected = True
            connection_text = tr("device.connected")
        elif other_bt:
            other = other_bt[0]
            device_name = other.name
            parts = [kind_label(other.kind)]
            if other.address:
                parts.append(format_address(other.address))
            if len(other_bt) > 1:
                parts.append(tr("device.extra_connected", len(other_bt) - 1))
            device_subline = " · ".join(parts)
            connected = True
            connection_text = tr("device.connected")
        else:
            device_name = tr("device.none")
            if snapshot.paired_names:
                shown = tr("device.list_separator").join(snapshot.paired_names[:3])
                more = (
                    tr("device.paired_more", len(snapshot.paired_names))
                    if len(snapshot.paired_names) > 3 else ""
                )
                device_subline = tr("device.paired_prefix", shown, more)
            else:
                device_subline = tr("device.paired_empty")
            connected = False
            connection_text = tr("device.disconnected")

        caption = tr("codec.caption_live") if mode == "active" else tr("codec.caption_state")
        codec_live = False
        raw_standard = raw_vendor = raw_vendor_codec = "—"
        capture_source = capture_time = "—"
        transport_text = "—"
        codec_params_text = "—"

        if mode == "active" and observation is not None and primary is not None:
            info = resolve_codec(*observation.identity)
            codec_text = info.short
            codec_full = info.full
            capture_time = clock_text(observation.timestamp)
            source_text = source_label(observation.source)
            if observation.is_alt_driver:
                codec_note = tr("codec.note_read_alt", capture_time, source_text)
                codec_params_text = observation.detail or "—"
            else:
                codec_note = tr("codec.note_captured", capture_time, source_text)
            codec_live = True
            raw_standard, raw_vendor, raw_vendor_codec = format_raw_ids(*observation.identity)
            capture_source = source_text
            transport_text = tr("transport.a2dp_active")
        elif mode == "waiting_stream":
            if alt_primary:
                codec_text = tr("waiting.codec_text")
                codec_full = tr("waiting.alt_full")
                codec_note = tr("waiting.alt_note")
                transport_text = tr("transport.a2dp_wait_alt")
            else:
                codec_text = tr("waiting.codec_text")
                codec_full = tr("waiting.full")
                if (
                    self.pending_notice is not None
                    and primary is not None
                    and self.pending_notice[0] == primary.address
                    and self.pending_notice[2] > time.monotonic()
                ):
                    codec_full = localize(self.pending_notice[1])
                codec_note = tr("waiting.note")
                if self.monitor_status == "listening":
                    if self.stats.relevant > 0:
                        codec_note = tr("waiting.note_relevant", self.stats.relevant)
                    elif self.stats.unparsed > 0:
                        codec_note = tr("waiting.note_unparsed", self.stats.unparsed)
                transport_text = tr("transport.a2dp_wait_stream")
        elif mode == "waiting_admin":
            codec_text = tr("admin.codec_text")
            codec_full = tr("admin.codec_full")
            codec_note = tr("admin.codec_note")
            transport_text = tr("transport.a2dp_connected")
        elif mode == "starting":
            codec_text = tr("starting.codec_text")
            codec_full = tr("starting.codec_full")
            codec_note = tr("starting.codec_note")
            transport_text = tr("transport.a2dp_connected")
        elif mode == "monitor_error":
            codec_text = tr("error.codec_text")
            codec_full = localize(self.monitor_message) or tr("error.codec_full_fallback")
            codec_note = tr("error.codec_note")
            transport_text = tr("transport.a2dp_connected")
        elif mode == "non_a2dp":
            other = other_bt[0]
            codec_text = tr("non_a2dp.codec_text")
            codec_full = tr("non_a2dp.codec_full", kind_label(other.kind))
            codec_note = tr("non_a2dp.codec_note")
            transport_text = tr("transport.non_a2dp", kind_label(other.kind))
        else:  # no_device
            codec_text = tr("no_device.codec_text")
            codec_full = tr("no_device.codec_full")
            codec_note = tr("no_device.codec_note")

        if alt_primary:
            etw_status = tr("etw.not_used_alt")
            event_counter = "—"
        else:
            if self.monitor_status == "error":
                detail = localize(self.monitor_message) or tr("etw.start_failed")
                etw_status = tr("etw.unavailable", detail)
            elif self.monitor_status == "unavailable":
                detail = localize(self.monitor_message) or tr("etw.component_missing")
                etw_status = tr("etw.component_unavailable", detail)
            else:
                key = _STATUS_KEYS.get(self.monitor_status)
                etw_status = tr(key) if key else self.monitor_status

            if self.monitor_status == "listening" or (self.demo_mode and self.is_admin):
                event_counter = tr("events.count_relevant", self.stats.relevant)
                if self.stats.unparsed:
                    event_counter += tr("events.count_unparsed", self.stats.unparsed)
            else:
                event_counter = "—"

        if default is None:
            default_output_text = tr("default.unavailable")
        elif default.is_a2dp:
            default_output_text = tr("default.a2dp", default.name)
        else:
            default_output_text = tr("default.other", default.name)

        tone_enabled = False
        if not active:
            if other_bt:
                tone_hint = tr("tone.hint_not_a2dp")
            else:
                tone_hint = tr("tone.hint_no_device")
        elif alt_primary:
            tone_hint = tr("tone.hint_alt")
        elif not self.is_admin or self.monitor_status == "need_admin":
            tone_hint = tr("tone.hint_need_admin")
        elif self.monitor_status in ("starting", "error", "unavailable", "stopped"):
            tone_hint = tr("tone.hint_monitor_not_running")
        elif default is None or not default.is_a2dp:
            tone_hint = tr("tone.hint_default_not_bt")
        else:
            tone_enabled = True
            tone_hint = tr("tone.hint_ready", default.name)

        return ViewState(
            mode=mode,
            is_demo=self.demo_mode,
            device_name=device_name,
            device_subline=device_subline,
            connection_text=connection_text,
            connected=connected,
            caption=caption,
            codec_text=codec_text,
            codec_full=codec_full,
            codec_note=codec_note,
            codec_live=codec_live,
            transport_text=transport_text,
            codec_params_text=codec_params_text,
            raw_standard=raw_standard,
            raw_vendor=raw_vendor,
            raw_vendor_codec=raw_vendor_codec,
            capture_source=capture_source,
            capture_time=capture_time,
            etw_status=etw_status,
            event_counter=event_counter,
            default_output_text=default_output_text,
            tone_enabled=tone_enabled,
            tone_hint=tone_hint,
            banner_kind=banner_kind,
            banner_text=banner_text or "",
            banner_action=banner_action,
            pill_tone=pill_tone,
            pill_text=pill_text,
            paired_names=snapshot.paired_names,
        )
