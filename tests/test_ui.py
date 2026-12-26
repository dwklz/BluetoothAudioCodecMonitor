"""UI smoke tests using the Qt offscreen platform (no real desktop needed)."""

from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication, QLabel, QPushButton  # noqa: E402

from core.codec_events import (  # noqa: E402
    ALT_A2DP_SOURCE,
    SOURCE_STREAM_SUMMARY,
    CodecObservation,
)
from core.devices import BtAudioDevice, DefaultOutput, DeviceSnapshot  # noqa: E402
from core.i18n import (  # noqa: E402
    deferred,
    get_language,
    load_saved_language,
    set_language,
    tr,
)
from ui.main_window import MainWindow  # noqa: E402
from ui.theme import QSS  # noqa: E402

_CONFIG_TMP: str | None = None
_OLD_CONFIG_ENV: str | None = None


def setUpModule() -> None:
    global _CONFIG_TMP, _OLD_CONFIG_ENV
    _OLD_CONFIG_ENV = os.environ.get("BTAC_CONFIG_DIR")
    _CONFIG_TMP = tempfile.mkdtemp(prefix="btac-test-config-")
    os.environ["BTAC_CONFIG_DIR"] = _CONFIG_TMP
    set_language("zh")


def tearDownModule() -> None:
    set_language("zh")
    if _OLD_CONFIG_ENV is None:
        os.environ.pop("BTAC_CONFIG_DIR", None)
    else:
        os.environ["BTAC_CONFIG_DIR"] = _OLD_CONFIG_ENV
    if _CONFIG_TMP:
        shutil.rmtree(_CONFIG_TMP, ignore_errors=True)


class UiTestBase(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls) -> None:
        if UiTestBase.app is None:
            UiTestBase.app = QApplication.instance() or QApplication([])
        UiTestBase.app.setStyleSheet(QSS)

    def setUp(self) -> None:
        set_language("zh")

    def tearDown(self) -> None:
        set_language("zh")
        if getattr(self, "window", None) is not None:
            self.window.close()
            self.window.deleteLater()
            self.app.processEvents()

    def make_window(self, scenario: str) -> MainWindow:
        self.window = MainWindow(demo=scenario)
        self.app.processEvents()
        return self.window


class DemoRenderTests(UiTestBase):
    def test_all_demo_scenarios_render(self):
        expected = {
            "ldac": ("LDAC", "active", True),
            "sbc": ("SBC", "active", True),
            "aac": ("AAC", "active", True),
            "waiting": ("等待音频流", "waiting_stream", True),
            "starting": ("正在启动监控", "starting", False),
            "non_a2dp": ("不支持检测", "non_a2dp", False),
            "no_device": ("未连接", "no_device", False),
            "error": ("监控不可用", "monitor_error", False),
        }
        for scenario, (codec_text, mode, tone_enabled) in expected.items():
            with self.subTest(scenario=scenario):
                window = self.make_window(scenario)
                view = window._view
                self.assertEqual(view.mode, mode)
                self.assertEqual(view.codec_text, codec_text)
                self.assertEqual(window.showcase.value.text(), codec_text)
                self.assertEqual(window.tone_btn.isEnabled(), tone_enabled, scenario)
                if mode == "active":
                    self.assertEqual(view.transport_text, "A2DP · 经典蓝牙 · 立体声输出")
                    self.assertIn("A2DP", window.details._values["transport_text"].text())
                elif mode == "waiting_stream":
                    self.assertEqual(view.transport_text, "A2DP · 等待编解码器事件")
                self.assertIsNotNone(view.banner_kind)
                self.window.close()
                self.window.deleteLater()
                self.window = None
                self.app.processEvents()

    def test_never_available_metrics_are_not_rendered(self):
        from PySide6.QtWidgets import QLabel

        window = self.make_window("ldac")
        texts = [label.text() for label in window.findChildren(QLabel)]
        for forbidden in ("采样率", "声道数", "比特率", "无法获取", "Windows 未公开"):
            self.assertFalse(
                any(forbidden in text for text in texts),
                f"{forbidden!r} should not be rendered anywhere in the UI",
            )
        self.assertFalse(hasattr(window, "tile_sample"))
        self.assertFalse(hasattr(window, "footnote"))

    def test_demo_banner_is_explicit(self):
        window = self.make_window("ldac")
        self.assertEqual(window._view.banner_kind, "demo")
        self.assertIn("演示预览", window._view.banner_text)
        self.assertIn("并非真实读数", window._view.banner_text)
        self.assertFalse(window.banner.isHidden())
        self.assertIn("演示", window._view.pill_text)

    def test_unknown_codec_keeps_raw_ids(self):
        window = self.make_window("aac")
        addr = "402E4ABB8F68"
        obs = CodecObservation(addr, 0xFF, 0x1234, 0x5678, SOURCE_STREAM_SUMMARY, time.time())
        window.model.apply_observation(obs)
        window._apply_view()
        view = window._view
        self.assertEqual(view.codec_text, "未知编解码器")
        self.assertTrue(view.codec_live)  # a live reading, just an unknown ID
        self.assertEqual(view.raw_standard, "0xFF（厂商自定义）")
        self.assertEqual(view.raw_vendor, "0x00001234")
        self.assertEqual(view.raw_vendor_codec, "0x5678")
        self.assertIn("0x00001234", view.codec_full)
        self.assertIn("0x5678", view.codec_full)


