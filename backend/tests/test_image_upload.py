"""Screenshot → script (2026-10-08): uploading a screenshot (image_upload.py),
keeping it for at most 24 hours (image_store.py, the sweeper) and sending it
to the model with a plan or build turn (ai_generator, main._chat_build).

The Anthropic client is faked — nothing here calls the API.

Run directly:  python3 tests/test_image_upload.py
"""
import asyncio
import base64
import io
import json
import os
import random
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin
from sqlalchemy import create_engine
from sqlalchemy import inspect as sa_inspect
from sqlalchemy import text as sa_text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import ai_generator
import image_store
import image_upload
import main
import rate_limit
from auth import get_current_user
from image_upload import ImageRejected, process_image
from models import Base, ChatMessage, Generation, UploadedImage, User, _migrate_uploaded_image_position, get_db
from stream_client import FakeAnthropic, FakeMessageStream


# These suites test the planner. The questions the Plan step asks before a
# vague first plan (first_build.py) have their own suite, test_first_build.py.
_no_questions = mock.patch.object(main, "_plan_gate", return_value=None)


def setUpModule():
    _no_questions.start()


def tearDownModule():
    _no_questions.stop()


def picture(fmt="PNG", size=(800, 450), mode="RGB", **save):
    im = Image.new(mode, size, (30, 120, 200) if mode == "RGB" else (30, 120, 200, 128))
    for x in range(0, size[0], 50):            # some detail, so encoders have work to do
        for y in range(0, size[1], 50):
            im.putpixel((x, y), (255, 255, 255) if mode == "RGB" else (255, 255, 255, 255))
    buf = io.BytesIO()
    im.save(buf, fmt, **save)
    return buf.getvalue()


def exif_bytes(orientation=None):
    exif = Image.Exif()
    exif[0x010F] = "SecretCamera"                # Make
    exif[0x0131] = "PhotoTool 9"                 # Software
    exif[0x013B] = "Jane Owner"                  # Artist
    if orientation:
        exif[0x0112] = orientation
    return exif.tobytes()


def huge_png_header(width, height):
    """A tiny valid PNG whose header claims width × height pixels."""
    raw = zlib.compress(b"\x00\x00\x00\x00")
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")


def palette_png(side, seed=1, transparency=None):
    """A palette PNG of noise: 2.5 MB at 1568², which came out of the first
    version as a 7.4 MB truecolor PNG (9.8 MB of base64)."""
    rnd = random.Random(seed)
    im = Image.frombytes("P", (side, side), rnd.randbytes(side * side))
    im.putpalette(rnd.randbytes(768))
    buf = io.BytesIO()
    im.save(buf, "PNG", **({"transparency": transparency} if transparency is not None else {}))
    return buf.getvalue()


def noise_png(size, mode="RGB", seed=2):
    """Truecolor noise: a PNG can't compress it, so it is as big as its pixels."""
    rnd = random.Random(seed)
    buf = io.BytesIO()
    Image.frombytes(mode, size, rnd.randbytes(size[0] * size[1] * len(mode))).save(buf, "PNG")
    return buf.getvalue()


def blocks_png(side, block, opaque=False, seed=7):
    """`block`-px squares of random colour and alpha (alpha 255 when `opaque`):
    detailed enough that, shrunk to 1568 px, it no longer fits MAX_OUTPUT_BYTES
    as truecolor, while the upload itself stays under 5 MB."""
    n = -(-side // block)
    raw = bytearray(random.Random(seed).randbytes(n * n * 4))
    if opaque:
        raw[3::4] = b"\xff" * (n * n)
    im = Image.frombytes("RGBA", (n, n), bytes(raw)).resize((n * block, n * block), Image.Resampling.NEAREST)
    buf = io.BytesIO()
    im.crop((0, 0, side, side)).save(buf, "PNG", optimize=True)
    return buf.getvalue()


def blocks_webp(side, block, quality, seed=7):
    """blocks_png's picture as a lossy WebP with alpha: at 2048² (the WebP
    pixel cap) and 3 px blocks, 3 MB."""
    im = Image.open(io.BytesIO(blocks_png(side, block, seed=seed)))
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=quality)
    return buf.getvalue()


def gif_bytes(size=(320, 200), frames=((255, 0, 0),), transparency=None):
    images = [Image.new("RGB", size, c) for c in frames]
    for im in images:
        for x in range(0, size[0], 20):
            im.putpixel((x, x % size[1]), (255, 255, 255))
    buf = io.BytesIO()
    extra = {"transparency": transparency} if transparency is not None else {}
    images[0].save(buf, "GIF", save_all=len(images) > 1, append_images=images[1:], duration=100, **extra)
    return buf.getvalue()


def as_sent(out):
    """What the Anthropic API measures: the image's base64 string."""
    return len(base64.b64encode(out.data))


