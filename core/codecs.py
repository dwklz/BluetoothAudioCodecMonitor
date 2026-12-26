"""A2DP codec catalog.

The numeric identifiers follow the Bluetooth A2DP specification and the
vendor codec IDs published by the respective codec vendors.  Only well
established mappings are listed; anything else is reported as an unknown
codec together with its raw identifiers instead of being guessed.
"""

from __future__ import annotations

from dataclasses import dataclass

from .i18n import tr


@dataclass(frozen=True)
class CodecInfo:
    short: str
    full: str
    known: bool = True


# A2DP standard codec type IDs (AVDTP Media Codec Type).
_STANDARD: dict[int, tuple[str, str]] = {
    0x00: ("SBC", "codec.full.sbc"),
    0x01: ("MP3", "codec.full.mp3"),
    0x02: ("AAC", "codec.full.aac"),
    0x03: ("USAC", "codec.full.usac"),
    0x04: ("ATRAC", "codec.full.atrac"),
}

# (Vendor ID, Vendor Codec ID) -> (short name, full description)
_VENDOR: dict[tuple[int, int], tuple[str, str]] = {
    (0x004F, 0x0001): ("aptX", "Qualcomm aptX Classic"),
    (0x00D7, 0x0024): ("aptX HD", "Qualcomm aptX HD"),
    (0x000A, 0x0002): ("aptX LL", "Qualcomm aptX Low Latency"),
    (0x00D7, 0x0002): ("aptX LL", "Qualcomm aptX Low Latency"),
    (0x000A, 0x0001): ("FastStream", "Qualcomm FastStream"),
    (0x000A, 0x0104): ("TWS v3 AAC", "Qualcomm TrueWireless Stereo v3 · AAC"),
    (0x000A, 0x0105): ("TWS v3 MP3", "Qualcomm TrueWireless Stereo v3 · MP3"),
    (0x000A, 0x0106): ("TWS v3 aptX", "Qualcomm TrueWireless Stereo v3 · aptX"),
    (0x012D, 0x00AA): ("LDAC", "Sony LDAC"),
    (0x0075, 0x0102): ("Samsung HD", "Samsung HD Audio"),
    (0x0075, 0x0103): ("Samsung SSC", "Samsung Scalable Codec"),
    (0x053A, 0x484C): ("LHDC", "Savitech LHDC"),
}


def resolve_codec(standard: int, vendor: int, vendor_codec: int) -> CodecInfo:
    """Resolve raw A2DP identifiers into a localized display name.

    Standard codecs are resolved from the standard ID alone.  Vendor codecs
    require the standard ID to be 0xFF and a known (vendor, codec) pair.
    """

    if standard != 0xFF:
        found = _STANDARD.get(standard)
        if found:
            return CodecInfo(found[0], tr(found[1]), True)
        return CodecInfo(
            tr("codec.unknown"),
            tr("codec.unknown_standard", standard),
            False,
        )

    found = _VENDOR.get((vendor, vendor_codec))
    if found:
        return CodecInfo(found[0], found[1], True)
    return CodecInfo(
        tr("codec.unknown"),
        tr("codec.unknown_vendor", vendor, vendor_codec),
        False,
    )


def format_raw_ids(standard: int, vendor: int, vendor_codec: int) -> tuple[str, str, str]:
    """Return (standard_id, vendor_id, vendor_codec_id) as display strings."""

    if standard == 0xFF:
        return (tr("raw.vendor_custom"), f"0x{vendor:08X}", f"0x{vendor_codec:04X}")
    return (f"0x{standard:02X}", "—", "—")
