"""Direct ETW/TDH capture of Bluetooth A2DP codec events (ctypes only).

This module talks to the native ETW and TDH APIs directly:

1. ``StartTraceW`` creates a private real-time session;
2. ``EnableTraceEx2`` enables the Bluetooth A2DP providers on it;
3. ``OpenTraceW`` + ``ProcessTrace`` consume the session and call back for
   every event;
4. the callback reads the A2DP fields it understands with
   ``TdhGetProperty`` (the driver manifests are added to TDH's cache with
   ``TdhLoadManifestFromBinary`` by the caller before ``start()``).

``ProcessTrace`` blocks, so it runs on a dedicated Python thread.  ctypes
releases the GIL during the blocking call and only takes it back briefly for
the callback, which keeps the Qt GUI thread responsive.
"""

from __future__ import annotations

import ctypes
import os
import queue
import secrets
import threading
import time
import uuid
from ctypes import wintypes
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any, Sequence

from .i18n import tr

# --------------------------------------------------------------------------
# Windows constants (evntrace.h / evntcons.h / tdh.h)
# --------------------------------------------------------------------------

WNODE_FLAG_TRACED_GUID = 0x00020000
EVENT_TRACE_REAL_TIME_MODE = 0x00000100
EVENT_TRACE_CONTROL_STOP = 1
EVENT_CONTROL_CODE_ENABLE_PROVIDER = 1
PROCESS_TRACE_MODE_REAL_TIME = 0x00000100
PROCESS_TRACE_MODE_EVENT_RECORD = 0x10000000
ERROR_SUCCESS = 0
ERROR_ACCESS_DENIED = 5
ERROR_INSUFFICIENT_BUFFER = 122
ERROR_ALREADY_EXISTS = 183
INVALID_PROCESSTRACE_HANDLE = 0xFFFFFFFFFFFFFFFF

# 100 ns ticks between 1601-01-01 (FILETIME epoch) and 1970-01-01.
_EPOCH_DIFFERENCE_100NS = 116444736000000000
# FILETIME range we accept as "this is a real timestamp" (2000-01-01 to
# 2100-01-01).  Anything else falls back to the local clock.
_FILETIME_2000 = 125911584000000000
_FILETIME_2100 = 160000000000000000

# A2DP fields we read, in the exact spelling of the driver manifest.  TDH
# resolves top-level property names case-insensitively; the parser folds the
# keys anyway.  The BthA2DP events are WPP events whose event descriptor is
# all zeros (id/task/opcode 0), so the schema cannot be cached by descriptor:
# every event of that provider must be probed field by field (TDH resolves
# each record against its own schema).
A2DP_PROPERTY_NAMES = (
    "A2dpStandardCodecId",
    "A2dpVendorId",
    "A2dpVendorCodecId",
    "A2dpIsSink",
    "BTDeviceAddress",
    "BTDeviceAddressRemote",
    "ResultCode",
)


# --------------------------------------------------------------------------
# Win32 structures (x64 layout matching the Windows SDK)
# --------------------------------------------------------------------------


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.ULONG),
        ("Data2", wintypes.USHORT),
        ("Data3", wintypes.USHORT),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class WNODE_HEADER(ctypes.Structure):
    _fields_ = [
        ("BufferSize", wintypes.ULONG),
        # Union of ULONG HistoricalContext and ULONGLONG 64bitHistoricalContext.
        ("ProviderId", ctypes.c_ulonglong),
        ("TimeStamp", ctypes.c_longlong),
        ("Guid", GUID),
        ("ClientContext", wintypes.ULONG),
        ("Flags", wintypes.ULONG),
    ]


class EVENT_TRACE_PROPERTIES(ctypes.Structure):
    _fields_ = [
        ("Wnode", WNODE_HEADER),
        ("BufferSize", wintypes.ULONG),
        ("MinimumBuffers", wintypes.ULONG),
        ("MaximumBuffers", wintypes.ULONG),
        ("MaximumFileSize", wintypes.ULONG),
        ("LogFileMode", wintypes.ULONG),
        ("FlushTimer", wintypes.ULONG),
        # Union of ULONG EnableFlags and the AgeLimit/FlushThreshold bitfield.
        ("EnableFlags", wintypes.ULONG),
        ("NumberOfBuffers", wintypes.ULONG),
        ("FreeBuffers", wintypes.ULONG),
        ("EventsLost", wintypes.ULONG),
        ("BuffersWritten", wintypes.ULONG),
        ("LogBuffersLost", wintypes.ULONG),
        ("RealTimeBuffersLost", wintypes.ULONG),
        ("LoggerThreadId", ctypes.c_void_p),
        ("LogFileNameOffset", wintypes.ULONG),
        ("LoggerNameOffset", wintypes.ULONG),
    ]


