"""Qt style sheet for the application."""

from __future__ import annotations

QSS = r"""
* {
    font-family: "Microsoft YaHei UI", "Segoe UI", "Microsoft YaHei", sans-serif;
    color: #101828;
}
QMainWindow, QWidget#Root {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #F5F8FC, stop:0.50 #F3F5FA, stop:1 #EBF1F9);
}
QScrollArea#ContentScroll {
    background: transparent;
    border: none;
}
QScrollArea#ContentScroll > QWidget > QWidget {
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 4px 2px 4px 0;
}
QScrollBar::handle:vertical {
    background: #D0D5DD;
    border-radius: 4px;
    min-height: 36px;
}
QScrollBar::handle:vertical:hover { background: #B4BCC8; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }

QFrame#Card {
    background: #FFFFFF;
    border: 1px solid #E4E7EC;
    border-radius: 18px;
}
QFrame#CodecPanel {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #F1F7FF, stop:0.52 #F4F6FF, stop:1 #F4F1FF);
    border: 1px solid #DCE6F9;
    border-radius: 16px;
}
QLabel#AppTitle {
    font-size: 21px;
    font-weight: 700;
    color: #101828;
}
QLabel#AppSubtitle {
    font-size: 12px;
    color: #667085;
}
QLabel#FooterText {
    font-size: 11px;
    color: #7C8799;
}
QLabel#SectionTitle {
    font-size: 14px;
    font-weight: 700;
    color: #101828;
}
QLabel#SectionHint {
    font-size: 11px;
    color: #98A2B3;
}
QLabel#DeviceCaption {
    font-size: 11px;
    font-weight: 600;
    color: #667085;
}
QLabel#DeviceName {
    font-size: 22px;
    font-weight: 700;
    color: #101828;
}
QLabel#DeviceSubline {
    font-size: 12px;
    color: #667085;
}
QLabel#ConnBadge {
    border-radius: 13px;
    padding: 5px 12px;
    font-size: 12px;
    font-weight: 600;
}
QLabel#ConnBadge[connected="true"] {
    background: #ECFDF3;
    color: #067647;
    border: 1px solid #ABEFC6;
}
QLabel#ConnBadge[connected="false"] {
    background: #F2F4F7;
    color: #475467;
    border: 1px solid #E4E7EC;
}
QLabel#CodecCaption {
    font-size: 11px;
    font-weight: 700;
    color: #5B6B85;
    letter-spacing: 1px;
}
QLabel#CodecValue {
    color: #0F172A;
}
QLabel#CodecValue[state="muted"] {
    color: #344054;
}
QLabel#CodecFull {
    font-size: 14px;
    color: #475467;
}
QLabel#CodecNote {
    font-size: 12px;
    color: #667085;
}
QLabel#ToneHint {
    font-size: 11px;
    color: #667085;
}
QLabel#EventTitle {
    font-size: 12px;
    font-weight: 600;
    color: #1D2939;
}
QLabel#EventSub {
    font-size: 11px;
    color: #667085;
}
QLabel#EventTime {
    font-family: "Consolas", "Microsoft YaHei UI", monospace;
    font-size: 11px;
    color: #98A2B3;
}
QLabel#EventEmpty {
    font-size: 12px;
    color: #98A2B3;
    padding: 18px 0px;
}
QLabel#DetailLabel {
    font-size: 12px;
    color: #667085;
}
QLabel#DetailValue {
    font-size: 12px;
    color: #1D2939;
}
QLabel#DetailValue[mono="true"] {
    font-family: "Consolas", "Microsoft YaHei UI", monospace;
    font-size: 11.5px;
}

QPushButton {
    outline: none;
}
QPushButton#RefreshButton, QPushButton#LangButton {
    background: #FFFFFF;
    border: 1px solid #D0D5DD;
    border-radius: 10px;
    padding: 0px 14px;
    min-height: 36px;
    font-size: 13px;
    font-weight: 600;
    color: #344054;
}
QPushButton#RefreshButton:hover, QPushButton#LangButton:hover {
    background: #F9FAFB;
    border-color: #BFC6D0;
}
QPushButton#RefreshButton:pressed, QPushButton#LangButton:pressed {
    background: #F2F4F7;
}
QPushButton#RefreshButton:disabled, QPushButton#LangButton:disabled {
    color: #98A2B3;
    background: #F9FAFB;
}
QPushButton[kind="primary"] {
    background: #2563EB;
    color: #FFFFFF;
    border: none;
    border-radius: 10px;
    padding: 0px 18px;
    min-height: 40px;
    font-size: 13px;
    font-weight: 600;
}
QPushButton[kind="primary"]:hover { background: #1D4ED8; }
QPushButton[kind="primary"]:pressed { background: #1E40AF; }
QPushButton[kind="primary"]:disabled {
    background: #EEF2F6;
    color: #98A2B3;
}
QPushButton[kind="bannerPrimary"] {
    background: #2563EB;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 0px 14px;
    min-height: 32px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton[kind="bannerPrimary"]:hover { background: #1D4ED8; }
QPushButton[kind="bannerError"] {
    background: #D92D20;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 0px 14px;
    min-height: 32px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton[kind="bannerError"]:hover { background: #B42318; }

QFrame#BannerAdmin {
    background: #FFFAEB;
    border: 1px solid #FEDF89;
    border-radius: 12px;
}
QFrame#BannerError {
    background: #FEF3F2;
    border: 1px solid #FECDCA;
    border-radius: 12px;
}
QFrame#BannerDemo {
    background: #EFF6FF;
    border: 1px solid #BFDBFE;
    border-radius: 12px;
}
QLabel#BannerTextAdmin { color: #93370D; font-size: 12px; }
QLabel#BannerTextError { color: #B42318; font-size: 12px; }
QLabel#BannerTextDemo { color: #1D4ED8; font-size: 12px; }
"""
