#!/usr/bin/env python3
"""Unit tests for store_art.py and prepare-art.py."""

from __future__ import annotations

import contextlib
import importlib.util
import io
from pathlib import Path
import struct
import tempfile
import tomllib
import unittest
import zlib

SCRIPTS_DIR = Path(__file__).resolve().parent


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS_DIR / filename)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


STORE_ART = _load("gizlet_store_art_test", "store_art.py")
PREPARE_ART = _load("gizlet_prepare_art_test", "prepare-art.py")


def make_png(width: int, height: int, *, rgb: tuple[int, int, int] = (32, 96, 160)) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    pixel = bytes(rgb)
    raw = b"".join(b"\x00" + pixel * width for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, 1))
        + chunk(b"IEND", b"")
    )


def make_jpeg(width: int, height: int) -> bytes:
    sof0 = struct.pack(">BHHBB", 8, height, width, 1, 1) + b"\x11\x00"
    return b"\xff\xd8\xff\xc0" + struct.pack(">H", len(sof0) + 2) + sof0 + b"\xff\xd9"


def make_webp_vp8(width: int, height: int) -> bytes:
    payload = b"\x00\x00\x00\x9d\x01\x2a" + struct.pack("<HH", width, height)
    body = b"WEBP" + b"VP8 " + struct.pack("<I", len(payload)) + payload
    return b"RIFF" + struct.pack("<I", len(body)) + body


def make_webp_vp8l(width: int, height: int) -> bytes:
    bits = ((width - 1) & 0x3FFF) | (((height - 1) & 0x3FFF) << 14)
    payload = b"\x2f" + struct.pack("<I", bits)
    body = b"WEBP" + b"VP8L" + struct.pack("<I", len(payload)) + payload
    return b"RIFF" + struct.pack("<I", len(body)) + body