class ProcessTest(unittest.TestCase):
    def test_png_jpeg_and_webp_are_accepted_by_their_bytes(self):
        for fmt, media in (("PNG", "image/png"), ("JPEG", "image/jpeg"), ("WEBP", "image/webp")):
            out = process_image(picture(fmt))
            self.assertEqual(out.media_type, media, fmt)
            self.assertEqual((out.width, out.height), (800, 450))
            self.assertEqual(Image.open(io.BytesIO(out.data)).format, fmt)

    def test_other_formats_and_non_images_are_refused(self):
        for data in (picture("BMP"), picture("TIFF"), b"<svg xmlns='http://www.w3.org/2000/svg'/>",
                     b"just text", b"\x89PNG\r\n\x1a\n" + b"\x00" * 40):
            with self.assertRaises(ImageRejected) as ctx:
                process_image(data)
            self.assertEqual(str(ctx.exception), "That isn't a PNG, JPEG, WebP or GIF image.")
        with self.assertRaises(ImageRejected):
            process_image(b"")

    def test_a_gif_is_accepted_by_its_bytes_and_stored_as_a_png(self):
        """Claude reads GIFs too, but only their first frame: the first frame is
        what is kept, as a PNG."""
        out = process_image(gif_bytes(frames=((255, 0, 0), (0, 255, 0))))
        self.assertEqual((out.media_type, out.width, out.height), ("image/png", 320, 200))
        im = Image.open(io.BytesIO(out.data))
        self.assertEqual((im.format, getattr(im, "n_frames", 1)), ("PNG", 1))
        self.assertEqual(im.convert("RGB").getpixel((5, 5)), (255, 0, 0))        # the first frame
        big = process_image(gif_bytes(size=(3000, 1500)))
        self.assertEqual((big.media_type, big.width, big.height), ("image/png", 1568, 784))

    def test_a_gifs_transparency_is_kept(self):
        im = Image.new("P", (200, 100), 0)
        im.putpalette([255, 0, 0, 0, 0, 255] + [0] * 762)
        im.paste(1, (0, 0, 100, 100))
        buf = io.BytesIO()
        im.save(buf, "GIF", transparency=0)
        out = Image.open(io.BytesIO(process_image(buf.getvalue()).data)).convert("RGBA")
        self.assertEqual(out.getpixel((150, 50))[3], 0)                          # see-through stays so
        self.assertEqual(out.getpixel((50, 50)), (0, 0, 255, 255))

    def test_gif_bombs_are_refused_before_decoding(self):
        def claiming(width, height, frame=False):
            data = bytearray(gif_bytes(size=(64, 64)))
            if frame:      # the first frame's own size, past the logical screen
                at = data.index(b"\x2c\x00\x00\x00\x00")
                struct.pack_into("<HH", data, at + 5, width, height)
            else:
                struct.pack_into("<HH", data, 6, width, height)
            return bytes(data)

        for data, words in ((claiming(7000, 7000), "megapixels"), (claiming(5000, 4000, frame=True), "megapixels"),
                            (claiming(65535, 65535), "too large")):
            with self.assertRaises(ImageRejected) as ctx:
                process_image(data)
            self.assertIn(words, str(ctx.exception))

    def test_a_palette_png_never_grows_past_what_the_api_takes(self):
        """The first version turned a palette PNG into a truecolor one: a 2.5 MB
        upload became 7.4 MB, 9.8 MB of base64, and Anthropic refuses an image
        over 5 MB of base64 on Bedrock and Google Cloud (10 MB on its own API) —
        the planner treated that 400 as an outage and every build failed."""
        source = palette_png(1568)
        self.assertLess(len(source), image_upload.MAX_UPLOAD_BYTES)
        out = process_image(source)
        self.assertLessEqual(as_sent(out), 5_000_000)
        self.assertLessEqual(len(out.data), image_upload.MAX_OUTPUT_BYTES)
        im = Image.open(io.BytesIO(out.data))
        self.assertEqual((out.media_type, im.format, im.mode), ("image/png", "PNG", "P"))      # still a palette
        original = Image.open(io.BytesIO(source)).convert("RGB")
        self.assertEqual(im.convert("RGB").tobytes(), original.tobytes())                     # and lossless

    def test_a_palette_png_that_is_scaled_down_stays_small(self):
        for transparency in (None, 0):
            out = process_image(palette_png(1700, transparency=transparency))
            self.assertEqual((out.width, out.height), (1568, 1568))
            self.assertLessEqual(as_sent(out), 5_000_000)
            im = Image.open(io.BytesIO(out.data))
            self.assertEqual(out.media_type, image_upload.FORMATS[im.format])      # says what was written
            self.assertEqual(image_upload._has_alpha(im), transparency is not None)

    def test_noise_at_the_upload_cap_is_compressed_to_fit(self):
        """A PNG can't shrink noise: one just under the 5 MB upload cap stays
        that big, so it goes lossy — JPEG when it's opaque — or, to keep alpha,
        to 256 colours (a byte a pixel always fits; WebP took ~120 MB more to
        encode than the whole decode)."""
        for mode, side, media, stored in (("RGB", 1310, "image/jpeg", "RGB"), ("RGBA", 1140, "image/png", "P")):
            source = noise_png((side, side), mode)
            self.assertLess(len(source), image_upload.MAX_UPLOAD_BYTES)
            self.assertGreater(len(source), image_upload.MAX_OUTPUT_BYTES)
            out = process_image(source)
            self.assertLessEqual(as_sent(out), 5_000_000, mode)
            im = Image.open(io.BytesIO(out.data))
            self.assertEqual((out.media_type, image_upload.FORMATS[im.format]), (media, media))
            self.assertEqual((im.size, im.mode), ((side, side), stored))
            self.assertEqual(image_upload._has_alpha(im), mode == "RGBA")

    def test_a_lossy_screenshot_too_big_drops_its_quality_in_its_own_format(self):
        """A JPEG or an opaque WebP over the limit at quality 90 is saved again
        at a lower quality, in its own format."""
        for fmt, mode, media in (("JPEG", "RGB", "image/jpeg"), ("WEBP", "RGB", "image/webp")):
            source = io.BytesIO()
            Image.frombytes(mode, (600, 600), random.Random(3).randbytes(600 * 600 * len(mode))).save(
                source, fmt, quality=95)
            natural = len(process_image(source.getvalue()).data)
            with mock.patch.object(image_upload, "MAX_OUTPUT_BYTES", natural - 1):
                out = process_image(source.getvalue())
            self.assertLess(len(out.data), natural, fmt)
            im = Image.open(io.BytesIO(out.data))
            self.assertEqual((out.media_type, im.format, im.mode), (media, fmt, mode))

    def test_a_webp_with_alpha_is_stored_as_a_png(self):
        """libwebp took ~120 MB more than the whole decode to encode a 1568 px
        picture with alpha: a 3 MB WebP at its pixel cap peaked at 223 MB
        (2026-10-10). A WebP with alpha to keep is stored as a PNG — exact
        when it fits, else 256 colours with the alpha — and one whose alpha
        hides nothing stays a WebP, without the alpha channel."""
        out = process_image(picture("WEBP", mode="RGBA", lossless=True))
        im = Image.open(io.BytesIO(out.data))
        self.assertEqual((out.media_type, im.format, im.mode), ("image/png", "PNG", "RGBA"))
        source = Image.open(io.BytesIO(picture("WEBP", mode="RGBA", lossless=True)))
        self.assertEqual(im.tobytes(), source.convert("RGBA").tobytes())                     # lossless

        detailed = process_image(blocks_webp(1568, 3, 90))
        self.assertLessEqual(len(detailed.data), image_upload.MAX_OUTPUT_BYTES)
        im = Image.open(io.BytesIO(detailed.data))
        self.assertEqual((detailed.media_type, im.format, im.mode), ("image/png", "PNG", "P"))
        self.assertTrue(image_upload._has_alpha(im))

        # libwebp writes no alpha that hides nothing, so this one is built here.
        fmt, data = image_upload._encode(Image.new("RGBA", (800, 450), (30, 120, 200, 255)), "WEBP", True)
        im = Image.open(io.BytesIO(data))
        self.assertEqual((fmt, im.format, im.mode), ("WEBP", "WEBP", "RGB"))

    def test_an_image_that_fits_no_encoding_is_refused_cleanly(self):
        with mock.patch.object(image_upload, "MAX_OUTPUT_BYTES", 5000):
            with self.assertRaises(ImageRejected) as ctx:
                process_image(noise_png((400, 400)))
        self.assertEqual(ctx.exception.status, 400)
        self.assertIn("too detailed", str(ctx.exception))

    def test_damaged_images_are_refused_never_a_crash(self):
        """Truncated, bit-flipped, zero-sized, claiming huge sizes, garbage after
        a good header: each is refused with a message (or still read), never a
        500."""
        samples = {"PNG": picture("PNG", size=(120, 80)), "JPEG": picture("JPEG", size=(120, 80), exif=exif_bytes(6)),
                   "WEBP": picture("WEBP", size=(120, 80)), "GIF": gif_bytes(size=(120, 80), frames=((9, 9, 9),) * 2)}
        rnd = random.Random(5)
        cases = []
        for fmt, data in samples.items():
            cases += [data[:cut] for cut in (1, 3, 6, 8, 12, 16, 24, 33, 40, 60, len(data) // 2, len(data) - 2)]
            cases.append(data[:30] + rnd.randbytes(4000))
            for _ in range(60):
                flipped = bytearray(data)
                for _ in range(rnd.randint(1, 4)):
                    flipped[rnd.randrange(min(len(data), 120))] = rnd.getrandbits(8)
                cases.append(bytes(flipped))
        for width, height in ((0, 100), (100, 0), (0, 0), (60000, 60000), (2**31 - 1, 1)):
            cases.append(huge_png_header(width, height))
            gif = bytearray(samples["GIF"])
            struct.pack_into("<HH", gif, 6, min(width, 65535), min(height, 65535))
            cases.append(bytes(gif))
        for data in cases:
            try:
                out = process_image(data)
            except ImageRejected as e:
                self.assertIn(e.status, (400, 413))
                self.assertTrue(str(e))
                continue
            self.assertLessEqual(len(out.data), image_upload.MAX_OUTPUT_BYTES)

    def test_over_five_megabytes_is_413(self):
        self.assertEqual(image_upload.MAX_UPLOAD_BYTES, 5 * 1024 * 1024)
        with self.assertRaises(ImageRejected) as ctx:
            process_image(b"\x89PNG" + b"\x00" * image_upload.MAX_UPLOAD_BYTES)
        self.assertEqual(ctx.exception.status, 413)

    def test_decompression_bombs_are_refused_before_decoding(self):
        for w, h in ((4097, 4096), (7000, 7000), (30000, 30000)):   # ours; 900 MP: Pillow's own guard
            with self.assertRaises(ImageRejected, msg=(w, h)) as ctx:
                process_image(huge_png_header(w, h))
            self.assertIn("megapixels" if w < 30000 else "too large", str(ctx.exception))
        self.assertEqual(image_upload.MAX_PIXELS, 4096 * 4096)      # a 5K screen and a 7680×2160 one fit

    def test_tiny_images_are_refused(self):
        with self.assertRaises(ImageRejected):
            process_image(picture(size=(10, 300)))

    def test_long_side_is_brought_down_to_1568(self):
        out = process_image(picture(size=(3000, 2000)))
        self.assertEqual((out.width, out.height), (1568, 1045))
        self.assertEqual((out.original_width, out.original_height), (3000, 2000))
        tall = process_image(picture("JPEG", size=(1000, 4000)))
        self.assertEqual((tall.width, tall.height), (392, 1568))
        small = process_image(picture(size=(640, 360)))
        self.assertEqual((small.width, small.height), (640, 360))          # never upscaled

    def test_exif_is_stripped_and_orientation_applied(self):
        out = process_image(picture("JPEG", size=(800, 400), exif=exif_bytes(orientation=6)))
        self.assertEqual((out.width, out.height), (400, 800))             # rotated upright
        im = Image.open(io.BytesIO(out.data))
        self.assertEqual(dict(im.getexif()), {})
        self.assertNotIn("exif", im.info)
        self.assertNotIn(b"SecretCamera", out.data)
        self.assertNotIn(b"Jane Owner", out.data)

    def test_webp_exif_and_icc_are_stripped(self):
        from PIL import ImageCms
        icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        out = process_image(picture("WEBP", exif=exif_bytes(), icc_profile=icc))
        im = Image.open(io.BytesIO(out.data))
        self.assertNotIn("exif", im.info)
        self.assertNotIn("icc_profile", im.info)
        self.assertNotIn(b"SecretCamera", out.data)

    def test_png_text_chunks_and_icc_are_stripped(self):
        from PIL import ImageCms
        info = PngImagePlugin.PngInfo()
        info.add_text("Author", "Jane Owner")
        info.add_text("Comment", "server ip 10.0.0.7")
        icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        out = process_image(picture("PNG", pnginfo=info, icc_profile=icc, exif=exif_bytes()))
        im = Image.open(io.BytesIO(out.data))
        for key in ("Author", "Comment", "icc_profile", "exif"):
            self.assertNotIn(key, im.info)
        self.assertNotIn(b"Jane Owner", out.data)
        self.assertNotIn(b"10.0.0.7", out.data)

    def test_transparency_kept_for_png_and_webp(self):
        out = process_image(picture("PNG", mode="RGBA"))
        self.assertEqual(Image.open(io.BytesIO(out.data)).mode, "RGBA")
        jpeg = process_image(picture("JPEG"))
        self.assertEqual(Image.open(io.BytesIO(jpeg.data)).mode, "RGB")

    def test_png_orientation_is_applied_too(self):
        out = process_image(picture("PNG", size=(800, 400), exif=exif_bytes(orientation=8)))
        self.assertEqual((out.width, out.height), (400, 800))
        self.assertNotIn(b"SecretCamera", out.data)

    def test_a_phones_multi_picture_jpeg_is_a_jpeg(self):
        photo = Image.new("RGB", (2400, 1600), (200, 30, 30))
        depth = Image.new("RGB", (2400, 1600), (30, 200, 30))
        buf = io.BytesIO()
        photo.save(buf, "MPO", save_all=True, append_images=[depth], exif=exif_bytes())
        self.assertEqual(Image.open(io.BytesIO(buf.getvalue())).format, "MPO")
        out = process_image(buf.getvalue())
        self.assertEqual((out.media_type, out.width, out.height), ("image/jpeg", 1568, 1045))
        im = Image.open(io.BytesIO(out.data))
        self.assertEqual((im.format, getattr(im, "n_frames", 1)), ("JPEG", 1))
        self.assertGreater(im.getpixel((10, 10))[0], 150)                  # the photo, not the second picture
        self.assertNotIn(b"SecretCamera", out.data)

    @unittest.skipUnless(sys.platform in ("darwin", "linux"), "peak memory is read with getrusage")
    def test_a_screenshot_at_the_pixel_cap_decodes_without_extra_full_size_copies(self):
        """The backend is one process in 512 MB and decodes one upload at a time.
        The first version kept the decoded image, an orientation copy and a mode
        copy at full size before shrinking: at 16.7 MP a JPEG took 209 MB and an
        RGBA PNG 238 MB; a 40 MP WebP (a 1 KB file can claim that) about 1 GB.
        Measured in a fresh process, so nothing this suite allocated counts."""
        cases = {                       # format: (mode, size at its cap, peak limit in MB)
            "JPEG": ("RGB", (4096, 4096), 100),         # decoded at a fraction of its size (draft)
            "PNG": ("RGBA", (4096, 4096), 150),         # decoded in full once, reduced a strip at a time
            "WEBP": ("RGBA", (4096, 1024), 150),        # libwebp's decoder: a quarter of the pixels
            "WEBP square": ("RGBA", (2048, 2048), 150),  # shrunk to 1568², not 1568×392: a real encode
            "GIF": ("RGB", (4096, 4096), 100),          # decoded as a palette, a byte a pixel
        }
        for name, (mode, size, limit_mb) in cases.items():
            fmt = name.split()[0]
            self.assertEqual(size[0] * size[1], image_upload.MAX_PIXELS_BY_FORMAT.get(fmt, image_upload.MAX_PIXELS))
            peak, width, _ = self.peak(picture(fmt, size=size, mode=mode))
            self.assertEqual(width, 1568)
            self.assertLess(peak / 2**20, limit_mb, f"{name}: {peak / 2**20:.0f} MB at the cap")

    @unittest.skipUnless(sys.platform in ("darwin", "linux"), "peak memory is read with getrusage")
    def test_a_detailed_png_at_the_pixel_cap_fits_without_a_costly_encode(self):
        """A PNG too detailed to fit MAX_OUTPUT_BYTES once shrunk goes down the
        encoding ladder, and that must stay within the same peak: libwebp took
        ~120 MB more to encode a 1568 px picture with alpha, 198–258 MB in all
        for a 2–4 MB upload at the cap — and an opaque RGBA one went to WebP too."""
        for opaque, media in ((False, "image/png"), (True, "image/jpeg")):
            for block in (5, 7):
                with self.subTest(opaque=opaque, block=block):
                    data = blocks_png(4096, block, opaque=opaque)
                    self.assertLess(len(data), image_upload.MAX_UPLOAD_BYTES)
                    peak, width, media_type = self.peak(data)
                    self.assertLess(peak / 2**20, 150, f"{peak / 2**20:.0f} MB at the cap")
                    self.assertEqual((width, media_type), (1568, media))

    @unittest.skipUnless(sys.platform in ("darwin", "linux"), "peak memory is read with getrusage")
    def test_a_detailed_webp_with_alpha_at_its_pixel_cap_fits_without_a_costly_encode(self):
        """The same for a WebP source (2026-10-10): kept in its own format, its
        alpha went through libwebp's alpha encode, up to four times down the
        quality ladder — 197–227 MB for a 0.3–4 MB upload at the 2048² cap, and
        146 MB at 1568², the size the browser's own shrink sends."""
        for side, block, quality in ((2048, 3, 75), (2048, 8, 90), (1568, 3, 90)):
            with self.subTest(side=side, block=block):
                data = blocks_webp(side, block, quality)
                self.assertLess(len(data), image_upload.MAX_UPLOAD_BYTES)
                peak, width, media_type = self.peak(data)
                self.assertLess(peak / 2**20, 150, f"{peak / 2**20:.0f} MB at the cap")
                self.assertEqual((width, media_type), (1568, "image/png"))

    def peak(self, data):
        """process_image(data) in a fresh process, so nothing this suite
        allocated counts: (peak bytes it added, output width, media type)."""
        probe = ("import resource, sys\n"
                 "sys.path.insert(0, sys.argv[1])\n"
                 "import image_upload\n"
                 "data = open(sys.argv[2], 'rb').read()\n"
                 "unit = 1 if sys.platform == 'darwin' else 1024\n"
                 "before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * unit\n"
                 "out = image_upload.process_image(data)\n"
                 "print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * unit - before, out.width, out.media_type)\n")
        backend = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
        with tempfile.NamedTemporaryFile() as f:
            f.write(data)
            f.flush()
            done = subprocess.run([sys.executable, "-c", probe, backend, f.name],
                                  capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        peak, width, media_type = done.stdout.split()
        return int(peak), int(width), media_type

    def test_webp_has_its_own_pixel_cap(self):
        buf = io.BytesIO()
        Image.new("RGB", (4096, 1025), (30, 120, 200)).save(buf, "WEBP")
        with self.assertRaises(ImageRejected) as ctx:
            process_image(buf.getvalue())
        self.assertIn("save it as PNG", str(ctx.exception))
        self.assertEqual(process_image(picture("PNG", size=(4096, 1025))).width, 1568)

    def test_strip_reduction_matches_the_whole_image_reduce(self):
        im = Image.new("RGBA", (1000, 700))
        for x in range(0, 1000, 7):
            for y in range(0, 700, 5):
                im.putpixel((x, y), ((x * 3) % 256, (y * 5) % 256, 90, (x + y) % 256))
        with mock.patch.object(image_upload, "_STRIP_ROWS", 16):         # many strips, a partial last one
            strips = image_upload._reduce_in_strips(im, 3, "RGBA")
        whole = im.reduce(3)
        self.assertEqual(strips.size, whole.size)
        self.assertEqual(strips.tobytes(), whole.tobytes())
        palette = im.convert("P", palette=Image.Palette.ADAPTIVE)
        with mock.patch.object(image_upload, "_STRIP_ROWS", 16):
            converted = image_upload._reduce_in_strips(palette, 2, "RGB")
        self.assertEqual(converted.tobytes(), palette.convert("RGB").reduce(2).tobytes())

    def test_an_animation_keeps_its_first_frame(self):
        frames = [Image.new("RGB", (200, 100), c) for c in ((255, 0, 0), (0, 255, 0))]
        buf = io.BytesIO()
        frames[0].save(buf, "WEBP", save_all=True, append_images=frames[1:], duration=100)
        out = process_image(buf.getvalue())
        im = Image.open(io.BytesIO(out.data))
        self.assertEqual(getattr(im, "n_frames", 1), 1)
        self.assertEqual(im.convert("RGB").getpixel((5, 5))[0], 255)


# ─── Endpoints, storage, expiry ───────────────────────────────────────────────

def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


class ImageApiBase(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.user_id = self._user("img@test.io")
        self.as_user = self.user_id

        def override_db():
            try:
                yield self.db
            finally:
                self.db.close()

        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.db.get(User, self.as_user)
        self.client = TestClient(main.app)
        for limiter in (rate_limit.generate_user_limiter, rate_limit.generate_ip_limiter, rate_limit.api_limiter,
                        rate_limit.image_upload_user_limiter, rate_limit.image_upload_ip_limiter):
            limiter.reset()

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def _user(self, email, credits=5, verified=True):
        u = User(email=email, password_hash="x", credits=credits, generations_used=0, email_verified=verified)
        self.db.add(u)
        self.db.commit()
        return u.id

    def upload(self, data=None, name="shot.png", content_type="image/png"):
        return self.client.post("/uploads/images",
                                files={"file": (name, data if data is not None else picture(), content_type)})


class UploadEndpointTest(ImageApiBase):
    def test_upload_read_and_delete(self):
        r = self.upload(picture("JPEG", size=(2400, 1200), exif=exif_bytes()), "shot.jpg", "image/jpeg")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual((body["media_type"], body["width"], body["height"], body["available"]),
                         ("image/jpeg", 1568, 784, True))
        self.assertNotIn("data", body)
        got = self.client.get(f"/uploads/images/{body['id']}")
        self.assertEqual(got.status_code, 200)
        self.assertEqual(got.headers["content-type"], "image/jpeg")
        self.assertIn("no-store", got.headers["cache-control"])
        self.assertNotIn(b"SecretCamera", got.content)
        self.assertEqual(self.client.delete(f"/uploads/images/{body['id']}").json(), {"deleted": True})
        self.assertEqual(self.client.get(f"/uploads/images/{body['id']}").status_code, 404)
        row = self.db.get(UploadedImage, body["id"])
        self.assertIsNone(row.data)
        self.assertIsNotNone(row.deleted_at)

    def test_the_type_comes_from_the_bytes_not_the_name(self):
        r = self.upload(picture("PNG"), "photo.jpg", "image/jpeg")
        self.assertEqual(r.json()["media_type"], "image/png")
        r = self.upload(b"GIF89a" + b"\x00" * 50, "shot.png", "image/png")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["detail"]["error"], "bad_image")

    def test_over_five_megabytes_is_refused(self):
        r = self.upload(b"\x89PNG" + os.urandom(image_upload.MAX_UPLOAD_BYTES + 100))
        self.assertEqual(r.status_code, 413)

    def test_a_screenshot_over_the_2_mb_body_cap_is_accepted(self):
        """The upload route has its own body limit (a 5 MB file + the multipart
        envelope); every other route stops at 2 MB."""
        data = noise_png((900, 900))
        self.assertGreater(len(data), main.MAX_BODY_BYTES)
        self.assertLess(len(data), image_upload.MAX_UPLOAD_BYTES)
        r = self.upload(data)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["width"], r.json()["height"]), (900, 900))

    def test_a_body_over_the_upload_limit_is_refused_before_the_route(self):
        self.assertEqual(main.MAX_IMAGE_UPLOAD_BODY, 5_306_880)
        with mock.patch.object(image_upload, "process_image") as processed:
            r = self.upload(b"\x89PNG" + os.urandom(main.MAX_IMAGE_UPLOAD_BODY))
        self.assertEqual(r.status_code, 413)
        self.assertEqual(r.json()["detail"], f"Request body too large (over {main.MAX_IMAGE_UPLOAD_BODY} bytes).")
        processed.assert_not_called()

    def test_a_gif_upload_comes_back_as_a_png(self):
        r = self.upload(gif_bytes(), "anim.gif", "image/gif")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["media_type"], "image/png")
        got = self.client.get(f"/uploads/images/{r.json()['id']}")
        self.assertEqual((got.headers["content-type"], got.content[:8]), ("image/png", b"\x89PNG\r\n\x1a\n"))

    def test_damaged_uploads_are_400_not_500(self):
        good = picture("PNG")
        for data in (good[:20], good[:33] + os.urandom(2000), huge_png_header(0, 50), gif_bytes()[:30],
                     b"RIFF\x00\x00\x00\x00WEBPVP8X", b"\xff\xd8\xff\xe0" + os.urandom(500)):
            r = self.upload(data)
            self.assertEqual(r.status_code, 400, data[:12])
            self.assertEqual(r.json()["detail"]["error"], "bad_image")
            self.assertTrue(r.json()["detail"]["message"])

    def test_only_the_owner_can_read_or_delete(self):
        image_id = self.upload().json()["id"]
        self.as_user = self._user("other@test.io")
        self.assertEqual(self.client.get(f"/uploads/images/{image_id}").status_code, 404)
        self.assertEqual(self.client.delete(f"/uploads/images/{image_id}").status_code, 404)
        self.assertIsNotNone(self.db.get(UploadedImage, image_id).data)

    def test_unverified_accounts_cannot_upload(self):
        self.as_user = self._user("new@test.io", verified=False)
        r = self.upload()
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["detail"]["error"], "email_unverified")

    def test_waiting_screenshots_make_room_instead_of_locking_the_user_out(self):
        """Screenshots left behind by a thread switch or a reload are no longer on
        screen; refusing new ones left the user nothing to remove for 24 hours."""
        ids = [self.upload().json()["id"] for _ in range(image_store.MAX_PENDING_IMAGES)]
        sent = self.upload()
        self.assertEqual(sent.status_code, 200, sent.text)
        sent = sent.json()["id"]
        self.assertEqual(self.client.get(f"/uploads/images/{ids[0]}").status_code, 404)  # the oldest went
        cid = self.client.post("/chat/conversations", json={}).json()["id"]
        msg = main.chat_store.add_message(self.db, cid, "user", "text", "a shop UI like this")
        image_store.attach(self.db, [self.db.get(UploadedImage, sent)], cid, msg.id)    # sent: never evicted
        newer = [self.upload().json()["id"] for _ in range(2)]        # one fits again, the next makes room
        self.assertEqual(self.client.get(f"/uploads/images/{ids[1]}").status_code, 404)
        for image_id in ids[2:] + [sent] + newer:
            self.assertEqual(self.client.get(f"/uploads/images/{image_id}").status_code, 200, image_id)
        waiting = (self.db.query(UploadedImage)
                   .filter(UploadedImage.message_id.is_(None), UploadedImage.deleted_at.is_(None)).count())
        self.assertEqual(waiting, image_store.MAX_PENDING_IMAGES)
        self.as_user = self._user("other@test.io")                         # someone else's are untouched
        self.upload()
        self.as_user = self.user_id
        self.assertEqual(self.client.get(f"/uploads/images/{ids[2]}").status_code, 200)

    def test_a_refused_upload_evicts_nothing(self):
        ids = [self.upload().json()["id"] for _ in range(image_store.MAX_PENDING_IMAGES)]
        self.assertEqual(self.upload(b"GIF89a" + b"\x00" * 50).status_code, 400)
        self.assertEqual(self.client.get(f"/uploads/images/{ids[0]}").status_code, 200)

    def test_uploads_decode_one_at_a_time(self):
        running, most = 0, 0
        real = image_upload.process_image

        def slow(data):
            nonlocal running, most
            running += 1
            most = max(most, running)
            import time
            time.sleep(0.05)
            running -= 1
            return real(data)

        async def three():
            return await asyncio.gather(*(main._process_image_upload(picture()) for _ in range(3)))

        with mock.patch.object(image_upload, "process_image", slow), \
                mock.patch.object(main, "_image_processing", asyncio.Semaphore(main.IMAGE_PROCESSING_SLOTS)):
            done = asyncio.run(three())
        self.assertEqual(len(done), 3)
        self.assertEqual((main.IMAGE_PROCESSING_SLOTS, most), (1, 1))

    def test_checking_a_screenshot_does_not_read_its_bytes(self):
        image_id = self.upload().json()["id"]
        self.db.expire_all()
        rows = image_store.check_claim(self.db, self.user_id, [image_id])
        self.assertIn("data", sa_inspect(rows[0]).unloaded)

    def test_upload_rate_limit(self):
        with mock.patch.object(rate_limit.image_upload_user_limiter, "limit", 2):
            self.upload()
            self.upload()
            self.assertEqual(self.upload().status_code, 429)


