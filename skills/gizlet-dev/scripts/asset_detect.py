#!/usr/bin/env python3
"""Shared Schema 5 `[[assets]]` validation and local `[[assets.detect]]` evaluator.

Used by both `check-project.py` and `gizlet-publish.py`. Standard library only
(Python 3.11+). Matches the Gizlet Store backend (`src/schema.ts`, `src/check.ts`)
and Gizlet OS / desktop Launcher runtime semantics (`zip_inspect.rs`, `rule_tree.rs`).
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import unicodedata
import zlib

MAX_ASSETS = 8
ASSET_KINDS = ("dir", "file")
ASSET_FIELDS = frozenset({"name", "mount", "kind", "download", "required", "title", "titles", "detect"})
ASSET_PACK_NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,31}")
ASSET_FILE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,199}")
LANG_TAG = re.compile(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*")
SHA256_LOWER = re.compile(r"[0-9a-f]{64}")
DETECT_EXT = re.compile(r"\.[a-z0-9][a-z0-9._+-]{0,15}")

MAX_DETECT_RULES = 4
MAX_DETECT_DIRS = 8
MAX_DETECT_FILES = 16
MAX_DETECT_EXCLUDE = 8
MAX_DETECT_EXTENSIONS = 8
MAX_DETECT_SHA256 = 16
MAX_DETECT_CHECKS = 4
MAX_DETECT_OFFSET = 1024 * 1024
MAX_DETECT_LITERAL_BYTES = 64
MAX_DETECT_EQUALS_ITEMS = 16
DEFAULT_DETECT_HEAD_BYTES = 4096
MAX_DETECT_HEAD_BYTES = 65536
MAX_DETECT_ZIP_ENTRIES = 8

MAX_ZIP_ROM_BYTES = 64 * 1024 * 1024
MAX_SHA256_BYTES = 64 * 1024 * 1024
MAX_CD_BYTES = 16 * 1024 * 1024
MAX_SCAN_DEPTH = 5
MAX_SAFE_INT = (1 << 53) - 1

EOCD_SIG = 0x06054B50
CENTRAL_SIG = 0x02014B50
LOCAL_SIG = 0x04034B50

DIR_RULE_FIELDS = frozenset({"steam_app_id", "dirs", "files", "exclude", "root", "checks"})
FILE_RULE_FIELDS = frozenset({"extensions", "sha256", "checks"})
DIR_CHECK_FIELDS = frozenset(
    {"file", "min_bytes", "max_bytes", "offset", "equals", "contains", "head_bytes", "zip_entries", "head_sha256"}
)
FILE_CHECK_FIELDS = frozenset(
    {"min_bytes", "max_bytes", "offset", "equals", "contains", "head_bytes", "zip_entries", "head_sha256"}
)

SKIP_DIR_NAMES = frozenset({
    ".git",
    "node_modules",
    ".ssh",
    ".gnupg",
    ".aws",
    ".kube",
    "$recycle.bin",
    "system volume information",
    ".trashes",
    ".spotlight-v100",
    ".fseventsd",
})


def _is_safe_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and -MAX_SAFE_INT <= value <= MAX_SAFE_INT


def _has_ctrl(value: str) -> bool:
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in value)


def is_package_path(path) -> bool:
    return (
        isinstance(path, str)
        and 0 < len(path) <= 200
        and not path.startswith("/")
        and "\\" not in path
        and ":" not in path
        and "\0" not in path
        and all(part not in ("", ".", "..") for part in path.split("/"))
    )


def is_asset_mount(value) -> bool:
    if not isinstance(value, str):
        return False
    if value == "":
        return True
    if not is_package_path(value) or _has_ctrl(value):
        return False
    first = unicodedata.normalize("NFC", value.split("/", 1)[0]).lower()
    return first != ".gizlet"


def is_detect_path(value) -> bool:
    return isinstance(value, str) and is_package_path(value) and not _has_ctrl(value)


def is_detect_dir_name(value) -> bool:
    return (
        isinstance(value, str)
        and 0 < len(value) <= 200
        and bool(value.strip())
        and "/" not in value
        and "\\" not in value
        and ":" not in value
        and not _has_ctrl(value)
        and value not in (".", "..")
    )


def is_detect_extension(value) -> bool:
    return isinstance(value, str) and bool(DETECT_EXT.fullmatch(value)) and ".." not in value and not value.endswith(".")


def _valid_literal(value) -> bool:
    return isinstance(value, str) and len(value) > 0 and len(value.encode("utf-8")) <= MAX_DETECT_LITERAL_BYTES


def asset_uses_schema5(asset: dict) -> bool:
    """Whether an `[[assets]]` slot uses any Schema 5 feature beyond Schema 4 defaults."""
    return (
        (asset.get("kind") or "dir") != "dir"
        or asset.get("download", True) is False
        or asset.get("required", True) is False
        or bool(asset.get("title"))
        or bool(asset.get("titles"))
        or bool(asset.get("detect"))
    )


def is_local_mountable_asset(asset: dict) -> bool:
    """Whether a slot can be locally mounted (`download = false` or declares `[[assets.detect]]`)."""
    return asset.get("download", True) is False or bool(asset.get("detect"))


def mounts_overlap(a: str, b: str) -> bool:
    """Whether two normalized mount paths are identical or ancestor/descendant (NFC + case-folded)."""
    la = unicodedata.normalize("NFC", a).lower()
    lb = unicodedata.normalize("NFC", b).lower()
    if la == lb or la == "" or lb == "":
        return True
    return la.startswith(f"{lb}/") or lb.startswith(f"{la}/")


def entry_in_local_asset(entry: str, assets: list[dict]) -> bool:
    """Whether a runner package's `entry` targets a `download = false` local slot's `mount`."""
    for asset in assets:
        if asset.get("download", True) is not False:
            continue
        kind = asset.get("kind") or "dir"
        mount = asset.get("mount", "")
        if kind == "file":
            if mount != "" and entry == mount:
                return True
        else:
            if mount == "" or entry.startswith(f"{mount}/"):
                return True
    return False


def normalize_detect_rules(raw) -> object:
    """Canonical normalization of `detect` rules matching `gizlet/src/check.ts`."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        return raw
    out = []
    for rule in raw:
        if not isinstance(rule, dict):
            out.append(rule)
            continue
        r_out = {}
        for k, v in rule.items():
            if v is None:
                continue
            if k == "root" and v == "":
                continue
            if k in ("dirs", "exclude", "sha256", "checks") and isinstance(v, list) and len(v) == 0:
                continue
            if k == "checks" and isinstance(v, list):
                norm_checks = []
                for chk in v:
                    if not isinstance(chk, dict):
                        norm_checks.append(chk)
                        continue
                    c_out = {}
                    for ck, cv in chk.items():
                        if cv is None:
                            continue
                        if ck == "head_bytes" and not isinstance(cv, bool) and cv == DEFAULT_DETECT_HEAD_BYTES and "contains" in chk:
                            continue
                        c_out[ck] = cv
                    norm_checks.append(c_out)
                r_out[k] = norm_checks
                continue
            r_out[k] = v
        out.append(r_out)
    return out


