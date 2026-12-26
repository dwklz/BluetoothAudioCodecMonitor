"""Unit tests for the non-UI core (run with ``python -m unittest``)."""

from __future__ import annotations

import dataclasses
import os
import re
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.alta2dp import (  # noqa: E402
    ALT_CODEC_IDENTITIES,
    build_alt_detail,
    build_alt_observation,
    device_key,
    format_bitrate,
)
from core.codec_events import (  # noqa: E402
    ALT_A2DP_SOURCE,
    SOURCE_CONFIG_STREAM,
    SOURCE_STREAM_SUMMARY,
    CodecEventInterpreter,
    CodecObservation,
    format_address,
    parse_event,
    source_label,
)
from core.codecs import format_raw_ids, resolve_codec  # noqa: E402
from core.devices import (  # noqa: E402
    BtAudioDevice,
    DefaultOutput,
    DeviceSnapshot,
    classify_endpoint,
    clean_device_name,
    extract_bluetooth_address,
    scan_snapshot,
)
from core.etw_monitor import classify_start_error  # noqa: E402
from core.devices import kind_label  # noqa: E402
from core.i18n import (  # noqa: E402
    deferred,
    init_language,
    load_saved_language,
    localize,
    save_language,
    set_language,
    tr,
    translation_keys,
)
from core.model import MonitorModel  # noqa: E402


def setUpModule():
    set_language("zh")


def tearDownModule():
    set_language("zh")


def make_event(props, event_id=31, task=12, timestamp_ns=None):
    return SimpleNamespace(
        properties=props,
        event_id=event_id,
        task=task,
        timestamp_ns=timestamp_ns if timestamp_ns is not None else int(time.time() * 1e9),
        timestamp_unix=int(time.time()),
    )


def gen_stack_event(standard, vendor, vendor_codec, addr=0xA0B1C2D3E4F5, sink=0):
    return make_event({
        "A2dpStandardCodecId": standard,
        "A2dpVendorId": vendor,
        "A2dpVendorCodecId": vendor_codec,
        "A2dpIsSink": sink,
        "BTDeviceAddress": addr,
    })


class CodecCatalogTests(unittest.TestCase):
    def test_standard_and_vendor_names(self):
        self.assertEqual(resolve_codec(0, 0, 0).short, "SBC")
        self.assertEqual(resolve_codec(2, 0, 0).short, "AAC")
        self.assertEqual(resolve_codec(0xFF, 0x004F, 0x0001).short, "aptX")
        self.assertEqual(resolve_codec(0xFF, 0x00D7, 0x0024).short, "aptX HD")
        self.assertEqual(resolve_codec(0xFF, 0x012D, 0x00AA).short, "LDAC")
        self.assertEqual(resolve_codec(0xFF, 0x053A, 0x484C).short, "LHDC")
        self.assertEqual(resolve_codec(0xFF, 0x000A, 0x0002).short, "aptX LL")

    def test_unknown_is_not_guessed(self):
        info = resolve_codec(0xFF, 0x1234, 0x5678)
        self.assertFalse(info.known)
        self.assertEqual(info.short, "未知编解码器")
        self.assertIn("0x00001234", info.full)
        self.assertIn("0x5678", info.full)
        info2 = resolve_codec(0x7A, 0, 0)
        self.assertFalse(info2.known)
        self.assertIn("0x7A", info2.full)

    def test_raw_ids(self):
        self.assertEqual(format_raw_ids(0, 0, 0), ("0x00", "—", "—"))
        self.assertEqual(
            format_raw_ids(0xFF, 0x012D, 0xAA),
            ("0xFF（厂商自定义）", "0x0000012D", "0x00AA"),
        )


