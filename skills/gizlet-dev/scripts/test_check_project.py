#!/usr/bin/env python3
"""Unit tests for check-project.py, focused on Schema 3 runtimes and runner-based apps."""

import hashlib
import importlib.util
import io
import json
import os
import stat
import struct
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest import mock
import zipfile
import zlib
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "check-project.py"
PREPARE_ART = Path(__file__).resolve().parent / "prepare-art.py"


def make_png(width, height, *, rgba_corner_alpha=None):
    """Build a minimal RGB (or RGBA with transparent corners) PNG of the given dimensions."""
    def chunk(kind, data):
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    if rgba_corner_alpha is None:
        ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
        raw = b"".join(b"\x00" + b"\x20\x40\x60" * width for _ in range(height))
    else:
        ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
        rows = []
        for y in range(height):
            row = bytearray(b"\x00")
            for x in range(width):
                a = rgba_corner_alpha if (x in (0, width - 1) and y in (0, height - 1)) else 255
                row.extend((0x20, 0x40, 0x60, a))
            rows.append(bytes(row))
        raw = b"".join(rows)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, 1))
        + chunk(b"IEND", b"")
    )


def make_jpeg(width, height):
    """Build a minimal valid baseline JPEG header with SOF0 dimensions."""
    sof0 = struct.pack(">BHHBB", 8, height, width, 1, 1) + b"\x11\x00"
    return (
        b"\xff\xd8"
        + b"\xff\xc0"
        + struct.pack(">H", len(sof0) + 2)
        + sof0
        + b"\xff\xd9"
    )


ICON_PNG = make_png(512, 512)
COVER_PNG = make_png(1280, 720)
SHOT_PNG = make_png(1024, 768)
PATTERN_PNG = make_png(256, 256)
DEVICE_ICON_PNG = make_png(128, 128)
DEVICE_COVER_PNG = make_png(640, 360)
DEVICE_SHOT_PNG = make_png(640, 480)

WORKFLOW = """\
name: Store CI
on:
  pull_request:
  push:
    branches: [main]
    tags: ["v*"]
concurrency:
  group: store-ci-${{ github.ref }}
  cancel-in-progress: true
jobs:
  package:
    runs-on: ubuntu-24.04-arm
    steps:
      - uses: actions/checkout@v4
      - uses: gizlet/.github/.github/actions/version@latest
      - run: ./scripts/dev.sh package
  release:
    needs: package
    permissions:
      contents: write
      id-token: write
    uses: gizlet/.github/.github/workflows/store-channels.yml@latest
"""


def _with_default_device_table(toml_text):
    try:
        parsed = tomllib.loads(toml_text)
    except tomllib.TOMLDecodeError:
        return toml_text
    if "device" in parsed:
        return toml_text
    lines = []
    if isinstance(parsed.get("icon"), str) and parsed["icon"]:
        lines.append('icon = "store/device/icon-128.png"')
    if isinstance(parsed.get("cover"), str) and parsed["cover"]:
        lines.append('cover = "store/device/cover-640x360.png"')
    shots = parsed.get("screenshots")
    if isinstance(shots, list) and shots:
        dev_shots = ", ".join(f'"store/device/screenshot-{i}-640x480.png"' for i in range(1, len(shots) + 1))
        lines.append(f"screenshots = [{dev_shots}]")
    if not lines:
        return toml_text
    block = "\n[device]\n" + "\n".join(lines) + "\n"
    return toml_text.rstrip() + "\n" + block