class EVENT_DESCRIPTOR(ctypes.Structure):
    _fields_ = [
        ("Id", wintypes.USHORT),
        ("Version", ctypes.c_ubyte),
        ("Channel", ctypes.c_ubyte),
        ("Level", ctypes.c_ubyte),
        ("Opcode", ctypes.c_ubyte),
        ("Task", wintypes.USHORT),
        ("Keyword", ctypes.c_ulonglong),
    ]


class EVENT_HEADER(ctypes.Structure):
    _fields_ = [
        ("Size", wintypes.USHORT),
        ("HeaderType", wintypes.USHORT),
        ("Flags", wintypes.USHORT),
        ("EventProperty", wintypes.USHORT),
        ("ThreadId", wintypes.ULONG),
        ("ProcessId", wintypes.ULONG),
        ("TimeStamp", ctypes.c_longlong),
        ("ProviderId", GUID),
        ("EventDescriptor", EVENT_DESCRIPTOR),
        ("ProcessorTime", wintypes.ULONG),
        ("ActivityId", GUID),
    ]


class EVENT_RECORD(ctypes.Structure):
    _fields_ = [
        ("EventHeader", EVENT_HEADER),
        # ETW_BUFFER_CONTEXT is a 4-byte union; keep it as one ULONG.
        ("BufferContext", wintypes.ULONG),
        ("ExtendedDataCount", wintypes.USHORT),
        ("UserDataLength", wintypes.USHORT),
        ("ExtendedData", ctypes.c_void_p),
        ("UserData", ctypes.c_void_p),
        ("UserContext", ctypes.c_void_p),
    ]


class EVENT_TRACE_HEADER(ctypes.Structure):
    _fields_ = [
        ("Size", wintypes.USHORT),
        ("FieldTypeFlags", wintypes.USHORT),
        ("Version", wintypes.ULONG),
        ("ThreadId", wintypes.ULONG),
        ("ProcessId", wintypes.ULONG),
        ("TimeStamp", ctypes.c_longlong),
        ("Guid", GUID),
        ("KernelTime", wintypes.ULONG),
        ("UserTime", wintypes.ULONG),
    ]


class EVENT_TRACE(ctypes.Structure):
    _fields_ = [
        ("Header", EVENT_TRACE_HEADER),
        ("InstanceId", wintypes.ULONG),
        ("ParentInstanceId", wintypes.ULONG),
        ("ParentGuid", GUID),
        ("MofData", ctypes.c_void_p),
        ("MofLength", wintypes.ULONG),
        ("ClientContext", wintypes.ULONG),
    ]


class SYSTEMTIME(ctypes.Structure):
    _fields_ = [
        ("wYear", wintypes.WORD),
        ("wMonth", wintypes.WORD),
        ("wDayOfWeek", wintypes.WORD),
        ("wDay", wintypes.WORD),
        ("wHour", wintypes.WORD),
        ("wMinute", wintypes.WORD),
        ("wSecond", wintypes.WORD),
        ("wMilliseconds", wintypes.WORD),
    ]


class TIME_ZONE_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("Bias", wintypes.LONG),
        ("StandardName", wintypes.WCHAR * 32),
        ("StandardDate", SYSTEMTIME),
        ("StandardBias", wintypes.LONG),
        ("DaylightName", wintypes.WCHAR * 32),
        ("DaylightDate", SYSTEMTIME),
        ("DaylightBias", wintypes.LONG),
    ]


