"""Server-side extraction of a FiveM resource .zip for the Framework Converter's
whole-resource mode. Mirrors the security posture of the deploy companion
(companion/rpforge_deploy/server.lua): reject traversal/absolute paths, whitelist
extensions, cap per-file and total size — this is untrusted user upload, not a
trusted source.

Pure function over bytes in, files out — no I/O beyond reading the zip's own
in-memory buffer, so it stays unit-testable without a running server. Nothing
is written to disk and nothing in the archive is ever run: source files come
back as text for the model, everything else is skipped unread.

Against zip bombs, the declared sizes are checked before anything is inflated,
and every read is capped at MAX_FILE_BYTES + 1 whatever a header claims — an
entry that lies about its size fails its CRC check instead of filling memory.
"""
from __future__ import annotations

import io
import stat
import struct
import zipfile
import zlib
from dataclasses import dataclass, field
from typing import Optional

# Same source-file whitelist as the deploy companion's Config.allowedExtensions.
ALLOWED_EXTENSIONS = frozenset({"lua", "html", "css", "js", "json", "md", "sql", "cfg"})

MAX_FILE_BYTES = 1_000_000       # per file
MAX_TOTAL_BYTES = 2_000_000      # across the whole zip's extracted text
MAX_FILES = 60
MAX_ZIP_BYTES = 15_000_000       # raw upload cap, before extraction
MAX_ENTRIES = 1000               # entries of any kind (images and folders included)
# What every zip tool writes; anything else is refused rather than half-supported.
READABLE_METHODS = frozenset({zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED})
# Inflating a damaged or hostile entry raises one of these.
_READ_ERRORS = (zipfile.BadZipFile, zlib.error, EOFError, OSError, RuntimeError,
                NotImplementedError, ValueError)

_SKIP_PREFIXES = ("__MACOSX/", ".git/")
_SKIP_NAMES = frozenset({".DS_Store"})


class ZipExtractionError(ValueError):
    """A zip upload that fails validation. Message is user-facing."""


@dataclass(frozen=True)
class Limits:
    """What one upload surface accepts. `max_declared_bytes` caps the sum of
    every entry's declared uncompressed size (images included — a zip bomb's
    bulk is rarely in its .lua files); 0 means no such cap. `max_entries`
    counts every file of any kind, `max_files` the code files that are read."""
    max_zip_bytes: int = MAX_ZIP_BYTES
    max_entries: int = MAX_ENTRIES
    max_files: int = MAX_FILES
    max_file_bytes: int = MAX_FILE_BYTES
    max_total_bytes: int = MAX_TOTAL_BYTES
    max_declared_bytes: int = 0
    extensions: frozenset = ALLOWED_EXTENSIONS


# The Framework Converter's limits: the numbers this module always had.
CONVERT_LIMITS = Limits()


@dataclass
class Extracted:
    """What a zip held: the code files read (manifest first), every file name
    it carried (code or not, the root folder stripped) and that root folder."""
    files: "list[dict]" = field(default_factory=list)
    names: "list[str]" = field(default_factory=list)
    root: str = ""


def _is_safe_member_name(name: str) -> bool:
    if not name or name.startswith("/") or name.startswith("\\"):
        return False
    if ":" in name:  # drive letter / URI scheme
        return False
    if "\\" in name:
        return False
    # A line break or a run of '=' in a name would break the '=== name ==='
    # text the files travel in: the name would end early and the rest of it,
    # with the file's first lines, would read as another file.
    if "===" in name or any(ord(ch) < 32 or ord(ch) == 127 for ch in name):
        return False
    for seg in name.split("/"):
        if seg in (".", ".."):
            return False
    return True


_MANIFEST_NAMES = frozenset({"fxmanifest.lua", "__resource.lua"})


