"""Bilingual (Simplified Chinese / English) text resources.

The interface language is a single process-wide setting because every layer
that produces user-visible text (models, history entries, codec descriptions,
AltA2DP parameter summaries and Qt widgets) reads from this table.  Changing
the language calls :func:`set_language`; widgets then re-render their text via
their own ``retranslate``/``apply`` methods.

Deferred messages
-----------------
Some texts are created long before they are displayed (history entries,
monitor status messages, pending notices).  They are stored as deferred tokens
produced by :func:`deferred` and resolved with :func:`localize` at render
time, so switching the language also updates existing history entries.  Plain
strings are accepted everywhere and pass through unchanged (used for raw
device names and technical error details).
"""

from __future__ import annotations

import ctypes
import json
import os
from typing import Any

LANGUAGES = ("zh", "en")
DEFAULT_LANGUAGE = "zh"

_DEFERRED_MARK = "\x1e"
_DEFERRED_SEPARATOR = "\x1f"

# key -> (Simplified Chinese, English)
_TEXT: dict[str, tuple[str, str]] = {
    # ---------------------------------------------------------------- app
    "app.title": ("蓝牙音频编解码监视器", "Bluetooth Audio Codec Monitor"),
    "app.subtitle": (
        "实时查看已连接蓝牙音频设备的 A2DP 编解码器与连接状态",
        "Live A2DP codec and connection status for Bluetooth audio devices",
    ),
    "lang.button": ("EN", "中文"),
    "lang.tooltip": ("切换到英文界面", "Switch to Chinese interface"),
    "header.device": ("音频设备", "AUDIO DEVICE"),
    "header.refresh": ("刷新", "Refresh"),
    "header.refreshed": ("已刷新", "Refreshed"),
    "header.refresh_tooltip": (
        "立即重新扫描蓝牙音频设备、默认输出与连接状态",
        "Rescan Bluetooth audio devices, default output and connection state now",
    ),
    "section.events": ("最近事件", "Recent events"),
    "section.events_count": ("最新 {0} 条", "Latest {0}"),
    "section.events_empty": ("暂无事件", "No events yet"),
    "section.details": ("技术详情", "Technical details"),
    "section.details_hint": ("本机读取", "Read locally"),
    "footer.privacy": (
        "检测在本机完成 · 不录音 · 不修改系统设置 · 不联网",
        "Runs locally · No recording · No system changes · No network",
    ),
    "footer.scope": (
        "仅支持经典蓝牙 A2DP · v{0}",
        "Bluetooth Classic A2DP only · v{0}",
    ),
    "tone.play": ("播放测试音", "Play test tone"),
    "tone.playing": ("正在播放测试音…", "Playing test tone…"),
    "banner.enable": ("启用实时监控", "Enable live monitoring"),
    "banner.retry": ("重试监控", "Retry monitoring"),
    # -------------------------------------------------------------- status
    "status.starting": ("正在启动", "Starting"),
    "status.listening": ("监听中（管理员权限）", "Listening (administrator)"),
    "status.need_admin": ("未启用（需要管理员权限）", "Off (administrator required)"),
    "status.stopped": ("已停止", "Stopped"),
    "status.unavailable": ("组件不可用", "Component unavailable"),
    "pill.demo": ("持续监控中（演示）", "Live monitoring (demo)"),
    "pill.alt": ("AltA2DP 驱动监控中", "AltA2DP driver monitoring"),
    "pill.live": ("持续监控中", "Live monitoring"),
    "pill.starting": ("正在启动监控", "Starting monitor"),
    "pill.error": ("监控不可用", "Monitoring unavailable"),
    "pill.stopped": ("监控已停止", "Monitoring stopped"),
    "pill.idle": ("未启用实时监控", "Live monitoring off"),
    "banner.demo": (
        "演示预览模式：界面中的设备与编解码器为示例数据，并非真实读数。",
        "Demo preview: devices and codecs shown are sample data, not real readings.",
    ),
    "banner.admin": (
        "实时编解码监控尚未启用：读取 A2DP 编解码器需要管理员权限订阅 Windows 蓝牙事件。",
        "Live codec monitoring is off: reading A2DP codecs requires administrator "
        "rights to subscribe to Windows Bluetooth events.",
    ),
    "banner.error_fallback": (
        "实时监控未运行，编解码器信息不可用。",
        "Live monitoring is not running; codec information is unavailable.",
    ),
    # -------------------------------------------------------------- device
    "device.current_default": ("当前默认输出", "Default output"),
    "device.extra_connected": ("另有 {0} 台已连接", "{0} more connected"),
    "device.connected": ("已连接", "Connected"),
    "device.disconnected": ("未连接", "Not connected"),
    "device.none": ("未发现蓝牙音频设备", "No Bluetooth audio device found"),
    "device.paired_prefix": ("已配对未连接：{0}{1}", "Paired, not connected: {0}{1}"),
    "device.paired_more": (" 等 {0} 台", " and {0} more"),
    "device.paired_empty": (
        "尚未发现已配对的蓝牙音频设备",
        "No paired Bluetooth audio devices found",
    ),
    "device.list_separator": ("、", ", "),
    "device.unknown": ("未知蓝牙音频设备", "Unknown Bluetooth audio device"),
    "default.unknown_output": ("未知输出设备", "Unknown output device"),
    "kind.a2dp": ("经典蓝牙 A2DP", "Bluetooth Classic A2DP"),
    "kind.hfp": ("免提通话（HFP）", "Hands-Free (HFP)"),
    "kind.le_audio": ("蓝牙 LE Audio", "Bluetooth LE Audio"),
    "kind.bt_other": ("其他蓝牙音频", "Other Bluetooth audio"),
    "kind.other": ("非蓝牙音频", "Non-Bluetooth audio"),
    "kind.bluetooth_audio": ("蓝牙音频", "Bluetooth audio"),
    # ------------------------------------------------------------- codec
    "codec.caption_live": ("当前编解码器", "Current codec"),
    "codec.caption_state": ("当前状态", "Current status"),
    "codec.unknown": ("未知编解码器", "Unknown codec"),
    "codec.unknown_standard": (
        "未收录的标准 Codec ID 0x{0:02X}",
        "Unlisted standard Codec ID 0x{0:02X}",
    ),
    "codec.unknown_vendor": (
        "未收录的厂商编解码器（Vendor 0x{0:08X} · Codec 0x{1:04X}）",
        "Unlisted vendor codec (Vendor 0x{0:08X} · Codec 0x{1:04X})",
    ),
    "codec.full.sbc": ("Subband Codec（子带编码）", "Subband Codec"),
    "codec.full.mp3": ("MPEG-1/2 Audio（MP3）", "MPEG-1/2 Audio (MP3)"),
    "codec.full.aac": (
        "MPEG-2/4 AAC（高级音频编码）",
        "MPEG-2/4 AAC (Advanced Audio Coding)",
    ),
    "codec.full.usac": ("MPEG-D USAC", "MPEG-D USAC"),
    "codec.full.atrac": ("ATRAC 系列", "ATRAC family"),
    "raw.vendor_custom": ("0xFF（厂商自定义）", "0xFF (vendor-specific)"),
    # ------------------------------------------------------------ sources
    "source.stream_summary": ("A2DP 流摘要", "A2DP stream summary"),
    "source.config_stream": ("配置 + 流启动", "Config + stream start"),
    "source.alt_driver": ("AltA2DP 驱动状态", "AltA2DP driver state"),
    "codec.note_read_alt": (
        "最近读取 {0} · 来源：{1}",
        "Last read {0} · Source: {1}",
    ),
    "codec.note_captured": (
        "最近捕获 {0} · 来源：{1}",
        "Last captured {0} · Source: {1}",
    ),
    "transport.a2dp_active": (
        "A2DP · 经典蓝牙 · 立体声输出",
        "A2DP · Bluetooth Classic · Stereo output",
    ),
    "transport.a2dp_wait_stream": (
        "A2DP · 等待编解码器事件",
        "A2DP · Waiting for codec event",
    ),
    "transport.a2dp_wait_alt": (
        "A2DP · 等待 AltA2DP 驱动打开音频流",
        "A2DP · Waiting for AltA2DP driver to open the stream",
    ),
    "transport.a2dp_connected": ("A2DP · 设备已连接", "A2DP · Device connected"),
    "transport.non_a2dp": ("非 A2DP · {0}", "Not A2DP · {0}"),
    # -------------------------------------------------------- view states
    "waiting.codec_text": ("等待音频流", "Waiting for audio stream"),
    "waiting.alt_full": (
        "AltA2DP 驱动已接管该设备；播放音频并打开 A2DP 流后自动显示当前编解码器",
        "The AltA2DP driver manages this device; the active codec appears once "
        "audio plays and the A2DP stream opens",
    ),
    "waiting.alt_note": (
        "AltA2DP 驱动尚未提供可用的编解码器状态",
        "The AltA2DP driver has not reported a usable codec state yet",
    ),
    "waiting.full": (
        "播放音频后暂停/停止，或点击下方“播放测试音”，系统上报编解码器摘要后即显示",
        'Play audio and pause/stop, or click "Play test tone" below; the codec '
        "appears once Windows reports the stream summary",
    ),
    "waiting.note": (
        "尚未捕获到该设备的 A2DP 编解码器事件",
        "No A2DP codec event has been captured for this device yet",
    ),
    "waiting.note_relevant": (
        "已收到 {0} 条相关事件，尚未确认正在运行的编解码器",
        "Received {0} related event(s) but the active codec is not confirmed yet",
    ),
    "waiting.note_unparsed": (
        "已收到 {0} 条蓝牙事件，但无法解析编解码器字段",
        "Received {0} Bluetooth event(s) but the codec fields could not be parsed",
    ),
    "admin.codec_text": ("未启用监控", "Monitoring off"),
    "admin.codec_full": (
        "实时编解码检测需要管理员权限",
        "Administrator rights are required for live codec detection",
    ),
    "admin.codec_note": (
        "点击上方“启用实时监控”，或在管理员权限下重新启动本工具",
        'Click "Enable live monitoring" above, or restart this tool as administrator',
    ),
    "starting.codec_text": ("正在启动监控", "Starting monitor"),
    "starting.codec_full": (
        "正在订阅 Windows 蓝牙 A2DP 事件…",
        "Subscribing to Windows Bluetooth A2DP events…",
    ),
    "starting.codec_note": ("设备已连接", "Device connected"),
    "error.codec_text": ("监控不可用", "Monitoring unavailable"),
    "error.codec_full_fallback": (
        "无法启动 A2DP 事件监听",
        "Unable to start A2DP event monitoring",
    ),
    "error.codec_note": (
        "设备已连接，但编解码器事件监听未运行",
        "The device is connected, but codec event monitoring is not running",
    ),
    "non_a2dp.codec_text": ("不支持检测", "Not supported"),
    "non_a2dp.codec_full": (
        "当前连接为{0}，不是经典蓝牙 A2DP 播放",
        "Current connection is {0}, not Bluetooth Classic A2DP playback",
    ),
    "non_a2dp.codec_note": (
        "本工具仅支持经典蓝牙 A2DP 编解码器",
        "This tool only supports Bluetooth Classic A2DP codecs",
    ),
    "no_device.codec_text": ("未连接", "Not connected"),
    "no_device.codec_full": (
        "请连接蓝牙耳机或音箱",
        "Connect a Bluetooth headset or speaker",
    ),
    "no_device.codec_note": (
        "连接并在电脑上播放音频后，将自动显示当前 A2DP 编解码器",
        "The active A2DP codec appears automatically after connecting and playing audio",
    ),
    # ------------------------------------------------------------- details
    "etw.not_used_alt": (
        "未使用 ETW（AltA2DP 驱动）",
        "ETW not used (AltA2DP driver)",
    ),
    "etw.unavailable": ("不可用：{0}", "Unavailable: {0}"),
    "etw.start_failed": ("启动失败", "start failed"),
    "etw.component_unavailable": ("组件不可用：{0}", "Component unavailable: {0}"),
    "etw.component_missing": ("缺少 ETW 组件", "ETW component missing"),
    "events.count_relevant": ("{0} 条 A2DP 事件", "{0} A2DP events"),
    "events.count_unparsed": ("，{0} 条无法解析", ", {0} unparsed"),
    "default.unavailable": ("无法获取", "Unavailable"),
    "default.a2dp": ("{0} · 蓝牙 A2DP", "{0} · Bluetooth A2DP"),
    "default.other": ("{0} · 非蓝牙 A2DP", "{0} · Not Bluetooth A2DP"),
    "detail.transport": ("传输协议", "Transport"),
    "detail.params": ("编解码参数", "Codec parameters"),
    "detail.raw_standard": ("标准 Codec ID", "Standard Codec ID"),
    "detail.raw_vendor": ("Vendor ID", "Vendor ID"),
    "detail.raw_vendor_codec": ("Vendor Codec ID", "Vendor Codec ID"),
    "detail.capture_source": ("捕获来源", "Capture source"),
    "detail.capture_time": ("最近捕获时间", "Last captured"),
    "detail.etw_status": ("ETW 状态", "ETW status"),
    "detail.event_counter": ("A2DP 事件计数", "A2DP event count"),
    "detail.default_output": ("默认输出设备", "Default output"),
    # --------------------------------------------------------------- tone
    "tone.hint_not_a2dp": (
        "当前连接不是经典蓝牙 A2DP，测试音无法触发 A2DP 协商",
        "The current connection is not Bluetooth Classic A2DP; the test tone "
        "cannot trigger A2DP negotiation",
    ),
    "tone.hint_no_device": (
        "连接蓝牙音频设备后，可用测试音触发 A2DP 协商",
        "Connect a Bluetooth audio device to use the test tone for A2DP negotiation",
    ),
    "tone.hint_alt": (
        "当前由 AltA2DP 驱动管理，编解码器状态自动刷新，无需播放测试音",
        "Managed by the AltA2DP driver; codec state refreshes automatically, "
        "no test tone needed",
    ),
    "tone.hint_need_admin": (
        "启用实时监控后，可用测试音触发 A2DP 协商",
        "Enable live monitoring to use the test tone for A2DP negotiation",
    ),
    "tone.hint_monitor_not_running": (
        "实时监控运行后，可用测试音触发 A2DP 协商",
        "Live monitoring must be running to use the test tone for A2DP negotiation",
    ),
    "tone.hint_default_not_bt": (
        "当前默认输出不是蓝牙 A2DP 设备；请先在系统声音设置中把耳机设为默认输出",
        "The default output is not a Bluetooth A2DP device; set the headset as "
        "the default output in Windows sound settings first",
    ),
    "tone.hint_ready": (
        "通过默认输出“{0}”播放约 0.8 秒轻音，用于触发 A2DP 协商",
        'Plays a ~0.8 s soft tone through the default output "{0}" to trigger '
        "A2DP negotiation",
    ),
    "tone.history_played": ("已播放测试音", "Test tone played"),
    "tone.history_played_sub": (
        "通过默认输出触发 A2DP 编解码器协商",
        "Playing through the default output to trigger A2DP codec negotiation",
    ),
    "tone.history_failed": ("无法播放测试音", "Could not play the test tone"),
    "tone.history_failed_sub": (
        "系统音频输出不可用",
        "System audio output is unavailable",
    ),
    "tone.history_not_captured": (
        "测试音未触发可解析的 A2DP 事件",
        "The test tone did not trigger a parsable A2DP event",
    ),
    "tone.history_not_captured_sub": (
        "请确认耳机已设为默认输出并正在播放声音；也可能是蓝牙驱动未上报 ETW 事件",
        "Make sure the headset is the default output and audio is playing; the "
        "Bluetooth driver may also not report ETW events",
    ),
    "notice.tone_not_captured": (
        "已播放测试音，但尚未捕获到编解码器事件；可播放音乐后重试",
        "Test tone played, but no codec event was captured yet; play music and try again",
    ),
    "notice.config_pending": (
        "已协商新的编解码器配置，等待音频流启动确认…",
        "New codec configuration negotiated; waiting for the audio stream to start…",
    ),
    "notice.config_failed": (
        "编解码器配置未成功，继续等待下一次协商…",
        "Codec configuration did not succeed; waiting for the next negotiation…",
    ),
    # ------------------------------------------------------------ history
    "history.monitor_started": ("实时监控已启动", "Live monitoring started"),
    "history.monitor_started_sub": (
        "正在监听 Windows 蓝牙 A2DP 事件",
        "Listening for Windows Bluetooth A2DP events",
    ),
    "history.monitor_unavailable": ("实时监控不可用", "Live monitoring unavailable"),
    "history.monitor_error_default": (
        "A2DP 事件监听未能启动",
        "A2DP event monitoring could not start",
    ),
    "history.monitor_component_unavailable": (
        "实时监控组件不可用",
        "Live monitoring component unavailable",
    ),
    "history.monitor_component_default": ("缺少 ETW 组件", "Missing ETW component"),
    "history.monitor_stopped": ("实时监控已停止", "Live monitoring stopped"),
    "history.monitor_stopped_sub": (
        "设备连接状态仍会继续刷新",
        "Device connection state keeps refreshing",
    ),
    "history.disconnected": ("{0} 已断开", "{0} disconnected"),
    "history.disconnected_sub": (
        "已清除该设备的编解码器读数",
        "Cleared the codec reading for this device",
    ),
    "history.connected": ("{0} 已连接", "{0} connected"),
    "history.connected_sub": (
        "播放音频后自动识别 A2DP 编解码器",
        "A2DP codec is detected automatically once audio plays",
    ),
    "history.connected_linked": (
        "已关联最近的编解码器事件",
        "Linked to the most recent codec event",
    ),
    "history.codec_detected": ("检测到编解码器 {0}", "Codec detected: {0}"),
    "history.codec_switched": (
        "编解码器已切换：{0} → {1}",
        "Codec switched: {0} → {1}",
    ),
    "history.codec_vendor_sub": (
        "{0} · Vendor {1} · Codec {2}",
        "{0} · Vendor {1} · Codec {2}",
    ),
    "history.codec_standard_sub": (
        "{0} · 标准 Codec ID {1}",
        "{0} · Standard Codec ID {1}",
    ),
    "history.device_monitor_started": ("设备监测已启动", "Device monitoring started"),
    "history.device_monitor_started_sub": (
        "实时编解码监控未启用：需要管理员权限",
        "Live codec monitoring is off: administrator rights required",
    ),
    "history.alt_detected": ("已检测到 AltA2DP 驱动", "AltA2DP driver detected"),
    "history.alt_detected_sub": (
        "编解码器状态将从 AltA2DP 驱动自动读取，无需管理员权限",
        "Codec state is read from the AltA2DP driver automatically; no "
        "administrator rights needed",
    ),
    "history.non_a2dp_detected": (
        "检测到非 A2DP 蓝牙音频连接",
        "Non-A2DP Bluetooth audio connection detected",
    ),
    "history.non_a2dp_detected_sub": (
        "免提通话（HFP）不在检测范围内",
        "Hands-Free (HFP) is outside the detection scope",
    ),
    "history.demo_waiting_sub": (
        "正在等待蓝牙 A2DP 设备连接",
        "Waiting for a Bluetooth A2DP device to connect",
    ),
    "demo.monitor_error": (
        "无法启动 A2DP 事件监听：测试错误",
        "Unable to start A2DP event monitoring: test error",
    ),
    # ----------------------------------------------------- monitor state
    "monitor.need_admin": (
        "订阅蓝牙 A2DP ETW 事件需要管理员权限",
        "Subscribing to Bluetooth A2DP ETW events requires administrator rights",
    ),
    "monitor.listening": (
        "正在监听 Windows 蓝牙 A2DP 事件",
        "Listening for Windows Bluetooth A2DP events",
    ),
    "monitor.stopped": ("实时监控已停止", "Live monitoring stopped"),
    "monitor.error_capture_ended": (
        "A2DP 事件监听已中断（ETW 会话结束）",
        "A2DP event monitoring stopped (ETW session ended)",
    ),
    "monitor.error_interrupted": (
        "A2DP 事件监听中断：{0}",
        "A2DP event monitoring interrupted: {0}",
    ),
    "monitor.error_start": (
        "无法启动 A2DP 事件监听：{0}",
        "Unable to start A2DP event monitoring: {0}",
    ),
    "monitor.starting": (
        "正在启动 A2DP 事件监听",
        "Starting A2DP event monitoring",
    ),
    "monitor.worker_finished": (
        "A2DP 事件监听线程已结束",
        "A2DP event monitoring thread finished",
    ),
    # --------------------------------------------------------- alt params
    "param.stereo": ("立体声", "Stereo"),
    "param.bits_24": ("24 位", "24-bit"),
    # --------------------------------------------------------------- misc
    "dialog.elevation_cancelled_title": (
        "未获得管理员权限",
        "Administrator rights not granted",
    ),
    "dialog.elevation_cancelled_text": (
        "已取消管理员授权，实时编解码监控仍未启用。\n仍可查看蓝牙音频设备的连接与配对状态。",
        "Elevation was cancelled, so live codec monitoring is still off.\n"
        "You can still view Bluetooth audio connection and pairing state.",
    ),
    "native.start_failed": ("无法启动 ETW 会话", "Failed to start the ETW session"),
}

