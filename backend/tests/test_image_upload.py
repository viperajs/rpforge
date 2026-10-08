"""Screenshot → script (2026-10-08): uploading a screenshot (image_upload.py),
keeping it for at most 24 hours (image_store.py, the sweeper) and sending it
to the model with a plan or build turn (ai_generator, main._chat_build).

The Anthropic client is faked — nothing here calls the API.

Run directly:  python3 tests/test_image_upload.py
"""
import asyncio
import io
import json
import os
import struct
import sys
import unittest
import zlib
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import ai_generator
import image_store
import image_upload
import main
import rate_limit
from auth import get_current_user
from image_upload import ImageRejected, process_image
from models import Base, ChatMessage, Generation, UploadedImage, User, get_db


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


class ProcessTest(unittest.TestCase):
    def test_png_jpeg_and_webp_are_accepted_by_their_bytes(self):
        for fmt, media in (("PNG", "image/png"), ("JPEG", "image/jpeg"), ("WEBP", "image/webp")):
            out = process_image(picture(fmt))
            self.assertEqual(out.media_type, media, fmt)
            self.assertEqual((out.width, out.height), (800, 450))
            self.assertEqual(Image.open(io.BytesIO(out.data)).format, fmt)

    def test_other_formats_and_non_images_are_refused(self):
        for data in (picture("GIF"), picture("BMP"), b"<svg xmlns='http://www.w3.org/2000/svg'/>",
                     b"just text", b"\x89PNG\r\n\x1a\n" + b"\x00" * 40):
            with self.assertRaises(ImageRejected):
                process_image(data)
        with self.assertRaises(ImageRejected):
            process_image(b"")

    def test_over_five_megabytes_is_413(self):
        self.assertEqual(image_upload.MAX_UPLOAD_BYTES, 5 * 1024 * 1024)
        with self.assertRaises(ImageRejected) as ctx:
            process_image(b"\x89PNG" + b"\x00" * image_upload.MAX_UPLOAD_BYTES)
        self.assertEqual(ctx.exception.status, 413)

    def test_decompression_bombs_are_refused_before_decoding(self):
        for w, h in ((7000, 7000), (30000, 30000)):          # 49 MP: ours; 900 MP: Pillow's own guard
            with self.assertRaises(ImageRejected, msg=(w, h)):
                process_image(huge_png_header(w, h))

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

    def test_waiting_screenshots_are_capped(self):
        for _ in range(image_store.MAX_PENDING_IMAGES):
            self.assertEqual(self.upload().status_code, 200)
        r = self.upload()
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.json()["detail"]["error"], "too_many_images")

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