def init_project(root, toml_text, *, dev_sh="#!/bin/sh\n# run build test package\n", with_art=True, auto_device_art=True):
    root = Path(root)
    (root / "README.md").write_text("# Demo\n", encoding="utf-8")
    (root / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
    (root / "LICENSE").write_text("MIT\n", encoding="utf-8")
    (root / ".gitignore").write_text("dist/\n", encoding="utf-8")
    if with_art and auto_device_art:
        toml_text = _with_default_device_table(toml_text)
    (root / "gizlet.toml").write_text(toml_text, encoding="utf-8")

    scripts = root / "scripts"
    scripts.mkdir(exist_ok=True)
    dev = scripts / "dev.sh"
    dev.write_text(dev_sh, encoding="utf-8")
    dev.chmod(dev.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    wf = root / ".github" / "workflows"
    wf.mkdir(parents=True, exist_ok=True)
    (wf / "store-ci.yml").write_text(WORKFLOW, encoding="utf-8")

    if with_art:
        store = root / "store"
        store.mkdir(exist_ok=True)
        (store / "icon.png").write_bytes(ICON_PNG)
        (store / "cover.png").write_bytes(COVER_PNG)
        (store / "pattern.png").write_bytes(PATTERN_PNG)
        for idx in (1, 2, 3):
            (store / f"s{idx}.png").write_bytes(SHOT_PNG)
        if auto_device_art:
            device_dir = store / "device"
            device_dir.mkdir(exist_ok=True)
            (device_dir / "icon-128.png").write_bytes(DEVICE_ICON_PNG)
            (device_dir / "cover-640x360.png").write_bytes(DEVICE_COVER_PNG)
            for idx in (1, 2, 3):
                (device_dir / f"screenshot-{idx}-640x480.png").write_bytes(DEVICE_SHOT_PNG)
        (store / "about.en.md").write_text("About\n", encoding="utf-8")
        (store / "about.zh-CN.md").write_text("简介\n", encoding="utf-8")

    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)


def write_gzl(root, name, manifest, extra_files=None):
    dist = Path(root) / "dist"
    dist.mkdir(exist_ok=True)
    with zipfile.ZipFile(dist / name, "w") as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        for member, data in (extra_files or {}).items():
            archive.writestr(member, data)


def write_gzla(root, name, asset_meta, files, *, checksums=None, symlinks=None):
    dist = Path(root) / "dist"
    dist.mkdir(exist_ok=True)
    path = dist / name
    meta_bytes = (json.dumps(asset_meta, indent=2) + "\n").encode("utf-8") if asset_meta is not None else None
    if checksums is None and meta_bytes is not None:
        entries = [("asset.json", hashlib.sha256(meta_bytes).hexdigest())]
        for member, data in files.items():
            if not member.endswith("/"):
                entries.append((member, hashlib.sha256(data).hexdigest()))
        entries.sort(key=lambda item: item[0])
        checksums = "".join(f"{sha}  {member}\n" for member, sha in entries).encode("utf-8")
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        if meta_bytes is not None:
            archive.writestr("asset.json", meta_bytes)
        if checksums is not None:
            archive.writestr("CHECKSUMS", checksums)
        for member, data in files.items():
            zi = zipfile.ZipInfo(member, date_time=(1980, 1, 1, 0, 0, 0))
            zi.create_system = 3
            zi.external_attr = (0o040755 if member.endswith("/") else 0o100644) << 16
            archive.writestr(zi, data)
        for member, target in (symlinks or {}).items():
            zi = zipfile.ZipInfo(member, date_time=(1980, 1, 1, 0, 0, 0))
            zi.create_system = 3
            zi.external_attr = 0o120777 << 16
            archive.writestr(zi, target.encode("utf-8"))
    raw = path.read_bytes()
    return path, len(raw), hashlib.sha256(raw).hexdigest()


def run_check(root):
    result = subprocess.run([sys.executable, str(SCRIPT), str(root)], capture_output=True, text=True)
    errors, warnings = [], []
    for line in result.stdout.splitlines():
        if line.startswith("error"):
            errors.append(line)
        elif line.startswith("warn"):
            warnings.append(line)
    return result.returncode, errors, warnings, result.stdout


class CheckProjectSchema3Tests(unittest.TestCase):
    def test_valid_runnable_runtime(self):
        toml = """\
id = "io.gizlet.runtime-pm"
name = "PortMaster Runtime"
version = "0.1.0"
kind = "runtime"
description = "Shared PortMaster container runner runtime layer for Gizlet OS."
color = "#2E3B4E"
runtime = 1

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
entry = "bin/pm"
rootfs = "runtime.sqfs"
"""
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, toml, dev_sh="#!/bin/sh\n# build test package\n", with_art=False)
            write_gzl(
                tmp,
                "io.gizlet.runtime-pm-0.1.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 3,
                    "kind": "runtime",
                    "id": "io.gizlet.runtime-pm",
                    "name": "PortMaster Runtime",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "entry": "bin/pm",
                    "rootfs": "runtime.sqfs",
                },
                {"runtime.sqfs": b"hsqs\x00\x00\x00\x00"},
            )
            code, errors, warnings, out = run_check(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(errors, [], out)
            self.assertEqual(warnings, [], out)

    def test_valid_mount_only_engine_runtime(self):
        toml = """\
id = "io.gizlet.runtime-frt"
name = "Godot 3 FRT Runtime"
version = "3.5.2.0"
kind = "runtime"
description = "Shared Godot 3.5.2 FRT engine runtime mounted by runtime-pm for Gizlet OS ports."
color = "#478CBF"
runtime = 1

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
rootfs = "runtime.sqfs"
mount_names = ["frt_3.5.2.squashfs", "frt_3.5.squashfs"]
"""
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, toml, dev_sh="#!/bin/sh\n# build test package\n", with_art=False)
            write_gzl(
                tmp,
                "io.gizlet.runtime-frt-3.5.2.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 3,
                    "kind": "runtime",
                    "id": "io.gizlet.runtime-frt",
                    "name": "Godot 3 FRT Runtime",
                    "version": "3.5.2.0",
                    "runtime": 1,
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "rootfs": "runtime.sqfs",
                    "mount_names": ["frt_3.5.2.squashfs", "frt_3.5.squashfs"],
                },
                {"runtime.sqfs": b"hsqs\x00\x00\x00\x00"},
            )
            code, errors, warnings, out = run_check(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(errors, [], out)
            self.assertEqual(warnings, [], out)

    def test_valid_portmaster_runner_app_with_payload(self):
        toml = """\
id = "dev.example.godot-port"
name = "Example Port"
version = "1.0.0"
kind = "app"
category = "game"
platform = "portmaster"
subcategories = ["platformer"]
description = "An original Godot 3 handheld platformer packaged for Gizlet OS via PortMaster."
color = "#2d5a7b"
runtime = 1
icon = "store/icon.png"
cover = "store/cover.png"
screenshots = ["store/s1.png", "store/s2.png", "store/s3.png"]

[descriptions]
zh-CN = "通过 PortMaster 运行时打包到质子 OS 的原创 Godot 3 平台跳跃游戏。"

[about]
en = "store/about.en.md"
zh-CN = "store/about.zh-CN.md"

[[controls]]
button = "a"
action = "Jump"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
runner = "github.com/gizlet/runtime-pm"
runtimes = ["github.com/gizlet/runtime-frt"]
entry = "port.sh"
payload = "port.sqfs"
"""
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, toml)
            write_gzl(
                tmp,
                "dev.example.godot-port-1.0.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 3,
                    "kind": "app",
                    "id": "dev.example.godot-port",
                    "name": "Example Port",
                    "version": "1.0.0",
                    "runtime": 1,
                    "platform": "portmaster",
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "runner": "github.com/gizlet/runtime-pm",
                    "runtimes": ["github.com/gizlet/runtime-frt"],
                    "entry": "port.sh",
                    "payload": "port.sqfs",
                },
                {"port.sqfs": b"hsqs\x00\x00\x00\x00"},
            )
            code, errors, warnings, out = run_check(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(errors, [], out)
            self.assertEqual(warnings, [], out)

    def test_valid_retroarch_and_ppsspp_runner_apps(self):
        for platform, runner, entry, extra in (
            ("nes", "github.com/gizlet/runtime-retroarch", "rom/game.nes", 'args = ["--core", "nestopia"]\n'),
            ("psp", "github.com/gizlet/runtime-ppsspp", "rom/game.elf", ""),
            ("dc", "github.com/gizlet/runtime-flycast", "rom/game.cdi", ""),
            ("naomi", "github.com/gizlet/runtime-flycast", "rom/game.zip", ""),
            ("atomiswave", "github.com/gizlet/runtime-flycast", "rom/game.zip", ""),
        ):
            with self.subTest(platform=platform):
                toml = f"""\
id = "dev.example.{platform}-homebrew"
name = "Example {platform.upper()}"
version = "1.0.0"
kind = "app"
category = "game"
platform = "{platform}"
subcategories = ["arcade"]
description = "An original homebrew game built for Gizlet OS using a shared emulator runtime."
color = "#b83b3b"
runtime = 1
icon = "store/icon.png"
cover = "store/cover.png"
screenshots = ["store/s1.png", "store/s2.png", "store/s3.png"]

[descriptions]
zh-CN = "基于共享模拟器运行时打包的原创自制游戏。"

[about]
en = "store/about.en.md"
zh-CN = "store/about.zh-CN.md"

[[controls]]
button = "a"
action = "Action"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
runner = "{runner}"
entry = "{entry}"
{extra}"""
                with tempfile.TemporaryDirectory() as tmp:
                    init_project(tmp, toml)
                    code, errors, warnings, out = run_check(tmp)
                    self.assertEqual(code, 0, out)
                    self.assertEqual(errors, [], out)
                    self.assertEqual(warnings, [], out)

    def test_reject_runtime_missing_rootfs_and_forbidden_fields(self):
        toml = """\
id = "io.gizlet.bad-runtime"
name = "Bad Runtime"
version = "0.1.0"
kind = "runtime"
category = "app"
subcategories = ["utility"]
platform = "portmaster"
background = ["audio"]
web_play = true
description = "Broken runtime config."

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
runner = "github.com/gizlet/runtime-pm"
args = ["--bad"]
payload = "port.sqfs"
settings = "bin/settings"
capabilities = ["CAP_NET_ADMIN"]
mount_names = ["sub/bad.sqfs", "../escape.sqfs"]
"""
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, toml, dev_sh="#!/bin/sh\n# build test package\n", with_art=False)
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            joined = "\n".join(errors)
            for snippet in (
                "must declare rootfs",
                "Omit category for a runtime",
                "Omit subcategories for a runtime",
                'platform is only for apps (kind = "app").',
                "Omit web_play for a runtime",
                "background is for apps; a runtime cannot declare it",
                "runner is only for apps",
                "args is only for apps",
                "payload is only for apps",
                "settings program, which only a service has",
                "capabilities, which only services may have",
                "mount_names[0] must be a single-segment filename",
                "mount_names[1] must be a single-segment filename",
            ):
                self.assertIn(snippet, joined, out)

    def test_valid_non_game_app_with_platform_and_dist_manifest(self):
        toml = """\
id = "dev.example.nes-synth"
name = "Chiptune Tracker"
version = "1.0.0"
kind = "app"
category = "app"
platform = "nes"
subcategories = ["media"]
description = "An original NES chiptune music tracker and synthesizer built for Gizlet OS."
color = "#b83b3b"
runtime = 1
icon = "store/icon.png"
cover = "store/cover.png"
screenshots = ["store/s1.png", "store/s2.png", "store/s3.png"]

[descriptions]
zh-CN = "面向质子 OS 的原创 NES 芯片音乐编曲应用。"

[about]
en = "store/about.en.md"
zh-CN = "store/about.zh-CN.md"

[[controls]]
button = "a"
action = "Play"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
runner = "github.com/gizlet/runtime-retroarch"
entry = "tracker.nes"
"""
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, toml)
            write_gzl(
                tmp,
                "dev.example.nes-synth-1.0.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 3,
                    "kind": "app",
                    "id": "dev.example.nes-synth",
                    "name": "Chiptune Tracker",
                    "category": "app",
                    "platform": "nes",
                    "version": "1.0.0",
                    "runtime": 1,
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "runner": "github.com/gizlet/runtime-retroarch",
                    "entry": "tracker.nes",
                },
                {"tracker.nes": b"NES\x1a" + b"\x00" * 64},
            )
            code, errors, warnings, out = run_check(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(errors, [], out)
            self.assertEqual(warnings, [], out)

    def test_reject_invalid_runner_app_fields(self):
        toml = """\
id = "dev.example.bad-app"
name = "Bad Runner App"
version = "1.0.0"
kind = "app"
category = "app"
platform = "nes"
subcategories = ["utility"]
description = "An app testing malformed Schema 3 runner, runtimes, payload, and mount_names."
color = "#123456"
runtime = 2
icon = "store/icon.png"
cover = "store/cover.png"
screenshots = ["store/s1.png", "store/s2.png", "store/s3.png"]

[descriptions]
zh-CN = "测试非法 Schema 3 字段的应用。"

[about]
en = "store/about.en.md"
zh-CN = "store/about.zh-CN.md"

[[controls]]
button = "a"
action = "Go"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
runner = "io.gizlet.runtime-pm"
runtimes = ["github.com/Gizlet/runtime-frt", "github.com/gizlet/runtime-frt.git"]
payload = "nested/port.sqfs"
mount_names = ["frt.squashfs"]
"""
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, toml)
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            joined = "\n".join(errors)
            self.assertNotIn("platform", joined, out)
            for snippet in (
                "runtime must be 1",
                "needs an entry path",
                "packages[0].runner must be a lowercase source key",
                "packages[0].runtimes[0] must be a lowercase source key",
                "packages[0].runtimes[1] must be a lowercase source key",
                "packages[0].payload must be a single filename",
                "packages[0].mount_names is only for runtimes",
            ):
                self.assertIn(snippet, joined, out)

    def test_reject_payload_and_args_without_runner_and_service_schema3(self):
        app_toml = """\
id = "dev.example.no-runner"
name = "No Runner"
version = "1.0.0"
kind = "app"
category = "game"
platform = "dos"
subcategories = ["arcade"]
description = "An app declaring payload and args without runner, plus an invalid game platform."
color = "#123456"
icon = "store/icon.png"
cover = "store/cover.png"
screenshots = ["store/s1.png", "store/s2.png", "store/s3.png"]

[descriptions]
zh-CN = "测试缺少 runner 的 payload 和 args。"

[about]
en = "store/about.en.md"
zh-CN = "store/about.zh-CN.md"

[[controls]]
button = "a"
action = "Go"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
entry = "bin/game"
args = ["--flag"]
payload = "port.sqfs"
"""
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, app_toml)
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            joined = "\n".join(errors)
            self.assertIn("platform must be one of", joined, out)
            self.assertIn("packages[0].args requires runner", joined, out)
            self.assertIn("packages[0].payload requires runner", joined, out)

        svc_toml = """\
id = "dev.example.bad-service"
name = "Bad Service"
version = "1.0.0"
kind = "service"
platform = "nes"
subcategories = ["network"]
description = "A service declaring disallowed platform, rootfs, runtimes, and bad capabilities."
color = "#123456"
icon = "store/icon.png"

[descriptions]
zh-CN = "测试不允许的 service 字段。"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
entry = "bin/svc"
settings = "bin/svc-settings"
rootfs = "runtime.sqfs"
runtimes = ["github.com/gizlet/runtime-pm"]
capabilities = ["CAP_SYS_ADMIN", "CAP_NET_ADMIN", "CAP_NET_ADMIN"]
"""
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, svc_toml)
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            joined = "\n".join(errors)
            self.assertIn('platform is only for apps (kind = "app").', joined, out)
            self.assertEqual(joined.count('platform is only for apps (kind = "app").'), 1, out)
            self.assertIn("declares rootfs, which a service cannot have", joined, out)
            self.assertIn("runtimes is only for apps and runtimes", joined, out)
            self.assertIn("capabilities[0] must be one of", joined, out)
            self.assertIn('capabilities lists "CAP_NET_ADMIN" twice', joined, out)

    def test_reject_bad_dist_schema3_manifest_and_non_squashfs(self):
        toml = """\
id = "io.gizlet.runtime-bad-dist"
name = "Bad Dist Runtime"
version = "0.1.0"
kind = "runtime"
description = "Runtime with broken dist manifest and non-SquashFS rootfs."
color = "#2E3B4E"
runtime = 1

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
rootfs = "runtime.sqfs"
mount_names = ["engine.squashfs"]
"""
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, toml, dev_sh="#!/bin/sh\n# build test package\n", with_art=False)
            write_gzl(
                tmp,
                "io.gizlet.runtime-bad-dist-0.1.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 1,
                    "kind": "app",
                    "id": "io.gizlet.runtime-bad-dist",
                    "name": "Bad Dist Runtime",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "rootfs": "runtime.sqfs",
                    "mount_names": ["wrong.squashfs"],
                },
                {"runtime.sqfs": b"not-squashfs"},
            )
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            joined = "\n".join(errors)
            self.assertIn("require schema 3", joined, out)
            self.assertIn('has kind "app"', joined, out)
            self.assertIn("has mount_names", joined, out)
            self.assertIn("not a SquashFS image", joined, out)

    def test_valid_schema2_service_and_ci_sh_runtime(self):
        svc_toml = """\
id = "io.gizlet.sample-service"
name = "Sample Service"
version = "1.0.0"
kind = "service"
subcategories = ["network"]
description = "A valid background service with settings program and network capability."
color = "#224466"
icon = "store/icon.png"

[descriptions]
zh-CN = "带设置界面和网络权限的合法后台服务。"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
entry = "bin/svc"
settings = "bin/svc-settings"
capabilities = ["CAP_NET_ADMIN"]
"""
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, svc_toml)
            code, errors, warnings, out = run_check(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(errors, [], out)
            self.assertEqual(warnings, [], out)

        rt_toml = """\
id = "io.gizlet.runtime-cish"
name = "CI Script Runtime"
version = "0.1.0"
kind = "runtime"
description = "Runtime built via scripts/ci.sh delegating to scripts/dev.sh package."
color = "#224466"
runtime = 1

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
rootfs = "runtime.sqfs"
"""
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, rt_toml, dev_sh="#!/bin/sh\n# build test package\n", with_art=False)
            ci_sh = Path(tmp) / "scripts" / "ci.sh"
            ci_sh.write_text("#!/bin/sh\n./scripts/dev.sh package\n", encoding="utf-8")
            ci_sh.chmod(ci_sh.stat().st_mode | stat.S_IXUSR)
            wf = Path(tmp) / ".github" / "workflows" / "store-ci.yml"
            wf.write_text(WORKFLOW.replace("./scripts/dev.sh package", "./scripts/ci.sh"), encoding="utf-8")
            code, errors, warnings, out = run_check(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(errors, [], out)
            self.assertEqual(warnings, [], out)

    def test_reject_bool_runtime_unknown_package_key_and_missing_payload_member(self):
        toml = """\
id = "dev.example.edge"
name = "Edge App"
version = "1.0.0"
kind = "app"
category = "game"
platform = "portmaster"
subcategories = ["action"]
description = "An app exercising bool runtime, unknown package field, and missing payload zip member."
color = "#123456"
runtime = true
icon = "store/icon.png"
cover = "store/cover.png"
screenshots = ["store/s1.png", "store/s2.png", "store/s3.png"]

[descriptions]
zh-CN = "测试边界情况的 Schema 3 应用。"

[about]
en = "store/about.en.md"
zh-CN = "store/about.zh-CN.md"

[[controls]]
button = "a"
action = "Go"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
runner = "github.com/gizlet/runtime-pm"
entry = "port.sh"
payload = "port.sqfs"
mount_name = "typo.sqfs"
"""
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, toml)
            write_gzl(
                tmp,
                "dev.example.edge-1.0.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 3,
                    "kind": "app",
                    "id": "dev.example.edge",
                    "name": "Edge App",
                    "version": "1.0.0",
                    "runtime": 1,
                    "platform": "portmaster",
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "runner": "github.com/gizlet/runtime-pm",
                    "entry": "port.sh",
                    "payload": "port.sqfs",
                },
                {},
            )
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            joined = "\n".join(errors)
            self.assertIn("runtime must be 1", joined, out)
            self.assertIn("unknown field(s): mount_name", joined, out)
            self.assertIn('missing payload file "port.sqfs"', joined, out)

    def test_valid_bunjs_runtime_and_js_ts_runner_apps(self):
        runtime_toml = """\
id = "io.gizlet.runtime-bunjs"
name = "Bun JS Runtime"
version = "1.4.5.1"
kind = "runtime"
description = "Shared Bun 1.4.5 JavaScript/TypeScript ARM64 runtime for Gizlet OS, linking Runtime 1 glibc."
color = "#C27A3E"
license = "MIT"
runtime = 1

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
entry = "bin/gizlet-bun"
rootfs = "runtime.sqfs"
mount_names = ["bun.squashfs", "bunjs.squashfs"]
"""
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, runtime_toml, dev_sh="#!/bin/sh\n# build test package\n", with_art=False)
            write_gzl(
                tmp,
                "io.gizlet.runtime-bunjs-1.4.5.1-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 3,
                    "kind": "runtime",
                    "id": "io.gizlet.runtime-bunjs",
                    "name": "Bun JS Runtime",
                    "version": "1.4.5.1",
                    "runtime": 1,
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "entry": "bin/gizlet-bun",
                    "rootfs": "runtime.sqfs",
                    "mount_names": ["bun.squashfs", "bunjs.squashfs"],
                },
                {"runtime.sqfs": b"hsqs\x00\x00\x00\x00"},
            )
            code, errors, warnings, out = run_check(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(errors, [], out)
            self.assertEqual(warnings, [], out)

        for slug, entry, extra_toml, manifest_extra in (
            ("js-tool", "index.js", "", {}),
            ("ts-tool", "src/main.ts", 'args = ["--mode", "handheld"]\n', {"args": ["--mode", "handheld"]}),
        ):
            with self.subTest(slug=slug):
                app_toml = f"""\
id = "dev.example.{slug}"
name = "Example {slug}"
version = "1.0.0"
kind = "app"
category = "app"
subcategories = ["utility"]
description = "A JavaScript/TypeScript handheld utility powered by Gizlet's shared Bun runtime."
color = "#C27A3E"
license = "MIT"
runtime = 1
icon = "store/icon.png"
cover = "store/cover.png"
screenshots = ["store/s1.png", "store/s2.png", "store/s3.png"]

[descriptions]
zh-CN = "基于质子 OS 共享 Bun 运行时的 JavaScript/TypeScript 工具。"

[about]
en = "store/about.en.md"
zh-CN = "store/about.zh-CN.md"

[[controls]]
button = "a"
action = "Confirm"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
runner = "github.com/gizlet/runtime-bunjs"
entry = "{entry}"
{extra_toml}"""
                with tempfile.TemporaryDirectory() as tmp:
                    init_project(tmp, app_toml)
                    manifest = {
                        "schema": 3,
                        "kind": "app",
                        "id": f"dev.example.{slug}",
                        "name": f"Example {slug}",
                        "version": "1.0.0",
                        "runtime": 1,
                        "target": "aarch64-unknown-linux-gnu",
                        "tier": "lite",
                        "runner": "github.com/gizlet/runtime-bunjs",
                        "entry": entry,
                        **manifest_extra,
                    }
                    write_gzl(
                        tmp,
                        f"dev.example.{slug}-1.0.0-aarch64-unknown-linux-gnu-lite.gzl",
                        manifest,
                        {entry: b"console.log('ok');\n"},
                    )
                    code, errors, warnings, out = run_check(tmp)
                    self.assertEqual(code, 0, out)
                    self.assertEqual(errors, [], out)
                    self.assertEqual(warnings, [], out)

                    # Missing entry file in outer .gzl when payload is omitted must fail.
                    write_gzl(
                        tmp,
                        f"dev.example.{slug}-1.0.0-aarch64-unknown-linux-gnu-lite.gzl",
                        manifest,
                        {},
                    )
                    code, errors, _, out = run_check(tmp)
                    self.assertEqual(code, 1, out)
                    self.assertIn(f'missing entry file "{entry}"', "\n".join(errors), out)

    def test_valid_phase2_runtimes_and_godot4_westonpack_app(self):
        phase2_mount_runtimes = (
            ("runtime-godot4", "4.4.1", ["godot_4.3.squashfs", "godot_4.2.squashfs", "godot_4.4.squashfs"]),
            ("runtime-love", "11.5.0", ["love_11.5.squashfs", "love_11.4.squashfs"]),
            ("runtime-gmloader", "0.1.0", ["gmloader-next.squashfs", "gmloader.squashfs"]),
            ("runtime-mono", "6.14.1", ["mono-6.12.0.122-aarch64.squashfs", "mono-6.12.squashfs", "mono.squashfs"]),
            ("runtime-westonpack", "0.2.0", ["weston_pkg_0.2.squashfs", "weston_pkg_0.3.squashfs", "weston.squashfs"]),
            ("runtime-box64", "0.4.4.0", ["box64.squashfs"]),
            (
                "runtime-java",
                "21.0.13.1",
                [
                    "zulu17.squashfs",
                    "jre17.squashfs",
                    "zulu17.48.15-ca-jre17.0.10-linux.squashfs",
                    "zulu17.54.21-ca-jre17.0.13-linux.squashfs",
                ],
            ),
            ("runtime-python", "3.11.18", ["python_3.11.squashfs", "python3.squashfs"]),
        )
        for repo, version, mount_names in phase2_mount_runtimes:
            with self.subTest(runtime=repo):
                mounts_toml = json.dumps(mount_names)
                toml = f"""\
id = "io.gizlet.{repo}"
name = "{repo}"
version = "{version}"
kind = "runtime"
description = "Shared Phase 2 runtime {repo} for Gizlet OS."
color = "#2D6A4F"
runtime = 1

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
rootfs = "runtime.sqfs"
mount_names = {mounts_toml}
"""
                with tempfile.TemporaryDirectory() as tmp:
                    init_project(tmp, toml, dev_sh="#!/bin/sh\n# build test package\n", with_art=False)
                    write_gzl(
                        tmp,
                        f"io.gizlet.{repo}-{version}-aarch64-unknown-linux-gnu-lite.gzl",
                        {
                            "schema": 3,
                            "kind": "runtime",
                            "id": f"io.gizlet.{repo}",
                            "name": repo,
                            "version": version,
                            "runtime": 1,
                            "target": "aarch64-unknown-linux-gnu",
                            "tier": "lite",
                            "rootfs": "runtime.sqfs",
                            "mount_names": mount_names,
                        },
                        {"runtime.sqfs": b"hsqs\x00\x00\x00\x00"},
                    )
                    code, errors, warnings, out = run_check(tmp)
                    self.assertEqual(code, 0, out)
                    self.assertEqual(errors, [], out)
                    self.assertEqual(warnings, [], out)

        godot4_port_toml = """\
id = "dev.example.godot4-port"
name = "Example Godot 4 Port"
version = "1.0.0"
kind = "app"
category = "game"
platform = "portmaster"
subcategories = ["adventure"]
description = "An original Godot 4.4 game packaged for Gizlet OS using runtime-pm, runtime-godot4, and runtime-westonpack."
color = "#478CBF"
runtime = 1
icon = "store/icon.png"
cover = "store/cover.png"
screenshots = ["store/s1.png", "store/s2.png", "store/s3.png"]

[descriptions]
zh-CN = "通过 runtime-pm、runtime-godot4 与 runtime-westonpack 打包的原创 Godot 4 游戏。"

[about]
en = "store/about.en.md"
zh-CN = "store/about.zh-CN.md"

[[controls]]
button = "a"
action = "Interact"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
runner = "github.com/gizlet/runtime-pm"
runtimes = ["github.com/gizlet/runtime-godot4", "github.com/gizlet/runtime-westonpack"]
entry = "port.sh"
payload = "port.sqfs"
"""
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, godot4_port_toml)
            write_gzl(
                tmp,
                "dev.example.godot4-port-1.0.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 3,
                    "kind": "app",
                    "id": "dev.example.godot4-port",
                    "name": "Example Godot 4 Port",
                    "version": "1.0.0",
                    "runtime": 1,
                    "platform": "portmaster",
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "runner": "github.com/gizlet/runtime-pm",
                    "runtimes": [
                        "github.com/gizlet/runtime-godot4",
                        "github.com/gizlet/runtime-westonpack",
                    ],
                    "entry": "port.sh",
                    "payload": "port.sqfs",
                },
                {"port.sqfs": b"hsqs\x00\x00\x00\x00"},
            )
            code, errors, warnings, out = run_check(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(errors, [], out)
            self.assertEqual(warnings, [], out)


class CheckProjectSchema4Tests(unittest.TestCase):
    def _base_app_toml(self, extra_toml, top_extra=""):
        return (
            'id = "io.gizlet.sky"\n'
            'name = "Sky Merchant"\n'
            'version = "0.1.0"\n'
            'kind = "app"\n'
            'category = "game"\n'
            + top_extra
            + 'subcategories = ["rpg"]\n'
            'description = "A multi-platform RPG sharing large art and audio assets across targets."\n'
            'color = "#1d5b79"\n'
            'runtime = 1\n'
            'icon = "store/icon.png"\n'
            'cover = "store/cover.png"\n'
            'screenshots = ["store/s1.png", "store/s2.png", "store/s3.png"]\n\n'
            '[descriptions]\n'
            'zh-CN = "跨平台共享大素材包的角色扮演游戏。"\n\n'
            '[about]\n'
            'en = "store/about.en.md"\n'
            'zh-CN = "store/about.zh-CN.md"\n\n'
            '[[controls]]\n'
            'button = "a"\n'
            'action = "Interact"\n\n'
            + extra_toml
        )

    def test_valid_schema4_multi_platform_with_nested_and_root_mounts(self):
        toml = self._base_app_toml(
            '[[assets]]\nname = "common"\nmount = "assets"\n\n'
            '[[assets]]\nname = "hd"\nmount = "assets/hd"\n\n'
            '[[assets]]\nname = "rootdata"\n\n'
            '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nentry = "bin/sky"\nassets = ["common", "rootdata"]\n\n'
            '[[packages]]\ntarget = "wasm32-unknown-emscripten"\ntier = "full"\nentry = "index.html"\nassets = ["common", "hd"]\n'
        )
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, toml)
            _, common_sz, common_sha = write_gzla(
                tmp,
                "io.gizlet.sky-assets-common.gzla",
                {"schema": 1, "id": "io.gizlet.sky", "name": "common", "mount": "assets"},
                {"sprite.png": b"PNGDATA", "music/theme.ogg": b"OGGDATA"},
            )
            _, hd_sz, hd_sha = write_gzla(
                tmp,
                "io.gizlet.sky-assets-hd.gzla",
                {"schema": 1, "id": "io.gizlet.sky", "name": "hd", "mount": "assets/hd"},
                {"hero_2x.png": b"HDPNG"},
            )
            # Omit `mount` in asset.json when mount == "" to confirm optional mount works.
            _, root_sz, root_sha = write_gzla(
                tmp,
                "io.gizlet.sky-assets-rootdata.gzla",
                {"schema": 1, "id": "io.gizlet.sky", "name": "rootdata"},
                {"data.pak": b"PAKDATA"},
            )
            write_gzl(
                tmp,
                "io.gizlet.sky-0.1.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 4,
                    "kind": "app",
                    "id": "io.gizlet.sky",
                    "name": "Sky Merchant",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "entry": "bin/sky",
                    "assets": [
                        {"name": "common", "mount": "assets", "size": common_sz, "sha256": common_sha},
                        {"name": "rootdata", "mount": "", "size": root_sz, "sha256": root_sha},
                    ],
                },
                {"bin/sky": b"\x7fELF\x00\x00"},
            )
            write_gzl(
                tmp,
                "io.gizlet.sky-0.1.0-wasm32-unknown-emscripten-full.gzl",
                {
                    "schema": 4,
                    "kind": "app",
                    "id": "io.gizlet.sky",
                    "name": "Sky Merchant",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "wasm32-unknown-emscripten",
                    "tier": "full",
                    "entry": "index.html",
                    "assets": [
                        {"name": "common", "mount": "assets", "size": common_sz, "sha256": common_sha},
                        {"name": "hd", "mount": "assets/hd", "size": hd_sz, "sha256": hd_sha},
                    ],
                },
                {"index.html": b"<!doctype html>"},
            )
            code, errors, warnings, out = run_check(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(errors, [], out)
            self.assertEqual(warnings, [], out)

    def test_valid_schema4_runner_entry_in_gzla_and_service_assets(self):
        runner_toml = self._base_app_toml(
            '[[assets]]\nname = "roms"\nmount = "roms"\n\n'
            '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\n'
            'runner = "github.com/gizlet/runtime-retroarch"\nentry = "roms/game.nes"\nassets = ["roms"]\n',
            top_extra='platform = "nes"\n',
        )
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, runner_toml)
            _, rom_sz, rom_sha = write_gzla(
                tmp,
                "io.gizlet.sky-assets-roms.gzla",
                {"schema": 1, "id": "io.gizlet.sky", "name": "roms", "mount": "roms"},
                {"game.nes": b"NES\x1a\x00\x00"},
            )
            manifest = {
                "schema": 4,
                "kind": "app",
                "platform": "nes",
                "id": "io.gizlet.sky",
                "name": "Sky Merchant",
                "version": "0.1.0",
                "runtime": 1,
                "target": "aarch64-unknown-linux-gnu",
                "tier": "lite",
                "runner": "github.com/gizlet/runtime-retroarch",
                "entry": "roms/game.nes",
                "assets": [{"name": "roms", "mount": "roms", "size": rom_sz, "sha256": rom_sha}],
            }
            write_gzl(tmp, "io.gizlet.sky-0.1.0-aarch64-unknown-linux-gnu-lite.gzl", manifest, {})
            code, errors, warnings, out = run_check(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(errors, [], out)
            self.assertEqual(warnings, [], out)

            # Removing the entry file from .gzla must report missing entry.
            _, rom_sz2, rom_sha2 = write_gzla(
                tmp,
                "io.gizlet.sky-assets-roms.gzla",
                {"schema": 1, "id": "io.gizlet.sky", "name": "roms", "mount": "roms"},
                {"other.nes": b"NES\x1a\x00\x00"},
            )
            manifest["assets"][0].update({"size": rom_sz2, "sha256": rom_sha2})
            write_gzl(tmp, "io.gizlet.sky-0.1.0-aarch64-unknown-linux-gnu-lite.gzl", manifest, {})
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            self.assertIn('missing entry file "roms/game.nes"', "\n".join(errors), out)

        svc_toml = (
            'id = "io.gizlet.media-svc"\nname = "Media Service"\nversion = "1.0.0"\n'
            'kind = "service"\nsubcategories = ["server"]\n'
            'description = "A background media processing service using a shared model asset pack."\n'
            'color = "#224466"\nicon = "store/icon.png"\n\n'
            '[descriptions]\nzh-CN = "使用共享模型资源包的后台服务。"\n\n'
            '[[assets]]\nname = "models"\nmount = "models"\n\n'
            '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\n'
            'entry = "bin/svc"\nsettings = "bin/svc-settings"\nassets = ["models"]\n'
        )
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, svc_toml)
            _, m_sz, m_sha = write_gzla(
                tmp,
                "io.gizlet.media-svc-assets-models.gzla",
                {"schema": 1, "id": "io.gizlet.media-svc", "name": "models", "mount": "models"},
                {"weights.bin": b"MODEL"},
            )
            write_gzl(
                tmp,
                "io.gizlet.media-svc-1.0.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 4,
                    "kind": "service",
                    "id": "io.gizlet.media-svc",
                    "name": "Media Service",
                    "version": "1.0.0",
                    "runtime": 1,
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "entry": "bin/svc",
                    "settings": "bin/svc-settings",
                    "assets": [{"name": "models", "mount": "models", "size": m_sz, "sha256": m_sha}],
                },
                {"bin/svc": b"\x7fELF", "bin/svc-settings": b"\x7fELF"},
            )
            code, errors, warnings, out = run_check(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(errors, [], out)
            self.assertEqual(warnings, [], out)

    def test_reject_invalid_toml_assets_rules(self):
        # 1) Runtime cannot declare [[assets]] or packages[].assets.
        rt_toml = (
            'id = "io.gizlet.rt-bad"\nname = "Bad RT"\nversion = "0.1.0"\nkind = "runtime"\n'
            'description = "Runtime trying to declare split assets."\ncolor = "#224466"\nruntime = 1\n\n'
            '[[assets]]\nname = "common"\nmount = "assets"\n\n'
            '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nrootfs = "runtime.sqfs"\nassets = ["common"]\n'
        )
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, rt_toml, dev_sh="#!/bin/sh\n# build test package\n", with_art=False)
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            joined = "\n".join(errors)
            self.assertIn("a runtime cannot declare [[assets]]", joined, out)
            self.assertIn("packages[0].assets is not allowed for runtimes", joined, out)

        # 2) Unknown field (`files`), bad name, duplicate name, bad mount (.gizlet / .. / leading /), orphan, unknown & duplicate refs.
        bad_toml = self._base_app_toml(
            '[[assets]]\nname = "common"\nmount = "assets"\nfiles = ["assets/*"]\n\n'
            '[[assets]]\nname = "common"\nmount = "assets2"\n\n'
            '[[assets]]\nname = "BadName"\nmount = "/abs"\n\n'
            '[[assets]]\nname = "reserved"\nmount = ".gizlet/sub"\n\n'
            '[[assets]]\nname = "orphan"\nmount = "unused"\n\n'
            '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nentry = "bin/sky"\n'
            'assets = ["common", "common", "ghost"]\n\n'
            '[[packages]]\ntarget = "wasm32-unknown-emscripten"\ntier = "full"\nentry = "index.html"\n'
            'assets = ["reserved"]\n'
        )
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, bad_toml)
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            joined = "\n".join(errors)
            for snippet in (
                "assets[0] has unknown field(s): files",
                'assets[1].name "common" is listed twice',
                "assets[2].name must match",
                'assets[3].mount ".gizlet/sub"',
                'packages[0].assets lists "common" twice',
                'packages[0].assets[2] "ghost" is not declared in [[assets]]',
                '[[assets]] "orphan" is not referenced by any [[packages]] entry',
            ):
                self.assertIn(snippet, joined, out)

        # 3) More than 8 [[assets]].
        nine_assets = "".join(f'[[assets]]\nname = "p{i}"\nmount = "m{i}"\n\n' for i in range(9))
        nine_toml = self._base_app_toml(
            nine_assets
            + '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nentry = "bin/sky"\n'
        )
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, nine_toml)
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            self.assertIn("at most 8 asset packs", "\n".join(errors), out)

    def test_reject_invalid_gzla_contents_and_schema4_collisions(self):
        toml = self._base_app_toml(
            '[[assets]]\nname = "common"\nmount = "assets"\n\n'
            '[[assets]]\nname = "hd"\nmount = "assets/hd"\n\n'
            '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nentry = "bin/sky"\nassets = ["common", "hd"]\n\n'
            '[[packages]]\ntarget = "wasm32-unknown-emscripten"\ntier = "full"\nentry = "index.html"\nassets = ["common"]\n'
        )
        # 1) Bad asset.json (version/target/tier), forbidden manifest.json & .gizlet/, symlink, bad CHECKSUMS, wrong filename.
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, toml)
            write_gzla(
                tmp,
                "io.gizlet.sky-asset-common.gzla",
                {"schema": 1, "id": "io.gizlet.sky", "name": "common", "mount": "assets", "version": "0.1.0", "target": "x", "tier": "lite"},
                {"manifest.json": b"{}", ".gizlet/x": b"1", "ok.dat": b"abc"},
                checksums=b"0" * 64 + b"  asset.json\n",
                symlinks={"link.dat": "ok.dat"},
            )
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            joined = "\n".join(errors)
            for snippet in (
                "must not contain version",
                "must not contain target",
                "must not contain tier",
                "contains forbidden manifest.json",
                "writes to reserved .gizlet/ directory",
                "has a symbolic link",
                "should be named io.gizlet.sky-assets-common.gzla",
                "CHECKSUMS is missing",
            ):
                self.assertIn(snippet, joined, out)

        # 2) Tampered CHECKSUMS digest.
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, toml)
            meta = {"schema": 1, "id": "io.gizlet.sky", "name": "common", "mount": "assets"}
            bad_sums = (
                f"{'a' * 64}  asset.json\n"
                f"{'b' * 64}  ok.dat\n"
            ).encode("utf-8")
            write_gzla(tmp, "io.gizlet.sky-assets-common.gzla", meta, {"ok.dat": b"real"}, checksums=bad_sums)
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            self.assertIn("does not match archive bytes", "\n".join(errors), out)

        # 3) Cross-package path collisions (case collision with .gzl, collision between .gzla packs, file-vs-dir ancestor collision, hash mismatch, schema != 4, entry missing from .gzl).
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, toml)
            _, c_sz, c_sha = write_gzla(
                tmp,
                "io.gizlet.sky-assets-common.gzla",
                {"schema": 1, "id": "io.gizlet.sky", "name": "common", "mount": "assets"},
                {"HERO.PNG": b"1", "hd/dup.png": b"2", "fileanc/child.bin": b"3", "diranc": b"4"},
            )
            _, h_sz, h_sha = write_gzla(
                tmp,
                "io.gizlet.sky-assets-hd.gzla",
                {"schema": 1, "id": "io.gizlet.sky", "name": "hd", "mount": "assets/hd"},
                {"dup.png": b"2b"},
            )
            write_gzl(
                tmp,
                "io.gizlet.sky-0.1.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 4,
                    "kind": "app",
                    "id": "io.gizlet.sky",
                    "name": "Sky Merchant",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "entry": "bin/sky",
                    "assets": [
                        {"name": "common", "mount": "assets", "size": c_sz, "sha256": c_sha},
                        {"name": "hd", "mount": "assets/hd", "size": h_sz, "sha256": "0" * 64},
                    ],
                },
                {"assets/hero.png": b"clash", "assets/fileanc": b"file", "assets/diranc/sub.txt": b"sub"},
            )
            write_gzl(
                tmp,
                "io.gizlet.sky-0.1.0-wasm32-unknown-emscripten-full.gzl",
                {
                    "schema": 3,
                    "kind": "app",
                    "id": "io.gizlet.sky",
                    "name": "Sky Merchant",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "wasm32-unknown-emscripten",
                    "tier": "full",
                    "entry": "index.html",
                },
                {},
            )
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            joined = "\n".join(errors)
            for snippet in (
                'size/sha256 does not match dist/io.gizlet.sky-assets-hd.gzla',
                'path "assets/HERO.PNG" from dist/io.gizlet.sky-assets-common.gzla collides with',
                'path "assets/hd/dup.png" from dist/io.gizlet.sky-assets-hd.gzla collides with dist/io.gizlet.sky-assets-common.gzla',
                'path "assets/fileanc/child.bin" from dist/io.gizlet.sky-assets-common.gzla collides with file "assets/fileanc"',
                'file "assets/diranc" from dist/io.gizlet.sky-assets-common.gzla collides with a directory at the same path',
                'missing entry file "bin/sky"',
                'packages with [[assets]] must use schema 4',
            ):
                self.assertIn(snippet, joined, out)

    def test_reject_combined_limits_via_module(self):
        spec = importlib.util.spec_from_file_location("check_project_mod", SCRIPT)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        toml = self._base_app_toml(
            '[[assets]]\nname = "common"\nmount = "assets"\n\n'
            '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nentry = "bin/sky"\nassets = ["common"]\n\n'
            '[[packages]]\ntarget = "wasm32-unknown-emscripten"\ntier = "full"\nentry = "index.html"\nassets = ["common"]\n'
        )
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, toml)
            _, c_sz, c_sha = write_gzla(
                tmp,
                "io.gizlet.sky-assets-common.gzla",
                {"schema": 1, "id": "io.gizlet.sky", "name": "common", "mount": "assets"},
                {"a.bin": b"A" * 1000, "b.bin": b"B" * 1000, "c.bin": b"C" * 1000},
            )
            write_gzl(
                tmp,
                "io.gizlet.sky-0.1.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 4,
                    "kind": "app",
                    "id": "io.gizlet.sky",
                    "name": "Sky Merchant",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "entry": "bin/sky",
                    "assets": [{"name": "common", "mount": "assets", "size": c_sz, "sha256": c_sha}],
                },
                {"bin/sky": b"\x7fELF" * 200},
            )
            write_gzl(
                tmp,
                "io.gizlet.sky-0.1.0-wasm32-unknown-emscripten-full.gzl",
                {
                    "schema": 4,
                    "kind": "app",
                    "id": "io.gizlet.sky",
                    "name": "Sky Merchant",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "wasm32-unknown-emscripten",
                    "tier": "full",
                    "entry": "index.html",
                    "assets": [{"name": "common", "mount": "assets", "size": c_sz, "sha256": c_sha}],
                },
                {"index.html": b"<!doctype html>" * 100},
            )
            with (
                mock.patch.object(mod, "MAX_ENTRIES", 6),
                mock.patch.object(mod, "MAX_UNPACKED", 3500),
                mock.patch.object(mod, "MAX_PACKAGE_BYTES", 100),
                mock.patch.object(mod, "MAX_WEB_PACKAGE", 500),
            ):
                mod.findings.clear()
                parsed = mod.check_manifest(Path(tmp))
                self.assertIsNotNone(parsed)
                msgs = "\n".join(msg for lvl, _, msg in mod.findings if lvl == "error")
                for snippet in (
                    "larger than 2 GiB",
                    "larger than 512 MiB, the limit for a web asset pack",
                    "has more than 6 files",
                    "unpacks to more than 4 GiB",
                    "larger than 512 MiB, the limit for a web package",
                    "unpacks to more than 512 MiB, the limit for a web package",
                ):
                    self.assertIn(snippet, msgs, msgs)


