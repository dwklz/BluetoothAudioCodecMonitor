"""Clearly-labelled demo states used only for UI previews and screenshots.

Nothing in this module is used by the normal monitoring path.  Demo mode is
activated only with the developer command line switch ``--demo`` and the UI
always shows a prominent demo banner in that case.
"""

from __future__ import annotations

import time

from .codec_events import SOURCE_CONFIG_STREAM, SOURCE_STREAM_SUMMARY, CodecObservation
from .devices import BtAudioDevice, DefaultOutput, DeviceSnapshot
from .i18n import deferred
from .model import MonitorModel

_SONY_ADDR = "A0B1C2D3E4F5"
_SONY_ID = "a1b2c3d4-0001-4a5b-8c6d-000000000001"


def _sony_default() -> DefaultOutput:
    return DefaultOutput(
        endpoint_id=f"{{0.0.0.00000000}}.{{{_SONY_ID}}}",
        guid=_SONY_ID,
        name="Sony WH-1000XM5",
        kind="a2dp",
        address=_SONY_ADDR,
        is_a2dp=True,
    )


def _sony_device() -> BtAudioDevice:
    return BtAudioDevice(
        address=_SONY_ADDR,
        name="Sony WH-1000XM5",
        endpoint_id=f"{{{_SONY_ID}}}",
        kind="a2dp",
        raw_name="Sony WH-1000XM5",
    )


def _base_model(now: float) -> MonitorModel:
    model = MonitorModel()
    model.demo_mode = True
    model.set_admin(True)
    model.monitor_status = "listening"
    model.monitor_message = ""
    return model


def _base_history(model: MonitorModel, now: float) -> None:
    model.add_history(
        "info",
        deferred("history.monitor_started"),
        deferred("history.monitor_started_sub"),
        now - 92,
    )
    model.add_history(
        "connect",
        deferred("history.connected", "Sony WH-1000XM5"),
        deferred("history.connected_sub"),
        now - 74,
    )


def _set_sony_snapshot(model: MonitorModel, now: float) -> None:
    model.set_snapshot(DeviceSnapshot(
        active_a2dp=(_sony_device(),),
        active_other_bt=(),
        paired_names=("Sony WH-1000XM5", "omthing AirFree Buds", "ROSE Ceramics X"),
        default_output=_sony_default(),
        scanned_at=now,
    ))
    model.history.clear()