class EventParsingTests(unittest.TestCase):
    def test_address_formats(self):
        self.assertEqual(format_address(0xA0B1C2D3E4F5), "A0B1C2D3E4F5")
        self.assertEqual(format_address("a0:b1:c2:d3:e4:f5"), "A0B1C2D3E4F5")
        self.assertEqual(format_address("0x0000A0B1C2D3E4F5"), "A0B1C2D3E4F5")
        self.assertEqual(format_address(b"\xf5\xe4\xd3\xc2\xb1\xa0"), "A0B1C2D3E4F5")
        self.assertIsNone(format_address("not-an-address"))

    def test_stream_summary(self):
        parsed = parse_event(gen_stack_event(0xFF, 0x012D, 0x00AA))
        self.assertEqual(parsed.kind, "stream_summary")
        self.assertEqual(parsed.address, "A0B1C2D3E4F5")
        self.assertEqual((parsed.standard, parsed.vendor, parsed.vendor_codec), (0xFF, 0x012D, 0xAA))

    def test_stream_summary_hex_strings(self):
        event = make_event({
            "a2dpstandardcodecid": "0xFF",
            "a2dpvendorid": "0x012D",
            "a2dpvendorcodecid": "0xAA",
            "a2dpissink": "0",
            "btdeviceaddress": "A0:B1:C2:D3:E4:F5",
        })
        parsed = parse_event(event)
        self.assertEqual(parsed.kind, "stream_summary")
        self.assertEqual(parsed.vendor, 0x012D)

    def test_sink_direction_ignored(self):
        parsed = parse_event(gen_stack_event(0x00, 0, 0, sink=1))
        self.assertEqual(parsed.kind, "ignored")

    def test_configuration_event(self):
        event = make_event({
            "A2dpStandardCodecId": 2,
            "A2dpVendorId": 0,
            "A2dpVendorCodecId": 0,
            "BTDeviceAddressRemote": 0x402E4ABB8F68,
            "ResultCode": 0,
        }, event_id=28, task=9)
        parsed = parse_event(event)
        self.assertEqual(parsed.kind, "configuration")
        self.assertEqual(parsed.address, "402E4ABB8F68")
        self.assertEqual(parsed.result, 0)
        self.assertEqual(parsed.standard, 2)

    def test_stream_start_without_codec_fields(self):
        event = make_event({"BTDeviceAddress": 0xA0B1C2D3E4F5, "A2dpIsSink": 0}, event_id=30, task=11)
        parsed = parse_event(event)
        self.assertEqual(parsed.kind, "stream_start")

    def test_other_and_metadata_missing(self):
        self.assertEqual(parse_event(make_event({"A2dpSupportedCodecs": [1, 2, 3]})).kind, "other")
        self.assertEqual(parse_event(make_event({})).kind, "metadata_missing")
        self.assertEqual(parse_event(SimpleNamespace(properties=None)).kind, "metadata_missing")

    def test_malformed_codec_fields_are_invalid(self):
        event = make_event({
            "A2dpStandardCodecId": 0x1FF,
            "A2dpVendorId": 0,
            "A2dpVendorCodecId": 0,
            "A2dpIsSink": 0,
            "BTDeviceAddress": 1,
        })
        self.assertEqual(parse_event(event).kind, "invalid")


