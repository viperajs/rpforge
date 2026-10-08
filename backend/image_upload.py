"""Screenshot → script (2026-10-08): checking and cleaning an uploaded screenshot.

A screenshot is a PNG, JPEG or WebP — read from its bytes, never its name — of
at most MAX_UPLOAD_BYTES. Its pixel count is checked from the header before
anything is decoded (decompression bombs). Then:

  * the EXIF orientation is applied (a phone photo of a monitor stays upright),
  * only the pixels are copied into a fresh image, so no EXIF (GPS, camera,
    owner), ICC profile, XMP or PNG text chunk survives,
  * an animation keeps its first frame,
  * the long side is brought down to MAX_LONG_SIDE px (Claude's vision models
    read up to 2576 px, but 1568 keeps a screenshot near 1,800 input tokens),
  * it is re-encoded in its own format.

Pure function over bytes in, bytes out — no I/O, no database.
"""
from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_LONG_SIDE = 1568
# Pixels in the header, before decoding: a 5 MB PNG of one colour can claim
# far more than any screenshot (8K is 33 MP).
MAX_PIXELS = 40_000_000
MIN_SIDE = 16
FORMATS = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
_SAVE = {"PNG": {"optimize": True}, "JPEG": {"quality": 90, "optimize": True}, "WEBP": {"quality": 90, "method": 4}}
_NOT_AN_IMAGE = "That isn't a PNG, JPEG or WebP image."


class ImageRejected(ValueError):
    """An upload refused; the message is user-facing, `status` the HTTP status."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


@dataclass
class ProcessedImage:
    media_type: str
    data: bytes
    width: int
    height: int
    original_width: int
    original_height: int


def _has_alpha(im: Image.Image) -> bool:
    return im.mode in ("RGBA", "LA", "PA", "RGBa", "La") or (im.mode == "P" and "transparency" in im.info)


def process_image(data: bytes) -> ProcessedImage:
    """Validate, strip and downscale one screenshot. Raises ImageRejected."""
    if not data:
        raise ImageRejected("That file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ImageRejected(f"That image is {len(data) / 1024 / 1024:.1f} MB — a screenshot can be up to "
                            f"{MAX_UPLOAD_BYTES // 1024 // 1024} MB.", status=413)
    try:
        source = Image.open(io.BytesIO(data), formats=list(FORMATS))
    except Image.DecompressionBombError:
        raise ImageRejected("That image is far too large in pixels to be a screenshot.")
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise ImageRejected(_NOT_AN_IMAGE)
    with source:
        fmt = source.format
        if fmt not in FORMATS:
            raise ImageRejected(_NOT_AN_IMAGE)
        width, height = source.size
        if width * height > MAX_PIXELS:
            raise ImageRejected(f"That image is {width}×{height} pixels — too large to be a screenshot.")
        if min(width, height) < MIN_SIDE:
            raise ImageRejected("That image is too small to show a UI.")
        try:
            source.seek(0)
            upright = ImageOps.exif_transpose(source)
            if fmt == "JPEG" or not _has_alpha(upright):
                upright = upright.convert("RGB")
            else:
                upright = upright.convert("RGBA")
            upright.thumbnail((MAX_LONG_SIDE, MAX_LONG_SIDE), Image.Resampling.LANCZOS)
            # A brand-new image from the raw pixels: its `info` is empty, so
            # nothing of the original's metadata can be written back out.
            clean = Image.frombytes(upright.mode, upright.size, upright.tobytes())
            out = io.BytesIO()
            clean.save(out, fmt, **_SAVE[fmt])
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
            raise ImageRejected("That image is damaged and can't be read.")
    return ProcessedImage(media_type=FORMATS[fmt], data=out.getvalue(), width=clean.width, height=clean.height,
                          original_width=width, original_height=height)
