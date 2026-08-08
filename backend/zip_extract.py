"""Server-side extraction of a FiveM resource .zip for the Framework Converter's
whole-resource mode. Mirrors the security posture of the deploy companion
(companion/rpforge_deploy/server.lua): reject traversal/absolute paths, whitelist
extensions, cap per-file and total size — this is untrusted user upload, not a
trusted source.

Pure function over bytes in, files out — no I/O beyond reading the zip's own
in-memory buffer, so it stays unit-testable without a running server.
"""
from __future__ import annotations

import io
import zipfile
from typing import Optional

# Same source-file whitelist as the deploy companion's Config.allowedExtensions.
ALLOWED_EXTENSIONS = frozenset({"lua", "html", "css", "js", "json", "md", "sql", "cfg"})

MAX_FILE_BYTES = 1_000_000       # per file
MAX_TOTAL_BYTES = 2_000_000      # across the whole zip's extracted text
MAX_FILES = 60
MAX_ZIP_BYTES = 15_000_000       # raw upload cap, before extraction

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


def _strip_common_prefix(names: "list[str]") -> "dict[str, str]":
    """Zips of a resource folder often wrap everything in one top-level
    directory (GitHub-style 'my-resource-main/...'). Strip that single shared
    prefix so the delimited file names read like the resource root, not the
    zip's own layout. Returns {original_name: display_name}."""
    parts = [n.split("/") for n in names if "/" in n]
    if not parts:
        return {n: n for n in names}
    first = parts[0][0]
    if first and all(p[0] == first for p in parts):
        prefix = first + "/"
        return {n: (n[len(prefix):] if n.startswith(prefix) else n) for n in names}
    return {n: n for n in names}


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
    except zipfile.BadZipFile:
        raise ZipExtractionError("not a valid zip file")

    candidates = [
        info for info in zf.infolist()
        if not info.is_dir()
        and not any(info.filename.startswith(p) for p in _SKIP_PREFIXES)
        and info.filename.rsplit("/", 1)[-1] not in _SKIP_NAMES
    ]
    if not candidates:
        raise ZipExtractionError("zip contained no files")

    display_names = _strip_common_prefix([c.filename for c in candidates])

    files: "list[dict]" = []
    total = 0
    for info in candidates:
        name = info.filename
        if not _is_safe_member_name(name):
            raise ZipExtractionError(f"rejected unsafe path in zip: {name}")
        if info.file_size > MAX_FILE_BYTES:
            raise ZipExtractionError(
                f"{name} is {info.file_size} bytes (over the {MAX_FILE_BYTES}-byte per-file limit)"
            )
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext not in ALLOWED_EXTENSIONS:
            continue  # silently skip binaries / unrecognised files, not an error
        display = display_names.get(name, name)
        if not display or not _is_safe_member_name(display):
            raise ZipExtractionError(f"rejected unsafe path in zip: {display or name}")
        content = zf.read(info).decode("utf-8", errors="replace")
        total += len(content.encode("utf-8"))
        if total > MAX_TOTAL_BYTES:
            raise ZipExtractionError(
                f"zip's extracted text exceeds the {MAX_TOTAL_BYTES}-byte total limit"
            )
        files.append({"name": display, "content": content})
        if len(files) > MAX_FILES:
            raise ZipExtractionError(f"zip contains more than {MAX_FILES} convertible files")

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
