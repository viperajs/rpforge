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
import zipfile
import zlib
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


def _is_safe_member_name(name: str) -> bool:
    if not name or name.startswith("/") or name.startswith("\\"):
        return False
    if ":" in name:  # drive letter / URI scheme
        return False
    if "\\" in name:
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


def extract_zip_files(data: bytes) -> "list[dict]":
    """Extract a resource .zip into [{name, content}] text files.

    Raises ZipExtractionError (message safe to show the user) when the upload
    is malformed, empty of convertible files, or exceeds the size/file-count
    caps. Never writes to disk — everything happens in memory.
    """
    if len(data) > MAX_ZIP_BYTES:
        raise ZipExtractionError(
            f"zip is {len(data)} bytes (over the {MAX_ZIP_BYTES}-byte limit)"
        )
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
        entries = zf.infolist()
    except (zipfile.BadZipFile, *_READ_ERRORS):
        raise ZipExtractionError("not a valid zip file")
    if len(entries) > MAX_ENTRIES:
        raise ZipExtractionError(f"zip has more than {MAX_ENTRIES} entries")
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

    display_names = _strip_common_prefix([c.filename for c in candidates])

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
        if ext not in ALLOWED_EXTENSIONS:
            continue  # silently skip binaries / unrecognised files, not an error
        if info.flag_bits & 0x1:
            raise ZipExtractionError(f"{name} is protected by a password — upload an unencrypted zip")
        if info.compress_type not in READABLE_METHODS:
            raise ZipExtractionError(f"{name} uses a compression method we can't read — re-zip with a standard tool")
        if info.file_size > MAX_FILE_BYTES:
            raise ZipExtractionError(
                f"{name} is {info.file_size} bytes (over the {MAX_FILE_BYTES}-byte per-file limit)"
            )
        display = display_names.get(name, name)
        if not display or not _is_safe_member_name(display):
            raise ZipExtractionError(f"rejected unsafe path in zip: {display or name}")
        declared += info.file_size
        if declared > MAX_TOTAL_BYTES:
            raise ZipExtractionError(
                f"zip's source files add up to over the {MAX_TOTAL_BYTES}-byte total limit"
            )
        wanted.append((info, display))
        if len(wanted) > MAX_FILES:
            raise ZipExtractionError(f"zip contains more than {MAX_FILES} convertible files")

    files: "list[dict]" = []
    total = 0
    for info, display in wanted:
        try:
            with zf.open(info) as fh:
                raw = fh.read(MAX_FILE_BYTES + 1)
        except _READ_ERRORS:
            raise ZipExtractionError(f"{info.filename} is damaged — the zip can't be read")
        if len(raw) > MAX_FILE_BYTES:
            raise ZipExtractionError(f"{info.filename} is over the {MAX_FILE_BYTES}-byte per-file limit")
        content = raw.decode("utf-8", errors="replace")
        total += len(content.encode("utf-8"))
        if total > MAX_TOTAL_BYTES:
            raise ZipExtractionError(
                f"zip's extracted text exceeds the {MAX_TOTAL_BYTES}-byte total limit"
            )
        files.append({"name": display, "content": content})

    if not files:
        raise ZipExtractionError(
            "zip contained no files with an allowed extension "
            f"({', '.join(sorted(ALLOWED_EXTENSIONS))})"
        )
    files.sort(key=lambda f: (f["name"].lower() != "fxmanifest.lua", f["name"].lower()))
    return files


def serialize_files_as_blocks(files: "list[dict]") -> str:
    """Render [{name, content}] as ScriptForge's '=== name ===' delimited text —
    the same format convert_script's multi-file detector parses, so zip-derived
    input goes through the identical whole-resource conversion path as a paste."""
    return "\n\n".join(f"=== {f['name']} ===\n{f['content']}" for f in files)