class InterpreterTests(unittest.TestCase):
    def setUp(self):
        self.interp = CodecEventInterpreter(pending_ttl=12.0)

    def test_summary_is_immediate(self):
        parsed = parse_event(gen_stack_event(0x00, 0, 0))
        result = self.interp.feed(parsed, now_wall=1000.0, now_monotonic=10.0)
        self.assertIsNotNone(result.observation)
        self.assertEqual(result.observation.identity, (0, 0, 0))
        self.assertEqual(result.observation.source, SOURCE_STREAM_SUMMARY)
        self.assertEqual(source_label(result.observation.source), "A2DP 流摘要")

    def test_configuration_requires_stream_start(self):
        config = parse_event(make_event({
            "A2dpStandardCodecId": 0xFF, "A2dpVendorId": 0x012D,
            "A2dpVendorCodecId": 0xAA, "BTDeviceAddressRemote": 0xA0B1C2D3E4F5, "ResultCode": 0,
        }))
        first = self.interp.feed(config, now_wall=1000.0, now_monotonic=10.0)
        self.assertIsNone(first.observation)
        self.assertIsNotNone(first.notice)
        start = parse_event(make_event({"BTDeviceAddress": 0xA0B1C2D3E4F5, "A2dpIsSink": 0}))
        result = self.interp.feed(start, now_wall=1000.4, now_monotonic=10.4)
        self.assertIsNotNone(result.observation)
        self.assertEqual(result.observation.identity, (0xFF, 0x012D, 0xAA))
        self.assertEqual(result.observation.source, SOURCE_CONFIG_STREAM)
        self.assertAlmostEqual(result.observation.timestamp, 1000.4)

    def test_pending_configuration_expires(self):
        config = parse_event(make_event({
            "A2dpStandardCodecId": 2, "A2dpVendorId": 0, "A2dpVendorCodecId": 0,
            "BTDeviceAddressRemote": 0xA0B1C2D3E4F5, "ResultCode": 0,
        }))
        self.interp.feed(config, now_wall=1000.0, now_monotonic=10.0)
        start = parse_event(make_event({"BTDeviceAddress": 0xA0B1C2D3E4F5, "A2dpIsSink": 0}))
        result = self.interp.feed(start, now_wall=1030.0, now_monotonic=40.0)
        self.assertIsNone(result.observation)

    def test_failed_configuration_clears_pending(self):
        ok = parse_event(make_event({
            "A2dpStandardCodecId": 2, "A2dpVendorId": 0, "A2dpVendorCodecId": 0,
            "BTDeviceAddressRemote": 0xA0B1C2D3E4F5, "ResultCode": 0,
        }))
        self.interp.feed(ok, now_wall=1000.0, now_monotonic=10.0)
        failed = parse_event(make_event({
            "A2dpStandardCodecId": 0xFF, "A2dpVendorId": 0x012D, "A2dpVendorCodecId": 0xAA,
            "BTDeviceAddressRemote": 0xA0B1C2D3E4F5, "ResultCode": 1,
        }))
        self.interp.feed(failed, now_wall=1001.0, now_monotonic=11.0)
        start = parse_event(make_event({"BTDeviceAddress": 0xA0B1C2D3E4F5, "A2dpIsSink": 0}))
        self.assertIsNone(self.interp.feed(start, now_wall=1001.1, now_monotonic=11.1).observation)

    def test_other_address_configuration_not_used(self):
        config = parse_event(make_event({
            "A2dpStandardCodecId": 2, "A2dpVendorId": 0, "A2dpVendorCodecId": 0,
            "BTDeviceAddressRemote": 0x111111111111, "ResultCode": 0,
        }))
        self.interp.feed(config, now_wall=1000.0, now_monotonic=10.0)
        start = parse_event(make_event({"BTDeviceAddress": 0xA0B1C2D3E4F5, "A2dpIsSink": 0}))
        self.assertIsNone(self.interp.feed(start, now_wall=1000.2, now_monotonic=10.2).observation)


class DeviceParsingTests(unittest.TestCase):
    def test_extract_address(self):
        path = (r"{1}.BTHENUM\{0000110B-0000-1000-8000-00805F9B34FB}_VID&000105D6_PID&000A"
                r"\7&28455384&2&402E4ABB8F68_C00000000")
        self.assertEqual(extract_bluetooth_address(path), "402E4ABB8F68")
        path2 = r"{1}.BTHENUM\{0000110B-0000-1000-8000-00805F9B34FB}_LOCALMFG&0002\7&28455384&2&010203041D59_C00000000"
        self.assertEqual(extract_bluetooth_address(path2), "010203041D59")
        self.assertIsNone(extract_bluetooth_address(r"{1}.HDAUDIO\FUNC_01&VEN_10EC"))

    def test_clean_name(self):
        self.assertEqual(clean_device_name("omthing AirFree Buds Hands-Free"), "omthing AirFree Buds")
        self.assertEqual(clean_device_name("耳机 (Sony WH-1000XM5)"), "Sony WH-1000XM5")
        self.assertEqual(clean_device_name("Headphones (Bose QC45)"), "Bose QC45")
        self.assertEqual(clean_device_name("Sony WH-1000XM5"), "Sony WH-1000XM5")

    def test_classify(self):
        path = (r"{1}.BTHENUM\{0000110B-0000-1000-8000-00805F9B34FB}_VID&000105D6_PID&000A"
                r"\7&28455384&2&402E4ABB8F68_C00000000")
        self.assertEqual(classify_endpoint("omthing AirFree Buds", path, "BthA2dpSrc"), "a2dp")
        self.assertEqual(
            classify_endpoint("omthing AirFree Buds Hands-Free", r"{1}.BTHHFENUM\BTHHFPAUDIO\8&1", "Common_BthHfAud_Install"),
            "hfp",
        )
        self.assertEqual(classify_endpoint("扬声器 (Realtek)", r"{1}.HDAUDIO\FUNC_01", "IntcAudio"), None)
        self.assertEqual(
            classify_endpoint("LE Headset", r"{1}.BTHLEENUM\DEV_AA", "BthLeAudio"), "le_audio"
        )

    def test_local_registry_scan_is_sane(self):
        snapshot = scan_snapshot()
        self.assertIsInstance(snapshot, DeviceSnapshot)
        # Local machine: no Bluetooth audio endpoint is active right now.
        for device in snapshot.active_a2dp:
            self.assertEqual(len(device.address or ""), 12)
            self.assertNotIn("Hands-Free", device.name)
        for name in snapshot.paired_names:
            self.assertNotIn("Hands-Free", name)
            self.assertTrue(name.strip())