def canonical_json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _validate_detect_check(raw, field: str, kind: str, rule_files: list[str], errors: list[str]) -> dict | None:
    if not isinstance(raw, dict):
        errors.append(f"{field} must be a table.")
        return None
    if kind == "file" and "file" in raw:
        errors.append(f'{field}.file is only allowed when kind = "dir".')
    allowed = DIR_CHECK_FIELDS if kind == "dir" else FILE_CHECK_FIELDS
    unknown = sorted(set(raw.keys()) - allowed - ({"file"} if kind == "file" else set()))
    if unknown:
        errors.append(f"{field} has unknown field(s): {', '.join(unknown)}.")

    out: dict = {}
    if kind == "dir":
        fval = raw.get("file")
        if not is_detect_path(fval):
            errors.append(f"{field}.file must be a canonical relative path listed in files.")
        elif fval not in rule_files:
            errors.append(f"{field}.file {json.dumps(fval)} must appear in the rule's files list.")
        else:
            out["file"] = fval

    has_condition = False
    if "min_bytes" in raw:
        mb = raw["min_bytes"]
        if not _is_safe_int(mb) or mb < 0:
            errors.append(f"{field}.min_bytes must be a non-negative integer.")
        else:
            out["min_bytes"] = mb
            has_condition = True
    if "max_bytes" in raw:
        xb = raw["max_bytes"]
        if not _is_safe_int(xb) or xb < 0:
            errors.append(f"{field}.max_bytes must be a non-negative integer.")
        else:
            out["max_bytes"] = xb
            has_condition = True
    if "min_bytes" in out and "max_bytes" in out and out["min_bytes"] > out["max_bytes"]:
        errors.append(f"{field}.min_bytes ({out['min_bytes']}) must not exceed max_bytes ({out['max_bytes']}).")

    if "offset" in raw or "equals" in raw:
        if "offset" not in raw or "equals" not in raw:
            errors.append(f"{field}: offset and equals must be specified together.")
        else:
            off = raw["offset"]
            if not _is_safe_int(off) or off < 0 or off > MAX_DETECT_OFFSET:
                errors.append(f"{field}.offset must be an integer between 0 and {MAX_DETECT_OFFSET}.")
            else:
                out["offset"] = off
            eq = raw["equals"]
            if isinstance(eq, str):
                if not _valid_literal(eq):
                    errors.append(f"{field}.equals must be a non-empty string of at most {MAX_DETECT_LITERAL_BYTES} UTF-8 bytes.")
                else:
                    out["equals"] = eq
            elif isinstance(eq, list) and 1 <= len(eq) <= MAX_DETECT_EQUALS_ITEMS:
                seen_eq: set[str] = set()
                items: list[str] = []
                for j, item in enumerate(eq):
                    if not _valid_literal(item):
                        errors.append(f"{field}.equals[{j}] must be a non-empty string of at most {MAX_DETECT_LITERAL_BYTES} UTF-8 bytes.")
                    elif item in seen_eq:
                        errors.append(f"{field}.equals lists {json.dumps(item)} twice.")
                    else:
                        seen_eq.add(item)
                        items.append(item)
                if items:
                    out["equals"] = items
            else:
                errors.append(f"{field}.equals must be a non-empty string or a list of 1 to {MAX_DETECT_EQUALS_ITEMS} strings.")
            has_condition = True

    if "head_bytes" in raw and "contains" not in raw:
        errors.append(f"{field}.head_bytes requires contains.")
    if "contains" in raw:
        cval = raw["contains"]
        if not _valid_literal(cval):
            errors.append(f"{field}.contains must be a non-empty string of at most {MAX_DETECT_LITERAL_BYTES} UTF-8 bytes.")
        else:
            out["contains"] = cval
        if "head_bytes" in raw:
            hb = raw["head_bytes"]
            if not _is_safe_int(hb) or hb < 1 or hb > MAX_DETECT_HEAD_BYTES:
                errors.append(f"{field}.head_bytes must be an integer between 1 and {MAX_DETECT_HEAD_BYTES}.")
            else:
                out["head_bytes"] = hb
        has_condition = True

    if "zip_entries" in raw:
        ze = raw["zip_entries"]
        if not isinstance(ze, list) or not (1 <= len(ze) <= MAX_DETECT_ZIP_ENTRIES):
            errors.append(f"{field}.zip_entries must be a list of 1 to {MAX_DETECT_ZIP_ENTRIES} canonical relative paths.")
        else:
            seen_z: set[str] = set()
            z_items: list[str] = []
            for j, item in enumerate(ze):
                if not is_detect_path(item):
                    errors.append(f"{field}.zip_entries[{j}] {json.dumps(item)} is not a canonical relative path.")
                elif item in seen_z:
                    errors.append(f"{field}.zip_entries lists {json.dumps(item)} twice.")
                else:
                    seen_z.add(item)
                    z_items.append(item)
            if z_items:
                out["zip_entries"] = z_items
        has_condition = True

    if "head_sha256" in raw:
        hs = raw["head_sha256"]
        if not isinstance(hs, list) or not (1 <= len(hs) <= MAX_DETECT_SHA256):
            errors.append(f"{field}.head_sha256 must be a list of 1 to {MAX_DETECT_SHA256} lowercase SHA-256 hex digests.")
        else:
            seen_h: set[str] = set()
            h_items: list[str] = []
            for j, item in enumerate(hs):
                if not (isinstance(item, str) and SHA256_LOWER.fullmatch(item)):
                    errors.append(f"{field}.head_sha256[{j}] must be 64 lowercase hex characters.")
                elif item in seen_h:
                    errors.append(f"{field}.head_sha256 lists {item} twice.")
                else:
                    seen_h.add(item)
                    h_items.append(item)
            if h_items:
                out["head_sha256"] = h_items
        has_condition = True

    if not has_condition:
        errors.append(
            f"{field} must specify at least one condition (min_bytes/max_bytes, offset+equals, contains, zip_entries, or head_sha256)."
        )
    return out


