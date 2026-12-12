#!/usr/bin/env python3
"""Check a Gizlet project against the gizlet-dev conventions.

Usage: check-project.py [PROJECT_DIR]

Prints one line per finding with the guide that defines the rule, relative to
the gizlet-dev skill directory, then a summary. Exits 1 when it finds an error.
"""

import json
import os
import re
import struct
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("check-project.py needs Python 3.11 or newer for tomllib.")

import tomllib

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
RUNTIMES = "references/runtimes.md"
SPEC = "https://github.com/gizlet/gizlet/blob/main/docs/gizlet-toml.md"

ID = re.compile(r"[a-z0-9_-]+(\.[a-z0-9_-]+)+")
VERSION = re.compile(r"[0-9][0-9A-Za-z.+-]{0,63}")
PLAIN_VERSION = re.compile(r"[0-9][0-9A-Za-z.]{0,47}")
TARGET = re.compile(r"[a-z0-9_]+(-[a-z0-9_.]+){2,3}")
COLOR = re.compile(r"#[0-9a-fA-F]{6}")
HOSTED = re.compile(r"gizlet\.io/[a-z0-9](?:[a-z0-9]|-(?=[a-z0-9])){0,38}/[a-z0-9._-]{1,100}")
GITHUB_SOURCE = re.compile(r"github\.com/[a-z0-9][a-z0-9-]{0,38}/[a-z0-9._-]{1,100}")
KINDS = ("app", "service", "runtime")
GAME_PLATFORMS = ("native", "portmaster", "nes", "snes", "gb", "gba", "pce", "wswan", "psp")
CAPABILITIES = ("CAP_NET_ADMIN", "CAP_NET_BIND_SERVICE", "CAP_NET_RAW")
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
}
SQUASHFS_MAGIC = b"hsqs"
BUTTONS = ("dpad", "a", "b", "x", "y", "l", "r", "start", "select")
BACKGROUNDS = ("audio",)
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
            report("error", "platform", 'platform is only for apps with category = "game".', RUNTIMES)
        if "web_play" in spec:
            report("error", "web-play", "Omit web_play for a runtime.", RUNTIMES)
        return
    if kind == "service":
        if "platform" in spec:
            report("error", "platform", 'platform is only for apps with category = "game".', RUNTIMES)
        if spec.get("web_play"):
            report("error", "web-play", "web_play is for apps; omit it for a service.", SPEC)
        if "category" in spec:
            report("error", "category", "Omit category for a service.", CLASSIFICATION)
            return
    if category not in ("app", "game"):
        report("error", "category", "category must be app or game.", CLASSIFICATION)
        return
    if "platform" in spec:
        if category != "game":
            report("error", "platform", 'platform is only for apps with category = "game".', RUNTIMES)
        elif not (isinstance(spec["platform"], str) and spec["platform"] in GAME_PLATFORMS):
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
        report("error", "listing", "gizlet.toml has no description, so the Store keeps the gizlet unlisted.", LISTING)
    elif len(description) > 500:
        report("error", "listing", "The description is longer than 500 characters.", SPEC)
    elif len(description) < 60:
        report("warn", "listing", "The description is too short to say what the app is and why to open it.", LISTING)
    missing = untranslated(spec, "descriptions")
    if missing:
        report("error", "listing", f"gizlet.toml has no descriptions for {', '.join(missing)}.", LISTING)
    if not spec.get("icon"):
        report("error", "listing", "gizlet.toml names no icon, so the Store keeps the gizlet unlisted.", LISTING)
    if not color:
        report("error", "listing", "gizlet.toml has no color to match the cartridge and page to the art.", LISTING)
    if not app:
        return
    if not spec.get("cover"):
        report("error", "listing", "gizlet.toml names no cover, so large Store and Launcher cards show the icon on a plain background.", LISTING)
    if not screenshots:
        report("error", "listing", "gizlet.toml lists no screenshots; add real 640x480 captures of the app.", LISTING)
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