class ExpiryTest(ImageApiBase):
    def test_unused_images_expire_24h_after_upload(self):
        image_id = self.upload().json()["id"]
        row = self.db.get(UploadedImage, image_id)
        self.assertEqual(row.expires_at - row.created_at, timedelta(hours=24))
        later = row.created_at + timedelta(hours=24, seconds=1)
        self.assertIsNone(image_store.get_owned_live(self.db, self.user_id, image_id, now=later))
        self.assertEqual(image_store.purge_expired(self.db, now=later), 1)
        row = self.db.get(UploadedImage, image_id)
        self.assertIsNone(row.data)
        self.assertEqual(image_store.purge_expired(self.db, now=later), 0)

    def test_used_images_go_within_24h_of_the_generation_finishing(self):
        image_id = self.upload().json()["id"]
        finished = datetime.utcnow() + timedelta(hours=20)                 # a late build
        image_store.mark_used(self.db, [image_id], generation_id=7, finished_at=finished)
        row = self.db.get(UploadedImage, image_id)
        self.assertEqual(row.generation_id, 7)
        deadline = finished + image_store.IMAGE_TTL_AFTER_USE + timedelta(seconds=image_store.SWEEP_INTERVAL_SECONDS)
        self.assertLess(deadline - finished, timedelta(hours=24))
        self.assertEqual(image_store.purge_expired(self.db, now=finished + timedelta(hours=23)), 0)
        self.assertEqual(image_store.purge_expired(self.db, now=finished + image_store.IMAGE_TTL_AFTER_USE), 1)

    def test_the_sweeper_purges(self):
        image_id = self.upload().json()["id"]
        self.db.get(UploadedImage, image_id).expires_at = datetime.utcnow() - timedelta(seconds=1)
        self.db.commit()
        with mock.patch.object(main, "SessionLocal", lambda: self.db):
            self.assertEqual(main._purge_images_once(), 1)

    def test_deleting_a_chat_or_a_user_deletes_their_screenshots(self):
        cid = self.client.post("/chat/conversations", json={}).json()["id"]
        image_id = self.upload().json()["id"]
        msg = main.chat_store.add_message(self.db, cid, "user", "text", "a shop UI like this")
        image_store.attach(self.db, [self.db.get(UploadedImage, image_id)], cid, msg.id)
        self.assertEqual(self.client.delete(f"/chat/conversations/{cid}").status_code, 200)
        self.assertIsNone(self.db.get(UploadedImage, image_id))
        self.upload()
        image_store.delete_for_user(self.db, self.user_id)
        self.db.commit()
        self.assertEqual(self.db.query(UploadedImage).count(), 0)