def validate_detect_rules(raw, field: str, kind: str, errors: list[str]) -> list[dict]:
    if not isinstance(raw, list) or len(raw) > MAX_DETECT_RULES:
        errors.append(f"{field} must be a list of at most {MAX_DETECT_RULES} rules.")
        return []
    out: list[dict] = []
    for i, entry in enumerate(raw):
        rf = f"{field}[{i}]"
        if not isinstance(entry, dict):
            errors.append(f"{rf} must be a table.")
            continue
        if kind == "dir":
            for bad in ("extensions", "sha256"):
                if bad in entry:
                    errors.append(f'{rf}.{bad} is only allowed when kind = "file".')
            unknown = sorted(set(entry.keys()) - DIR_RULE_FIELDS - {"extensions", "sha256"})
            if unknown:
                errors.append(f"{rf} has unknown field(s): {', '.join(unknown)}.")
            raw_files = entry.get("files")
            files: list[str] = []
            if not isinstance(raw_files, list) or not (1 <= len(raw_files) <= MAX_DETECT_FILES):
                errors.append(f"{rf}.files must be a list of 1 to {MAX_DETECT_FILES} canonical relative paths.")
            else:
                seen_f: set[str] = set()
                for j, item in enumerate(raw_files):
                    if not is_detect_path(item):
                        errors.append(f"{rf}.files[{j}] {json.dumps(item)} is not a canonical relative path.")
                    elif item in seen_f:
                        errors.append(f"{rf}.files lists {json.dumps(item)} twice.")
                    else:
                        seen_f.add(item)
                        files.append(item)
            rule: dict = {"files": files}
            if "steam_app_id" in entry:
                sid = entry["steam_app_id"]
                if not _is_safe_int(sid) or sid < 1:
                    errors.append(f"{rf}.steam_app_id must be a positive integer.")
                else:
                    rule["steam_app_id"] = sid
            if "dirs" in entry:
                raw_dirs = entry["dirs"]
                if not isinstance(raw_dirs, list) or len(raw_dirs) > MAX_DETECT_DIRS:
                    errors.append(f"{rf}.dirs must be a list of at most {MAX_DETECT_DIRS} directory names.")
                else:
                    seen_d: set[str] = set()
                    dirs: list[str] = []
                    for j, item in enumerate(raw_dirs):
                        if not is_detect_dir_name(item):
                            errors.append(f"{rf}.dirs[{j}] {json.dumps(item)} must be a single-segment directory name.")
                        elif item in seen_d:
                            errors.append(f"{rf}.dirs lists {json.dumps(item)} twice.")
                        else:
                            seen_d.add(item)
                            dirs.append(item)
                    if dirs:
                        rule["dirs"] = dirs
            if "exclude" in entry:
                raw_ex = entry["exclude"]
                if not isinstance(raw_ex, list) or len(raw_ex) > MAX_DETECT_EXCLUDE:
                    errors.append(f"{rf}.exclude must be a list of at most {MAX_DETECT_EXCLUDE} canonical relative paths.")
                else:
                    seen_ex: set[str] = set()
                    excl: list[str] = []
                    for j, item in enumerate(raw_ex):
                        if not is_detect_path(item):
                            errors.append(f"{rf}.exclude[{j}] {json.dumps(item)} is not a canonical relative path.")
                        elif item in seen_ex:
                            errors.append(f"{rf}.exclude lists {json.dumps(item)} twice.")
                        else:
                            seen_ex.add(item)
                            excl.append(item)
                    if excl:
                        rule["exclude"] = excl
            if "root" in entry:
                rval = entry["root"]
                if not isinstance(rval, str) or (rval != "" and not is_detect_path(rval)):
                    errors.append(f"{rf}.root {json.dumps(rval)} must be empty or a canonical relative path.")
                elif rval != "":
                    rule["root"] = rval
            if "checks" in entry:
                raw_chk = entry["checks"]
                if not isinstance(raw_chk, list) or len(raw_chk) > MAX_DETECT_CHECKS:
                    errors.append(f"{rf}.checks must be a list of at most {MAX_DETECT_CHECKS} checks.")
                else:
                    chks = []
                    for j, c in enumerate(raw_chk):
                        parsed_c = _validate_detect_check(c, f"{rf}.checks[{j}]", "dir", files, errors)
                        if parsed_c is not None:
                            chks.append(parsed_c)
                    if chks:
                        rule["checks"] = chks
            out.append(rule)
        else:
            for bad in ("steam_app_id", "dirs", "files", "exclude", "root"):
                if bad in entry:
                    errors.append(f'{rf}.{bad} is only allowed when kind = "dir".')
            unknown = sorted(set(entry.keys()) - FILE_RULE_FIELDS - {"steam_app_id", "dirs", "files", "exclude", "root"})
            if unknown:
                errors.append(f"{rf} has unknown field(s): {', '.join(unknown)}.")
            raw_ext = entry.get("extensions")
            exts: list[str] = []
            if not isinstance(raw_ext, list) or not (1 <= len(raw_ext) <= MAX_DETECT_EXTENSIONS):
                errors.append(f"{rf}.extensions must be a list of 1 to {MAX_DETECT_EXTENSIONS} lowercase dot-prefixed extensions.")
            else:
                seen_e: set[str] = set()
                for j, item in enumerate(raw_ext):
                    if not is_detect_extension(item):
                        errors.append(f'{rf}.extensions[{j}] {json.dumps(item)} must be a lowercase dot-prefixed extension such as ".gba".')
                    elif item in seen_e:
                        errors.append(f"{rf}.extensions lists {json.dumps(item)} twice.")
                    else:
                        seen_e.add(item)
                        exts.append(item)
            rule = {"extensions": exts}
            if "sha256" in entry:
                raw_sha = entry["sha256"]
                if not isinstance(raw_sha, list) or len(raw_sha) > MAX_DETECT_SHA256:
                    errors.append(f"{rf}.sha256 must be a list of at most {MAX_DETECT_SHA256} lowercase SHA-256 hex digests.")
                else:
                    seen_s: set[str] = set()
                    shas: list[str] = []
                    for j, item in enumerate(raw_sha):
                        if not (isinstance(item, str) and SHA256_LOWER.fullmatch(item)):
                            errors.append(f"{rf}.sha256[{j}] must be 64 lowercase hex characters.")
                        elif item in seen_s:
                            errors.append(f"{rf}.sha256 lists {item} twice.")
                        else:
                            seen_s.add(item)
                            shas.append(item)
                    if shas:
                        rule["sha256"] = shas
            if "checks" in entry:
                raw_chk = entry["checks"]
                if not isinstance(raw_chk, list) or len(raw_chk) > MAX_DETECT_CHECKS:
                    errors.append(f"{rf}.checks must be a list of at most {MAX_DETECT_CHECKS} checks.")
                else:
                    chks = []
                    for j, c in enumerate(raw_chk):
                        parsed_c = _validate_detect_check(c, f"{rf}.checks[{j}]", "file", [], errors)
                        if parsed_c is not None:
                            chks.append(parsed_c)
                    if chks:
                        rule["checks"] = chks
            out.append(rule)
    return out


