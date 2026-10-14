"""Screenshot → script (2026-10-08): checking and cleaning an uploaded screenshot.

A screenshot is a PNG, JPEG, WebP or GIF — read from its bytes, never its name —
of at most MAX_UPLOAD_BYTES. Its pixel count is checked from the header before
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
  * it is re-encoded in its own format (a GIF as a PNG, and a WebP with
    alpha too: libwebp's alpha encode costs more than the whole decode; a
    palette image that needs no scaling keeps its palette), and the result
    must fit MAX_OUTPUT_BYTES: past it, a palette source scaled to truecolor
    goes back to 256 colours, and so does a picture with alpha to keep (a
    byte a pixel always fits at 1568 px); anything else goes lossy (a PNG as
    JPEG, a JPEG or WebP in its own format) at falling quality, and a picture
    that fits none is refused.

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
# 2560×1600 screen and peaks near the same ~110 MB (~130 MB for a detailed
# opaque one, whose WebP encode adds ~30 MB; one with alpha is stored as a
# PNG, see _encodings).
MAX_PIXELS = 1 << 24
MAX_PIXELS_BY_FORMAT = {"WEBP": 1 << 22}
_STRIP_ROWS = 256
MIN_SIDE = 16
# What is stored and sent to the model.
FORMATS = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
# Accepted too: Claude reads only a GIF's first frame, so that frame is kept, as a PNG.
_STORED_AS = {"GIF": "PNG"}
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
# What one stored screenshot may weigh. Anthropic measures an image by its
# base64 string: 10 MB on its own API, 5 MB on Amazon Bedrock and Google Cloud.
# 3.75 MB is 5,000,000 characters of base64, under both. The upload's size
# says nothing about the output's: the first version turned a 2.5 MB palette
# PNG into a 7.4 MB truecolor one (9.8 MB of base64).
MAX_OUTPUT_BYTES = 3_750_000
_LOSSY_QUALITIES = (80, 65, 50)
_NOT_AN_IMAGE = "That isn't a PNG, JPEG, WebP or GIF image."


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


def _encodings(image: Image.Image, fmt: str, alpha: bool, transparency, requantize: bool):
    """What to try, smallest loss first: `fmt` as it is (a palette image keeps
    its palette and see-through entries), 256 colours for a palette source
    scaled to truecolor or a picture with alpha to keep, then lossy — a JPEG
    or an opaque WebP in its own format, a PNG as JPEG — at falling quality.
    Nothing is encoded as WebP with alpha: libwebp took ~120 MB more than the
    whole decode to encode a 1568 px picture with alpha (a WebP source peaked
    at 145–223 MB), so a WebP with alpha to keep is stored as a PNG — 256
    colours, a byte a pixel, always fit. An alpha channel that hides nothing
    is no alpha. Lazy: each step is only built when the one before was too
    big."""
    if alpha and image.mode == "RGBA" and image.getextrema()[3] == (255, 255):
        alpha = False
        if fmt == "WEBP":
            image = image.convert("RGB")
    if alpha and fmt == "WEBP":
        fmt = "PNG"
    yield fmt, image, {**_SAVE[fmt], **({"transparency": transparency} if transparency is not None else {})}
    if requantize or (alpha and fmt == "PNG" and image.mode == "RGBA"):
        yield "PNG", image.quantize(256), _SAVE["PNG"]
    if alpha and fmt == "PNG":
        return
    lossy = fmt if fmt != "PNG" else "JPEG"
    pixels = image if image.mode == "RGB" else image.convert("RGB")
    for quality in _LOSSY_QUALITIES:
        yield lossy, pixels, {**_SAVE[lossy], "quality": quality}


def _encode(image: Image.Image, fmt: str, alpha: bool, transparency=None,
            requantize: bool = False) -> tuple[str, bytes]:
    """The first of _encodings within MAX_OUTPUT_BYTES, and the format it is
    in. Raises ImageRejected when none fits."""
    for out_fmt, pixels, options in _encodings(image, fmt, alpha, transparency, requantize):
        out = io.BytesIO()
        pixels.save(out, out_fmt, **options)
        if out.tell() <= MAX_OUTPUT_BYTES:
            return out_fmt, out.getvalue()
    raise ImageRejected("That screenshot is too detailed to send, even compressed. Crop it to the UI, or scale it "
                        "down, and try again.")


def process_image(data: bytes) -> ProcessedImage:
    """Validate, strip and downscale one screenshot. Raises ImageRejected."""
    if not data:
        raise ImageRejected("That file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ImageRejected(f"That image is {len(data) / 1024 / 1024:.1f} MB — a screenshot can be up to "
                            f"{MAX_UPLOAD_BYTES // 1024 // 1024} MB.", status=413)
    try:
        source = Image.open(io.BytesIO(data), formats=list(FORMATS) + list(_STORED_AS))
    except Image.DecompressionBombError:
        raise ImageRejected("That image is far too large in pixels to be a screenshot.")
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise ImageRejected(_NOT_AN_IMAGE)
    try:
        fmt = _SAME_AS.get(source.format, source.format)
        if fmt not in FORMATS and fmt not in _STORED_AS:
            raise ImageRejected(_NOT_AN_IMAGE)
        width, height = source.size
        limit = MAX_PIXELS_BY_FORMAT.get(fmt, MAX_PIXELS)
        if width * height > limit:
            if fmt == "WEBP":
                raise ImageRejected(f"That image is {width}×{height} pixels — a WebP screenshot can be up to "
                                    f"{limit / 1_000_000:.1f} megapixels (PNG, JPEG and GIF up to "
                                    f"{MAX_PIXELS / 1_000_000:.1f}). Crop it, scale it down or save it as PNG "
                                    "and try again.")
            raise ImageRejected(f"That image is {width}×{height} pixels — a screenshot can be up to "
                                f"{limit / 1_000_000:.1f} megapixels. Crop it or scale it down and try again.")
        if min(width, height) < MIN_SIDE:
            raise ImageRejected("That image is too small to show a UI.")
        size = _fit(width, height)
        alpha = fmt != "JPEG" and _has_alpha(source)
        palette = source.mode == "P"
        # Nothing to resample: a palette image keeps its palette (a byte a
        # pixel, and exact). Scaled, it is resampled in truecolor.
        mode = "P" if palette and size == (width, height) else "RGBA" if alpha else "RGB"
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
        # nothing of the original's metadata can be written back out. A
        # palette image's colours, and which of them are see-through, are its
        # pixels, not metadata: they are carried over.
        clean = Image.frombytes(small.mode, small.size, small.tobytes())
        transparency = None
        if clean.mode == "P":
            clean.putpalette(small.getpalette(small.palette.mode), small.palette.mode)
            transparency = small.info.get("transparency")
        out_fmt, out = _encode(clean, _STORED_AS.get(fmt, fmt), alpha, transparency,
                               requantize=palette and clean.mode != "P")
    except ImageRejected:
        raise
    except (OSError, SyntaxError, ValueError):
        raise ImageRejected("That image is damaged and can't be read.")
    return ProcessedImage(media_type=FORMATS[out_fmt], data=out, width=clean.width, height=clean.height,
                          original_width=width, original_height=height)
