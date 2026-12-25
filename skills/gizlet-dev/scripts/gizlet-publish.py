#!/usr/bin/env python3
"""Publish a Gizlet built on this computer to gizlet.io (hosted or GitHub-linked).

Usage: gizlet-publish.py [--project DIR] [--repo KEY] COMMAND [ARGS]

Commands:
  login                         Authorize this computer in the browser and store a publish-only token.
  create SLUG                   Create gizlet.io/<your handle>/SLUG from gizlet.toml and write `hosted` into it.
  pack-assets [--out-dir DIR]   Build deterministic shared .gzla asset packs for download = true [[assets]] slots (skipping local-only download = false slots).
  test-detect SCAN_PATH         Test [[assets.detect]] rules in gizlet.toml locally against a directory, file, or .zip archive (no sign-in required).
  upload [--dist DIR]           Patch versions (and Schema 4/5 assets) into .gzl packages locally (zero-copy), upload a dev build, and wait for checks.
  stable [--tag TAG | --build N] Point the stable channel at any ready build (instant switch or rollback).
  status                        Show the gizlet's stable pointer, dev release and builds, or list your hosted gizlets.
  logout                        Forget the stored token.

The project is the current directory unless --project names another. Works with both
hosted gizlets (`hosted = "gizlet.io/<owner>/<slug>"` in gizlet.toml) and GitHub-linked
gizlets (`--repo github.com/<owner>/<repo>` or detected from `git remote get-url origin`).

GIZLET_API_KEY, a gzk_ key with the publish scope, overrides the stored token.
GIZLET_SITE, such as https://gizlet.cc, overrides the site. Otherwise the script
uses the site it remembered, gizlet.io when it answers, or the mirror that the
sites.gizlet.io TXT record lists for the user's region.

See references/release-local.md. Needs Python 3.11 or newer; standard library only.
"""

import argparse
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import http.client
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import zipfile
import zlib

if sys.version_info < (3, 11):
    sys.exit("gizlet-publish.py needs Python 3.11 or newer for tomllib.")

import tomllib


def _load_asset_detect():
    helper_path = Path(__file__).resolve().parent / "asset_detect.py"
    spec = importlib.util.spec_from_file_location("gizlet_asset_detect", helper_path)
    if spec is None or spec.loader is None:
        sys.exit(f"gizlet-publish.py could not load {helper_path}.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_store_art():
    helper_path = Path(__file__).resolve().parent / "store_art.py"
    spec = importlib.util.spec_from_file_location("gizlet_store_art", helper_path)
    if spec is None or spec.loader is None:
        sys.exit(f"gizlet-publish.py could not load {helper_path}.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


asset_detect = _load_asset_detect()
store_art = _load_store_art()

DEFAULT_SITE = "https://gizlet.io"
CLIENT_ID = "gizlet-publish"
USER_AGENT = "gizlet-publish.py/2"
TXT_HOST = "sites.gizlet.io"
DOH_RESOLVERS = (
    "https://doh.pub/dns-query?name=sites.gizlet.io&type=TXT",
    "https://cloudflare-dns.com/dns-query?name=sites.gizlet.io&type=TXT",
)
REGION_LOOKUPS = ("https://api.myip.la/en?json", "https://myip.ipip.net/json")
PROBE_TIMEOUT = 5
LOOKUP_TIMEOUT = 3
API_TIMEOUT = 60
PART_TIMEOUT = 120
PART_ATTEMPTS = 5
UPLOAD_WORKERS = 3
RETRY_DELAYS = (2, 4, 8, 16)
RETRYABLE = frozenset({408, 425, 429, 500, 502, 503, 504})
WAIT_SECONDS = 600
POLL_SECONDS = 3

EOCD_SIG = 0x06054B50
CENTRAL_SIG = 0x02014B50
LOCAL_SIG = 0x04034B50
MAX_META_BYTES = 4 * 1024 * 1024
MAX_MANIFEST_BYTES = 64 * 1024
MAX_ZIP_ENTRIES = 20_000
MAX_CD_BYTES = 8 * 1024 * 1024
MAX_ASSETS = 8
MAX_PACKAGE_BYTES = 2 * 1024 * 1024 * 1024
MAX_WEB_PACKAGE = 512 * 1024 * 1024
MAX_UNPACKED = 4 * 1024 * 1024 * 1024
WEB_TARGET = "wasm32-unknown-emscripten"
FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)
INCOMPRESSIBLE_EXTS = frozenset({
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".ogg",
    ".oga",
    ".ogv",
    ".opus",
    ".mp3",
    ".aac",
    ".m4a",
    ".mp4",
    ".webm",
    ".flac",
    ".zip",
    ".gz",
    ".xz",
    ".zst",
    ".br",
    ".woff2",
})

OWNER_RE = r"[a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?"
SLUG_RE = r"[a-z0-9._-]{1,100}"
KEY = re.compile(rf"gizlet\.io/({OWNER_RE})/({SLUG_RE})")
ANY_KEY = re.compile(rf"(gizlet\.io|github\.com)/({OWNER_RE})/({SLUG_RE})")
GITHUB_REMOTE = re.compile(
    r"^(?:https?://github\.com/|ssh://git@github\.com/|git@github\.com:)([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9._-]{1,100})(?:\.git)?/?$"
)
SLUG = re.compile(r"[A-Za-z0-9._-]{1,100}")
PLAIN_VERSION = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*))?")
TABLE_HEADER = re.compile(r"[ \t]*\[\[?[ \t]*[A-Za-z0-9_\"'. \t-]+\]\]?[ \t]*(?:#[^\r\n]*)?\r?\n?")
VERSION_LINE = re.compile(r"([ \t]*version[ \t]*=[ \t]*)([\"'])([^\"'\r\n]*)\2")
DOMAIN_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
CHECKSUM_MANIFEST_LINE = re.compile(r"^([0-9a-fA-F]{64})( [ *])manifest\.json(\r?)$")
SHA256_RE = re.compile(r"[0-9a-f]{64}")
ASSET_PACK_NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,31}")
ASSET_FILE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,199}")
ID_RE = re.compile(r"[a-z0-9_-]+(\.[a-z0-9_-]+)+")

# What to do about each error code of the publish API, in one line.
HINTS = {
    # Signing in (the device flow)
    "access_denied": "The authorization was declined in the browser; run login again and click Allow.",
    "expired_token": "The code expired before it was approved; run login again and approve it within the time shown.",
    "unauthorized": "The credential was rejected (expired or revoked); run login again, or check GIZLET_API_KEY.",
    # Creating a hosted gizlet
    "bad_slug": "Choose a slug of 1 to 100 letters, digits, '.', '-' or '_' (not '.' or '..'), then run create again.",
    "bad_id": "gizlet.toml's id must be a lowercase reverse-DNS id such as io.gizlet.rocket-snail; fix it, then run again.",
    "bad_version": "Use a plain release version X.Y.Z without '-' or '+' in gizlet.toml, such as 0.2.0.",
    "unverified": "The account needs a verified email or a linked GitHub, X or Discord sign-in; have the user add one at gizlet.io, then run create again.",
    "exists": "This account already has a hosted gizlet with that slug; choose another slug, or put its key in gizlet.toml as hosted if it is this project.",
    "id_taken": "Another gizlet already uses gizlet.toml's id; choose a new id before the first release, then run create again.",
    "too_many_gizlets": "The account already has 20 hosted gizlets, the limit; the user can delete one in the publish console.",
    # Opening a build
    "bad_toml": "Fix gizlet.toml as the message says (run check-project.py), then upload again.",
    "id_mismatch": "gizlet.toml's id is not this gizlet's id; restore the id it was created with, or create a new hosted gizlet.",
    "hosted_mismatch": "gizlet.toml's hosted does not match this gizlet's key; correct it to the key shown by status.",
    "missing_package": "A [[packages]] entry has no package; build every declared package with ./scripts/dev.sh package, then upload again.",
    "extra_package": "A package matches no [[packages]] entry; declare it in gizlet.toml or leave it out, then upload again.",
    "missing_file": "A Store file that gizlet.toml names was not sent and could not be reused; add the file or fix its path, then upload again.",
    "extra_file": "A Store file was sent that gizlet.toml does not name; run upload again.",
    "missing_asset": "A downloadable [[assets]] pack (download = true) was not uploaded or could not be reused; build it with pack-assets (or pass --reuse-assets to reuse an unchanged pack from the latest ready release), then upload again.",
    "extra_asset": "An asset pack was sent that gizlet.toml does not declare as download = true in [[assets]] (or was listed twice); check [[assets]] in gizlet.toml, then upload again.",
    "bad_file": "A file's size or sha256 cannot be right; rebuild the packages, then upload again.",
    "too_many_builds": "This gizlet has opened 50 builds today, the limit; upload again tomorrow.",
    "scope": "This credential cannot do that: run login again, or give GIZLET_API_KEY a key with the publish scope.",
    "not_owner": "Only the account that owns this gizlet can publish it; run logout, then login as that account.",
    "not_bound": "Only GitHub Actions of the repository bound in the publish console can upload this way; bind it there, or upload from this computer.",
    # Uploading and submitting
    "bad_part": "A part did not arrive whole or failed checksum verification; run upload again.",
    "unknown_blob": "No open build needs that file any more; run upload again.",
    "incomplete": "Some files did not finish uploading; run upload again.",
    "packages_not_registered": "Packages were not registered on the build before submit; run upload again.",
    "packages_already_registered": "This build already registered different packages; run upload again for a new build.",
    "build_expired": "The build was not submitted within 24 hours; run upload again for a new build.",
    "blob_mismatch": "An uploaded file did not match its sha256; run upload again.",
    # Stable pointer
    "bad_request": "Pass --tag TAG or --build N for a ready release (run status to list them).",
    "not_promotable": "That release cannot become stable: pick a ready release from status, or upload a new build.",
    "not_ready": "That release has not finished checking yet; wait for it in status, then run stable again.",
    "source_not_mirrored": "That release's packages or asset packs are no longer in storage; upload a fresh build first.",
    "infected": "That release was quarantined by malware checks and cannot be marked stable.",
    "repeat_infringer": "This account or repository owner is suspended from publishing.",
    # Publish console only
    "browser_required": "Only the user can do this, in the publish console at gizlet.io/account#gizlets or the desktop Launcher's Developer → My Gizlets.",
    "github_not_linked": "The user links a GitHub sign-in to the account at gizlet.io before managing a GitHub gizlet or binding a repository.",
    "forbidden": "The user's GitHub account needs admin or maintain permission on the repository.",
    "app_not_installed": "The user installs the Gizlet GitHub App on the private repository, then binds it again.",
    "repo_taken": "That repository is bound to another gizlet or is already published from GitHub; choose another one.",
    "not_found": "No such gizlet for this account; check hosted in gizlet.toml or --repo, or run status to list yours.",
}


class Failure(Exception):
    """Reported as one line, then the script exits 1."""


class Unreachable(Failure):
    """No answer from the server."""


class ApiError(Failure):
    def __init__(self, status, code, message, body, retry_after=None):
        self.status, self.code, self.message, self.body = status, code, message, body
        self.retry_after = retry_after
        super().__init__(describe(code, message, status))

    def field(self, name):
        error = self.body.get("error")
        if isinstance(error, dict) and name in error:
            return error[name]
        return self.body.get(name)


def describe(code, message, status=None):
    hint = HINTS.get(code) if code else None
    if hint is None and status == 401:
        hint = HINTS["unauthorized"]
    label = code or (f"HTTP {status}" if status else "error")
    text = f"{label}: {hint}" if hint else f"{label}: {message or 'no details'}; run status, or report this error."
    if hint and message:
        text += f" (server: {message})"
    return text


def warn(message):
    print(f"warning: {message}", file=sys.stderr)


# Zero-copy ZIP version patcher (matches public/static/app/zip-patch.js byte-for-byte).


class RawBlob:
    """An unmodified file on disk exposed via the same streaming range interface as PatchedZip."""

    def __init__(self, path: Path, name: str, relative: str | None = None):
        self.path = path
        self.name = name
        self.relative = relative
        h = hashlib.sha256()
        total = 0
        with path.open("rb") as f:
            while chunk := f.read(1 << 20):
                h.update(chunk)
                total += len(chunk)
        self.size = total
        self.sha256 = h.hexdigest()

    def read_range(self, offset: int, length: int) -> bytes:
        with self.path.open("rb") as f:
            f.seek(offset)
            data = f.read(length)
        if len(data) != length:
            raise Failure(f"{self.name} changed while uploading; run upload again.")
        return data