def check_packages(packages, kind):
    if not isinstance(packages, list) or not packages:
        report("error", "packages", "gizlet.toml declares no [[packages]].", SPEC)
        return
    if len(packages) > 32:
        report("error", "packages", "gizlet.toml declares more than 32 [[packages]].", SPEC)
    service = kind == "service"
    runtime = kind == "runtime"
    seen = set()
    for index, package in enumerate(packages):
        where = f"packages[{index}]"
        if not isinstance(package, dict):
            report("error", "packages", f"{where} must be a table.", SPEC)
            continue
        unknown = sorted(set(package) - PACKAGE_FIELDS)
        if unknown:
            report("error", "packages", f"{where} has unknown field(s): {', '.join(unknown)}.", SPEC)
        target, tier, entry, settings, rootfs, capabilities, runner, runtimes, args, payload, mount_names = (
            package.get(key)
            for key in ("target", "tier", "entry", "settings", "rootfs", "capabilities", "runner", "runtimes", "args", "payload", "mount_names")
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
        pair = (str(target), str(tier))
        if pair in seen:
            report("error", "packages", f"{where} repeats {pair[0]} {pair[1]}.", SPEC)
        seen.add(pair)


def all_runner_packages(spec):
    packages = spec.get("packages")
    return isinstance(packages, list) and bool(packages) and all(
        isinstance(package, dict) and package.get("runner") is not None for package in packages
    )


def check_platforms(spec):
    packages = spec.get("packages")
    if not isinstance(packages, list):
        return
    targets = {package.get("target") for package in packages if isinstance(package, dict)}
    if not any(isinstance(target, str) and target.startswith("aarch64-unknown-linux-") for target in targets):
        report("error", "platforms", "gizlet.toml declares no Gizlet OS package (aarch64-unknown-linux-gnu).", DESKTOP)
    if spec.get("kind", "app") != "app" or all_runner_packages(spec):
        return
    if "wasm32-unknown-emscripten" not in targets:
        report("warn", "platforms", "gizlet.toml declares no web package (wasm32-unknown-emscripten), so nobody can try the app at gizlet.io before installing; add one or state in the README why it cannot run in a browser.", WEB)


def check_desktop_input(root, spec):
    """Apps read their controls through gizlet/device-input (references/desktop-input.md)."""
    if spec.get("kind", "app") != "app" or all_runner_packages(spec):
        return
    copies = git(root, "ls-files", "--cached", "--others", "--exclude-standard", "--", "*input_config.rs").stdout.split()
    for copy in copies:
        report("warn", "input", f"{copy} is a copy of the old desktop input code; depend on gizlet-device-input (or rayui 0.3 or later) instead.", DESKTOP_INPUT)
    cargo = root / "Cargo.toml"
    if cargo.is_file():
        text = cargo.read_text(encoding="utf-8", errors="replace")
        rayui = re.search(r'rayui\s*=\s*\{[^}]*tag\s*=\s*"v0\.(\d+)', text)
        if "gizlet-device-input" not in text and not (rayui and int(rayui.group(1)) >= 3):
            report("warn", "input", "The app does not read its controls through gizlet-device-input (or rayui 0.3 or later), so the player's key and controller settings do not reach it.", DESKTOP_INPUT)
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


def check_background(root, spec):
    """`background` as the Store reads it, plus built `dist/*.gzl` manifest and Schema 3 checks."""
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
    packages_by_pair = {}
    if isinstance(spec.get("packages"), list):
        for package in spec["packages"]:
            if isinstance(package, dict):
                packages_by_pair[(str(package.get("target")), str(package.get("tier")))] = package
    # The newest package of each target and tier, as gizlet-publish.py upload picks them.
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
    for pair, (_, path, manifest) in sorted(newest.items(), key=lambda item: item[1][1].name):
        shown = path.relative_to(root).as_posix()
        if background_valid:
            built = manifest["background"] if "background" in manifest else []
            if built != declared:
                report("error", "background", f"{shown} has background {json.dumps(built)} in its manifest.json, but gizlet.toml says {json.dumps(declared)}, so the Store fails the release; copy background from gizlet.toml into manifest.json when packaging, then package again.", BACKGROUND)
        pkg_spec = packages_by_pair.get(pair)
        if not pkg_spec:
            continue
        needs_schema3 = (
            kind == "runtime"
            or "platform" in spec
            or any(key in pkg_spec for key in ("runner", "runtimes", "args", "payload", "mount_names"))
        )
        schema = manifest.get("schema", 1)
        if needs_schema3:
            if schema != 3:
                report("error", "schema", f"{shown} has schema {json.dumps(schema)} in manifest.json, but its Schema 3 fields require schema 3.", RUNTIMES)
            if manifest.get("kind") != kind:
                report("error", "schema", f"{shown} has kind {json.dumps(manifest.get('kind'))} in manifest.json, but gizlet.toml says {json.dumps(kind)}.", RUNTIMES)
        elif schema == 3 and manifest.get("kind") != kind:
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
                names = set(archive.namelist())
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
                    if canonical(entry_path) and entry_path not in names:
                        report("error", "entry", f"{shown} is missing entry file {json.dumps(entry_path)}.", RUNTIMES)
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
    check_packages(spec.get("packages"), kind)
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
    check_background(root, spec)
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


def main():
    findings.clear()
    if len(sys.argv) > 2:
        sys.exit("usage: check-project.py [PROJECT_DIR]")
    root = Path(sys.argv[1] if len(sys.argv) == 2 else ".").resolve()
    if not root.is_dir():
        sys.exit(f"{root} is not a directory.")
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