LEGAL_PAGE = Path(__file__).resolve().parents[2] / "frontend-react/src/pages/Legal.tsx"


def privacy_section(heading):
    """One section's text from the Privacy Policy (pages/Legal.tsx), or ''."""
    privacy = LEGAL_PAGE.read_text().split("privacy: {", 1)[1]
    found = re.search(r"\['" + re.escape(heading) + r"', '((?:[^'\\]|\\.)*)'\]", privacy)
    return found.group(1) if found else ""


class PrivacyPolicyTest(unittest.TestCase):
    """Until 2026-10-09 the Privacy Policy never mentioned screenshots: not that
    Anthropic reads them, nor what is stripped, nor when they are deleted."""

    def test_the_policy_states_what_happens_to_a_screenshot(self):
        text = privacy_section("Screenshots")
        hours = lambda kept: f"{kept.total_seconds() / 3600:g} hours"
        self.assertIn(f"{hours(image_store.IMAGE_TTL_UNUSED)} after upload", text)
        self.assertIn(f"{hours(image_store.IMAGE_TTL_AFTER_USE)} after the last build", text)
        self.assertIn(f"every {image_store.SWEEP_INTERVAL_SECONDS // 60} minutes", text)
        for fact in ("sent to Anthropic", "EXIF", "deleting the chat", "closing your account",
                     "player names", "Discord tags", "IP addresses"):
            self.assertIn(fact, text)

    def test_the_policy_says_what_a_build_keeps_from_a_screenshot(self):
        """The section listed what outlives a screenshot (format, size and
        dimensions), but a build also writes down every name it reads in one —
        logos, watermarks, author credits, web addresses — to check none was
        copied (ai_generator.SCREENSHOT_TURN_NOTE), and that line is saved with
        the build's output and outlives the chat."""
        self.assertIn("SCREENSHOT NAMES", ai_generator.SCREENSHOT_TURN_NOTE)
        text = privacy_section("Screenshots")
        for fact in ("names it reads", "kept with that plan or build", "after the screenshot is deleted"):
            self.assertIn(fact, text)


# ─── Sending screenshots to the model ─────────────────────────────────────────

PNG = {"media_type": "image/png", "data": b"\x89PNG-test-bytes"}


class CaptureClient:
    """Records the request and answers with an empty text (the call is all
    these tests look at; the empty answer then fails as unusable)."""

    def __init__(self):
        self.calls = []
        client = self

        class Stream:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            @property
            def text_stream(self):
                async def chunks():
                    if False:
                        yield ""
                return chunks()

            async def get_final_message(self):
                return SimpleNamespace(content=[SimpleNamespace(type="text", text="")], stop_reason="end_turn",
                                       usage=SimpleNamespace(input_tokens=1, output_tokens=1,
                                                             cache_read_input_tokens=0,
                                                             cache_creation_input_tokens=0))

        class Messages:
            def stream(self, **kwargs):
                client.calls.append(kwargs)
                return Stream()

        self.messages = Messages()


def capture(gen_factory):
    client = CaptureClient()

    async def drain():
        try:
            async for _ in gen_factory():
                pass
        except ai_generator.UnusableOutputError:
            pass

    with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
        asyncio.run(drain())
    return client.calls[0]


class RecordingAnthropic(FakeAnthropic):
    """FakeAnthropic that also records each call's arguments."""

    def __init__(self, *streams):
        super().__init__(*streams)
        self.calls = []
        inner, client = self.messages, self

        class Messages:
            def stream(self, **kwargs):
                client.calls.append(kwargs)
                return inner.stream(**kwargs)

        self.messages = Messages()


def answers(*texts):
    """A client that answers each call with the next of `texts`."""
    return RecordingAnthropic(*(FakeMessageStream([text]) for text in texts))


def delivered(gen_factory, client):
    """The result of a real build stream run against `client` (a build that
    can't be delivered raises UnusableOutputError)."""
    async def run():
        async for kind, payload in gen_factory():
            if kind == "done":
                return payload

    with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
        return asyncio.run(run())