class TRACE_LOGFILE_HEADER(ctypes.Structure):
    _fields_ = [
        ("BufferSize", wintypes.ULONG),
        ("Version", wintypes.ULONG),
        ("ProviderVersion", wintypes.ULONG),
        ("NumberOfProcessors", wintypes.ULONG),
        ("EndTime", ctypes.c_longlong),
        ("TimerResolution", wintypes.ULONG),
        ("MaximumFileSize", wintypes.ULONG),
        ("LogFileMode", wintypes.ULONG),
        ("BuffersWritten", wintypes.ULONG),
        ("LogInstanceGuid", GUID),
        ("LoggerName", wintypes.LPWSTR),
        ("LogFileName", wintypes.LPWSTR),
        # A full TIME_ZONE_INFORMATION (172 bytes), not a LARGE_INTEGER: the
        # struct is 280 bytes and LogfileHeader dominates the logfile layout.
        ("TimeZone", TIME_ZONE_INFORMATION),
        ("BootTime", ctypes.c_longlong),
        ("PerfFreq", ctypes.c_longlong),
        ("StartTime", ctypes.c_longlong),
        ("ReservedFlags", wintypes.ULONG),
        ("BuffersLost", wintypes.ULONG),
    ]


class EVENT_TRACE_LOGFILEW(ctypes.Structure):
    _fields_ = [
        ("LogFileName", wintypes.LPWSTR),
        ("LoggerName", wintypes.LPWSTR),
        ("CurrentTime", ctypes.c_longlong),
        ("BuffersRead", wintypes.ULONG),
        # Union of LogFileMode and ProcessTraceMode.
        ("ProcessTraceMode", wintypes.ULONG),
        ("CurrentEvent", EVENT_TRACE),
        ("LogfileHeader", TRACE_LOGFILE_HEADER),
        ("BufferCallback", ctypes.c_void_p),
        ("BufferSize", wintypes.ULONG),
        ("Filled", wintypes.ULONG),
        ("EventsLost", wintypes.ULONG),
        # Union of EventCallback and EventRecordCallback.
        ("EventRecordCallback", ctypes.c_void_p),
        ("IsKernelTrace", wintypes.ULONG),
        ("Context", ctypes.c_void_p),
    ]


class PROPERTY_DATA_DESCRIPTOR(ctypes.Structure):
    _fields_ = [
        ("PropertyName", ctypes.c_ulonglong),
        ("ArrayIndex", wintypes.ULONG),
        ("Reserved", wintypes.ULONG),
    ]


EVENT_RECORD_CALLBACK = ctypes.WINFUNCTYPE(None, ctypes.POINTER(EVENT_RECORD))


# --------------------------------------------------------------------------
# Pure helpers
# --------------------------------------------------------------------------


@dataclass
class NativeEvent:
    """One decoded ETW event, shaped for :func:`core.codec_events.parse_event`."""

    provider_id: str
    event_id: int
    task: int
    opcode: int
    level: int
    version: int
    keywords: int
    timestamp_ns: int
    properties: dict[str, int] = field(default_factory=dict)
    schema_available: bool = False


def filetime_to_unix_ns(filetime: int) -> int | None:
    """Convert a Windows FILETIME (100 ns since 1601, UTC) to Unix ns."""

    if not _FILETIME_2000 <= filetime <= _FILETIME_2100:
        return None
    return (filetime - _EPOCH_DIFFERENCE_100NS) * 100


def guid_struct_to_string(guid: GUID) -> str:
    raw = ctypes.string_at(ctypes.addressof(guid), ctypes.sizeof(GUID))
    return str(uuid.UUID(bytes_le=raw))


def _guid_key_from_text(text: str) -> tuple[int, int, int, bytes]:
    raw = uuid.UUID(text).bytes_le
    return (
        int.from_bytes(raw[0:4], "little"),
        int.from_bytes(raw[4:6], "little"),
        int.from_bytes(raw[6:8], "little"),
        raw[8:16],
    )


def _guid_key(guid: GUID) -> tuple[int, int, int, bytes]:
    return (int(guid.Data1), int(guid.Data2), int(guid.Data3), bytes(guid.Data4))


def _guid_struct_from_text(text: str) -> GUID:
    guid = GUID()
    raw = uuid.UUID(text).bytes_le
    ctypes.memmove(ctypes.addressof(guid), raw, 16)
    return guid


# --------------------------------------------------------------------------
# Native API table
# --------------------------------------------------------------------------

_APIS: SimpleNamespace | None = None
_API_LOCK = threading.Lock()


