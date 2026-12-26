"""Main application window."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core import __version__ as APP_VERSION
from core.alta2dp import poll_alt_devices
from core.demo import build_demo_model
from core.devices import DeviceSnapshot, scan_snapshot
from core.etw_monitor import EtwMonitor, is_user_admin
from core.i18n import deferred, get_language, save_language, set_language, tr
from core.model import MonitorModel, ViewState
from core.tone import play_test_tone
from .icons import app_icon, play_icon, refresh_icon
from .theme import QSS
from .widgets import (
    AppLogo,
    Banner,
    BluetoothBadge,
    Card,
    CodecShowcase,
    EventTimeline,
    StatusPill,
    TechnicalDetails,
    repolish,
)


class MainWindow(QMainWindow):
    def __init__(self, demo: str | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.demo = demo
        self._closing = False
        self._monitor: EtwMonitor | None = None
        self._view: ViewState | None = None
        self._poll_timer: QTimer | None = None
        self._tone_busy_until = 0.0
        self._tone_watch: tuple[str, float] | None = None
        self._refresh_feedback_until = 0.0
        self._message_box_open = False

        if demo:
            self.model = build_demo_model(demo)
        else:
            self.model = MonitorModel()

        self.setWindowIcon(app_icon())
        avail = None
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
        if avail is not None and avail.isValid():
            width = min(1190, max(1020, avail.width() - 48))
            height = min(740, max(600, avail.height() - 80))
        else:
            width, height = 1190, 740
        self.resize(width, height)
        self.setMinimumSize(1000, 600)
        self._build_ui()
        self.setStyleSheet(QSS)
        self._retranslate_ui()
        self._apply_view()
        QTimer.singleShot(0, self._initial_load)

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setObjectName("ContentScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(scroll)

        page = QWidget()
        page.setObjectName("Page")
        page.setMinimumWidth(960)
        scroll.setWidget(page)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 22, 28, 16)
        layout.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(12)
        logo = AppLogo(42)
        title_col = QVBoxLayout()
        title_col.setSpacing(0)
        self.title_label = QLabel()
        self.title_label.setObjectName("AppTitle")
        self.subtitle_label = QLabel()
        self.subtitle_label.setObjectName("AppSubtitle")
        title_col.addWidget(self.title_label)
        title_col.addWidget(self.subtitle_label)

        self.pill = StatusPill()
        self.lang_btn = QPushButton()
        self.lang_btn.setObjectName("LangButton")
        self.lang_btn.setCursor(Qt.PointingHandCursor)
        self.lang_btn.setMinimumWidth(64)
        self.lang_btn.clicked.connect(self._toggle_language)

        self.refresh_btn = QPushButton()
        self.refresh_btn.setObjectName("RefreshButton")
        self.refresh_btn.setIcon(refresh_icon("#344054", 15))
        self.refresh_btn.setIconSize(QSize(15, 15))
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.setMinimumWidth(88)
        self.refresh_btn.clicked.connect(self._manual_refresh)

        header.addWidget(logo)
        header.addSpacing(2)
        header.addLayout(title_col)
        header.addStretch(1)
        header.addWidget(self.pill, 0, Qt.AlignVCenter)
        header.addSpacing(2)
        header.addWidget(self.lang_btn, 0, Qt.AlignVCenter)
        header.addWidget(self.refresh_btn, 0, Qt.AlignVCenter)
        layout.addLayout(header)

        self.banner = Banner()
        self.banner.button.clicked.connect(self._on_banner_action)
        layout.addWidget(self.banner)

        body = QHBoxLayout()
        body.setSpacing(16)

        left_card = Card(margins=(24, 22, 24, 22), spacing=0)
        top = QHBoxLayout()
        top.setSpacing(12)
        bt_badge = BluetoothBadge(38)
        name_col = QVBoxLayout()
        name_col.setSpacing(0)
        self.device_caption = QLabel()
        self.device_caption.setObjectName("DeviceCaption")
        self.device_name = QLabel()
        self.device_name.setObjectName("DeviceName")
        self.device_name.setWordWrap(True)
        self.device_subline = QLabel("")
        self.device_subline.setObjectName("DeviceSubline")
        self.device_subline.setWordWrap(True)
        name_col.addWidget(self.device_caption)
        name_col.addWidget(self.device_name)
        name_col.addWidget(self.device_subline)

        self.conn_badge = QLabel()
        self.conn_badge.setObjectName("ConnBadge")
        self.conn_badge.setProperty("connected", "false")
        self.conn_badge.setAlignment(Qt.AlignCenter)

        top.addWidget(bt_badge, 0, Qt.AlignVCenter)
        top.addLayout(name_col, 1)
        top.addWidget(self.conn_badge, 0, Qt.AlignTop)
        left_card.layout.addLayout(top)
        left_card.layout.addSpacing(16)

        self.showcase = CodecShowcase()
        left_card.layout.addWidget(self.showcase, 1)
        left_card.layout.addSpacing(18)

        actions = QHBoxLayout()
        actions.setSpacing(12)
        self.tone_btn = QPushButton()
        self.tone_btn.setProperty("kind", "primary")
        self.tone_btn.setIcon(play_icon("#FFFFFF", 14))
        self.tone_btn.setIconSize(QSize(14, 14))
        self.tone_btn.setCursor(Qt.PointingHandCursor)
        self.tone_btn.setMinimumWidth(142)
        self.tone_btn.clicked.connect(self._on_tone_clicked)
        self.tone_hint = QLabel("")
        self.tone_hint.setObjectName("ToneHint")
        self.tone_hint.setWordWrap(True)
        actions.addWidget(self.tone_btn, 0, Qt.AlignTop)
        actions.addWidget(self.tone_hint, 1, Qt.AlignVCenter)
        left_card.layout.addLayout(actions)

        right_col = QVBoxLayout()
        right_col.setSpacing(16)

        events_card = Card(margins=(20, 18, 20, 18), spacing=0)
        events_card.setMinimumHeight(230)
        ev_header = QHBoxLayout()
        self.events_title = QLabel()
        self.events_title.setObjectName("SectionTitle")
        self.ev_hint = QLabel()
        self.ev_hint.setObjectName("SectionHint")
        self.ev_hint.setVisible(False)
        ev_header.addWidget(self.events_title)
        ev_header.addStretch(1)
        ev_header.addWidget(self.ev_hint)
        events_card.layout.addLayout(ev_header)
        events_card.layout.addSpacing(12)
        self.timeline = EventTimeline()
        events_card.layout.addWidget(self.timeline)
        events_card.layout.addStretch(1)

        details_card = Card(margins=(20, 18, 20, 18), spacing=0)
        dt_header = QHBoxLayout()
        self.details_title = QLabel()
        self.details_title.setObjectName("SectionTitle")
        self.details_hint = QLabel()
        self.details_hint.setObjectName("SectionHint")
        dt_header.addWidget(self.details_title)
        dt_header.addStretch(1)
        dt_header.addWidget(self.details_hint)
        details_card.layout.addLayout(dt_header)
        details_card.layout.addSpacing(12)
        self.details = TechnicalDetails()
        details_card.layout.addWidget(self.details)

        right_col.addWidget(events_card)
        right_col.addWidget(details_card)
        right_col.addStretch(1)

        body.addWidget(left_card, 3)
        body.addLayout(right_col, 2)
        body.setStretch(0, 3)
        body.setStretch(1, 2)
        layout.addLayout(body, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.footer_left = QLabel()
        self.footer_left.setObjectName("FooterText")
        self.footer_right = QLabel()
        self.footer_right.setObjectName("FooterText")
        footer.addWidget(self.footer_left)
        footer.addStretch(1)
        footer.addWidget(self.footer_right)
        layout.addLayout(footer)

    def _retranslate_ui(self) -> None:
        """Refresh every static label for the active language."""

        self.setWindowTitle(tr("app.title"))
        self.title_label.setText(tr("app.title"))
        self.subtitle_label.setText(tr("app.subtitle"))
        self.lang_btn.setText(tr("lang.button"))
        self.lang_btn.setToolTip(tr("lang.tooltip"))
        self.refresh_btn.setToolTip(tr("header.refresh_tooltip"))
        if time.monotonic() < self._refresh_feedback_until:
            self.refresh_btn.setText(tr("header.refreshed"))
        else:
            self.refresh_btn.setText(tr("header.refresh"))
        self.device_caption.setText(tr("header.device"))
        self.events_title.setText(tr("section.events"))
        self.details_title.setText(tr("section.details"))
        self.details_hint.setText(tr("section.details_hint"))
        self.footer_left.setText(tr("footer.privacy"))
        self.footer_right.setText(tr("footer.scope", APP_VERSION))

    def _toggle_language(self) -> None:
        new_language = "en" if get_language() == "zh" else "zh"
        set_language(new_language)
        save_language(new_language)
        self._retranslate_ui()
        if not self.demo:
            self._refresh_alt(self.model.snapshot)
        self._apply_view()

    def _initial_load(self) -> None:
        if self.demo:
            self._apply_view()
            return
        self.model.set_admin(is_user_admin())
        try:
            snapshot = scan_snapshot()
        except Exception:
            snapshot = DeviceSnapshot(scanned_at=time.time())
        self.model.set_snapshot(snapshot)
        self._refresh_alt(snapshot)
        if self.model.is_admin:
            self._start_monitor()
        else:
            self.model.set_monitor_status("need_admin", deferred("monitor.need_admin"))
            if not self.model.alt_driver_addresses:
                self.model.add_history(
                    "info",
                    deferred("history.device_monitor_started"),
                    deferred("history.device_monitor_started_sub"),
                )
        self._apply_view()

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(1500)
        self._poll_timer.timeout.connect(self._poll)
        self._poll_timer.start()

    def _refresh_alt(self, snapshot: DeviceSnapshot) -> None:
        """Read AltA2DP driver state for connected A2DP devices (read-only)."""

        try:
            alt_addresses, observations = poll_alt_devices(snapshot.active_a2dp)
        except Exception:
            return
        previous = set(self.model.alt_driver_addresses)
        self.model.set_alt_driver_addresses(alt_addresses)
        by_address = {observation.address: observation for observation in observations}
        for device in snapshot.active_a2dp:
            if not device.address:
                continue
            observation = by_address.get(device.address.upper())
            if observation is not None:
                self.model.apply_observation(observation)
            else:
                self.model.clear_alt_observation(device.address.upper())
        if alt_addresses and not previous:
            self.model.add_history(
                "info",
                deferred("history.alt_detected"),
                deferred("history.alt_detected_sub"),
            )

    def _start_monitor(self) -> None:
        if self._monitor is not None and self._monitor.isRunning():
            return
        monitor = EtwMonitor(self)
        monitor.state_changed.connect(self._on_monitor_state)
        monitor.observation.connect(self._on_observation)
        monitor.notice.connect(self._on_notice)
        monitor.stats_changed.connect(self._on_stats)
        monitor.finished.connect(self._on_monitor_finished)
        self._monitor = monitor
        self.model.set_monitor_status("starting", deferred("monitor.starting"))
        monitor.start()

    def _on_monitor_finished(self) -> None:
        if self._closing or self.demo:
            return
        if self.model.monitor_status in ("starting", "listening"):
            self.model.set_monitor_status("stopped", deferred("monitor.worker_finished"))
            self._apply_view()

    def _on_monitor_state(self, category: str, message: str) -> None:
        if self._closing:
            return
        self.model.set_monitor_status(category, message)
        self._apply_view()

    def _on_observation(self, observation) -> None:
        if self._closing:
            return
        self.model.apply_observation(observation)
        active_addresses = {d.address for d in self.model.snapshot.active_a2dp}
        if observation.address not in active_addresses:
            self._poll()
        else:
            self._apply_view()

    def _on_notice(self, address: str, text: str) -> None:
        if self._closing:
            return
        self.model.set_pending_notice(address, text)
        self._apply_view()

    def _on_stats(self, seen: int, relevant: int, unparsed: int) -> None:
        if self._closing:
            return
        previous = self.model.stats
        self.model.set_stats(seen, relevant, unparsed)
        if previous != self.model.stats:
            self._apply_view()

    def _poll(self, manual: bool = False) -> None:
        if self.demo:
            return
        try:
            snapshot = scan_snapshot()
        except Exception:
            return
        self.model.set_snapshot(snapshot)
        self._refresh_alt(snapshot)
        if manual and self.model.is_admin:
            status = self.model.monitor_status
            not_running = self._monitor is None or not self._monitor.isRunning()
            if not_running and status in ("error", "stopped", "unavailable", "need_admin"):
                self._start_monitor()
        self._apply_view()

    def _manual_refresh(self) -> None:
        if self.refresh_btn.isEnabled():
            self.refresh_btn.setEnabled(False)
            self._refresh_feedback_until = time.monotonic() + 0.95
            self.refresh_btn.setText(tr("header.refreshed"))
        self._poll(manual=True)
        QTimer.singleShot(950, self._restore_refresh_button)

    def _restore_refresh_button(self) -> None:
        if self._closing:
            return
        self.refresh_btn.setEnabled(True)
        self.refresh_btn.setText(tr("header.refresh"))

    def _on_tone_clicked(self) -> None:
        view = self._view
        if view is None or not view.tone_enabled:
            return
        if not play_test_tone():
            self.model.add_history(
                "warning",
                deferred("tone.history_failed"),
                deferred("tone.history_failed_sub"),
            )
            self._apply_view()
            return
        self._tone_busy_until = time.monotonic() + 1.05
        self.model.add_history(
            "tone",
            deferred("tone.history_played"),
            deferred("tone.history_played_sub"),
        )
        address = ""
        default = self.model.snapshot.default_output
        if default is not None and default.is_a2dp and default.address:
            address = default.address
        elif self.model.snapshot.active_a2dp:
            address = self.model.snapshot.active_a2dp[0].address or ""
        self._tone_watch = (address, time.monotonic())
        self._apply_view()
        QTimer.singleShot(1050, self._after_tone)
        QTimer.singleShot(5200, self._check_tone_result)

    def _after_tone(self) -> None:
        if not self._closing:
            self._apply_view()

    def _check_tone_result(self) -> None:
        if self._closing or self._tone_watch is None:
            return
        address, started = self._tone_watch
        self._tone_watch = None
        observation = self.model.observations.get(address) if address else None
        if observation is not None and observation.timestamp >= time.time() - 6.0 and observation.timestamp >= started - 1.0:
            return
        self.model.add_history(
            "warning",
            deferred("tone.history_not_captured"),
            deferred("tone.history_not_captured_sub"),
        )
        if address:
            self.model.set_pending_notice(address, deferred("notice.tone_not_captured"))
        self._apply_view()

    def _on_banner_action(self) -> None:
        view = self._view
        if view is None:
            return
        if view.banner_action == "elevate":
            if not self._relaunch_elevated():
                self._show_info(
                    tr("dialog.elevation_cancelled_title"),
                    tr("dialog.elevation_cancelled_text"),
                )
        elif view.banner_action == "restart":
            if self._monitor is not None and self._monitor.isRunning():
                self._monitor.stop()
                self._monitor.wait(1200)
            self._start_monitor()
            self._apply_view()

    def _relaunch_elevated(self) -> bool:
        if getattr(sys, "frozen", False):
            executable = sys.executable
            params = ""
            cwd = os.path.dirname(executable)
        else:
            executable = sys.executable
            script = os.path.abspath(sys.argv[0])
            params = subprocess.list2cmdline([script])
            cwd = os.path.dirname(script)
        try:
            result = ctypes.windll.shell32.ShellExecuteW(
                None, "runas", executable, params, cwd, 1,
            )
        except Exception:
            return False
        if result > 32:
            self._closing = True
            QTimer.singleShot(120, QApplication.instance().quit)
            return True
        return False

    def _show_info(self, title: str, text: str) -> None:
        if self._message_box_open:
            return
        self._message_box_open = True
        try:
            QMessageBox.information(self, title, text)
        finally:
            self._message_box_open = False

    def _apply_view(self) -> None:
        view = self.model.build_view()
        self._view = view

        self.pill.set_state(view.pill_tone, view.pill_text)
        self.banner.apply(view)

        self.device_name.setText(view.device_name)
        self.device_subline.setText(view.device_subline)
        self.conn_badge.setText(view.connection_text)
        self.conn_badge.setProperty("connected", "true" if view.connected else "false")
        repolish(self.conn_badge)

        self.showcase.apply(view)

        busy = time.monotonic() < self._tone_busy_until
        if busy:
            self.tone_btn.setText(tr("tone.playing"))
            self.tone_btn.setEnabled(False)
        else:
            self.tone_btn.setText(tr("tone.play"))
            self.tone_btn.setEnabled(view.tone_enabled)
        self.tone_btn.setToolTip(view.tone_hint)
        self.tone_hint.setText(view.tone_hint)

        self.details.apply(view)
        self.timeline.set_entries(list(reversed(self.model.history)))
        shown = min(len(self.model.history), EventTimeline.MAX_ROWS)
        self.ev_hint.setText(
            tr("section.events_count", shown) if shown else tr("section.events_empty")
        )
        self.ev_hint.setVisible(shown > 0)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._closing = True
        if self._poll_timer is not None:
            self._poll_timer.stop()
        monitor = self._monitor
        if monitor is not None and monitor.isRunning():
            monitor.stop()
            if not monitor.wait(1600):
                monitor.terminate()
                monitor.wait(300)
        super().closeEvent(event)
