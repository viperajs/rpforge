"""Screenshot → script (2026-10-08): checking and cleaning an uploaded screenshot.

A screenshot is a PNG, JPEG or WebP — read from its bytes, never its name — of
at most MAX_UPLOAD_BYTES. Its pixel count is checked from the header before
anything is decoded (decompression bombs). Then:

  * the long side is brought down to MAX_LONG_SIDE px (Claude's vision models
    read up to 2576 px, but 1568 keeps a screenshot near 1,800 input tokens)
    with no second full-size copy — the backend is one process in 512 MB, and
    the first version (orientation copy, mode copy, then resize) took 3–4× the
    decoded size: a JPEG is decoded at 1/2–1/8 scale (`draft`); anything else
    is box-reduced by a whole factor a strip of rows at a time (Pillow's own
    reduce/resize/convert each copy the whole image, RGBA premultiplied first),
    then resampled,
  * the EXIF orientation is applied to the small image (a phone photo of a
    monitor stays upright),
  * only the pixels are copied into a fresh image, so no EXIF (GPS, camera,
    owner), ICC profile, XMP or PNG text chunk survives,
  * an animation keeps its first frame (a phone's multi-picture JPEG too),
  * it is re-encoded in its own format.

Pure function over bytes in, bytes out — no I/O, no database. The endpoint runs
one at a time (main.IMAGE_PROCESSING_SLOTS).
"""
from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import ExifTags, Image, UnidentifiedImageError

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_LONG_SIDE = 1568
# Pixels in the header, before decoding: a 5 MB PNG of one colour can claim
# far more than any screenshot. 2^24 holds a 5K screen (14.7 MP) and a
# 7680×2160 super-ultrawide (16.6 MP); decoded, that is 64 MiB (Pillow keeps 4
# bytes a pixel) and ~110 MB at the peak. Pillow reads WebP only through
# libwebp's animation decoder, which takes over four times the decoded size to
# load (~265 MB for a 4096×4096 one), so a WebP gets a quarter: 2^22 holds a
# 2560×1600 screen and peaks near the same ~110 MB.
MAX_PIXELS = 1 << 24
MAX_PIXELS_BY_FORMAT = {"WEBP": 1 << 22}
_STRIP_ROWS = 256
MIN_SIDE = 16
FORMATS = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
# A phone's multi-picture JPEG (MPO) is a JPEG whose first picture is the photo.
_SAME_AS = {"MPO": "JPEG"}
_TRANSPOSE = {
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_270,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}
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


def _fit(width: int, height: int) -> tuple[int, int]:
    """The size inside MAX_LONG_SIDE × MAX_LONG_SIDE with the same aspect ratio."""
    scale = min(1.0, MAX_LONG_SIDE / max(width, height))
    return max(1, round(width * scale)), max(1, round(height * scale))


def _reduce_in_strips(image: Image.Image, factor: int, mode: str) -> Image.Image:
    """Box-reduce `image` by `factor` (area averaging) into `mode`, a strip of
    rows at a time, so the only full-size image is the decoded one. Strips are
    a whole number of blocks high, so the result is the whole-image reduce's."""
    width, height = image.size
    out = Image.new(mode, (-(-width // factor), -(-height // factor)))
    step = _STRIP_ROWS * factor
    for top in range(0, height, step):
        strip = image.crop((0, top, width, min(height, top + step)))
        if strip.mode != mode:
            strip = strip.convert(mode)
        out.paste(strip.reduce(factor), (0, top // factor))
    return out


def _reduce(image: Image.Image, size: tuple[int, int], mode: str) -> Image.Image:
    """Step one, while the decoded image is alive: a new image in `mode` at most
    twice `size` (a whole-factor box reduce, a strip at a time) — never `image`
    itself, so the caller can free the decoded one before resampling."""
    factor = min(image.width // size[0], image.height // size[1])
    if factor >= 2:
        return _reduce_in_strips(image, factor, mode)
    if image.mode != mode:
        return image.convert(mode)                            # ≤ 3136 px on the long side
    return image.copy() if image.size == size else image.resize(size, Image.Resampling.LANCZOS)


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
    try:
        fmt = _SAME_AS.get(source.format, source.format)
        if fmt not in FORMATS:
            raise ImageRejected(_NOT_AN_IMAGE)
        width, height = source.size
        limit = MAX_PIXELS_BY_FORMAT.get(fmt, MAX_PIXELS)
        if width * height > limit:
            if fmt == "WEBP":
                raise ImageRejected(f"That image is {width}×{height} pixels — a WebP screenshot can be up to "
                                    f"{limit / 1_000_000:.1f} megapixels (PNG and JPEG up to "
                                    f"{MAX_PIXELS / 1_000_000:.1f}). Crop it, scale it down or save it as PNG "
                                    "and try again.")
            raise ImageRejected(f"That image is {width}×{height} pixels — a screenshot can be up to "
                                f"{limit / 1_000_000:.1f} megapixels. Crop it or scale it down and try again.")
        if min(width, height) < MIN_SIDE:
            raise ImageRejected("That image is too small to show a UI.")
        size = _fit(width, height)
        mode = "RGB" if fmt == "JPEG" or not _has_alpha(source) else "RGBA"
        try:
            source.draft(None, size)                          # JPEG: decode at 1/2–1/8 scale; others: no-op
            # Read before decoding (a PNG keeps its EXIF after the pixels and
            # decodes here); covers an orientation stored in XMP too.
            orientation = source.getexif().get(ExifTags.Base.Orientation)
            work = _reduce(source, size, mode)
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
            raise ImageRejected("That image is damaged and can't be read.")
    finally:
        source.close()
    # The last reference: with it go the decoded pixels and, for a WebP, the
    # decoder's own buffers — before the final resample allocates anything.
    del source
    try:
        small = work if work.size == size else work.resize(size, Image.Resampling.LANCZOS)
        if orientation in _TRANSPOSE:
            small = small.transpose(_TRANSPOSE[orientation])
        # A brand-new image from the raw pixels: its `info` is empty, so
        # nothing of the original's metadata can be written back out.
        clean = Image.frombytes(small.mode, small.size, small.tobytes())
        out = io.BytesIO()
        clean.save(out, fmt, **_SAVE[fmt])
    except (OSError, SyntaxError, ValueError):
        raise ImageRejected("That image is damaged and can't be read.")
    return ProcessedImage(media_type=FORMATS[fmt], data=out.getvalue(), width=clean.width, height=clean.height,
                          original_width=width, original_height=height)