def _inflate_raw_capped(comp: bytes, limit: int, label: str) -> bytes:
    try:
        dec = zlib.decompressobj(-zlib.MAX_WBITS)
        out = dec.decompress(comp, limit + 1)
        if len(out) > limit or dec.unconsumed_tail:
            raise Failure(f"{label} is too large to read")
        tail = dec.flush()
        if len(out) + len(tail) > limit:
            raise Failure(f"{label} is too large to read")
        return out + tail
    except zlib.error as error:
        raise Failure(f"{label} could not be decompressed ({error})") from None


def _build_stored_entry(name: str, data: bytes, template: dict) -> tuple[bytes, Callable[[int], bytes]]:
    name_bytes = name.encode("utf-8")
    crc = zlib.crc32(data) & 0xFFFFFFFF
    local_hdr = struct.pack(
        "<IHHHHHIIIHH",
        LOCAL_SIG,
        20,
        0,
        0,
        template["time"],
        template["date"],
        crc,
        len(data),
        len(data),
        len(name_bytes),
        0,
    )
    local = local_hdr + name_bytes + data

    def central(offset: int) -> bytes:
        hdr = struct.pack(
            "<IHHHHHHIIIHHHHHII",
            CENTRAL_SIG,
            template["made_by"],
            20,
            0,
            0,
            template["time"],
            template["date"],
            crc,
            len(data),
            len(data),
            len(name_bytes),
            0,
            0,
            0,
            0,
            template["external"],
            offset,
        )
        return hdr + name_bytes

    return local, central


def asset_filename(app_id: str, name: str) -> str:
    return f"{app_id}-assets-{name}.gzla"


def landing_name(name: str) -> str:
    return unicodedata.normalize("NFC", name.rstrip("/")).lower()


def is_asset_mount(mount) -> bool:
    if not isinstance(mount, str):
        return False
    if mount == "":
        return True
    if not (0 < len(mount) <= 200) or "\\" in mount or ":" in mount or "\0" in mount:
        return False
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in mount):
        return False
    if any(part in ("", ".", "..") for part in mount.split("/")):
        return False
    first = unicodedata.normalize("NFC", mount.split("/", 1)[0]).lower()
    return first != ".gizlet"


def zip_path_problem(name: str) -> str | None:
    if not name:
        return "is empty"
    if "\\" in name or re.match(r"^[A-Za-z]:", name):
        return "is not a relative POSIX path"
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in name):
        return "has a control character"
    trimmed = name[:-1] if name.endswith("/") else name
    if any(part in ("", ".", "..") for part in trimmed.split("/")):
        return "is not canonical (empty, . or .. segment)"
    return None


def _format_manifest_asset(asset: dict, schema: int) -> dict:
    if schema == 4:
        return {
            "name": str(asset["name"]),
            "mount": str(asset.get("mount") or ""),
            "size": int(asset["size"]),
            "sha256": str(asset["sha256"]),
        }
    download = asset.get("download", True) is not False
    out: dict = {"name": str(asset["name"])}
    if asset.get("title"):
        out["title"] = asset["title"]
    if isinstance(asset.get("titles"), dict) and asset["titles"]:
        out["titles"] = asset["titles"]
    out["kind"] = str(asset.get("kind") or "dir")
    out["mount"] = str(asset.get("mount") or "")
    out["download"] = download
    out["required"] = asset.get("required", True) is not False
    if asset.get("detect"):
        out["detect"] = asset["detect"]
    if download:
        out["size"] = int(asset["size"])
        out["sha256"] = str(asset["sha256"])
    return out


def _same_resolved_assets(current, expected: list[dict], schema: int = 4) -> bool:
    if not isinstance(current, list) or len(current) != len(expected):
        return False
    if schema == 5:
        return asset_detect.canonical_json(current) == asset_detect.canonical_json(expected)
    for got, want in zip(current, expected):
        if not isinstance(got, dict):
            return False
        if not set(got.keys()).issubset({"name", "mount", "size", "sha256"}):
            return False
        got_mount = got.get("mount", "")
        got_size = got.get("size")
        if (
            got.get("name") != want["name"]
            or got_mount != want["mount"]
            or isinstance(got_size, bool)
            or got_size != want["size"]
            or got.get("sha256") != want["sha256"]
        ):
            return False
    return True


def read_asset_meta(path: Path) -> dict:
    """Read and validate root `asset.json` (Schema 1) from a `.gzla` archive."""
    with zipfile.ZipFile(path) as archive:
        matches = [info for info in archive.infolist() if info.filename == "asset.json"]
        if len(matches) != 1:
            raise ValueError("has no asset.json at its root" if not matches else "has asset.json twice")
        info = matches[0]
        if info.is_dir():
            raise ValueError("asset.json is a directory")
        if info.file_size > MAX_MANIFEST_BYTES:
            raise ValueError("asset.json is larger than 64 KiB")
        raw = archive.read(info)
    parsed = json.loads(raw.decode("utf-8"))
    if not isinstance(parsed, dict):
        raise ValueError("asset.json is not a JSON object")
    for forbidden in ("version", "target", "tier"):
        if forbidden in parsed:
            raise ValueError(f"asset.json must not contain {forbidden}")
    extra = sorted(set(parsed.keys()) - {"schema", "id", "name", "mount"})
    if extra:
        raise ValueError(f"asset.json has unexpected field(s): {', '.join(extra)}")
    schema = parsed.get("schema")
    if isinstance(schema, bool) or schema != 1:
        raise ValueError(f"asset.json has schema {schema!r}; only 1 is supported")
    app_id = parsed.get("id")
    asset_name = parsed.get("name")
    mount = parsed.get("mount", "")
    if not isinstance(app_id, str) or not app_id:
        raise ValueError("asset.json has no id")
    if not isinstance(asset_name, str) or not ASSET_PACK_NAME.fullmatch(asset_name):
        raise ValueError(f"asset.json has invalid name {asset_name!r}")
    if not is_asset_mount(mount):
        raise ValueError(f"asset.json has invalid mount {mount!r}")
    return {"schema": 1, "id": app_id, "name": asset_name, "mount": mount}