def _load_apis() -> SimpleNamespace:
    global _APIS
    if _APIS is not None:
        return _APIS
    with _API_LOCK:
        if _APIS is not None:
            return _APIS
        advapi = ctypes.WinDLL("advapi32", use_last_error=True)
        tdh = ctypes.WinDLL("tdh", use_last_error=True)

        advapi.StartTraceW.argtypes = [
            ctypes.POINTER(ctypes.c_ulonglong),
            wintypes.LPCWSTR,
            ctypes.POINTER(EVENT_TRACE_PROPERTIES),
        ]
        advapi.StartTraceW.restype = wintypes.ULONG

        advapi.ControlTraceW.argtypes = [
            ctypes.c_ulonglong,
            wintypes.LPCWSTR,
            ctypes.POINTER(EVENT_TRACE_PROPERTIES),
            wintypes.ULONG,
        ]
        advapi.ControlTraceW.restype = wintypes.ULONG

        advapi.EnableTraceEx2.argtypes = [
            ctypes.c_ulonglong,
            ctypes.POINTER(GUID),
            wintypes.ULONG,
            ctypes.c_ubyte,
            ctypes.c_ulonglong,
            ctypes.c_ulonglong,
            wintypes.ULONG,
            ctypes.c_void_p,
        ]
        advapi.EnableTraceEx2.restype = wintypes.ULONG

        advapi.OpenTraceW.argtypes = [ctypes.POINTER(EVENT_TRACE_LOGFILEW)]
        advapi.OpenTraceW.restype = ctypes.c_ulonglong

        advapi.ProcessTrace.argtypes = [
            ctypes.POINTER(ctypes.c_ulonglong),
            wintypes.ULONG,
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        advapi.ProcessTrace.restype = wintypes.ULONG

        advapi.CloseTrace.argtypes = [ctypes.c_ulonglong]
        advapi.CloseTrace.restype = wintypes.ULONG

        tdh.TdhLoadManifestFromBinary.argtypes = [wintypes.LPCWSTR]
        tdh.TdhLoadManifestFromBinary.restype = wintypes.ULONG

        tdh.TdhGetEventInformation.argtypes = [
            ctypes.POINTER(EVENT_RECORD),
            wintypes.ULONG,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.POINTER(wintypes.ULONG),
        ]
        tdh.TdhGetEventInformation.restype = wintypes.ULONG

        tdh.TdhGetPropertySize.argtypes = [
            ctypes.POINTER(EVENT_RECORD),
            wintypes.ULONG,
            ctypes.c_void_p,
            wintypes.ULONG,
            ctypes.POINTER(PROPERTY_DATA_DESCRIPTOR),
            ctypes.POINTER(wintypes.ULONG),
        ]
        tdh.TdhGetPropertySize.restype = wintypes.ULONG

        tdh.TdhGetProperty.argtypes = [
            ctypes.POINTER(EVENT_RECORD),
            wintypes.ULONG,
            ctypes.c_void_p,
            wintypes.ULONG,
            ctypes.POINTER(PROPERTY_DATA_DESCRIPTOR),
            wintypes.ULONG,
            ctypes.c_void_p,
        ]
        tdh.TdhGetProperty.restype = wintypes.ULONG

        _APIS = SimpleNamespace(advapi=advapi, tdh=tdh)
    return _APIS


def _win_error(code: int) -> OSError:
    """Build an OSError carrying the Win32 error code (``winerror``)."""

    error = ctypes.WinError(code)
    if not isinstance(error, OSError):  # pragma: no cover - defensive
        error = OSError(code, f"Windows error {code}")
    return error


# --------------------------------------------------------------------------
# Capture
# --------------------------------------------------------------------------


class NativeEtwCapture:
    """One private real-time ETW session and its consumer thread.

    Typical use::

        capture = NativeEtwCapture(provider_guids)
        capture.start()
        event = capture.queue.get(timeout=1)
        ...
        capture.stop()
    """

    def __init__(
        self,
        providers: Sequence[str],
        *,
        level: int = 5,
        keyword_mask: int = 0xFFFFFFFFFFFFFFFF,
        queue_capacity: int = 4096,
        session_name: str | None = None,
    ) -> None:
        self.providers = [str(p).lower() for p in providers]
        self.level = int(level)
        self.keyword_mask = int(keyword_mask) & 0xFFFFFFFFFFFFFFFF
        self.session_name = session_name or f"BTAudioCodecCapture-{os.getpid()}-{secrets.token_hex(4)}"
        self.queue: "queue.Queue[NativeEvent]" = queue.Queue(maxsize=int(queue_capacity))

        # Diagnostics (read by tests).
        self.enabled_providers = 0
        self.enable_errors: dict[str, int] = {}
        self.events_received = 0
        self.events_queued = 0
        self.events_dropped = 0
        self.schema_missing = 0
        self.decode_failures = 0
        self.process_result: int | None = None
        self.stop_result: int | None = None
        self.last_error: str | None = None
        self.lost_events = 0

        self._started = False
        self._apis: SimpleNamespace | None = None
        self._session_handle = ctypes.c_ulonglong(0)
        self._trace_handle = ctypes.c_ulonglong(0)
        self._properties_storage: Any = None
        self._logfile: EVENT_TRACE_LOGFILEW | None = None
        self._name_buffer: Any = None
        self._callback: Any = None
        self._thread: threading.Thread | None = None
        self._consumer_done = threading.Event()

        # provider key tuple -> display GUID string
        self._provider_ids = {_guid_key_from_text(p): p for p in self.providers}
        self._property_names = {name: ctypes.create_unicode_buffer(name) for name in A2DP_PROPERTY_NAMES}
        self._descriptors: dict[str, PROPERTY_DATA_DESCRIPTOR] = {}
        for name in A2DP_PROPERTY_NAMES:
            desc = PROPERTY_DATA_DESCRIPTOR()
            desc.PropertyName = ctypes.cast(self._property_names[name], ctypes.c_void_p).value
            desc.ArrayIndex = 0xFFFFFFFF
            desc.Reserved = 0
            self._descriptors[name] = desc

    # ------------------------------------------------------------------ api
    def is_alive(self) -> bool:
        return bool(self._started and self._thread is not None and self._thread.is_alive())

    def diagnostics(self) -> dict[str, Any]:
        return {
            "providers": list(self.providers),
            "session_name": self.session_name,
            "enabled_providers": self.enabled_providers,
            "enable_errors": dict(self.enable_errors),
            "events_received": self.events_received,
            "events_queued": self.events_queued,
            "events_dropped": self.events_dropped,
            "schema_missing": self.schema_missing,
            "decode_failures": self.decode_failures,
            "process_result": self.process_result,
            "stop_result": self.stop_result,
            "lost_events": self.lost_events,
            "last_error": self.last_error,
        }

    # ---------------------------------------------------------------- start
    def start(self) -> None:
        if self._started:
            raise RuntimeError("ETW capture already started")
        apis = _load_apis()
        self._apis = apis
        last_error: OSError | None = None
        for attempt in range(2):
            try:
                self._start_session(apis)
                break
            except OSError as exc:
                last_error = exc
                self._cleanup_handles(apis)
                if getattr(exc, "winerror", None) == ERROR_ALREADY_EXISTS and attempt == 0:
                    # Session name collision: retry once with a fresh suffix.
                    self.session_name = (
                        f"BTAudioCodecCapture-{os.getpid()}-{secrets.token_hex(4)}"
                    )
                    continue
                raise

        if self._logfile is None:  # defensive: loop ended without a session
            raise last_error or OSError(tr("native.start_failed"))

        self._consumer_done.clear()
        # Pass the handle object (not the raw int) so the consumer reads a
        # stable value even if stop() runs before the thread is scheduled.
        handle = ctypes.c_ulonglong(self._trace_handle.value)
        self._thread = threading.Thread(
            target=self._consume, args=(handle,), name="native-etw-consumer", daemon=True
        )
        self._thread.start()
        self._started = True

    def _start_session(self, apis: SimpleNamespace) -> None:
        name = self.session_name
        name_bytes = (len(name) + 1) * ctypes.sizeof(ctypes.c_wchar)
        total = ctypes.sizeof(EVENT_TRACE_PROPERTIES) + name_bytes
        storage = ctypes.create_string_buffer(total)
        props = ctypes.cast(storage, ctypes.POINTER(EVENT_TRACE_PROPERTIES))
        p = props.contents
        p.Wnode.BufferSize = total
        p.Wnode.Flags = WNODE_FLAG_TRACED_GUID
        p.Wnode.ClientContext = 2  # system time; OpenTrace yields UTC FILETIME
        p.LogFileMode = EVENT_TRACE_REAL_TIME_MODE
        p.FlushTimer = 1
        p.LogFileNameOffset = 0
        p.LoggerNameOffset = ctypes.sizeof(EVENT_TRACE_PROPERTIES)
        self._properties_storage = storage

        session_handle = ctypes.c_ulonglong(0)
        rc = apis.advapi.StartTraceW(ctypes.byref(session_handle), name, props)
        if rc != ERROR_SUCCESS:
            raise _win_error(rc)
        self._session_handle = session_handle

        enabled = 0
        first_error = 0
        self.enable_errors = {}
        for provider in self.providers:
            guid = _guid_struct_from_text(provider)
            rc = apis.advapi.EnableTraceEx2(
                session_handle.value,
                ctypes.byref(guid),
                EVENT_CONTROL_CODE_ENABLE_PROVIDER,
                self.level,
                self.keyword_mask,
                0,
                5000,
                None,
            )
            if rc == ERROR_SUCCESS:
                enabled += 1
            else:
                self.enable_errors[provider] = int(rc)
                if first_error == 0:
                    first_error = rc
        self.enabled_providers = enabled
        if enabled == 0:
            raise _win_error(first_error or ERROR_ACCESS_DENIED)

        logfile = EVENT_TRACE_LOGFILEW()
        self._name_buffer = ctypes.create_unicode_buffer(name)
        logfile.LoggerName = ctypes.cast(self._name_buffer, wintypes.LPWSTR)
        logfile.ProcessTraceMode = PROCESS_TRACE_MODE_REAL_TIME | PROCESS_TRACE_MODE_EVENT_RECORD
        self._callback = EVENT_RECORD_CALLBACK(self._dispatch)
        logfile.EventRecordCallback = ctypes.cast(self._callback, ctypes.c_void_p)
        logfile.Context = None
        self._logfile = logfile

        ctypes.set_last_error(0)
        trace = apis.advapi.OpenTraceW(ctypes.byref(logfile))
        if trace == INVALID_PROCESSTRACE_HANDLE:
            error = ctypes.get_last_error()
            raise _win_error(error or 1)
        self._trace_handle = ctypes.c_ulonglong(trace)

    def _consume(self, handle: ctypes.c_ulonglong) -> None:
        apis = self._apis
        assert apis is not None
        handles = (ctypes.c_ulonglong * 1)(handle.value)
        try:
            self.process_result = int(
                apis.advapi.ProcessTrace(handles, 1, None, None)
            )
        except Exception as exc:  # noqa: BLE001 - keep the thread's error visible
            self.last_error = f"{type(exc).__name__}: {exc}"
        finally:
            self._consumer_done.set()

    # ----------------------------------------------------------------- stop
    def stop(self, timeout: float = 3.0) -> None:
        if not self._started and self._thread is None:
            return
        apis = self._apis or _load_apis()
        thread = self._thread
        timed_out = False
        try:
            if self._properties_storage is not None and self._session_handle.value:
                props = ctypes.cast(self._properties_storage, ctypes.POINTER(EVENT_TRACE_PROPERTIES))
                rc = int(
                    apis.advapi.ControlTraceW(
                        self._session_handle.value, None, props, EVENT_TRACE_CONTROL_STOP
                    )
                )
                if rc != ERROR_SUCCESS:
                    rc = int(
                        apis.advapi.ControlTraceW(
                            0, self.session_name, props, EVENT_TRACE_CONTROL_STOP
                        )
                    )
                self.stop_result = rc
                if rc == ERROR_SUCCESS:
                    self.lost_events = int(props.contents.EventsLost) + int(
                        props.contents.RealTimeBuffersLost
                    )
        except Exception as exc:  # noqa: BLE001
            self.last_error = f"{type(exc).__name__}: {exc}"
        finally:
            # CloseTrace wakes a ProcessTrace call that is still waiting.  The
            # handle value is copied so the consumer thread never sees None.
            trace_value = int(self._trace_handle.value) if self._trace_handle is not None else 0
            if trace_value and trace_value != INVALID_PROCESSTRACE_HANDLE:
                try:
                    apis.advapi.CloseTrace(trace_value)
                except Exception:  # noqa: BLE001
                    pass
            if thread is not None:
                thread.join(timeout=max(0.1, timeout))
                timed_out = thread.is_alive()
                if timed_out:
                    self.last_error = "ProcessTrace thread did not exit before timeout"
            self._session_handle = ctypes.c_ulonglong(0)
            self._trace_handle = ctypes.c_ulonglong(0)
            self._started = False
            # Never release the callback/logfile buffers while ProcessTrace
            # may still be using them.
            if not timed_out:
                self._cleanup_handles(apis)

    def _cleanup_handles(self, apis: SimpleNamespace) -> None:
        trace_value = int(self._trace_handle.value) if self._trace_handle is not None else 0
        if trace_value and trace_value != INVALID_PROCESSTRACE_HANDLE:
            try:
                apis.advapi.CloseTrace(trace_value)
            except Exception:  # noqa: BLE001
                pass
            self._trace_handle = ctypes.c_ulonglong(0)
        self._properties_storage = None
        self._logfile = None
        self._name_buffer = None
        self._callback = None
        self._session_handle = ctypes.c_ulonglong(0)

    # -------------------------------------------------------------- decoding
    def _dispatch(self, record_ptr: Any) -> None:
        """EventRecordCallback: must never raise into native code."""

        try:
            self._handle_record(record_ptr)
        except Exception:  # noqa: BLE001
            self.decode_failures += 1

    def _handle_record(self, record_ptr: Any) -> None:
        record = record_ptr.contents
        header = record.EventHeader
        provider_key = _guid_key(header.ProviderId)
        provider_id = self._provider_ids.get(provider_key)
        if provider_id is None:
            return
        self.events_received += 1

        descriptor = header.EventDescriptor
        event_id = int(descriptor.Id)
        version = int(descriptor.Version)
        opcode = int(descriptor.Opcode)
        task = int(descriptor.Task)

        # Read every field we know directly by name.  TdhGetProperty resolves
        # the name against the record's own event schema, which is essential
        # here: BthA2DP logs WPP events whose descriptors are all zero, so the
        # descriptor cannot tell A2dpStreaming (carries the codec fields) from
        # A2dpStreamingStart (does not).
        properties: dict[str, int] = {}
        for name in A2DP_PROPERTY_NAMES:
            value = self._read_property(record_ptr, name)
            if value is not None:
                properties[name] = value
        available = bool(properties)
        if not available:
            # No known field: distinguish an unrelated but decodable event
            # ("other") from a schema TDH cannot resolve (metadata_missing).
            available = self._schema_available(record_ptr)
            if not available:
                self.schema_missing += 1

        filetime = int(header.TimeStamp) & 0xFFFFFFFFFFFFFFFF
        timestamp_ns = filetime_to_unix_ns(filetime)
        if timestamp_ns is None:
            timestamp_ns = time.time_ns()

        event = NativeEvent(
            provider_id=provider_id,
            event_id=event_id,
            task=task,
            opcode=opcode,
            level=int(descriptor.Level),
            version=version,
            keywords=int(descriptor.Keyword),
            timestamp_ns=timestamp_ns,
            properties=properties,
            schema_available=available,
        )
        try:
            self.queue.put_nowait(event)
            self.events_queued += 1
        except queue.Full:
            self.events_dropped += 1

    def _schema_available(self, record_ptr: Any) -> bool:
        apis = self._apis
        assert apis is not None
        size = wintypes.ULONG(0)
        rc = int(
            apis.tdh.TdhGetEventInformation(record_ptr, 0, None, None, ctypes.byref(size))
        )
        return rc in (ERROR_SUCCESS, ERROR_INSUFFICIENT_BUFFER) and size.value > 0

    def _read_property(self, record_ptr: Any, name: str) -> int | None:
        apis = self._apis
        assert apis is not None
        desc = ctypes.byref(self._descriptors[name])
        size = wintypes.ULONG(0)
        rc = int(apis.tdh.TdhGetPropertySize(record_ptr, 0, None, 1, desc, ctypes.byref(size)))
        if rc != ERROR_SUCCESS or size.value not in (1, 2, 4, 8):
            return None
        buffer = (ctypes.c_ubyte * 8)()
        rc = int(
            apis.tdh.TdhGetProperty(
                record_ptr, 0, None, 1, desc, size.value, ctypes.cast(buffer, ctypes.c_void_p)
            )
        )
        if rc != ERROR_SUCCESS:
            return None
        return int.from_bytes(bytes(buffer[: size.value]), "little")