LAUNCHER_TOML = """\
id = "dev.example.arcade-hall"
name = "Arcade Hall"
version = "0.2.0"
kind = "app"
category = "app"
subcategories = ["launcher"]
permissions = {permissions}
description = "A home screen for Gizlet OS that shows the installed games as arcade cabinets."
color = "#3b5bdb"
runtime = 1
icon = "store/icon.png"
cover = "store/cover.png"
screenshots = ["store/s1.png", "store/s2.png", "store/s3.png"]

[descriptions]
zh-CN = "把已安装的游戏摆成一排街机的质子 OS 主屏启动器。"

[about]
en = "store/about.en.md"
zh-CN = "store/about.zh-CN.md"

[[controls]]
button = "a"
action = "Play"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
entry = "bin/arcade-hall"
"""


def launcher_manifest(permissions):
    manifest = {
        "schema": 1,
        "id": "dev.example.arcade-hall",
        "name": "Arcade Hall",
        "version": "0.2.0",
        "runtime": 1,
        "target": "aarch64-unknown-linux-gnu",
        "tier": "lite",
        "entry": "bin/arcade-hall",
    }
    if permissions is not None:
        manifest["permissions"] = permissions
    return manifest


class CheckProjectPermissionsTests(unittest.TestCase):
    PACKAGE = "dev.example.arcade-hall-0.2.0-aarch64-unknown-linux-gnu-lite.gzl"

    def check(self, permissions, manifest_permissions=None, *, build=True, toml=LAUNCHER_TOML):
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, toml.format(permissions=json.dumps(permissions)))
            if build:
                write_gzl(tmp, self.PACKAGE, launcher_manifest(manifest_permissions), {"bin/arcade-hall": b"\x7fELF"})
            return run_check(tmp)

    def test_a_launcher_with_permissions_in_both_files_passes(self):
        declared = ["apps.read", "apps.launch", "status.read", "system.open"]
        # The order grants nothing more or less.
        code, errors, warnings, out = self.check(declared, list(reversed(declared)))
        self.assertEqual(code, 0, out)
        self.assertEqual(errors, [], out)
        self.assertEqual([w for w in warnings if " permissions " in w], [], out)

    def test_every_permission_is_known(self):
        code, errors, _, out = self.check(["apps.read"], ["apps.read"])
        self.assertEqual(code, 0, out)
        code, errors, _, out = self.check(["apps.read", "apps.write", "apps.read"], build=False)
        self.assertEqual(code, 1, out)
        joined = "\n".join(errors)
        self.assertIn("permissions[1] must be one of apps.read, apps.launch", joined, out)
        self.assertIn('permissions[2] "apps.read" is listed twice', joined, out)

    def test_a_package_must_declare_what_gizlet_toml_lists(self):
        code, errors, _, out = self.check(["apps.read", "apps.launch"], ["apps.read"])
        self.assertEqual(code, 1, out)
        self.assertIn('has permissions ["apps.read"] in its manifest.json, but gizlet.toml says ["apps.launch", "apps.read"]', "\n".join(errors), out)
        code, errors, _, out = self.check(["apps.read"], None)
        self.assertEqual(code, 1, out)
        self.assertIn("has permissions [] in its manifest.json", "\n".join(errors), out)
        code, errors, _, out = self.check(["apps.read"], ["apps.read", "apps.read"])
        self.assertEqual(code, 1, out)
        self.assertIn("lists a permission twice", "\n".join(errors), out)

    def test_only_apps_ask_for_permissions(self):
        toml = LAUNCHER_TOML.replace('kind = "app"\ncategory = "app"\nsubcategories = ["launcher"]\n', 'kind = "service"\n').replace('entry = "bin/arcade-hall"\n', 'entry = "bin/arcade-hall"\nsettings = "bin/settings"\n')
        code, errors, _, out = self.check(["apps.read"], build=False, toml=toml)
        self.assertEqual(code, 1, out)
        self.assertIn("permissions are for apps; a service cannot ask for them", "\n".join(errors), out)

    def test_a_launcher_without_the_apps_permissions_is_refused(self):
        code, errors, warnings, out = self.check(["status.read"], ["status.read"])
        self.assertEqual(code, 1, out)
        self.assertIn('the "launcher" subcategory needs "apps.read"', "\n".join(errors), out)

    def test_a_launcher_with_either_apps_permission_passes(self):
        for permissions in (["apps.read"], ["apps.launch", "status.read"]):
            code, errors, _, out = self.check(permissions, permissions)
            self.assertEqual(errors, [], out)

    def test_all_ten_permissions_and_portmaster_platform_are_supported(self):
        spec = importlib.util.spec_from_file_location("check_project_perms_mod", SCRIPT)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        expected_permissions = (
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
        self.assertEqual(mod.PERMISSIONS, expected_permissions)
        self.assertIn("portmaster", mod.GAME_PLATFORMS)

        declared = list(expected_permissions)
        code, errors, warnings, out = self.check(declared, list(reversed(declared)))
        self.assertEqual(code, 0, out)
        self.assertEqual(errors, [], out)
        self.assertEqual([w for w in warnings if " permissions " in w], [], out)

        code, errors, _, out = self.check(["apps.read", "assets.write"], build=False)
        self.assertEqual(code, 1, out)
        joined = "\n".join(errors)
        self.assertIn("assets.scan, store.install", joined, out)

    def test_store_installer_passes_with_zero_errors_and_warnings(self):
        installer_toml = """\
id = "io.gizlet.installer-port"
name = "Port Installer"
version = "0.1.0"
kind = "app"
category = "app"
subcategories = ["installer"]
platform = "native"
permissions = ["apps.read", "apps.launch", "assets.scan", "store.install"]
description = "Scans local storage for port game data and installs matching Gizlet Store shells on Gizlet OS."
color = "#2d5a7b"
runtime = 1
icon = "store/icon.png"
cover = "store/cover.png"
screenshots = ["store/s1.png", "store/s2.png", "store/s3.png"]

[descriptions]
zh-CN = "扫描本地存储中的移植游戏数据，并在质子 OS 上安装对应的商店游戏壳。"

[about]
en = "store/about.en.md"
zh-CN = "store/about.zh-CN.md"

[[controls]]
button = "a"
action = "Install or launch"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
entry = "bin/installer"
"""
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, installer_toml)
            write_gzl(
                tmp,
                "io.gizlet.installer-port-0.1.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 3,
                    "kind": "app",
                    "platform": "native",
                    "id": "io.gizlet.installer-port",
                    "name": "Port Installer",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "entry": "bin/installer",
                    "permissions": ["store.install", "assets.scan", "apps.launch", "apps.read"],
                },
                {"bin/installer": b"\x7fELF"},
            )
            code, errors, warnings, out = run_check(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(errors, [], out)
            self.assertEqual(warnings, [], out)

            # Mismatched assets.scan / store.install between gizlet.toml and manifest.json must fail.
            write_gzl(
                tmp,
                "io.gizlet.installer-port-0.1.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 3,
                    "kind": "app",
                    "platform": "native",
                    "id": "io.gizlet.installer-port",
                    "name": "Port Installer",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "entry": "bin/installer",
                    "permissions": ["apps.read", "apps.launch"],
                },
                {"bin/installer": b"\x7fELF"},
            )
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            self.assertIn("assets.scan", "\n".join(errors), out)
            self.assertIn("store.install", "\n".join(errors), out)

    def test_installer_subcategory_is_app_only(self):
        game_toml = LAUNCHER_TOML.replace('category = "app"\nsubcategories = ["launcher"]\n', 'category = "game"\nsubcategories = ["installer"]\n')
        code, errors, _, out = self.check(["assets.scan", "store.install"], build=False, toml=game_toml)
        self.assertEqual(code, 1, out)
        self.assertIn("subcategories[0] must be one of", "\n".join(errors), out)
        self.assertIn("for game", "\n".join(errors), out)

        svc_toml = LAUNCHER_TOML.replace(
            'kind = "app"\ncategory = "app"\nsubcategories = ["launcher"]\n',
            'kind = "service"\nsubcategories = ["installer"]\n',
        ).replace('entry = "bin/arcade-hall"\n', 'entry = "bin/arcade-hall"\nsettings = "bin/settings"\n')
        code, errors, _, out = self.check(["assets.scan"], build=False, toml=svc_toml)
        self.assertEqual(code, 1, out)
        joined = "\n".join(errors)
        self.assertIn("subcategories[0] must be one of", joined, out)
        self.assertIn("for service", joined, out)
        self.assertIn("permissions are for apps; a service cannot ask for them", joined, out)