class PatchedZip:
    """Zero-copy virtual `.gzl` archive with `manifest.json` (`version` and optional Schema 4/5 `assets`) and `CHECKSUMS` updated.

    Reads only EOCD, Central Directory, `manifest.json`, and `CHECKSUMS`. All unchanged entries
    remain raw byte slices of the original file (preserving Unix 0o755 modes, timestamps,
    compressed streams, and data descriptors), coalesced into contiguous spans. Thread-safe for
    concurrent part uploads via `read_range(offset, length)`.
    """

    def __init__(
        self,
        path: Path,
        name: str,
        size: int,
        sha256: str,
        manifest: dict,
        patched: bool,
        segments: list[tuple[str, int, int]],
        tail: bytes,
        *,
        patched_assets: bool = False,
        target_schema: int | None = None,
    ):
        self.path = path
        self.name = name
        self.size = size
        self.sha256 = sha256
        self.manifest = manifest
        self.patched = patched
        self.patched_assets = patched_assets
        self.target_schema = target_schema
        self._segments = segments
        self._tail = tail

    @classmethod
    def open(
        cls,
        path: Path,
        target_version: str,
        resolved_assets: list[dict] | None = None,
        *,
        default_kind: str = "app",
        merge_hosted_only: bool = False,
    ) -> "PatchedZip":
        name = path.name
        with path.open("rb") as f:
            file_size = os.fstat(f.fileno()).st_size
            if file_size < 22:
                raise Failure(f"{name}: not a ZIP archive")
            tail_len = min(file_size, 65_557)
            f.seek(file_size - tail_len)
            tail_bytes = f.read(tail_len)

            eocd_pos = -1
            for i in range(len(tail_bytes) - 22, -1, -1):
                if (
                    struct.unpack_from("<I", tail_bytes, i)[0] == EOCD_SIG
                    and i + 22 + struct.unpack_from("<H", tail_bytes, i + 20)[0] == len(tail_bytes)
                ):
                    eocd_pos = i
                    break
            if eocd_pos < 0:
                raise Failure(f"{name}: not a ZIP archive")

            disk, cd_disk, count_disk, count, dir_size, dir_offset = struct.unpack_from("<HHHHII", tail_bytes, eocd_pos + 4)
            if disk != 0 or cd_disk != 0 or count_disk != count:
                raise Failure(f"{name}: spans several disks")
            if count == 0xFFFF or dir_size == 0xFFFFFFFF or dir_offset == 0xFFFFFFFF:
                raise Failure(f"{name}: uses ZIP64, which is not supported")
            eocd_abs = file_size - tail_len + eocd_pos
            if count > MAX_ZIP_ENTRIES:
                raise Failure(f"{name}: has more than {MAX_ZIP_ENTRIES} files")
            if dir_size > MAX_CD_BYTES or dir_offset + dir_size > eocd_abs:
                raise Failure(f"{name}: has a damaged central directory")

            f.seek(dir_offset)
            cd = f.read(dir_size)
            if len(cd) != dir_size:
                raise Failure(f"{name}: has a damaged central directory")

            entries = []
            p = 0
            for _ in range(count):
                if p + 46 > len(cd) or struct.unpack_from("<I", cd, p)[0] != CENTRAL_SIG:
                    raise Failure(f"{name}: has a damaged central directory")
                (
                    made_by,
                    _ver_need,
                    flags,
                    method,
                    mtime,
                    mdate,
                    crc,
                    compressed,
                    uncompressed,
                    name_len,
                    extra_len,
                    comment_len,
                    _disk_start,
                    _internal,
                    external,
                    offset,
                ) = struct.unpack_from("<HHHHHHIIIHHHHHII", cd, p + 4)
                end = p + 46 + name_len + extra_len + comment_len
                if end > len(cd):
                    raise Failure(f"{name}: has a damaged central directory")
                if compressed == 0xFFFFFFFF or uncompressed == 0xFFFFFFFF or offset == 0xFFFFFFFF:
                    raise Failure(f"{name}: uses ZIP64, which is not supported")
                if offset >= dir_offset:
                    raise Failure(f"{name}: has a damaged central directory")
                entry_name = cd[p + 46 : p + 46 + name_len].decode("utf-8", "replace")
                entries.append({
                    "name": entry_name,
                    "record": cd[p:end],
                    "made_by": made_by,
                    "flags": flags,
                    "method": method,
                    "time": mtime,
                    "date": mdate,
                    "crc": crc,
                    "compressed": compressed,
                    "size": uncompressed,
                    "offset": offset,
                    "external": external,
                })
                p = end

            manifest_matches = [e for e in entries if e["name"] == "manifest.json"]
            checksums_matches = [e for e in entries if e["name"] == "CHECKSUMS"]
            if len(manifest_matches) != 1:
                raise Failure(f"{name}: " + ("has no manifest.json at its root" if not manifest_matches else "has manifest.json twice"))
            if len(checksums_matches) != 1:
                raise Failure(f"{name}: " + ("has no CHECKSUMS at its root" if not checksums_matches else "has CHECKSUMS twice"))
            manifest_entry = manifest_matches[0]
            checksums_entry = checksums_matches[0]

            def read_meta(entry: dict) -> bytes:
                ename = entry["name"]
                if entry["flags"] & 1:
                    raise Failure(f"{name}: has an encrypted {ename}")
                if entry["compressed"] > MAX_META_BYTES or entry["size"] > MAX_META_BYTES:
                    raise Failure(f"{name}: has a {ename} too large to read")
                f.seek(entry["offset"])
                lfh = f.read(30)
                if len(lfh) < 30 or struct.unpack_from("<I", lfh, 0)[0] != LOCAL_SIG:
                    raise Failure(f"{name}: has a damaged entry for {ename}")
                lname_len, lextra_len = struct.unpack_from("<HH", lfh, 26)
                f.seek(entry["offset"] + 30 + lname_len + lextra_len)
                comp = f.read(entry["compressed"])
                if len(comp) != entry["compressed"]:
                    raise Failure(f"{name}: has a damaged entry for {ename}")
                if entry["method"] == 0:
                    out = comp
                elif entry["method"] == 8:
                    out = _inflate_raw_capped(comp, MAX_META_BYTES, f"{name}: {ename}")
                else:
                    raise Failure(f"{name}: compresses {ename} with an unsupported method")
                if len(out) != entry["size"] or (zlib.crc32(out) & 0xFFFFFFFF) != entry["crc"]:
                    raise Failure(f"{name}: has a damaged {ename}")
                return out

            try:
                manifest = json.loads(read_meta(manifest_entry).decode("utf-8"))
                if not isinstance(manifest, dict):
                    raise ValueError("not an object")
            except (UnicodeDecodeError, ValueError):
                raise Failure(f"{name}: has a manifest.json that is not a JSON object") from None

            target_schema: int | None = None
            normalized_assets: list[dict] | None = None
            if resolved_assets:
                if merge_hosted_only:
                    existing_assets = manifest.get("assets") if isinstance(manifest.get("assets"), list) else None
                    if isinstance(manifest.get("schema"), bool) or manifest.get("schema") != 5 or existing_assets is None:
                        raise Failure(f"{name}: merge_hosted_only requires an existing schema 5 manifest with assets")
                    resolved_by_name = {str(a["name"]): a for a in resolved_assets if isinstance(a, dict) and a.get("name")}
                    for a in resolved_assets:
                        if a.get("download") is False:
                            raise Failure(f"{name}: merge_hosted_only cannot include non-hosted asset {a.get('name')!r}")
                        if not any(
                            isinstance(e, dict) and e.get("name") == a.get("name") and e.get("download", True) is not False
                            for e in existing_assets
                        ):
                            raise Failure(
                                f"{name}: merge_hosted_only asset {a.get('name')!r} does not match an existing hosted slot"
                            )
                    target_schema = 5
                    normalized_assets = []
                    for existing in existing_assets:
                        upd = resolved_by_name.get(existing.get("name")) if isinstance(existing, dict) else None
                        if upd is None:
                            normalized_assets.append(existing)
                        else:
                            normalized_assets.append(_format_manifest_asset({**existing, **upd, "download": True}, 5))
                else:
                    # Authoritative replacement: resolved_assets from POST .../builds is the complete slot list.
                    # Automatically downgrades schema 5 -> 4 when only plain Schema 4 slots remain.
                    target_schema = 5 if any(asset_detect.asset_uses_schema5(a) for a in resolved_assets) else 4
                    normalized_assets = [_format_manifest_asset(a, target_schema) for a in resolved_assets]

            assets_up_to_date = (
                normalized_assets is None
                or (
                    target_schema is not None
                    and not isinstance(manifest.get("schema"), bool)
                    and manifest.get("schema") == target_schema
                    and isinstance(manifest.get("kind"), str)
                    and bool(manifest.get("kind"))
                    and _same_resolved_assets(manifest.get("assets"), normalized_assets, target_schema)
                )
            )
            patched_assets = not assets_up_to_date

            if manifest.get("version") == target_version and assets_up_to_date:
                segments = [("file", 0, file_size)]
                tail_buf = b""
                total_size = file_size
                patched = False
            else:
                manifest["version"] = target_version
                if normalized_assets is not None and target_schema is not None:
                    manifest["schema"] = target_schema
                    if not manifest.get("kind"):
                        manifest["kind"] = default_kind
                    manifest["assets"] = normalized_assets
                manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
                manifest_sum = hashlib.sha256(manifest_bytes).hexdigest()

                try:
                    checksums_text = read_meta(checksums_entry).decode("utf-8")
                except UnicodeDecodeError:
                    raise Failure(f"{name}: has a CHECKSUMS that is not UTF-8") from None

                replaced = 0
                out_lines = []
                for line in checksums_text.split("\n"):
                    m = CHECKSUM_MANIFEST_LINE.match(line)
                    if m:
                        replaced += 1
                        out_lines.append(f"{manifest_sum}{m.group(2)}manifest.json{m.group(3)}")
                    else:
                        out_lines.append(line)
                if replaced != 1:
                    raise Failure(f"{name}: has a CHECKSUMS without exactly one line for manifest.json")
                checksums_bytes = "\n".join(out_lines).encode("utf-8")

                all_by_offset = sorted(entries, key=lambda e: e["offset"])
                next_start: dict[int, int] = {}
                for idx, curr in enumerate(all_by_offset):
                    nxt = all_by_offset[idx + 1]["offset"] if idx + 1 < len(all_by_offset) else dir_offset
                    if nxt <= curr["offset"]:
                        raise Failure(f"{name}: has overlapping or duplicate entry offsets")
                    next_start[id(curr)] = nxt

                segments = []

                def push_file_range(off: int, length: int) -> None:
                    if length <= 0:
                        return
                    if segments and segments[-1][0] == "file" and segments[-1][1] + segments[-1][2] == off:
                        prev_kind, prev_off, prev_len = segments[-1]
                        segments[-1] = (prev_kind, prev_off, prev_len + length)
                    else:
                        segments.append(("file", off, length))

                pos = 0
                if all_by_offset and all_by_offset[0]["offset"] > 0:
                    push_file_range(0, all_by_offset[0]["offset"])
                    pos = all_by_offset[0]["offset"]

                new_offset: dict[int, int] = {}
                for e in all_by_offset:
                    if e is manifest_entry or e is checksums_entry:
                        continue
                    span_len = next_start[id(e)] - e["offset"]
                    if span_len < 30:
                        raise Failure(f"{name}: has a damaged entry for {e['name']}")
                    new_offset[id(e)] = pos
                    push_file_range(e["offset"], span_len)
                    pos += span_len

                m_local, m_central = _build_stored_entry("manifest.json", manifest_bytes, manifest_entry)
                c_local, c_central = _build_stored_entry("CHECKSUMS", checksums_bytes, checksums_entry)

                m_offset = pos
                pos += len(m_local)
                c_offset = pos
                pos += len(c_local)

                dir_start = pos
                records = []
                for e in entries:
                    if e is manifest_entry:
                        records.append(m_central(m_offset))
                    elif e is checksums_entry:
                        records.append(c_central(c_offset))
                    else:
                        rec = bytearray(e["record"])
                        struct.pack_into("<I", rec, 42, new_offset[id(e)])
                        records.append(bytes(rec))
                new_dir_size = sum(len(r) for r in records)
                eocd = struct.pack(
                    "<IHHHHIIH",
                    EOCD_SIG,
                    0,
                    0,
                    len(entries),
                    len(entries),
                    new_dir_size,
                    dir_start,
                    0,
                )
                total_size = dir_start + new_dir_size + len(eocd)
                if total_size > 0xFFFFFFFF:
                    raise Failure(f"{name}: would need ZIP64, which is not supported")
                tail_buf = b"".join([m_local, c_local, *records, eocd])
                segments.append(("mem", 0, len(tail_buf)))
                patched = True

            # Stream the virtual archive once to compute its final SHA-256 without loading it whole.
            h = hashlib.sha256()
            for kind, seg_off, seg_len in segments:
                if kind == "file":
                    f.seek(seg_off)
                    rem = seg_len
                    while rem > 0:
                        chunk = f.read(min(1 << 20, rem))
                        if not chunk:
                            raise Failure(f"{name} changed while hashing; run upload again.")
                        h.update(chunk)
                        rem -= len(chunk)
                else:
                    h.update(tail_buf[seg_off : seg_off + seg_len])
            digest = h.hexdigest()

        return cls(
            path,
            name,
            total_size,
            digest,
            manifest,
            patched,
            segments,
            tail_buf,
            patched_assets=patched_assets,
            target_schema=target_schema,
        )

    def read_range(self, offset: int, length: int) -> bytes:
        if offset < 0 or length < 0 or offset + length > self.size:
            raise Failure(f"{self.name}: requested range [{offset}, {offset + length}) exceeds size {self.size}")
        if length == 0:
            return b""
        out = bytearray()
        want_start = offset
        want_end = offset + length
        cursor = 0
        file_obj = None
        try:
            for kind, seg_off, seg_len in self._segments:
                seg_start = cursor
                seg_end = cursor + seg_len
                cursor = seg_end
                if seg_end <= want_start:
                    continue
                if seg_start >= want_end:
                    break
                take_start = max(want_start, seg_start) - seg_start
                take_len = min(want_end, seg_end) - max(want_start, seg_start)
                if kind == "file":
                    if file_obj is None:
                        file_obj = self.path.open("rb")
                    file_obj.seek(seg_off + take_start)
                    data = file_obj.read(take_len)
                    if len(data) != take_len:
                        raise Failure(f"{self.name} changed while uploading; run upload again.")
                    out.extend(data)
                else:
                    out.extend(self._tail[seg_off + take_start : seg_off + take_start + take_len])
        finally:
            if file_obj is not None:
                file_obj.close()
        if len(out) != length:
            raise Failure(f"{self.name} read short ({len(out)} of {length} bytes); run upload again.")
        return bytes(out)


# Settings in publish.json: the token, the chosen site, and a pending login.


def config_path():
    if os.name == "nt":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "Gizlet" / "publish.json"
    return Path.home() / ".config" / "gizlet" / "publish.json"


def load_config():
    path = config_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        warn(f"ignoring {path}: {error}")
        return {}
    return data if isinstance(data, dict) else {}


def save_config(config):
    path = config_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        json.dump(config, file, indent=2)
        file.write("\n")
    if os.name != "nt":
        os.chmod(temporary, 0o600)
    os.replace(temporary, path)


# HTTP


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def _retry_after_header(headers) -> float | None:
    if not headers:
        return None
    val = headers.get("Retry-After")
    if not val:
        return None
    try:
        return min(max(float(val), 0.0), 60.0)
    except ValueError:
        return None


def fetch(method, url, *, body=None, data=None, headers=None, timeout=API_TIMEOUT, gizlet=True):
    """Returns (status, raw body). Raises ApiError for an HTTP error, Unreachable without an answer."""
    sent = {"Accept": "application/json", "User-Agent": USER_AGENT}
    if gizlet:
        sent["X-Gizlet-Client"] = "script"
    sent.update(headers or {})
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        sent["Content-Type"] = "application/json"
    if data is not None and "Content-Length" not in sent:
        sent["Content-Length"] = str(len(data))
    request = urllib.request.Request(url, data=data, method=method, headers=sent)
    try:
        with OPENER.open(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        try:
            raw = error.read()
        except (OSError, http.client.HTTPException):
            raw = b""
        finally:
            error.close()
        raise api_error(error.code, raw, retry_after=_retry_after_header(error.headers)) from None
    except urllib.error.URLError as error:
        raise Unreachable(str(error.reason)) from None
    except (OSError, http.client.HTTPException) as error:
        raise Unreachable(str(error) or type(error).__name__) from None


def parse_json(raw):
    try:
        return json.loads(raw) if raw else None
    except (ValueError, UnicodeDecodeError):
        return None


def api_error(status, raw, retry_after=None):
    body = parse_json(raw)
    code, message = None, ""
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict):
            code, message = error.get("code"), error.get("message") or ""
        elif isinstance(error, str):
            code, message = error, body.get("error_description") or ""
    elif raw:
        message = raw[:200].decode("utf-8", "replace").strip()
    return ApiError(status, code, message, body if isinstance(body, dict) else {}, retry_after=retry_after)


# Choosing the site: GIZLET_SITE, the remembered site, gizlet.io, or a mirror.


def normalize_site(value, allow_http):
    value = value.strip().rstrip("/")
    if not value:
        return None
    if "://" not in value:
        value = "https://" + value
    parts = urllib.parse.urlsplit(value)
    schemes = ("http", "https") if allow_http else ("https",)
    try:
        port = parts.port
    except ValueError:
        return None
    if parts.scheme.lower() not in schemes or not parts.hostname or parts.path or parts.query or parts.fragment:
        return None
    if parts.username or parts.password:
        return None
    host = parts.hostname.lower()
    host = f"[{host}]" if ":" in host else host
    return f"{parts.scheme.lower()}://{host}" + (f":{port}" if port else "")


def reachable(site):
    try:
        fetch("GET", site + "/api/v1", timeout=PROBE_TIMEOUT)
    except ApiError as error:
        return error.status < 500
    except Unreachable:
        return False
    return True


def txt_text(record):
    """Joins the quoted strings of a TXT record in presentation format."""
    if not record.startswith('"'):
        return record
    text, rest = "", record
    while rest.startswith('"'):
        close = rest.find('"', 1)
        if close < 0:
            return None
        text += rest[1:close]
        rest = rest[close + 1 :].lstrip()
    return text if not rest else None


