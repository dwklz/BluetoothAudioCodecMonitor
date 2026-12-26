"""Short, quiet test tone used to trigger A2DP stream negotiation."""

from __future__ import annotations

import math
import os
import struct
import tempfile
import wave
from pathlib import Path

_TONE_SECONDS = 0.8
_SAMPLE_RATE = 48000
_AMPLITUDE = 0.10


def tone_path() -> Path:
    base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    folder = Path(base) / "BluetoothAudioCodecMonitor"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "negotiation_tone.wav"


def ensure_tone_wav() -> Path:
    path = tone_path()
    if path.exists() and path.stat().st_size > 1000:
        return path
    frames = bytearray()
    total = int(_TONE_SECONDS * _SAMPLE_RATE)
    fade = int(0.045 * _SAMPLE_RATE)
    for index in range(total):
        t = index / _SAMPLE_RATE
        envelope = 1.0
        if index < fade:
            envelope = index / fade
        elif index > total - fade:
            envelope = max(0.0, (total - index) / fade)
        sample = (
            math.sin(2 * math.pi * 440.0 * t)
            + 0.55 * math.sin(2 * math.pi * 660.0 * t)
        ) / 1.55
        value = int(max(-1.0, min(1.0, sample * _AMPLITUDE * envelope)) * 32767)
        frames += struct.pack("<h", value)
    tmp = path.with_suffix(".tmp")
    with wave.open(str(tmp), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(_SAMPLE_RATE)
        wav.writeframes(bytes(frames))
    os.replace(tmp, path)
    return path


def play_test_tone() -> bool:
    """Play the negotiation tone asynchronously on the default endpoint."""

    try:
        import winsound

        path = ensure_tone_wav()
        winsound.PlaySound(
            str(path),
            winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
        )
        return True
    except Exception:
        return False
