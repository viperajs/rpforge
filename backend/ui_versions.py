"""UI Preview versions (2026-10-26): which files a generation shows now, its
free element edits, a new version and going back one.

A generation's own output is version 1 and is never rewritten — it is the
build's billing record. An element edit or a new design adds a
generation_versions row with the whole file set after it, and
`generations.ui_version` names the version shown (NULL = 1). Everything that
shows or uses a resource's files — the chat thread, the Account history,
Deploy, the files an "Update script" build edits — reads them through
current_files / current_output.

Moves of `ui_version` are compare-and-swaps from the version the request saw,
so two tabs can't both build on the same version, and the free edits are
taken by one conditional UPDATE each, so two tabs can't both take the last.
"""
from __future__ import annotations

import json
from typing import Iterable, Optional

from sqlalchemy import and_, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, defer

import nui_preview
import credits_v2
from model_tiers import UI_EDIT_CREDITS, UI_EDIT_FREE_PER_GENERATION, UI_REDESIGN_CREDITS
from models import Generation, GenerationVersion

EDIT_TYPE = "ui_edit"
REDESIGN_TYPE = "ui_redesign"
# Generation rows that are the billing record of a UI job — never a resource
# of their own (no files), never in the user's script history.
UI_GENERATION_TYPES = (EDIT_TYPE, REDESIGN_TYPE)
# Generations whose files are the user's own code: a Fix result is rebuilt
# from the user's zip by its diffs, which a later version would break.
_NOT_EDITABLE_TYPES = ("fix",) + UI_GENERATION_TYPES

MAX_INSTRUCTION_SHOWN = 300


def _load(text: Optional[str]):
    try:
        return json.loads(text) if text else None
    except ValueError:
        return None


def output_of(gen: Optional[Generation]) -> Optional[dict]:
    out = _load(gen.output) if gen is not None else None
    return out if isinstance(out, dict) else None


def version_of(gen: Generation) -> int:
    """The version a generation shows: 1 (its own output) until an edit."""
    version = getattr(gen, "ui_version", None)
    return version if isinstance(version, int) and version > 1 else 1


def current_rows(db: Session, gens: Iterable[Generation]) -> "dict[int, GenerationVersion]":
    """One query for the version rows the given generations show (those past
    version 1), by generation id."""
    wanted = [(g.id, version_of(g)) for g in gens if g is not None and version_of(g) > 1]
    if not wanted:
        return {}
    rows = db.query(GenerationVersion).filter(or_(*[
        and_(GenerationVersion.generation_id == gid, GenerationVersion.version == v) for gid, v in wanted
    ])).all()
    return {r.generation_id: r for r in rows}


def overlay(output: Optional[dict], row: Optional[GenerationVersion]) -> Optional[dict]:
    """`output` as the version `row` shows it: its files and its check results."""
    if output is None or row is None:
        return output
    files = _load(row.files)
    if not isinstance(files, list):
        return output
    shown = {**output, "files": files, "ui_version": row.version}
    verification = _load(row.verification)
    if isinstance(verification, dict):
        shown["verification"] = verification
    return shown


def current_output(db: Session, gen: Optional[Generation],
                   rows: "Optional[dict[int, GenerationVersion]]" = None) -> Optional[dict]:
    """The generation's output with the files of the version it shows now.
    `rows` is current_rows()'s prefetch for a list."""
    out = output_of(gen)
    if out is None or version_of(gen) <= 1:
        return out
    row = (rows or {}).get(gen.id) if rows is not None else current_rows(db, [gen]).get(gen.id)
    return overlay(out, row)


def current_files(db: Session, gen: Optional[Generation]) -> "Optional[list[dict]]":
    out = current_output(db, gen)
    return out.get("files") if out else None


def editable(gen: Optional[Generation], output: Optional[dict]) -> bool:
    """A delivered resource with a NUI page that the UI Preview may change."""
    if gen is None or output is None or gen.type in _NOT_EDITABLE_TYPES:
        return False
    files = output.get("files") or []
    return bool(files) and nui_preview.has_ui(files)


def free_edits_left(gen: Generation) -> int:
    return max(0, UI_EDIT_FREE_PER_GENERATION - (gen.ui_free_edits_used or 0))


def take_free_edit(db: Session, generation_id: int) -> bool:
    """Take one of the generation's free element edits, if one is left — one
    conditional UPDATE, so two tabs can't both take the last."""
    matched = (db.query(Generation)
               .filter(Generation.id == generation_id,
                       Generation.ui_free_edits_used < UI_EDIT_FREE_PER_GENERATION)
               .update({Generation.ui_free_edits_used: Generation.ui_free_edits_used + 1},
                       synchronize_session=False))
    db.commit()
    return bool(matched)


def give_back_free_edit(db: Session, generation_id: int) -> None:
    """A free edit that wasn't delivered is free again."""
    (db.query(Generation)
     .filter(Generation.id == generation_id, Generation.ui_free_edits_used > 0)
     .update({Generation.ui_free_edits_used: Generation.ui_free_edits_used - 1}, synchronize_session=False))
    db.commit()


