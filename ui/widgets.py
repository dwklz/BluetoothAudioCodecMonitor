"""Reusable widgets for the Bluetooth Audio Codec Monitor window."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.i18n import get_language, tr
from core.model import HistoryEntry, ViewState, clock_text
from .icons import draw_logo, draw_rune, info_icon, shield_icon


def repolish(*widgets: QWidget) -> None:
    for widget in widgets:
        style = widget.style()
        style.unpolish(widget)
        style.polish(widget)
        widget.update()


class Card(QFrame):
    def __init__(self, parent: QWidget | None = None, margins: tuple[int, int, int, int] = (22, 20, 22, 20),
                 spacing: int = 0) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(*margins)
        self.layout.setSpacing(spacing)


class AppLogo(QWidget):
    def __init__(self, size: int = 42, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self.setFixedSize(size, size)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        draw_logo(painter, QRectF(0, 0, self._size, self._size))
        painter.end()


class BluetoothBadge(QWidget):
    def __init__(self, size: int = 38, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self.setFixedSize(size, size)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(0, 0, self._size, self._size)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#EAF2FF"))
        painter.drawRoundedRect(rect, self._size * 0.30, self._size * 0.30)
        draw_rune(painter, self._size / 2, self._size / 2, self._size * 0.56, QColor("#2563EB"))
        painter.end()


class StatusPill(QWidget):
    _TONES = {
        "ok": ("#ECFDF3", "#ABEFC6", "#067647", "#12B76A"),
        "warn": ("#FFFAEB", "#FEDF89", "#B54708", "#F79009"),
        "error": ("#FEF3F2", "#FECDCA", "#B42318", "#F04438"),
        "idle": ("#F2F4F7", "#E4E7EC", "#475467", "#98A2B3"),
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tone = "idle"
        self._text = tr("pill.idle")
        self._phase = 0.0
        self.setFixedHeight(32)
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)
        self.set_state("idle", self._text)

    def _tick(self) -> None:
        self._phase += 0.11
        self.update()

    def set_state(self, tone: str, text: str) -> None:
        self._tone = tone if tone in self._TONES else "idle"
        self._text = text
        if self._tone == "ok":
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
        self.setFixedWidth(self.sizeHint().width())
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        font = QFont("Microsoft YaHei UI")
        font.setPixelSize(12)
        font.setWeight(QFont.DemiBold)
        width = QFontMetrics(font).horizontalAdvance(self._text)
        return QSize(16 + 8 + 7 + width + 16, 32)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        bg, border, text_color, dot_color = self._TONES[self._tone]
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        painter.setPen(QPen(QColor(border), 1.0))
        painter.setBrush(QColor(bg))
        painter.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)

        alpha = 1.0
        if self._tone == "ok":
            alpha = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(self._phase))
            glow = QColor(dot_color)
            glow.setAlpha(int(40 * alpha))
            painter.setPen(Qt.NoPen)
            painter.setBrush(glow)
            painter.drawEllipse(QPointF(20.0, self.height() / 2), 7.0, 7.0)
        dot = QColor(dot_color)
        dot.setAlpha(int(255 * alpha))
        painter.setPen(Qt.NoPen)
        painter.setBrush(dot)
        painter.drawEllipse(QPointF(20.0, self.height() / 2), 4.0, 4.0)

        font = QFont("Microsoft YaHei UI")
        font.setPixelSize(12)
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(text_color))
        text_rect = QRectF(31.0, 0.0, self.width() - 31.0 - 12.0, self.height())
        painter.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, self._text)
        painter.end()


class CodecBadge(QWidget):
    def __init__(self, size: int = 100, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self._live = False
        self.setFixedSize(size, size)

    def set_live(self, live: bool) -> None:
        if live != self._live:
            self._live = live
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        size = self._size
        center = QPointF(size / 2, size / 2)
        outer_radius = size / 2 - 2

        ring_pen = QPen(QColor("#BFD3F7" if self._live else "#DCE3EE"))
        ring_pen.setWidthF(1.2)
        painter.setPen(ring_pen)
        painter.setBrush(QColor(255, 255, 255, 150 if self._live else 90))
        painter.drawEllipse(center, outer_radius, outer_radius)

        disc_radius = size * 0.40
        if self._live:
            gradient = QLinearGradient(QPointF(size * 0.22, size * 0.16), QPointF(size * 0.80, size * 0.88))
            gradient.setColorAt(0.0, QColor("#3B82F6"))
            gradient.setColorAt(0.55, QColor("#2563EB"))
            gradient.setColorAt(1.0, QColor("#0EA5E9"))
            painter.setPen(Qt.NoPen)
            painter.setBrush(gradient)
        else:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#E8EEF8"))
        painter.drawEllipse(center, disc_radius, disc_radius)

        if self._live:
            painter.setPen(QPen(QColor(255, 255, 255, 45), 1.0))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(center, disc_radius - 5, disc_radius - 5)

        main_font = QFont("Segoe UI")
        main_font.setPixelSize(17)
        main_font.setWeight(QFont.Bold)
        painter.setFont(main_font)
        painter.setPen(QColor("#FFFFFF" if self._live else "#5B6B85"))
        painter.drawText(QRectF(0, size * 0.30, size, size * 0.24), Qt.AlignHCenter | Qt.AlignVCenter, "A2DP")

        small_font = QFont("Segoe UI")
        small_font.setPixelSize(8)
        small_font.setWeight(QFont.DemiBold)
        small_font.setLetterSpacing(QFont.AbsoluteSpacing, 1.4)
        painter.setFont(small_font)
        small_pen = QColor("#DBEAFE" if self._live else "#7C8BA1")
        painter.setPen(small_pen)
        painter.drawText(QRectF(0, size * 0.53, size, size * 0.14), Qt.AlignHCenter | Qt.AlignVCenter, "CLASSIC")

        dot_center = QPointF(size * 0.79, size * 0.79)
        if self._live:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawEllipse(dot_center, 9.5, 9.5)
            painter.setBrush(QColor("#12B76A"))
            painter.drawEllipse(dot_center, 6.5, 6.5)
        else:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawEllipse(dot_center, 8.5, 8.5)
            painter.setBrush(QColor("#CBD5E1"))
            painter.drawEllipse(dot_center, 5.5, 5.5)
        painter.end()


class CodecShowcase(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("CodecPanel")
        self.setMinimumHeight(190)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(24, 18, 22, 18)
        layout.setSpacing(14)

        left = QVBoxLayout()
        left.setSpacing(0)
        self.caption = QLabel(tr("codec.caption_state"))
        self.caption.setObjectName("CodecCaption")
        self.value = QLabel(tr("no_device.codec_text"))
        self.value.setObjectName("CodecValue")
        self.full = QLabel("")
        self.full.setObjectName("CodecFull")
        self.full.setWordWrap(True)
        self.note = QLabel("")
        self.note.setObjectName("CodecNote")
        self.note.setWordWrap(True)
        left.addStretch(1)
        left.addWidget(self.caption)
        left.addSpacing(4)
        left.addWidget(self.value)
        left.addSpacing(4)
        left.addWidget(self.full)
        left.addSpacing(8)
        left.addWidget(self.note)
        left.addStretch(1)

        layout.addLayout(left, 1)
        self.badge = CodecBadge(100)
        layout.addWidget(self.badge, 0, Qt.AlignVCenter)

    def apply(self, view: ViewState) -> None:
        self.caption.setText(view.caption)
        self.value.setText(view.codec_text)
        self.full.setText(view.codec_full)
        self.note.setText(view.codec_note)
        self.value.setProperty("state", "live" if view.codec_live else "muted")
        repolish(self.value)

        if view.codec_live:
            length = len(view.codec_text)
            if length <= 5:
                px = 58
            elif length <= 8:
                px = 48
            elif length <= 12:
                px = 38
            else:
                px = 31
            font = QFont("Segoe UI")
            font.setPixelSize(px)
            font.setWeight(QFont.Bold)
        else:
            px = 30 if len(view.codec_text) <= 6 else 26
            font = QFont("Microsoft YaHei UI")
            font.setPixelSize(px)
            font.setWeight(QFont.DemiBold)
        self.value.setFont(font)
        self.full.setVisible(bool(view.codec_full))
        self.note.setVisible(bool(view.codec_note))
        self.badge.set_live(view.codec_live)


class Banner(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 9, 12, 9)
        layout.setSpacing(10)
        self.icon = QLabel()
        self.icon.setFixedSize(18, 18)
        self.icon.setAlignment(Qt.AlignCenter)
        self.text = QLabel("")
        self.text.setWordWrap(True)
        self.button = QPushButton(tr("banner.enable"))
        self.button.setCursor(Qt.PointingHandCursor)
        self.button.setIconSize(QSize(14, 14))
        layout.addWidget(self.icon, 0, Qt.AlignVCenter)
        layout.addWidget(self.text, 1, Qt.AlignVCenter)
        layout.addWidget(self.button, 0, Qt.AlignVCenter)
        self.hide()

    def apply(self, view: ViewState) -> None:
        kind = view.banner_kind
        if not kind:
            self.hide()
            return
        if kind == "admin":
            self.setObjectName("BannerAdmin")
            self.text.setObjectName("BannerTextAdmin")
            self.icon.setPixmap(info_icon("#B54708").pixmap(18, 18))
            self.button.setProperty("kind", "bannerPrimary")
            self.button.setText(tr("banner.enable"))
            self.button.setIcon(shield_icon("#FFFFFF", 14).pixmap(14, 14))
        elif kind == "demo":
            self.setObjectName("BannerDemo")
            self.text.setObjectName("BannerTextDemo")
            self.icon.setPixmap(info_icon("#1D4ED8").pixmap(18, 18))
            self.button.setText(tr("banner.enable"))
            self.button.hide()
        else:
            self.setObjectName("BannerError")
            self.text.setObjectName("BannerTextError")
            self.icon.setPixmap(info_icon("#B42318").pixmap(18, 18))
            self.button.setProperty("kind", "bannerError")
            self.button.setText(tr("banner.retry"))
            self.button.setIcon(info_icon("#FFFFFF").pixmap(14, 14))
        if kind != "demo":
            self.button.show()
        self.text.setText(view.banner_text)
        repolish(self, self.text, self.button)
        self.show()


class EventRow(QWidget):
    _COLORS = {
        "codec": "#2563EB",
        "switch": "#7C3AED",
        "connect": "#12B76A",
        "disconnect": "#98A2B3",
        "info": "#0EA5E9",
        "warning": "#F79009",
        "tone": "#6366F1",
    }

    def __init__(self, entry: HistoryEntry, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(9)

        dot_wrap = QWidget()
        dot_wrap.setFixedWidth(9)
        dot_layout = QVBoxLayout(dot_wrap)
        dot_layout.setContentsMargins(0, 6, 0, 0)
        dot_layout.setSpacing(0)
        dot = QLabel()
        dot.setFixedSize(8, 8)
        color = self._COLORS.get(entry.kind, "#98A2B3")
        dot.setStyleSheet(f"background: {color}; border-radius: 4px;")
        dot_layout.addWidget(dot)
        dot_layout.addStretch(1)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(1)
        title = QLabel(entry.title)
        title.setObjectName("EventTitle")
        title.setWordWrap(True)
        subtitle = QLabel(entry.subtitle)
        subtitle.setObjectName("EventSub")
        subtitle.setWordWrap(True)
        subtitle.setVisible(bool(entry.subtitle))
        text_col.addWidget(title)
        text_col.addWidget(subtitle)

        time_label = QLabel(clock_text(entry.timestamp))
        time_label.setObjectName("EventTime")
        time_label.setAlignment(Qt.AlignTop | Qt.AlignRight)

        layout.addWidget(dot_wrap, 0, Qt.AlignTop)
        layout.addLayout(text_col, 1)
        layout.addWidget(time_label, 0, Qt.AlignTop)


class EventTimeline(QWidget):
    MAX_ROWS = 4

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(11)
        self._signature: tuple = ()

    def _clear(self) -> None:
        while self._layout.count():
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def set_entries(self, entries: list[HistoryEntry]) -> None:
        signature = (
            get_language(),
            tuple((e.timestamp, e.kind, e.title, e.subtitle) for e in entries),
        )
        if signature == self._signature:
            return
        self._signature = signature
        self._clear()
        if not entries:
            empty = QLabel(tr("section.events_empty"))
            empty.setObjectName("EventEmpty")
            empty.setAlignment(Qt.AlignCenter)
            self._layout.addWidget(empty)
            return
        for entry in entries[: self.MAX_ROWS]:
            self._layout.addWidget(EventRow(entry))


class TechnicalDetails(QWidget):
    ROWS = (
        ("transport_text", "detail.transport", False),
        ("codec_params_text", "detail.params", False),
        ("raw_standard", "detail.raw_standard", True),
        ("raw_vendor", "detail.raw_vendor", True),
        ("raw_vendor_codec", "detail.raw_vendor_codec", True),
        ("capture_source", "detail.capture_source", False),
        ("capture_time", "detail.capture_time", True),
        ("etw_status", "detail.etw_status", False),
        ("event_counter", "detail.event_counter", False),
        ("default_output_text", "detail.default_output", False),
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(7)
        grid.setColumnMinimumWidth(0, 132)
        grid.setColumnStretch(1, 1)
        self._labels: dict[str, QLabel] = {}
        self._values: dict[str, QLabel] = {}
        for row, (key, label_key, mono) in enumerate(self.ROWS):
            label = QLabel(tr(label_key))
            label.setObjectName("DetailLabel")
            label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
            value = QLabel("—")
            value.setObjectName("DetailValue")
            value.setProperty("mono", "true" if mono else "false")
            value.setWordWrap(True)
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            value.setAlignment(Qt.AlignLeft | Qt.AlignTop)
            grid.addWidget(label, row, 0)
            grid.addWidget(value, row, 1)
            self._labels[key] = label
            self._values[key] = value

    def apply(self, view: ViewState) -> None:
        for key, label_key, _ in self.ROWS:
            self._labels[key].setText(tr(label_key))
            text = str(getattr(view, key))
            label = self._values[key]
            label.setText(text)
            label.setToolTip(text)
            # Rows that do not apply in the current state (for example vendor
            # IDs for a standard codec, or capture time before any capture)
            # are hidden instead of repeating a meaningless dash.
            visible = text not in ("", "—")
            self._labels[key].setVisible(visible)
            label.setVisible(visible)
