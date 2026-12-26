"""Tests for the ETW worker and the native capture helpers.

The Qt worker is exercised end-to-end with an injected fake capture; the
ctypes helpers of :mod:`core.native_etw` are checked structurally (Windows
structure sizes/offsets, GUID and FILETIME conversion).
"""

from __future__ import annotations

import ctypes
import os
import queue
import sys
import threading
import time
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import native_etw  # noqa: E402
from core.codec_events import (  # noqa: E402
    PROVIDER_GUIDS,
    SOURCE_CONFIG_STREAM,
    SOURCE_STREAM_SUMMARY,
    parse_event,
)
from core.etw_monitor import EVENT_KEYWORD_MASK, EtwMonitor  # noqa: E402
from core.i18n import localize, set_language  # noqa: E402

# Signals from the QThread cross into the main thread as queued connections,
# so this test pumps the (otherwise absent) Qt event loop.  A QApplication
# (not just QCoreApplication) is used so UI tests sharing the process can
# reuse the same instance.
_APP = QApplication.instance() or QApplication([])


def setUpModule():
    set_language("zh")


def tearDownModule():
    set_language("zh")


def _pump_until(predicate, timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline and not predicate():
        _APP.processEvents()
        time.sleep(0.01)
    _APP.processEvents()


_ADDR = 0xA0B1C2D3E4F5
_OTHER = 0x402E4ABB8F68


def _ev(props, event_id=31, task=12, offset_ms=0):
    return SimpleNamespace(
        properties=props,
        event_id=event_id,
        task=task,
        timestamp_ns=time.time_ns() + offset_ms * 1_000_000,
    )


def _summary(standard, vendor, vendor_codec, addr=_ADDR, sink=0, offset_ms=0):
    return _ev({
        "A2dpStandardCodecId": standard,
        "A2dpVendorId": vendor,
        "A2dpVendorCodecId": vendor_codec,
        "A2dpIsSink": sink,
        "BTDeviceAddress": addr,
    }, offset_ms=offset_ms)


def _config(standard, vendor, vendor_codec, result=0, addr=_ADDR, offset_ms=0):
    return _ev({
        "A2dpStandardCodecId": standard,
        "A2dpVendorId": vendor,
        "A2dpVendorCodecId": vendor_codec,
        "BTDeviceAddressRemote": addr,
        "ResultCode": result,
    }, event_id=28, task=9, offset_ms=offset_ms)


def _start(addr=_ADDR, sink=0, offset_ms=0):
    return _ev({"BTDeviceAddress": addr, "A2dpIsSink": sink}, event_id=30, task=11, offset_ms=offset_ms)


class FakeCapture:
    """Stand-in for ``NativeEtwCapture`` with the same public surface."""

    FEED: "queue.Queue" = queue.Queue()
    start_error: Exception | None = None
    last = None

    def __init__(self, providers, *, level=5, keyword_mask=0, queue_capacity=4096, session_name=None):
        self.providers = list(providers)
        self.level = level
        self.keyword_mask = keyword_mask
        self.queue_capacity = queue_capacity
        self.session_name = session_name
        self.queue = queue.Queue()
        while True:
            try:
                self.queue.put(FakeCapture.FEED.get_nowait())
            except queue.Empty:
                break
        self.started = False
        self.stopped = False
        self._alive = threading.Event()
        FakeCapture.last = self

    def start(self):
        if FakeCapture.start_error is not None:
            raise FakeCapture.start_error
        self.started = True
        self._alive.set()

    def stop(self, timeout=3.0):
        self.stopped = True
        self._alive.clear()

    def is_alive(self):
        return self._alive.is_set()


class EtwWorkerTests(unittest.TestCase):
    def setUp(self):
        FakeCapture.FEED = queue.Queue()
        FakeCapture.start_error = None
        FakeCapture.last = None

    def _run_worker(self, events):
        for event in events:
            FakeCapture.FEED.put(event)

        observations = []
        notices = []
        states = []
        stats = []
        monitor = EtwMonitor()
        monitor.observation.connect(observations.append)
        monitor.notice.connect(lambda a, t: notices.append((a, t)))
        monitor.state_changed.connect(lambda c, m: states.append((c, m)))
        monitor.stats_changed.connect(lambda s, r, u: stats.append((s, r, u)))

        with mock.patch("core.etw_monitor.NativeEtwCapture", FakeCapture), \
                mock.patch("core.etw_monitor.is_user_admin", return_value=True), \
                mock.patch("core.etw_monitor._load_tdh_manifests", return_value={}):
            monitor.start()
            _pump_until(lambda: len(observations) >= 3 or monitor.isFinished())
            # Allow the worker to drain the remaining events and emit stats.
            time.sleep(0.45)
            monitor.stop()
            _pump_until(lambda: monitor.isFinished(), timeout=2.0)
            self.assertTrue(monitor.isFinished(), "worker did not stop in time")
            _APP.processEvents()
        return observations, notices, states, stats, FakeCapture.last

    def test_worker_pipeline_and_clean_shutdown(self):
        events = [
            _config(0x02, 0, 0, offset_ms=1),                 # AAC configuration
            _start(offset_ms=2),                              # confirmed by start
            _summary(0xFF, 0x012D, 0x00AA, offset_ms=3),      # LDAC summary
            _summary(0x02, 0, 0, sink=1, offset_ms=4),        # sink direction ignored
            _config(0x00, 0, 0, result=0, offset_ms=5),
            _config(0x00, 0, 0, result=1, offset_ms=6),       # failed config clears pending
            _start(offset_ms=7),                              # no confirmation
            _ev({}, offset_ms=8),                             # metadata unavailable
            _summary(0x02, 0, 0, addr=_OTHER, offset_ms=9),   # another device, AAC
        ]
        observations, notices, states, stats, capture = self._run_worker(events)
        identities = [(o.address, o.standard, o.vendor, o.vendor_codec) for o in observations]
        self.assertEqual(identities, [
            ("A0B1C2D3E4F5", 0x02, 0, 0),
            ("A0B1C2D3E4F5", 0xFF, 0x012D, 0x00AA),
            ("402E4ABB8F68", 0x02, 0, 0),
        ])
        self.assertEqual([o.source for o in observations],
                         [SOURCE_CONFIG_STREAM, SOURCE_STREAM_SUMMARY, SOURCE_STREAM_SUMMARY])
        self.assertTrue(any("等待音频流启动" in localize(n[1]) for n in notices))
        self.assertTrue(any("配置未成功" in localize(n[1]) for n in notices))
        set_language("en")
        try:
            self.assertEqual(localize(states[0][1]),
                             "Listening for Windows Bluetooth A2DP events")
            self.assertTrue(any("waiting for the audio stream" in localize(n[1])
                                for n in notices))
        finally:
            set_language("zh")
        self.assertEqual(states[0][0], "listening")
        self.assertEqual(states[-1][0], "stopped")
        self.assertIsNotNone(capture)
        self.assertTrue(capture.stopped)
        # Only the BthA2DP provider is subscribed (the audio class driver
        # provider floods unrelated events and carries no codec fields).
        self.assertEqual(capture.providers, [PROVIDER_GUIDS[0]])
        # Regression: the native session must enable it with the verbose
        # level and an all-bits keyword mask (a zero mask delivers no events
        # because the driver's event keywords are non-zero).
        self.assertEqual(capture.level, 5)
        self.assertEqual(capture.keyword_mask, EVENT_KEYWORD_MASK)
        self.assertEqual(EVENT_KEYWORD_MASK, 0xFFFFFFFFFFFFFFFF)
        self.assertTrue(stats)
        seen, relevant, unparsed = stats[-1]
        self.assertEqual(seen, 9)
        self.assertEqual(relevant, 8)   # includes the sink-direction summary
        self.assertEqual(unparsed, 1)

    def test_start_error_reports_need_admin(self):
        error = PermissionError(13, "拒绝访问。")
        error.winerror = 5
        FakeCapture.start_error = error
        states = []
        monitor = EtwMonitor()
        monitor.state_changed.connect(lambda c, m: states.append((c, m)))
        with mock.patch("core.etw_monitor.NativeEtwCapture", FakeCapture), \
                mock.patch("core.etw_monitor.is_user_admin", return_value=True), \
                mock.patch("core.etw_monitor._load_tdh_manifests", return_value={}):
            monitor.start()
            _pump_until(lambda: monitor.isFinished(), timeout=2.0)
            self.assertTrue(monitor.isFinished())
        self.assertEqual(states[-1][0], "need_admin")

    def test_non_admin_never_starts_a_capture(self):
        states = []
        monitor = EtwMonitor()
        monitor.state_changed.connect(lambda c, m: states.append((c, m)))
        with mock.patch("core.etw_monitor.is_user_admin", return_value=False):
            monitor.start()
            _pump_until(lambda: monitor.isFinished(), timeout=2.0)
        self.assertEqual(states[-1][0], "need_admin")
        self.assertIsNone(FakeCapture.last)

    def test_worker_keeps_gui_responsive_while_consumer_blocks(self):
        """Regression: the worker must not block the GUI thread.

        The native consumer blocks in ``ProcessTrace`` on its own thread with
        the GIL released; the Qt worker only drains the queue non-blockingly
        and sleeps with ``Event.wait``.  A blocking helper thread simulates the
        native consumer and the Qt timer must keep ticking.
        """
        release = threading.Event()

        class BlockingCapture(FakeCapture):
            def start(self):
                super().start()
                self._release = release
                self._worker = threading.Thread(target=self._release.wait, daemon=True)
                self._worker.start()

            def stop(self, timeout=3.0):
                self._release.set()
                self._worker.join(timeout)
                super().stop(timeout)

        ticks = []
        timer = QTimer()
        timer.setInterval(10)
        timer.timeout.connect(lambda: ticks.append(time.monotonic()))
        timer.start()
        monitor = EtwMonitor()
        with mock.patch("core.etw_monitor.NativeEtwCapture", BlockingCapture), \
                mock.patch("core.etw_monitor.is_user_admin", return_value=True), \
                mock.patch("core.etw_monitor._load_tdh_manifests", return_value={}):
            monitor.start()
            deadline = time.monotonic() + 0.8
            while time.monotonic() < deadline:
                _APP.processEvents()
                time.sleep(0.004)
            monitor.stop()
            _pump_until(lambda: monitor.isFinished(), timeout=2.0)
        timer.stop()
        self.assertTrue(monitor.isFinished())
        self.assertTrue(release.is_set(), "worker did not stop the capture")
        self.assertGreaterEqual(
            len(ticks), 15, "GUI timer starved while the worker was running"
        )


class NativeEtwHelperTests(unittest.TestCase):
    def test_win32_structure_layouts(self):
        # Sizes/offsets documented for the x64 ABI; a mismatch would corrupt
        # the ctypes calls into advapi32/tdh.
        self.assertEqual(ctypes.sizeof(native_etw.EVENT_TRACE_PROPERTIES), 120)
        self.assertEqual(native_etw.EVENT_TRACE_PROPERTIES.LoggerNameOffset.offset, 116)
        self.assertEqual(ctypes.sizeof(native_etw.EVENT_HEADER), 80)
        self.assertEqual(ctypes.sizeof(native_etw.EVENT_RECORD), 112)
        self.assertEqual(native_etw.EVENT_RECORD.EventHeader.offset, 0)
        self.assertEqual(native_etw.EVENT_RECORD.UserData.offset, 96)
        self.assertEqual(native_etw.EVENT_RECORD.UserContext.offset, 104)
        logfile = native_etw.EVENT_TRACE_LOGFILEW
        self.assertEqual(ctypes.sizeof(native_etw.TIME_ZONE_INFORMATION), 172)
        self.assertEqual(ctypes.sizeof(native_etw.TRACE_LOGFILE_HEADER), 280)
        self.assertEqual(native_etw.TRACE_LOGFILE_HEADER.LoggerName.offset, 56)
        self.assertEqual(native_etw.TRACE_LOGFILE_HEADER.TimeZone.offset, 72)
        self.assertEqual(native_etw.TRACE_LOGFILE_HEADER.BootTime.offset, 248)
        self.assertEqual(ctypes.sizeof(logfile), 448)
        self.assertEqual(logfile.LoggerName.offset, 8)
        self.assertEqual(logfile.ProcessTraceMode.offset, 28)
        self.assertEqual(logfile.CurrentEvent.offset, 32)
        self.assertEqual(logfile.LogfileHeader.offset, 120)
        self.assertEqual(logfile.BufferCallback.offset, 400)
        self.assertEqual(logfile.EventRecordCallback.offset, 424)
        self.assertEqual(logfile.IsKernelTrace.offset, 432)
        self.assertEqual(logfile.Context.offset, 440)

    def test_guid_roundtrip(self):
        guid = native_etw._guid_struct_from_text(PROVIDER_GUIDS[0])
        self.assertEqual(native_etw.guid_struct_to_string(guid), PROVIDER_GUIDS[0])
        self.assertEqual(
            native_etw._guid_key(guid),
            native_etw._guid_key_from_text(PROVIDER_GUIDS[0]),
        )

    def test_filetime_conversion(self):
        epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
        self.assertIsNone(native_etw.filetime_to_unix_ns(116444736000000000))  # 1970 out of range
        moment = datetime(2025, 6, 1, 12, 30, 15, 250000, tzinfo=timezone.utc)
        delta = moment - epoch
        total_us = (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds
        filetime = 116444736000000000 + total_us * 10
        self.assertEqual(native_etw.filetime_to_unix_ns(filetime), total_us * 1000)
        self.assertIsNone(native_etw.filetime_to_unix_ns(12345))

    def test_decoded_event_without_a2dp_fields_is_other(self):
        event = SimpleNamespace(properties={}, schema_available=True, event_id=7, task=3)
        self.assertEqual(parse_event(event).kind, "other")
        missing = SimpleNamespace(properties={}, schema_available=False, event_id=7, task=3)
        self.assertEqual(parse_event(missing).kind, "metadata_missing")


if __name__ == "__main__":
    unittest.main(verbosity=2)