def save_version(db: Session, gen: Generation, base_version: int, kind: str, files: "list[dict]",
                 changes: "list[dict]", instruction: str = "", selector: Optional[str] = None,
                 verification: Optional[dict] = None, credits_charged: int = 0,
                 free: bool = False) -> Optional[GenerationVersion]:
    """Add the next version and show it — only if the generation still shows
    `base_version` (a compare-and-swap). None when it moved meanwhile (another
    tab's edit or undo) or another save took the same version number: nothing
    is written then."""
    gen_id = gen.id
    last = db.query(func.max(GenerationVersion.version)).filter(GenerationVersion.generation_id == gen_id).scalar()
    row = GenerationVersion(
        generation_id=gen_id, user_id=gen.user_id, version=max(last or 1, 1) + 1, base_version=base_version,
        kind=kind, files=json.dumps(files), changes=json.dumps(changes), instruction=instruction or None,
        selector=selector, verification=json.dumps(verification) if verification else None,
        credits_charged=credits_charged, free=free)
    try:
        db.add(row)
        db.flush()
        matched = (db.query(Generation)
                   .filter(Generation.id == gen_id, func.coalesce(Generation.ui_version, 1) == base_version)
                   .update({Generation.ui_version: row.version}, synchronize_session=False))
        if not matched:
            db.rollback()
            return None
        db.commit()
    except IntegrityError:
        db.rollback()
        return None
    db.refresh(row)
    return row


def link_billing(db: Session, version_id: int, billing_generation_id: int) -> None:
    db.query(GenerationVersion).filter(GenerationVersion.id == version_id).update(
        {GenerationVersion.billing_generation_id: billing_generation_id}, synchronize_session=False)
    db.commit()


def undo(db: Session, gen: Generation, version: int) -> Optional[int]:
    """Show the version `version` was made from — only while the generation
    still shows `version`. The version it was made from, or None (nothing to
    undo, or it moved meanwhile). The undone version stays in the history."""
    if version <= 1:
        return None
    row = (db.query(GenerationVersion)
           .filter(GenerationVersion.generation_id == gen.id, GenerationVersion.version == version).first())
    if row is None:
        return None
    matched = (db.query(Generation)
               .filter(Generation.id == gen.id, func.coalesce(Generation.ui_version, 1) == version)
               .update({Generation.ui_version: row.base_version}, synchronize_session=False))
    db.commit()
    return row.base_version if matched else None


def restore(db: Session, gen: Generation, version: int, to: int) -> Optional[int]:
    """Show version `to` — 1 (the generation itself) or one of its saved
    versions — only while the generation still shows `version` (Design mode's
    version list). `to`, or None (no such version, already shown, or it moved
    meanwhile). Nothing is deleted: every version stays in the history."""
    if to == version or to < 1:
        return None
    if to > 1 and (db.query(GenerationVersion)
                   .filter(GenerationVersion.generation_id == gen.id, GenerationVersion.version == to).first()) is None:
        return None
    matched = (db.query(Generation)
               .filter(Generation.id == gen.id, func.coalesce(Generation.ui_version, 1) == version)
               .update({Generation.ui_version: to}, synchronize_session=False))
    db.commit()
    return to if matched else None


def versions(db: Session, generation_id: int) -> "list[GenerationVersion]":
    """The history, without each version's whole files (they load on access)."""
    return (db.query(GenerationVersion).filter(GenerationVersion.generation_id == generation_id)
            .options(defer(GenerationVersion.files), defer(GenerationVersion.changes),
                     defer(GenerationVersion.verification))
            .order_by(GenerationVersion.version).all())


def _iso(dt) -> Optional[str]:
    return dt.isoformat() + "Z" if dt else None


def info(db: Session, gen: Generation) -> dict:
    """What the preview's version bar shows: the version on screen, the
    history (version 1 is the generation itself), whether Undo can go back,
    the current version's diffs, and what the next edit and a new design cost."""
    current = version_of(gen)
    rows = versions(db, gen.id)
    history = [{"version": 1, "base_version": None, "kind": "original", "instruction": None, "selector": None,
                "credits_charged": gen.credits_charged or 0, "free": False, "created_at": _iso(gen.created_at)}]
    changes = []
    for r in rows:
        history.append({
            "version": r.version, "base_version": r.base_version, "kind": r.kind,
            "instruction": (r.instruction or "")[:MAX_INSTRUCTION_SHOWN] or None, "selector": r.selector,
            "credits_charged": r.credits_charged or 0, "free": bool(r.free), "created_at": _iso(r.created_at),
        })
        if r.version == current:
            changes = _load(r.changes) or []
    left = free_edits_left(gen)
    return {
        "generation_id": gen.id,
        "version": current,
        "versions": history,
        "can_undo": current > 1,
        "changes": changes,
        "free_edits_left": left,
        "edit_credits": 0 if left else credits_v2.ui_price("edit"),
        "redesign_credits": credits_v2.ui_price("redesign"),
    }


def delete_for_user(db: Session, user_id: int) -> None:
    db.query(GenerationVersion).filter(GenerationVersion.user_id == user_id).delete(synchronize_session=False)
