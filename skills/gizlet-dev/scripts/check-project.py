#!/usr/bin/env python3
"""Check a Gizlet project against the gizlet-dev conventions.

Usage:
  check-project.py [PROJECT_DIR]
  check-project.py --test-detect SCAN_PATH [--slot NAME ...] [--max-depth N] [--json] [PROJECT_DIR]

Prints one line per finding with the guide that defines the rule, relative to
the gizlet-dev skill directory, then a summary. Exits 1 when it finds an error.
With --test-detect, tests the project's [[assets.detect]] rules locally against
a directory, single file, or .zip archive (including transparent single-ROM .zip
inspection) and exits 0 when every tested slot matches at least once.
"""

import argparse
import hashlib
import importlib.util
import json
import os
import re
import struct
import subprocess
import sys
import unicodedata
import zipfile
import zlib
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("check-project.py needs Python 3.11 or newer for tomllib.")

import tomllib


def _load_asset_detect():
    helper_path = Path(__file__).resolve().parent / "asset_detect.py"
    spec = importlib.util.spec_from_file_location("gizlet_asset_detect", helper_path)
    if spec is None or spec.loader is None:
        sys.exit(f"check-project.py could not load {helper_path}.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


asset_detect = _load_asset_detect()

SETUP = "references/project-setup.md"
DEVELOPMENT = "references/development.md"
SERVICES = f"{DEVELOPMENT}#services"
LISTING = "references/store-listing.md"
CLASSIFICATION = f"{LISTING}#classification"
DESKTOP = "references/desktop-packages.md"
WEB = "references/distribution.md#play-in-the-gizletio-player"
DESKTOP_INPUT = "references/desktop-input.md"
MIGRATION = "references/migration.md"
RELEASE = "references/release.md"
RELEASE_GITHUB = "references/release-github.md"
RELEASE_LOCAL = "references/release-local.md"
CHANNELS = f"{RELEASE_GITHUB}#release-channels"
HOSTED_VERSIONS = f"{RELEASE_LOCAL}#versions"
MOVE = f"{MIGRATION}#move-to-release-channels"
ASSETS = "references/cc0-assets.md"
BACKGROUND = "references/background-audio.md"
LAUNCHERS = "references/custom-launchers.md"
PERMISSIONS_DOC = f"{LAUNCHERS}#permissions"
RUNTIMES = "references/runtimes.md"
SPLIT_ASSETS = f"{DESKTOP}#shared-asset-packs"
SPEC = "https://github.com/gizlet/gizlet/blob/main/docs/gizlet-toml.md"

ID = re.compile(r"[a-z0-9_-]+(\.[a-z0-9_-]+)+")
VERSION = re.compile(r"[0-9][0-9A-Za-z.+-]{0,63}")
PLAIN_VERSION = re.compile(r"[0-9][0-9A-Za-z.]{0,47}")
TARGET = re.compile(r"[a-z0-9_]+(-[a-z0-9_.]+){2,3}")
COLOR = re.compile(r"#[0-9a-fA-F]{6}")
HOSTED = re.compile(r"gizlet\.io/[a-z0-9](?:[a-z0-9]|-(?=[a-z0-9])){0,38}/[a-z0-9._-]{1,100}")
GITHUB_SOURCE = re.compile(r"github\.com/[a-z0-9][a-z0-9-]{0,38}/[a-z0-9._-]{1,100}")
ASSET_PACK_NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,31}")
ASSET_FILE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,199}")
SHA256_RE = re.compile(r"[0-9a-f]{64}")
CHECKSUM_LINE = re.compile(r"^([0-9a-f]{64})  (.+?)\r?$")
KINDS = ("app", "service", "runtime")
GAME_PLATFORMS = ("native", "port", "portmaster", "nes", "snes", "gb", "gba", "pce", "wswan", "psp", "dc", "naomi", "atomiswave")
CAPABILITIES = ("CAP_NET_ADMIN", "CAP_NET_BIND_SERVICE", "CAP_NET_RAW")
ASSET_FIELDS = set(asset_detect.ASSET_FIELDS)
SCHEMA5_MANIFEST_ASSET_FIELDS = frozenset(
    {"name", "mount", "kind", "download", "required", "title", "titles", "detect", "size", "sha256"}
)
PACKAGE_FIELDS = {
    "target",
    "tier",
    "entry",
    "settings",
    "rootfs",
    "capabilities",
    "runner",
    "runtimes",
    "args",
    "payload",
    "mount_names",
    "assets",
}
MAX_ASSETS = 8
MAX_ENTRIES = 20_000
MAX_UNPACKED = 4 * 1024**3
MAX_PACKAGE_BYTES = 2 * 1024**3
MAX_WEB_PACKAGE = 512 * 1024**2
MAX_MANIFEST_BYTES = 64 * 1024
MAX_CHECKSUMS_BYTES = 4 * 1024 * 1024
WEB_TARGET = "wasm32-unknown-emscripten"
S_IFMT = 0o170000
S_IFREG = 0o100000
S_IFLNK = 0o120000
SPECIAL_MODES = {
    0o020000: "a character device",
    0o060000: "a block device",
    0o010000: "a FIFO",
    0o140000: "a socket",
}
SQUASHFS_MAGIC = b"hsqs"
BUTTONS = ("dpad", "a", "b", "x", "y", "l", "r", "start", "select")
BACKGROUNDS = ("audio",)
# What an app may ask of Gizlet OS once a profile grants it (references/custom-launchers.md).
# The launcher subcategory and its legacy tags (gizlet/gizlet src/categories.ts LAUNCHER).
LAUNCHER_TAGS = ("launcher", "launchers", "home-screen")
PERMISSIONS = (
    "apps.read",
    "apps.launch",
    "status.read",
    "system.open",
    "device.control",
    "fs.external",
    "saves.manage",
    "packages.manage",
    "assets.scan",
    "store.install",
)
TIERS = ("lite", "full")
LANGUAGES = ("zh-CN",)
DESKTOP_TARGETS = {
    "x86_64-pc-windows-msvc",
    "aarch64-apple-darwin",
    "x86_64-apple-darwin",
}
PLACEHOLDERS = ("PROJECT_NAME", "PURPOSE_SENTENCE", "RUN_DESCRIPTION", "BUILD_DESCRIPTION", "TEST_DESCRIPTION", "SKILL_REVISION")
LICENSES = ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING")
LOCKFILES = {"Cargo.toml": "Cargo.lock", "pubspec.yaml": "pubspec.lock"}
COMMANDS = ("run", "build", "test", "package")
RUNTIME_COMMANDS = ("build", "test", "package")
STORE_RELEASE = "gizlet/.github/.github/workflows/store-release.yml@"
STORE_CHANNELS = "gizlet/.github/.github/workflows/store-channels.yml@"
HOSTED_BUILD = "gizlet/.github/.github/workflows/hosted-build.yml@"
VERSION_ACTION = "gizlet/.github/.github/actions/version@"
PACKAGING = re.compile(r"dev\.sh[\"']?\s+(package|installer|all)\b|flutter_gizlet\s+build")
LOCAL_WORKFLOW = re.compile(r"uses:\s*\./(\.github/workflows/[^\s@#]+\.ya?ml)")
PULL_REQUESTS = re.compile(r"\b(pull_request|issue_comment)\b")
JPEG_FRAMES = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}

findings = []


def report(level, rule, message, guide):
    findings.append((level, rule, f"{message} See {guide}."))


def git(root, *arguments):
    return subprocess.run(["git", "-C", str(root), *arguments], capture_output=True, text=True)


def ignored(root, path):
    return git(root, "check-ignore", "-q", path).returncode == 0


def canonical(path):
    return (
        isinstance(path, str)
        and 0 < len(path) <= 200
        and not path.startswith("/")
        and "\\" not in path
        and ":" not in path
        and "\0" not in path
        and all(part not in ("", ".", "..") for part in path.split("/"))
    )


def single_filename(name):
    return (
        canonical(name)
        and "/" not in name
        and ".." not in name
        and not any(ord(ch) < 32 or ord(ch) == 127 for ch in name)
    )


def is_source_key(value):
    if not isinstance(value, str) or not value or value.endswith(".git"):
        return False
    if not (GITHUB_SOURCE.fullmatch(value) or HOSTED.fullmatch(value)):
        return False
    return value.rsplit("/", 1)[1] not in (".", "..")


def dedup_list(values):
    seen = set()
    out = []
    for item in values:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def is_asset_mount(value):
    if not isinstance(value, str):
        return False
    if value == "":
        return True
    if not canonical(value):
        return False
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return False
    first = unicodedata.normalize("NFC", value.split("/", 1)[0]).lower()
    return first != ".gizlet"


def landing_name(name):
    return unicodedata.normalize("NFC", name.rstrip("/")).lower()


def zip_path_problem(name):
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


def add_ancestors(landed, ancestors):
    slash = landed.find("/")
    while slash > 0:
        ancestors.add(landed[:slash])
        slash = landed.find("/", slash + 1)


def ancestor_file_collision(landed, occupied):
    slash = landed.find("/")
    while slash > 0:
        hit = occupied.get(landed[:slash])
        if hit and not hit[1]:
            return hit
        slash = landed.find("/", slash + 1)
    return None


def file_sha256_and_size(path):
    h = hashlib.sha256()
    total = 0
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
            total += len(chunk)
    return h.hexdigest(), total


def zip_uses_zip64(path, infolist):
    if any(
        info.file_size >= 0xFFFFFFFF or info.compress_size >= 0xFFFFFFFF or info.header_offset >= 0xFFFFFFFF
        for info in infolist
    ):
        return True
    size = path.stat().st_size
    if size < 22:
        return False
    tail_len = min(size, 65_557)
    with path.open("rb") as f:
        f.seek(size - tail_len)
        tail = f.read(tail_len)
    for i in range(len(tail) - 22, -1, -1):
        if (
            struct.unpack_from("<I", tail, i)[0] == 0x06054B50
            and i + 22 + struct.unpack_from("<H", tail, i + 20)[0] == len(tail)
        ):
            _, _, _, count, dir_size, dir_offset = struct.unpack_from("<HHHHII", tail, i + 4)
            return count == 0xFFFF or dir_size == 0xFFFFFFFF or dir_offset == 0xFFFFFFFF
    return False


def png_rows(compressed, width, height, channels, wanted):
    raw = zlib.decompress(compressed)
    stride = width * channels
    previous = bytearray(stride)
    rows = {}
    for y in range(max(wanted) + 1):
        start = y * (stride + 1)
        kind = raw[start]
        line = bytearray(raw[start + 1:start + 1 + stride])
        if kind:
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                up = previous[i]
                if kind == 1:
                    line[i] = (line[i] + left) & 255
                elif kind == 2:
                    line[i] = (line[i] + up) & 255
                elif kind == 3:
                    line[i] = (line[i] + ((left + up) >> 1)) & 255
                else:
                    diagonal = previous[i - channels] if i >= channels else 0
                    estimate = left + up - diagonal
                    near_left, near_up, near_diagonal = abs(estimate - left), abs(estimate - up), abs(estimate - diagonal)
                    if near_left <= near_up and near_left <= near_diagonal:
                        line[i] = (line[i] + left) & 255
                    elif near_up <= near_diagonal:
                        line[i] = (line[i] + up) & 255
                    else:
                        line[i] = (line[i] + diagonal) & 255
        if y in wanted:
            rows[y] = line
        previous = line
    return rows