class MonitorModelTests(unittest.TestCase):
    def setUp(self):
        self.now = 1_700_000_000.0
        self.model = MonitorModel()
        self.model.set_admin(True)
        self.model._initialized = True
        self.model.monitor_status = "listening"
        self.addr = "A0B1C2D3E4F5"

    def _device(self, name="Sony WH-1000XM5", addr=None):
        return BtAudioDevice(address=addr or self.addr, name=name, endpoint_id="{id}", kind="a2dp")

    def _default(self, addr=None):
        return DefaultOutput(endpoint_id="{id}", guid="guid", name="耳机 (Sony WH-1000XM5)", kind="a2dp",
                             address=addr or self.addr, is_a2dp=True)

    def _snapshot(self, devices=(), others=(), paired=()):
        return DeviceSnapshot(active_a2dp=tuple(devices), active_other_bt=tuple(others),
                              paired_names=tuple(paired), default_output=self._default() if devices else None,
                              scanned_at=self.now)

    def _obs(self, standard, vendor, vendor_codec, ts, source=SOURCE_STREAM_SUMMARY):
        return CodecObservation(self.addr, standard, vendor, vendor_codec, source, ts)

    def test_flow_waiting_admin_waiting_stream_active_switch_disconnect(self):
        device = self._device()
        self.model.set_snapshot(self._snapshot([device]), now=self.now)
        self.model.monitor_status = "need_admin"
        view = self.model.build_view(now=self.now)
        self.assertEqual(view.mode, "waiting_admin")
        self.assertEqual(view.connection_text, "已连接")
        self.assertEqual(view.transport_text, "A2DP · 设备已连接")

        self.model.monitor_status = "listening"
        view = self.model.build_view(now=self.now)
        self.assertEqual(view.mode, "waiting_stream")
        self.assertEqual(view.transport_text, "A2DP · 等待编解码器事件")
        self.assertTrue(view.tone_enabled)

        self.model.apply_observation(self._obs(0xFF, 0x012D, 0xAA, self.now + 1))
        view = self.model.build_view(now=self.now + 1)
        self.assertEqual(view.mode, "active")
        self.assertEqual(view.codec_text, "LDAC")
        self.assertEqual((view.raw_standard, view.raw_vendor, view.raw_vendor_codec),
                         ("0xFF（厂商自定义）", "0x0000012D", "0x00AA"))
        self.assertEqual(view.transport_text, "A2DP · 经典蓝牙 · 立体声输出")

        # Same codec again: no duplicate history entry.
        count = len(self.model.history)
        self.model.apply_observation(self._obs(0xFF, 0x012D, 0xAA, self.now + 2))
        self.assertEqual(len(self.model.history), count)

        # Codec switch updates the view and adds a switch entry.
        self.model.apply_observation(self._obs(0x00, 0, 0, self.now + 3))
        view = self.model.build_view(now=self.now + 3)
        self.assertEqual(view.codec_text, "SBC")
        self.assertEqual(view.raw_vendor, "—")
        self.assertIn("LDAC → SBC", self.model.history[-1].title)

        # Disconnect clears the reading and switches to the empty state.
        self.model.set_snapshot(self._snapshot([], paired=[device.name]), now=self.now + 5)
        view = self.model.build_view(now=self.now + 5)
        self.assertEqual(view.mode, "no_device")
        self.assertEqual(view.device_name, "未发现蓝牙音频设备")
        self.assertIn("Sony WH-1000XM5", view.device_subline)
        self.assertEqual(self.model.observations, {})
        self.assertEqual(self.model.history[-1].kind, "disconnect")

        # Reconnect: old codec must not reappear without a new event.
        self.model.set_snapshot(self._snapshot([device]), now=self.now + 8)
        view = self.model.build_view(now=self.now + 8)
        self.assertEqual(view.mode, "waiting_stream")
        self.assertNotEqual(view.codec_text, "SBC")

    def test_primary_follows_latest_streaming_device(self):
        sony = self._device("Sony WH-1000XM5", "A0B1C2D3E4F5")
        buds = self._device("omthing AirFree Buds", "402E4ABB8F68")
        self.model.set_snapshot(
            self._snapshot([sony, buds], paired=["Sony WH-1000XM5", "omthing AirFree Buds"]),
            now=self.now,
        )
        self.model.apply_observation(CodecObservation(
            "A0B1C2D3E4F5", 0xFF, 0x012D, 0x00AA, SOURCE_STREAM_SUMMARY, self.now + 1,
        ))
        view = self.model.build_view(now=self.now + 1)
        self.assertEqual(view.device_name, "Sony WH-1000XM5")
        self.assertEqual(view.codec_text, "LDAC")
        self.assertIn("另有 1 台已连接", view.device_subline)

        # A stream event for the other connected device moves the primary card.
        self.model.apply_observation(CodecObservation(
            "402E4ABB8F68", 0x02, 0, 0, SOURCE_STREAM_SUMMARY, self.now + 2,
        ))
        view = self.model.build_view(now=self.now + 2)
        self.assertEqual(view.device_name, "omthing AirFree Buds")
        self.assertEqual(view.codec_text, "AAC")

        # Disconnecting the first device keeps the second device's reading.
        self.model.set_snapshot(
            self._snapshot([buds], paired=["Sony WH-1000XM5", "omthing AirFree Buds"]),
            now=self.now + 3,
        )
        view = self.model.build_view(now=self.now + 3)
        self.assertEqual(view.mode, "active")
        self.assertEqual(view.device_name, "omthing AirFree Buds")
        self.assertEqual(view.codec_text, "AAC")
        self.assertIn("Sony WH-1000XM5 已断开", self.model.history[-1].title)

    def test_early_observation_before_device_scan_is_retained(self):
        self.model.set_snapshot(self._snapshot([], paired=[]), now=self.now)
        self.model.apply_observation(self._obs(0x02, 0, 0, self.now + 0.5, source=SOURCE_CONFIG_STREAM))
        view = self.model.build_view(now=self.now + 0.5)
        self.assertEqual(view.mode, "no_device")
        self.assertEqual(self.model.history, [])
        self.model.set_snapshot(self._snapshot([self._device()]), now=self.now + 1.0)
        view = self.model.build_view(now=self.now + 1.0)
        self.assertEqual(view.mode, "active")
        self.assertEqual(view.codec_text, "AAC")
        self.assertEqual(self.model.history[-2].kind, "codec")

    def test_stale_early_observation_is_dropped(self):
        self.model.set_snapshot(self._snapshot([], paired=[]), now=self.now)
        self.model.apply_observation(self._obs(0x02, 0, 0, self.now - 20))
        self.model.set_snapshot(self._snapshot([self._device()]), now=self.now + 1.0)
        view = self.model.build_view(now=self.now + 1.0)
        self.assertEqual(view.mode, "waiting_stream")

    def test_non_a2dp_device(self):
        other = BtAudioDevice(address=None, name="omthing AirFree Buds", endpoint_id="{id}", kind="hfp")
        self.model.set_snapshot(self._snapshot([], [other], paired=["omthing AirFree Buds"]), now=self.now)
        view = self.model.build_view(now=self.now)
        self.assertEqual(view.mode, "non_a2dp")
        self.assertEqual(view.connection_text, "已连接")
        self.assertEqual(view.codec_text, "不支持检测")
        self.assertIn("HFP", view.device_subline)
        self.assertFalse(view.tone_enabled)

    def test_tone_disabled_when_default_output_not_bluetooth(self):
        self.model.set_snapshot(self._snapshot([self._device()]), now=self.now)
        self.model.snapshot = DeviceSnapshot(
            active_a2dp=self.model.snapshot.active_a2dp,
            default_output=DefaultOutput(endpoint_id="{id}", guid="g", name="Sculptor", kind="other"),
            scanned_at=self.now,
        )
        view = self.model.build_view(now=self.now)
        self.assertFalse(view.tone_enabled)
        self.assertIn("默认输出", view.tone_hint)

    def test_waiting_stream_diagnostics_use_real_counters(self):
        self.model.set_snapshot(self._snapshot([self._device()]), now=self.now)
        self.model.monitor_status = "listening"
        self.model.set_stats(seen=5, relevant=0, unparsed=3)
        view = self.model.build_view(now=self.now)
        self.assertEqual(view.mode, "waiting_stream")
        self.assertIn("无法解析", view.codec_note)
        self.assertEqual(view.event_counter, "0 条 A2DP 事件，3 条无法解析")

        self.model.set_stats(seen=7, relevant=2, unparsed=0)
        view = self.model.build_view(now=self.now)
        self.assertIn("尚未确认", view.codec_note)
        self.assertEqual(view.event_counter, "2 条 A2DP 事件")

    def test_banner_and_pill(self):
        self.model.set_snapshot(self._snapshot([self._device()]), now=self.now)
        self.model.monitor_status = "listening"
        view = self.model.build_view(now=self.now)
        self.assertIsNone(view.banner_kind)
        self.assertEqual(view.pill_text, "持续监控中")
        self.model.set_admin(False)
        self.model.monitor_status = "need_admin"
        view = self.model.build_view(now=self.now)
        self.assertEqual(view.banner_kind, "admin")
        self.assertEqual(view.banner_action, "elevate")
        self.assertEqual(view.pill_tone, "idle")


    def test_alt_driver_codec_is_shown_without_admin_or_etw(self):
        self.model.set_snapshot(self._snapshot([self._device()]), now=self.now)
        self.model.set_alt_driver_addresses({self.addr})
        self.model.set_admin(False)
        self.model.monitor_status = "need_admin"

        view = self.model.build_view(now=self.now)
        self.assertEqual(view.mode, "waiting_stream")
        self.assertIsNone(view.banner_kind)
        self.assertEqual(view.pill_text, "AltA2DP 驱动监控中")
        self.assertEqual(view.transport_text, "A2DP · 等待 AltA2DP 驱动打开音频流")
        self.assertIn("AltA2DP", view.codec_full)
        self.assertFalse(view.tone_enabled)

        detail = "立体声 · 96 kHz · 24 位 · 330 kbps"
        observation = CodecObservation(
            self.addr, 0xFF, 0x012D, 0x00AA, ALT_A2DP_SOURCE, self.now + 1,
            detail=detail,
        )
        self.model.apply_observation(observation)
        view = self.model.build_view(now=self.now + 1)
        self.assertEqual(view.mode, "active")
        self.assertEqual(view.codec_text, "LDAC")
        self.assertEqual(view.codec_full, "Sony LDAC")
        self.assertEqual(view.capture_source, tr("source.alt_driver"))
        self.assertEqual(view.codec_params_text, detail)
        self.assertIn("最近读取", view.codec_note)
        self.assertEqual(view.etw_status, "未使用 ETW（AltA2DP 驱动）")
        self.assertEqual(view.event_counter, "—")
        self.assertEqual(view.transport_text, "A2DP · 经典蓝牙 · 立体声输出")
        self.assertIsNone(view.banner_kind)
        self.assertEqual(view.pill_tone, "ok")
        self.assertFalse(view.tone_enabled)

        # Closing the driver stream clears the reading back to waiting.
        self.model.clear_alt_observation(self.addr)
        view = self.model.build_view(now=self.now + 2)
        self.assertEqual(view.mode, "waiting_stream")
        self.assertEqual(view.transport_text, "A2DP · 等待 AltA2DP 驱动打开音频流")


