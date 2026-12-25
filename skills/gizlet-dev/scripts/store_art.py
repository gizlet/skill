#!/usr/bin/env python3
"""Zero-dependency binary image inspection and dual-slot Store art validation.

Matches gizlet/gizlet `src/schema.ts` (`parseDeviceArt`) and `src/image-check.ts`
(`inspectImage`, `STORE_ART_RULES`, `storeArtRoles`, `validateStoreArt`).
"""

from __future__ import annotations

from pathlib import Path
import re
import struct

PATH_RE = re.compile(r"^[A-Za-z0-9._+-]+(?:/[A-Za-z0-9._+-]+)*$")
IMAGE_EXT_RE = re.compile(r"\.(png|jpe?g|webp)$", re.IGNORECASE)
PATTERN_EXT_RE = re.compile(r"\.(png|webp)$", re.IGNORECASE)
PNG_EXT_RE = re.compile(r"\.png$", re.IGNORECASE)

DEVICE_FIELDS = frozenset({"icon", "cover", "screenshots"})
PNG_SIG = b"\x89PNG\r\n\x1a\n"
PNG_BIT_DEPTHS = {
    0: frozenset({1, 2, 4, 8, 16}),
    2: frozenset({8, 16}),
    3: frozenset({1, 2, 4, 8}),
    4: frozenset({8, 16}),
    6: frozenset({8, 16}),
}
MAX_PNG_CHUNKS = 4096
JPEG_SOF_MARKERS = frozenset({
    0xC0, 0xC1, 0xC2, 0xC3,
    0xC5, 0xC6, 0xC7,
    0xC9, 0xCA, 0xCB,
    0xCD, 0xCE, 0xCF,
})

STORE_ART_RULES = {
    "icon": {
        "formats": ("png", "jpeg", "webp"),
        "min_width": 256,
        "max_width": 1024,
        "aspect": (1, 1),
        "max_bytes": 2 * 1024 * 1024,
    },
    "cover": {
        "formats": ("png", "jpeg", "webp"),
        "min_width": 640,
        "max_width": 1920,
        "aspect": (16, 9),
        "max_bytes": 4 * 1024 * 1024,
    },
    "screenshot": {
        "formats": ("png", "jpeg", "webp"),
        "min_width": 640,
        "max_width": 1920,
        "aspect": (4, 3),
        "max_bytes": 4 * 1024 * 1024,
    },
    "pattern": {
        "formats": ("png", "webp"),
        "min_width": 64,
        "max_width": 1024,
        "aspect": (1, 1),
        "max_bytes": 1024 * 1024,
    },
    "device.icon": {
        "formats": ("png",),
        "width": 128,
        "height": 128,
        "max_bytes": 512 * 1024,
    },
    "device.cover": {
        "formats": ("png",),
        "width": 640,
        "height": 360,
        "max_bytes": 2 * 1024 * 1024,
    },
    "device.screenshot": {
        "formats": ("png",),
        "width": 640,
        "height": 480,
        "max_bytes": 2 * 1024 * 1024,
    },
}


def is_repo_path(value: object) -> bool:
    return (
        isinstance(value, str)
        and 0 < len(value) <= 200
        and PATH_RE.fullmatch(value) is not None
        and all(part not in (".", "..") for part in value.split("/"))
    )


def extension_format(path: str) -> str | None:
    ext = path.rsplit(".", 1)[-1].lower() if "." in path else ""
    if ext == "png":
        return "png"
    if ext in ("jpg", "jpeg"):
        return "jpeg"
    if ext == "webp":
        return "webp"
    return None


def format_bytes(size: int) -> str:
    if size % (1024 * 1024) == 0:
        return f"{size // (1024 * 1024)} MiB"
    if size % 1024 == 0:
        return f"{size // 1024} KiB"
    return f"{size} bytes"