def resource_root_prefix(names: "list[str]") -> str:
    """The folder prefix ('qb-lab/', 'repo-main/[qb]/qb-lab/', or '') that wraps
    the resource inside a zip or a pasted '=== path ===' resource.

    The resource root is wherever its manifest sits, so with exactly one
    manifest that folder is stripped (when every file lives under it). Without
    one, a single top-level folder is stripped only when EVERY name is inside
    it — a root-level resource's own html/ folder must survive, or the
    manifest's ui_page 'html/index.html' would point at a file that no longer
    exists."""
    manifests = [n for n in names if n.rsplit("/", 1)[-1].lower() in _MANIFEST_NAMES]
    if len(manifests) == 1 and "/" in manifests[0]:
        prefix = manifests[0].rsplit("/", 1)[0] + "/"
        if all(n.startswith(prefix) for n in names):
            return prefix
        return ""
    if manifests:
        return ""
    firsts = {n.split("/", 1)[0] for n in names}
    if names and all("/" in n for n in names) and len(firsts) == 1:
        return firsts.pop() + "/"
    return ""


def _strip_common_prefix(names: "list[str]") -> "dict[str, str]":
    """Map each name to its path relative to resource_root_prefix(names), so
    the delimited file names read like the resource root, not the zip's own
    layout. Returns {original_name: display_name}."""
    prefix = resource_root_prefix(names)
    return {n: n[len(prefix):] if prefix and n.startswith(prefix) else n for n in names}


_CENTRAL_RECORD = b"PK\x01\x02"
_CENTRAL_RECORD_BYTES = 46


def _more_entries_than(data: bytes, limit: int) -> bool:
    """Whether the zip's table of contents holds more than `limit` entries,
    found without reading it: the count its end record states, then the
    records themselves, walked no further than one past the limit.

    zipfile.ZipFile reads the whole central directory when it opens an
    archive, and takes its length from the directory's size — the stated
    count is not consulted — so the entry cap, checked on what it returned,
    came after 200,000 records had been parsed (seconds, for an upload of
    11 MB; 2026-11-18). This reads the same end record zipfile will
    (zipfile._EndRecData, zip64 included) and the same bytes it would walk. A
    zip it cannot place answers False: zipfile then says what is wrong with it."""
    try:
        end = zipfile._EndRecData(io.BytesIO(data))
        if not end:
            return False
        if end[zipfile._ECD_ENTRIES_TOTAL] > limit:
            return True
        size = end[zipfile._ECD_SIZE]
        start = end[zipfile._ECD_LOCATION] - size
        if end[zipfile._ECD_SIGNATURE] == zipfile.stringEndArchive64:
            start -= zipfile.sizeEndCentDir64 + zipfile.sizeEndCentDir64Locator
    except (AttributeError, IndexError, TypeError, OSError, struct.error):
        return False
    if start < 0 or size < 0:
        return False
    pos, stop, count = start, min(start + size, len(data)), 0
    while pos + _CENTRAL_RECORD_BYTES <= stop and data[pos:pos + 4] == _CENTRAL_RECORD:
        count += 1
        if count > limit:
            return True
        name, extra, comment = struct.unpack_from("<HHH", data, pos + 28)
        pos += _CENTRAL_RECORD_BYTES + name + extra + comment
    return False


