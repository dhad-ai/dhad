"""Image dimensions from file headers, read before any decoding (untrusted files).

A small image file can declare an enormous size (a "decompression bomb"). dhad
checks the declared width x height against ``Limits.max_ocr_pixels`` before
handing a file to an OCR engine. Only the header is read; formats dhad cannot
measure are refused for OCR rather than decoded blindly.

GIF is refused on purpose: its header gives a "screen" size, but each frame
declares its own size, which the decoder allocates (a review found a GIF
declaring 10 x 10 pixels whose frame decoded at 1500 x 1500). Animated WebP is
refused for the same reason. PNG, JPEG, BMP, TIFF (first image) and still WebP
are measured.
"""

from __future__ import annotations

import struct
from pathlib import Path

__all__ = ["image_size"]

HEADER_BYTES = 64 * 1024  # JPEG size markers can follow EXIF data; this is plenty


def _png(data: bytes) -> tuple[int, int] | None:
    if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR" and len(data) >= 24:
        width, height = struct.unpack(">II", data[16:24])
        return width, height
    return None


def _bmp(data: bytes) -> tuple[int, int] | None:
    if data[:2] == b"BM" and len(data) >= 26:
        width, height = struct.unpack("<ii", data[18:26])
        return abs(width), abs(height)  # negative height means top-down rows
    return None


_JPEG_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def _jpeg(data: bytes) -> tuple[int, int] | None:
    if data[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            return None
        marker = data[i + 1]
        if marker == 0xFF:  # fill byte
            i += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:  # no length field
            i += 2
            continue
        (length,) = struct.unpack(">H", data[i + 2 : i + 4])
        if marker in _JPEG_SOF:
            if i + 9 > len(data):
                return None
            height, width = struct.unpack(">HH", data[i + 5 : i + 9])
            return width, height
        if length < 2:
            return None
        i += 2 + length
    return None


def _tiff(data: bytes) -> tuple[int, int] | None:
    if data[:4] == b"II*\x00":
        order = "<"
    elif data[:4] == b"MM\x00*":
        order = ">"
    else:
        return None
    try:
        (offset,) = struct.unpack(order + "I", data[4:8])
        (count,) = struct.unpack(order + "H", data[offset : offset + 2])
        found: dict[int, int] = {}
        for k in range(count):
            entry = data[offset + 2 + 12 * k : offset + 14 + 12 * k]
            tag, kind = struct.unpack(order + "HH", entry[:4])
            if tag in (256, 257):  # ImageWidth, ImageLength
                value = entry[8:12]
                if kind == 3:  # SHORT
                    (found[tag],) = struct.unpack(order + "H", value[:2])
                elif kind == 4:  # LONG
                    (found[tag],) = struct.unpack(order + "I", value)
    except struct.error:
        return None
    if 256 in found and 257 in found:
        return found[256], found[257]
    return None


def _webp(data: bytes) -> tuple[int, int] | None:
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP" or len(data) < 30:
        return None
    chunk = data[12:16]
    if chunk == b"VP8X":
        if data[20] & 0x02:  # animation: frames are not covered by the canvas size
            return None
        width = 1 + int.from_bytes(data[24:27], "little")
        height = 1 + int.from_bytes(data[27:30], "little")
        return width, height
    if chunk == b"VP8 " and data[23:26] == b"\x9d\x01\x2a":
        width, height = struct.unpack("<HH", data[26:30])
        return width & 0x3FFF, height & 0x3FFF
    if chunk == b"VP8L" and data[20] == 0x2F:
        bits = int.from_bytes(data[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    return None


def image_size(path: str | Path) -> tuple[int, int] | None:
    """(width, height) declared by an image file's header, or None if unknown or malformed."""
    with Path(path).open("rb") as handle:
        data = handle.read(HEADER_BYTES)
    for reader in (_png, _jpeg, _bmp, _tiff, _webp):
        size = reader(data)
        if size is not None:
            return size
    return None