def default_device_path(role: str, index: int | None = None) -> str:
    """Return default distinct-basename handheld PNG path under `store/device/`."""
    if role == "device.icon":
        return "store/device/icon-128.png"
    if role == "device.cover":
        return "store/device/cover-640x360.png"
    if role == "device.screenshot":
        if index is None or index < 1:
            raise ValueError("device.screenshot requires a 1-based index")
        return f"store/device/screenshot-{index}-640x480.png"
    raise ValueError(f"Unknown device art role: {role}")


def _parse_png(data: bytes) -> tuple[str, int, int] | None:
    if len(data) < 33 or data[:8] != PNG_SIG:
        return None
    ihdr_len = struct.unpack_from(">I", data, 8)[0]
    if ihdr_len != 13 or data[12:16] != b"IHDR":
        return None
    width, height, bit_depth, color_type, compression, filter_method, interlace = struct.unpack_from(">IIBBBBB", data, 16)
    if width == 0 or height == 0 or width > 65535 or height > 65535:
        return None
    allowed_depths = PNG_BIT_DEPTHS.get(color_type)
    if allowed_depths is None or bit_depth not in allowed_depths:
        return None
    if compression != 0 or filter_method != 0 or interlace > 1:
        return None

    pos = 8
    saw_idat = False
    saw_iend = False
    for _ in range(MAX_PNG_CHUNKS):
        if pos + 12 > len(data):
            break
        length = struct.unpack_from(">I", data, pos)[0]
        kind = data[pos + 4 : pos + 8]
        nxt = pos + 12 + length
        if nxt > len(data):
            return None
        if kind == b"IDAT":
            saw_idat = True
        elif kind == b"IEND":
            if length != 0:
                return None
            saw_iend = True
            break
        pos = nxt
    if not (saw_idat and saw_iend):
        return None
    return "png", width, height


def _parse_jpeg(data: bytes) -> tuple[str, int, int] | None:
    if len(data) < 4 or data[0] != 0xFF or data[1] != 0xD8:
        return None
    pos = 2
    size = len(data)
    while pos + 1 < size:
        if data[pos] != 0xFF:
            return None
        while pos < size and data[pos] == 0xFF:
            pos += 1
        if pos >= size:
            return None
        marker = data[pos]
        pos += 1
        if marker in (0x00, 0x01) or (0xD0 <= marker <= 0xD8):
            continue
        if marker in (0xD9, 0xDA):
            return None
        if pos + 2 > size:
            return None
        seg_len = struct.unpack_from(">H", data, pos)[0]
        if seg_len < 2 or pos + seg_len > size:
            return None
        if marker in JPEG_SOF_MARKERS:
            if seg_len < 7:
                return None
            height, width = struct.unpack_from(">HH", data, pos + 3)
            if width == 0 or height == 0:
                return None
            return "jpeg", width, height
        pos += seg_len
    return None


def _parse_webp(data: bytes) -> tuple[str, int, int] | None:
    if len(data) < 20 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    riff_size = struct.unpack_from("<I", data, 4)[0]
    if riff_size < 12 or riff_size + 8 > len(data) + 1:
        return None
    chunk = data[12:16]
    if chunk == b"VP8 ":
        if len(data) < 30 or data[23:26] != b"\x9d\x01\x2a":
            return None
        width, height = struct.unpack_from("<HH", data, 26)
        width &= 0x3FFF
        height &= 0x3FFF
        return ("webp", width, height) if width > 0 and height > 0 else None
    if chunk == b"VP8L":
        if len(data) < 25 or data[20] != 0x2F:
            return None
        bits = struct.unpack_from("<I", data, 21)[0]
        width = (bits & 0x3FFF) + 1
        height = ((bits >> 14) & 0x3FFF) + 1
        return ("webp", width, height) if width > 0 and height > 0 else None
    if chunk == b"VP8X":
        if len(data) < 30:
            return None
        width = int.from_bytes(data[24:27], "little") + 1
        height = int.from_bytes(data[27:30], "little") + 1
        return ("webp", width, height) if width > 0 and height > 0 else None
    return None


