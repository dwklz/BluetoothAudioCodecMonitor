"""Vector-painted icons and branding for the interface."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

_BLUE = QColor("#2563EB")
_SKY = QColor("#0EA5E9")


def draw_rune(painter: QPainter, cx: float, cy: float, size: float,
              color: QColor, width: float | None = None) -> None:
    """Draw the Bluetooth rune centred at (cx, cy) with a given height."""

    scale = size / 24.0

    def p(x: float, y: float) -> QPointF:
        return QPointF(cx + (x - 12.0) * scale, cy + (y - 12.0) * scale)

    pen = QPen(color)
    pen.setWidthF(width if width is not None else max(1.3, size * 0.13))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    painter.drawLine(p(12, 2.2), p(12, 21.8))
    painter.drawLine(p(12, 2.2), p(18.4, 7.8))
    painter.drawLine(p(18.4, 7.8), p(5.6, 18.2))
    painter.drawLine(p(12, 21.8), p(18.4, 16.2))
    painter.drawLine(p(18.4, 16.2), p(5.6, 5.8))


def draw_logo(painter: QPainter, rect: QRectF, radius: float | None = None) -> None:
    """Draw the app mark: blue gradient tile with a white Bluetooth rune."""

    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    radius = rect.height() * 0.28 if radius is None else radius
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0.0, QColor("#2F6BFF"))
    gradient.setColorAt(0.55, QColor("#2563EB"))
    gradient.setColorAt(1.0, QColor("#0EA5E9"))
    painter.setPen(Qt.NoPen)
    painter.setBrush(gradient)
    painter.drawRoundedRect(rect, radius, radius)

    # Soft highlight in the top-left corner.
    highlight = QLinearGradient(rect.topLeft(), QPointF(rect.center()))
    highlight.setColorAt(0.0, QColor(255, 255, 255, 42))
    highlight.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(highlight)
    painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)

    cx = rect.center().x() + rect.width() * 0.03
    cy = rect.center().y()
    draw_rune(painter, cx, cy, rect.height() * 0.60, QColor("#FFFFFF"),
              max(1.4, rect.height() * 0.075))
    painter.restore()


def make_logo_pixmap(size: int) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    margin = max(1.0, size * 0.04)
    draw_logo(painter, QRectF(margin, margin, size - 2 * margin, size - 2 * margin))
    painter.end()
    return pixmap


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        icon.addPixmap(make_logo_pixmap(size))
    return icon


def _pixmap_from_painter(size: int, paint) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    paint(painter)
    painter.end()
    return pixmap


def refresh_icon(color: str = "#344054", size: int = 16) -> QIcon:
    def paint(p: QPainter) -> None:
        pen = QPen(QColor(color))
        pen.setWidthF(1.7)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        radius = size * 0.34
        center = QPointF(size / 2, size / 2)
        rect = QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2)
        p.drawArc(rect, 50 * 16, 280 * 16)
        # Arrow head near the top-right end of the arc.
        tip = QPointF(center.x() + radius * 0.05, center.y() - radius)
        p.drawLine(tip, QPointF(tip.x() - size * 0.17, tip.y() - size * 0.02))
        p.drawLine(tip, QPointF(tip.x() + size * 0.01, tip.y() + size * 0.17))

    return QIcon(_pixmap_from_painter(size, paint))


def play_icon(color: str = "#FFFFFF", size: int = 16) -> QIcon:
    def paint(p: QPainter) -> None:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        path = QPainterPath()
        path.moveTo(size * 0.32, size * 0.20)
        path.lineTo(size * 0.80, size * 0.50)
        path.lineTo(size * 0.32, size * 0.80)
        path.closeSubpath()
        p.drawPath(path)

    return QIcon(_pixmap_from_painter(size, paint))


def shield_icon(color: str = "#FFFFFF", size: int = 16) -> QIcon:
    def paint(p: QPainter) -> None:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        path = QPainterPath()
        path.moveTo(size * 0.50, size * 0.08)
        path.lineTo(size * 0.86, size * 0.22)
        path.lineTo(size * 0.86, size * 0.52)
        path.cubicTo(size * 0.86, size * 0.74, size * 0.68, size * 0.88, size * 0.50, size * 0.94)
        path.cubicTo(size * 0.32, size * 0.88, size * 0.14, size * 0.74, size * 0.14, size * 0.52)
        path.lineTo(size * 0.14, size * 0.22)
        path.closeSubpath()
        p.drawPath(path)

    return QIcon(_pixmap_from_painter(size, paint))


def info_icon(color: str = "#B54708", size: int = 18) -> QIcon:
    def paint(p: QPainter) -> None:
        pen = QPen(QColor(color))
        pen.setWidthF(1.5)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(1.5, 1.5, size - 3, size - 3))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(size / 2, size * 0.34), size * 0.055, size * 0.055)
        p.drawRoundedRect(QRectF(size * 0.44, size * 0.45, size * 0.12, size * 0.32), size * 0.05, size * 0.05)

    return QIcon(_pixmap_from_painter(size, paint))