def valid_domain(domain):
    labels = domain.split(".")
    return (
        len(domain) <= 253
        and len(labels) > 1
        and all(DOMAIN_LABEL.fullmatch(label) for label in labels)
        and re.search(r"[a-z]", labels[-1]) is not None
    )


def parse_mirrors(text):
    """`code: domain` pairs separated by commas, semicolons or newlines, as the Launchers read them."""
    table = {}
    for entry in re.split(r"[,;\r\n]", text):
        entry = entry.strip()
        if not entry:
            continue
        code, colon, domain = entry.partition(":")
        code, domain = code.strip().lower(), domain.strip().lower()
        if not colon or not re.fullmatch(r"[a-z]{2}", code) or code in table:
            return None
        if domain and not valid_domain(domain):
            return None
        table[code] = domain
    return table


def parse_doh(raw):
    """The mirror table from a DNS-over-HTTPS JSON answer for the sites.gizlet.io TXT record."""
    response = parse_json(raw)
    if not isinstance(response, dict) or response.get("Status") != 0 or response.get("TC"):
        return None
    answers = [
        answer
        for answer in response.get("Answer") or []
        if isinstance(answer, dict)
        and answer.get("type") == 16
        and str(answer.get("name", "")).rstrip(".").lower() == TXT_HOST
    ]
    if len(answers) != 1:
        return None
    text = txt_text(str(answers[0].get("data", "")))
    return parse_mirrors(text) if text is not None else None


def mirror_table():
    for url in DOH_RESOLVERS:
        try:
            _, raw = fetch("GET", url, headers={"Accept": "application/dns-json"}, timeout=LOOKUP_TIMEOUT, gizlet=False)
        except Failure:
            continue
        table = parse_doh(raw)
        if table is not None:
            return table
    return None


def parse_region(raw):
    """The lowercase two-letter region from an api.myip.la or myip.ipip.net answer."""
    data = parse_json(raw)
    if not isinstance(data, dict):
        return None
    location = data.get("location")
    if isinstance(location, dict):
        code = str(location.get("country_code") or "").lower()
        return code if re.fullmatch(r"[a-z]{2}", code) else None
    payload = data.get("data")
    if data.get("ret") == "ok" and isinstance(payload, dict) and isinstance(payload.get("location"), list):
        names = [str(name).strip() for name in payload["location"]] + ["", ""]
        if names[0] in ("中国", "China"):
            for name, code in (("香港", "hk"), ("澳门", "mo"), ("台湾", "tw")):
                if name in names[1]:
                    return code
            return "cn"
    return None


def detect_region():
    for url in REGION_LOOKUPS:
        try:
            _, raw = fetch("GET", url, timeout=LOOKUP_TIMEOUT, gizlet=False)
        except Failure:
            continue
        region = parse_region(raw)
        if region:
            return region
    return None


def discover_site():
    if reachable(DEFAULT_SITE):
        return DEFAULT_SITE
    print(f"{DEFAULT_SITE} did not answer within {PROBE_TIMEOUT} s; looking up its mirrors.", file=sys.stderr)
    table = mirror_table()
    if table is None:
        raise Failure(
            f"Cannot reach {DEFAULT_SITE} or read its mirror list ({TXT_HOST} over DNS-over-HTTPS); "
            "check the connection, or set GIZLET_SITE to a Gizlet site such as https://gizlet.cc."
        )
    region = detect_region()
    candidates = [table[region]] if region and table.get(region) else []
    candidates += sorted({host for host in table.values() if host and host != "gizlet.io"} - set(candidates))
    for host in candidates:
        if reachable(f"https://{host}"):
            return f"https://{host}"
    listed = ", ".join(candidates) or "none listed"
    raise Failure(f"Cannot reach {DEFAULT_SITE} or its mirrors ({listed}); check the connection, or set GIZLET_SITE.")


def resolve_site(config):
    override = os.environ.get("GIZLET_SITE", "").strip()
    if override:
        site = normalize_site(override, allow_http=True)
        if not site:
            raise Failure(f"GIZLET_SITE={override!r} is not a site origin such as https://gizlet.cc.")
        return site, "env"
    remembered = normalize_site(str(config.get("site") or ""), allow_http=False)
    if remembered:
        return remembered, "remembered"
    return discover_site(), "discovered"


# gizlet.toml & repo key resolution


def top_level(lines):
    """Returns (index of the first table header, indices of lines that start outside strings and arrays)."""
    quote, depth, starts = None, 0, set()
    for index, line in enumerate(lines):
        if quote is None and depth == 0:
            if TABLE_HEADER.fullmatch(line):
                return index, starts
            starts.add(index)
        quote, depth = scan(line, quote, depth)
    return len(lines), starts


def scan(line, quote, depth):
    """Follows strings, comments and brackets through one line of TOML."""
    i = 0
    while i < len(line):
        if quote:
            if quote in ('"', '"""') and line[i] == "\\":
                i += 2
            elif line.startswith(quote, i):
                i += len(quote)
                quote = None
            else:
                i += 1
            continue
        if line[i] == "#":
            break
        opener = next((mark for mark in ('"""', "'''", '"', "'") if line.startswith(mark, i)), None)
        if opener:
            quote = opener
            i += len(opener)
            continue
        if line[i] in "[{":
            depth += 1
        elif line[i] in "]}":
            depth -= 1
        i += 1
    if quote in ('"', "'"):
        quote = None
    return quote, depth


def parse_gizlet_key(raw: str) -> str:
    value = raw.strip().lower()
    match = ANY_KEY.fullmatch(value)
    if not match or match.group(3) in (".", ".."):
        raise Failure(
            f"Repository key {raw!r} is not gizlet.io/<owner>/<slug> or github.com/<owner>/<repo>; fix --repo or hosted in gizlet.toml."
        )
    return value


def detect_github_key(root: Path) -> str | None:
    try:
        res = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    m = GITHUB_REMOTE.match(res.stdout.strip())
    if not m:
        return None
    owner, repo = m.group(1).lower(), m.group(2).lower()
    if repo in (".", ".."):
        return None
    candidate = f"github.com/{owner}/{repo}"
    return candidate if ANY_KEY.fullmatch(candidate) else None


class Project:
    def __init__(self, root):
        self.root = root.resolve()
        self.path = self.root / "gizlet.toml"
        if not self.path.is_file():
            raise Failure(f"No gizlet.toml in {self.root}; run from the project directory or pass --project DIR.")
        try:
            self.text = self.path.read_bytes().decode("utf-8")
            self.spec = tomllib.loads(self.text)
        except UnicodeDecodeError:
            raise Failure("gizlet.toml is not UTF-8; save it as UTF-8, then run again.") from None
        except tomllib.TOMLDecodeError as error:
            raise Failure(f"gizlet.toml does not parse: {error}; fix it, then run again.") from None

    def key(self, repo_override: str | None = None, *, required: bool = True) -> str | None:
        """Resolves `gizlet.io/<owner>/<slug>` or `github.com/<owner>/<repo>` from --repo, gizlet.toml `hosted`, or git origin."""
        if repo_override:
            return parse_gizlet_key(repo_override)
        hosted = self.spec.get("hosted")
        if hosted is not None:
            match = KEY.fullmatch(hosted) if isinstance(hosted, str) else None
            if not match or match.group(2) in (".", ".."):
                raise Failure(
                    f"hosted = {hosted!r} in gizlet.toml is not gizlet.io/<owner>/<slug> in lower case; fix it (status lists your hosted gizlets)."
                )
            return hosted
        detected = detect_github_key(self.root)
        if detected:
            return detected
        if not required:
            return None
        raise Failure(
            "gizlet.toml has no hosted key and no GitHub origin remote was found; "
            "run `create SLUG` for a hosted gizlet, or pass `--repo github.com/<owner>/<repo>` for a GitHub gizlet."
        )

    def write(self, text, expected):
        try:
            parsed = tomllib.loads(text)
        except tomllib.TOMLDecodeError:
            parsed = None
        if parsed != expected:
            return False
        self.path.write_bytes(text.encode("utf-8"))
        self.text, self.spec = text, parsed
        return True

    def set_hosted(self, key):
        if self.spec.get("hosted") == key:
            return
        lines = self.text.splitlines(keepends=True)
        end, starts = top_level(lines)
        newline = "\r\n" if "\r\n" in self.text else "\n"
        versions = [i for i in sorted(starts) if i < end and VERSION_LINE.match(lines[i])]
        at = versions[0] + 1 if versions else end
        if at > 0 and not lines[at - 1].endswith("\n"):
            lines[at - 1] += newline
        lines.insert(at, f'hosted = "{key}"{newline}')
        if not self.write("".join(lines), {**self.spec, "hosted": key}):
            raise Failure(f'Could not add hosted to gizlet.toml; add the line hosted = "{key}" before its first table by hand.')


def canonical(path):
    return isinstance(path, str) and not path.startswith("/") and "\\" not in path and all(
        part not in ("", ".", "..") for part in path.split("/")
    )


def human(size):
    if size < 1024:
        return f"{size} B"
    if size < 1048576:
        return f"{size / 1024:.0f} KiB"
    return f"{size / 1048576:.1f} MiB"


# The session: settings, site, credential and API calls.


class Session:
    def __init__(self, args):
        self.args = args
        self.config = load_config()
        self._site = None
        self.site_source = None
        self.rediscovered = False

    @property
    def site(self):
        if self._site is None:
            self._site, self.site_source = resolve_site(self.config)
            if self.site_source == "discovered":
                self.config["site"] = self._site
                save_config(self.config)
                print(f"Using {self._site}; it is remembered in {config_path()}.", file=sys.stderr)
        return self._site

    def token(self):
        key = os.environ.get("GIZLET_API_KEY", "").strip()
        if key:
            return key
        token = self.config.get("token")
        if not isinstance(token, str) or not token:
            raise Failure(
                "Not signed in; run login and have the user click Allow in the browser, or set GIZLET_API_KEY to a key with the publish scope."
            )
        return token

    def project(self, required=True):
        root = Path(self.args.project)
        if not required and not (root / "gizlet.toml").is_file():
            return None
        return Project(root)

    def call(self, method, path, *, body=None, data=None, auth=True, bearer=None, timeout=API_TIMEOUT, content_type=None):
        headers = {}
        if bearer is not None:
            headers["Authorization"] = f"Bearer {bearer}"
        elif auth:
            headers["Authorization"] = f"Bearer {self.token()}"
        if content_type:
            headers["Content-Type"] = content_type
        site = self.site
        try:
            return fetch(method, site + path, body=body, data=data, headers=headers, timeout=timeout)
        except Unreachable as error:
            if self.site_source != "remembered" or self.rediscovered:
                raise Unreachable(
                    f"Cannot reach {site} ({error}); check the connection, or set GIZLET_SITE to another Gizlet site such as https://gizlet.cc."
                ) from None
        # The remembered site stopped answering: choose again once.
        self.rediscovered = True
        self.config.pop("site", None)
        self._site = None
        if self.site == site:
            raise Unreachable(f"Cannot reach {site}; check the connection, or set GIZLET_SITE to another Gizlet site.")
        print(f"{site} did not answer; switched to {self.site}.", file=sys.stderr)
        return self.call(method, path, body=body, data=data, auth=auth, bearer=bearer, timeout=timeout, content_type=content_type)

    def json(self, method, path, body=None, auth=True, bearer=None):
        _, raw = self.call(method, path, body=body, auth=auth, bearer=bearer)
        answer = parse_json(raw)
        if answer is None:
            answer = {}
        if not isinstance(answer, dict):
            raise Failure(f"{self.site} answered {method} {path} with something other than a JSON object; run again later.")
        return answer

    def link(self, path):
        return f"{self.site}/{path}"


def gizlet_path(key: str) -> str:
    return f"/api/v1/gizlets/{key}"


# login / logout


def open_browser(url):
    try:
        return webbrowser.open(url)
    except webbrowser.Error:
        return False