def png_info(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    position, compressed, transparency, header = 8, [], b"", None
    while position + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[position:position + 8])
        body = data[position + 8:position + 8 + length]
        position += 12 + length
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"tRNS":
            transparency = body
        elif kind == b"IDAT":
            compressed.append(body)
        elif kind == b"IEND":
            break
    if header is None:
        return None
    width, height, depth, color, _, _, interlace = header
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color)
    if color not in (3, 4, 6) or (color == 3 and not transparency) or depth != 8 or interlace or not channels:
        return width, height, None
    rows = png_rows(b"".join(compressed), width, height, channels, {0, height // 2, height - 1})

    def alpha(x, y):
        if color == 3:
            index = rows[y][x]
            return transparency[index] if index < len(transparency) else 255
        return rows[y][x * channels + channels - 1]

    return width, height, alpha


def jpeg_size(data):
    if data[:2] != b"\xff\xd8":
        return None
    position = 2
    while position + 9 < len(data):
        if data[position] != 0xFF or data[position + 1] == 0xFF:
            position += 1
            continue
        marker = data[position + 1]
        if marker == 0x01 or 0xD0 <= marker <= 0xD8:
            position += 2
            continue
        if marker in JPEG_FRAMES:
            height, width = struct.unpack(">HH", data[position + 5:position + 9])
            return width, height
        position += 2 + struct.unpack(">H", data[position + 2:position + 4])[0]
    return None


def webp_size(data):
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    kind = data[12:16]
    if kind == b"VP8 ":
        width, height = struct.unpack("<HH", data[26:30])
        return width & 0x3FFF, height & 0x3FFF
    if kind == b"VP8L":
        bits = int.from_bytes(data[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if kind == b"VP8X":
        return int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1
    return None


def image_info(path):
    data = path.read_bytes()
    try:
        info = png_info(data)
        if info:
            return info
        size = jpeg_size(data) or webp_size(data)
    except (IndexError, struct.error, zlib.error):
        return None
    return (*size, None) if size else None


def check_icon(icon, info):
    width, height, alpha = info
    if width != height or width < 256:
        report("error", "icon", f"{icon} is {width}x{height}; the icon must be a square of at least 256x256.", LISTING)
    elif width < 512:
        report("warn", "icon", f"{icon} is {width}x{height}; export the icon at 512x512 or larger.", LISTING)
    if alpha is None:
        return
    corners = [alpha(x, y) for x, y in ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1))]
    edges = [alpha(x, y) for x, y in ((width // 2, 0), (0, height // 2), (width // 2, height - 1), (width - 1, height // 2))]
    if min(edges) == 255 and min(corners) < 255:
        report("error", "icon", f"{icon} has its own rounded corners; Gizlet rounds icons itself, so draw it to the edges of the square.", LISTING)
    elif min(edges) < 255:
        report("warn", "icon", f"{icon} is transparent at its edges, so it looks padded or cut out; draw it to the edges of the square unless that is intended.", LISTING)


def check_art(root, spec, screenshots):
    art = [(spec.get(key), key) for key in ("icon", "cover")] + [(shot, "screenshot") for shot in screenshots]
    for file, role in art:
        if not (canonical(file) and (root / file).is_file()):
            continue
        info = image_info(root / file)
        if info is None:
            report("error", "art", f"{file} cannot be read as a PNG, JPEG or WebP image.", SPEC)
        elif role == "icon":
            check_icon(file, info)
        elif role == "cover" and (info[0] * 9 != info[1] * 16 or info[0] < 1280):
            report("error", "art", f"{file} is {info[0]}x{info[1]}; the cover must be 16:9 and at least 1280x720.", LISTING)
        elif role == "screenshot" and info[0] * 3 != info[1] * 4:
            report("error", "art", f"{file} is {info[0]}x{info[1]}; screenshots must be 4:3 captures, 1024x768 recommended.", LISTING)
        elif role == "screenshot" and info[0] < 1024:
            report("warn", "art", f"{file} is {info[0]}x{info[1]}; capture screenshots at 1024x768 or larger so they stay sharp on the gizlet page.", LISTING)


def untranslated(spec, field):
    values = spec.get(field)
    return [language for language in LANGUAGES if not (isinstance(values, dict) and values.get(language))]


def check_classification(spec):
    kind = spec.get("kind", "app")
    category = spec.get("category", "app")
    if kind not in KINDS:
        report("error", "category", "kind must be app, service, or runtime.", CLASSIFICATION)
        return
    if kind == "runtime":
        if "category" in spec:
            report("error", "category", "Omit category for a runtime.", RUNTIMES)
        if "subcategories" in spec:
            report("error", "category", "Omit subcategories for a runtime.", RUNTIMES)
        if "tags" in spec:
            report("error", "category", "Omit tags for a runtime.", RUNTIMES)
        if "platform" in spec:
            report("error", "platform", 'platform is only for apps (kind = "app").', RUNTIMES)
        if "web_play" in spec:
            report("error", "web-play", "Omit web_play for a runtime.", RUNTIMES)
        return
    if kind == "service":
        if "platform" in spec:
            report("error", "platform", 'platform is only for apps (kind = "app").', RUNTIMES)
        if spec.get("web_play"):
            report("error", "web-play", "web_play is for apps; omit it for a service.", SPEC)
        if "category" in spec:
            report("error", "category", "Omit category for a service.", CLASSIFICATION)
            return
    if category not in ("app", "game"):
        report("error", "category", "category must be app or game.", CLASSIFICATION)
        return
    if kind == "app" and "platform" in spec:
        if not (isinstance(spec["platform"], str) and spec["platform"] in GAME_PLATFORMS):
            report("error", "platform", f"platform must be one of {', '.join(GAME_PLATFORMS)}.", RUNTIMES)
    if "subcategories" not in spec:
        report("warn", "category", "Fill in subcategories from the Store catalog.", CLASSIFICATION)
        return
    group = kind if kind == "service" else category
    catalog = Path(__file__).resolve().parent.parent / "references" / "subcategories.toml"
    with catalog.open("rb") as source:
        allowed = tomllib.load(source)[group]
    selected = spec["subcategories"]
    if not isinstance(selected, list) or len(selected) > len(allowed):
        report("error", "category", f"subcategories must be a list of at most {len(allowed)} IDs for {group}.", CLASSIFICATION)
        return
    for index, value in enumerate(selected):
        if not isinstance(value, str) or value not in allowed:
            report("error", "category", f"subcategories[{index}] must be one of {', '.join(allowed)} for {group}.", CLASSIFICATION)


def check_listing(spec, screenshots):
    kind = spec.get("kind", "app")
    app = kind == "app"
    color = spec.get("color")
    if color is not None and not (isinstance(color, str) and COLOR.fullmatch(color)):
        report("error", "listing", "color must be #RRGGBB.", SPEC)
    if len(screenshots) > 8:
        report("error", "listing", "gizlet.toml lists more than 8 screenshots.", SPEC)
    description = spec.get("description")
    if kind == "runtime":
        if "description" not in spec:
            report("warn", "listing", "gizlet.toml has no description.", RUNTIMES)
        elif not (isinstance(description, str) and description.strip()):
            report("error", "listing", "gizlet.toml has an empty description.", SPEC)
        elif len(description) > 500:
            report("error", "listing", "The description is longer than 500 characters.", SPEC)
        return
    if not (isinstance(description, str) and description.strip()):
        report("error", "listing", "gizlet.toml has no description, so the Store keeps the gizlet out of its lists.", LISTING)
    elif len(description) > 500:
        report("error", "listing", "The description is longer than 500 characters.", SPEC)
    elif len(description) < 60:
        report("warn", "listing", "The description is too short to say what the app is and why to open it.", LISTING)
    missing = untranslated(spec, "descriptions")
    if missing:
        report("error", "listing", f"gizlet.toml has no descriptions for {', '.join(missing)}.", LISTING)
    if not spec.get("icon"):
        report("error", "listing", "gizlet.toml names no icon, so the Store keeps the gizlet out of its lists.", LISTING)
    if not color:
        report("error", "listing", "gizlet.toml has no color to match the cartridge and page to the art.", LISTING)
    if not app:
        return
    if not spec.get("cover"):
        report("error", "listing", "gizlet.toml names no cover, so large Store and Launcher cards show the icon on a plain background.", LISTING)
    if not screenshots:
        report("error", "listing", "gizlet.toml lists no screenshots; add real 1024x768 captures of the app.", LISTING)
    elif len(screenshots) < 3:
        report("warn", "listing", f"gizlet.toml lists {len(screenshots)} screenshot(s); show at least 3 key screens.", LISTING)
    if not spec.get("about"):
        report("error", "listing", "gizlet.toml names no about pages for the gizlet page.", LISTING)
    else:
        missing = untranslated(spec, "about")
        if missing:
            report("error", "listing", f"gizlet.toml has no about page for {', '.join(missing)}.", LISTING)


def check_files(root):
    if not (root / "README.md").is_file():
        report("error", "readme", "README.md is missing.", SETUP)
    agents = root / "AGENTS.md"
    if not agents.is_file():
        report("error", "agents", "AGENTS.md is missing.", SETUP)
    else:
        text = agents.read_text(encoding="utf-8")
        left = [word for word in PLACEHOLDERS if word in text]
        if left:
            report("error", "agents", f"AGENTS.md still has template placeholders: {', '.join(left)}.", SETUP)
    if not any((root / name).is_file() for name in LICENSES):
        report("error", "license", "The repository has no LICENSE file.", SETUP)
    if not ignored(root, "dist/check.gzl"):
        report("warn", "gitignore", ".gitignore does not ignore dist/, where packages are written.", SETUP)


def check_declared_assets(spec, kind):
    """Validate top-level `[[assets]]` in `gizlet.toml` (Schema 4 & Schema 5)."""
    declared, errors = asset_detect.validate_declared_assets(spec, kind)
    guide = RUNTIMES if kind == "runtime" else SPLIT_ASSETS
    for message in errors:
        report("error", "assets", message, guide)
    return declared


def check_packages(packages, kind, declared_assets=None):
    declared_assets = declared_assets or {}
    if not isinstance(packages, list) or not packages:
        report("error", "packages", "gizlet.toml declares no [[packages]].", SPEC)
        return
    if len(packages) > 32:
        report("error", "packages", "gizlet.toml declares more than 32 [[packages]].", SPEC)
    service = kind == "service"
    runtime = kind == "runtime"
    seen = set()
    referenced_assets = set()
    for index, package in enumerate(packages):
        where = f"packages[{index}]"
        if not isinstance(package, dict):
            report("error", "packages", f"{where} must be a table.", SPEC)
            continue
        unknown = sorted(set(package) - PACKAGE_FIELDS)
        if unknown:
            report("error", "packages", f"{where} has unknown field(s): {', '.join(unknown)}.", SPEC)
        target, tier, entry, settings, rootfs, capabilities, runner, runtimes, args, payload, mount_names, pkg_assets = (
            package.get(key)
            for key in ("target", "tier", "entry", "settings", "rootfs", "capabilities", "runner", "runtimes", "args", "payload", "mount_names", "assets")
        )
        if not (isinstance(target, str) and TARGET.fullmatch(target)):
            report("error", "packages", f"{where} needs a target triple.", SPEC)
        elif target == "wasm32-unknown-emscripten" and kind != "app":
            report("error", "packages", f"{where} targets wasm32-unknown-emscripten, which only apps can.", SPEC)
        if tier not in TIERS:
            report("error", "packages", f"{where} needs tier lite or full.", SPEC)
        if runtime:
            if "entry" in package and not canonical(entry):
                report("error", "packages", f"{where}.entry must be a canonical relative path inside the package.", RUNTIMES)
        elif not canonical(entry):
            report("error", "packages", f"{where} needs an entry path relative to the package root.", SPEC)
        if service and not canonical(settings):
            report("error", "settings", f"{where} needs a settings path: Gizlet OS v0.4.30 and newer refuse a service without its settings program.", SERVICES)
        if not service and settings is not None:
            report("error", "settings", f"{where} names a settings program, which only a service has.", SPEC)
        if runtime:
            if not canonical(rootfs):
                report("error", "rootfs", f"{where} is a runtime and must declare rootfs (such as runtime.sqfs).", RUNTIMES)
        elif rootfs is not None:
            if service:
                report("error", "rootfs", f"{where} declares rootfs, which a service cannot have.", SPEC)
            elif not canonical(rootfs):
                report("error", "rootfs", f"{where}.rootfs must be a canonical relative path inside the package.", SPEC)
        if capabilities is not None:
            if not service:
                report("error", "packages", f"{where} declares capabilities, which only services may have.", SPEC)
            elif not isinstance(capabilities, list):
                report("error", "packages", f"{where}.capabilities must be a list of {', '.join(CAPABILITIES)}.", SPEC)
            else:
                seen_caps = set()
                for cap_index, cap in enumerate(capabilities):
                    if not isinstance(cap, str) or cap not in CAPABILITIES:
                        report("error", "packages", f"{where}.capabilities[{cap_index}] must be one of {', '.join(CAPABILITIES)}.", SPEC)
                    elif cap in seen_caps:
                        report("error", "packages", f'{where}.capabilities lists "{cap}" twice.', SPEC)
                    else:
                        seen_caps.add(cap)
        if runner is not None:
            if kind != "app":
                report("error", "runner", f"{where}.runner is only for apps.", RUNTIMES)
            elif not is_source_key(runner):
                report("error", "runner", f"{where}.runner must be a lowercase source key (github.com/<owner>/<repo> or gizlet.io/<owner>/<slug>).", RUNTIMES)
        if runtimes is not None:
            if service:
                report("error", "runtimes", f"{where}.runtimes is only for apps and runtimes.", RUNTIMES)
            elif not isinstance(runtimes, list) or len(runtimes) > 16:
                report("error", "runtimes", f"{where}.runtimes must be a list of at most 16 source keys.", RUNTIMES)
            else:
                for rt_index, rt in enumerate(runtimes):
                    if not is_source_key(rt):
                        report("error", "runtimes", f"{where}.runtimes[{rt_index}] must be a lowercase source key (github.com/<owner>/<repo> or gizlet.io/<owner>/<slug>).", RUNTIMES)
        if args is not None:
            if kind != "app":
                report("error", "args", f"{where}.args is only for apps.", RUNTIMES)
            elif runner is None:
                report("error", "args", f"{where}.args requires runner.", RUNTIMES)
            elif not isinstance(args, list) or len(args) > 32:
                report("error", "args", f"{where}.args must be a list of at most 32 strings.", RUNTIMES)
            else:
                for arg_index, arg in enumerate(args):
                    if not isinstance(arg, str) or len(arg) > 1024:
                        report("error", "args", f"{where}.args[{arg_index}] must be a string of at most 1024 characters.", RUNTIMES)
        if payload is not None:
            if kind != "app":
                report("error", "payload", f"{where}.payload is only for apps.", RUNTIMES)
            elif runner is None:
                report("error", "payload", f"{where}.payload requires runner.", RUNTIMES)
            elif not single_filename(payload):
                report("error", "payload", f"{where}.payload must be a single filename without / or .. (such as port.sqfs).", RUNTIMES)
        if mount_names is not None:
            if not runtime:
                report("error", "mount-names", f"{where}.mount_names is only for runtimes.", RUNTIMES)
            elif not isinstance(mount_names, list) or len(mount_names) > 16:
                report("error", "mount-names", f"{where}.mount_names must be a list of at most 16 filenames.", RUNTIMES)
            else:
                for name_index, name in enumerate(mount_names):
                    if not single_filename(name):
                        report("error", "mount-names", f"{where}.mount_names[{name_index}] must be a single-segment filename without / or ..", RUNTIMES)
        if "assets" in package:
            if runtime:
                report("error", "assets", f"{where}.assets is not allowed for runtimes.", RUNTIMES)
            elif not isinstance(pkg_assets, list) or len(pkg_assets) > MAX_ASSETS:
                report("error", "assets", f"{where}.assets must be a list of at most {MAX_ASSETS} asset pack names.", SPLIT_ASSETS)
            else:
                seen_refs = set()
                ordered_refs = []
                for ref_index, ref_name in enumerate(pkg_assets):
                    if not isinstance(ref_name, str) or not ref_name:
                        report("error", "assets", f"{where}.assets[{ref_index}] must be an asset pack name.", SPLIT_ASSETS)
                    elif ref_name not in declared_assets:
                        report("error", "assets", f'{where}.assets[{ref_index}] "{ref_name}" is not declared in [[assets]].', SPLIT_ASSETS)
                    elif ref_name in seen_refs:
                        report("error", "assets", f'{where}.assets lists "{ref_name}" twice.', SPLIT_ASSETS)
                    else:
                        seen_refs.add(ref_name)
                        ordered_refs.append(ref_name)
                        referenced_assets.add(ref_name)
                local_mountable = [
                    declared_assets[n]
                    for n in ordered_refs
                    if asset_detect.is_local_mountable_asset(declared_assets[n])
                ]
                for a_idx in range(len(local_mountable)):
                    for b_idx in range(a_idx + 1, len(local_mountable)):
                        a_slot = local_mountable[a_idx]
                        b_slot = local_mountable[b_idx]
                        if asset_detect.mounts_overlap(a_slot["mount"], b_slot["mount"]):
                            report(
                                "error",
                                "assets",
                                f"{where}.assets: locally mountable slots {json.dumps(a_slot['name'])} (mount {json.dumps(a_slot['mount'])}) and {json.dumps(b_slot['name'])} (mount {json.dumps(b_slot['mount'])}) have overlapping mount paths.",
                                SPLIT_ASSETS,
                            )
        pair = (str(target), str(tier))
        if pair in seen:
            report("error", "packages", f"{where} repeats {pair[0]} {pair[1]}.", SPEC)
        seen.add(pair)
    for asset_name in declared_assets:
        if asset_name not in referenced_assets:
            report("error", "assets", f'[[assets]] "{asset_name}" is not referenced by any [[packages]] entry.', SPLIT_ASSETS)


def all_runner_packages(spec):
    packages = spec.get("packages")
    return isinstance(packages, list) and bool(packages) and all(
        isinstance(package, dict) and package.get("runner") is not None for package in packages
    )


def is_installer(spec):
    subcategories = spec.get("subcategories")
    return (
        spec.get("kind", "app") == "app"
        and spec.get("category", "app") == "app"
        and isinstance(subcategories, list)
        and "installer" in subcategories
    )


def check_platforms(spec):
    packages = spec.get("packages")
    if not isinstance(packages, list):
        return
    targets = {package.get("target") for package in packages if isinstance(package, dict)}
    if not any(isinstance(target, str) and target.startswith("aarch64-unknown-linux-") for target in targets):
        report("error", "platforms", "gizlet.toml declares no Gizlet OS package (aarch64-unknown-linux-gnu).", DESKTOP)
    if spec.get("kind", "app") != "app" or all_runner_packages(spec) or is_installer(spec):
        return
    if "wasm32-unknown-emscripten" not in targets:
        report("warn", "platforms", "gizlet.toml declares no web package (wasm32-unknown-emscripten), so nobody can try the app at gizlet.io before installing; add one or state in the README why it cannot run in a browser.", WEB)


MIN_RUST_INPUT_TAGS = {
    "gizlet-device-input": (
        (2, 4, 0),
        "v2.4.0",
        "tags below v2.3.0 invert X/Y on Gizlet OS v0.37.0+ canonical Linux xpad virtual gamepads; v2.4.0+ also adds GIZLET_VIRTUAL_INPUT",
    ),
    "rayui": (
        (0, 13, 0),
        "v0.13.0",
        "tags below v0.11.1 bundle gizlet-device-input < v2.3.0, inverting X/Y on Gizlet OS v0.37.0+; v0.13.0+ bundles gizlet-device-input v2.4.0",
    ),
    "game-kit-host": (
        (0, 4, 0),
        "v0.4.0",
        "tags below v0.3.2 bundle gizlet-device-input < v2.3.0, inverting X/Y on Gizlet OS v0.37.0+; v0.4.0+ bundles gizlet-device-input v2.4.0",
    ),
    "game-kit": (
        (0, 4, 0),
        "v0.4.0",
        "tags below v0.3.2 bundle gizlet-device-input < v2.3.0, inverting X/Y on Gizlet OS v0.37.0+; v0.4.0+ bundles gizlet-device-input v2.4.0",
    ),
}
MIN_FLUTTER_GIZLET = ((0, 4, 2), "0.4.2")
MIN_DART_DEVICE_INPUT = ((2, 4, 0), "v2.4.0")
SEMVER_TAG_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
PUB_LOWER_BOUND_RE = re.compile(r"^(?:\^|>=|=)?\s*(\d+)\.(\d+)\.(\d+)(?:\+[^\s<,]*)?(?:\s|$|<|,)")
YAML_REF_RE = re.compile(r"\bref\s*:\s*['\"]?([A-Za-z0-9._/-]+)['\"]?")


def _parse_semver_tag(raw):
    if not isinstance(raw, str):
        return None
    m = SEMVER_TAG_RE.match(raw.strip())
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def _check_rust_input_pins(text):
    try:
        doc = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return
    dep_tables = []
    if isinstance(doc.get("dependencies"), dict):
        dep_tables.append(doc["dependencies"])
    ws = doc.get("workspace")
    if isinstance(ws, dict) and isinstance(ws.get("dependencies"), dict):
        dep_tables.append(ws["dependencies"])
    targets_tbl = doc.get("target")
    if isinstance(targets_tbl, dict):
        for target_cfg in targets_tbl.values():
            if isinstance(target_cfg, dict) and isinstance(target_cfg.get("dependencies"), dict):
                dep_tables.append(target_cfg["dependencies"])
    seen = set()
    for table in dep_tables:
        for name, spec in table.items():
            if name not in MIN_RUST_INPUT_TAGS or not isinstance(spec, dict):
                continue
            tag = spec.get("tag")
            ver = _parse_semver_tag(tag)
            if ver is None:
                continue
            min_ver, min_label, reason = MIN_RUST_INPUT_TAGS[name]
            if ver < min_ver and (name, tag) not in seen:
                seen.add((name, tag))
                report(
                    "warn",
                    "input",
                    f"Cargo.toml pins {name} to {tag}; upgrade to {min_label} or newer ({reason}).",
                    DESKTOP_INPUT,
                )


def _check_flutter_input_pins(pubspec):
    lines = pubspec.read_text(encoding="utf-8", errors="replace").splitlines()
    section = None
    active_pkg = None
    active_indent = 0
    seen = set()

    def check_ref_text(pkg, raw_line):
        m = YAML_REF_RE.search(raw_line)
        if not m:
            return
        raw_ref = m.group(1)
        ver = _parse_semver_tag(raw_ref)
        if ver is None:
            return
        if pkg == "flutter_gizlet" and ver < MIN_FLUTTER_GIZLET[0] and (pkg, raw_ref) not in seen:
            seen.add((pkg, raw_ref))
            report(
                "warn",
                "input",
                f"pubspec.yaml pins flutter_gizlet to {raw_ref}; upgrade to ^0.4.2 (>= 0.4.2) so the embedded ARM64 flutter-pi runner includes gizlet-device-input v2.3.0+ for Gizlet OS v0.37.0+ Linux xpad controls.",
                DESKTOP_INPUT,
            )
        elif pkg == "gizlet_device_input" and ver < MIN_DART_DEVICE_INPUT[0] and (pkg, raw_ref) not in seen:
            seen.add((pkg, raw_ref))
            report(
                "warn",
                "input",
                f"pubspec.yaml pins gizlet_device_input to {raw_ref}; upgrade to ref: {MIN_DART_DEVICE_INPUT[1]} or newer.",
                DESKTOP_INPUT,
            )

    for raw in lines:
        stripped = raw.split("#", 1)[0].rstrip()
        if not stripped.strip():
            continue
        indent = len(stripped) - len(stripped.lstrip(" "))
        content = stripped.lstrip(" ")
        if indent == 0:
            active_pkg = None
            m_sec = re.match(r"^([A-Za-z0-9_]+)\s*:", content)
            section = m_sec.group(1) if m_sec else None
            continue
        if section not in ("dependencies", "dev_dependencies"):
            continue
        if active_pkg is not None and indent > active_indent:
            check_ref_text(active_pkg, content)
            continue
        active_pkg = None
        m_pkg = re.match(r"^(flutter_gizlet|gizlet_device_input)\s*:\s*(.*)$", content)
        if not m_pkg:
            continue
        pkg, value = m_pkg.group(1), m_pkg.group(2).strip()
        active_pkg = pkg
        active_indent = indent
        if not value:
            continue
        if value.startswith("{"):
            check_ref_text(pkg, value)
            continue
        if pkg == "flutter_gizlet":
            unquoted = value.strip("'\"")
            m_ver = PUB_LOWER_BOUND_RE.match(unquoted)
            if m_ver:
                ver = (int(m_ver.group(1)), int(m_ver.group(2)), int(m_ver.group(3)))
                if ver < MIN_FLUTTER_GIZLET[0] and (pkg, unquoted) not in seen:
                    seen.add((pkg, unquoted))
                    report(
                        "warn",
                        "input",
                        f"pubspec.yaml constrains flutter_gizlet to {unquoted}; upgrade to ^0.4.2 (>= 0.4.2) so the embedded ARM64 flutter-pi runner includes gizlet-device-input v2.3.0+ for Gizlet OS v0.37.0+ Linux xpad controls.",
                        DESKTOP_INPUT,
                    )


def check_desktop_input(root, spec):
    """Apps read their controls through gizlet/device-input (references/desktop-input.md)."""
    if spec.get("kind", "app") != "app" or all_runner_packages(spec):
        return
    copies = git(root, "ls-files", "--cached", "--others", "--exclude-standard", "--", "*input_config.rs").stdout.split()
    for copy in copies:
        report("warn", "input", f"{copy} is a copy of the old desktop input code; depend on gizlet-device-input (or rayui, or game-kit-host) instead.", DESKTOP_INPUT)
    cargo = root / "Cargo.toml"
    if cargo.is_file():
        text = cargo.read_text(encoding="utf-8", errors="replace")
        if not re.search(r'^\s*(?:\[[\w.-]*dependencies\.)?(gizlet-device-input|rayui|game-kit(?:-host)?)\s*[=\]]', text, re.MULTILINE) and "gizlet/device-input" not in text:
            report("warn", "input", "The app does not read its controls through gizlet-device-input (directly, or through rayui or game-kit-host), so the player's key and controller settings do not reach it.", DESKTOP_INPUT)
        _check_rust_input_pins(text)
        return
    pubspec = root / "pubspec.yaml"
    if pubspec.is_file():
        _check_flutter_input_pins(pubspec)
        return
    packages = spec.get("packages")
    targets = {package.get("target") for package in packages if isinstance(package, dict)} if isinstance(packages, list) else set()
    if targets & DESKTOP_TARGETS and git(root, "grep", "--untracked", "-q", "GIZLET_INPUT_CONFIG", "--", ".").returncode != 0:
        report("warn", "input", "The app ships desktop packages but never reads GIZLET_INPUT_CONFIG, so the Launchers' key and controller settings do not reach it.", DESKTOP_INPUT)


def check_controls(controls, app):
    if not isinstance(controls, list) or not controls:
        if app:
            report("error", "controls", "gizlet.toml lists no controls; describe the buttons the app uses.", LISTING)
        return
    if len(controls) > 12:
        report("error", "controls", "gizlet.toml lists more than 12 controls.", SPEC)
    for index, control in enumerate(controls):
        control = control if isinstance(control, dict) else {}
        if control.get("button") not in BUTTONS:
            report("error", "controls", f"controls[{index}].button must be one of {', '.join(BUTTONS)}.", SPEC)
        action = control.get("action")
        if not (isinstance(action, str) and 0 < len(action) <= 60):
            report("error", "controls", f"controls[{index}] needs an action of at most 60 characters.", SPEC)


def check_dist_asset_packs(root, spec, declared_assets):
    """Validate built `dist/*.gzla` shared asset packs (Schema 1) and return checked summaries by name."""
    checked = {}
    dist = root / "dist"
    if not dist.is_dir():
        return checked
    app_id = spec.get("id")
    web_asset_names = set()
    for pkg in spec.get("packages") or []:
        if isinstance(pkg, dict) and pkg.get("target") == WEB_TARGET and isinstance(pkg.get("assets"), list):
            web_asset_names.update(a for a in pkg["assets"] if isinstance(a, str))

    for path in sorted(dist.glob("*.gzla")):
        shown = path.relative_to(root).as_posix()
        matches_app_prefix = isinstance(app_id, str) and path.name.startswith(f"{app_id}-assets-")
        try:
            archive = zipfile.ZipFile(path)
        except (OSError, zipfile.BadZipFile) as err:
            if matches_app_prefix or declared_assets:
                report("error", "assets", f"{shown} is not a valid ZIP archive ({err}).", SPLIT_ASSETS)
            continue

        with archive:
            infolist = archive.infolist()
            asset_infos = [info for info in infolist if info.filename == "asset.json"]
            # Skip unrelated .gzla belonging to a different app ID unless filename uses this app's prefix.
            doc = None
            doc_parse_error = None
            if len(asset_infos) == 1 and not asset_infos[0].is_dir() and asset_infos[0].file_size <= MAX_MANIFEST_BYTES:
                try:
                    raw_meta = archive.read(asset_infos[0]).decode("utf-8")
                    parsed = json.loads(raw_meta)
                    if isinstance(parsed, dict):
                        doc = parsed
                    else:
                        doc_parse_error = "has an asset.json that is not a JSON object"
                except (OSError, UnicodeDecodeError, ValueError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
                    doc_parse_error = "has an asset.json that is not valid UTF-8 JSON"
                if doc is not None and isinstance(app_id, str) and doc.get("id") not in (None, app_id) and not matches_app_prefix:
                    continue

            pack_errors = []

            def fail(msg):
                pack_errors.append(msg)
                report("error", "assets", f"{shown} {msg}.", SPLIT_ASSETS)

            sha256, compressed_size = file_sha256_and_size(path)
            if compressed_size > MAX_PACKAGE_BYTES:
                fail("is larger than 2 GiB, the limit for an asset pack")
            if zip_uses_zip64(path, infolist):
                fail("uses ZIP64, which is not supported")
            if len(infolist) > MAX_ENTRIES:
                fail(f"has more than {MAX_ENTRIES} files")

            names = {}
            landed = {}
            regular_entries = {}
            unpacked = 0
            for info in infolist:
                ename = info.filename
                shown_entry = json.dumps(ename[:120])
                prob = zip_path_problem(ename)
                if prob:
                    fail(f"has an unsafe path {shown_entry}: it {prob}")
                land = landing_name(ename)
                other = landed.get(land)
                if other is not None:
                    if other == ename:
                        fail(f"lists {shown_entry} twice")
                    else:
                        fail(f"has {shown_entry} and {json.dumps(other[:120])}, which extract to the same place")
                landed[land] = ename
                names[ename] = info
                if land == "manifest.json" or land.endswith("/manifest.json"):
                    fail(f"contains forbidden manifest.json at {shown_entry}")
                if land == ".gizlet" or land.startswith(".gizlet/"):
                    fail(f"writes to reserved .gizlet/ directory at {shown_entry}")
                if info.flag_bits & 1:
                    fail(f"has an encrypted file {shown_entry}")
                if info.compress_type not in (0, 8):
                    fail(f"uses compression method {info.compress_type} for {shown_entry}; only stored and deflate are allowed")
                unpacked += info.file_size
                if info.create_system == 3:
                    mode = info.external_attr >> 16
                    ftype = mode & S_IFMT
                    if ftype == S_IFLNK:
                        fail(f"has a symbolic link {shown_entry}")
                    elif ftype in SPECIAL_MODES:
                        fail(f"has {SPECIAL_MODES[ftype]} {shown_entry}")
                    if mode & 0o6000:
                        fail(f"has a setuid or setgid file {shown_entry}")
                if not ename.endswith("/"):
                    regular_entries[ename] = info
            if unpacked > MAX_UNPACKED:
                fail("unpacks to more than 4 GiB")

            # Validate root asset.json (Schema 1, strictly no version/target/tier).
            asset_name = None
            expected_mount = ""
            if not asset_infos or asset_infos[0].is_dir():
                fail("has no asset.json at its root")
            elif len(asset_infos) > 1:
                fail("lists asset.json twice")
            elif asset_infos[0].file_size > MAX_MANIFEST_BYTES:
                fail("has an asset.json larger than 64 KiB")
            elif doc_parse_error:
                fail(doc_parse_error)
            elif doc is not None:
                for forbidden in ("version", "target", "tier"):
                    if forbidden in doc:
                        fail(f"asset.json must not contain {forbidden}")
                extra = sorted(set(doc) - {"schema", "id", "name", "mount", "version", "target", "tier"})
                if extra:
                    fail(f"asset.json has unexpected field(s): {', '.join(extra)}")
                schema = doc.get("schema")
                if isinstance(schema, bool) or schema != 1:
                    fail(f"asset.json has schema {json.dumps(schema)}; only 1 is supported")
                if isinstance(app_id, str) and doc.get("id") != app_id:
                    fail(f"asset.json has id {json.dumps(doc.get('id'))}, gizlet.toml says {json.dumps(app_id)}")
                got_name = doc.get("name")
                if not (isinstance(got_name, str) and ASSET_PACK_NAME.fullmatch(got_name)):
                    fail(f"asset.json has invalid name {json.dumps(got_name)}")
                else:
                    asset_name = got_name
                    if declared_assets:
                        if asset_name not in declared_assets:
                            fail(f"asset.json names {json.dumps(asset_name)}, which is not declared in [[assets]]")
                        elif declared_assets[asset_name].get("download", True) is False:
                            fail(f"asset.json names {json.dumps(asset_name)}, which has download = false and must not be packed or uploaded as a .gzla")
                        else:
                            expected_mount = declared_assets[asset_name]["mount"]
                            expected_file = declared_assets[asset_name]["file"]
                            if expected_file and path.name != expected_file:
                                fail(f"should be named {expected_file} to match gizlet.toml")
                    else:
                        fail(f"asset.json names {json.dumps(asset_name)}, but gizlet.toml declares no [[assets]]")
                got_mount = doc.get("mount", "")
                if not is_asset_mount(got_mount):
                    fail(f"asset.json has invalid mount {json.dumps(got_mount)}")
                elif asset_name in declared_assets and got_mount != expected_mount:
                    fail(f"asset.json has mount {json.dumps(got_mount)}, gizlet.toml says {json.dumps(expected_mount)}")
                if asset_name in web_asset_names and compressed_size > MAX_WEB_PACKAGE:
                    fail("is larger than 512 MiB, the limit for a web asset pack")

            # Validate root CHECKSUMS format, exact 1:1 coverage, and digests.
            checksum_infos = [info for info in infolist if info.filename == "CHECKSUMS"]
            if not checksum_infos or checksum_infos[0].is_dir():
                fail("has no CHECKSUMS at its root")
            elif len(checksum_infos) > 1:
                fail("lists CHECKSUMS twice")
            elif checksum_infos[0].file_size > MAX_CHECKSUMS_BYTES:
                fail("has a CHECKSUMS larger than 4 MiB")
            elif not (checksum_infos[0].flag_bits & 1) and checksum_infos[0].compress_type in (0, 8):
                try:
                    checksums_text = archive.read(checksum_infos[0]).decode("utf-8")
                except (OSError, UnicodeDecodeError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
                    fail("has a CHECKSUMS that is not valid UTF-8")
                    checksums_text = None
                if checksums_text is not None:
                    seen_sums = {}
                    malformed = False
                    for raw_line in checksums_text.split("\n"):
                        if not raw_line or raw_line == "\r":
                            continue
                        m = CHECKSUM_LINE.match(raw_line)
                        if not m:
                            fail("has a malformed CHECKSUMS line")
                            malformed = True
                            break
                        digest, entry_path = m.group(1), m.group(2)
                        if entry_path in seen_sums:
                            fail(f"CHECKSUMS lists {json.dumps(entry_path[:120])} twice")
                            malformed = True
                            break
                        seen_sums[entry_path] = digest
                    if not malformed:
                        expected_files = set(regular_entries) - {"CHECKSUMS"}
                        for p in sorted(expected_files - set(seen_sums)):
                            fail(f"CHECKSUMS is missing {json.dumps(p[:120])}")
                            break
                        for p in sorted(set(seen_sums) - expected_files):
                            fail(f"CHECKSUMS lists missing file {json.dumps(p[:120])}")
                            break
                        if set(seen_sums) == expected_files:
                            for entry_path, want_digest in seen_sums.items():
                                info = regular_entries[entry_path]
                                if (info.flag_bits & 1) or info.compress_type not in (0, 8):
                                    continue
                                try:
                                    h = hashlib.sha256()
                                    with archive.open(info) as member:
                                        while chunk := member.read(1 << 20):
                                            h.update(chunk)
                                    if h.hexdigest() != want_digest:
                                        fail(f"CHECKSUMS digest for {json.dumps(entry_path[:120])} does not match archive bytes")
                                        break
                                except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
                                    fail(f"could not read {json.dumps(entry_path[:120])} to verify CHECKSUMS")
                                    break

            mounted = {}
            regular_paths = set()
            mount_str = expected_mount if asset_name in declared_assets else (doc.get("mount", "") if isinstance(doc, dict) and isinstance(doc.get("mount", ""), str) else "")
            prefix = f"{mount_str}/" if mount_str else ""
            for info in infolist:
                ename = info.filename
                if ename in ("asset.json", "CHECKSUMS"):
                    continue
                mounted_path = f"{prefix}{ename}"
                land = landing_name(mounted_path)
                if land in (".gizlet", "manifest.json") or land.startswith(".gizlet/"):
                    fail(f"mounts onto reserved path {json.dumps(mounted_path[:120])}")
                    continue
                is_dir = ename.endswith("/")
                mounted[land] = (mounted_path, is_dir)
                if not is_dir:
                    if info.create_system == 3:
                        ftype = (info.external_attr >> 16) & S_IFMT
                        if ftype in (0, S_IFREG):
                            regular_paths.add(mounted_path)
                    else:
                        regular_paths.add(mounted_path)

            if asset_name:
                summary = {
                    "file": path.name,
                    "shown": shown,
                    "name": asset_name,
                    "mount": mount_str,
                    "size": compressed_size,
                    "sha256": sha256,
                    "entries": len(infolist),
                    "unpacked": unpacked,
                    "mounted": mounted,
                    "regular_paths": regular_paths,
                    "valid": not pack_errors,
                }
                canonical_file = declared_assets.get(asset_name, {}).get("file")
                if asset_name not in checked or path.name == canonical_file:
                    checked[asset_name] = summary

    return checked


def newest_manifests(root, spec):
    """The manifest.json of the newest `dist/*.gzl` of each target and tier, as gizlet-publish.py upload picks them."""
    newest = {}
    for path in sorted((root / "dist").glob("*.gzl")):
        try:
            with zipfile.ZipFile(path) as archive:
                manifest = json.loads(archive.read("manifest.json"))
        except (OSError, KeyError, ValueError, zipfile.BadZipFile):
            continue
        if not isinstance(manifest, dict) or manifest.get("id") != spec.get("id"):
            continue
        pair = (str(manifest.get("target")), str(manifest.get("tier")))
        modified = path.stat().st_mtime
        if pair not in newest or modified > newest[pair][0]:
            newest[pair] = (modified, path, manifest)
    return [(pair, path, manifest) for pair, (_, path, manifest) in sorted(newest.items(), key=lambda item: item[1][1].name)]


def check_permissions(root, spec):
    """`permissions` as the Store and Gizlet OS read them, in gizlet.toml and every built package."""
    kind = spec.get("kind", "app")
    declared = spec.get("permissions", [])
    valid = True
    if "permissions" in spec:
        if kind != "app":
            report("error", "permissions", f"permissions are for apps; a {kind} cannot ask for them, so remove it.", PERMISSIONS_DOC)
            valid = False
        elif not isinstance(declared, list):
            report("error", "permissions", 'permissions must be a list, such as permissions = ["apps.read", "apps.launch"].', PERMISSIONS_DOC)
            valid = False
        else:
            for index, value in enumerate(declared):
                if value not in PERMISSIONS:
                    report("error", "permissions", f"permissions[{index}] must be one of {', '.join(PERMISSIONS)}.", PERMISSIONS_DOC)
                    valid = False
                elif value in declared[:index]:
                    report("error", "permissions", f'permissions[{index}] "{value}" is listed twice.', PERMISSIONS_DOC)
                    valid = False
    # gizlet.io refuses a launcher (the subcategory, or a legacy tag for it) that cannot be a home
    # screen, since the Launchers shelf in Explore and on the handheld lists only home screens.
    classes = spec.get("subcategories") if "subcategories" in spec else spec.get("tags")
    launcher = isinstance(classes, list) and any(isinstance(c, str) and c.lower() in LAUNCHER_TAGS for c in classes)
    if kind == "app" and launcher and valid:
        if not {"apps.read", "apps.launch"} & set(declared):
            report("error", "permissions", 'the "launcher" subcategory needs "apps.read" (to list the apps) or "apps.launch" (to start them) in permissions; without either, no profile can choose it as its home screen and gizlet.io refuses the release. Add them, or drop the subcategory if the app is not a home screen.', LAUNCHERS)
    if not valid:
        return
    want = sorted(declared)
    for _, path, manifest in newest_manifests(root, spec):
        shown = path.relative_to(root).as_posix()
        built = manifest["permissions"] if "permissions" in manifest else []
        if not isinstance(built, list) or any(not isinstance(value, str) for value in built):
            report("error", "permissions", f"{shown} has permissions {json.dumps(built)} in its manifest.json, but gizlet.toml says {json.dumps(declared)}; copy permissions from gizlet.toml into manifest.json when packaging, then package again.", PERMISSIONS_DOC)
        elif len(set(built)) != len(built):
            report("error", "permissions", f"{shown} lists a permission twice in its manifest.json, which Gizlet OS refuses to install; package again.", PERMISSIONS_DOC)
        elif sorted(built) != want:
            report("error", "permissions", f"{shown} has permissions {json.dumps(sorted(built))} in its manifest.json, but gizlet.toml says {json.dumps(want)}, so the Store fails the release; copy permissions from gizlet.toml into manifest.json when packaging, then package again.", PERMISSIONS_DOC)


def check_background(root, spec, declared_assets=None):
    """`background` as the Store reads it, plus built `dist/*.gzl` and `dist/*.gzla` Schema 3/4 checks."""
    declared_assets = declared_assets or {}
    kind = spec.get("kind", "app")
    declared = spec.get("background", [])
    background_valid = True
    if "background" in spec:
        if kind == "service":
            report("error", "background", "background is for apps; a service already runs in the background, so remove it.", BACKGROUND)
            background_valid = False
        elif kind == "runtime":
            report("error", "background", "background is for apps; a runtime cannot declare it, so remove it.", RUNTIMES)
            background_valid = False
        elif not isinstance(declared, list):
            report("error", "background", 'background must be a list, such as background = ["audio"].', BACKGROUND)
            background_valid = False
        else:
            for index, value in enumerate(declared):
                if value not in BACKGROUNDS:
                    report("error", "background", f"background[{index}] must be one of {', '.join(BACKGROUNDS)}.", BACKGROUND)
                    background_valid = False
                elif value in declared[:index]:
                    report("error", "background", f'background[{index}] "{value}" is listed twice.', BACKGROUND)
                    background_valid = False

    checked_packs = check_dist_asset_packs(root, spec, declared_assets)

    packages_by_pair = {}
    if isinstance(spec.get("packages"), list):
        for package in spec["packages"]:
            if isinstance(package, dict):
                packages_by_pair[(str(package.get("target")), str(package.get("tier")))] = package
    for pair, path, manifest in newest_manifests(root, spec):
        shown = path.relative_to(root).as_posix()
        if background_valid:
            built = manifest["background"] if "background" in manifest else []
            if built != declared:
                report("error", "background", f"{shown} has background {json.dumps(built)} in its manifest.json, but gizlet.toml says {json.dumps(declared)}, so the Store fails the release; copy background from gizlet.toml into manifest.json when packaging, then package again.", BACKGROUND)
        pkg_spec = packages_by_pair.get(pair)
        if not pkg_spec:
            continue
        raw_pkg_assets = pkg_spec.get("assets")
        pkg_asset_names = [a for a in raw_pkg_assets if isinstance(a, str) and a in declared_assets] if isinstance(raw_pkg_assets, list) else []
        pkg_decl_assets = [declared_assets[n] for n in pkg_asset_names]
        expected_assets_schema = (
            (5 if any(asset_detect.asset_uses_schema5(a) for a in pkg_decl_assets) else 4)
            if pkg_decl_assets
            else None
        )
        needs_schema3 = (
            kind == "runtime"
            or "platform" in spec
            or any(key in pkg_spec for key in ("runner", "runtimes", "args", "payload", "mount_names"))
        )
        schema = manifest.get("schema", 1)
        schema_is_int = isinstance(schema, int) and not isinstance(schema, bool)
        if expected_assets_schema in (4, 5):
            if not schema_is_int or schema != expected_assets_schema:
                report(
                    "error",
                    "schema",
                    f"{shown} has schema {json.dumps(schema)} in manifest.json, but packages with [[assets]] must use schema {expected_assets_schema}.",
                    SPLIT_ASSETS,
                )
            if manifest.get("kind") != kind:
                report("error", "schema", f"{shown} has kind {json.dumps(manifest.get('kind'))} in manifest.json, but gizlet.toml says {json.dumps(kind)}.", SPLIT_ASSETS)
            manifest_assets = manifest.get("assets")
            if not isinstance(manifest_assets, list):
                report("error", "assets", f"{shown} manifest.json schema {expected_assets_schema} must list assets matching gizlet.toml.", SPLIT_ASSETS)
            elif len(manifest_assets) != len(pkg_asset_names):
                report("error", "assets", f"{shown} manifest.json lists {len(manifest_assets)} asset(s), but gizlet.toml says {len(pkg_asset_names)}.", SPLIT_ASSETS)
            else:
                allowed_asset_keys = SCHEMA5_MANIFEST_ASSET_FIELDS if expected_assets_schema == 5 else {"name", "mount", "size", "sha256"}
                for idx, exp_name in enumerate(pkg_asset_names):
                    got = manifest_assets[idx]
                    exp_decl = declared_assets[exp_name]
                    if not isinstance(got, dict):
                        report("error", "assets", f"{shown} manifest.json assets[{idx}] must be an object.", SPLIT_ASSETS)
                        continue
                    extra = sorted(set(got) - allowed_asset_keys)
                    if extra:
                        report("error", "assets", f"{shown} manifest.json assets[{idx}] has unexpected field(s): {', '.join(extra)}.", SPLIT_ASSETS)
                    got_mount = got.get("mount", "")
                    if expected_assets_schema == 4:
                        got_size = got.get("size")
                        got_sha = got.get("sha256")
                        if got.get("name") != exp_name or got_mount != exp_decl["mount"]:
                            report(
                                "error",
                                "assets",
                                f"{shown} manifest.json assets[{idx}] ({json.dumps({'name': got.get('name'), 'mount': got_mount})}) does not match gizlet.toml ({json.dumps({'name': exp_name, 'mount': exp_decl['mount']})}).",
                                SPLIT_ASSETS,
                            )
                        if isinstance(got_size, bool) or not isinstance(got_size, int) or got_size < 1:
                            report("error", "assets", f"{shown} manifest.json assets[{idx}].size must be a positive integer.", SPLIT_ASSETS)
                        if not (isinstance(got_sha, str) and SHA256_RE.fullmatch(got_sha)):
                            report("error", "assets", f"{shown} manifest.json assets[{idx}].sha256 must be 64 lowercase hex digits.", SPLIT_ASSETS)
                        pack = checked_packs.get(exp_name)
                        if pack is None:
                            report("error", "assets", f'{shown} references asset pack "{exp_name}", but dist/{exp_decl["file"]} is missing; build it with pack-assets.', SPLIT_ASSETS)
                        elif got_size != pack["size"] or got_sha != pack["sha256"]:
                            report(
                                "error",
                                "assets",
                                f'{shown} manifest.json assets[{idx}] ("{exp_name}") size/sha256 does not match {pack["shown"]}.',
                                SPLIT_ASSETS,
                            )
                    else:
                        exp_kind = exp_decl.get("kind", "dir")
                        exp_download = exp_decl.get("download", True)
                        exp_required = exp_decl.get("required", True)
                        exp_title = exp_decl.get("title")
                        exp_titles = exp_decl.get("titles") or {}
                        exp_detect = exp_decl.get("detect") or []

                        got_kind = got.get("kind", "dir")
                        got_download = got.get("download", True)
                        got_required = got.get("required", True)
                        got_title = got.get("title")
                        got_titles = got.get("titles", {})
                        got_detect = got.get("detect")

                        if not exp_download and ("size" in got or "sha256" in got):
                            report(
                                "error",
                                "assets",
                                f'{shown} manifest.json assets[{idx}] ("{exp_name}") has download = false and must not include size or sha256.',
                                SPLIT_ASSETS,
                            )
                        if got_kind == "file" and got_download is True:
                            report(
                                "error",
                                "assets",
                                f'{shown} manifest.json assets[{idx}] ("{exp_name}") has kind = "file", which requires download = false.',
                                SPLIT_ASSETS,
                            )

                        titles_match = isinstance(got_titles, dict) and asset_detect.canonical_json(got_titles) == asset_detect.canonical_json(exp_titles)
                        detect_match = asset_detect.canonical_json(asset_detect.normalize_detect_rules(got_detect)) == asset_detect.canonical_json(asset_detect.normalize_detect_rules(exp_detect))
                        if (
                            got.get("name") != exp_name
                            or got_mount != exp_decl["mount"]
                            or got_kind != exp_kind
                            or not isinstance(got_download, bool)
                            or got_download != exp_download
                            or not isinstance(got_required, bool)
                            or got_required != exp_required
                            or got_title != exp_title
                            or not titles_match
                            or not detect_match
                        ):
                            report(
                                "error",
                                "assets",
                                f'{shown} manifest.json assets[{idx}] ({json.dumps(got.get("name"))}) does not match gizlet.toml slot "{exp_name}".',
                                SPLIT_ASSETS,
                            )

                        if exp_download:
                            got_size = got.get("size")
                            got_sha = got.get("sha256")
                            if isinstance(got_size, bool) or not isinstance(got_size, int) or got_size < 1:
                                report("error", "assets", f"{shown} manifest.json assets[{idx}].size must be a positive integer.", SPLIT_ASSETS)
                            if not (isinstance(got_sha, str) and SHA256_RE.fullmatch(got_sha)):
                                report("error", "assets", f"{shown} manifest.json assets[{idx}].sha256 must be 64 lowercase hex digits.", SPLIT_ASSETS)
                            pack = checked_packs.get(exp_name)
                            if pack is None:
                                report("error", "assets", f'{shown} references asset pack "{exp_name}", but dist/{exp_decl["file"]} is missing; build it with pack-assets.', SPLIT_ASSETS)
                            elif got_size != pack["size"] or got_sha != pack["sha256"]:
                                report(
                                    "error",
                                    "assets",
                                    f'{shown} manifest.json assets[{idx}] ("{exp_name}") size/sha256 does not match {pack["shown"]}.',
                                    SPLIT_ASSETS,
                                )
        else:
            if schema_is_int and schema in (4, 5):
                report("error", "schema", f"{shown} has schema {schema} in manifest.json, which requires non-empty assets declared in gizlet.toml.", SPLIT_ASSETS)
            if "assets" in manifest and not (isinstance(manifest["assets"], list) and len(manifest["assets"]) == 0):
                report("error", "assets", f"{shown} lists assets in manifest.json, but gizlet.toml declares none for this package.", SPLIT_ASSETS)
            if needs_schema3:
                if not schema_is_int or schema != 3:
                    report("error", "schema", f"{shown} has schema {json.dumps(schema)} in manifest.json, but its Schema 3 fields require schema 3.", RUNTIMES)
                if manifest.get("kind") != kind:
                    report("error", "schema", f"{shown} has kind {json.dumps(manifest.get('kind'))} in manifest.json, but gizlet.toml says {json.dumps(kind)}.", RUNTIMES)
            elif schema_is_int and schema == 3 and manifest.get("kind") != kind:
                report("error", "schema", f"{shown} has schema 3 and kind {json.dumps(manifest.get('kind'))} in manifest.json, but gizlet.toml says {json.dumps(kind)}.", RUNTIMES)
        for field in ("platform",):
            if manifest.get(field) != spec.get(field):
                report("error", "schema", f"{shown} has {field} {json.dumps(manifest.get(field))} in manifest.json, but gizlet.toml says {json.dumps(spec.get(field))}.", RUNTIMES)
        for field in ("rootfs", "runner", "payload"):
            if manifest.get(field) != pkg_spec.get(field):
                report("error", "schema", f"{shown} has {field} {json.dumps(manifest.get(field))} in manifest.json, but gizlet.toml says {json.dumps(pkg_spec.get(field))}.", RUNTIMES)
        if (manifest.get("entry") or None) != (pkg_spec.get("entry") or None):
            report("error", "schema", f"{shown} has entry {json.dumps(manifest.get('entry'))} in manifest.json, but gizlet.toml says {json.dumps(pkg_spec.get('entry'))}.", RUNTIMES)
        for field, dedup in (("runtimes", True), ("args", False), ("mount_names", True)):
            have = manifest.get(field)
            want = pkg_spec.get(field)
            have_norm = (dedup_list(have) if dedup else list(have)) if isinstance(have, list) else ([] if have is None else have)
            want_norm = (dedup_list(want) if dedup else list(want)) if isinstance(want, list) else []
            if have_norm != want_norm:
                report("error", "schema", f"{shown} has {field} {json.dumps(have_norm)} in manifest.json, but gizlet.toml says {json.dumps(want_norm)}.", RUNTIMES)
        try:
            with zipfile.ZipFile(path) as archive:
                infolist = archive.infolist()
                names = {info.filename for info in infolist}
                gzl_unpacked = sum(info.file_size for info in infolist)
                gzl_compressed = path.stat().st_size
                pkg_packs = [
                    checked_packs[n]
                    for n in pkg_asset_names
                    if n in checked_packs and declared_assets[n].get("download", True) is not False
                ]
                local_only_assets = [a for a in pkg_decl_assets if a.get("download", True) is False]
                asset_regular_paths = set()
                if pkg_packs or local_only_assets:
                    if pkg_packs:
                        total_entries = len(infolist) + sum(p["entries"] for p in pkg_packs)
                        if total_entries > MAX_ENTRIES:
                            report("error", "assets", f"{shown} together with its asset packs has more than {MAX_ENTRIES} files.", SPLIT_ASSETS)
                        total_unpacked = gzl_unpacked + sum(p["unpacked"] for p in pkg_packs)
                        if total_unpacked > MAX_UNPACKED:
                            report("error", "assets", f"{shown} together with its asset packs unpacks to more than 4 GiB.", SPLIT_ASSETS)
                        if pair[0] == WEB_TARGET:
                            total_compressed = gzl_compressed + sum(p["size"] for p in pkg_packs)
                            if total_compressed > MAX_WEB_PACKAGE:
                                report("error", "assets", f"{shown} together with its asset packs is larger than 512 MiB, the limit for a web package.", SPLIT_ASSETS)
                            if total_unpacked > MAX_WEB_PACKAGE:
                                report("error", "assets", f"{shown} together with its asset packs unpacks to more than 512 MiB, the limit for a web package.", SPLIT_ASSETS)
                    elif pair[0] == WEB_TARGET:
                        if gzl_compressed > MAX_WEB_PACKAGE:
                            report("error", "packages", f"{shown} is larger than 512 MiB, the limit for a web package.", WEB)
                        if gzl_unpacked > MAX_WEB_PACKAGE:
                            report("error", "packages", f"{shown} unpacks to more than 512 MiB, the limit for a web package.", WEB)

                    occupied = {}
                    occupied_ancestors = set()
                    for info in infolist:
                        land = landing_name(info.filename)
                        occupied[land] = (info.filename, info.filename.endswith("/"), shown)
                        add_ancestors(land, occupied_ancestors)
                    for pack in pkg_packs:
                        asset_regular_paths.update(pack["regular_paths"])
                        for land, (mounted_path, is_dir) in pack["mounted"].items():
                            hit = occupied.get(land)
                            if hit and not (hit[1] and is_dir):
                                report("error", "assets", f"{shown} path {json.dumps(mounted_path[:120])} from {pack['shown']} collides with {hit[2]}.", SPLIT_ASSETS)
                                continue
                            anc_hit = ancestor_file_collision(land, occupied)
                            if anc_hit:
                                report("error", "assets", f"{shown} path {json.dumps(mounted_path[:120])} from {pack['shown']} collides with file {json.dumps(anc_hit[0][:120])} from {anc_hit[2]}.", SPLIT_ASSETS)
                                continue
                            if not is_dir and land in occupied_ancestors:
                                report("error", "assets", f"{shown} file {json.dumps(mounted_path[:120])} from {pack['shown']} collides with a directory at the same path.", SPLIT_ASSETS)
                                continue
                            if not hit or not is_dir:
                                occupied[land] = (mounted_path, is_dir, pack["shown"])
                            add_ancestors(land, occupied_ancestors)
                    for local_slot in local_only_assets:
                        lmount = local_slot["mount"]
                        if not lmount:
                            continue
                        land = landing_name(lmount)
                        hit = occupied.get(land)
                        if hit:
                            report(
                                "error",
                                "assets",
                                f'{shown} local asset slot "{local_slot["name"]}" mount {json.dumps(lmount)} collides with {json.dumps(hit[0][:120])} from {hit[2]}.',
                                SPLIT_ASSETS,
                            )
                            continue
                        anc_hit = ancestor_file_collision(land, occupied)
                        if anc_hit:
                            report(
                                "error",
                                "assets",
                                f'{shown} local asset slot "{local_slot["name"]}" mount {json.dumps(lmount)} collides with file {json.dumps(anc_hit[0][:120])} from {anc_hit[2]}.',
                                SPLIT_ASSETS,
                            )
                            continue
                        if land in occupied_ancestors:
                            report(
                                "error",
                                "assets",
                                f'{shown} local asset slot "{local_slot["name"]}" mount {json.dumps(lmount)} collides with entries under the same path.',
                                SPLIT_ASSETS,
                            )
                            continue
                        occupied[land] = (lmount, local_slot.get("kind", "dir") == "dir", f"local asset {local_slot['name']}")
                        add_ancestors(land, occupied_ancestors)
                elif pair[0] == WEB_TARGET:
                    if gzl_compressed > MAX_WEB_PACKAGE:
                        report("error", "packages", f"{shown} is larger than 512 MiB, the limit for a web package.", WEB)
                    if gzl_unpacked > MAX_WEB_PACKAGE:
                        report("error", "packages", f"{shown} unpacks to more than 512 MiB, the limit for a web package.", WEB)

                for sqfs_field in ("rootfs", "payload"):
                    sqfs_path = pkg_spec.get(sqfs_field)
                    if not canonical(sqfs_path):
                        continue
                    if sqfs_path not in names:
                        report("error", sqfs_field, f"{shown} is missing {sqfs_field} file {json.dumps(sqfs_path)}.", RUNTIMES)
                    else:
                        with archive.open(sqfs_path) as member:
                            if member.read(4) != SQUASHFS_MAGIC:
                                report("error", sqfs_field, f"{shown} {sqfs_field} {json.dumps(sqfs_path)} is not a SquashFS image (missing hsqs magic).", RUNTIMES)
                if kind == "app" and pkg_spec.get("runner") and not pkg_spec.get("payload"):
                    entry_path = pkg_spec.get("entry")
                    if (
                        canonical(entry_path)
                        and entry_path not in names
                        and entry_path not in asset_regular_paths
                        and not asset_detect.entry_in_local_asset(entry_path, pkg_decl_assets)
                    ):
                        report("error", "entry", f"{shown} is missing entry file {json.dumps(entry_path)}.", RUNTIMES)
                elif expected_assets_schema in (4, 5):
                    entry_path = pkg_spec.get("entry")
                    if canonical(entry_path) and entry_path not in names:
                        report("error", "entry", f"{shown} is missing entry file {json.dumps(entry_path)} (native executables and web HTML entry files must live in the .gzl, not in a .gzla).", SPLIT_ASSETS)
                    settings_path = pkg_spec.get("settings")
                    if canonical(settings_path) and settings_path not in names:
                        report("error", "settings", f"{shown} is missing settings file {json.dumps(settings_path)} (service settings must live in the .gzl, not in a .gzla).", SPLIT_ASSETS)
        except (OSError, KeyError, zipfile.BadZipFile):
            pass


def check_manifest(root):
    path = root / "gizlet.toml"
    if not path.is_file():
        report("error", "gizlet-toml", "gizlet.toml is missing from the project root.", SPEC)
        return
    try:
        spec = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        report("error", "gizlet-toml", f"gizlet.toml does not parse: {error}.", SPEC)
        return
    if not (isinstance(spec.get("id"), str) and ID.fullmatch(spec["id"])):
        report("error", "id", "gizlet.toml needs a lowercase reverse-DNS id.", SPEC)
    name = spec.get("name")
    if not (isinstance(name, str) and 0 < len(name) <= 80):
        report("error", "name", "gizlet.toml needs a name of at most 80 characters.", SPEC)
    hosted = spec.get("hosted")
    if hosted is not None and not (isinstance(hosted, str) and HOSTED.fullmatch(hosted) and hosted.rsplit("/", 1)[1] not in (".", "..")):
        report("error", "hosted", "hosted must be gizlet.io/<owner>/<slug> in lower case, such as gizlet.io/idy/rocket-snail, as gizlet-publish.py create writes it.", RELEASE_LOCAL)
    channels = HOSTED_VERSIONS if hosted is not None else CHANNELS
    adds = "Each upload gets -dev.N from gizlet.io" if hosted is not None else "CI adds -dev.N to development releases"
    version = spec.get("version")
    if not (isinstance(version, str) and VERSION.fullmatch(version)):
        report("error", "version", "gizlet.toml needs a version that starts with a digit, such as 0.1.0.", SPEC)
    elif "-" in version or "+" in version:
        report("error", "version", f"version {version} has a suffix; keep it plain, such as 0.1.0. {adds}.", channels)
    elif not PLAIN_VERSION.fullmatch(version):
        report("error", "version", f"version {version} must be digits, letters and dots of at most 48 characters.", channels)
    if "runtime" in spec and (isinstance(spec["runtime"], bool) or spec["runtime"] != 1):
        report("error", "runtime", "runtime must be 1.", SPEC)
    kind = spec.get("kind", "app")
    declared_assets = check_declared_assets(spec, kind)
    check_packages(spec.get("packages"), kind, declared_assets)
    check_platforms(spec)
    check_desktop_input(root, spec)
    check_classification(spec)
    screenshots = spec.get("screenshots", [])
    screenshots = screenshots if isinstance(screenshots, list) else []
    check_listing(spec, screenshots)
    files = [spec[key] for key in ("icon", "cover", "pattern") if key in spec] + screenshots
    about = spec.get("about", {})
    for language, page in (about.items() if isinstance(about, dict) else []):
        if not str(page).lower().endswith(".md"):
            report("error", "about", f"about.{language} must name a Markdown file.", SPEC)
        files.append(page)
    for file in files:
        if not (canonical(file) and (root / file).is_file()):
            report("error", "files", f"gizlet.toml names {file}, which is not a file in the repository.", SPEC)
    check_art(root, spec, screenshots)
    check_controls(spec.get("controls"), kind == "app")
    check_background(root, spec, declared_assets)
    check_permissions(root, spec)
    return spec


def check_commands(root, kind="app"):
    dev = root / "scripts" / "dev.sh"
    required = RUNTIME_COMMANDS if kind == "runtime" else COMMANDS
    if not dev.is_file():
        report("error", "dev-sh", "scripts/dev.sh is missing.", DEVELOPMENT)
    else:
        mode = git(root, "ls-files", "--stage", "--", "scripts/dev.sh").stdout
        if not os.access(dev, os.X_OK) or mode.startswith("100644"):
            report("error", "dev-sh", "scripts/dev.sh is not executable in the working tree or in Git.", DEVELOPMENT)
        text = dev.read_text(encoding="utf-8")
        missing = [command for command in required if not re.search(rf"\b{command}\b", text)]
        if missing:
            report("error", "dev-sh", f"scripts/dev.sh does not handle: {', '.join(missing)}.", DEVELOPMENT)
    for manifest, lockfile in LOCKFILES.items():
        if (root / manifest).is_file() and (not (root / lockfile).is_file() or ignored(root, lockfile)):
            report("error", "lockfile", f"{manifest} needs a committed {lockfile}.", DEVELOPMENT)


def top_level(text, key):
    """The lines of a top-level YAML block such as `on:`, without the key line."""
    match = re.search(rf"^{key}:[^\n]*\n((?:(?:[ \t]+[^\n]*|[ \t]*)\n?)*)", text, re.M)
    return match.group(1) if match else ""


def jobs(text):
    """Maps each job id under `jobs:` to its text."""
    body = top_level(text, "jobs")
    parts = re.split(r"^  ([A-Za-z0-9_-]+):[ \t]*(?:#.*)?$", body, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def push_filters(text):
    trigger = top_level(text, "on") or top_level(text, '"on"') or top_level(text, "'on'")
    push = re.search(r"^([ \t]+)push:[^\n]*\n((?:\1[ \t]+[^\n]*\n?|[ \t]*\n)*)", trigger, re.M)
    return bool(push and re.search(r"^\s+paths(-ignore)?:", push.group(2), re.M))


def check_hosted_ci(top, texts, hosted):
    """A hosted gizlet publishes from gizlet.io; a bound repository may upload builds through hosted-build.yml."""
    publishing = [workflow.relative_to(top).as_posix() for workflow, text in texts.items() if STORE_CHANNELS in text]
    if publishing:
        report("error", "ci", f"gizlet.toml has hosted = \"{hosted}\", but {', '.join(publishing)} publishes through store-channels.yml; a gizlet takes one route, so remove hosted or replace the release job with hosted-build.yml.", RELEASE)
    for workflow, text in texts.items():
        if HOSTED_BUILD not in text:
            continue
        name = workflow.relative_to(top).as_posix()
        if "id-token: write" not in text:
            report("error", "ci", f"{name} does not grant id-token: write for the hosted build upload.", RELEASE_LOCAL)
        if HOSTED_BUILD + "latest" not in text:
            report("warn", "ci", f"{name} pins hosted-build.yml instead of using @latest.", RELEASE_LOCAL)


def check_ci(top, hosted=None):
    workflows = sorted((top / ".github" / "workflows").glob("*.y*ml"))
    texts = {workflow: workflow.read_text(encoding="utf-8") for workflow in workflows}
    ci_script = top / "scripts" / "ci.sh"
    ci_sh_packages = ci_script.is_file() and bool(
        re.search(r"dev\.sh[\"']?\s+(package|all)\b", ci_script.read_text(encoding="utf-8", errors="replace"))
    )
    for workflow, text in texts.items():
        if STORE_RELEASE in text:
            report("error", "ci", f"{workflow.relative_to(top).as_posix()} publishes through store-release.yml; move it to release channels.", MOVE)
    if hosted is not None:
        check_hosted_ci(top, texts, hosted)
        return
    for workflow, text in texts.items():
        if HOSTED_BUILD in text:
            report("error", "ci", f"{workflow.relative_to(top).as_posix()} uploads through hosted-build.yml, but gizlet.toml has no hosted key.", RELEASE_LOCAL)
    if not any(
        PULL_REQUESTS.search(text) and ("dev.sh package" in text or (ci_sh_packages and "scripts/ci.sh" in text))
        for text in texts.values()
    ):
        report("warn", "ci", "No workflow packages pull requests with ./scripts/dev.sh package.", MIGRATION)
    publishing = [workflow for workflow, text in texts.items() if STORE_CHANNELS in text]
    if not publishing:
        report("error", "ci", "No workflow publishes through gizlet/.github's store-channels.yml, and gizlet.toml has no hosted key; choose the release route.", RELEASE)
        return
    if len(publishing) > 1:
        names = ", ".join(workflow.name for workflow in publishing)
        report("error", "ci", f"More than one workflow publishes to the Store: {names}.", MIGRATION)
    building = list(publishing)
    for workflow in publishing:
        for path in LOCAL_WORKFLOW.findall(texts[workflow]):
            called = top / path
            if called in texts and called not in building:
                building.append(called)
    for workflow in publishing:
        text = texts[workflow]
        name = workflow.relative_to(top).as_posix()
        if "id-token: write" not in text:
            report("error", "ci", f"{name} does not grant id-token: write for the Store release.", RELEASE_GITHUB)
        if STORE_CHANNELS + "latest" not in text:
            report("warn", "ci", f"{name} pins store-channels.yml instead of using @latest.", RELEASE_GITHUB)
        if "dev.sh" not in text and not (ci_sh_packages and "scripts/ci.sh" in text):
            report("warn", "ci", f"{name} does not build through scripts/dev.sh.", MIGRATION)
        if push_filters(text):
            report("error", "ci", f"{name} sets paths or paths-ignore on push; every push to main publishes a development release.", MOVE)
        concurrency = top_level(text, "concurrency")
        if not re.search(r"cancel-in-progress:\s*true", concurrency):
            report("warn", "ci", f"{name} has no workflow-level concurrency with cancel-in-progress: true, so an older run on main can still publish.", MOVE)
        elif "issue_comment" in text and "github.ref" in concurrency and "run_id" not in concurrency:
            report("warn", "ci", f"{name} runs for pull-request comments in main's concurrency group, so a comment cancels the release on main.", MOVE)
    for workflow in building:
        name = workflow.relative_to(top).as_posix()
        for job, body in jobs(texts[workflow]).items():
            packages_in_job = PACKAGING.search(body) or (ci_sh_packages and "scripts/ci.sh" in body)
            if packages_in_job and VERSION_ACTION not in body:
                report("error", "ci", f"Job {job} in {name} builds packages without first running the version action.", MOVE)
            elif VERSION_ACTION in body and VERSION_ACTION + "latest" not in body:
                report("warn", "ci", f"Job {job} in {name} pins the version action instead of using @latest.", RELEASE_GITHUB)


def check_assets(root):
    assets = root / "assets"
    records = [root / "ASSETS.md", *assets.rglob("ASSETS.md"), *assets.rglob("CREDITS.md")] if assets.is_dir() else []
    if assets.is_dir() and not any(record.is_file() for record in records):
        report("warn", "assets", "assets/ has no ASSETS.md recording each third-party asset's source and license.", ASSETS)


def run_test_detect(root, scan_path, *, slot_names=None, max_depth=asset_detect.MAX_SCAN_DEPTH, as_json=False):
    toml_path = root / "gizlet.toml"
    if not toml_path.is_file():
        print(f"error: gizlet.toml is missing from {root}.", file=sys.stderr)
        return 1
    try:
        spec = tomllib.loads(toml_path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        print(f"error: gizlet.toml does not parse: {error}.", file=sys.stderr)
        return 1
    kind = spec.get("kind", "app")
    declared, errors = asset_detect.validate_declared_assets(spec, kind)
    if errors:
        for msg in errors:
            print(f"error: {msg}", file=sys.stderr)
        return 1
    if slot_names:
        selected = []
        for sname in slot_names:
            if sname not in declared:
                print(f"error: asset slot {sname!r} is not declared in [[assets]] in {toml_path}.", file=sys.stderr)
                return 1
            if not declared[sname].get("detect"):
                print(f"error: asset slot {sname!r} has no [[assets.detect]] rules.", file=sys.stderr)
                return 1
            if declared[sname] not in selected:
                selected.append(declared[sname])
    else:
        selected = [slot for slot in declared.values() if slot.get("detect")]
    if not selected:
        print(f"error: {toml_path} declares no [[assets.detect]] rules to test.", file=sys.stderr)
        return 1
    try:
        result = asset_detect.scan_detect_rules(selected, Path(scan_path), max_depth=max_depth)
    except (FileNotFoundError, ValueError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    if as_json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(asset_detect.format_detect_report(result))
    return 0 if all(slot["matches"] for slot in result["slots"]) else 1


def build_arg_parser():
    p = argparse.ArgumentParser(
        prog="check-project.py",
        description="Check a Gizlet project against gizlet-dev conventions, or test [[assets.detect]] rules locally.",
    )
    p.add_argument("project_dir", nargs="?", default=".", help="project directory containing gizlet.toml (default: .)")
    p.add_argument("--test-detect", metavar="SCAN_PATH", help="test [[assets.detect]] rules against a local directory, file, or .zip archive")
    p.add_argument("--slot", action="append", metavar="NAME", help="limit --test-detect to the named [[assets]] slot (repeatable)")
    p.add_argument("--max-depth", type=int, default=asset_detect.MAX_SCAN_DEPTH, metavar="N", help=f"maximum directory scan depth for --test-detect (default: {asset_detect.MAX_SCAN_DEPTH})")
    p.add_argument("--json", action="store_true", help="print --test-detect results as JSON")
    return p


def main(argv=None):
    findings.clear()
    args = build_arg_parser().parse_args(argv)
    root = Path(args.project_dir).resolve()
    if not root.is_dir():
        sys.exit(f"{root} is not a directory.")
    if args.test_detect is not None:
        if args.max_depth < 0:
            sys.exit("--max-depth must be non-negative.")
        return run_test_detect(
            root,
            args.test_detect,
            slot_names=args.slot,
            max_depth=args.max_depth,
            as_json=args.json,
        )
    toplevel = git(root, "rev-parse", "--show-toplevel")
    if toplevel.returncode:
        report("error", "git", "The project is not in a Git repository.", SETUP)
    top = Path(toplevel.stdout.strip()) if toplevel.returncode == 0 else root
    check_files(root)
    spec = check_manifest(root)
    check_commands(root, spec.get("kind", "app") if spec else "app")
    check_ci(top, spec.get("hosted") if spec else None)
    check_assets(root)
    findings.sort(key=lambda finding: finding[0] != "error")
    for level, rule, message in findings:
        print(f"{level:5}  {rule:11}  {message}")
    errors = sum(level == "error" for level, _, _ in findings)
    print(f"{errors} error(s), {len(findings) - errors} warning(s) in {root}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