class ModelRequestTest(unittest.TestCase):
    def test_build_sends_the_screenshots_first_and_the_rule_after_the_cached_blocks(self):
        call = capture(lambda: ai_generator.stream_generate_script(
            "A shop menu: browse items and buy with cash", "QBCore", "", model="claude-sonnet-5-5",
            images=[PNG, {"media_type": "image/webp", "data": b"RIFF-webp"}]))
        content = call["messages"][0]["content"]
        self.assertEqual([b["type"] for b in content], ["image", "image", "text", "text"])
        self.assertEqual(content[0]["source"], {"type": "base64", "media_type": "image/png",
                                                "data": "iVBORy10ZXN0LWJ5dGVz"})
        self.assertEqual(content[1]["source"]["media_type"], "image/webp")
        self.assertEqual(content[2]["text"], ai_generator.SCREENSHOT_TURN_NOTE)
        self.assertIn("SCREENSHOT NAMES:", content[2]["text"])
        self.assertIn("A shop menu", content[3]["text"])
        system = call["system"]
        self.assertEqual(system[-1], {"type": "text", "text": ai_generator.SCREENSHOT_RULE})
        self.assertTrue(all(b.get("cache_control") for b in system[:-1]))
        self.assertIn(ai_generator.nui_design_prompt(), [b["text"] for b in system])     # the NUI module is on
        self.assertEqual(ai_generator.SCREENSHOT_RULE,
                         "The user attached a screenshot of a UI. Rebuild its layout, structure, colors and flow "
                         "as original html/css/js plus the Lua it needs. Do not copy logos, brand names, "
                         "watermarks or author credits from the image; use neutral placeholder names.")

    def test_a_build_without_screenshots_is_unchanged(self):
        call = capture(lambda: ai_generator.stream_generate_script(
            "speedometer hud", "QBCore", "", model="claude-sonnet-5-5"))
        self.assertIsInstance(call["messages"][0]["content"], str)
        self.assertNotIn(ai_generator.SCREENSHOT_RULE, [b["text"] for b in call["system"]])

    def test_an_update_sends_the_new_screenshots(self):
        files = [{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'\ngame 'gta5'\nui_page 'html/index.html'"},
                 {"name": "html/index.html", "content": "<div></div>"}]
        call = capture(lambda: ai_generator.stream_edit_script(files, "make it look like this", "QBCore",
                                                               model="claude-sonnet-5-5", images=[PNG]))
        content = call["messages"][0]["content"]
        self.assertEqual([b["type"] for b in content], ["image", "text", "text"])
        self.assertIn("Here is the current version", content[2]["text"])
        self.assertEqual(call["system"][-1]["text"], ai_generator.SCREENSHOT_RULE)

    def test_the_planner_sees_the_screenshots_with_the_same_rule(self):
        kwargs, *_ = ai_generator._plan_request("a shop like this one", "QBCore", images=[PNG])
        content = kwargs["messages"][0]["content"]
        self.assertEqual([b["type"] for b in content], ["image", "text"])
        self.assertIn("Do not copy logos, brand names, watermarks or author credits", content[1]["text"])
        self.assertIn("Look & feel", kwargs["system"])                         # planned as a UI
        plain, *_ = ai_generator._plan_request("a shop like this one", "QBCore")
        self.assertIsInstance(plain["messages"][0]["content"], str)

    def test_names_built_from_a_screenshot_name_are_ruled_out_too(self):
        """A live plan named the resource's events 'megastore:server:purchase'
        after a MEGAMART logo: the notes forbade the name, not a form of it,
        and copied_screenshot_names only catches the name itself."""
        kwargs, *_ = ai_generator._plan_request("a shop like this one", "QBCore", images=[PNG])
        build = capture(lambda: ai_generator.stream_generate_script(
            "A shop menu like this", "QBCore", "", model="claude-sonnet-5-5", images=[PNG]))
        for note in (kwargs["messages"][0]["content"][1]["text"], build["messages"][0]["content"][1]["text"]):
            self.assertIn("a name built from one", note)
            self.assertIn("event prefixes, resource names and SQL tables", note)
            self.assertIn("zephyrstore", note)                                 # the kind of form meant
        self.assertNotIn("built from", ai_generator.SCREENSHOT_RULE)             # the owner's text stays


class ScreenshotNamesTest(unittest.TestCase):
    """A build sent screenshots lists the names it read in them first; one of
    those names in the files is a validation error (the one retry fixes it, a
    build that still carries it is not delivered)."""

    def test_the_names_line_is_read(self):
        raw = ("SCREENSHOT NAMES: MEGAMART; xX_Scripts, tebex.io/xxscripts; Food; Cart\n\n=== fxmanifest.lua ===\n")
        self.assertEqual(ai_generator.screenshot_names(raw), ["MEGAMART", "xX_Scripts", "tebex.io/xxscripts"])
        self.assertEqual(ai_generator.screenshot_names("**Screenshot names:** none\n"), [])
        self.assertEqual(ai_generator.screenshot_names("=== fxmanifest.lua ===\n"), [])

    def test_the_screens_labels_are_not_names(self):
        """Category, button and section labels a model lists although they name
        nothing — a label made only of such words is not a brand."""
        raw = ("SCREENSHOT NAMES: General Store; Ammunition; Inventory; Weapons; Food & Drinks; Total; BUY NOW; "
               "Checkout; Cart; Settings; Add to Cart; Your Cart; Medical Supplies; 24/7; "
               "MEGAMART; Mega Mart; xX_Scripts; Sunset City RP\n")
        self.assertEqual(ai_generator.screenshot_names(raw), ["MEGAMART", "Mega Mart", "xX_Scripts", "Sunset City RP"])

    def test_singular_possessive_and_shop_type_labels_are_not_names(self):
        """'Vehicles' was a screen word but 'Vehicle Shop' a brand; "Today's"
        split into 'today' + 's'; FiveM's shop types (Pawn Shop, Gas Station…)
        named nothing either. Kept, they matched the resource's own
        identifiers — Config.VehicleShop, the pistol_ammo item, qb-pawnshop —
        and cost a correction retry, or the build."""
        labels = ["Vehicle Shop", "Car Shop", "Car Dealership", "Gun Shop", "Gun Store", "Pawn Shop", "Gas Station",
                  "Black Market", "Tool Shop", "Pistol Ammo", "Barber Shop", "Today's Deals", "Player’s Inventory",
                  "Job Center", "Police Armory", "Snack", "Accessory", "Boat Shop", "Fish Market", "Shopping Cart",
                  "Convenience Store", "Vehicle", "Pistol"]
        raw = "SCREENSHOT NAMES: " + "; ".join(labels + ["MEGAMART", "Sunset City RP", "Bob's Guns"]) + "\n"
        self.assertEqual(ai_generator.screenshot_names(raw), ["MEGAMART", "Sunset City RP", "Bob's Guns"])
        files = [{"name": "config.lua", "content": "Config.VehicleShop = {}\nConfig.Items = {{ name = 'pistol_ammo' }}"},
                 {"name": "fxmanifest.lua", "content": "dependencies { 'qb-core', 'qb-pawnshop' }"},
                 {"name": "server.lua", "content": "local zone = 'gunshop'"}]
        self.assertEqual(ai_generator.copied_screenshot_names(files, ai_generator.screenshot_names(raw)), [])

    def test_a_build_that_keeps_the_screens_labels_is_delivered(self):
        first = ("SCREENSHOT NAMES: General Store; Ammunition; Food & Drinks; Checkout\n\n"
                 + self.RESOURCE.format(name="General Store: Ammunition, Food & Drinks, Checkout"))
        result, retry = self._validate(first, "unused")
        self.assertEqual(retry.calls, [])
        self.assertIn("Food & Drinks", "".join(f["content"] for f in result["files"]))

    def test_copied_names_are_found_in_content_and_paths(self):
        files = [{"name": "server.lua", "content": "CreateCallback('megamart:server:buy', fn)"},
                 {"name": "html/index.html", "content": "<div class=brand>Mega-Mart</div>"},
                 {"name": "sql/mega_mart.sql", "content": "CREATE TABLE x (id INT);"},
                 {"name": "client.lua", "content": "print('Corner Store')  -- megamartian is another word"}]
        errors = ai_generator.copied_screenshot_names(files, ["MEGAMART"])
        self.assertEqual(len(errors), 1)
        self.assertIn("server.lua", errors[0])
        self.assertNotIn("client.lua", errors[0])
        errors = ai_generator.copied_screenshot_names(files, ["Mega Mart"])
        self.assertIn("html/index.html", errors[0])
        self.assertIn("sql/mega_mart.sql", errors[0])
        self.assertEqual(ai_generator.copied_screenshot_names(files, []), [])

    def test_fivem_and_game_world_names_are_not_copied_names(self):
        """A store banner reading "QBCore | ESX", or a Burger Shot menu: the code
        needs those names whatever the screenshot shows."""
        files = [{"name": "server.lua", "content": "local QBCore = exports['qb-core']:GetCoreObject()\n"
                                                   "Config.Job = 'burgershot'\nlib.callback.register('x', f)"},
                 {"name": "fxmanifest.lua", "content": "shared_script '@ox_lib/init.lua'"},
                 {"name": "html/index.html", "content": "<h1>Bean Machine</h1><p>Fleeca card</p>"}]
        names = ["QBCore", "QB-Core", "ox_lib", "ESX", "Burger Shot", "Bean Machine", "Fleeca", "FiveM"]
        self.assertEqual(ai_generator.copied_screenshot_names(files, names), [])
        self.assertEqual(len(ai_generator.copied_screenshot_names(files + [
            {"name": "client.lua", "content": "print('Oxford Market')"}], ["Oxford Market"])), 1)

    def test_a_name_the_user_wrote_is_theirs(self):
        files = [{"name": "html/index.html", "content": "<h1>Sunset City Market</h1>"}]
        self.assertEqual(len(ai_generator.copied_screenshot_names(files, ["Sunset City"])), 1)
        own = "Rebuild this shop for my server, Sunset City RP — the logo should say Sunset City."
        self.assertEqual(ai_generator.copied_screenshot_names(files, ["Sunset City"], own), [])
        self.assertEqual(ai_generator.copied_screenshot_names(files, ["Sunset City"], "sunset_city rp"), [])

    def test_a_name_the_user_typed_into_a_plan_is_theirs(self):
        """A plan the user edited before building: a name their version holds
        more often than the plan they edited is one they typed — a whole name
        or half of one. A name the planner wrote stays the screenshot's."""
        planner = "A MEGAMART snack shop UI.\nShop name: Corner Store\nLook & feel: green sidebar."
        mine = planner.replace("Corner", "Sunset") + "\nFooter: made for Bayview RP"
        files = [{"name": "html/index.html",
                  "content": "<h1>Sunset Store</h1><i>MEGAMART</i><p>Bayview RP</p><p>Corner Store</p>"}]
        names = ["Sunset Store", "Bayview RP", "MEGAMART", "Corner Store"]
        errors = ai_generator.copied_screenshot_names(files, names, plan_edits=[(mine, planner)])
        self.assertEqual([e.split("'")[1] for e in errors], ["MEGAMART", "Corner Store"])
        # Plan off: the description is the plan, and all of it is the user's.
        self.assertEqual(ai_generator.copied_screenshot_names(files, ["Sunset Store"],
                                                              plan_edits=[("A Sunset Store UI", "")]), [])

    def test_a_name_the_user_asked_to_be_rid_of_is_not_theirs(self):
        """The planner copied MEGAMART; the user asks for it to go. Writing the
        name to ban it made it "theirs", and a build that kept it was
        delivered unchecked — just when the user wants it gone. A name they
        wrote anywhere as one they want is still theirs."""
        files = [{"name": "html/index.html", "content": "<h1>MEGAMART</h1>"}]
        copied = ai_generator.copied_screenshot_names
        for own in ("rename MEGAMART to Corner Store", "Do not use the name MEGAMART.",
                    "a snack shop without the MEGAMART logo", "call it Corner Store instead of MEGAMART",
                    "no MEGAMART anywhere please", "replace “MEGAMART” with our server's name",
                    "I don't want MEGAMART on it", "get rid of MEGAMART", "без MEGAMART",
                    "преименувай MEGAMART на Corner Store", "не използвай MEGAMART"):
            self.assertEqual(len(copied(files, ["MEGAMART"], own)), 1, own)
        for own in ("rename the shop to MEGAMART", "a MEGAMART shop UI", "don't change the MEGAMART name",
                    "change the title to MEGAMART", "Call it MEGAMART, not Corner Store",
                    "rename Corner Store to MEGAMART", "no logo, just MEGAMART in the header",
                    "don't remove MEGAMART", "remove the cart. Keep MEGAMART", "направи го MEGAMART"):
            self.assertEqual(copied(files, ["MEGAMART"], own), [], own)
        # Plan edits: a ban added to the planner's plan is not a name typed in.
        planner = "A MEGAMART snack shop UI."
        for mine in (planner + "\nDo not use the name MEGAMART.", "A snack shop UI. Never show MEGAMART."):
            self.assertEqual(len(copied(files, ["MEGAMART"], plan_edits=[(mine, planner)])), 1, mine)
        self.assertEqual(copied(files, ["MEGAMART"], plan_edits=[(planner + "\nShop name: MEGAMART", planner)]), [])

    def test_a_tebex_name_is_an_author_credit(self):
        """Tebex is where script authors sell: in a screenshot it is the
        author's store link — the credit the rule forbids — and a resource
        never needs it. A user who wants a Tebex shop writes the word."""
        files = [{"name": "html/index.html", "content": "<footer>More scripts on Tebex</footer>"}]
        self.assertEqual(len(ai_generator.copied_screenshot_names(files, ["Tebex"])), 1)
        self.assertEqual(ai_generator.copied_screenshot_names(files, ["Tebex"], "a VIP shop for Tebex packages"), [])

    def test_a_web_address_is_checked_by_its_site_and_account_too(self):
        """The fixture's watermark is listed as 'tebex.io/xxscripts'. Matched
        only as a whole, 'More scripts on Tebex', 'tebex.io' and
        'xxscripts.tebex.io' all passed the check that
        manual_verify_fix_and_image.py refuses. The site and the account in an
        address are names too — but not a web service a resource's code uses
        (Discord webhooks, GitHub version checks, Google Fonts)."""
        copied = ai_generator.copied_screenshot_names
        names = ai_generator.screenshot_names("SCREENSHOT NAMES: MEGAMART; xX_Scripts, tebex.io/xxscripts\n")
        for content in ("<footer>More scripts on Tebex</footer>", "<footer>tebex.io</footer>",
                        "<footer>xxscripts.tebex.io</footer>", "Config.Store = 'https://xxscripts.tebex.io'",
                        "<a>tebex.io/xxscripts</a>"):
            errors = copied([{"name": "html/index.html", "content": content}], names)
            self.assertEqual(len(errors), 1, content)
            self.assertIn("'tebex.io/xxscripts' is a name from the screenshot", errors[0])
        footer = [{"name": "html/index.html", "content": "<footer>More scripts on Tebex</footer>"}]
        self.assertEqual(copied(footer, names, "a VIP shop for Tebex packages"), [])      # the user's word
        self.assertEqual(len(copied(footer, ["https://www.megamart.com/shop"])), 0)
        self.assertEqual(len(copied([{"name": "html/index.html", "content": "<h1>MegaMart</h1>"}],
                                    ["https://www.megamart.com/shop"])), 1)
        uses = [{"name": "config.lua", "content": "Config.Webhook = 'https://discord.com/api/webhooks/1/x'\n"
                                                  "Config.Radio = 'https://www.youtube.com/watch?v=abc'"},
                {"name": "server.lua", "content": "PerformHttpRequest('https://api.github.com/repos/a/b/releases', cb)"},
                {"name": "html/index.html", "content": "<link href='https://fonts.googleapis.com/css2?family=Rajdhani'>"}]
        self.assertEqual(copied(uses, ["discord.gg/megamart", "github.com/xxscripts", "youtube.com/@xxscripts",
                                       "xxscripts.github.io"]), [])
        self.assertEqual(len(copied(uses + [{"name": "html/index.html", "content": "<p>MEGAMART</p>"}],
                                    ["discord.gg/megamart"])), 1)                    # the account still is a name
        self.assertEqual(len(copied([{"name": "html/index.html", "content": "<p>by xxscripts</p>"}],
                                    ["xxscripts.github.io"])), 1)
        # A dotted name that is no address is checked as it was.
        self.assertEqual(copied([{"name": "html/index.html", "content": "<p>Mega deals</p>"}], ["Mega.Mart"]), [])

    def test_an_update_keeps_the_names_of_the_build_it_updates(self):
        """The user runs the first build, screenshots it on their server and
        asks for a change: the screenshot shows the name that build gave the
        shop, and an update re-emits every file, name included. That name came
        with the build the user accepted — it is not a copy. A new one is."""
        base = [{"name": "fxmanifest.lua",
                 "content": "fx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\n"},
                {"name": "client.lua", "content": "print('Night Owl Market ready')\n"}]
        kept = "SCREENSHOT NAMES: Night Owl Market\n\n" + self.RESOURCE.format(name="Night Owl Market")
        client = answers(kept, kept)
        result = delivered(lambda: ai_generator.stream_edit_script(
            base, "make the cart look like this", "QBCore", model="claude-sonnet-5-5", images=[PNG]), client)
        self.assertEqual(len(client.calls), 1)                                 # no correction needed
        self.assertIn("Night Owl Market", "".join(f["content"] for f in result["files"]))
        copied = "SCREENSHOT NAMES: Night Owl Market; MEGAMART\n\n" + self.RESOURCE.format(name="MEGAMART")
        client = answers(copied, kept)
        delivered(lambda: ai_generator.stream_edit_script(
            base, "make the cart look like this", "QBCore", model="claude-sonnet-5-5", images=[PNG]), client)
        correction = client.calls[1]["messages"][-1]["content"]
        self.assertIn("'MEGAMART' is a name from the screenshot", correction)
        self.assertNotIn("Night Owl", correction)

    def _validate(self, first, retry, own_words=""):
        retry_answer = AsyncMockReturning((retry, False, {"output_tokens": 10}))
        with mock.patch.object(ai_generator, "_claude_complete", retry_answer):
            return asyncio.run(ai_generator._complete_validated(
                [{"role": "user", "content": "x"}], first, False, {"output_tokens": 10},
                framework="QBCore", model="claude-sonnet-5-5", screenshot=True, own_words=own_words)), retry_answer

    def test_the_users_own_name_needs_no_retry(self):
        first = "SCREENSHOT NAMES: MEGAMART\n\n" + self.RESOURCE.format(name="MEGAMART")
        result, retry = self._validate(first, "unused", own_words="a MEGAMART shop UI for my server")
        self.assertEqual(retry.calls, [])
        self.assertIn("MEGAMART", "".join(f["content"] for f in result["files"]))

    RESOURCE = ("=== fxmanifest.lua ===\nfx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\n\n"
                "=== client.lua ===\nprint('{name} ready')\n")

    def test_a_copied_name_rides_the_retry(self):
        first = "SCREENSHOT NAMES: MEGAMART\n\n" + self.RESOURCE.format(name="MEGAMART")
        result, retry = self._validate(first, self.RESOURCE.format(name="Corner Store"))
        correction = retry.calls[0][0][0][-1]["content"]
        self.assertIn("'MEGAMART' is a name from the screenshot", correction)
        self.assertIn("Replace it everywhere", correction)                     # the model's instruction
        self.assertNotIn("MEGAMART", "".join(f["content"] for f in result["files"]))

    def test_a_name_still_copied_after_the_retry_is_not_delivered(self):
        """The user is told the name and what they can do — write it in their
        message if it is theirs. The correction turn's "Replace it everywhere …
        with a neutral placeholder name of your own" reached them as it was:
        an instruction to edit code they never get."""
        first = "SCREENSHOT NAMES: MEGAMART\n\n" + self.RESOURCE.format(name="MEGAMART")
        with self.assertRaises(ai_generator.UnusableOutputError) as ctx:
            self._validate(first, self.RESOURCE.format(name="MegaMart"))
        message = str(ctx.exception)
        self.assertIn("'MEGAMART' is a name from the screenshot and appears in client.lua", message)
        self.assertNotIn("Replace it everywhere", message)
        self.assertNotIn("of your own", message)
        self.assertIn("If the name is yours, write it in your message and build again", message)

    def test_a_copied_name_beside_other_errors_is_told_once(self):
        """Other validation errors keep their wording; the advice comes once,
        after every copied name."""
        copied = ai_generator.copied_screenshot_names(
            [{"name": "client.lua", "content": "print('MEGAMART', 'Bob Guns')"}], ["MEGAMART", "Bob Guns"])
        message = ai_generator.failed_validation(["client.lua: use X."] + copied)
        self.assertTrue(message.startswith("the generated code failed validation after the correction attempt — "
                                           "client.lua: use X."), message)
        self.assertIn("'MEGAMART' is a name from the screenshot and appears in client.lua", message)
        self.assertIn("'Bob Guns' is a name from the screenshot and appears in client.lua", message)
        self.assertEqual(message.count("write it in your message"), 1)
        self.assertNotIn("Replace it everywhere", message)
        self.assertEqual(ai_generator.failed_validation(["client.lua: use X."]),
                         "the generated code failed validation after the correction attempt — client.lua: use X.")


class AsyncMockReturning:
    def __init__(self, value):
        self.value, self.calls = value, []

    async def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return self.value


class FakeTurns:
    """Stand-ins for the plan/build/edit streams that record what they got."""

    def __init__(self):
        self.calls, self.own_words = [], []
        self.plan_text = "Framework: QBCore. A shop UI."
        turns = self

        async def plan(idea, framework, previous_plan=None, revision=None, classify_from=None, images=None):
            turns.calls.append(("plan", images))
            yield "chunk", "Framework: QBCore. "
            yield "done", {"prompt": turns.plan_text, "model": "claude-sonnet-4-6",
                           "usage": {"input_tokens": 3000, "output_tokens": 300}}

        async def result(framework, model):
            yield "chunk", "x"
            yield "done", {"title": "Shop", "framework": framework, "model": model,
                           "usage": {"input_tokens": 4200, "output_tokens": 900},
                           "files": [{"name": "fxmanifest.lua", "language": "lua", "content": "game 'gta5'"},
                                     {"name": "client.lua", "language": "lua", "content": "print(1)"}]}

        async def build(description, framework, features="", model=None, images=None, own_words="", plan_edits=(), cap_usd=None):
            turns.calls.append(("build", images))
            turns.own_words.append(own_words)
            async for event in result(framework, model):
                yield event

        async def edit(files, plan, framework, model=None, images=None, own_words="", plan_edits=(), cap_usd=None):
            turns.calls.append(("edit", images))
            turns.own_words.append(own_words)
            async for event in result(framework, model):
                yield event

        self.plan, self.build, self.edit = plan, build, edit

    def patch(self):
        return mock.patch.multiple(main, stream_expand_script_prompt=self.plan, stream_generate_script=self.build,
                                   stream_edit_script=self.edit)


class ChatTurnTest(ImageApiBase):
    def setUp(self):
        super().setUp()
        self.cid = self.client.post("/chat/conversations", json={}).json()["id"]
        self.turns = FakeTurns()

    def send(self, **body):
        body = {"framework": "QBCore", "model": "standard", **body}
        with self.turns.patch():
            return self.client.post(f"/chat/conversations/{self.cid}/message", json=body)

    def test_the_build_hears_what_the_user_wrote(self):
        image_id = self.upload().json()["id"]
        self.send(action="plan", text="A Sunset City RP shop like this one", image_ids=[image_id])
        self.send(action="build", expected_credits=1)
        self.assertIn("Sunset City RP", self.turns.own_words[-1])
        self.send(action="build", text="no screenshot this time, just make it green", expected_credits=1)
        self.assertEqual(self.turns.own_words[-1], "")                       # nothing passed without screenshots

    def test_a_name_typed_into_the_plan_is_the_users_but_not_one_the_planner_wrote(self):
        """The planner writes the plan from the screenshot; the user edits it
        before building and types their shop's name in. That name is theirs,
        like one in a message. A name the planner wrote (it is told not to copy
        any) is still the screenshot's: the build is corrected, then delivered."""
        image_id = self.upload().json()["id"]
        self.turns.plan_text = ("Framework: QBCore. A MEGAMART snack shop UI.\nShop name: Corner Store\n"
                                "Look & feel: green sidebar, yellow buy button.")
        self.send(action="plan", text="A shop UI like this one, for snacks", image_ids=[image_id])
        edited = self.turns.plan_text.replace("Corner", "Sunset")
        resource = ScreenshotNamesTest.RESOURCE
        client = answers("SCREENSHOT NAMES: Sunset Store; MEGAMART\n\n" + resource.format(name="Sunset Store MEGAMART"),
                         "SCREENSHOT NAMES: Sunset Store\n\n" + resource.format(name="Sunset Store"))
        self.turns.build = ai_generator.stream_generate_script
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
            r = self.send(action="build", plan=edited, expected_credits=1)
        self.assertEqual(parse_events(r.text)[-1]["type"], "done", r.text[-600:])
        correction = client.calls[1]["messages"][-1]["content"]
        self.assertIn("'MEGAMART' is a name from the screenshot", correction)
        self.assertNotIn("Sunset Store", correction)
        self.assertEqual(self.db.get(User, self.user_id).credits, 4)

    def test_a_plan_edited_again_after_a_failed_build_is_compared_with_the_planners(self):
        """The page edits the planner's latest plan: after a failed build it
        offers that plan again (a reload, or Cancel, shows its own text). The
        edit before the failure is not what the new one replaced: compared with
        it, the planner's MEGAMART (edited out the first time, kept the second)
        counted as one the user typed, and the copy was delivered."""
        image_id = self.upload().json()["id"]
        planner = ("Framework: QBCore. A MEGAMART snack shop UI.\nShop name: Corner Store\n"
                   "Look & feel: green sidebar, yellow buy button.")
        self.turns.plan_text = planner
        self.send(action="plan", text="A shop UI like this one, for snacks", image_ids=[image_id])

        async def failing(description, framework, features="", model=None, images=None, own_words="", plan_edits=(),
                          cap_usd=None):
            yield "chunk", "x"
            raise ai_generator.UnusableOutputError("cut off", usage={"output_tokens": 5}, model=model)

        self.turns.build = failing
        failed = self.send(action="build", plan=planner.replace("MEGAMART ", ""), expected_credits=1)
        self.assertEqual(parse_events(failed.text)[-1]["type"], "error")
        resource = ScreenshotNamesTest.RESOURCE
        client = answers("SCREENSHOT NAMES: Sunset Store; MEGAMART\n\n" + resource.format(name="Sunset Store MEGAMART"),
                         "SCREENSHOT NAMES: Sunset Store\n\n" + resource.format(name="Sunset Store"))
        self.turns.build = ai_generator.stream_generate_script
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
            r = self.send(action="build", plan=planner.replace("Corner", "Sunset"), expected_credits=1)
        self.assertEqual(parse_events(r.text)[-1]["type"], "done", r.text[-600:])
        self.assertEqual(len(client.calls), 2)                                 # MEGAMART is the planner's
        correction = client.calls[1]["messages"][-1]["content"]
        self.assertIn("'MEGAMART' is a name from the screenshot", correction)
        self.assertNotIn("Sunset Store", correction)

    def test_a_rebuild_from_the_plan_keeps_the_names_of_the_last_build(self):
        """The planner named the shop, the build the user accepted kept it, and
        a screenshot of that build running shows it. A build that starts over
        from the plan (`fresh`) has no files to update, but the name is no
        more a copy than on the edit path — it was refused after a correction
        retry. (Until 2026-11-30 an update too large to re-emit started over
        the same way; it is an update in parts now, which re-emits its files
        like any update.)"""
        resource = ScreenshotNamesTest.RESOURCE
        kept = "SCREENSHOT NAMES: Night Owl Market\n\n" + resource.format(name="Night Owl Market")
        for how in ("fresh",):
            with self.subTest(how=how):
                self.db.get(User, self.user_id).credits = 5
                self.db.commit()
                self.cid = self.client.post("/chat/conversations", json={}).json()["id"]
                self.turns = FakeTurns()
                self.turns.plan_text = "Framework: QBCore. A snack shop UI.\nShop name: Night Owl Market\n"
                self.send(action="plan", text="A snack shop UI with a cart for my server")
                self.turns.build = ai_generator.stream_generate_script
                self.turns.edit = ai_generator.stream_edit_script
                with mock.patch.object(ai_generator, "_get_anthropic_client",
                                       return_value=answers(resource.format(name="Night Owl Market"))):
                    self.assertEqual(parse_events(self.send(action="build", expected_credits=1).text)[-1]["type"],
                                     "done")
                image_id = self.upload().json()["id"]
                client = answers(kept, kept)
                fresh = {"fresh": True} if how == "fresh" else {}
                with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
                    r = self.send(action="build", text="make the cart look like this", image_ids=[image_id],
                                  expected_credits=1, **fresh)
                self.assertEqual(parse_events(r.text)[-1]["type"], "done", r.text[-600:])
                self.assertEqual(len(client.calls), 1)                         # no correction needed
                gen = self.db.query(Generation).order_by(Generation.id.desc()).first()
                self.assertEqual(json.loads(gen.input_params)["edit"], False)
                self.assertEqual(gen.credits_charged, 1)
                # A name the last build doesn't have is still the screenshot's.
                image_id = self.upload().json()["id"]
                copied = "SCREENSHOT NAMES: Night Owl Market; MEGAMART\n\n" + resource.format(name="MEGAMART")
                client = answers(copied, kept)
                with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
                    self.send(action="build", text="now make the header look like this", image_ids=[image_id],
                              expected_credits=1, **fresh)
                correction = client.calls[1]["messages"][-1]["content"]
                self.assertIn("'MEGAMART' is a name from the screenshot", correction)
                self.assertNotIn("Night Owl", correction)

    def test_build_with_a_screenshot(self):
        image_id = self.upload(picture("PNG", size=(1200, 700))).json()["id"]
        stored = self.db.get(UploadedImage, image_id).data
        with self.assertLogs("rpforge", level="INFO") as logs:
            r = self.send(action="build", text="A shop UI: browse items and buy them with cash",
                          image_ids=[image_id], expected_credits=1)
        self.assertEqual(r.status_code, 200, r.text)
        kind, images = self.turns.calls[-1]
        self.assertEqual(kind, "build")
        self.assertEqual(images, [{"media_type": "image/png", "data": stored}])
        gen = self.db.query(Generation).one()
        self.assertEqual((gen.image_count, gen.credits_charged), (1, 1))      # no extra credits
        self.assertEqual(json.loads(gen.input_params)["images"], 1)
        self.assertTrue(any("generation.billed" in line and "input=4200" in line and "images=1" in line
                            for line in logs.output))
        row = self.db.get(UploadedImage, image_id)
        self.assertEqual(row.generation_id, gen.id)
        self.assertLess(row.expires_at - datetime.utcnow(), timedelta(hours=24))
        self.assertGreater(row.expires_at - datetime.utcnow(), timedelta(hours=23))
        text_msg = self.db.query(ChatMessage).filter(ChatMessage.kind == "text").one()
        self.assertEqual(row.message_id, text_msg.id)
        thread = self.client.get(f"/chat/conversations/{self.cid}").json()
        self.assertEqual(thread["messages"][0]["images"][0]["id"], image_id)
        self.assertTrue(thread["messages"][0]["images"][0]["available"])

    def test_two_screenshots_keep_the_order_they_were_attached_in(self):
        """The page uploads a screenshot once the browser has shrunk it, so the
        one attached first can finish (and get its id) second. The user's
        words say "the first" and "the second": the model and the thread get
        them in the order image_ids lists them, not by id."""
        for action, extra in (("plan", {}), ("build", {"expected_credits": 1})):
            with self.subTest(action=action):
                self.cid = self.client.post("/chat/conversations", json={}).json()["id"]
                uploaded_first = self.upload(picture("PNG", size=(800, 600))).json()["id"]
                attached_first = self.upload(picture("PNG", size=(1200, 700))).json()["id"]
                sent = [attached_first, uploaded_first]
                r = self.send(action=action, text="The first screenshot is the menu, the second the cart",
                              image_ids=sent, **extra)
                self.assertEqual(r.status_code, 200, r.text)
                id_of = {self.db.get(UploadedImage, i).data: i for i in sent}
                self.assertEqual([id_of[img["data"]] for img in self.turns.calls[-1][1]], sent)   # the model's order
                thread = self.client.get(f"/chat/conversations/{self.cid}").json()
                self.assertEqual([img["id"] for img in thread["messages"][0]["images"]], sent)    # the bubble's
                if action == "plan":
                    self.send(action="build", expected_credits=1)              # Generate on the plan card
                    self.assertEqual([id_of[img["data"]] for img in self.turns.calls[-1][1]], sent)

    def test_a_screenshot_needs_words_with_it(self):
        image_id = self.upload().json()["id"]
        r = self.send(action="build", text="a shop", image_ids=[image_id], expected_credits=1)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["detail"]["error"], "screenshot_needs_text")
        self.assertEqual(self.db.get(User, self.user_id).credits, 5)
        self.assertIsNone(self.db.get(UploadedImage, image_id).message_id)

    def test_at_most_two_screenshots(self):
        ids = [self.upload().json()["id"] for _ in range(3)]
        r = self.send(action="build", text="A shop UI with three pages", image_ids=ids, expected_credits=1)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["detail"]["error"], "bad_images")
        self.assertEqual(self.db.get(User, self.user_id).credits, 5)

    def test_someone_elses_or_an_expired_screenshot_is_refused(self):
        mine = self.upload().json()["id"]
        self.as_user = self._user("other@test.io")
        theirs = self.upload().json()["id"]
        self.as_user = self.user_id
        for image_id in (theirs, 99999):
            r = self.send(action="build", text="A shop UI with a cart", image_ids=[image_id], expected_credits=1)
            self.assertEqual(r.status_code, 400, image_id)
        self.db.get(UploadedImage, mine).expires_at = datetime.utcnow() - timedelta(minutes=1)
        self.db.commit()
        r = self.send(action="build", text="A shop UI with a cart", image_ids=[mine], expected_credits=1)
        self.assertEqual(r.status_code, 400)

    def test_screenshots_need_a_message_not_an_edited_plan(self):
        image_id = self.upload().json()["id"]
        r = self.send(action="build", plan="Framework: QBCore\nA snack shop with a cart and a checkout button.",
                      text="A shop UI like this one", image_ids=[image_id], expected_credits=1)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["detail"]["error"], "screenshot_needs_text")
        self.assertEqual(self.db.get(User, self.user_id).credits, 5)
        self.assertEqual(self.turns.calls, [])

    def _taken_meanwhile(self, image_id):
        """check_claim, with another turn sent at the same moment (another tab)
        attaching the same screenshot right after this turn checked it."""
        other = self.client.post("/chat/conversations", json={}).json()["id"]
        real = image_store.check_claim
        taken = {}

        def check_then_lose(db, user_id, image_ids, now=None):
            rows = real(db, user_id, image_ids, now)
            msg = main.chat_store.add_message(db, other, "user", "text", "the same shop, from my other tab")
            image_store.attach(db, [db.get(UploadedImage, image_id)], other, msg.id)
            taken["message_id"] = msg.id
            return rows

        return mock.patch.object(image_store, "check_claim", check_then_lose), other, taken

    def test_a_screenshot_another_turn_took_meanwhile_is_refused_before_the_hold(self):
        image_id = self.upload().json()["id"]
        race, other, taken = self._taken_meanwhile(image_id)
        with race:
            r = self.send(action="build", text="A shop UI: browse items and buy them with cash",
                          image_ids=[image_id], expected_credits=1)
        self.assertEqual(r.status_code, 400, r.text)
        self.assertEqual(r.json()["detail"]["error"], "bad_images")
        self.assertIn("Nothing was charged", r.json()["detail"]["message"])
        self.assertEqual(self.db.get(User, self.user_id).credits, 5)
        self.assertEqual((self.db.query(Generation).count(), self.turns.calls), (0, []))
        self.assertEqual(self.client.get(f"/chat/conversations/{self.cid}").json()["messages"], [])
        row = self.db.get(UploadedImage, image_id)
        self.assertEqual((row.conversation_id, row.message_id), (other, taken["message_id"]))   # not moved

    def test_a_plan_that_loses_a_screenshot_is_refused_the_same_way(self):
        image_id = self.upload().json()["id"]
        race, other, taken = self._taken_meanwhile(image_id)
        with race:
            r = self.send(action="plan", text="A shop UI like this one, for snacks", image_ids=[image_id])
        self.assertEqual(r.status_code, 400, r.text)
        self.assertEqual(r.json()["detail"]["error"], "bad_images")
        self.assertEqual((self.db.query(Generation).count(), self.turns.calls), (0, []))
        self.assertEqual(self.client.get(f"/chat/conversations/{self.cid}").json()["messages"], [])
        self.assertEqual(self.db.get(UploadedImage, image_id).message_id, taken["message_id"])

    def test_a_refused_turn_leaves_the_screenshot_free(self):
        """A build refused for credits, or a plan over its hourly cap: the
        screenshot is still there to send once the user can."""
        image_id = self.upload().json()["id"]
        self.db.get(User, self.user_id).credits = 0
        self.db.commit()
        r = self.send(action="build", text="A shop UI: browse items and buy them with cash",
                      image_ids=[image_id], expected_credits=1)
        self.assertEqual(r.status_code, 402, r.text)
        row = self.db.get(UploadedImage, image_id)
        self.assertEqual((row.conversation_id, row.message_id), (None, None))
        with mock.patch.object(main.chat_store, "plan_hourly_limit", return_value=0):
            r = self.send(action="plan", text="A shop UI like this one, for snacks", image_ids=[image_id])
        self.assertEqual(r.status_code, 429, r.text)
        row = self.db.get(UploadedImage, image_id)
        self.assertEqual((row.conversation_id, row.message_id), (None, None))
        self.db.get(User, self.user_id).credits = 5
        self.db.commit()
        r = self.send(action="build", text="A shop UI: browse items and buy them with cash",
                      image_ids=[image_id], expected_credits=1)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(len(self.turns.calls[-1][1]), 1)
        self.assertEqual(self.db.get(User, self.user_id).credits, 4)

    def test_screenshots_only_go_with_generate(self):
        image_id = self.upload().json()["id"]
        for action in ("convert", "fix"):
            r = self.send(action=action, text="convert it please", image_ids=[image_id], code="print(1)",
                          from_framework="ESX")
            self.assertEqual(r.status_code, 400, action)

    def test_the_plan_and_the_build_after_it_both_see_the_screenshot(self):
        image_id = self.upload().json()["id"]
        r = self.send(action="plan", text="A shop UI like this one, for snacks", image_ids=[image_id])
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(len(self.turns.calls[-1][1]), 1)
        plan_row = self.db.query(Generation).filter(Generation.type == "chat_plan").one()
        self.assertEqual(plan_row.image_count, 1)
        row = self.db.get(UploadedImage, image_id)
        self.assertEqual(row.expires_at - row.created_at, timedelta(hours=24))     # a plan doesn't start the clock
        self.send(action="build", expected_credits=1)                              # Generate on the plan card
        kind, images = self.turns.calls[-1]
        self.assertEqual((kind, len(images)), ("build", 1))
        self.assertIsNotNone(self.db.get(UploadedImage, image_id).generation_id)

    def test_a_change_after_the_build_does_not_resend_old_screenshots(self):
        image_id = self.upload().json()["id"]
        self.send(action="build", text="A shop UI: browse and buy items", image_ids=[image_id], expected_credits=1)
        self.send(action="build", text="make the buy button green", expected_credits=1)
        kind, images = self.turns.calls[-1]
        self.assertEqual((kind, images), ("edit", None))
        newer = self.upload().json()["id"]
        self.send(action="build", text="add a second page like this one", image_ids=[newer], expected_credits=1)
        kind, images = self.turns.calls[-1]
        self.assertEqual((kind, len(images)), ("edit", 1))

    def test_a_failed_build_keeps_the_screenshots_for_the_next_try(self):
        image_id = self.upload().json()["id"]

        async def failing(description, framework, features="", model=None, images=None, own_words="", plan_edits=(),
                          cap_usd=None):
            self.turns.calls.append(("build", images))
            yield "chunk", "x"
            raise ai_generator.UnusableOutputError("cut off", usage={"output_tokens": 5}, model=model)

        self.turns.build = failing
        r = self.send(action="build", text="A shop UI: browse and buy items", image_ids=[image_id],
                      expected_credits=1)
        self.assertEqual(parse_events(r.text)[-1]["type"], "error")
        self.assertEqual(self.db.get(User, self.user_id).credits, 5)
        failed = self.db.query(Generation).one()
        self.assertEqual((failed.image_count, failed.credits_charged), (1, 0))
        self.turns.build = FakeTurns().build
        self.turns.calls.clear()

        async def ok(description, framework, features="", model=None, images=None, own_words="", plan_edits=(),
                     cap_usd=None):
            self.turns.calls.append(("build", images))
            yield "done", {"title": "Shop", "framework": framework, "model": model, "usage": {},
                           "files": [{"name": "fxmanifest.lua", "language": "lua", "content": "game 'gta5'"},
                                     {"name": "client.lua", "language": "lua", "content": "print(1)"}]}

        self.turns.build = ok
        self.send(action="build", fresh=True, expected_credits=1)
        self.assertEqual(len(self.turns.calls[-1][1]), 1)