class AltA2dpTests(unittest.TestCase):
    def _live_values(self, **overrides):
        values = {
            "Codec": 4,
            "SbcChannelMode": 0,
            "AacChannelMode": 0,
            "LdacChannelMode": 1,
            "LdacSamplingFrequency": 4,
            "LdacSampleFormat": 2,
            "LdacEqmid": 2,
            "AbrEnable": 1,
            "Opened": 1,
            "Bitrate": 330000,
            "Delay": 10,
            "Error": 0,
        }
        values.update(overrides)
        return values

    def test_codec_flag_mapping(self):
        self.assertEqual(ALT_CODEC_IDENTITIES[1], (0x00, 0, 0))          # SBC
        self.assertEqual(ALT_CODEC_IDENTITIES[2], (0x02, 0, 0))          # AAC
        self.assertEqual(ALT_CODEC_IDENTITIES[4], (0xFF, 0x012D, 0xAA))  # LDAC
        self.assertEqual(ALT_CODEC_IDENTITIES[8], (0xFF, 0x004F, 0x0001))
        self.assertEqual(ALT_CODEC_IDENTITIES[16], (0xFF, 0x00D7, 0x0024))
        self.assertEqual(ALT_CODEC_IDENTITIES[32], (0xFF, 0x000A, 0x0002))

    def test_device_key_matches_driver_layout(self):
        self.assertEqual(device_key("01:02:03:04:1D:59"), "0000010203041d59")
        self.assertEqual(device_key("402E4ABB8F68"), "0000402e4abb8f68")
        with self.assertRaises(ValueError):
            device_key("not-an-address")

    def test_live_ldac_values_produce_verified_observation(self):
        obs = build_alt_observation("010203041D59", self._live_values(), now=123.0)
        self.assertIsNotNone(obs)
        self.assertEqual(obs.address, "010203041D59")
        self.assertEqual(obs.identity, (0xFF, 0x012D, 0x00AA))
        self.assertEqual(obs.source, ALT_A2DP_SOURCE)
        self.assertEqual(obs.timestamp, 123.0)
        self.assertEqual(obs.detail, "立体声 · 96 kHz · 24 位 · 330 kbps")
        self.assertEqual(resolve_codec(*obs.identity).short, "LDAC")

    def test_opened_zero_is_not_an_active_observation(self):
        self.assertIsNone(build_alt_observation(
            "010203041D59", self._live_values(Opened=0, Bitrate=0),
        ))
        self.assertIsNone(build_alt_observation("010203041D59", None))
        self.assertIsNone(build_alt_observation("010203041D59", self._live_values(Codec=64)))

    def test_zero_bitrate_and_unverified_parameters_are_omitted(self):
        obs = build_alt_observation(
            "010203041D59",
            self._live_values(Bitrate=0, LdacSamplingFrequency=1, LdacChannelMode=9),
        )
        self.assertIsNotNone(obs)
        self.assertEqual(obs.detail, "24 位")

    def test_aac_and_sbc_map_to_standard_codecs(self):
        aac = build_alt_observation(
            "402E4ABB8F68",
            self._live_values(Codec=2, AacChannelMode=4, AacSamplingFrequency=8, Bitrate=256000),
        )
        self.assertIsNotNone(aac)
        self.assertEqual(aac.identity, (0x02, 0, 0))
        self.assertEqual(aac.detail, "256 kbps")
        self.assertEqual(resolve_codec(*aac.identity).short, "AAC")

        sbc = build_alt_observation("402E4ABB8F68", self._live_values(Codec=1, Bitrate=0))
        self.assertIsNotNone(sbc)
        self.assertEqual(sbc.identity, (0x00, 0, 0))
        self.assertEqual(sbc.detail, "")
        self.assertEqual(resolve_codec(*sbc.identity).short, "SBC")

    def test_bitrate_formatting(self):
        self.assertEqual(format_bitrate(330000), "330 kbps")
        self.assertEqual(format_bitrate(0), "")
        self.assertEqual(format_bitrate(None), "")
        self.assertEqual(format_bitrate(551250), "551.3 kbps")
        self.assertEqual(build_alt_detail(4, {"LdacSamplingFrequency": 16}), "48 kHz")