def make_webp_vp8x(width: int, height: int) -> bytes:
    payload = b"\x00\x00\x00\x00" + (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
    body = b"WEBP" + b"VP8X" + struct.pack("<I", len(payload)) + payload
    return b"RIFF" + struct.pack("<I", len(body)) + body


class StoreArtInspectionTests(unittest.TestCase):
    def test_inspect_png_jpeg_webp_and_reject_corrupt(self):
        self.assertEqual(STORE_ART.inspect_image_bytes(make_png(512, 512)), ("png", 512, 512))
        self.assertEqual(STORE_ART.inspect_image_bytes(make_jpeg(1280, 720)), ("jpeg", 1280, 720))
        self.assertEqual(STORE_ART.inspect_image_bytes(make_webp_vp8(640, 480)), ("webp", 640, 480))
        self.assertEqual(STORE_ART.inspect_image_bytes(make_webp_vp8l(256, 256)), ("webp", 256, 256))
        self.assertEqual(STORE_ART.inspect_image_bytes(make_webp_vp8x(1920, 1080)), ("webp", 1920, 1080))
        # Truncated PNG missing IEND is rejected
        self.assertIsNone(STORE_ART.inspect_image_bytes(make_png(128, 128)[:-12]))
        self.assertIsNone(STORE_ART.inspect_image_bytes(b"not an image"))

    def test_validate_image_bytes_roles_and_spoofing(self):
        _, errs = STORE_ART.validate_image_bytes("store/device/icon-128.png", make_png(128, 128), ["device.icon"])
        self.assertEqual(errs, [])

        _, errs = STORE_ART.validate_image_bytes("store/device/icon-128.png", make_jpeg(128, 128), ["device.icon"])
        self.assertTrue(any("extension .png but its bytes are JPEG" in e for e in errs))
        self.assertTrue(any("must be a PNG image" in e for e in errs))

        _, errs = STORE_ART.validate_image_bytes("store/pattern.jpg", make_jpeg(256, 256), ["pattern"])
        self.assertTrue(any("must be PNG or WEBP" in e for e in errs))

        _, errs = STORE_ART.validate_image_bytes("store/icon.png", make_png(2048, 2048), ["icon"])
        self.assertTrue(any("between 256x256 and 1024x1024" in e for e in errs))


class PrepareArtTests(unittest.TestCase):
    SAMPLE_TOML = """\
# Top comment preserved
id = "dev.example.snail"
name = "Rocket Snail"
version = "0.1.0"
icon = "store/icon.png"
cover = "store/cover.png"
pattern = "store/pattern.png"
screenshots = ["store/s1.png", "store/s2.png", "store/s3.png"]

[descriptions]
zh-CN = "火箭蜗牛"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
entry = "bin/snail"
"""

    def test_generate_device_art_updates_toml_and_validates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "gizlet.toml").write_text(self.SAMPLE_TOML, encoding="utf-8")
            store = root / "store"
            store.mkdir()
            (store / "icon.png").write_bytes(make_png(512, 512, rgb=(200, 40, 40)))
            (store / "cover.png").write_bytes(make_png(1280, 720, rgb=(40, 160, 40)))
            (store / "pattern.png").write_bytes(make_png(256, 256, rgb=(80, 80, 200)))
            for idx in (1, 2, 3):
                (store / f"s{idx}.png").write_bytes(make_png(1024, 768, rgb=(20 * idx, 100, 180)))

            # --check fails before running prepare-art.py
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc_before = PREPARE_ART.main(["--check", str(root)])
            self.assertEqual(rc_before, 1)
            self.assertIn("[device]", err.getvalue())

            # Run prepare-art.py to generate all handheld PNGs and update gizlet.toml
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = PREPARE_ART.main([str(root)])
            self.assertEqual(rc, 0, out.getvalue() + err.getvalue())
            self.assertIn("Updated [device] in gizlet.toml.", out.getvalue())

            # Verify comments preserved and [device] parsed cleanly
            new_text = (root / "gizlet.toml").read_text(encoding="utf-8")
            self.assertIn("# Top comment preserved", new_text)
            parsed = tomllib.loads(new_text)
            self.assertEqual(
                parsed["device"],
                {
                    "icon": "store/device/icon-128.png",
                    "cover": "store/device/cover-640x360.png",
                    "screenshots": [
                        "store/device/screenshot-1-640x480.png",
                        "store/device/screenshot-2-640x480.png",
                        "store/device/screenshot-3-640x480.png",
                    ],
                },
            )
            self.assertEqual(
                STORE_ART.inspect_image_bytes((root / "store/device/icon-128.png").read_bytes()),
                ("png", 128, 128),
            )
            self.assertEqual(
                STORE_ART.inspect_image_bytes((root / "store/device/cover-640x360.png").read_bytes()),
                ("png", 640, 360),
            )
            for idx in (1, 2, 3):
                self.assertEqual(
                    STORE_ART.inspect_image_bytes((root / f"store/device/screenshot-{idx}-640x480.png").read_bytes()),
                    ("png", 640, 480),
                )

            # --check now passes
            out_chk = io.StringIO()
            with contextlib.redirect_stdout(out_chk):
                self.assertEqual(PREPARE_ART.main(["--check", str(root)]), 0)
            self.assertIn("passed validation", out_chk.getvalue())

            # --if-missing keeps valid custom handheld PNGs untouched
            custom_icon = make_png(128, 128, rgb=(1, 2, 3))
            (root / "store/device/icon-128.png").write_bytes(custom_icon)
            out_keep = io.StringIO()
            with contextlib.redirect_stdout(out_keep):
                self.assertEqual(PREPARE_ART.main(["--if-missing", str(root)]), 0)
            self.assertEqual((root / "store/device/icon-128.png").read_bytes(), custom_icon)
            self.assertIn("Kept store/device/icon-128.png", out_keep.getvalue())

    def test_replaces_existing_device_section_and_respects_custom_paths(self):
        toml = """\
id = "dev.example.custom"
name = "Custom"
version = "0.1.0"
icon = "store/icon.png"
cover = "store/cover.png"

[device]
icon = "art/custom-handheld-icon.png"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
entry = "bin/custom"
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "gizlet.toml").write_text(toml, encoding="utf-8")
            (root / "store").mkdir()
            (root / "store/icon.png").write_bytes(make_png(512, 512))
            (root / "store/cover.png").write_bytes(make_png(1920, 1080))

            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = PREPARE_ART.main([str(root)])
            self.assertEqual(rc, 0, out.getvalue() + err.getvalue())
            parsed = tomllib.loads((root / "gizlet.toml").read_text(encoding="utf-8"))
            self.assertEqual(parsed["device"]["icon"], "art/custom-handheld-icon.png")
            self.assertEqual(parsed["device"]["cover"], "store/device/cover-640x360.png")
            self.assertEqual(
                STORE_ART.inspect_image_bytes((root / "art/custom-handheld-icon.png").read_bytes()),
                ("png", 128, 128),
            )
            self.assertEqual(
                STORE_ART.inspect_image_bytes((root / "store/device/cover-640x360.png").read_bytes()),
                ("png", 640, 360),
            )

    def test_no_toml_flag_does_not_edit_gizlet_toml(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            toml = 'id = "dev.example.notoml"\nname = "NoToml"\nversion = "0.1.0"\nicon = "store/icon.png"\n'
            (root / "gizlet.toml").write_text(toml, encoding="utf-8")
            (root / "store").mkdir()
            (root / "store/icon.png").write_bytes(make_png(256, 256))

            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = PREPARE_ART.main(["--no-toml", str(root)])
            self.assertEqual(rc, 0, out.getvalue() + err.getvalue())
            self.assertEqual((root / "gizlet.toml").read_text(encoding="utf-8"), toml)
            self.assertTrue((root / "store/device/icon-128.png").is_file())


if __name__ == "__main__":
    unittest.main()