def cmd_login(session, args):
    if os.environ.get("GIZLET_API_KEY"):
        print("Note: GIZLET_API_KEY is set, so other commands use it instead of the token from this login.")
    site = session.site
    pending = session.config.get("pending")
    now = time.time()
    if (
        isinstance(pending, dict)
        and pending.get("site") == site
        and pending.get("client") == CLIENT_ID
        and float(pending.get("expires_at") or 0) > now + 15
    ):
        print("Resuming the authorization started earlier.")
        opened = False
    else:
        answer = session.json("POST", "/api/v1/auth/device/code", {"client_id": CLIENT_ID}, auth=False)
        if not answer.get("device_code") or not answer.get("user_code"):
            raise Failure(f"{site} did not start a device authorization; run login again later.")
        uri = answer.get("verification_uri") or f"{site}/device"
        pending = {
            "site": site,
            "client": CLIENT_ID,
            "device_code": answer["device_code"],
            "user_code": answer["user_code"],
            "verification_uri": uri,
            "verification_uri_complete": answer.get("verification_uri_complete") or uri,
            "interval": int(answer.get("interval") or 5),
            "expires_at": now + int(answer.get("expires_in") or 900),
        }
        session.config["pending"] = pending
        save_config(session.config)
        opened = open_browser(pending["verification_uri_complete"])
    minutes = max(1, round((pending["expires_at"] - now) / 60))
    print(f"Authorize at {pending['verification_uri_complete']}")
    print(f"Code: {pending['user_code']} (check that the page shows the same code, then click Allow; it expires in about {minutes} min)")
    print("Opened it in the default browser." if opened else f"If the page did not open, go to {pending['verification_uri']} and enter the code.")
    print("Waiting for approval...")
    interval = max(1, int(pending["interval"]))
    while time.time() < pending["expires_at"]:
        time.sleep(interval)
        body = {
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            "device_code": pending["device_code"],
            "client_id": CLIENT_ID,
        }
        try:
            answer = session.json("POST", "/api/v1/auth/device/token", body, auth=False)
            error = answer.get("error") if not answer.get("access_token") else None
            code = error.get("code") if isinstance(error, dict) else error
        except ApiError as failure:
            code, answer = failure.code, None
            if code not in ("authorization_pending", "slow_down", "access_denied", "expired_token"):
                raise
        except Unreachable:
            continue
        if code == "authorization_pending":
            continue
        if code == "slow_down":
            interval += 5
            continue
        if code or not answer or not answer.get("access_token"):
            session.config.pop("pending", None)
            save_config(session.config)
            raise Failure(describe(code, "") if code else f"{site} approved no token; run login again.")
        session.config["token"] = answer["access_token"]
        session.config.pop("pending", None)
        if session.site_source != "env":
            session.config["site"] = site
        save_config(session.config)
        print(f"Signed in on {site}. The publish-only token is stored in {config_path()}.")
        return 0
    session.config.pop("pending", None)
    save_config(session.config)
    raise Failure(describe("expired_token", ""))


def cmd_logout(session, args):
    had = bool(session.config.pop("token", None)) | bool(session.config.pop("pending", None))
    save_config(session.config)
    print("Signed out; the token is forgotten." if had else "Not signed in.")
    print("The user can also revoke this computer in the account's device list at gizlet.io.")
    if os.environ.get("GIZLET_API_KEY"):
        print("GIZLET_API_KEY is still set in the environment, so commands keep using it.")
    return 0


# create


def adopt(session, project, key_of):
    """Links gizlet.toml to the caller's hosted gizlet with the same id, if there is one."""
    listing = session.json("GET", "/api/v1/hosted")
    for gizlet in listing.get("gizlets") or []:
        if isinstance(gizlet, dict) and gizlet.get("id") == project.spec.get("id") and KEY.fullmatch(str(gizlet.get("repo"))):
            project.set_hosted(gizlet["repo"])
            print(f"{gizlet['repo']} already exists for {project.spec.get('id')} ({key_of}); gizlet.toml now has hosted = \"{gizlet['repo']}\".")
            return True
    return False


def cmd_create(session, args):
    project = session.project()
    slug = args.slug
    hosted = project.spec.get("hosted")
    if hosted is not None:
        raise Failure(f"gizlet.toml already has hosted = {hosted!r}; this project is created. Use upload, or status to see it.")
    if not SLUG.fullmatch(slug) or slug in (".", ".."):
        raise Failure(describe("bad_slug", f"{slug!r} is not a valid slug"))
    body = {"slug": slug.lower(), "id": project.spec.get("id"), "name": project.spec.get("name")}
    version = project.spec.get("version")
    if isinstance(version, str) and PLAIN_VERSION.fullmatch(version):
        body["version"] = version
    else:
        print(f"gizlet.toml's version {version!r} is not a plain X.Y.Z version; fix version in gizlet.toml before uploading.")
    session.token()
    try:
        state = session.json("POST", "/api/v1/hosted", body)
    except ApiError as error:
        if error.code in ("exists", "id_taken") and adopt(session, project, error.code):
            return 0
        raise
    key = state.get("repo")
    if not isinstance(key, str) or not KEY.fullmatch(key):
        raise Failure(f"{session.site} created the gizlet but answered no key; run status to find it and add hosted to gizlet.toml.")
    project.set_hosted(key)
    print(f"Created {key}. gizlet.toml now has hosted = \"{key}\"; commit it.")
    if state.get("share_url"):
        print(f"Share page: {state['share_url']}")
    print("Next: build every package, then run upload.")
    return 0


# pack-assets (deterministic .gzla builder)


def parse_declared_assets(project: Project, *, require_non_empty: bool = True) -> list[dict]:
    """Validate and return declared `[[assets]]` entries (Schema 4 & 5) from `gizlet.toml`."""
    app_id = project.spec.get("id")
    if not isinstance(app_id, str) or not ID_RE.fullmatch(app_id):
        raise Failure("gizlet.toml needs a lowercase reverse-DNS id.")
    kind = project.spec.get("kind", "app")
    if kind == "runtime":
        raise Failure('kind = "runtime" cannot declare [[assets]].')
    raw_assets = project.spec.get("assets")
    if not isinstance(raw_assets, list) or not raw_assets:
        if require_non_empty:
            raise Failure("gizlet.toml declares no [[assets]]; add [[assets]] entries first.")
        return []
    declared, errors = asset_detect.validate_declared_assets(project.spec, kind)
    if errors:
        raise Failure(errors[0])
    # Validate non-overlapping mounts for locally mountable slots per package.
    for idx, pkg in enumerate(project.spec.get("packages") or []):
        if not isinstance(pkg, dict) or not isinstance(pkg.get("assets"), list):
            continue
        local_mountable = [
            declared[n]
            for n in pkg["assets"]
            if isinstance(n, str) and n in declared and asset_detect.is_local_mountable_asset(declared[n])
        ]
        for a_idx in range(len(local_mountable)):
            for b_idx in range(a_idx + 1, len(local_mountable)):
                a_slot, b_slot = local_mountable[a_idx], local_mountable[b_idx]
                if asset_detect.mounts_overlap(a_slot["mount"], b_slot["mount"]):
                    raise Failure(
                        f"packages[{idx}].assets: locally mountable slots {a_slot['name']!r} "
                        f"(mount {a_slot['mount']!r}) and {b_slot['name']!r} (mount {b_slot['mount']!r}) have overlapping mount paths."
                    )
    return list(declared.values())


def _web_asset_names(project: Project) -> set[str]:
    names: set[str] = set()
    for pkg in project.spec.get("packages") or []:
        if isinstance(pkg, dict) and pkg.get("target") == WEB_TARGET:
            for item in pkg.get("assets") or []:
                if isinstance(item, str):
                    names.add(item)
    return names


def _stream_file_sha256(path: Path) -> tuple[str, int]:
    h = hashlib.sha256()
    total = 0
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
            total += len(chunk)
    return h.hexdigest(), total