def parse_events(text):
    return [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]


class FakeServerTest(ImageApiBase):
    """tests/manual_run_fake_chat_server.py stands in for the model so the chat
    can be walked in a browser. Its stand-ins took none of the screenshot
    arguments, so a plan or build sent with a screenshot raised TypeError there
    (and was refunded): the screenshot flow could not be walked at all."""

    def setUp(self):
        super().setUp()
        import manual_run_fake_chat_server as fake
        self.fake = fake
        self.cid = self.client.post("/chat/conversations", json={}).json()["id"]

    def test_the_stand_ins_take_every_argument_the_real_streams_take(self):
        import inspect
        # Every model stream the chat calls is stood in: one left out (Fix my
        # script was) runs on the real key in backend/.env.
        self.assertEqual(set(self.fake.fakes()),
                         {n for n in dir(main) if n.startswith("stream_")} | {"write_questions"})
        for name, stand_in in self.fake.fakes().items():
            real = inspect.signature(getattr(ai_generator, name)).parameters
            mine = inspect.signature(stand_in).parameters
            self.assertEqual([p for p in real if p not in mine], [], name)

    def fix(self, files, **env):
        """A fix with the live client made impossible: building one fails the test."""
        import anthropic
        with mock.patch.dict(os.environ, env), mock.patch.object(ai_generator, "_anthropic_client", None), \
                mock.patch.object(anthropic, "AsyncAnthropic", side_effect=AssertionError("live API")):
            return self.send(action="fix", expected_credits=1, source_name="shop.zip", files=files,
                             error_text="SCRIPT ERROR: @shop/client.lua:2: attempt to call a nil value")

    def test_a_fix_runs_the_real_fixer_on_a_stand_in_never_the_live_api(self):
        """Fix my script was refused on this server (its stand-in raised), so the
        fix flow — the edits, the checks, the charge, the files card — could not
        be walked at all. It now runs the real fixer on a stand-in model."""
        done = self.fix([{"name": "client.lua", "content": "local x = 1\nprint(x)\n"},
                         {"name": "html/app.js", "content": "console.log(1);\n"}])
        self.assertEqual(done["type"], "done", done)
        message = done["chat_message"]
        self.assertEqual(message["kind"], "fix")
        files = {f["name"]: f["content"] for f in message["files"]}
        self.assertEqual(files["client.lua"], "local x = 1\n-- RP Forge stand-in fixer: no model was called\nprint(x)\n")
        self.assertEqual(files["html/app.js"], "console.log(1);\n")
        self.assertIn("RPFORGE_FIX.md", files)
        gen = self.db.query(Generation).filter(Generation.type == "fix").one()
        self.assertEqual(gen.credits_charged, 1)
        self.assertEqual(self.db.get(User, self.user_id).credits, 4)

    def test_a_fix_that_changes_nothing_is_refunded(self):
        done = self.fix([{"name": "client.lua", "content": "print(1)\n"}], FAKE_FIX="none")
        self.assertEqual(done["type"], "error", done)
        self.assertIn("nothing to change", done["message"])
        self.assertEqual(self.db.get(User, self.user_id).credits, 5)

    def test_the_stand_in_answers_nothing_but_a_fix(self):
        stand_in = self.fake.ModelStandIn()
        with self.assertRaises(RuntimeError):
            stand_in.messages.stream(model="claude-sonnet-5-5", max_tokens=10, messages=[],
                                     system=[{"type": "text", "text": "You are ScriptForge"}])

    def send(self, **body):
        with mock.patch.multiple(main, **self.fake.fakes()):
            r = self.client.post(f"/chat/conversations/{self.cid}/message",
                                 json={"framework": "QBCore", "model": "standard", **body})
        self.assertEqual(r.status_code, 200, r.text)
        return parse_events(r.text)[-1]

    def test_a_screenshot_plan_and_the_build_from_it_are_delivered(self):
        image_id = self.upload().json()["id"]
        plan = self.send(action="plan", text="A snack shop UI like this one, with a cart", image_ids=[image_id])
        self.assertEqual(plan["type"], "done", plan)
        self.assertIn("screenshot", plan["chat_message"]["content"])
        build = self.send(action="build", expected_credits=1)
        self.assertEqual(build["type"], "done", build)
        gen = self.db.query(Generation).filter(Generation.type == "script").one()
        self.assertEqual((gen.image_count, gen.credits_charged), (1, 1))
        self.assertEqual(self.db.get(User, self.user_id).credits, 4)
        # An update sent with a new screenshot goes through the edit stand-in.
        newer = self.upload().json()["id"]
        update = self.send(action="build", text="make the cart look like this one", image_ids=[newer],
                           expected_credits=1)
        self.assertEqual(update["type"], "done", update)

    def test_an_update_keeps_the_title_and_folder_the_real_edit_keeps(self):
        """The real edit titles its result script_title(spec) (_finish_script),
        as the first build is titled: an update keeps its README heading and
        its resources/ folder. The stand-in prefixed "Updated: ", so in a
        walkthrough every update was renamed updated-<name>, as no real one is."""
        build = self.send(action="build", text="A weed lab with harvest and pack stations", expected_credits=1)
        update = self.send(action="build", text="add a config option for the alert chance", expected_credits=1)
        self.assertEqual((build["type"], update["type"]), ("done", "done"), update)
        built, updated = build["chat_message"], update["chat_message"]
        self.assertEqual(updated["title"], built["title"])
        self.assertEqual(updated["resource_name"], built["resource_name"])
        self.assertNotIn("updated", updated["resource_name"])

    def test_a_copied_name_fails_the_fake_build_unless_the_user_wrote_it(self):
        """FAKE_SCREENSHOT_NAMES makes the stand-in list names it 'read', and
        the real check (copied_screenshot_names) judges the canned files: the
        resource's own 'lab' is copied, unless the user wrote it."""
        with mock.patch.object(self.fake, "SCREENSHOT_NAMES", ["Lab"]):
            image_id = self.upload().json()["id"]
            failed = self.send(action="build", text="A shop UI: browse and buy items", image_ids=[image_id],
                               expected_credits=1)
            self.assertEqual(failed["type"], "error", failed)
            self.assertIn("'Lab' is a name from the screenshot", failed["message"])
            self.assertNotIn("Replace it everywhere", failed["message"])         # the real refusal's wording
            self.assertIn("write it in your message", failed["message"])
            self.assertEqual(self.db.get(User, self.user_id).credits, 5)          # refunded
            image_id = self.upload().json()["id"]
            ok = self.send(action="build", text="A lab UI like this: process and pack", image_ids=[image_id],
                           fresh=True, expected_credits=1)
            self.assertEqual(ok["type"], "done", ok)