_language = DEFAULT_LANGUAGE


def tr(key: str, *args: Any, **kwargs: Any) -> str:
    """Return the UI text for ``key`` in the active language."""

    entry = _TEXT.get(key)
    if entry is None:
        return key
    template = entry[0] if _language == "zh" else entry[1]
    if args or kwargs:
        return template.format(*args, **kwargs)
    return template


def deferred(key: str, *args: Any) -> str:
    """Create a token that is translated on display in the active language."""

    if not args:
        return f"{_DEFERRED_MARK}{key}{_DEFERRED_MARK}"
    encoded = _DEFERRED_SEPARATOR.join(str(arg) for arg in args)
    return f"{_DEFERRED_MARK}{key}{_DEFERRED_MARK}{encoded}"


def localize(value: str) -> str:
    """Resolve a deferred token; plain strings are returned unchanged."""

    if not value or not value.startswith(_DEFERRED_MARK):
        return value
    key, _, encoded = value[1:].partition(_DEFERRED_MARK)
    if key not in _TEXT:
        return value
    if not encoded:
        return tr(key)
    return tr(key, *encoded.split(_DEFERRED_SEPARATOR))


def get_language() -> str:
    return _language


def set_language(language: str) -> str:
    """Set the active language ('zh' or 'en'); unknown values fall back."""

    global _language
    normalized = str(language or "").strip().lower()
    _language = normalized if normalized in LANGUAGES else DEFAULT_LANGUAGE
    return _language