def validate_declared_assets(spec: dict, kind: str) -> tuple[dict[str, dict], list[str]]:
    """Validate top-level `[[assets]]` in `gizlet.toml` (Schema 4 & Schema 5).

    Returns `(declared_by_name, errors)` preserving declaration order in `declared_by_name`.
    """
    declared: dict[str, dict] = {}
    errors: list[str] = []
    if "assets" not in spec:
        return declared, errors
    if kind == "runtime":
        errors.append("assets are only for apps and services; a runtime cannot declare [[assets]].")
        return declared, errors
    raw_assets = spec["assets"]
    if not isinstance(raw_assets, list) or len(raw_assets) > MAX_ASSETS:
        errors.append(f"[[assets]] must be a list of at most {MAX_ASSETS} asset packs.")
        return declared, errors

    app_id = spec.get("id")
    for index, entry in enumerate(raw_assets):
        where = f"assets[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{where} must be a table.")
            continue
        unknown = sorted(set(entry.keys()) - ASSET_FIELDS)
        if unknown:
            errors.append(f"{where} has unknown field(s): {', '.join(unknown)}.")

        name = entry.get("name")
        if not (isinstance(name, str) and ASSET_PACK_NAME.fullmatch(name)):
            errors.append(f"{where}.name must match ^[a-z0-9][a-z0-9._-]{{0,31}}$.")
            continue
        if name in declared:
            errors.append(f'{where}.name "{name}" is listed twice.')
            continue

        asset_kind = "dir"
        if "kind" in entry:
            kval = entry["kind"]
            if not isinstance(kval, str) or kval not in ASSET_KINDS:
                errors.append(f"{where}.kind must be {' or '.join(ASSET_KINDS)}.")
            else:
                asset_kind = kval

        download = True
        download_valid = True
        if "download" in entry:
            dval = entry["download"]
            if not isinstance(dval, bool):
                errors.append(f"{where}.download must be true or false.")
                download_valid = False
            else:
                download = dval

        required = True
        if "required" in entry:
            rval = entry["required"]
            if not isinstance(rval, bool):
                errors.append(f"{where}.required must be true or false.")
            else:
                required = rval

        mount = ""
        mount_valid = True
        if "mount" in entry:
            mval = entry["mount"]
            if not is_asset_mount(mval):
                errors.append(f"{where}.mount {json.dumps(mval)} must be empty or a canonical relative POSIX path outside .gizlet/.")
                mount_valid = False
            else:
                mount = mval
        if mount_valid and asset_kind == "file" and mount == "":
            errors.append(f'{where}.mount must be a non-empty relative path when kind = "file".')
        if download_valid and asset_kind == "file" and download:
            errors.append(
                f'{where}: kind = "file" requires download = false (hosted .gzla packs are directory archives; use kind = "dir" for hosted files).'
            )

        title = None
        if "title" in entry:
            tval = entry["title"]
            if not (isinstance(tval, str) and bool(tval.strip()) and len(tval) <= 80):
                errors.append(f"{where}.title must be a non-empty string of at most 80 characters.")
            else:
                title = tval.strip()

        titles: dict[str, str] = {}
        if "titles" in entry:
            ts = entry["titles"]
            if not isinstance(ts, dict):
                errors.append(f"{where}.titles must be a table of language tags.")
            else:
                for lang, val in ts.items():
                    if not (isinstance(lang, str) and LANG_TAG.fullmatch(lang)):
                        errors.append(f"{where}.titles.{lang} is not a language tag.")
                    elif not (isinstance(val, str) and bool(val.strip()) and len(val) <= 80):
                        errors.append(f"{where}.titles.{lang} must be a non-empty string of at most 80 characters.")
                    else:
                        titles[lang] = val.strip()

        detect: list[dict] = []
        if "detect" in entry:
            detect = validate_detect_rules(entry["detect"], f"{where}.detect", asset_kind, errors)

        file_name = ""
        if download and isinstance(app_id, str):
            file_name = f"{app_id}-assets-{name}.gzla"
            if not ASSET_FILE_NAME.fullmatch(file_name) or ".." in file_name:
                errors.append(f"{where}: asset pack filename {file_name} is invalid or too long.")

        slot: dict = {
            "name": name,
            "mount": mount,
            "kind": asset_kind,
            "download": download,
            "required": required,
            "file": file_name,
        }
        if title is not None:
            slot["title"] = title
        if titles:
            slot["titles"] = titles
        if detect:
            slot["detect"] = detect
        declared[name] = slot

    return declared, errors


# ---------------------------------------------------------------------------
# Pure-Python O(1) ZIP central-directory & streaming single-ROM inspector
# ---------------------------------------------------------------------------


class ZipEntryInfo:
    __slots__ = (
        "raw_name",
        "display_name",
        "method",
        "compressed",
        "uncompressed",
        "local_offset",
        "is_dir",
        "is_symlink",
        "encrypted",
    )

    def __init__(
        self,
        raw_name: bytes,
        display_name: str,
        method: int,
        compressed: int,
        uncompressed: int,
        local_offset: int,
        is_dir: bool,
        is_symlink: bool,
        encrypted: bool,
    ):
        self.raw_name = raw_name
        self.display_name = display_name
        self.method = method
        self.compressed = compressed
        self.uncompressed = uncompressed
        self.local_offset = local_offset
        self.is_dir = is_dir
        self.is_symlink = is_symlink
        self.encrypted = encrypted

    def ext_lower(self) -> str | None:
        if self.is_dir:
            return None
        last_sep = max(self.raw_name.rfind(b"/"), self.raw_name.rfind(b"\\"))
        base = self.raw_name[last_sep + 1 :]
        dot = base.rfind(b".")
        if dot <= 0:
            return None
        ext = base[dot:]
        if len(ext) < 2 or len(ext) > 16:
            return None
        if not all((48 <= b <= 57) or (65 <= b <= 90) or (97 <= b <= 122) or b in (45, 95, 43) for b in ext[1:]):
            return None
        return ext.decode("ascii").lower()

    def normalized_lower(self) -> str:
        s = self.display_name.replace("\\", "/")
        while s.startswith("./"):
            s = s[2:]
        return s.rstrip("/").lower()