class PositionMigrationTest(unittest.TestCase):
    """`position` (the order a turn's image_ids listed its screenshots) came
    after the table: a database made before it gets the column, and the rows
    sent before it keep their id order."""

    def _legacy_engine(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        with engine.begin() as conn:
            conn.execute(sa_text(
                "CREATE TABLE uploaded_images (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, "
                "media_type VARCHAR NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL, "
                "size_bytes INTEGER NOT NULL, data BLOB, conversation_id INTEGER, message_id INTEGER, "
                "generation_id INTEGER, created_at DATETIME NOT NULL, expires_at DATETIME NOT NULL, "
                "deleted_at DATETIME)"))
            for image_id in (2, 1):
                conn.execute(sa_text(
                    "INSERT INTO uploaded_images (id, user_id, media_type, width, height, size_bytes, data, "
                    "conversation_id, message_id, created_at, expires_at) VALUES "
                    f"({image_id}, 1, 'image/png', 800, 450, 3, x'010203', 5, 9, '2026-10-09 10:00:00', "
                    "'2099-01-01 00:00:00')"))
        return engine

    def test_adds_the_column_and_older_rows_keep_their_id_order(self):
        engine = self._legacy_engine()
        _migrate_uploaded_image_position(engine)
        _migrate_uploaded_image_position(engine)                           # re-run: no "duplicate column"
        self.assertIn("position", {c["name"] for c in sa_inspect(engine).get_columns("uploaded_images")})
        db = sessionmaker(bind=engine)()
        self.assertEqual([i["id"] for i in image_store.by_message(db, [9])[9]], [1, 2])
        msgs = [SimpleNamespace(id=9, role="user", kind="text", generation_id=None)]
        self.assertEqual([r.id for r in image_store.images_for_turn(db, msgs)], [1, 2])
        db.close()

    def test_create_tables_runs_it(self):
        import inspect as pyinspect
        import models
        self.assertIn("_migrate_uploaded_image_position(engine)", pyinspect.getsource(models.create_tables))


class ClaimRaceTest(unittest.TestCase):
    """Two turns sent at once with the same screenshot (two tabs), each with its
    own database session: both pass the checks; only one may take it."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.engine = create_engine(f"sqlite:///{self.dir.name}/race.db")
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        db = self.Session()
        user = User(email="race@test.io", password_hash="x", credits=5, generations_used=0, email_verified=True)
        db.add(user)
        db.commit()
        self.user_id = user.id
        shot = process_image(picture())
        self.ids = [image_store.create(db, self.user_id, shot).id for _ in range(2)]
        db.close()

    def tearDown(self):
        self.engine.dispose()
        self.dir.cleanup()

    def row(self, image_id):
        db = self.Session()
        try:
            r = db.get(UploadedImage, image_id)
            return r.conversation_id, r.message_id
        finally:
            db.close()

    def test_only_one_turn_takes_a_screenshot(self):
        a, b = self.Session(), self.Session()
        self.assertEqual(len(image_store.check_claim(a, self.user_id, self.ids[:1])), 1)
        self.assertEqual(len(image_store.check_claim(b, self.user_id, self.ids[:1])), 1)
        self.assertEqual(len(image_store.claim(a, self.user_id, self.ids[:1], conversation_id=11)), 1)
        with self.assertRaises(image_store.ImageClaimError):
            image_store.claim(b, self.user_id, self.ids[:1], conversation_id=22)
        self.assertEqual(self.row(self.ids[0]), (11, None))
        a.close(), b.close()

    def test_both_screenshots_or_neither(self):
        db = self.Session()
        image_store.claim(db, self.user_id, self.ids[1:], conversation_id=11)
        with self.assertRaises(image_store.ImageClaimError):
            image_store.claim(db, self.user_id, self.ids, conversation_id=22)
        self.assertEqual(self.row(self.ids[0]), (None, None))
        db.close()

    def test_a_claim_attaches_to_its_own_turn_and_a_released_one_is_free_again(self):
        db = self.Session()
        rows = image_store.claim(db, self.user_id, self.ids[:1], conversation_id=11)
        image_store.release(db, rows, conversation_id=22)                       # not its claim: no effect
        self.assertEqual(self.row(self.ids[0]), (11, None))
        image_store.release(db, rows, conversation_id=11)
        self.assertEqual(self.row(self.ids[0]), (None, None))
        rows = image_store.claim(db, self.user_id, self.ids[:1], conversation_id=33)
        image_store.attach(db, rows, 33, 7)
        self.assertEqual(self.row(self.ids[0]), (33, 7))
        image_store.attach(db, rows, 44, 8)                                     # already sent: never moved
        image_store.release(db, rows, conversation_id=33)                       # sent: stays sent
        self.assertEqual(self.row(self.ids[0]), (33, 7))
        db.close()

    def test_someone_elses_or_an_expired_screenshot_cannot_be_claimed(self):
        db = self.Session()
        with self.assertRaises(image_store.ImageClaimError):
            image_store.claim(db, self.user_id + 1, self.ids[:1], conversation_id=11)
        later = datetime.utcnow() + image_store.IMAGE_TTL_UNUSED + timedelta(seconds=1)
        with self.assertRaises(image_store.ImageClaimError):
            image_store.claim(db, self.user_id, self.ids[:1], conversation_id=11, now=later)
        self.assertEqual(self.row(self.ids[0]), (None, None))
        db.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