def build_demo_model(scenario: str = "ldac") -> MonitorModel:
    now = time.time()
    scenario = (scenario or "ldac").lower()
    model = _base_model(now)

    if scenario in ("ldac", "sbc", "waiting", "starting"):
        _set_sony_snapshot(model, now)
        _base_history(model, now)
        if scenario == "ldac":
            obs = CodecObservation(
                address=_SONY_ADDR, standard=0xFF, vendor=0x012D, vendor_codec=0x00AA,
                source=SOURCE_STREAM_SUMMARY, timestamp=now - 8,
            )
            model.observations[_SONY_ADDR] = obs
            model.last_identities[_SONY_ADDR] = obs.identity
            model.add_history(
                "tone",
                deferred("tone.history_played"),
                deferred("tone.history_played_sub"),
                now - 14,
            )
            model.add_history(
                "codec",
                deferred("history.codec_detected", "LDAC"),
                deferred("history.codec_vendor_sub", "Sony WH-1000XM5",
                         "0x0000012D", "0x00AA"),
                now - 8,
            )
            model.set_stats(seen=42, relevant=18, unparsed=0)
        elif scenario == "sbc":
            obs = CodecObservation(
                address=_SONY_ADDR, standard=0x00, vendor=0, vendor_codec=0,
                source=SOURCE_STREAM_SUMMARY, timestamp=now - 4,
            )
            model.observations[_SONY_ADDR] = obs
            model.last_identities[_SONY_ADDR] = (0xFF, 0x012D, 0x00AA)
            model.add_history(
                "codec",
                deferred("history.codec_detected", "LDAC"),
                deferred("history.codec_vendor_sub", "Sony WH-1000XM5",
                         "0x0000012D", "0x00AA"),
                now - 38,
            )
            model.add_history(
                "switch",
                deferred("history.codec_switched", "LDAC", "SBC"),
                deferred("history.codec_standard_sub", "Sony WH-1000XM5", "0x00"),
                now - 4,
            )
            model.set_stats(seen=57, relevant=26, unparsed=0)
        elif scenario == "waiting":
            model.set_stats(seen=9, relevant=0, unparsed=0)
        else:  # starting
            model.monitor_status = "starting"
            model.set_stats(0, 0, 0)
        return model

    if scenario == "aac":
        model.set_snapshot(DeviceSnapshot(
            active_a2dp=(BtAudioDevice(
                address="402E4ABB8F68", name="omthing AirFree Buds",
                endpoint_id="{45098d65-5038-4370-8bf7-b630a6b418b0}", kind="a2dp",
                raw_name="omthing AirFree Buds",
            ),),
            paired_names=("omthing AirFree Buds", "Sony WH-1000XM5"),
            default_output=DefaultOutput(
                endpoint_id="{0.0.0.00000000}.{45098d65-5038-4370-8bf7-b630a6b418b0}",
                guid="45098d65-5038-4370-8bf7-b630a6b418b0",
                name="omthing AirFree Buds", kind="a2dp",
                address="402E4ABB8F68", is_a2dp=True,
            ),
            scanned_at=now,
        ))
        model.add_history(
            "info",
            deferred("history.monitor_started"),
            deferred("history.monitor_started_sub"),
            now - 130,
        )
        model.add_history(
            "connect",
            deferred("history.connected", "omthing AirFree Buds"),
            deferred("history.connected_sub"),
            now - 110,
        )
        obs = CodecObservation(
            address="402E4ABB8F68", standard=0x02, vendor=0, vendor_codec=0,
            source=SOURCE_CONFIG_STREAM, timestamp=now - 21,
        )
        model.observations[obs.address] = obs
        model.last_identities[obs.address] = obs.identity
        model.add_history(
            "codec",
            deferred("history.codec_detected", "AAC"),
            deferred("history.codec_standard_sub", "omthing AirFree Buds", "0x02"),
            now - 21,
        )
        model.set_stats(seen=23, relevant=11, unparsed=0)
        return model

    if scenario == "non_a2dp":
        model.set_snapshot(DeviceSnapshot(
            active_other_bt=(BtAudioDevice(
                address=None, name="omthing AirFree Buds",
                endpoint_id="{757d5d80-ae07-4b2e-a874-3ecb19368c1e}",
                kind="hfp", raw_name="omthing AirFree Buds Hands-Free",
            ),),
            paired_names=("omthing AirFree Buds", "Sony WH-1000XM5", "ROSE Ceramics X"),
            default_output=DefaultOutput(
                endpoint_id="{0.0.0.00000000}.{9305eff3-a16f-4772-9e33-c458eade5f52}",
                guid="9305eff3-a16f-4772-9e33-c458eade5f52",
                name="Sculptor (NVIDIA High Definition Audio)", kind="other",
            ),
            scanned_at=now,
        ))
        model.add_history(
            "info",
            deferred("history.monitor_started"),
            deferred("history.monitor_started_sub"),
            now - 48,
        )
        model.add_history(
            "warning",
            deferred("history.non_a2dp_detected"),
            deferred("history.non_a2dp_detected_sub"),
            now - 30,
        )
        model.set_stats(seen=5, relevant=3, unparsed=0)
        return model

    if scenario == "error":
        model.set_snapshot(DeviceSnapshot(
            active_a2dp=(_sony_device(),),
            paired_names=("Sony WH-1000XM5",),
            default_output=_sony_default(),
            scanned_at=now,
        ))
        model.monitor_status = "error"
        model.monitor_message = deferred("demo.monitor_error")
        model.set_stats(0, 0, 0)
        return model

    model.set_snapshot(DeviceSnapshot(
        paired_names=("omthing AirFree Buds", "Sony WH-1000XM5", "ROSE Ceramics X"),
        default_output=DefaultOutput(
            endpoint_id="{0.0.0.00000000}.{9305eff3-a16f-4772-9e33-c458eade5f52}",
            guid="9305eff3-a16f-4772-9e33-c458eade5f52",
            name="Sculptor (NVIDIA High Definition Audio)", kind="other",
        ),
        scanned_at=now,
    ))
    model.add_history(
        "info",
        deferred("history.monitor_started"),
        deferred("history.demo_waiting_sub"),
        now - 35,
    )
    model.set_stats(0, 0, 0)
    return model