def inspect_image_bytes(data: bytes) -> tuple[str, int, int] | None:
    """Return `(format, width, height)` for PNG, JPEG or WebP bytes without decoding pixels."""
    return _parse_png(data) or _parse_jpeg(data) or _parse_webp(data)


def validate_device_table(spec: dict) -> tuple[dict | None, list[str]]:
    """Validate `[device]` pairing and paths in `gizlet.toml` (mirrors `parseDeviceArt`)."""
    errors: list[str] = []
    icon = spec.get("icon") if isinstance(spec.get("icon"), str) and spec.get("icon") else None
    cover = spec.get("cover") if isinstance(spec.get("cover"), str) and spec.get("cover") else None
    raw_shots = spec.get("screenshots")
    shots = [s for s in raw_shots if isinstance(s, str)] if isinstance(raw_shots, list) else []
    has_any_top = bool(icon or cover or shots)

    raw_device = spec.get("device")
    if raw_device is None:
        if has_any_top:
            errors.append(
                "gizlet.toml sets icon, cover, or screenshots, so it needs a [device] table with prebuilt handheld PNGs "
                "(128x128 icon, 640x360 cover, 640x480 screenshots); run scripts/prepare-art.py."
            )
        return None, errors

    if not isinstance(raw_device, dict):
        errors.append("[device] must be a table.")
        return None, errors

    unknown = sorted(set(raw_device) - DEVICE_FIELDS)
    if unknown:
        errors.append(f"[device] has unknown field(s): {', '.join(unknown)}.")

    def check_png_field(name: str, value: object) -> str | None:
        if not is_repo_path(value):
            errors.append(f"{name} must be a canonical relative path inside the repository.")
            return None
        assert isinstance(value, str)
        if not PNG_EXT_RE.search(value):
            errors.append(f"{name} must be a .png path.")
            return None
        return value

    dev_icon: str | None = None
    if "icon" in raw_device:
        dev_icon = check_png_field("[device].icon", raw_device["icon"])
    dev_cover: str | None = None
    if "cover" in raw_device:
        dev_cover = check_png_field("[device].cover", raw_device["cover"])
    dev_shots: list[str] = []
    if "screenshots" in raw_device:
        raw_dev_shots = raw_device["screenshots"]
        if not isinstance(raw_dev_shots, list) or len(raw_dev_shots) > 8:
            errors.append("[device].screenshots must be a list of at most 8 .png paths.")
        else:
            for idx, item in enumerate(raw_dev_shots):
                checked = check_png_field(f"[device].screenshots[{idx}]", item)
                if checked is not None:
                    dev_shots.append(checked)

    if icon and "icon" not in raw_device:
        errors.append("[device].icon is required when icon is set (exact 128x128 PNG); run scripts/prepare-art.py.")
    if not icon and "icon" in raw_device:
        errors.append("[device].icon requires top-level icon.")
    if cover and "cover" not in raw_device:
        errors.append("[device].cover is required when cover is set (exact 640x360 PNG); run scripts/prepare-art.py.")
    if not cover and "cover" in raw_device:
        errors.append("[device].cover requires top-level cover.")
    if shots:
        if "screenshots" not in raw_device:
            errors.append("[device].screenshots is required when screenshots is set (exact 640x480 PNGs); run scripts/prepare-art.py.")
        elif isinstance(raw_device["screenshots"], list) and len(raw_device["screenshots"]) != len(shots):
            errors.append(
                f"[device].screenshots must have {len(shots)} item(s) to match screenshots (got {len(raw_device['screenshots'])})."
            )
    elif "screenshots" in raw_device and isinstance(raw_device["screenshots"], list) and len(raw_device["screenshots"]) > 0:
        errors.append("[device].screenshots requires top-level screenshots.")

    parsed = {"icon": dev_icon, "cover": dev_cover, "screenshots": dev_shots}
    return parsed, errors