class LiveUpdateTests(UiTestBase):
    def test_waiting_to_ldac_to_sbc_to_disconnect(self):
        window = self.make_window("waiting")
        model = window.model
        addr = "A0B1C2D3E4F5"
        now = time.time()

        model.apply_observation(CodecObservation(addr, 0xFF, 0x012D, 0x00AA, SOURCE_STREAM_SUMMARY, now))
        window._apply_view()
        self.assertEqual(window._view.mode, "active")
        self.assertEqual(window.showcase.value.text(), "LDAC")
        self.assertIn("Sony LDAC", window.showcase.full.text())
        self.assertEqual(window.details._values["raw_vendor_codec"].text(), "0x00AA")
        self.assertEqual(window.conn_badge.property("connected"), "true")

        # Codec switches on the same connection: UI updates automatically.
        model.apply_observation(CodecObservation(addr, 0x00, 0, 0, SOURCE_STREAM_SUMMARY, now + 1))
        window._apply_view()
        self.assertEqual(window.showcase.value.text(), "SBC")
        self.assertEqual(window._view.raw_vendor, "—")
        self.assertIn("LDAC → SBC", model.history[-1].title)
        self.assertEqual(window._view.tone_enabled, True)

        # Device disconnects: UI clears codec and shows the empty state.
        device = BtAudioDevice(addr, "Sony WH-1000XM5", "{id}", "a2dp")
        model.set_snapshot(DeviceSnapshot(
            active_a2dp=(), paired_names=("Sony WH-1000XM5",),
            default_output=DefaultOutput("{id}", "id", "Sculptor", "other"),
        ), now=now + 2)
        window._apply_view()
        self.assertEqual(window._view.mode, "no_device")
        self.assertEqual(window.showcase.value.text(), "未连接")
        self.assertEqual(window.conn_badge.text(), "未连接")
        self.assertEqual(window.conn_badge.property("connected"), "false")
        self.assertEqual(window._view.transport_text, "—")
        self.assertFalse(window.tone_btn.isEnabled())
        self.assertIn("Sony WH-1000XM5", window.device_subline.text())

        # Reconnect without a new ETW event: waits instead of showing stale SBC.
        model.set_snapshot(DeviceSnapshot(
            active_a2dp=(device,), paired_names=("Sony WH-1000XM5",),
            default_output=DefaultOutput("{id}", "id", "耳机 (Sony WH-1000XM5)", "a2dp", addr, True),
        ), now=now + 3)
        window._apply_view()
        self.assertEqual(window._view.mode, "waiting_stream")
        self.assertEqual(window.showcase.value.text(), "等待音频流")
        self.assertEqual(window.conn_badge.property("connected"), "true")

    def test_permission_banner_and_error_banner(self):
        window = self.make_window("waiting")
        window.model.demo_mode = False
        window.model.set_admin(False)
        window.model.monitor_status = "need_admin"
        window._apply_view()
        self.assertEqual(window._view.banner_kind, "admin")
        self.assertEqual(window._view.banner_action, "elevate")
        self.assertEqual(window.banner.objectName(), "BannerAdmin")
        self.assertEqual(window.banner.text.objectName(), "BannerTextAdmin")
        self.assertEqual(window._view.mode, "waiting_admin")
        self.assertEqual(window.showcase.value.text(), "未启用监控")
        self.assertFalse(window.tone_btn.isEnabled())

        window.model.set_admin(True)
        window.model.monitor_status = "error"
        window.model.monitor_message = "无法启动 A2DP 事件监听：拒绝访问"
        window._apply_view()
        self.assertEqual(window._view.banner_kind, "error")
        self.assertEqual(window._view.banner_action, "restart")
        self.assertEqual(window.banner.objectName(), "BannerError")
        self.assertEqual(window._view.mode, "monitor_error")
        self.assertEqual(window._view.pill_tone, "error")

    def test_alt_driver_codec_renders_without_admin(self):
        window = self.make_window("waiting")
        model = window.model
        model.demo_mode = False
        model.set_admin(False)
        model.monitor_status = "need_admin"
        addr = "A0B1C2D3E4F5"
        model.set_alt_driver_addresses({addr})
        window._apply_view()
        self.assertEqual(window._view.mode, "waiting_stream")
        self.assertIsNone(window._view.banner_kind)
        self.assertEqual(window.pill._text, "AltA2DP 驱动监控中")
        self.assertFalse(window.tone_btn.isEnabled())
        self.assertEqual(window.showcase.value.text(), "等待音频流")
        self.assertIn("AltA2DP", window.showcase.full.text())

        detail = "立体声 · 96 kHz · 24 位 · 330 kbps"
        model.apply_observation(CodecObservation(
            addr, 0xFF, 0x012D, 0x00AA, ALT_A2DP_SOURCE, time.time(), detail=detail,
        ))
        window._apply_view()
        self.assertEqual(window._view.mode, "active")
        self.assertEqual(window.showcase.value.text(), "LDAC")
        self.assertEqual(window.details._values["codec_params_text"].text(), detail)
        self.assertEqual(window.details._values["capture_source"].text(),
                         tr("source.alt_driver"))
        self.assertEqual(window.details._values["transport_text"].text(),
                         "A2DP · 经典蓝牙 · 立体声输出")
        self.assertEqual(window.details._values["etw_status"].text(),
                         "未使用 ETW（AltA2DP 驱动）")
        self.assertEqual(window.banner.isHidden(), True)

    def test_unknown_codec_redraw_does_not_leave_muted_state(self):
        window = self.make_window("waiting")
        addr = "A0B1C2D3E4F5"
        window.model.apply_observation(CodecObservation(addr, 0xFF, 0x012D, 0x00AA, SOURCE_STREAM_SUMMARY, time.time()))
        window._apply_view()
        self.assertTrue(window._view.codec_live)
        self.assertEqual(window.showcase.value.property("state"), "live")


