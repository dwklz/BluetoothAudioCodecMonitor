"""Real-time Bluetooth A2DP codec capture through Windows ETW.

The UI runs this worker in a QThread.  ETW real-time sessions require an
elevated process; when the process is not elevated the worker reports
``need_admin`` and the UI offers to relaunch with administrator rights.

Events are collected by :class:`core.native_etw.NativeEtwCapture` using the
native ETW/TDH APIs.  Native capture blocks in ``ProcessTrace`` on its own
thread while ctypes has released the GIL, and decoded events arrive through a
queue that this worker polls non-blockingly, so the GUI thread is never
starved.
"""

from __future__ import annotations

import ctypes
import os
import queue
import secrets
import threading
import time

from PySide6.QtCore import QThread, Signal

from .codec_events import (
    PROVIDER_GUIDS,
    CodecEventInterpreter,
    CodecObservation,
)
from .i18n import deferred
from .native_etw import NativeEtwCapture

# Worker sleep between non-blocking queue drains.  The wait releases the GIL
# and keeps capture latency low without busy-looping.
IDLE_POLL_INTERVAL = 0.02

# Events processed per loop iteration so a burst cannot delay the stop flag.
BATCH_SIZE = 64

# MatchAnyKeyword passed to EnableTraceEx2.  BthA2DP uses non-zero keywords
# (e.g. 0x0000400000000000), and a zero mask makes Windows deliver nothing.
EVENT_KEYWORD_MASK = 0xFFFFFFFFFFFFFFFF

# TRACE_LEVEL_VERBOSE
EVENT_TRACE_LEVEL = 5


def is_user_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _load_tdh_manifests() -> dict[str, int]:
    """Load driver telemetry metadata into this process' TDH cache.

    Bluetooth telemetry manifests are not registered system-wide on every
    Windows build.  Loading the installed driver binaries' event resources is
    read-only and lets TDH resolve the A2DP event fields.
    """

    results: dict[str, int] = {}
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    try:
        tdh = ctypes.WinDLL("tdh")
        load = tdh.TdhLoadManifestFromBinary
        load.argtypes = [ctypes.c_wchar_p]
        load.restype = ctypes.c_ulong
    except Exception:
        return results
    for driver in ("btha2dp.sys", "bthport.sys"):
        path = os.path.join(system_root, "System32", "drivers", driver)
        if not os.path.isfile(path):
            results[driver] = -1
            continue
        try:
            results[driver] = int(load(path))
        except Exception:
            results[driver] = -2
    return results


def _short_error(exc: BaseException) -> str:
    text = str(exc).strip() or exc.__class__.__name__
    return text if len(text) <= 180 else text[:177] + "…"


def classify_start_error(exc: BaseException) -> tuple[str, str]:
    text = f"{type(exc).__name__}: {exc}"
    low = text.lower()
    if getattr(exc, "winerror", None) == 5 or any(token in low for token in (
        "拒绝访问", "access is denied", "access denied", "0x80070005",
        "-2147024891", "accessdenied", "permission denied", "privilege",
    )):
        return "need_admin", deferred("monitor.need_admin")
    return "error", deferred("monitor.error_start", _short_error(exc))


class EtwMonitor(QThread):
    """Background ETW listener that emits confirmed codec observations."""

    state_changed = Signal(str, str)      # category, deferred message token
    observation = Signal(object)          # CodecObservation
    notice = Signal(str, str)             # address, deferred notice token
    stats_changed = Signal(int, int, int)  # seen, relevant, unparsed

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._stop_event = threading.Event()
        self._name = f"BTAudioCodecMonitor-{os.getpid()}-{secrets.token_hex(4)}"

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:  # noqa: D401 - QThread entry point
        self._stop_event.clear()
        if not is_user_admin():
            self.state_changed.emit("need_admin", deferred("monitor.need_admin"))
            return

        capture = None
        started = False
        failed = False
        try:
            _load_tdh_manifests()
            # Only BthA2DP is subscribed: the audio class driver provider
            # emits ~1,500 unrelated binary events per second without A2DP
            # fields, which only adds load and causes event loss.
            capture = NativeEtwCapture(
                [PROVIDER_GUIDS[0]],
                level=EVENT_TRACE_LEVEL,
                keyword_mask=EVENT_KEYWORD_MASK,
                queue_capacity=4096,
                session_name=self._name,
            )
            capture.start()
            started = True
        except Exception as exc:
            failed = True
            category, message = classify_start_error(exc)
            self.state_changed.emit(category, message)
            return

        self.state_changed.emit("listening", deferred("monitor.listening"))

        interpreter = CodecEventInterpreter()
        seen = relevant = unparsed = 0
        last_stats = (0, 0, 0)
        last_emit = 0.0
        try:
            while not self._stop_event.is_set():
                for _ in range(BATCH_SIZE):
                    try:
                        event = capture.queue.get_nowait()
                    except queue.Empty:
                        break
                    seen += 1
                    parsed, result = interpreter.feed_event(event)
                    if parsed.kind in ("invalid", "metadata_missing"):
                        unparsed += 1
                    elif parsed.kind not in ("other",):
                        relevant += 1
                    if isinstance(result.observation, CodecObservation):
                        self.observation.emit(result.observation)
                    if result.notice:
                        self.notice.emit(parsed.address or "", result.notice)
                    if self._stop_event.is_set():
                        break
                if self._stop_event.is_set():
                    break
                if not capture.is_alive():
                    failed = True
                    self.state_changed.emit("error", deferred("monitor.error_capture_ended"))
                    break
                now = time.monotonic()
                current = (seen, relevant, unparsed)
                if current != last_stats and now - last_emit >= 0.2:
                    self.stats_changed.emit(*current)
                    last_stats = current
                    last_emit = now
                self._stop_event.wait(IDLE_POLL_INTERVAL)
        except Exception as exc:
            failed = True
            self.state_changed.emit("error", deferred("monitor.error_interrupted", _short_error(exc)))
        finally:
            if started and capture is not None:
                try:
                    capture.stop()
                except Exception:
                    pass
            if not failed:
                self.state_changed.emit("stopped", deferred("monitor.stopped"))