def detect_system_language() -> str:
    """Return 'zh' for Chinese Windows UI languages, otherwise 'en'."""

    try:
        lang_id = int(ctypes.windll.kernel32.GetUserDefaultUILanguage())
        if (lang_id & 0x3FF) == 0x04:
            return "zh"
        return "en"
    except Exception:
        pass
    try:
        import locale

        code = locale.getlocale()[0] or ""
        return "zh" if code.lower().startswith("zh") else "en"
    except Exception:
        return "en"


def config_dir() -> str:
    """Directory for user settings and logs (overridable for tests)."""

    override = os.environ.get("BTAC_CONFIG_DIR")
    if override:
        return override
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "BluetoothAudioCodecMonitor")


def _settings_path() -> str:
    return os.path.join(config_dir(), "settings.json")


def load_saved_language() -> str | None:
    try:
        with open(_settings_path(), encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    if isinstance(data, dict):
        language = str(data.get("language", "")).strip().lower()
        if language in LANGUAGES:
            return language
    return None


def save_language(language: str) -> bool:
    if language not in LANGUAGES:
        return False
    path = _settings_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"language": language}, handle)
        return True
    except OSError:
        return False


def init_language(cli_language: str | None = None) -> str:
    """Resolve the startup language: CLI flag > saved setting > system UI."""

    if cli_language in LANGUAGES:
        set_language(cli_language)
    else:
        saved = load_saved_language()
        set_language(saved or detect_system_language())
    return _language


def translation_keys() -> tuple[str, ...]:
    """All known translation keys (used by completeness tests)."""

    return tuple(_TEXT)