class I18nUiTests(UiTestBase):
    _CJK = re.compile(r"[\u4e00-\u9fff]")
    _SCENARIOS = ("ldac", "sbc", "aac", "waiting", "starting", "non_a2dp",
                  "no_device", "error")

    def _window_texts(self) -> list[str]:
        texts = [self.window.windowTitle()]
        for widget in self.window.findChildren(QLabel) + self.window.findChildren(QPushButton):
            if widget is self.window.lang_btn:
                continue
            texts.append(widget.text())
            if widget.toolTip():
                texts.append(widget.toolTip())
        for value in self.window.details._values.values():
            texts.append(value.toolTip())
        return texts

    def test_language_toggle_translates_entire_ui(self):
        window = self.make_window("ldac")
        self.assertEqual(window.windowTitle(), "蓝牙音频编解码监视器")
        self.assertEqual(window.lang_btn.text(), "EN")
        window.lang_btn.click()
        self.app.processEvents()
        self.assertEqual(get_language(), "en")
        self.assertEqual(window.windowTitle(), "Bluetooth Audio Codec Monitor")
        self.assertEqual(window.title_label.text(), "Bluetooth Audio Codec Monitor")
        self.assertEqual(window.lang_btn.text(), "中文")
        self.assertEqual(window.refresh_btn.text(), "Refresh")
        self.assertEqual(window._view.transport_text,
                         "A2DP · Bluetooth Classic · Stereo output")
        self.assertEqual(window.details._labels["transport_text"].text(), "Transport")
        self.assertEqual(window.details._labels["codec_params_text"].text(),
                         "Codec parameters")
        self.assertEqual(window.events_title.text(), "Recent events")
        self.assertEqual(window._view.codec_text, "LDAC")
        self.assertIn("Last captured", window._view.codec_note)
        for text in self._window_texts():
            self.assertIsNone(self._CJK.search(text), text)
        self.assertEqual(load_saved_language(), "en")

        window.lang_btn.click()
        self.app.processEvents()
        self.assertEqual(get_language(), "zh")
        self.assertEqual(window.windowTitle(), "蓝牙音频编解码监视器")
        self.assertEqual(window.details._labels["transport_text"].text(), "传输协议")
        self.assertEqual(load_saved_language(), "zh")

    def test_every_demo_scenario_has_no_chinese_in_english(self):
        set_language("en")
        for scenario in self._SCENARIOS:
            with self.subTest(scenario=scenario):
                window = self.make_window(scenario)
                self.assertEqual(window.windowTitle(), "Bluetooth Audio Codec Monitor")
                self.assertEqual(window.lang_btn.text(), "中文")
                for text in self._window_texts():
                    self.assertIsNone(self._CJK.search(text), f"{scenario}: {text!r}")
                self.assertFalse(hasattr(window, "tile_sample"))
                self.assertFalse(hasattr(window, "footnote"))
                self.window.close()
                self.window.deleteLater()
                self.window = None
                self.app.processEvents()

    def test_english_view_never_shows_metric_tiles(self):
        set_language("en")
        window = self.make_window("ldac")
        texts = [label.text() for label in window.findChildren(QLabel)]
        for forbidden in ("Sample rate", "Channels", "Bitrate",
                          "Windows does not expose"):
            self.assertFalse(any(forbidden in text for text in texts), forbidden)

    def test_pending_notice_retranslates_on_toggle(self):
        window = self.make_window("waiting")
        addr = "A0B1C2D3E4F5"
        window.model.set_pending_notice(addr, deferred("notice.tone_not_captured"))
        window._apply_view()
        self.assertEqual(window._view.codec_full,
                         "已播放测试音，但尚未捕获到编解码器事件；可播放音乐后重试")
        window.lang_btn.click()
        self.app.processEvents()
        self.assertEqual(window._view.codec_full,
                         "Test tone played, but no codec event was captured yet; "
                         "play music and try again")
        window.lang_btn.click()
        self.app.processEvents()
        self.assertEqual(window._view.codec_full,
                         "已播放测试音，但尚未捕获到编解码器事件；可播放音乐后重试")


if __name__ == "__main__":
    unittest.main(verbosity=2)