class CheckProjectInputTests(unittest.TestCase):
    """Apps read their controls through gizlet-device-input, directly or through rayui or game-kit-host."""

    def check(self, cargo_toml):
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, LAUNCHER_TOML.format(permissions=json.dumps(["apps.read", "apps.launch"])))
            (Path(tmp) / "Cargo.toml").write_text(cargo_toml, encoding="utf-8")
            subprocess.run(["git", "-C", tmp, "add", "Cargo.toml"], check=True)
            _, _, warnings, out = run_check(tmp)
            return [w for w in warnings if "controls through gizlet-device-input" in w], out

    def test_device_input_rayui_and_game_kit_are_accepted_at_any_pin(self):
        for dependency in (
            'gizlet-device-input = { git = "https://github.com/gizlet/device-input", tag = "v2.1.0" }',
            'rayui = { git = "https://github.com/gizlet/rayui", tag = "v0.9.4" }',
            'rayui = { git = "https://github.com/gizlet/rayui", rev = "0a83c5f" }',
            'game-kit-host = { git = "https://github.com/gizlet/game-kit", tag = "v0.3.1", features = ["input"] }',
        ):
            warned, out = self.check(f'[package]\nname = "demo"\n\n[dependencies]\n{dependency}\n')
            self.assertEqual(warned, [], out)
        warned, out = self.check('[package]\nname = "demo"\n\n[dependencies.rayui]\ngit = "https://github.com/gizlet/rayui"\nbranch = "main"\n')
        self.assertEqual(warned, [], out)

    def test_an_app_without_device_input_is_warned(self):
        warned, out = self.check('[package]\nname = "demo"\n\n[dependencies]\nraylib-sys = "5"\n')
        self.assertEqual(len(warned), 1, out)


