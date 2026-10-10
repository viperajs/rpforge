"""Screenshot → script (2026-10-08): the uploaded screenshots in the database.

An image is uploaded on its own (POST /uploads/images), claimed by the turn
that sends it (claim: one conditional UPDATE, before any credit is held, so two
turns sent at once can't both send it), attached to that turn's user message,
and read by the plan/build turns of that thread until the next delivered build.
Its bytes are deleted:

  * IMAGE_TTL_UNUSED after upload while no generation has used it, and
  * IMAGE_TTL_AFTER_USE after the last generation that used it finished
    (delivered, failed or cancelled),

by purge_expired — run at startup and every SWEEP_INTERVAL_SECONDS (main.py),
and on every upload. Reads treat an expired image as gone at once, so the
sweep's interval never keeps one readable longer. TTL_AFTER_USE + the interval
stays under 24 hours.

No model calls, no credit logic.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Iterable, Optional

from sqlalchemy import case, or_
from sqlalchemy.orm import Session

from image_upload import ProcessedImage
from models import UploadedImage

IMAGE_TTL_UNUSED = timedelta(hours=24)
IMAGE_TTL_AFTER_USE = timedelta(hours=23, minutes=30)
SWEEP_INTERVAL_SECONDS = 15 * 60
MAX_IMAGES_PER_MESSAGE = 2
# Uploaded but not sent yet, per user: the composer holds at most 2, so this
# only stops someone filling the database through the upload endpoint. An
# upload past it deletes the oldest waiting ones (make_room) rather than being
# refused: screenshots left behind by a thread switch or a reload are no longer
# on screen, so a refusal left the user nothing to remove.
MAX_PENDING_IMAGES = 8
_GONE = "A screenshot you attached is no longer available (they are kept for 24 hours). Attach it again."


class ImageClaimError(ValueError):
    """A turn named images it can't use; the message is user-facing."""


def _now(now: Optional[datetime]) -> datetime:
    return now or datetime.utcnow()


def _live(query, now: datetime):
    return query.filter(UploadedImage.data.isnot(None), UploadedImage.expires_at > now)


def create(db: Session, user_id: int, image: ProcessedImage, now: Optional[datetime] = None) -> UploadedImage:
    now = _now(now)
    row = UploadedImage(user_id=user_id, media_type=image.media_type, width=image.width, height=image.height,
                        size_bytes=len(image.data), data=image.data, created_at=now,
                        expires_at=now + IMAGE_TTL_UNUSED)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_owned_live(db: Session, user_id: int, image_id: int, now: Optional[datetime] = None) -> Optional[UploadedImage]:
    return _live(db.query(UploadedImage).filter(UploadedImage.id == image_id, UploadedImage.user_id == user_id),
                 _now(now)).first()


def make_room(db: Session, user_id: int, now: Optional[datetime] = None) -> int:
    """Delete the bytes of `user_id`'s oldest waiting screenshots (uploaded, not
    sent, not being sent) so one more fits under MAX_PENDING_IMAGES. Returns
    how many."""
    now = _now(now)
    ids = [i for (i,) in _live(db.query(UploadedImage.id).filter(UploadedImage.user_id == user_id,
                                                                  UploadedImage.message_id.is_(None),
                                                                  UploadedImage.conversation_id.is_(None)), now)
           .order_by(UploadedImage.id.desc()).offset(MAX_PENDING_IMAGES - 1).all()]
    if ids:
        db.query(UploadedImage).filter(UploadedImage.id.in_(ids)).update(
            {UploadedImage.data: None, UploadedImage.deleted_at: now}, synchronize_session=False)
        db.commit()
    return len(ids)


def _turn_ids(image_ids: "Iterable[int]") -> "list[int]":
    ids = list(dict.fromkeys(image_ids or []))
    if len(ids) > MAX_IMAGES_PER_MESSAGE:
        raise ImageClaimError(f"Attach at most {MAX_IMAGES_PER_MESSAGE} screenshots to one message.")
    return ids


def check_claim(db: Session, user_id: int, image_ids: "Iterable[int]",
                now: Optional[datetime] = None) -> "list[UploadedImage]":
    """The images a turn names, checked before any credit is held: at most
    MAX_IMAGES_PER_MESSAGE, each the user's own, still there, not sent with
    another message and not being sent by another turn. Raises
    ImageClaimError. A check, not a claim: claim() is what takes them."""
    rows = []
    for image_id in _turn_ids(image_ids):
        row = get_owned_live(db, user_id, image_id, now)
        if row is None or row.message_id is not None or row.conversation_id is not None:
            raise ImageClaimError(_GONE)
        rows.append(row)
    return rows


def claim(db: Session, user_id: int, image_ids: "Iterable[int]", conversation_id: int,
          now: Optional[datetime] = None) -> "list[UploadedImage]":
    """Take the images a turn sends for `conversation_id`, before any credit is
    held: one conditional UPDATE over all of them — the user's own, still
    there, not sent and not taken by another turn. Checking and then attaching
    let two turns sent at once (two tabs) both send one screenshot. All or
    none: a lost race rolls back and raises ImageClaimError. attach() puts
    them on the turn's message; release() gives them back when the turn is
    refused before that."""
    ids = _turn_ids(image_ids)
    if not ids:
        return []
    taken = (_live(db.query(UploadedImage).filter(UploadedImage.id.in_(ids), UploadedImage.user_id == user_id,
                                                  UploadedImage.message_id.is_(None),
                                                  UploadedImage.conversation_id.is_(None)), _now(now))
             .update({UploadedImage.conversation_id: conversation_id}, synchronize_session=False))
    if taken != len(ids):
        db.rollback()
        raise ImageClaimError(_GONE)
    db.commit()
    rows = {r.id: r for r in db.query(UploadedImage).filter(UploadedImage.id.in_(ids))}
    return [rows[i] for i in ids]