class I18nTests(unittest.TestCase):
    _CJK = re.compile(r"[\u4e00-\u9fff]")

    def tearDown(self) -> None:
        set_language("zh")

    def test_every_key_has_both_languages(self):
        seen_en = {}
        zh_values = {}
        for key in translation_keys():
            set_language("zh")
            zh_values[key] = tr(key)
            set_language("en")
            seen_en[key] = tr(key)
        for key in translation_keys():
            self.assertTrue(zh_values[key].strip(), key)
            self.assertTrue(seen_en[key].strip(), key)
            if key != "lang.button":
                self.assertIsNone(self._CJK.search(seen_en[key]), key)

    def test_core_texts_follow_language(self):
        set_language("en")
        info = resolve_codec(0xFF, 0x1234, 0x5678)
        self.assertEqual(info.short, "Unknown codec")
        self.assertIn("Unlisted vendor codec", info.full)
        self.assertFalse(info.known)
        self.assertEqual(format_raw_ids(0xFF, 0x012D, 0x00AA)[0], "0xFF (vendor-specific)")
        self.assertEqual(kind_label("hfp"), "Hands-Free (HFP)")
        self.assertEqual(source_label(ALT_A2DP_SOURCE), "AltA2DP driver state")
        self.assertEqual(tr("transport.a2dp_active"), "A2DP · Bluetooth Classic · Stereo output")
        set_language("zh")
        self.assertEqual(resolve_codec(0xFF, 0x1234, 0x5678).short, "未知编解码器")

    def test_deferred_tokens_follow_language(self):
        token = deferred("history.connected", "Headphones")
        self.assertEqual(localize(token), "Headphones 已连接")
        set_language("en")
        self.assertEqual(localize(token), "Headphones connected")
        self.assertEqual(localize("plain text"), "plain text")
        self.assertEqual(localize(deferred("no.such.key")), deferred("no.such.key"))

    def test_settings_roundtrip_and_priority(self):
        old_env = os.environ.get("BTAC_CONFIG_DIR")
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["BTAC_CONFIG_DIR"] = tmp
            try:
                self.assertIsNone(load_saved_language())
                self.assertTrue(save_language("en"))
                self.assertEqual(load_saved_language(), "en")
                self.assertEqual(init_language(), "en")
                self.assertEqual(init_language("zh"), "zh")
                self.assertFalse(save_language("fr"))
            finally:
                if old_env is None:
                    os.environ.pop("BTAC_CONFIG_DIR", None)
                else:
                    os.environ["BTAC_CONFIG_DIR"] = old_env

    def test_alt_detail_is_localized(self):
        set_language("en")
        values = {
            "Codec": 4, "LdacChannelMode": 1, "LdacSamplingFrequency": 4,
            "LdacSampleFormat": 2, "Opened": 1, "Bitrate": 330000,
        }
        obs = build_alt_observation("010203041D59", values, now=1.0)
        self.assertIsNotNone(obs)
        self.assertEqual(obs.detail, "Stereo · 96 kHz · 24-bit · 330 kbps")
        self.assertEqual(build_alt_detail(4, {"LdacSamplingFrequency": 16}), "48 kHz")
        set_language("zh")
        obs_zh = build_alt_observation("010203041D59", values, now=1.0)
        self.assertEqual(obs_zh.detail, "立体声 · 96 kHz · 24 位 · 330 kbps")

    def test_demo_views_and_history_have_no_chinese_in_english(self):
        from core.demo import build_demo_model

        set_language("en")
        for scenario in ("ldac", "sbc", "aac", "waiting", "starting", "non_a2dp",
                         "no_device", "error"):
            with self.subTest(scenario=scenario):
                model = build_demo_model(scenario)
                view = model.build_view()
                for field in dataclasses.fields(view):
                    value = getattr(view, field.name)
                    if isinstance(value, str):
                        self.assertIsNone(
                            self._CJK.search(value),
                            f"{scenario}.{field.name}: {value!r}",
                        )
                    elif isinstance(value, tuple):
                        for item in value:
                            self.assertIsNone(self._CJK.search(str(item)), f"{scenario}.{field.name}")
                for entry in model.history:
                    self.assertIsNone(self._CJK.search(entry.title), entry.title)
                    self.assertIsNone(self._CJK.search(entry.subtitle), entry.subtitle)

    def test_history_entries_retranslate_with_language(self):
        from core.demo import build_demo_model

        model = build_demo_model("ldac")
        zh_title = model.history[-1].title
        self.assertIn("检测到编解码器 LDAC", zh_title)
        set_language("en")
        en_title = model.history[-1].title
        self.assertEqual(en_title, "Codec detected: LDAC")
        self.assertIn("Sony WH-1000XM5 · Vendor 0x0000012D · Codec 0x00AA",
                      model.history[-1].subtitle)
        self.assertIsNone(self._CJK.search(model.history[-1].subtitle))
        set_language("zh")
        self.assertEqual(model.history[-1].title, zh_title)


class ErrorClassificationTests(unittest.TestCase):
    def test_access_denied(self):
        exc = RuntimeError("Failed to start ETW trace: 拒绝访问。 (0x80070005)")
        self.assertEqual(classify_start_error(exc)[0], "need_admin")
        exc2 = RuntimeError("EtwNativeError(-2147024891)")
        self.assertEqual(classify_start_error(exc2)[0], "need_admin")
        self.assertEqual(classify_start_error(RuntimeError("other failure"))[0], "error")


if __name__ == "__main__":
    unittest.main(verbosity=2)