def run_test_detect_cli(project_dir, scan_path, *extra_args):
    cmd = [sys.executable, str(SCRIPT), "--test-detect", str(scan_path), *extra_args, str(project_dir)]
    return subprocess.run(cmd, capture_output=True, text=True)


class CheckProjectSchema5Tests(unittest.TestCase):
    def _base_app_toml(self, extra_toml, top_extra=""):
        return (
            'id = "io.gizlet.pm-demo"\n'
            'name = "Schema 5 Demo"\n'
            'version = "0.1.0"\n'
            'kind = "app"\n'
            'category = "game"\n'
            + top_extra
            + 'subcategories = ["action"]\n'
            'description = "A Schema 5 demo exercising local asset slots, optional DLCs, and detect rules."\n'
            'color = "#2d5a7b"\n'
            'runtime = 1\n'
            'icon = "store/icon.png"\n'
            'cover = "store/cover.png"\n'
            'screenshots = ["store/s1.png", "store/s2.png", "store/s3.png"]\n\n'
            '[descriptions]\n'
            'zh-CN = "测试 Schema 5 本地资源槽位、可选 DLC 与检测规则的示例应用。"\n\n'
            '[about]\n'
            'en = "store/about.en.md"\n'
            'zh-CN = "store/about.zh-CN.md"\n\n'
            '[[controls]]\n'
            'button = "a"\n'
            'action = "Confirm"\n\n'
            + extra_toml
        )

    def test_valid_port_platform_direct_runner_and_native(self):
        # 1) Direct-runner Schema 5 port shell (Type 2, zero script, no port.sqfs)
        runner_toml = self._base_app_toml(
            '[[assets]]\n'
            'name = "game"\n'
            'title = "Game Pack"\n'
            'titles = { zh-CN = "游戏数据包" }\n'
            'mount = "data/game.pck"\n'
            'kind = "file"\n'
            'download = false\n'
            'required = true\n\n'
            '[[assets.detect]]\n'
            'extensions = [".pck"]\n'
            'checks = [{ offset = 0, equals = "GDPC" }]\n\n'
            '[[packages]]\n'
            'target = "aarch64-unknown-linux-gnu"\n'
            'tier = "lite"\n'
            'runner = "github.com/gizlet/runtime-godot4"\n'
            'entry = "data/game.pck"\n'
            'args = ["--gptk=controls.gptk"]\n'
            'assets = ["game"]\n',
            top_extra='platform = "port"\n',
        )
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, runner_toml)
            write_gzl(
                tmp,
                "io.gizlet.pm-demo-0.1.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 5,
                    "kind": "app",
                    "platform": "port",
                    "id": "io.gizlet.pm-demo",
                    "name": "Schema 5 Demo",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "runner": "github.com/gizlet/runtime-godot4",
                    "entry": "data/game.pck",
                    "args": ["--gptk=controls.gptk"],
                    "assets": [
                        {
                            "name": "game",
                            "title": "Game Pack",
                            "titles": {"zh-CN": "游戏数据包"},
                            "kind": "file",
                            "mount": "data/game.pck",
                            "download": False,
                            "required": True,
                            "detect": [{"extensions": [".pck"], "checks": [{"offset": 0, "equals": "GDPC"}]}],
                        }
                    ],
                },
                {"controls.gptk": b"a = space\n"},
            )
            code, errors, warnings, out = run_check(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(errors, [], out)
            self.assertEqual(warnings, [], out)

        # 2) Native Schema 5 port shell with runtimes[] (Type 3, no runner)
        native_toml = self._base_app_toml(
            '[[assets]]\n'
            'name = "gamedata"\n'
            'title = "Game Data"\n'
            'titles = { zh-CN = "游戏数据" }\n'
            'mount = "gamedata"\n'
            'kind = "dir"\n'
            'download = false\n'
            'required = true\n\n'
            '[[assets.detect]]\n'
            'dirs = ["sample"]\n'
            'files = ["game.exe"]\n\n'
            '[[packages]]\n'
            'target = "aarch64-unknown-linux-gnu"\n'
            'tier = "lite"\n'
            'entry = "bin/launch"\n'
            'runtimes = ["github.com/gizlet/runtime-mono", "github.com/gizlet/runtime-westonpack"]\n'
            'assets = ["gamedata"]\n',
            top_extra='platform = "port"\n',
        )
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, native_toml)
            write_gzl(
                tmp,
                "io.gizlet.pm-demo-0.1.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 5,
                    "kind": "app",
                    "platform": "port",
                    "id": "io.gizlet.pm-demo",
                    "name": "Schema 5 Demo",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "entry": "bin/launch",
                    "runtimes": ["github.com/gizlet/runtime-mono", "github.com/gizlet/runtime-westonpack"],
                    "assets": [
                        {
                            "name": "gamedata",
                            "title": "Game Data",
                            "titles": {"zh-CN": "游戏数据"},
                            "kind": "dir",
                            "mount": "gamedata",
                            "download": False,
                            "required": True,
                            "detect": [{"dirs": ["sample"], "files": ["game.exe"]}],
                        }
                    ],
                },
                {"bin/launch": b"\x7fELF" + b"\x00" * 60},
            )
            code, errors, warnings, out = run_check(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(errors, [], out)
            self.assertTrue(all("wasm32-unknown-emscripten" in w for w in warnings), warnings)

    def test_valid_schema5_portmaster_shell_with_optional_dlc_and_rom_shell(self):
        # 1) PortMaster shell with download=false root slot + hosted optional DLC (required=false)
        pm_toml = self._base_app_toml(
            '[[assets]]\n'
            'name = "gamedata"\n'
            'title = "Game Data"\n'
            'titles = { zh-CN = "游戏数据" }\n'
            'mount = ""\n'
            'kind = "dir"\n'
            'download = false\n'
            'required = true\n\n'
            '[[assets.detect]]\n'
            'steam_app_id = 12120\n'
            'dirs = ["gtasa", "gtasa_zh", "GTA San Andreas"]\n'
            'files = ["libGTASA.so", "CINFO.BIN"]\n'
            'exclude = ["demo.flag"]\n'
            'checks = [{ file = "CINFO.BIN", min_bytes = 16, contains = "GTA", head_bytes = 4096 }]\n\n'
            '[[assets]]\n'
            'name = "zh-patch"\n'
            'title = "Chinese UI Pack"\n'
            'titles = { zh-CN = "简体中文扩展包" }\n'
            'mount = "patches/zh"\n'
            'download = true\n'
            'required = false\n\n'
            '[[packages]]\n'
            'target = "aarch64-unknown-linux-gnu"\n'
            'tier = "lite"\n'
            'runner = "github.com/gizlet/runtime-pm"\n'
            'entry = "port.sh"\n'
            'assets = ["gamedata", "zh-patch"]\n',
            top_extra='platform = "portmaster"\n',
        )
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, pm_toml)
            _, dlc_sz, dlc_sha = write_gzla(
                tmp,
                "io.gizlet.pm-demo-assets-zh-patch.gzla",
                {"schema": 1, "id": "io.gizlet.pm-demo", "name": "zh-patch", "mount": "patches/zh"},
                {"font.ttf": b"TTFDATA"},
            )
            write_gzl(
                tmp,
                "io.gizlet.pm-demo-0.1.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 5,
                    "kind": "app",
                    "platform": "portmaster",
                    "id": "io.gizlet.pm-demo",
                    "name": "Schema 5 Demo",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "runner": "github.com/gizlet/runtime-pm",
                    "entry": "port.sh",
                    "assets": [
                        {
                            "name": "gamedata",
                            "title": "Game Data",
                            "titles": {"zh-CN": "游戏数据"},
                            "kind": "dir",
                            "mount": "",
                            "download": False,
                            "required": True,
                            # Omit default head_bytes = 4096 to verify normalization parity with check.ts.
                            "detect": [
                                {
                                    "steam_app_id": 12120,
                                    "dirs": ["gtasa", "gtasa_zh", "GTA San Andreas"],
                                    "files": ["libGTASA.so", "CINFO.BIN"],
                                    "exclude": ["demo.flag"],
                                    "checks": [{"file": "CINFO.BIN", "min_bytes": 16, "contains": "GTA"}],
                                }
                            ],
                        },
                        {
                            "name": "zh-patch",
                            "title": "Chinese UI Pack",
                            "titles": {"zh-CN": "简体中文扩展包"},
                            "kind": "dir",
                            "mount": "patches/zh",
                            "download": True,
                            "required": False,
                            "size": dlc_sz,
                            "sha256": dlc_sha,
                        },
                    ],
                },
                {"port.sh": b"#!/bin/sh\necho ok\n"},
            )
            code, errors, warnings, out = run_check(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(errors, [], out)
            self.assertEqual(warnings, [], out)

        # 2) Single-file ROM shell: runner + entry targeting download=false file mount (no ROM in .gzl, no .gzla!)
        rom_toml = self._base_app_toml(
            '[[assets]]\n'
            'name = "rom"\n'
            'title = "GBA ROM"\n'
            'mount = "rom/castlevania.gba"\n'
            'kind = "file"\n'
            'download = false\n'
            'required = true\n\n'
            '[[assets.detect]]\n'
            'extensions = [".gba"]\n'
            'checks = [\n'
            '  { offset = 160, equals = "CASTLEVANIA2" },\n'
            '  { offset = 172, equals = ["A2CE", "A2CJ", "A2CP"] },\n'
            ']\n\n'
            '[[packages]]\n'
            'target = "aarch64-unknown-linux-gnu"\n'
            'tier = "lite"\n'
            'runner = "github.com/gizlet/runtime-rag"\n'
            'entry = "rom/castlevania.gba"\n'
            'args = ["--core", "mgba"]\n'
            'assets = ["rom"]\n',
            top_extra='platform = "gba"\n',
        )
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, rom_toml)
            write_gzl(
                tmp,
                "io.gizlet.pm-demo-0.1.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 5,
                    "kind": "app",
                    "platform": "gba",
                    "id": "io.gizlet.pm-demo",
                    "name": "Schema 5 Demo",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "runner": "github.com/gizlet/runtime-rag",
                    "entry": "rom/castlevania.gba",
                    "args": ["--core", "mgba"],
                    "assets": [
                        {
                            "name": "rom",
                            "title": "GBA ROM",
                            "kind": "file",
                            "mount": "rom/castlevania.gba",
                            "download": False,
                            "required": True,
                            "detect": [
                                {
                                    "extensions": [".gba"],
                                    "checks": [
                                        {"offset": 160, "equals": "CASTLEVANIA2"},
                                        {"offset": 172, "equals": ["A2CE", "A2CJ", "A2CP"]},
                                    ],
                                }
                            ],
                        }
                    ],
                },
                {},
            )
            code, errors, warnings, out = run_check(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(errors, [], out)
            self.assertEqual(warnings, [], out)

    def test_minimal_schema_auto_selection_4_vs_5(self):
        # One package uses only pure Schema 4 slot -> must be schema 4; second adds Schema 5 optional DLC -> must be schema 5.
        toml = self._base_app_toml(
            '[[assets]]\nname = "common"\nmount = "assets"\n\n'
            '[[assets]]\nname = "hd"\nmount = "assets/hd"\ntitle = "HD Pack"\nrequired = false\n\n'
            '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nentry = "bin/game"\nassets = ["common"]\n\n'
            '[[packages]]\ntarget = "wasm32-unknown-emscripten"\ntier = "full"\nentry = "index.html"\nassets = ["common", "hd"]\n'
        )
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, toml)
            _, c_sz, c_sha = write_gzla(
                tmp,
                "io.gizlet.pm-demo-assets-common.gzla",
                {"schema": 1, "id": "io.gizlet.pm-demo", "name": "common", "mount": "assets"},
                {"base.dat": b"BASE"},
            )
            _, h_sz, h_sha = write_gzla(
                tmp,
                "io.gizlet.pm-demo-assets-hd.gzla",
                {"schema": 1, "id": "io.gizlet.pm-demo", "name": "hd", "mount": "assets/hd"},
                {"hd.dat": b"HD"},
            )
            write_gzl(
                tmp,
                "io.gizlet.pm-demo-0.1.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 4,
                    "kind": "app",
                    "id": "io.gizlet.pm-demo",
                    "name": "Schema 5 Demo",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "entry": "bin/game",
                    "assets": [{"name": "common", "mount": "assets", "size": c_sz, "sha256": c_sha}],
                },
                {"bin/game": b"\x7fELF"},
            )
            write_gzl(
                tmp,
                "io.gizlet.pm-demo-0.1.0-wasm32-unknown-emscripten-full.gzl",
                {
                    "schema": 5,
                    "kind": "app",
                    "id": "io.gizlet.pm-demo",
                    "name": "Schema 5 Demo",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "wasm32-unknown-emscripten",
                    "tier": "full",
                    "entry": "index.html",
                    "assets": [
                        {"name": "common", "mount": "assets", "kind": "dir", "download": True, "required": True, "size": c_sz, "sha256": c_sha},
                        {"name": "hd", "title": "HD Pack", "mount": "assets/hd", "kind": "dir", "download": True, "required": False, "size": h_sz, "sha256": h_sha},
                    ],
                },
                {"index.html": b"<!doctype html>"},
            )
            code, errors, warnings, out = run_check(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(errors, [], out)
            self.assertEqual(warnings, [], out)

            # Using schema 4 on the Schema 5 package must fail.
            write_gzl(
                tmp,
                "io.gizlet.pm-demo-0.1.0-wasm32-unknown-emscripten-full.gzl",
                {
                    "schema": 4,
                    "kind": "app",
                    "id": "io.gizlet.pm-demo",
                    "name": "Schema 5 Demo",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "wasm32-unknown-emscripten",
                    "tier": "full",
                    "entry": "index.html",
                    "assets": [
                        {"name": "common", "mount": "assets", "size": c_sz, "sha256": c_sha},
                        {"name": "hd", "mount": "assets/hd", "size": h_sz, "sha256": h_sha},
                    ],
                },
                {"index.html": b"<!doctype html>"},
            )
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            self.assertIn("must use schema 5", "\n".join(errors), out)

    def test_reject_invalid_schema5_toml_rules_and_overlapping_mounts(self):
        bad_toml = self._base_app_toml(
            # 0: kind="file" with empty mount, bad download/required/title/titles, >4 detect rules
            '[[assets]]\n'
            'name = "badfile"\n'
            'kind = "file"\n'
            'download = "no"\n'
            'required = 1\n'
            'title = ""\n'
            'titles = { "bad_lang!" = "ok" }\n'
            '[[assets.detect]]\n'
            'extensions = [".GBA", ".gba", ".gba"]\n'
            'files = ["wrong.bin"]\n'
            'sha256 = ["not-a-sha"]\n'
            'checks = [\n'
            '  { file = "forbidden.bin", min_bytes = 20, max_bytes = 10 },\n'
            '  { offset = 10 },\n'
            '  { head_bytes = 128 },\n'
            '  { contains = "ok", head_bytes = 999999 },\n'
            '  {},\n'
            ']\n\n'
            # 1: kind="dir" with bad detect fields, check file not in files, bad offset/equals
            '[[assets]]\n'
            'name = "baddir"\n'
            'mount = "data"\n'
            'kind = "dir"\n'
            'download = false\n'
            '[[assets.detect]]\n'
            'extensions = [".nes"]\n'
            'steam_app_id = 0\n'
            'dirs = ["bad/seg"]\n'
            'files = ["a.bin", "a.bin"]\n'
            'root = "../escape"\n'
            'checks = [\n'
            '  { file = "not-in-files.bin", offset = 2000000, equals = ["x", "x"] },\n'
            '  { file = "a.bin" },\n'
            ']\n\n'
            # 2: overlapping local mount with baddir ("data" vs "data/sub")
            '[[assets]]\n'
            'name = "overlap"\n'
            'mount = "data/sub"\n'
            'download = false\n\n'
            '[[packages]]\n'
            'target = "aarch64-unknown-linux-gnu"\n'
            'tier = "lite"\n'
            'runner = "github.com/gizlet/runtime-pm"\n'
            'entry = "port.sh"\n'
            'assets = ["badfile", "baddir", "overlap"]\n',
            top_extra='platform = "portmaster"\n',
        )
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, bad_toml)
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            joined = "\n".join(errors)
            for snippet in (
                'assets[0].mount must be a non-empty relative path when kind = "file"',
                "assets[0].download must be true or false",
                "assets[0].required must be true or false",
                "assets[0].title must be a non-empty string",
                "assets[0].titles.bad_lang! is not a language tag",
                'assets[0].detect[0].files is only allowed when kind = "dir"',
                'assets[0].detect[0].extensions[0] ".GBA" must be a lowercase dot-prefixed extension',
                'assets[0].detect[0].extensions lists ".gba" twice',
                "assets[0].detect[0].sha256[0] must be 64 lowercase hex characters",
                "assets[0].detect[0].checks must be a list of at most 4 checks",
                'assets[1].detect[0].extensions is only allowed when kind = "file"',
                "assets[1].detect[0].steam_app_id must be a positive integer",
                'assets[1].detect[0].dirs[0] "bad/seg" must be a single-segment directory name',
                'assets[1].detect[0].files lists "a.bin" twice',
                'assets[1].detect[0].root "../escape"',
                'assets[1].detect[0].checks[0].file "not-in-files.bin" must appear in the rule\'s files list',
                "assets[1].detect[0].checks[0].offset must be an integer between 0 and 1048576",
                'assets[1].detect[0].checks[0].equals lists "x" twice',
                "assets[1].detect[0].checks[1] must specify at least one condition",
                'locally mountable slots "baddir" (mount "data") and "overlap" (mount "data/sub") have overlapping mount paths',
            ):
                self.assertIn(snippet, joined, out)

        # Also check > 4 detect rules and hosted kind = "file" rejection (requires download = false).
        five_rules = self._base_app_toml(
            '[[assets]]\nname = "rom"\nmount = "rom/g.gba"\nkind = "file"\ndownload = false\n'
            + "".join('[[assets.detect]]\nextensions = [".gba"]\n' for _ in range(5))
            + '[[assets]]\nname = "hostedfile"\nmount = "rom/h.gba"\nkind = "file"\n\n'
            + '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nrunner = "github.com/gizlet/runtime-rag"\nentry = "rom/g.gba"\nassets = ["rom", "hostedfile"]\n',
            top_extra='platform = "gba"\n',
        )
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, five_rules)
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            joined = "\n".join(errors)
            self.assertIn("assets[0].detect must be a list of at most 4 rules", joined, out)
            self.assertIn('assets[1]: kind = "file" requires download = false', joined, out)

    def test_reject_gzla_and_size_sha256_on_download_false_and_mount_collision(self):
        toml = self._base_app_toml(
            '[[assets]]\n'
            'name = "rom"\n'
            'mount = "rom/game.gba"\n'
            'kind = "file"\n'
            'download = false\n'
            'required = true\n\n'
            '[[packages]]\n'
            'target = "aarch64-unknown-linux-gnu"\n'
            'tier = "lite"\n'
            'runner = "github.com/gizlet/runtime-rag"\n'
            'entry = "rom/game.gba"\n'
            'assets = ["rom"]\n',
            top_extra='platform = "gba"\n',
        )
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, toml)
            # Unexpected .gzla for a download = false slot.
            write_gzla(
                tmp,
                "io.gizlet.pm-demo-assets-rom.gzla",
                {"schema": 1, "id": "io.gizlet.pm-demo", "name": "rom", "mount": "rom/game.gba"},
                {"dummy.bin": b"BAD"},
            )
            # Manifest illegally has size + sha256 on download = false slot, AND .gzl has colliding path rom/game.gba!
            write_gzl(
                tmp,
                "io.gizlet.pm-demo-0.1.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 5,
                    "kind": "app",
                    "platform": "gba",
                    "id": "io.gizlet.pm-demo",
                    "name": "Schema 5 Demo",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "runner": "github.com/gizlet/runtime-rag",
                    "entry": "rom/game.gba",
                    "assets": [
                        {
                            "name": "rom",
                            "kind": "file",
                            "mount": "rom/game.gba",
                            "download": False,
                            "required": True,
                            "size": 123,
                            "sha256": "a" * 64,
                        }
                    ],
                },
                {"rom/game.gba": b"CLASH"},
            )
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            joined = "\n".join(errors)
            self.assertIn("download = false and must not be packed or uploaded as a .gzla", joined, out)
            self.assertIn("has download = false and must not include size or sha256", joined, out)
            self.assertIn('local asset slot "rom" mount "rom/game.gba" collides with "rom/game.gba"', joined, out)

        # Native non-runner app CANNOT put its binary entry inside a download=false slot,
        # and a package with no assets CANNOT declare schema = 5.
        native_toml = self._base_app_toml(
            '[[assets]]\nname = "data"\nmount = ""\ndownload = false\n\n'
            '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nentry = "bin/game"\nassets = ["data"]\n\n'
            '[[packages]]\ntarget = "wasm32-unknown-emscripten"\ntier = "full"\nentry = "index.html"\n'
        )
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, native_toml)
            write_gzl(
                tmp,
                "io.gizlet.pm-demo-0.1.0-aarch64-unknown-linux-gnu-lite.gzl",
                {
                    "schema": 5,
                    "kind": "app",
                    "id": "io.gizlet.pm-demo",
                    "name": "Schema 5 Demo",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "aarch64-unknown-linux-gnu",
                    "tier": "lite",
                    "entry": "bin/game",
                    "assets": [{"name": "data", "kind": "dir", "mount": "", "download": False, "required": True}],
                },
                {},
            )
            write_gzl(
                tmp,
                "io.gizlet.pm-demo-0.1.0-wasm32-unknown-emscripten-full.gzl",
                {
                    "schema": 5,
                    "kind": "app",
                    "id": "io.gizlet.pm-demo",
                    "name": "Schema 5 Demo",
                    "version": "0.1.0",
                    "runtime": 1,
                    "target": "wasm32-unknown-emscripten",
                    "tier": "full",
                    "entry": "index.html",
                },
                {"index.html": b"<!doctype html>"},
            )
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            joined = "\n".join(errors)
            self.assertIn('missing entry file "bin/game"', joined, out)
            self.assertIn("has schema 5 in manifest.json, which requires non-empty assets", joined, out)

    def test_detect_cli_dir_file_zip_sfx_and_guards(self):
        rom_payload = b"\x00" * 160 + b"CASTLEVANIA2" + b"A2CJ" + b"\x01" * 1024
        rom_sha = hashlib.sha256(rom_payload).hexdigest()
        rom_head_sha = hashlib.sha256(rom_payload[:65536]).hexdigest()

        toml = self._base_app_toml(
            '[[assets]]\n'
            'name = "gamedata"\n'
            'mount = ""\n'
            'kind = "dir"\n'
            'download = false\n'
            '[[assets.detect]]\n'
            'dirs = ["myport"]\n'
            'files = ["game.exe", "sub/data.bin"]\n'
            'exclude = ["demo.txt"]\n'
            'root = "sub"\n'
            'checks = [\n'
            '  { file = "game.exe", zip_entries = ["main.lua", "conf.lua"] },\n'
            '  { file = "sub/data.bin", min_bytes = 8, max_bytes = 128, contains = "MAGIC_HDR", head_bytes = 64 },\n'
            ']\n\n'
            '[[assets]]\n'
            'name = "rom"\n'
            'mount = "rom/aos.gba"\n'
            'kind = "file"\n'
            'download = false\n'
            '[[assets.detect]]\n'
            'extensions = [".gba"]\n'
            f'sha256 = ["{rom_sha}"]\n'
            'checks = [\n'
            '  { offset = 160, equals = "CASTLEVANIA2" },\n'
            '  { offset = 172, equals = ["A2CE", "A2CJ"] },\n'
            f'  {{ head_sha256 = ["{rom_head_sha}"] }},\n'
            ']\n\n'
            '[[packages]]\n'
            'target = "aarch64-unknown-linux-gnu"\n'
            'tier = "lite"\n'
            'runner = "github.com/gizlet/runtime-pm"\n'
            'entry = "port.sh"\n'
            'assets = ["gamedata", "rom"]\n',
            top_extra='platform = "portmaster"\n',
        )
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "proj"
            proj.mkdir()
            init_project(proj, toml)

            scan_root = Path(tmp) / "tf2"
            # 1) Valid dir inside ports/MyPort (case-insensitive) with SFX PE+ZIP game.exe
            good_dir = scan_root / "ports" / "MyPort"
            (good_dir / "SUB").mkdir(parents=True)
            (good_dir / "SUB" / "DATA.BIN").write_bytes(b"prefix-MAGIC_HDR-payload")
            zip_buf = io.BytesIO()
            with zipfile.ZipFile(zip_buf, "w") as z:
                z.writestr("main.lua", b"print('hi')")
                z.writestr("conf.lua", b"function love.conf() end")
            # Prepend fake PE executable stub so game.exe is a self-extracting ZIP like Balatro.exe!
            (good_dir / "GAME.EXE").write_bytes(b"MZ" + b"\x90" * 510 + zip_buf.getvalue())

            # 2) Excluded dir (has demo.txt) -> must NOT match
            excl_dir = scan_root / "ports" / "MyPortDemo"
            (excl_dir / "sub").mkdir(parents=True)
            (excl_dir / "sub" / "data.bin").write_bytes(b"prefix-MAGIC_HDR-payload")
            (excl_dir / "game.exe").write_bytes(b"MZ" + b"\x90" * 510 + zip_buf.getvalue())
            (excl_dir / "demo.txt").write_bytes(b"demo")

            # 3) Valid single-ROM .zip (with non-ASCII Chinese filename + extra readme.txt)
            gba_dir = scan_root / "gba"
            gba_dir.mkdir(parents=True)
            with zipfile.ZipFile(gba_dir / "恶魔城.zip", "w", compression=zipfile.ZIP_DEFLATED) as z:
                z.writestr("readme.txt", b"info")
                z.writestr("恶魔城 晓月圆舞曲.GBA", rom_payload)

            # 4) Multi-ROM .zip (2 .gba entries) -> must NOT match
            with zipfile.ZipFile(gba_dir / "multi.zip", "w") as z:
                z.writestr("a.gba", rom_payload)
                z.writestr("b.gba", rom_payload)

            # 5) Nested .zip inside .zip -> must NOT match
            with zipfile.ZipFile(gba_dir / "nested.zip", "w") as z:
                z.writestr("a.gba", rom_payload)
                z.writestr("inner.zip", b"PK\x05\x06" + b"\x00" * 18)

            # 6) Symlink inside .zip -> must NOT match
            with zipfile.ZipFile(gba_dir / "symlink.zip", "w") as z:
                z.writestr("a.gba", rom_payload)
                zi = zipfile.ZipInfo("link.txt")
                zi.create_system = 3
                zi.external_attr = 0o120777 << 16
                z.writestr(zi, b"a.gba")

            # 7) Bare file with uppercase extension .GBA + sibling .srm -> bare .GBA matches, .srm ignored
            (gba_dir / "BARE.GBA").write_bytes(rom_payload)
            (gba_dir / "BARE.srm").write_bytes(rom_payload)

            # 8) Symlink on disk -> must be skipped
            (gba_dir / "sym.gba").symlink_to(gba_dir / "BARE.GBA")

            res = run_test_detect_cli(proj, scan_root, "--json")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            data = json.loads(res.stdout)
            by_slot = {s["name"]: s for s in data["slots"]}

            # Directory slot matched only MyPort (not MyPortDemo), with resolved root="SUB"
            self.assertEqual(len(by_slot["gamedata"]["matches"]), 1, data)
            self.assertEqual(Path(by_slot["gamedata"]["matches"][0]["path"]).name, "MyPort")
            self.assertEqual(by_slot["gamedata"]["matches"][0]["root"], "SUB")

            # File slot matched exact 2 valid targets (恶魔城.zip + BARE.GBA), rejecting multi/nested/symlink/.srm/disk-symlink
            rom_matches = by_slot["rom"]["matches"]
            self.assertEqual(len(rom_matches), 2, rom_matches)
            matched_names = {(Path(m["path"]).name, m.get("zip_entry")) for m in rom_matches}
            self.assertEqual(
                matched_names,
                {
                    ("BARE.GBA", None),
                    ("恶魔城.zip", "恶魔城 晓月圆舞曲.GBA"),
                },
            )

            # Single-file scan directly against 恶魔城.zip with --slot rom
            res_single = run_test_detect_cli(proj, gba_dir / "恶魔城.zip", "--slot", "rom")
            self.assertEqual(res_single.returncode, 0, res_single.stderr + res_single.stdout)
            self.assertIn("恶魔城 晓月圆舞曲.GBA", res_single.stdout)

            # Empty directory -> exits 1 (NO MATCH)
            empty_dir = Path(tmp) / "empty"
            empty_dir.mkdir()
            res_empty = run_test_detect_cli(proj, empty_dir)
            self.assertEqual(res_empty.returncode, 1, res_empty.stdout)
            self.assertIn("NO MATCH", res_empty.stdout)

            # Zip-bomb guard: entry with declared uncompressed size > 64 MiB must be rejected without inflating.
            spec_mod = importlib.util.spec_from_file_location("asset_detect_mod", SCRIPT.with_name("asset_detect.py"))
            assert spec_mod and spec_mod.loader
            ad = importlib.util.module_from_spec(spec_mod)
            spec_mod.loader.exec_module(ad)
            with mock.patch.object(ad, "MAX_ZIP_ROM_BYTES", 512):
                report_capped = ad.scan_detect_rules(
                    [{"name": "rom", "kind": "file", "mount": "rom/aos.gba", "download": False, "required": True, "detect": [{"extensions": [".gba"], "checks": [{"offset": 160, "equals": "CASTLEVANIA2"}]}]}],
                    gba_dir / "恶魔城.zip",
                )
                self.assertEqual(report_capped["slots"][0]["matches"], [])