def extract_zip(data: bytes, limits: Limits = CONVERT_LIMITS) -> Extracted:
    """Extract a resource .zip: its code files as [{name, content}] text, plus
    every file name it carried and the root folder that wrapped them.

    Raises ZipExtractionError (message safe to show the user) when the upload
    is malformed, empty of readable files, or exceeds `limits`. Never writes
    to disk — everything happens in memory — and nothing in it is ever run.
    """
    if len(data) > limits.max_zip_bytes:
        raise ZipExtractionError(
            f"zip is {len(data)} bytes (over the {limits.max_zip_bytes}-byte limit)"
        )
    if _more_entries_than(data, limits.max_entries):
        raise ZipExtractionError(f"zip has more than {limits.max_entries} entries")
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
        entries = zf.infolist()
    except (zipfile.BadZipFile, *_READ_ERRORS):
        raise ZipExtractionError("not a valid zip file")
    if len(entries) > limits.max_entries:
        raise ZipExtractionError(f"zip has more than {limits.max_entries} entries")
    seen: set = set()
    for info in entries:
        if info.filename in seen:
            raise ZipExtractionError(f"{info.filename} is in the zip twice")
        seen.add(info.filename)

    candidates = [
        info for info in entries
        if not info.is_dir()
        and not any(info.filename.startswith(p) for p in _SKIP_PREFIXES)
        and info.filename.rsplit("/", 1)[-1] not in _SKIP_NAMES
    ]
    if not candidates:
        raise ZipExtractionError("zip contained no files")
    if len(candidates) > limits.max_entries:
        raise ZipExtractionError(f"zip has {len(candidates)} files (over the {limits.max_entries}-file limit)")

    display_names = _strip_common_prefix([c.filename for c in candidates])
    root = resource_root_prefix([c.filename for c in candidates]).rstrip("/")
    if limits.max_declared_bytes:
        declared_all = sum(info.file_size for info in candidates)
        if declared_all > limits.max_declared_bytes:
            raise ZipExtractionError(
                f"zip unpacks to {declared_all} bytes (over the {limits.max_declared_bytes}-byte limit)"
            )

    # Every check that needs no inflating comes first: paths, links,
    # passwords, methods, and the declared sizes of the files we would read.
    wanted = []
    declared = 0
    for info in candidates:
        name = info.filename
        if not _is_safe_member_name(name):
            raise ZipExtractionError(f"rejected unsafe path in zip: {name}")
        if stat.S_ISLNK(info.external_attr >> 16):
            raise ZipExtractionError(f"{name} is a link — links aren't allowed in a resource zip")
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext not in limits.extensions:
            continue  # silently skip binaries / unrecognised files, not an error
        if info.flag_bits & 0x1:
            raise ZipExtractionError(f"{name} is protected by a password — upload an unencrypted zip")
        if info.compress_type not in READABLE_METHODS:
            raise ZipExtractionError(f"{name} uses a compression method we can't read — re-zip with a standard tool")
        if info.file_size > limits.max_file_bytes:
            raise ZipExtractionError(
                f"{name} is {info.file_size} bytes (over the {limits.max_file_bytes}-byte per-file limit)"
            )
        display = display_names.get(name, name)
        if not display or not _is_safe_member_name(display):
            raise ZipExtractionError(f"rejected unsafe path in zip: {display or name}")
        declared += info.file_size
        if declared > limits.max_total_bytes:
            raise ZipExtractionError(
                f"zip's source files add up to over the {limits.max_total_bytes}-byte total limit"
            )
        wanted.append((info, display))
        if len(wanted) > limits.max_files:
            raise ZipExtractionError(f"zip contains more than {limits.max_files} convertible files")

    files: "list[dict]" = []
    total = 0
    for info, display in wanted:
        try:
            with zf.open(info) as fh:
                raw = fh.read(limits.max_file_bytes + 1)
        except _READ_ERRORS:
            raise ZipExtractionError(f"{info.filename} is damaged — the zip can't be read")
        if len(raw) > limits.max_file_bytes:
            raise ZipExtractionError(f"{info.filename} is over the {limits.max_file_bytes}-byte per-file limit")
        content = raw.decode("utf-8", errors="replace")
        total += len(content.encode("utf-8"))
        if total > limits.max_total_bytes:
            raise ZipExtractionError(
                f"zip's extracted text exceeds the {limits.max_total_bytes}-byte total limit"
            )
        files.append({"name": display, "content": content})

    if not files:
        raise ZipExtractionError(
            "zip contained no files with an allowed extension "
            f"({', '.join(sorted(limits.extensions))})"
        )
    files.sort(key=lambda f: (f["name"].lower() != "fxmanifest.lua", f["name"].lower()))
    names = sorted(display_names.get(c.filename, c.filename) for c in candidates)
    return Extracted(files=files, names=names, root=root)


def extract_zip_files(data: bytes) -> "list[dict]":
    """The Framework Converter's view: the code files alone, at its limits."""
    return extract_zip(data).files


def serialize_files_as_blocks(files: "list[dict]") -> str:
    """Render [{name, content}] as ScriptForge's '=== name ===' delimited text —
    the same format convert_script's multi-file detector parses, so zip-derived
    input goes through the identical whole-resource conversion path as a paste."""
    return "\n\n".join(f"=== {f['name']} ===\n{f['content']}" for f in files)