def store_art_roles(spec: dict) -> dict[str, list[str]]:
    """Map every declared image path in `gizlet.toml` to its Store art role(s)."""
    roles: dict[str, list[str]] = {}

    def add(path: object, role: str) -> None:
        if not isinstance(path, str) or not path:
            return
        bucket = roles.setdefault(path, [])
        if role not in bucket:
            bucket.append(role)

    add(spec.get("icon"), "icon")
    add(spec.get("cover"), "cover")
    add(spec.get("pattern"), "pattern")
    if isinstance(spec.get("screenshots"), list):
        for shot in spec["screenshots"]:
            add(shot, "screenshot")

    device = spec.get("device")
    if isinstance(device, dict):
        add(device.get("icon"), "device.icon")
        add(device.get("cover"), "device.cover")
        if isinstance(device.get("screenshots"), list):
            for shot in device["screenshots"]:
                add(shot, "device.screenshot")

    return roles


def validate_image_bytes(rel_path: str, data: bytes, roles: list[str] | tuple[str, ...]) -> tuple[tuple[str, int, int] | None, list[str]]:
    """Validate image bytes against every Store art role assigned to `rel_path`."""
    if not roles:
        return None, []
    info = inspect_image_bytes(data)
    if info is None:
        return None, [f"{rel_path} is not a valid PNG, JPEG or WebP image."]
    fmt, width, height = info
    errors: list[str] = []
    ext_fmt = extension_format(rel_path)
    if ext_fmt and ext_fmt != fmt:
        ext = rel_path.rsplit(".", 1)[-1]
        errors.append(f"{rel_path} has extension .{ext} but its bytes are {fmt.upper()}.")

    size = len(data)
    for role in roles:
        rule = STORE_ART_RULES[role]
        if role in ("device.icon", "device.cover", "device.screenshot"):
            if fmt not in rule["formats"]:
                errors.append(f"{rel_path} ({role}) must be a PNG image, got {fmt.upper()}.")
            if width != rule["width"] or height != rule["height"]:
                errors.append(
                    f"{rel_path} ({role}) is {width}x{height}; handheld art must be exact "
                    f"{rule['width']}x{rule['height']} PNG (run scripts/prepare-art.py)."
                )
            if size > rule["max_bytes"]:
                errors.append(f"{rel_path} ({role}) is {size} bytes, over the {format_bytes(rule['max_bytes'])} limit.")
            continue

        if fmt not in rule["formats"]:
            allowed = " or ".join(f.upper() for f in rule["formats"])
            errors.append(f"{rel_path} ({role}) must be {allowed}, got {fmt.upper()}.")
        aw, ah = rule["aspect"]
        min_w = rule["min_width"]
        max_w = rule["max_width"]
        min_h = round(min_w * ah / aw)
        max_h = round(max_w * ah / aw)
        if width * ah != height * aw or width < min_w or width > max_w:
            ratio_label = "square (1:1)" if aw == ah else f"{aw}:{ah}"
            errors.append(
                f"{rel_path} ({role}) is {width}x{height}; must be {ratio_label} between "
                f"{min_w}x{min_h} and {max_w}x{max_h}."
            )
        if size > rule["max_bytes"]:
            errors.append(f"{rel_path} ({role}) is {size} bytes, over the {format_bytes(rule['max_bytes'])} limit.")

    return info, errors


def validate_image_file(rel_path: str, full_path: Path, roles: list[str] | tuple[str, ...]) -> tuple[tuple[str, int, int] | None, list[str]]:
    """Read and validate an image file on disk against its Store art role(s)."""
    if not full_path.is_file():
        return None, [f"{rel_path} is missing from the project."]
    try:
        data = full_path.read_bytes()
    except OSError as err:
        return None, [f"{rel_path} could not be read ({err})."]
    return validate_image_bytes(rel_path, data, roles)