class CheckProjectStoreArtTests(unittest.TestCase):
    BASE_TOML = """\
id = "dev.example.art-demo"
name = "Art Demo"
version = "1.0.0"
kind = "app"
category = "game"
subcategories = ["arcade"]
description = "A handheld arcade game exercising dual-slot web and device Store art checks."
color = "#2d5a7b"
runtime = 1
icon = "store/icon.png"
cover = "store/cover.png"
pattern = "store/pattern.png"
screenshots = ["store/s1.png", "store/s2.png", "store/s3.png"]

{device_section}
[descriptions]
zh-CN = "用于测试双槽位网页与掌机商店图片校验的示例街机游戏。"

[about]
en = "store/about.en.md"
zh-CN = "store/about.zh-CN.md"

[[controls]]
button = "a"
action = "Action"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
runner = "github.com/gizlet/runtime-bunjs"
entry = "index.js"
"""

    VALID_DEVICE = """\
[device]
icon = "store/device/icon-128.png"
cover = "store/device/cover-640x360.png"
screenshots = [
  "store/device/screenshot-1-640x480.png",
  "store/device/screenshot-2-640x480.png",
  "store/device/screenshot-3-640x480.png",
]
"""

    def _write_device_pngs(self, root, *, icon=DEVICE_ICON_PNG, cover=DEVICE_COVER_PNG, shots=None):
        dev = Path(root) / "store" / "device"
        dev.mkdir(parents=True, exist_ok=True)
        if icon is not None:
            (dev / "icon-128.png").write_bytes(icon)
        if cover is not None:
            (dev / "cover-640x360.png").write_bytes(cover)
        shot_list = shots if shots is not None else [DEVICE_SHOT_PNG, DEVICE_SHOT_PNG, DEVICE_SHOT_PNG]
        for idx, data in enumerate(shot_list, start=1):
            (dev / f"screenshot-{idx}-640x480.png").write_bytes(data)

    def test_valid_dual_slot_art_and_pattern_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, self.BASE_TOML.format(device_section=self.VALID_DEVICE), auto_device_art=False)
            self._write_device_pngs(tmp)
            code, errors, warnings, out = run_check(tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(errors, [], out)
            self.assertEqual(warnings, [], out)

    def test_reject_missing_device_table_and_pairing_mismatches(self):
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, self.BASE_TOML.format(device_section=""), auto_device_art=False)
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            joined = "\n".join(errors)
            self.assertIn("[device]", joined, out)
            self.assertIn("prepare-art.py", joined, out)

        bad_device = """\
[device]
icon = "store/device/icon-128.jpg"
screenshots = ["store/device/screenshot-1-640x480.png"]
extra = "nope"
"""
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, self.BASE_TOML.format(device_section=bad_device), auto_device_art=False)
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            joined = "\n".join(errors)
            self.assertIn("[device] has unknown field(s): extra", joined, out)
            self.assertIn("[device].icon must be a .png path", joined, out)
            self.assertIn("[device].cover is required", joined, out)
            self.assertIn("[device].screenshots must have 3 item(s)", joined, out)

    def test_reject_wrong_dimensions_spoofed_bytes_and_rounded_icon(self):
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, self.BASE_TOML.format(device_section=self.VALID_DEVICE), auto_device_art=False)
            self._write_device_pngs(
                tmp,
                icon=make_png(256, 256),  # wrong handheld icon size
                cover=make_jpeg(640, 360),  # spoofed JPEG with .png extension
                shots=[make_png(1024, 768), DEVICE_SHOT_PNG, DEVICE_SHOT_PNG],  # wrong handheld shot size
            )
            # Also give top-level icon rounded transparent corners and oversize pattern (> 1024)
            (Path(tmp) / "store" / "icon.png").write_bytes(make_png(512, 512, rgba_corner_alpha=0))
            (Path(tmp) / "store" / "pattern.png").write_bytes(make_png(128, 64))
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            joined = "\n".join(errors)
            self.assertIn("exact 128x128 PNG", joined, out)
            self.assertIn("extension .png but its bytes are JPEG", joined, out)
            self.assertIn("exact 640x480 PNG", joined, out)
            self.assertIn("rounded corners", joined, out)
            self.assertIn("square (1:1) between 64x64 and 1024x1024", joined, out)

    def test_reject_oversized_device_icon_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            init_project(tmp, self.BASE_TOML.format(device_section=self.VALID_DEVICE), auto_device_art=False)
            # Pad a valid 128x128 PNG with an ancillary tEXt chunk to exceed 512 KiB.
            base = DEVICE_ICON_PNG
            pad_data = b"pad\x00" + (b"X" * (520 * 1024))
            pad_chunk = (
                struct.pack(">I", len(pad_data))
                + b"tEXt"
                + pad_data
                + struct.pack(">I", zlib.crc32(b"tEXt" + pad_data) & 0xFFFFFFFF)
            )
            big_png = base[:-12] + pad_chunk + base[-12:]
            self._write_device_pngs(tmp, icon=big_png)
            code, errors, _, out = run_check(tmp)
            self.assertEqual(code, 1, out)
            self.assertIn("over the 512 KiB limit", "\n".join(errors), out)


if __name__ == "__main__":
    unittest.main()