def build_asset_pack(
    app_id: str,
    name: str,
    mount: str,
    source_dir: Path,
    out_dir: Path,
    *,
    web_limit: bool = False,
) -> dict:
    """Build a deterministic Schema 1 `.gzla` archive from `source_dir` into `out_dir`."""
    if not source_dir.is_dir():
        raise Failure(f"Source directory for asset pack {name!r} does not exist: {source_dir}")
    filename = asset_filename(app_id, name)
    files: list[tuple[str, Path, int]] = []
    seen_landed: dict[str, tuple[str, bool]] = {}
    seen_ancestors: set[str] = set()
    prefix = f"{mount}/" if mount else ""

    def record_landed(rel_path: str, is_dir: bool) -> None:
        land = landing_name(rel_path)
        prev = seen_landed.get(land)
        if prev is not None and not (prev[1] and is_dir):
            raise Failure(f"{source_dir}: {rel_path!r} and {prev[0]!r} collide on case-insensitive filesystems.")
        slash = land.find("/")
        while slash > 0:
            anc = seen_landed.get(land[:slash])
            if anc is not None and not anc[1]:
                raise Failure(f"{source_dir}: {rel_path!r} collides with file {anc[0]!r} on case-insensitive filesystems.")
            seen_ancestors.add(land[:slash])
            slash = land.find("/", slash + 1)
        if not is_dir and land in seen_ancestors:
            raise Failure(f"{source_dir}: file {rel_path!r} collides with a directory of the same name on case-insensitive filesystems.")
        if prev is None or not is_dir:
            seen_landed[land] = (rel_path, is_dir)

    for dirpath, dirnames, filenames in os.walk(source_dir, followlinks=False):
        dirnames.sort()
        filenames.sort()
        cur_dir = Path(dirpath)
        for dname in dirnames:
            dpath = cur_dir / dname
            st = os.lstat(dpath)
            rel = dpath.relative_to(source_dir).as_posix()
            if stat.S_ISLNK(st.st_mode):
                raise Failure(f"{source_dir}: symbolic link {rel!r} is not allowed in a .gzla asset pack.")
            prob = zip_path_problem(rel + "/")
            if prob:
                raise Failure(f"{source_dir}: directory {rel!r} {prob}.")
            land = landing_name(rel)
            if land == ".gizlet" or land.startswith(".gizlet/"):
                raise Failure(f"{source_dir}: reserved directory {rel!r} is forbidden in a .gzla asset pack.")
            mounted_land = landing_name(f"{prefix}{rel}")
            if mounted_land == ".gizlet" or mounted_land.startswith(".gizlet/"):
                raise Failure(f"{source_dir}: directory {rel!r} mounts onto reserved .gizlet/ path.")
            record_landed(rel + "/", True)

        for fname in filenames:
            fpath = cur_dir / fname
            st = os.lstat(fpath)
            rel = fpath.relative_to(source_dir).as_posix()
            if stat.S_ISLNK(st.st_mode):
                raise Failure(f"{source_dir}: symbolic link {rel!r} is not allowed in a .gzla asset pack.")
            if not stat.S_ISREG(st.st_mode):
                raise Failure(f"{source_dir}: special file {rel!r} is not allowed in a .gzla asset pack.")
            prob = zip_path_problem(rel)
            if prob:
                raise Failure(f"{source_dir}: file {rel!r} {prob}.")
            land = landing_name(rel)
            if land == "asset.json" or land == "checksums":
                raise Failure(f"{source_dir}: {rel!r} conflicts with generated root metadata; remove it from the asset source directory.")
            if land == "manifest.json" or land.endswith("/manifest.json"):
                raise Failure(f"{source_dir}: forbidden manifest.json at {rel!r} inside a .gzla asset pack.")
            if land == ".gizlet" or land.startswith(".gizlet/"):
                raise Failure(f"{source_dir}: reserved path {rel!r} is forbidden in a .gzla asset pack.")
            mounted_land = landing_name(f"{prefix}{rel}")
            if mounted_land in (".gizlet", "manifest.json") or mounted_land.startswith(".gizlet/"):
                raise Failure(f"{source_dir}: {rel!r} mounts onto forbidden path {prefix}{rel!r}.")
            record_landed(rel, False)
            files.append((rel, fpath, st.st_size))

    if not files:
        raise Failure(f"{source_dir}: contains no files to pack for asset pack {name!r}.")
    if len(files) + 2 > MAX_ZIP_ENTRIES:
        raise Failure(f"Asset pack {name!r} has {len(files) + 2} entries, exceeding the {MAX_ZIP_ENTRIES} entry limit.")

    files.sort(key=lambda item: item[0])

    asset_meta = {"schema": 1, "id": app_id, "name": name, "mount": mount}
    asset_json_bytes = (json.dumps(asset_meta, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    asset_json_sha = hashlib.sha256(asset_json_bytes).hexdigest()

    checksum_entries: list[tuple[str, str]] = [("asset.json", asset_json_sha)]
    unpacked_total = len(asset_json_bytes)
    for rel, fpath, _ in files:
        digest, fsize = _stream_file_sha256(fpath)
        checksum_entries.append((rel, digest))
        unpacked_total += fsize

    checksum_entries.sort(key=lambda item: item[0])
    checksums_bytes = "".join(f"{sha}  {rel}\n" for rel, sha in checksum_entries).encode("utf-8")
    if len(checksums_bytes) > MAX_META_BYTES:
        raise Failure(f"Asset pack {name!r} CHECKSUMS exceeds {human(MAX_META_BYTES)}.")
    unpacked_total += len(checksums_bytes)

    if unpacked_total > MAX_UNPACKED:
        raise Failure(f"Asset pack {name!r} unpacks to {human(unpacked_total)}, exceeding the 4 GiB limit.")
    if web_limit and unpacked_total > MAX_WEB_PACKAGE:
        raise Failure(f"Asset pack {name!r} unpacks to {human(unpacked_total)}, exceeding the 512 MiB web limit.")

    out_dir.mkdir(parents=True, exist_ok=True)
    final_path = out_dir / filename
    fd, tmp_name = tempfile.mkstemp(dir=out_dir, prefix=f".{filename}.", suffix=".tmp")
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=False) as zf:
            def make_info(arcname: str, compress_type: int) -> zipfile.ZipInfo:
                zi = zipfile.ZipInfo(arcname, date_time=FIXED_ZIP_TIME)
                zi.create_system = 3
                zi.external_attr = 0o100644 << 16
                zi.compress_type = compress_type
                return zi

            zf.writestr(make_info("asset.json", zipfile.ZIP_STORED), asset_json_bytes)
            zf.writestr(make_info("CHECKSUMS", zipfile.ZIP_STORED), checksums_bytes)
            for rel, fpath, fsize in files:
                ext = Path(rel).suffix.lower()
                ctype = zipfile.ZIP_STORED if (fsize == 0 or ext in INCOMPRESSIBLE_EXTS) else zipfile.ZIP_DEFLATED
                zi = make_info(rel, ctype)
                with fpath.open("rb") as src, zf.open(zi, "w") as dst:
                    while chunk := src.read(1 << 20):
                        dst.write(chunk)

        out_sha, out_size = _stream_file_sha256(tmp_path)
        max_compressed = MAX_WEB_PACKAGE if web_limit else MAX_PACKAGE_BYTES
        if out_size > max_compressed:
            limit_label = "512 MiB web limit" if web_limit else "2 GiB limit"
            raise Failure(f"Asset pack {name!r} is {human(out_size)}, exceeding the {limit_label}.")
        if out_size > 0xFFFFFFFF:
            raise Failure(f"Asset pack {name!r} exceeds the non-ZIP64 archive limit.")
        os.replace(tmp_path, final_path)
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise

    return {
        "name": name,
        "mount": mount,
        "file": filename,
        "size": out_size,
        "sha256": out_sha,
    }


def cmd_pack_assets(session: Session, args):
    project = session.project()
    declared = parse_declared_assets(project)
    by_name = {a["name"]: a for a in declared}

    selected_names: list[str] = []
    if args.name:
        for req in args.name:
            if req not in by_name:
                raise Failure(f"Asset pack {req!r} is not declared in [[assets]] in gizlet.toml.")
            if req not in selected_names:
                selected_names.append(req)
        requested = [by_name[n] for n in selected_names]
    else:
        requested = declared

    source_map: dict[str, Path] = {}
    for spec in args.source or []:
        if "=" not in spec:
            raise Failure(f"--source {spec!r} must have the form NAME=DIR.")
        sname, sdir = spec.split("=", 1)
        sname = sname.strip()
        if sname not in by_name:
            raise Failure(f"--source names {sname!r}, which is not declared in [[assets]] in gizlet.toml.")
        if by_name[sname].get("download", True) is False:
            raise Failure(f"--source names {sname!r}, which has download = false (local-only; not packed or uploaded).")
        if sname in source_map:
            raise Failure(f"--source lists {sname!r} more than once.")
        if not sdir:
            raise Failure(f"--source {spec!r} has an empty directory.")
        source_map[sname] = Path(sdir)

    selected: list[dict] = []
    for asset in requested:
        if asset.get("download", True) is False:
            print(
                f"Skipping local-only asset slot {asset['name']!r} (download = false; not packed or uploaded).",
                file=sys.stderr,
            )
            continue
        selected.append(asset)

    if not selected:
        print(
            "No downloadable [[assets]] slots to pack (all selected slots have download = false).",
            file=sys.stderr,
        )
        if args.json:
            print("[]")
        return 0

    out_dir = Path(args.out_dir) if args.out_dir else project.root / "dist"
    web_assets = _web_asset_names(project)
    results: list[dict] = []

    for asset in selected:
        name = asset["name"]
        mount = asset["mount"]
        if name in source_map:
            src_dir = source_map[name]
        elif args.source_dir:
            base_dir = Path(args.source_dir)
            if len(selected) == 1:
                src_dir = base_dir
            elif (base_dir / name).is_dir():
                src_dir = base_dir / name
            elif mount and (base_dir / mount).is_dir():
                src_dir = base_dir / mount
            else:
                raise Failure(
                    f"Cannot find source directory for asset pack {name!r} under {base_dir}; "
                    f"pass --source {name}=DIR or --name {name} --source-dir DIR."
                )
        elif mount:
            src_dir = project.root / mount
        else:
            raise Failure(
                f"Asset pack {name!r} mounts at the app root (mount = \"\"); "
                f"pass --source {name}=DIR (or --source-dir DIR)."
            )

        info = build_asset_pack(
            project.spec["id"],
            name,
            mount,
            src_dir,
            out_dir,
            web_limit=name in web_assets,
        )
        results.append(info)

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for info in results:
            slot = by_name[info["name"]]
            mount_label = info["mount"] or "(app root)"
            dlc_note = ", optional DLC" if slot.get("required", True) is False else ""
            print(f"Packed {info['name']} -> {out_dir / info['file']} ({human(info['size'])}, mount={mount_label}{dlc_note}, sha256={info['sha256']})")
    return 0


# test-detect (local offline [[assets.detect]] verification)


def cmd_test_detect(session: Session, args):
    project = session.project()
    declared = parse_declared_assets(project, require_non_empty=True)
    by_name = {a["name"]: a for a in declared}
    if args.slot:
        selected: list[dict] = []
        for sname in args.slot:
            if sname not in by_name:
                raise Failure(f"Asset slot {sname!r} is not declared in [[assets]] in gizlet.toml.")
            if not by_name[sname].get("detect"):
                raise Failure(f"Asset slot {sname!r} declares no [[assets.detect]] rules.")
            if by_name[sname] not in selected:
                selected.append(by_name[sname])
    else:
        selected = [a for a in declared if a.get("detect")]
    if not selected:
        raise Failure("gizlet.toml declares no [[assets.detect]] rules to test.")
    if args.max_depth < 0:
        raise Failure("--max-depth must be non-negative.")
    try:
        report = asset_detect.scan_detect_rules(selected, Path(args.scan_path), max_depth=args.max_depth)
    except (FileNotFoundError, ValueError, OSError) as error:
        raise Failure(str(error)) from None
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(asset_detect.format_detect_report(report))
    return 0 if all(slot["matches"] for slot in report["slots"]) else 1


# upload (4-step protocol with zero-copy ZIP patching & 16 MiB x 3 concurrent part uploads)


def prepare_art(project: Project, art_paths: list[str], reusable: set[str], *, reuse_art: bool) -> tuple[list[dict], dict[str, RawBlob]]:
    entries: list[dict] = []
    blobs: dict[str, RawBlob] = {}
    roles_by_path = store_art.store_art_roles(project.spec)
    for relative in art_paths:
        if not canonical(relative):
            raise Failure(f"gizlet.toml names {relative!r}, which is not a path inside the project; fix it.")
        path = project.root / relative
        if reuse_art and relative in reusable:
            entries.append({"path": relative, "reuse": True})
            continue
        if path.is_file():
            roles = roles_by_path.get(relative)
            if roles:
                _, art_errors = store_art.validate_image_file(relative, path, roles)
                if art_errors:
                    raise Failure(f"{art_errors[0]} Run scripts/prepare-art.py to generate and check Store art.")
            blob = RawBlob(path, relative, relative=relative)
            entries.append({"path": relative, "size": blob.size, "sha256": blob.sha256})
            blobs.setdefault(blob.sha256, blob)
            continue
        if relative in reusable:
            print(f"Store file {relative}: not on disk, reusing from previous release.")
            entries.append({"path": relative, "reuse": True})
            continue
        raise Failure(f"gizlet.toml names {relative}, which is not a file in {project.root} (and not in the previous release); add it or fix the path.")
    return entries, blobs


def read_manifest(path: Path):
    with zipfile.ZipFile(path) as archive:
        return json.loads(archive.read("manifest.json"))


def find_local_assets(project: Project, dist: Path, declared_assets: list[dict]) -> dict[str, Path]:
    """Scan `dist` for `.gzla` asset packs matching this project's `id` and declared `[[assets]]`."""
    if not dist.is_dir():
        return {}
    declared_by_name = {str(a["name"]): a for a in declared_assets if isinstance(a, dict) and a.get("name")}
    newest: dict[str, tuple[float, Path]] = {}
    for path in sorted(dist.glob("*.gzla")):
        try:
            meta = read_asset_meta(path)
        except (OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
            warn(f"skipping {path.name}: no readable asset.json ({error}).")
            continue
        if meta["id"] != project.spec.get("id"):
            warn(f"skipping {path.name}: it is an asset pack of {meta['id']}, not {project.spec.get('id')}.")
            continue
        name = meta["name"]
        if name not in declared_by_name:
            warn(f"ignoring {path.name}: gizlet.toml declares no [[assets]] named {name!r}.")
            continue
        if declared_by_name[name].get("download", True) is False:
            warn(f"ignoring {path.name}: asset slot {name!r} has download = false and is not uploaded.")
            continue
        expected_mount = str(declared_by_name[name].get("mount") or "")
        if meta["mount"] != expected_mount:
            raise Failure(
                f"{path.name} has mount {meta['mount']!r} in asset.json, but gizlet.toml says {expected_mount!r}; "
                "rebuild it with pack-assets."
            )
        modified = path.stat().st_mtime
        if name not in newest or modified > newest[name][0]:
            newest[name] = (modified, path)
    return {name: entry[1] for name, entry in newest.items()}


def prepare_assets(
    declared_assets: list[dict],
    local_assets: dict[str, Path],
    reusable_assets: dict[str, dict],
    *,
    dist: Path,
    reuse_assets: bool,
) -> tuple[list[dict], dict[str, RawBlob], dict[str, RawBlob]]:
    entries: list[dict] = []
    blobs: dict[str, RawBlob] = {}
    local_by_name: dict[str, RawBlob] = {}
    for asset in declared_assets:
        name = str(asset["name"])
        if asset.get("download", True) is False:
            print(f"Asset slot {name}: local-only (download = false, 0 B uploaded).")
            continue
        mount = str(asset.get("mount") or "")
        kind = str(asset.get("kind") or "dir")
        expected_file = str(asset.get("file") or "")
        prev = reusable_assets.get(name)
        prev_ok = (
            prev is not None
            and str(prev.get("mount") or "") == mount
            and str(prev.get("kind") or "dir") == kind
        )
        if reuse_assets and prev_ok:
            prev_size = int(prev.get("size") or 0)
            size_note = f"{human(prev_size)}, " if prev_size else ""
            print(f"Asset pack {name}: Reused ({size_note}0 B uploaded).")
            entries.append({"name": name, "reuse": True})
            continue
        if reuse_assets and prev is not None and not prev_ok and name not in local_assets:
            if str(prev.get("mount") or "") != mount:
                raise Failure(
                    f"Asset pack {name!r} changed mount from {prev.get('mount')!r} to {mount!r}; rebuild it with pack-assets."
                )
            raise Failure(
                f"Asset pack {name!r} changed kind from {prev.get('kind') or 'dir'!r} to {kind!r}; rebuild it with pack-assets."
            )
        if name in local_assets:
            path = local_assets[name]
            blob = RawBlob(path, path.name)
            if reuse_assets:
                print(f"Asset pack {name}: not reusable from previous release, using local {blob.name} ({human(blob.size)}).")
            else:
                print(f"Asset pack {name}: {blob.name} ({human(blob.size)})")
            entries.append({"name": name, "size": blob.size, "sha256": blob.sha256})
            blobs.setdefault(blob.sha256, blob)
            local_by_name[name] = blob
            continue
        if prev_ok:
            prev_size = int(prev.get("size") or 0)
            size_note = f"{human(prev_size)}, " if prev_size else ""
            print(f"Asset pack {name}: not in {dist}, Reused ({size_note}0 B uploaded).")
            entries.append({"name": name, "reuse": True})
            continue
        if prev is not None and not prev_ok:
            if str(prev.get("mount") or "") != mount:
                raise Failure(
                    f"Asset pack {name!r} is not in {dist} and its mount changed from {prev.get('mount')!r} to {mount!r}; "
                    "rebuild it with pack-assets."
                )
            raise Failure(
                f"Asset pack {name!r} is not in {dist} and its kind changed from {prev.get('kind') or 'dir'!r} to {kind!r}; "
                "rebuild it with pack-assets."
            )
        label = f"{name!r} ({expected_file})" if expected_file else repr(name)
        raise Failure(
            f"Asset pack {label} is not in {dist} and not reusable from a previous release; "
            "build it with pack-assets."
        )
    return entries, blobs, local_by_name


def choose_package_paths(project: Project, dist: Path, declared: list) -> list[dict]:
    if not dist.is_dir():
        raise Failure(f"{dist} does not exist; build the packages with ./scripts/dev.sh package, or pass --dist DIR.")
    newest = {}
    for path in sorted(dist.glob("*.gzl")):
        try:
            manifest = read_manifest(path)
        except (OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
            warn(f"skipping {path.name}: no readable manifest.json ({error}).")
            continue
        if not isinstance(manifest, dict):
            warn(f"skipping {path.name}: manifest.json is not an object.")
            continue
        if manifest.get("id") != project.spec.get("id"):
            warn(f"skipping {path.name}: it is a package of {manifest.get('id')}, not {project.spec.get('id')}.")
            continue
        pair = (manifest.get("target"), manifest.get("tier"))
        modified = path.stat().st_mtime
        if pair not in newest or modified > newest[pair][0]:
            newest[pair] = (modified, path)
    toml_assets_by_pair: dict[tuple, list[str]] = {}
    for pkg in project.spec.get("packages") or []:
        if isinstance(pkg, dict) and isinstance(pkg.get("assets"), list):
            toml_assets_by_pair[(pkg.get("target"), pkg.get("tier"))] = [str(a) for a in pkg["assets"]]
    wanted_specs = [package for package in declared if isinstance(package, dict)]
    wanted = [(package.get("target"), package.get("tier")) for package in wanted_specs]
    missing = [f"{target} {tier}" for target, tier in wanted if (target, tier) not in newest]
    if missing:
        raise Failure(f"{dist} has no .gzl for {', '.join(missing)}; build them with ./scripts/dev.sh package, then upload again.")
    for target, tier in sorted(newest.keys() - set(wanted), key=str):
        warn(f"ignoring {newest[(target, tier)][1].name}: gizlet.toml declares no {target} {tier} package.")
    chosen = []
    for package in wanted_specs:
        target, tier = package.get("target"), package.get("tier")
        path = newest[(target, tier)][1]
        raw_pkg_assets = package.get("assets")
        pkg_assets = [str(a) for a in raw_pkg_assets] if isinstance(raw_pkg_assets, list) else toml_assets_by_pair.get((target, tier), [])
        print(f"Package {target} {tier}: {path.name}")
        chosen.append({"path": path, "target": target, "tier": tier, "assets": pkg_assets})
    return chosen


def put_part(site: str, path: str, data: bytes, upload_token: str, label: str):
    headers = {
        "Authorization": f"Bearer {upload_token}",
        "Content-Type": "application/octet-stream",
        "Content-Length": str(len(data)),
    }
    url = site + path
    for attempt in range(1, PART_ATTEMPTS + 1):
        try:
            fetch("PUT", url, data=data, headers=headers, timeout=PART_TIMEOUT)
            return
        except ApiError as error:
            if error.status not in RETRYABLE or attempt == PART_ATTEMPTS:
                raise
            delay = error.retry_after if error.retry_after is not None else RETRY_DELAYS[min(attempt - 1, len(RETRY_DELAYS) - 1)]
            reason = f"HTTP {error.status}"
        except Unreachable as error:
            if attempt == PART_ATTEMPTS:
                raise
            delay = RETRY_DELAYS[min(attempt - 1, len(RETRY_DELAYS) - 1)]
            reason = str(error)
        print(f"  {label} failed ({reason}); retrying in {delay:g} s.", file=sys.stderr)
        time.sleep(delay)


def normalize_missing(items, blobs: dict, part_size: int) -> list[dict]:
    out = []
    seen = set()
    for item in items or []:
        if isinstance(item, dict):
            sha = str(item.get("sha256") or "").lower()
            parts = int(item.get("parts") or 0)
            size = item.get("size")
        else:
            sha = str(item or "").lower()
            parts = 0
            size = None
        if not SHA256_RE.fullmatch(sha) or sha in seen:
            continue
        seen.add(sha)
        blob = blobs.get(sha)
        if blob is None:
            raise Failure(f"The Store asked for {sha}, which is not part of this upload; run upload again.")
        if size is not None and int(size) != blob.size:
            raise Failure(f"The Store expects {blob.name} as {size} bytes, but it is {blob.size} bytes.")
        parts = parts or max(1, math.ceil(blob.size / part_size))
        out.append({"sha256": sha, "size": blob.size, "parts": parts, "blob": blob})
    return out


def send_blobs(site: str, base: str, build: int, upload_token: str, missing_items, blobs: dict, part_size: int):
    items = normalize_missing(missing_items, blobs, part_size)
    if not items:
        return 0
    tasks = []
    for item in items:
        blob = item["blob"]
        parts = item["parts"]
        print(f"Uploading {blob.name} ({human(blob.size)}, {parts} part{'s' if parts != 1 else ''}).")
        for part in range(1, parts + 1):
            offset = (part - 1) * part_size
            length = max(0, min(part_size, blob.size - offset))
            tasks.append((item["sha256"], part, parts, blob, offset, length))

    def upload_one(task):
        sha, part, total, blob, offset, length = task
        chunk = blob.read_range(offset, length)
        put_part(site, f"{base}/builds/{build}/blobs/{sha}/{part}", chunk, upload_token, f"{blob.name} part {part}/{total}")
        return length

    sent = 0
    workers = min(UPLOAD_WORKERS, len(tasks))
    if workers <= 1:
        for task in tasks:
            sent += upload_one(task)
        return sent
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(upload_one, task) for task in tasks]
        for future in as_completed(futures):
            sent += future.result()
    return sent


def submit_build(session: Session, site: str, base: str, build: int, upload_token: str, blobs: dict, part_size: int):
    for attempt in (1, 2):
        try:
            return session.json("POST", f"{base}/builds/{build}/submit", {}, bearer=upload_token)
        except ApiError as error:
            if error.code != "incomplete" or attempt == 2:
                raise
            left = error.field("missing") or []
            print(f"{site} is still missing {len(left)} file(s); sending them again.", file=sys.stderr)
            send_blobs(site, base, build, upload_token, left, blobs, part_size)
    raise AssertionError("unreachable")


def find_build(state, tag):
    for build in state.get("builds") or []:
        if isinstance(build, dict) and build.get("tag") == tag:
            return build
    return None


def wait_for(session: Session, base: str, tag: str):
    """Polls GET .../manage until tag is ready or failed, for at most WAIT_SECONDS."""
    deadline = time.monotonic() + WAIT_SECONDS
    shown = None
    while True:
        state = session.json("GET", f"{base}/manage")
        build = find_build(state, tag)
        status = build.get("status") if build else "not listed yet"
        if status != shown:
            print(f"{tag}: {status}")
            shown = status
        if status in ("ready", "failed") or time.monotonic() >= deadline:
            return state, build
        time.sleep(POLL_SECONDS)


def build_error(error):
    if isinstance(error, dict):
        code, message = error.get("code"), error.get("message") or ""
        return describe(code, message) if code else message or json.dumps(error)
    return str(error) if error else "no reason given; run status."


def require_ready(build, tag):
    status = build.get("status") if build else None
    if status == "ready":
        return
    if status == "failed":
        raise Failure(f"{tag} failed its checks: {build_error(build.get('error'))}")
    raise Failure(f"{tag} is still {status or 'not listed'} after {WAIT_SECONDS // 60} minutes; run status later to see the result.")


def print_links(session: Session, state: dict):
    if state.get("share_url"):
        print(f"Share page: {state['share_url']}")
    if state.get("short_link"):
        print(f"Short link: {session.link(state['short_link'])}")


def cmd_upload(session: Session, args):
    project = session.project()
    key = project.key(getattr(args, "repo", None))
    base = gizlet_path(key)
    version_in_toml = project.spec.get("version")
    if not isinstance(version_in_toml, str) or not PLAIN_VERSION.fullmatch(version_in_toml):
        raise Failure(
            f"gizlet.toml version {version_in_toml!r} must be a plain release version without '-' or '+', such as 0.2.4."
        )
    _, device_errors = store_art.validate_device_table(project.spec)
    if device_errors:
        raise Failure(device_errors[0])
    session.token()
    inspected = session.json("POST", "/api/v1/hosted/inspect", {"gizlet_toml": project.text}, auth=False)
    art_paths = list(inspected.get("files") or [])
    declared_assets = [a for a in (inspected.get("assets") or []) if isinstance(a, dict) and a.get("name")]
    hosted_declared_assets = [a for a in declared_assets if a.get("download", True) is not False]

    dist = (Path(args.dist) if args.dist else project.root / "dist").resolve()
    if not dist.is_dir():
        raise Failure(f"{dist} does not exist; build the packages with ./scripts/dev.sh package, or pass --dist DIR.")
    local_assets = find_local_assets(project, dist, declared_assets)

    # Fetch /manage once if art or downloadable shared asset packs need reusable lookup.
    reusable_art: set[str] = set()
    reusable_assets: dict[str, dict] = {}
    need_art_reuse = bool(art_paths) and (
        bool(args.reuse_art) or any(canonical(p) and not (project.root / p).is_file() for p in art_paths)
    )
    need_asset_reuse = bool(hosted_declared_assets) and (
        bool(args.reuse_assets) or any(str(a["name"]) not in local_assets for a in hosted_declared_assets)
    )
    if need_art_reuse or need_asset_reuse:
        try:
            manage = session.json("GET", f"{base}/manage")
            reusable_art = {str(a["path"]) for a in (manage.get("latest_art") or []) if isinstance(a, dict) and a.get("path")}
            reusable_assets = {
                str(a["name"]): a
                for a in (manage.get("latest_reusable_assets") or [])
                if isinstance(a, dict) and a.get("name")
            }
        except ApiError:
            reusable_art = set()
            reusable_assets = {}

    art_entries, blobs = prepare_art(project, art_paths, reusable_art, reuse_art=bool(args.reuse_art))
    asset_entries, asset_blobs, local_asset_blobs = prepare_assets(
        declared_assets,
        local_assets,
        reusable_assets,
        dist=dist,
        reuse_assets=bool(args.reuse_assets),
    )
    for sha, blob in asset_blobs.items():
        blobs.setdefault(sha, blob)
    chosen_pkgs = choose_package_paths(project, dist, inspected.get("packages") or [])

    # Step 1: Open build (single auth check -> reserve build #N + upload_token).
    # Send ONLY download = true slots in body.assets[]; download = false slots are resolved server-side from gizlet.toml.
    open_body: dict = {"gizlet_toml": project.text, "art": art_entries}
    if hosted_declared_assets:
        open_body["assets"] = asset_entries
    opened = session.json("POST", f"{base}/builds", open_body)
    build = opened.get("build")
    tag = opened.get("tag")
    target_version = opened.get("version") or (tag.removeprefix("v") if isinstance(tag, str) else None)
    part_size = int(opened.get("part_size") or 0)
    upload_token = opened.get("upload_token")
    if not build or not tag or not target_version or part_size <= 0 or not upload_token:
        raise Failure(f"{session.site} opened no usable build; run upload again later.")
    print(f"Opened build #{build} ({tag}) of {key}.")

    resolved_by_name: dict[str, dict] = {
        str(a["name"]): a
        for a in (opened.get("resolved_assets") or [])
        if isinstance(a, dict) and a.get("name")
    }
    default_kind = str(project.spec.get("kind") or "app")

    # Step 2: Patch each .gzl locally (zero-copy) to target_version (+ Schema 4/5 assets), compute SHA-256, and register packages.
    pkg_payload = []
    for item in chosen_pkgs:
        pkg_asset_names = item.get("assets") or []
        pkg_resolved: list[dict] | None = None
        if pkg_asset_names:
            missing_resolved = [aname for aname in pkg_asset_names if aname not in resolved_by_name]
            if missing_resolved:
                raise Failure(
                    f"{session.site} did not return resolved_assets for {', '.join(missing_resolved)}; run upload again."
                )
            pkg_resolved = [resolved_by_name[aname] for aname in pkg_asset_names]
        patched = PatchedZip.open(item["path"], target_version, pkg_resolved, default_kind=default_kind)
        if patched.patched:
            schema_num = patched.target_schema or 4
            extra_note = f", schema {schema_num} + {len(pkg_resolved)} asset(s)" if pkg_resolved and patched.patched_assets else ""
            status_note = f"patched -> {target_version}{extra_note}"
        else:
            status_note = f"already {target_version}"
        print(f"  Prepared {patched.name} ({human(patched.size)}, {status_note}).")
        pkg_payload.append({
            "target": item["target"],
            "tier": item["tier"],
            "size": patched.size,
            "sha256": patched.sha256,
        })
        blobs.setdefault(patched.sha256, patched)

    registered = session.json("PUT", f"{base}/builds/{build}/packages", {"packages": pkg_payload}, bearer=upload_token)
    part_size = int(registered.get("part_size") or part_size)
    missing = registered.get("missing") or []
    missing_shas = {
        str(m.get("sha256") if isinstance(m, dict) else m).lower()
        for m in missing
    }
    for aname, ablob in local_asset_blobs.items():
        if ablob.sha256 not in missing_shas:
            print(f"  Asset pack {aname}: Reused ({human(ablob.size)}, 0 B uploaded).")

    # Step 3: Concurrent 16 MiB x 3 part uploads authenticated only by upload_token.
    site = session.site
    if missing:
        send_blobs(site, base, build, upload_token, missing, blobs, part_size)
    else:
        print(f"{site} already has every file of this build.")

    # Step 4: Submit build and wait for read-only server verification.
    submitted = submit_build(session, site, base, build, upload_token, blobs, part_size)
    if submitted.get("status_url"):
        print(f"Checking: {submitted['status_url']}")
    state, entry = wait_for(session, base, tag)
    require_ready(entry, tag)
    platforms = ", ".join(entry.get("platforms") or [])
    print(f"Build #{build} ({tag}) is ready on the dev channel" + (f": {platforms}." if platforms else "."))
    print_links(session, {**submitted, **state})
    return 0


# stable & status


def resolve_target_key(session: Session, args, *, required: bool = True) -> str | None:
    repo_arg = getattr(args, "repo", None)
    if repo_arg:
        return parse_gizlet_key(repo_arg)
    project = session.project(required=False)
    if project:
        return project.key(None, required=required)
    if required:
        raise Failure("No gizlet.toml found and no --repo specified; pass --project DIR or --repo <gizlet.io|github.com>/<owner>/<repo>.")
    return None


def cmd_stable(session: Session, args):
    if args.tag and args.build is not None:
        raise Failure("Pass either --tag TAG or --build N, not both.")
    key = resolve_target_key(session, args, required=True)
    base = gizlet_path(key)
    session.token()

    payload = {}
    if args.tag:
        payload["tag"] = args.tag.strip()
    elif args.build is not None:
        payload["build"] = args.build
    else:
        state = session.json("GET", f"{base}/manage")
        builds = [b for b in state.get("builds") or [] if isinstance(b, dict)]
        chosen = next((b for b in builds if b.get("role") == "latest" and b.get("status") == "ready"), None)
        if chosen is None:
            chosen = next((b for b in builds if b.get("promotable") and b.get("status") == "ready"), None)
        if chosen is None:
            if state.get("stable_tag"):
                raise Failure(f"{state['stable_tag']} is already the only ready release; upload a new build first.")
            raise Failure("There is no ready build to mark as stable yet; run upload first.")
        payload["tag"] = chosen["tag"]

    answer = session.json("POST", f"{base}/stable", payload)
    stable = answer.get("stable") or payload.get("tag")
    previous = answer.get("previous_stable")
    if not stable:
        raise Failure(f"{session.site} updated stable but answered no tag; run status.")
    print(f"Stable channel of {key} now points to {stable}.")
    if previous:
        print(f"Previous stable: {previous} (roll back with: gizlet-publish.py stable --tag {previous}).")
    state = session.json("GET", f"{base}/manage")
    print_links(session, state)
    return 0


def show_state(session: Session, state: dict):
    print(f"{state.get('repo')}  {state.get('name') or ''} ({state.get('id')})")
    print_links(session, state)
    visibility = state.get("visibility")
    if visibility:
        reason = state.get("visibility_reason")
        print(f"Visibility: {visibility}" + (f" ({reason})" if reason else ""))
    print(f"Next build: #{state.get('next_build')}")
    stable = state.get("stable_tag") or state.get("stable") or "-"
    prev = state.get("previous_stable_tag")
    dev = state.get("dev") or "-"
    prev_part = f"   Previous stable: {prev}" if prev else ""
    print(f"Stable: {stable}{prev_part}   Dev: {dev}")
    reusable_assets = [a for a in (state.get("latest_reusable_assets") or []) if isinstance(a, dict) and a.get("name")]
    if reusable_assets:
        summary = ", ".join(
            f"{a['name']} ({a.get('mount') or '/'}, {human(int(a.get('size') or 0))})"
            for a in reusable_assets
        )
        print(f"Shared assets: {summary}")
    if state.get("kind") != "github":
        github = state.get("github")
        if isinstance(github, dict) and github.get("repo"):
            print(f"GitHub: {github['repo']} (its pushes to the default branch upload dev builds)")
        else:
            print("GitHub: not bound (the user can bind a repository in the publish console)")
    builds = [build for build in state.get("builds") or [] if isinstance(build, dict)]
    if not builds:
        print("Builds: none yet; run upload.")
        return
    print("Builds:")
    for build in builds:
        source = build.get("source") if isinstance(build.get("source"), dict) else {}
        commit = str(source.get("commit") or "")[:7]
        origin = " ".join(filter(None, (source.get("kind"), commit)))
        markers = []
        if build.get("is_stable"):
            markers.append("stable")
        elif build.get("is_previous_stable"):
            markers.append("previous-stable")
        if build.get("promotable"):
            markers.append("promotable")
        num = f"#{build['build']}" if build.get("build") is not None else "release"
        line = f"  {num}  {build.get('tag')}  {build.get('status')}  {build.get('role') or ''}  {' '.join(markers)}  {origin}  {build.get('created_at') or ''}"
        print(re.sub(r" {3,}", "  ", line).rstrip())
        if build.get("status") == "failed":
            print(f"      {build_error(build.get('error'))}")


def cmd_status(session: Session, args):
    credential = "GIZLET_API_KEY" if os.environ.get("GIZLET_API_KEY") else f"token in {config_path()}"
    session.token()
    print(f"Site: {session.site} ({session.site_source})   Credential: {credential}")
    key = resolve_target_key(session, args, required=False)
    if key:
        state = session.json("GET", f"{gizlet_path(key)}/manage")
        show_state(session, state)
        return 0
    project = session.project(required=False)
    if project:
        print("gizlet.toml has no hosted key and no GitHub origin remote; run create SLUG or pass --repo.")
    gizlets = [gizlet for gizlet in session.json("GET", "/api/v1/hosted").get("gizlets") or [] if isinstance(gizlet, dict)]
    if not gizlets:
        print("This account has no hosted gizlets yet.")
    for gizlet in gizlets:
        print(
            f"{gizlet.get('repo')}  {gizlet.get('name') or ''}  id {gizlet.get('id')}"
            f"  stable {gizlet.get('stable') or '-'}  dev {gizlet.get('dev') or '-'}  {gizlet.get('share_url') or ''}".rstrip()
        )
    return 0


COMMANDS = {
    "login": cmd_login,
    "create": cmd_create,
    "pack-assets": cmd_pack_assets,
    "test-detect": cmd_test_detect,
    "upload": cmd_upload,
    "stable": cmd_stable,
    "status": cmd_status,
    "logout": cmd_logout,
}


def parser():
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--project", default=argparse.SUPPRESS, help="the project directory, with gizlet.toml (default: the current directory)")
    shared.add_argument("--repo", default=argparse.SUPPRESS, help="gizlet key: gizlet.io/<owner>/<slug> or github.com/<owner>/<repo>")
    main_parser = argparse.ArgumentParser(
        prog="gizlet-publish.py",
        description=__doc__.split("\n\n")[0],
        epilog="See references/release-local.md.",
    )
    main_parser.add_argument("--project", default=".", help="the project directory, with gizlet.toml (default: the current directory)")
    main_parser.add_argument("--repo", default=None, help="gizlet key: gizlet.io/<owner>/<slug> or github.com/<owner>/<repo>")
    commands = main_parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    commands.add_parser("login", parents=[shared], help="authorize this computer in the browser")
    create = commands.add_parser("create", parents=[shared], help="create the hosted gizlet and write hosted into gizlet.toml")
    create.add_argument("slug", metavar="SLUG", help="its name under your handle: letters, digits, '.', '-', '_'")
    pack_assets = commands.add_parser("pack-assets", parents=[shared], help="build deterministic shared .gzla asset packs for download = true [[assets]] slots")
    pack_assets.add_argument("--out-dir", "--out", "--dist", dest="out_dir", metavar="DIR", help="where to write .gzla files (default: dist in the project)")
    pack_assets.add_argument("--source-dir", "--src", dest="source_dir", metavar="DIR", help="source directory for a single pack (or parent directory containing <name>/ or <mount>/)")
    pack_assets.add_argument("--source", "--map", dest="source", action="append", metavar="NAME=DIR", help="map asset pack NAME to source directory DIR (repeatable)")
    pack_assets.add_argument("--name", action="append", metavar="NAME", help="pack only the named [[assets]] entry (repeatable)")
    pack_assets.add_argument("--json", action="store_true", help="print built asset pack metadata as JSON")
    test_detect = commands.add_parser("test-detect", parents=[shared], help="test [[assets.detect]] rules in gizlet.toml against a local directory, file, or .zip archive")
    test_detect.add_argument("scan_path", metavar="SCAN_PATH", help="directory, single file, or .zip archive to test against")
    test_detect.add_argument("--slot", action="append", metavar="NAME", help="test only the named [[assets]] slot (repeatable)")
    test_detect.add_argument("--max-depth", type=int, default=asset_detect.MAX_SCAN_DEPTH, metavar="N", help=f"maximum directory scan depth (default: {asset_detect.MAX_SCAN_DEPTH})")
    test_detect.add_argument("--json", action="store_true", help="print detect results as JSON")
    upload = commands.add_parser("upload", parents=[shared], help="patch .gzl versions (and Schema 4/5 assets) locally, upload a dev build, and wait for checks")
    upload.add_argument("--dist", metavar="DIR", help="where the .gzl and .gzla packages are (default: dist in the project)")
    upload.add_argument("--reuse-art", action="store_true", help="reuse store art from the previous ready release when available")
    upload.add_argument("--reuse-assets", action="store_true", help="reuse shared .gzla asset packs from the previous ready release when available")
    stable = commands.add_parser("stable", parents=[shared], help="point the stable channel at a ready build (instant switch or rollback)")
    stable.add_argument("--tag", metavar="TAG", help="release tag to point stable at (e.g. v0.2.4-dev.53)")
    stable.add_argument("--build", type=int, metavar="N", help="build number to promote or restore. If neither selector is given, use a ready latest build or the first promotable ready build")
    commands.add_parser("status", parents=[shared], help="show stable pointer, dev release and builds, or list your hosted gizlets")
    commands.add_parser("logout", parents=[shared], help="forget the stored token")
    return main_parser


def main(argv=None):
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except AttributeError:
        pass
    args = parser().parse_args(argv)
    session = Session(args)
    try:
        return COMMANDS[args.command](session, args) or 0
    except Failure as failure:
        print(f"gizlet-publish: {failure}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("gizlet-publish: interrupted; run the command again (login resumes its code while it is valid).", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