def _decode_zip_name(raw: bytes, flags: int) -> str:
    if flags & 0x800:
        return raw.decode("utf-8", "replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    try:
        return raw.decode("gb18030")
    except UnicodeDecodeError:
        return raw.decode("cp437", "replace")


def read_zip_central_directory(f) -> list[ZipEntryInfo] | None:
    """Read a ZIP's central directory (supports SFX stubs like Balatro.exe; zero decompression)."""
    f.seek(0, os.SEEK_END)
    size = f.tell()
    if size < 22:
        return None
    tail_len = min(size, 22 + 0xFFFF)
    f.seek(size - tail_len)
    tail = f.read(tail_len)
    eocd_pos = -1
    for i in range(len(tail) - 22, -1, -1):
        if (
            struct.unpack_from("<I", tail, i)[0] == EOCD_SIG
            and i + 22 + struct.unpack_from("<H", tail, i + 20)[0] == len(tail)
        ):
            eocd_pos = i
            break
    if eocd_pos < 0:
        return None
    disk, cd_disk, count_here, count, cd_size, cd_offset = struct.unpack_from("<HHHHII", tail, eocd_pos + 4)
    if disk != 0 or cd_disk != 0 or count_here != count:
        return None
    if count == 0xFFFF or cd_size == 0xFFFFFFFF or cd_offset == 0xFFFFFFFF:
        return None
    if cd_size > MAX_CD_BYTES:
        return None
    eocd_abs = size - tail_len + eocd_pos
    stub_delta = eocd_abs - cd_size - cd_offset
    if stub_delta < 0:
        return None
    real_cd_offset = cd_offset + stub_delta
    if real_cd_offset + cd_size > size:
        return None

    f.seek(real_cd_offset)
    cd = f.read(cd_size)
    if len(cd) != cd_size:
        return None

    entries: list[ZipEntryInfo] = []
    p = 0
    for _ in range(count):
        if p + 46 > len(cd) or struct.unpack_from("<I", cd, p)[0] != CENTRAL_SIG:
            return None
        made_by = struct.unpack_from("<H", cd, p + 4)[0]
        flags = struct.unpack_from("<H", cd, p + 8)[0]
        method = struct.unpack_from("<H", cd, p + 10)[0]
        compressed = struct.unpack_from("<I", cd, p + 20)[0]
        uncompressed = struct.unpack_from("<I", cd, p + 24)[0]
        name_len, extra_len, comment_len = struct.unpack_from("<HHH", cd, p + 28)
        external = struct.unpack_from("<I", cd, p + 38)[0]
        local_offset = struct.unpack_from("<I", cd, p + 42)[0]
        end = p + 46 + name_len + extra_len + comment_len
        if end > len(cd):
            return None
        if compressed == 0xFFFFFFFF or uncompressed == 0xFFFFFFFF or local_offset == 0xFFFFFFFF:
            return None
        raw_name = cd[p + 46 : p + 46 + name_len]
        p = end
        mode = (external >> 16) if (made_by >> 8) == 3 else 0
        ftype = mode & 0o170000
        is_symlink = ftype == 0o120000
        is_dir = raw_name.endswith(b"/") or raw_name.endswith(b"\\") or ftype == 0o040000
        encrypted = bool(flags & 0x41)
        entries.append(
            ZipEntryInfo(
                raw_name=raw_name,
                display_name=_decode_zip_name(raw_name, flags),
                method=method,
                compressed=compressed,
                uncompressed=uncompressed,
                local_offset=local_offset + stub_delta,
                is_dir=is_dir,
                is_symlink=is_symlink,
                encrypted=encrypted,
            )
        )
    return entries


def _seek_zip_entry_data(f, entry: ZipEntryInfo) -> bool:
    f.seek(entry.local_offset)
    hdr = f.read(30)
    if len(hdr) < 30 or struct.unpack_from("<I", hdr, 0)[0] != LOCAL_SIG:
        return False
    name_len, extra_len = struct.unpack_from("<HH", hdr, 26)
    local_name = f.read(name_len)
    if local_name != entry.raw_name:
        return False
    if extra_len:
        f.seek(extra_len, os.SEEK_CUR)
    return True


def _read_zip_entry_prefix(f, entry: ZipEntryInfo, max_bytes: int) -> bytes | None:
    if entry.encrypted or entry.is_symlink or entry.is_dir:
        return None
    if entry.uncompressed > MAX_ZIP_ROM_BYTES:
        return None
    if not _seek_zip_entry_data(f, entry):
        return None
    want = min(max_bytes, entry.uncompressed, MAX_ZIP_ROM_BYTES)
    if entry.method == 0:
        return f.read(min(want, entry.compressed))
    if entry.method != 8:
        return None
    dec = zlib.decompressobj(-zlib.MAX_WBITS)
    out = bytearray()
    rem_comp = entry.compressed
    while len(out) < want and rem_comp > 0:
        chunk = f.read(min(65536, rem_comp))
        if not chunk:
            break
        rem_comp -= len(chunk)
        try:
            piece = dec.decompress(chunk, want - len(out))
        except zlib.error:
            return None
        out.extend(piece)
        if dec.eof:
            break
    if len(out) < want:
        try:
            tail = dec.flush(want - len(out))
            out.extend(tail)
        except zlib.error:
            return None
    return bytes(out[:want])


def _sha256_zip_entry(f, entry: ZipEntryInfo) -> str | None:
    if entry.encrypted or entry.is_symlink or entry.is_dir:
        return None
    if entry.uncompressed > MAX_ZIP_ROM_BYTES:
        return None
    if not _seek_zip_entry_data(f, entry):
        return None
    cap = min(entry.uncompressed, MAX_ZIP_ROM_BYTES)
    h = hashlib.sha256()
    total = 0
    if entry.method == 0:
        rem = entry.compressed
        while rem > 0:
            chunk = f.read(min(65536, rem))
            if not chunk:
                break
            rem -= len(chunk)
            total += len(chunk)
            if total > cap:
                return None
            h.update(chunk)
    elif entry.method == 8:
        dec = zlib.decompressobj(-zlib.MAX_WBITS)
        rem_comp = entry.compressed
        while rem_comp > 0:
            chunk = f.read(min(65536, rem_comp))
            if not chunk:
                break
            rem_comp -= len(chunk)
            try:
                piece = dec.decompress(chunk, (cap - total) + 1)
            except zlib.error:
                return None
            total += len(piece)
            if total > cap or dec.unconsumed_tail:
                return None
            h.update(piece)
            if dec.eof:
                break
        try:
            tail = dec.flush()
        except zlib.error:
            return None
        total += len(tail)
        if total > cap:
            return None
        h.update(tail)
    else:
        return None
    if total != entry.uncompressed:
        return None
    return h.hexdigest()


def find_single_rom_in_zip(f, extensions: set[str]) -> tuple[ZipEntryInfo, str] | None:
    """Inspect a `.zip` central directory for exactly 1 regular non-encrypted ROM matching `extensions`."""
    entries = read_zip_central_directory(f)
    if entries is None:
        return None
    matched: tuple[ZipEntryInfo, str] | None = None
    for entry in entries:
        if entry.encrypted or entry.is_symlink:
            return None
        if entry.is_dir:
            continue
        ext = entry.ext_lower()
        if ext is None:
            continue
        if ext == ".zip":
            # Reject nested .zip archives.
            return None
        if ext in extensions:
            if matched is not None:
                # Multi-ROM archive: not a single-ROM zip.
                return None
            if entry.method not in (0, 8):
                return None
            if entry.uncompressed == 0 or entry.uncompressed > MAX_ZIP_ROM_BYTES:
                return None
            matched = (entry, ext)
    return matched


def has_zip_entries(path: Path, required_entries: list[str]) -> bool:
    try:
        st = os.lstat(path)
        if not stat.S_ISREG(st.st_mode):
            return False
        with path.open("rb") as f:
            entries = read_zip_central_directory(f)
    except OSError:
        return False
    if entries is None:
        return False
    names = {e.normalized_lower() for e in entries if not e.is_dir and not e.is_symlink and not e.encrypted}
    for want in required_entries:
        norm = want.replace("\\", "/")
        while norm.startswith("./"):
            norm = norm[2:]
        if norm.rstrip("/").lower() not in names:
            return False
    return True


# ---------------------------------------------------------------------------
# Lazy byte readers & O(1) check evaluator
# ---------------------------------------------------------------------------


class _LazyFileSource:
    def __init__(self, path: Path, size: int):
        self.path = path
        self.size = size
        self._head: bytes | None = None
        self._sha256_loaded = False
        self._sha256: str | None = None

    def head(self, want: int) -> bytes | None:
        capped = min(want, MAX_DETECT_HEAD_BYTES, self.size)
        if self._head is None or len(self._head) < capped:
            try:
                with self.path.open("rb") as f:
                    self._head = f.read(capped)
            except OSError:
                return None
        if len(self._head) < capped:
            return None
        return self._head[:capped]

    def read_at(self, offset: int, length: int) -> bytes | None:
        end = offset + length
        if end > self.size:
            return None
        if end <= MAX_DETECT_HEAD_BYTES:
            h = self.head(end)
            return h[offset:end] if h is not None else None
        try:
            with self.path.open("rb") as f:
                f.seek(offset)
                data = f.read(length)
        except OSError:
            return None
        return data if len(data) == length else None

    def full_sha256(self) -> str | None:
        if not self._sha256_loaded:
            self._sha256_loaded = True
            if self.size > MAX_SHA256_BYTES:
                self._sha256 = None
            else:
                try:
                    h = hashlib.sha256()
                    total = 0
                    with self.path.open("rb") as f:
                        while chunk := f.read(65536):
                            total += len(chunk)
                            if total > MAX_SHA256_BYTES:
                                return None
                            h.update(chunk)
                    self._sha256 = h.hexdigest()
                except OSError:
                    self._sha256 = None
        return self._sha256

    def has_zip_entries(self, required: list[str]) -> bool:
        return has_zip_entries(self.path, required)


class _LazyZipEntrySource:
    def __init__(self, f, entry: ZipEntryInfo):
        self._f = f
        self._entry = entry
        self.size = entry.uncompressed
        self._prefix: bytes | None = None
        self._sha256_loaded = False
        self._sha256: str | None = None

    def _ensure_prefix(self, want: int) -> bytes | None:
        capped = min(want, self._entry.uncompressed, MAX_ZIP_ROM_BYTES)
        if self._prefix is None or len(self._prefix) < capped:
            data = _read_zip_entry_prefix(self._f, self._entry, capped)
            if data is None or len(data) < capped:
                return None
            self._prefix = data
        return self._prefix[:capped]

    def head(self, want: int) -> bytes | None:
        return self._ensure_prefix(min(want, MAX_DETECT_HEAD_BYTES))

    def read_at(self, offset: int, length: int) -> bytes | None:
        end = offset + length
        if end > self._entry.uncompressed or end > MAX_DETECT_OFFSET + MAX_DETECT_LITERAL_BYTES:
            return None
        buf = self._ensure_prefix(end)
        return buf[offset:end] if buf is not None else None

    def full_sha256(self) -> str | None:
        if not self._sha256_loaded:
            self._sha256_loaded = True
            self._sha256 = _sha256_zip_entry(self._f, self._entry)
        return self._sha256

    def has_zip_entries(self, _required: list[str]) -> bool:
        # Nested zip archives inside a zip are forbidden by spec.
        return False


def verify_check(check: dict, source) -> bool:
    size = source.size
    if "min_bytes" in check and size < check["min_bytes"]:
        return False
    if "max_bytes" in check and size > check["max_bytes"]:
        return False
    if "offset" in check and "equals" in check:
        offset = check["offset"]
        raw_eq = check["equals"]
        targets = [s.encode("utf-8") for s in ([raw_eq] if isinstance(raw_eq, str) else raw_eq)]
        max_len = max(len(t) for t in targets)
        # Try reading up to max_len; if file is shorter than max_len, read remaining bytes for shorter targets.
        avail = min(max_len, max(0, size - offset))
        if avail == 0:
            return False
        buf = source.read_at(offset, avail)
        if buf is None:
            return False
        if not any(len(buf) >= len(t) and buf[: len(t)] == t for t in targets):
            return False
    if "contains" in check:
        needle = check["contains"].encode("utf-8")
        limit = check.get("head_bytes", DEFAULT_DETECT_HEAD_BYTES)
        head = source.head(limit)
        if head is None or needle not in head:
            return False
    if "head_sha256" in check:
        head = source.head(MAX_DETECT_HEAD_BYTES)
        if head is None:
            return False
        digest = hashlib.sha256(head).hexdigest()
        if digest not in check["head_sha256"]:
            return False
    if "zip_entries" in check:
        if not source.has_zip_entries(check["zip_entries"]):
            return False
    return True


def verify_file_rule(rule: dict, source) -> bool:
    if rule.get("sha256"):
        actual = source.full_sha256()
        if actual is None or actual not in rule["sha256"]:
            return False
    for chk in rule.get("checks") or []:
        if not verify_check(chk, source):
            return False
    return True


# ---------------------------------------------------------------------------
# Case-insensitive directory verification & scanner
# ---------------------------------------------------------------------------


def _resolve_ci_path(base_dir: Path, rel_path: str, dir_cache: dict[Path, dict[str, str]]) -> Path | None:
    """Resolve `rel_path` case-insensitively under `base_dir` without following symlinks."""
    cur = base_dir
    parts = rel_path.split("/")
    for idx, part in enumerate(parts):
        entries = dir_cache.get(cur)
        if entries is None:
            entries = {}
            try:
                with os.scandir(cur) as it:
                    for ent in it:
                        entries[unicodedata.normalize("NFC", ent.name).lower()] = ent.name
            except OSError:
                entries = {}
            dir_cache[cur] = entries
        real_name = entries.get(unicodedata.normalize("NFC", part).lower())
        if real_name is None:
            return None
        cand = cur / real_name
        try:
            st = os.lstat(cand)
        except OSError:
            return None
        if stat.S_ISLNK(st.st_mode):
            return None
        if idx < len(parts) - 1 and not stat.S_ISDIR(st.st_mode):
            return None
        cur = cand
    return cur


def verify_dir_rule(cand_dir: Path, rule: dict, dir_cache: dict[Path, dict[str, str]]) -> str | None:
    """Verify a `kind = "dir"` detect rule against `cand_dir`.

    Returns the resolved relative `root` string (possibly `""`) on match, or `None`.
    """
    resolved_files: dict[str, tuple[Path, int]] = {}
    for rel in rule.get("files") or []:
        p = _resolve_ci_path(cand_dir, rel, dir_cache)
        if p is None:
            return None
        try:
            st = os.lstat(p)
        except OSError:
            return None
        if not stat.S_ISREG(st.st_mode) or st.st_size == 0:
            return None
        resolved_files[rel] = (p, st.st_size)

    for excl in rule.get("exclude") or []:
        if _resolve_ci_path(cand_dir, excl, dir_cache) is not None:
            return None

    resolved_root = ""
    if rule.get("root"):
        rp = _resolve_ci_path(cand_dir, rule["root"], dir_cache)
        if rp is None:
            return None
        try:
            if not stat.S_ISDIR(os.lstat(rp).st_mode):
                return None
        except OSError:
            return None
        resolved_root = rp.relative_to(cand_dir).as_posix()

    sources: dict[str, _LazyFileSource] = {}
    for chk in rule.get("checks") or []:
        rel = chk["file"]
        src = sources.get(rel)
        if src is None:
            p, sz = resolved_files[rel]
            src = _LazyFileSource(p, sz)
            sources[rel] = src
        if not verify_check(chk, src):
            return None

    return resolved_root


def _file_ext_lower(name: str) -> str | None:
    dot = name.rfind(".")
    if dot <= 0:
        return None
    ext = name[dot:]
    if len(ext) < 2 or len(ext) > 16:
        return None
    return ext.lower()


def _match_file_path(
    file_path: Path,
    file_slots: list[dict],
    all_exts: set[str],
    results: dict[str, list[dict]],
    stats: dict[str, int],
) -> None:
    try:
        st = os.lstat(file_path)
    except OSError:
        return
    if not stat.S_ISREG(st.st_mode) or st.st_size == 0:
        return

    ext = _file_ext_lower(file_path.name)
    if ext is None:
        return

    # 1) Bare regular file matching any slot's declared extensions.
    if ext in all_exts:
        source = _LazyFileSource(file_path, st.st_size)
        for slot in file_slots:
            for r_idx, rule in enumerate(slot.get("detect") or []):
                if ext in (rule.get("extensions") or []) and verify_file_rule(rule, source):
                    _record_match(
                        results,
                        slot["name"],
                        {"path": str(file_path), "rule_index": r_idx},
                        stats,
                    )
                    break

    # 2) Transparent single-ROM `.zip` inspection (for slots declaring non-`.zip` extensions).
    non_zip_exts = all_exts - {".zip"}
    if ext == ".zip" and non_zip_exts:
        stats["zips_inspected"] += 1
        try:
            with file_path.open("rb") as f:
                found = find_single_rom_in_zip(f, non_zip_exts)
                if found is None:
                    return
                entry, entry_ext = found
                zsource = _LazyZipEntrySource(f, entry)
                for slot in file_slots:
                    for r_idx, rule in enumerate(slot.get("detect") or []):
                        if entry_ext in (rule.get("extensions") or []) and verify_file_rule(rule, zsource):
                            _record_match(
                                results,
                                slot["name"],
                                {
                                    "path": str(file_path),
                                    "zip_entry": entry.display_name,
                                    "rule_index": r_idx,
                                },
                                stats,
                            )
                            break
        except OSError:
            return


def _record_match(results: dict[str, list[dict]], slot_name: str, entry: dict, stats: dict[str, int]) -> None:
    bucket = results.setdefault(slot_name, [])
    key = (entry.get("path"), entry.get("root", ""), entry.get("zip_entry"))
    for existing in bucket:
        if (existing.get("path"), existing.get("root", ""), existing.get("zip_entry")) == key:
            return
    bucket.append(entry)
    stats["matches_found"] += 1


def scan_detect_rules(
    slots: list[dict],
    scan_path: Path,
    *,
    max_depth: int = MAX_SCAN_DEPTH,
) -> dict:
    """Test `[[assets.detect]]` rules from `slots` against a local directory, file, or `.zip`.

    Returns `{ "scan_path", "stats", "slots": [{ "name", "kind", "mount", "download", "required", "matches" }] }`.
    """
    resolved_target = scan_path.expanduser().resolve()
    if not resolved_target.exists():
        raise FileNotFoundError(f"Scan path does not exist: {scan_path}")

    dir_slots = [s for s in slots if (s.get("kind") or "dir") == "dir" and s.get("detect")]
    file_slots = [s for s in slots if (s.get("kind") or "dir") == "file" and s.get("detect")]

    all_exts: set[str] = set()
    for s in file_slots:
        for rule in s.get("detect") or []:
            all_exts.update(rule.get("extensions") or [])

    results: dict[str, list[dict]] = {s["name"]: [] for s in slots}
    stats = {"dirs_visited": 0, "files_visited": 0, "zips_inspected": 0, "matches_found": 0}
    dir_cache: dict[Path, dict[str, str]] = {}

    if resolved_target.is_file():
        stats["files_visited"] = 1
        if file_slots:
            _match_file_path(resolved_target, file_slots, all_exts, results, stats)
    elif resolved_target.is_dir():
        # Build anchor map (basename -> [(slot, r_idx, rel_parts_lower, parent_depth)]) & dir_name_map
        anchor_map: dict[str, list[tuple[dict, int, list[str], int]]] = {}
        dir_name_map: dict[str, list[tuple[dict, int]]] = {}
        for slot in dir_slots:
            for r_idx, rule in enumerate(slot.get("detect") or []):
                for dname in rule.get("dirs") or []:
                    dir_name_map.setdefault(unicodedata.normalize("NFC", dname).lower(), []).append((slot, r_idx))
                files = rule.get("files") or []
                if files:
                    # Pick the shallowest file (ties broken by longest basename) so nested subdirs still trigger within max_depth.
                    anchor_rel = min(files, key=lambda r: (r.count("/"), -len(r.rsplit("/", 1)[-1]), r))
                    parts = [unicodedata.normalize("NFC", p).lower() for p in anchor_rel.split("/")]
                    anchor_map.setdefault(parts[-1], []).append((slot, r_idx, parts, len(parts) - 1))

        # Track candidate directories per (cand_dir, slot_name)
        dir_candidates: set[tuple[Path, str, int]] = set()
        # Always test scan_path itself as a direct candidate for every dir rule.
        for slot in dir_slots:
            for r_idx in range(len(slot.get("detect") or [])):
                dir_candidates.add((resolved_target, slot["name"], r_idx))

        # Priority probes under scan_root and common top-level folders (ports/, games/, roms/) for `dirs`.
        if dir_name_map:
            probe_parents = [resolved_target]
            for common in ("ports", "games", "roms"):
                p = _resolve_ci_path(resolved_target, common, dir_cache)
                if p is not None and p.is_dir():
                    probe_parents.append(p)
            for parent in probe_parents:
                try:
                    with os.scandir(parent) as it:
                        for ent in it:
                            if ent.is_symlink() or not ent.is_dir(follow_symlinks=False):
                                continue
                            low = unicodedata.normalize("NFC", ent.name).lower()
                            for slot, r_idx in dir_name_map.get(low, ()):
                                dir_candidates.add((Path(ent.path), slot["name"], r_idx))
                except OSError:
                    pass

        # Single-pass stack traversal up to max_depth (without following symlinks).
        stack: list[tuple[Path, int]] = [(resolved_target, 0)]
        while stack:
            cur_dir, depth = stack.pop()
            stats["dirs_visited"] += 1
            if depth > 0:
                low_dir = unicodedata.normalize("NFC", cur_dir.name).lower()
                for slot, r_idx in dir_name_map.get(low_dir, ()):
                    dir_candidates.add((cur_dir, slot["name"], r_idx))
            if depth >= max_depth:
                continue
            try:
                it = os.scandir(cur_dir)
            except OSError:
                continue
            with it:
                entries = sorted(it, key=lambda e: e.name)
            for ent in entries:
                try:
                    if ent.is_symlink():
                        continue
                    is_d = ent.is_dir(follow_symlinks=False)
                    is_f = ent.is_file(follow_symlinks=False)
                except OSError:
                    continue
                epath = Path(ent.path)
                low = unicodedata.normalize("NFC", ent.name).lower()
                if is_d:
                    if low in SKIP_DIR_NAMES:
                        continue
                    stack.append((epath, depth + 1))
                elif is_f:
                    stats["files_visited"] += 1
                    if low in anchor_map:
                        try:
                            rel_parts = [unicodedata.normalize("NFC", p).lower() for p in epath.relative_to(resolved_target).parts]
                        except ValueError:
                            rel_parts = []
                        for slot, r_idx, parts, parent_depth in anchor_map[low]:
                            need = len(parts)
                            if len(rel_parts) >= need and rel_parts[-need:] == parts:
                                cand = epath.parent
                                for _ in range(parent_depth):
                                    cand = cand.parent
                                dir_candidates.add((cand, slot["name"], r_idx))
                    if file_slots:
                        _match_file_path(epath, file_slots, all_exts, results, stats)

        # Verify deduplicated directory candidates in deterministic order.
        slot_by_name = {s["name"]: s for s in dir_slots}
        matched_dir_slot: set[tuple[Path, str]] = set()
        for cand_dir, slot_name, r_idx in sorted(dir_candidates, key=lambda x: (str(x[0]), x[1], x[2])):
            if (cand_dir, slot_name) in matched_dir_slot:
                continue
            slot = slot_by_name[slot_name]
            rule = (slot.get("detect") or [])[r_idx]
            resolved_root = verify_dir_rule(cand_dir, rule, dir_cache)
            if resolved_root is not None:
                matched_dir_slot.add((cand_dir, slot_name))
                match_obj: dict = {"path": str(cand_dir), "rule_index": r_idx}
                if resolved_root:
                    match_obj["root"] = resolved_root
                _record_match(results, slot_name, match_obj, stats)
    else:
        raise ValueError(f"Scan path is neither a regular file nor a directory: {scan_path}")

    slot_reports = []
    for slot in slots:
        slot_reports.append({
            "name": slot["name"],
            "kind": slot.get("kind") or "dir",
            "mount": slot.get("mount", ""),
            "download": slot.get("download", True),
            "required": slot.get("required", True),
            "rules": len(slot.get("detect") or []),
            "matches": results.get(slot["name"], []),
        })

    return {
        "scan_path": str(resolved_target),
        "stats": stats,
        "slots": slot_reports,
    }


def format_detect_report(report: dict) -> str:
    """Format a `scan_detect_rules` result for human-readable terminal output."""
    lines = [f"Scan target: {report['scan_path']}"]
    st = report["stats"]
    lines.append(
        f"Visited {st['dirs_visited']} dir(s), {st['files_visited']} file(s), "
        f"inspected {st['zips_inspected']} zip(s); found {st['matches_found']} match(es)."
    )
    for slot in report["slots"]:
        mount_label = slot["mount"] or "(app root)"
        flags = [
            f"kind={slot['kind']}",
            f"download={'true' if slot['download'] else 'false'}",
            f"required={'true' if slot['required'] else 'false'}",
            f"mount={mount_label}",
        ]
        matches = slot["matches"]
        status = f"{len(matches)} match(es)" if matches else "NO MATCH"
        lines.append(f"\n[{slot['name']}] ({', '.join(flags)}) -> {status}")
        for m in matches:
            detail = m["path"]
            if m.get("zip_entry"):
                detail += f" :: {m['zip_entry']}"
            if m.get("root"):
                detail += f" (root={m['root']})"
            lines.append(f"  - rule #{m['rule_index']}: {detail}")
    return "\n".join(lines)