def attach(db: Session, rows: "list[UploadedImage]", conversation_id: int, message_id: int) -> int:
    """Put the images on the message they were sent with, each at its place in
    `rows` (the turn's image_ids order) — never one already sent with another
    message, or taken by another conversation's turn. Returns how many."""
    ids = [r.id for r in rows]
    if not ids:
        return 0
    count = (db.query(UploadedImage)
             .filter(UploadedImage.id.in_(ids), UploadedImage.message_id.is_(None),
                     or_(UploadedImage.conversation_id.is_(None), UploadedImage.conversation_id == conversation_id))
             .update({UploadedImage.conversation_id: conversation_id, UploadedImage.message_id: message_id,
                      UploadedImage.position: case({i: n for n, i in enumerate(ids)}, value=UploadedImage.id)},
                     synchronize_session=False))
    db.commit()
    return count


def release(db: Session, rows: "list[UploadedImage]", conversation_id: int) -> None:
    """Give back images `conversation_id`'s turn claimed and never sent (it was
    refused after the claim): they can go with the next message."""
    ids = [r.id for r in rows]
    if not ids:
        return
    db.query(UploadedImage).filter(UploadedImage.id.in_(ids), UploadedImage.conversation_id == conversation_id,
                                   UploadedImage.message_id.is_(None)).update(
        {UploadedImage.conversation_id: None}, synchronize_session=False)
    db.commit()


def images_for_turn(db: Session, msgs, now: Optional[datetime] = None) -> "list[UploadedImage]":
    """The screenshots a plan or build in this thread uses: those sent with the
    user's messages since the thread's last delivered build, still there, the
    newest MAX_IMAGES_PER_MESSAGE, oldest message first and each message's in
    the order they were attached (never by id: see UploadedImage.position)."""
    last_build = max((i for i, m in enumerate(msgs) if m.role == "assistant" and m.kind == "build"
                      and m.generation_id), default=-1)
    message_ids = [m.id for m in msgs[last_build + 1:] if m.role == "user"]
    if not message_ids:
        return []
    rows = (_live(db.query(UploadedImage).filter(UploadedImage.message_id.in_(message_ids)), _now(now))
            .order_by(UploadedImage.message_id.desc(), UploadedImage.position.desc(), UploadedImage.id.desc())
            .limit(MAX_IMAGES_PER_MESSAGE).all())
    return list(reversed(rows))


def mark_used(db: Session, image_ids: "Iterable[int]", generation_id: Optional[int],
              finished_at: Optional[datetime] = None) -> None:
    """A generation that used these images finished: they now expire
    IMAGE_TTL_AFTER_USE from now."""
    ids = list(image_ids or [])
    if not ids:
        return
    finished_at = _now(finished_at)
    values = {UploadedImage.expires_at: finished_at + IMAGE_TTL_AFTER_USE}
    if generation_id is not None:
        values[UploadedImage.generation_id] = generation_id
    db.query(UploadedImage).filter(UploadedImage.id.in_(ids), UploadedImage.data.isnot(None)).update(
        values, synchronize_session=False)
    db.commit()


def purge_expired(db: Session, now: Optional[datetime] = None) -> int:
    """Delete the bytes of every expired image. Returns how many."""
    now = _now(now)
    count = (db.query(UploadedImage)
             .filter(UploadedImage.data.isnot(None), UploadedImage.expires_at <= now)
             .update({UploadedImage.data: None, UploadedImage.deleted_at: now}, synchronize_session=False))
    db.commit()
    return count


def delete_now(db: Session, row: UploadedImage, now: Optional[datetime] = None) -> None:
    row.data = None
    row.deleted_at = _now(now)
    db.commit()


def delete_for_conversation(db: Session, conversation_id: int) -> None:
    db.query(UploadedImage).filter(UploadedImage.conversation_id == conversation_id).delete(synchronize_session=False)


def delete_for_user(db: Session, user_id: int) -> None:
    db.query(UploadedImage).filter(UploadedImage.user_id == user_id).delete(synchronize_session=False)


def serialize(row, now: Optional[datetime] = None, present: Optional[bool] = None) -> dict:
    """What the page needs to show it; never the bytes. `present` says whether
    the bytes are still stored when `row` was loaded without them."""
    stored = (row.data is not None) if present is None else present
    available = bool(stored) and row.expires_at > _now(now)
    return {"id": row.id, "media_type": row.media_type, "width": row.width, "height": row.height,
            "available": available,
            "expires_at": row.expires_at.isoformat() + "Z" if available else None}


def by_message(db: Session, message_ids: "Iterable[int]", now: Optional[datetime] = None) -> "dict[int, list[dict]]":
    """The screenshots of each message, in the order they were attached,
    without loading their bytes."""
    ids = list(message_ids or [])
    if not ids:
        return {}
    out: "dict[int, list[dict]]" = {}
    rows = (db.query(UploadedImage.id, UploadedImage.message_id, UploadedImage.media_type, UploadedImage.width,
                     UploadedImage.height, UploadedImage.expires_at, UploadedImage.data.isnot(None).label("present"))
            .filter(UploadedImage.message_id.in_(ids)).order_by(UploadedImage.position, UploadedImage.id).all())
    for row in rows:
        out.setdefault(row.message_id, []).append(serialize(row, now, present=row.present))
    return out
