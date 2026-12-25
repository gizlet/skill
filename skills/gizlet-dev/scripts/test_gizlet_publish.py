#!/usr/bin/env python3
"""Unit tests for gizlet-publish.py (zero-copy ZIP patching, 4-step upload, sync stable pointer)."""

from __future__ import annotations

import contextlib
import hashlib
import http.server
import importlib.util
import io
import json
import os
from pathlib import Path
import struct
import tempfile
import threading
import unittest
import zipfile
import zlib

SCRIPT = Path(__file__).with_name("gizlet-publish.py")
SPEC = importlib.util.spec_from_file_location("gizlet_publish", SCRIPT)
assert SPEC and SPEC.loader
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


def make_gzl(
    path: Path,
    *,
    app_id: str = "io.gizlet.demo",
    version: str = "0.2.4",
    target: str = "aarch64-unknown-linux-gnu",
    tier: str = "lite",
    extra_files: int = 0,
    compress: bool = True,
    with_data_descriptor: bool = False,
) -> Path:
    manifest = {
        "schema": 2,
        "kind": "app",
        "id": app_id,
        "name": "测试应用 Demo",
        "version": version,
        "runtime": 1,
        "target": target,
        "tier": tier,
        "entry": "bin/game",
    }
    manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    bin_bytes = b"\x7fELF" + b"\x00" * 60 + b"payload-binary-data" * 16
    entries: list[tuple[str, bytes, int]] = [("bin/game", bin_bytes, 0o100755 << 16)]
    for i in range(extra_files):
        entries.append((f"assets/f{i:04d}.dat", f"asset-{i}".encode("utf-8"), 0o100644 << 16))
    checksum_lines = [f"{hashlib.sha256(manifest_bytes).hexdigest()}  manifest.json"]
    for name, data, _ in entries:
        checksum_lines.append(f"{hashlib.sha256(data).hexdigest()}  {name}")
    checksums_bytes = ("\n".join(checksum_lines) + "\n").encode("utf-8")

    if with_data_descriptor:
        # Manually craft a ZIP with bit 3 data descriptor on bin/game and deflated manifest/CHECKSUMS.
        buf = bytearray()
        cds = []

        def add_raw(name: str, data: bytes, external: int, use_dd: bool, deflate: bool):
            name_b = name.encode("utf-8")
            crc = zlib.crc32(data) & 0xFFFFFFFF
            if deflate:
                comp = zlib.compressobj(6, zlib.DEFLATED, -zlib.MAX_WBITS)
                payload = comp.compress(data) + comp.flush()
                method = 8
            else:
                payload = data
                method = 0
            flags = 0x0008 if use_dd else 0
            off = len(buf)
            buf.extend(
                struct.pack(
                    "<IHHHHHIIIHH",
                    0x04034B50,
                    20,
                    flags,
                    method,
                    0x1234,
                    0x5678,
                    0 if use_dd else crc,
                    0 if use_dd else len(payload),
                    0 if use_dd else len(data),
                    len(name_b),
                    0,
                )
            )
            buf.extend(name_b)
            buf.extend(payload)
            if use_dd:
                buf.extend(struct.pack("<IIII", 0x08074B50, crc, len(payload), len(data)))
            cds.append(
                struct.pack(
                    "<IHHHHHHIIIHHHHHII",
                    0x02014B50,
                    (3 << 8) | 20,
                    20,
                    flags,
                    method,
                    0x1234,
                    0x5678,
                    crc,
                    len(payload),
                    len(data),
                    len(name_b),
                    0,
                    0,
                    0,
                    0,
                    external,
                    off,
                )
                + name_b
            )

        add_raw("bin/game", bin_bytes, 0o100755 << 16, True, compress)
        add_raw("manifest.json", manifest_bytes, 0o100644 << 16, False, compress)
        for name, data, ext in entries[1:]:
            add_raw(name, data, ext, False, compress)
        add_raw("CHECKSUMS", checksums_bytes, 0o100644 << 16, False, compress)
        cd_off = len(buf)
        cd_bytes = b"".join(cds)
        buf.extend(cd_bytes)
        buf.extend(struct.pack("<IHHHHIIH", 0x06054B50, 0, 0, len(cds), len(cds), len(cd_bytes), cd_off, 0))
        path.write_bytes(bytes(buf))
        return path

    method = zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
    with zipfile.ZipFile(path, "w", compression=method) as z:
        zi_bin = zipfile.ZipInfo("bin/game", date_time=(2026, 12, 12, 8, 30, 0))
        zi_bin.external_attr = 0o100755 << 16
        zi_bin.create_system = 3
        z.writestr(zi_bin, bin_bytes)

        zi_m = zipfile.ZipInfo("manifest.json", date_time=(2026, 12, 12, 8, 30, 0))
        zi_m.external_attr = 0o100644 << 16
        zi_m.create_system = 3
        z.writestr(zi_m, manifest_bytes)

        for name, data, ext in entries[1:]:
            zi = zipfile.ZipInfo(name, date_time=(2026, 12, 12, 8, 30, 0))
            zi.external_attr = ext
            zi.create_system = 3
            z.writestr(zi, data)

        zi_c = zipfile.ZipInfo("CHECKSUMS", date_time=(2026, 12, 12, 8, 30, 0))
        zi_c.external_attr = 0o100644 << 16
        zi_c.create_system = 3
        z.writestr(zi_c, checksums_bytes)
    return path


class PatchedZipTests(unittest.TestCase):
    def test_patches_version_checksums_preserves_0755_and_data_descriptors(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_gzl(Path(tmp) / "demo.gzl", version="0.2.4", compress=True, with_data_descriptor=True)
            patched = MOD.PatchedZip.open(p, "0.2.4-dev.53")
            self.assertTrue(patched.patched)
            # Read in small chunks to verify range slicing across file + tail segments
            chunks = []
            off = 0
            while off < patched.size:
                take = min(137, patched.size - off)
                chunks.append(patched.read_range(off, take))
                off += take
            assembled = b"".join(chunks)
            self.assertEqual(len(assembled), patched.size)
            self.assertEqual(hashlib.sha256(assembled).hexdigest(), patched.sha256)

            with zipfile.ZipFile(io.BytesIO(assembled)) as z:
                self.assertIsNone(z.testzip())
                manifest = json.loads(z.read("manifest.json").decode("utf-8"))
                self.assertEqual(manifest["version"], "0.2.4-dev.53")
                self.assertEqual(manifest["name"], "测试应用 Demo")
                info_bin = z.getinfo("bin/game")
                self.assertEqual(info_bin.external_attr >> 16, 0o100755)
                checksums = z.read("CHECKSUMS").decode("utf-8")
                expected_sum = hashlib.sha256(z.read("manifest.json")).hexdigest()
                self.assertIn(f"{expected_sum}  manifest.json", checksums)

    def test_noop_when_version_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_gzl(Path(tmp) / "same.gzl", version="0.2.4-dev.7")
            patched = MOD.PatchedZip.open(p, "0.2.4-dev.7")
            self.assertFalse(patched.patched)
            raw = p.read_bytes()
            self.assertEqual(patched.size, len(raw))
            self.assertEqual(patched.sha256, hashlib.sha256(raw).hexdigest())
            self.assertEqual(patched.read_range(0, patched.size), raw)

    def test_large_2000_file_archive_coalesces_segments(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_gzl(Path(tmp) / "many.gzl", version="1.0.0", extra_files=2000, compress=False)
            patched = MOD.PatchedZip.open(p, "1.0.0-dev.99")
            self.assertTrue(patched.patched)
            # 2000 contiguous entries between manifest.json and CHECKSUMS coalesce into <= 3 file spans + 1 mem tail
            self.assertLessEqual(len(patched._segments), 4)
            assembled = patched.read_range(0, patched.size)
            self.assertEqual(hashlib.sha256(assembled).hexdigest(), patched.sha256)
            with zipfile.ZipFile(io.BytesIO(assembled)) as z:
                self.assertIsNone(z.testzip())
                self.assertEqual(len(z.infolist()), 2003)
                self.assertEqual(json.loads(z.read("manifest.json"))["version"], "1.0.0-dev.99")

    def test_patches_version_and_schema4_assets_in_single_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_gzl(Path(tmp) / "demo.gzl", version="0.2.4", compress=True, with_data_descriptor=True)
            resolved = [
                {
                    "name": "common",
                    "mount": "assets",
                    "size": 131596288,
                    "sha256": "a" * 64,
                },
                {
                    "name": "hd",
                    "mount": "assets/hd",
                    "size": 4096,
                    "sha256": "b" * 64,
                },
            ]
            patched = MOD.PatchedZip.open(p, "0.2.4-dev.77", resolved)
            self.assertTrue(patched.patched)
            self.assertTrue(patched.patched_assets)
            assembled = patched.read_range(0, patched.size)
            self.assertEqual(hashlib.sha256(assembled).hexdigest(), patched.sha256)
            with zipfile.ZipFile(io.BytesIO(assembled)) as z:
                self.assertIsNone(z.testzip())
                manifest = json.loads(z.read("manifest.json").decode("utf-8"))
                self.assertEqual(manifest["schema"], 4)
                self.assertEqual(manifest["kind"], "app")
                self.assertEqual(manifest["version"], "0.2.4-dev.77")
                self.assertEqual(manifest["assets"], resolved)
                self.assertEqual(z.getinfo("bin/game").external_attr >> 16, 0o100755)
                expected_sum = hashlib.sha256(z.read("manifest.json")).hexdigest()
                self.assertIn(f"{expected_sum}  manifest.json", z.read("CHECKSUMS").decode("utf-8"))

            # Re-opening the already-patched bytes with the same version + assets is a strict no-op.
            p2 = Path(tmp) / "already_v4.gzl"
            p2.write_bytes(assembled)
            noop = MOD.PatchedZip.open(p2, "0.2.4-dev.77", resolved)
            self.assertFalse(noop.patched)
            self.assertFalse(noop.patched_assets)
            self.assertEqual(noop.sha256, patched.sha256)

            # Updating asset sha256 when version already matches still patches manifest + CHECKSUMS.
            resolved_updated = [{**resolved[0], "sha256": "c" * 64}, resolved[1]]
            updated = MOD.PatchedZip.open(p2, "0.2.4-dev.77", resolved_updated)
            self.assertTrue(updated.patched)
            self.assertTrue(updated.patched_assets)
            with zipfile.ZipFile(io.BytesIO(updated.read_range(0, updated.size))) as z:
                self.assertEqual(json.loads(z.read("manifest.json"))["assets"][0]["sha256"], "c" * 64)


class PackAssetsTests(unittest.TestCase):
    def _write_project(self, root: Path, extra_toml: str = ""):
        (root / "gizlet.toml").write_text(
            'id = "io.gizlet.sky"\nname = "Sky"\nversion = "0.1.0"\n'
            'hosted = "gizlet.io/alice/sky"\n\n'
            '[[assets]]\nname = "common"\nmount = "assets"\n\n'
            f"{extra_toml}"
            '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nentry = "bin/sky"\nassets = ["common"]\n',
            encoding="utf-8",
        )

    def test_pack_assets_is_deterministic_and_valid_schema1(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_project(root)
            src = root / "assets"
            (src / "music").mkdir(parents=True)
            (src / "sprite.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
            (src / "music" / "主题.txt").write_text("hello theme\n" * 20, encoding="utf-8")

            buf1 = io.StringIO()
            with contextlib.redirect_stdout(buf1):
                rc1 = MOD.main(["--project", str(root), "pack-assets", "--json"])
            self.assertEqual(rc1, 0)
            info1 = json.loads(buf1.getvalue())
            self.assertEqual(len(info1), 1)
            self.assertEqual(info1[0]["name"], "common")
            self.assertEqual(info1[0]["mount"], "assets")
            self.assertEqual(info1[0]["file"], "io.gizlet.sky-assets-common.gzla")
            gzla_path = root / "dist" / "io.gizlet.sky-assets-common.gzla"
            bytes1 = gzla_path.read_bytes()
            self.assertEqual(info1[0]["size"], len(bytes1))
            self.assertEqual(info1[0]["sha256"], hashlib.sha256(bytes1).hexdigest())

            # Mutate file mtimes and permissions -> second pack must still be byte-identical.
            os.utime(src / "sprite.png", (1_700_000_000, 1_700_000_000))
            (src / "music" / "主题.txt").chmod(0o755)
            out2 = root / "dist2"
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                rc2 = MOD.main(["--project", str(root), "pack-assets", "--out", str(out2), "--json"])
            self.assertEqual(rc2, 0)
            bytes2 = (out2 / "io.gizlet.sky-assets-common.gzla").read_bytes()
            self.assertEqual(bytes1, bytes2)

            # Inspect ZIP contents, asset.json, CHECKSUMS, timestamps, permissions, and UTF-8 flag.
            with zipfile.ZipFile(gzla_path) as z:
                self.assertIsNone(z.testzip())
                self.assertEqual(z.namelist(), ["asset.json", "CHECKSUMS", "music/主题.txt", "sprite.png"])
                meta = json.loads(z.read("asset.json").decode("utf-8"))
                self.assertEqual(meta, {"schema": 1, "id": "io.gizlet.sky", "name": "common", "mount": "assets"})
                for forbidden in ("version", "target", "tier"):
                    self.assertNotIn(forbidden, meta)
                for zi in z.infolist():
                    self.assertEqual(zi.date_time, (1980, 1, 1, 0, 0, 0))
                    self.assertEqual(zi.external_attr >> 16, 0o100644)
                self.assertEqual(z.getinfo("sprite.png").compress_type, zipfile.ZIP_STORED)
                self.assertEqual(z.getinfo("music/主题.txt").compress_type, zipfile.ZIP_DEFLATED)
                self.assertTrue(z.getinfo("music/主题.txt").flag_bits & 0x800)

                checksums = z.read("CHECKSUMS").decode("utf-8")
                expected_lines = [
                    f"{hashlib.sha256(z.read(name)).hexdigest()}  {name}"
                    for name in sorted(("asset.json", "music/主题.txt", "sprite.png"))
                ]
                self.assertEqual(checksums, "\n".join(expected_lines) + "\n")

    def test_pack_assets_supports_root_mount_and_source_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_project(
                root,
                extra_toml='[[assets]]\nname = "rootdata"\nmount = ""\n\n',
            )
            (root / "assets").mkdir()
            (root / "assets" / "a.dat").write_bytes(b"aaa")
            staging = root / "staging-root"
            staging.mkdir()
            (staging / "data.pak").write_bytes(b"pak-bytes")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = MOD.main([
                    "--project", str(root),
                    "pack-assets",
                    "--name", "rootdata",
                    "--src", str(staging),
                    "--json",
                ])
            self.assertEqual(rc, 0)
            info = json.loads(buf.getvalue())
            self.assertEqual(len(info), 1)
            self.assertEqual(info[0]["name"], "rootdata")
            self.assertEqual(info[0]["mount"], "")
            meta = MOD.read_asset_meta(root / "dist" / "io.gizlet.sky-assets-rootdata.gzla")
            self.assertEqual(meta["mount"], "")

            # Also verify --map / --source for multiple packs at once.
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                rc2 = MOD.main([
                    "--project", str(root),
                    "pack-assets",
                    "--map", f"rootdata={staging}",
                    "--json",
                ])
            self.assertEqual(rc2, 0)
            self.assertEqual([i["name"] for i in json.loads(buf2.getvalue())], ["common", "rootdata"])

    def test_pack_assets_rejects_forbidden_paths_and_symlinks(self):
        cases = [
            ("manifest.json", lambda d: (d / "manifest.json").write_text("{}", encoding="utf-8")),
            ("nested manifest.json", lambda d: ((d / "sub").mkdir(), (d / "sub" / "manifest.json").write_text("{}", encoding="utf-8"))),
            (".gizlet dir", lambda d: ((d / ".gizlet").mkdir(), (d / ".gizlet" / "x").write_text("1", encoding="utf-8"))),
            ("asset.json conflict", lambda d: (d / "asset.json").write_text("{}", encoding="utf-8")),
            ("symlink", lambda d: ((d / "real.txt").write_text("ok", encoding="utf-8"), (d / "link.txt").symlink_to("real.txt"))),
            ("empty dir", lambda d: None),
        ]
        for label, setup in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                self._write_project(root)
                src = root / "assets"
                src.mkdir()
                setup(src)
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr):
                    rc = MOD.main(["--project", str(root), "pack-assets"])
                self.assertEqual(rc, 1, stderr.getvalue())


class SplitAssetUploadTests(unittest.TestCase):
    def setUp(self):
        self.open_bodies: list[dict] = []
        self.registered_packages: list[dict] = []
        self.blob_parts: dict[tuple[str, int], bytes] = {}
        self.submit_calls = 0
        self.force_incomplete_asset_once = False
        self.reusable_assets: list[dict] = []
        self.preexisting_shas: set[str] = set()
        self.lock = threading.Lock()
        self.part_size = 512
        self.build_seq = 52

        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def send_json(self, status: int, data: dict):
                raw = json.dumps(data).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def read_body(self) -> bytes:
                length = int(self.headers.get("Content-Length") or "0")
                return self.rfile.read(length) if length else b""

            def do_GET(self):
                if self.path.endswith("/manage"):
                    tag = f"v0.2.4-dev.{outer.build_seq}"
                    self.send_json(
                        200,
                        {
                            "kind": "hosted",
                            "repo": "gizlet.io/alice/sky",
                            "id": "io.gizlet.sky",
                            "name": "Sky",
                            "next_build": outer.build_seq + 1,
                            "stable_tag": None,
                            "dev": tag,
                            "share_url": "https://gizlet.test/alice/sky",
                            "latest_art": [],
                            "latest_reusable_assets": outer.reusable_assets,
                            "builds": [
                                {"build": outer.build_seq, "tag": tag, "status": "ready", "role": "latest", "promotable": True, "platforms": ["gizlet-os", "web"]},
                            ],
                        },
                    )
                    return
                self.send_json(404, {"error": {"code": "not_found", "message": "not found"}})

            def do_POST(self):
                raw = self.read_body()
                body = json.loads(raw) if raw else {}
                if self.path == "/api/v1/hosted/inspect":
                    self.send_json(
                        200,
                        {
                            "id": "io.gizlet.sky",
                            "version": "0.2.4",
                            "files": [],
                            "assets": [{"name": "common", "mount": "assets", "file": "io.gizlet.sky-assets-common.gzla"}],
                            "packages": [
                                {"target": "aarch64-unknown-linux-gnu", "tier": "lite", "platform": "gizlet-os", "assets": ["common"]},
                                {"target": "wasm32-unknown-emscripten", "tier": "full", "platform": "web", "assets": ["common"]},
                            ],
                        },
                    )
                    return
                if self.path.endswith("/builds"):
                    with outer.lock:
                        outer.open_bodies.append(body)
                        outer.build_seq += 1
                        build_n = outer.build_seq
                    resolved = []
                    missing_assets = []
                    for item in body.get("assets") or []:
                        if item.get("reuse"):
                            prev = next(a for a in outer.reusable_assets if a["name"] == item["name"])
                            resolved.append({**prev, "reused": True})
                        else:
                            resolved.append({
                                "name": item["name"],
                                "mount": "assets",
                                "file": f"io.gizlet.sky-assets-{item['name']}.gzla",
                                "size": item["size"],
                                "sha256": item["sha256"],
                                "reused": False,
                            })
                            if item["sha256"] not in outer.preexisting_shas:
                                parts = max(1, (item["size"] + outer.part_size - 1) // outer.part_size)
                                missing_assets.append({"sha256": item["sha256"], "size": item["size"], "parts": parts})
                    outer.current_missing_assets = missing_assets
                    self.send_json(
                        201,
                        {
                            "build": build_n,
                            "version": f"0.2.4-dev.{build_n}",
                            "tag": f"v0.2.4-dev.{build_n}",
                            "status": "reserved",
                            "part_size": outer.part_size,
                            "upload_token": f"gzu_tok_{build_n}",
                            "resolved_assets": resolved,
                            "missing_art": [],
                            "missing_assets": missing_assets,
                        },
                    )
                    return
                if self.path.endswith(f"/builds/{outer.build_seq}/submit"):
                    with outer.lock:
                        outer.submit_calls += 1
                        if outer.force_incomplete_asset_once and outer.current_missing_assets:
                            outer.force_incomplete_asset_once = False
                            self.send_json(
                                409,
                                {
                                    "error": {
                                        "code": "incomplete",
                                        "message": "1 asset blob missing",
                                        "missing": outer.current_missing_assets,
                                    }
                                },
                            )
                            return
                    tag = f"v0.2.4-dev.{outer.build_seq}"
                    self.send_json(
                        202,
                        {
                            "build": outer.build_seq,
                            "tag": tag,
                            "status": "checking",
                            "status_url": f"http://127.0.0.1:{outer.port}/api/v1/gizlets/gizlet.io/alice/sky/releases/{tag}",
                            "share_url": "https://gizlet.test/alice/sky",
                        },
                    )
                    return
                self.send_json(404, {"error": {"code": "not_found", "message": self.path}})

            def do_PUT(self):
                raw = self.read_body()
                if self.path.endswith(f"/builds/{outer.build_seq}/packages"):
                    body = json.loads(raw)
                    outer.registered_packages = body["packages"]
                    missing = list(outer.current_missing_assets)
                    for pkg in body["packages"]:
                        parts = max(1, (pkg["size"] + outer.part_size - 1) // outer.part_size)
                        missing.append({"sha256": pkg["sha256"], "size": pkg["size"], "parts": parts})
                    self.send_json(200, {"build": outer.build_seq, "status": "uploading", "part_size": outer.part_size, "missing": missing})
                    return
                if f"/builds/{outer.build_seq}/blobs/" in self.path:
                    tail = self.path.split(f"/builds/{outer.build_seq}/blobs/", 1)[1]
                    sha, part_s = tail.split("/", 1)
                    with outer.lock:
                        outer.blob_parts[(sha, int(part_s))] = raw
                    self.send_json(201, {"sha256": sha, "size": len(raw)})
                    return
                self.send_json(404, {"error": {"code": "not_found", "message": self.path}})

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_upload_new_gzla_then_reuse_assets_and_auto_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "gizlet.toml").write_text(
                'id = "io.gizlet.sky"\nname = "Sky"\nversion = "0.2.4"\n'
                'hosted = "gizlet.io/alice/sky"\n\n'
                '[[assets]]\nname = "common"\nmount = "assets"\n\n'
                '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nentry = "bin/game"\nassets = ["common"]\n\n'
                '[[packages]]\ntarget = "wasm32-unknown-emscripten"\ntier = "full"\nentry = "index.html"\nassets = ["common"]\n',
                encoding="utf-8",
            )
            (root / "assets").mkdir()
            (root / "assets" / "atlas.dat").write_bytes(b"ATLAS" * 400)
            dist = root / "dist"
            dist.mkdir()
            make_gzl(dist / "sky-arm64.gzl", app_id="io.gizlet.sky", version="0.2.4", target="aarch64-unknown-linux-gnu", tier="lite")
            make_gzl(dist / "sky-web.gzl", app_id="io.gizlet.sky", version="0.2.4", target="wasm32-unknown-emscripten", tier="full")

            # Pack shared .gzla first.
            pack_out = io.StringIO()
            with contextlib.redirect_stdout(pack_out):
                self.assertEqual(MOD.main(["--project", str(root), "pack-assets", "--json"]), 0)
            packed = json.loads(pack_out.getvalue())[0]

            old_env = {k: os.environ.get(k) for k in ("GIZLET_SITE", "GIZLET_API_KEY")}
            try:
                os.environ["GIZLET_SITE"] = f"http://127.0.0.1:{self.port}"
                os.environ["GIZLET_API_KEY"] = "gzk_user_key"

                # 1) First upload: uploads .gzla + both Schema 4 patched .gzl (with 409 incomplete retry for .gzla).
                self.force_incomplete_asset_once = True
                self.assertEqual(MOD.main(["--project", str(root), "upload"]), 0)
                self.assertEqual(self.open_bodies[-1]["assets"], [{"name": "common", "size": packed["size"], "sha256": packed["sha256"]}])
                self.assertEqual(self.submit_calls, 2)
                uploaded_shas = {sha for sha, _ in self.blob_parts.keys()}
                self.assertIn(packed["sha256"], uploaded_shas)
                self.assertEqual(len(self.registered_packages), 2)
                for pkg in self.registered_packages:
                    assembled = b"".join(
                        data for (sha, _), data in sorted(self.blob_parts.items(), key=lambda kv: kv[0][1]) if sha == pkg["sha256"]
                    )
                    self.assertEqual(hashlib.sha256(assembled).hexdigest(), pkg["sha256"])
                    with zipfile.ZipFile(io.BytesIO(assembled)) as z:
                        m = json.loads(z.read("manifest.json"))
                        self.assertEqual(m["schema"], 4)
                        self.assertEqual(m["version"], "0.2.4-dev.53")
                        self.assertEqual(m["assets"], [{"name": "common", "mount": "assets", "size": packed["size"], "sha256": packed["sha256"]}])

                # 2) Second upload with --reuse-assets (even while local .gzla is still on disk) -> 0 B .gzla uploaded!
                self.reusable_assets = [{
                    "name": "common",
                    "mount": "assets",
                    "file": packed["file"],
                    "size": packed["size"],
                    "sha256": "d" * 64,
                }]
                self.blob_parts.clear()
                reuse_out = io.StringIO()
                with contextlib.redirect_stdout(reuse_out):
                    self.assertEqual(MOD.main(["--project", str(root), "upload", "--reuse-assets"]), 0)
                self.assertEqual(self.open_bodies[-1]["assets"], [{"name": "common", "reuse": True}])
                self.assertIn("0 B uploaded", reuse_out.getvalue())
                uploaded_shas_2 = {sha for sha, _ in self.blob_parts.keys()}
                self.assertNotIn("d" * 64, uploaded_shas_2)
                self.assertNotIn(packed["sha256"], uploaded_shas_2)
                # Patched .gzl must carry the server-resolved reused sha256!
                pkg0 = self.registered_packages[0]
                assembled2 = b"".join(
                    data for (sha, _), data in sorted(self.blob_parts.items(), key=lambda kv: kv[0][1]) if sha == pkg0["sha256"]
                )
                with zipfile.ZipFile(io.BytesIO(assembled2)) as z:
                    m2 = json.loads(z.read("manifest.json"))
                    self.assertEqual(m2["schema"], 4)
                    self.assertEqual(m2["version"], "0.2.4-dev.54")
                    self.assertEqual(m2["assets"][0]["sha256"], "d" * 64)

                # 3) Upload with local .gzla already stored on server -> server-side SHA-256 dedup (0 B uploaded).
                self.preexisting_shas = {packed["sha256"]}
                self.blob_parts.clear()
                dedup_out = io.StringIO()
                with contextlib.redirect_stdout(dedup_out):
                    self.assertEqual(MOD.main(["--project", str(root), "upload"]), 0)
                self.assertEqual(self.open_bodies[-1]["assets"], [{"name": "common", "size": packed["size"], "sha256": packed["sha256"]}])
                self.assertIn("Reused", dedup_out.getvalue())
                self.assertIn("0 B uploaded", dedup_out.getvalue())
                self.assertNotIn(packed["sha256"], {sha for sha, _ in self.blob_parts.keys()})

                # 4) Upload without local .gzla and without --reuse-assets -> auto-reuses from latest_reusable_assets.
                (dist / packed["file"]).unlink()
                self.blob_parts.clear()
                self.assertEqual(MOD.main(["--project", str(root), "upload"]), 0)
                self.assertEqual(self.open_bodies[-1]["assets"], [{"name": "common", "reuse": True}])
                self.assertNotIn("d" * 64, {sha for sha, _ in self.blob_parts.keys()})

                # Friendly error hints for missing_asset and extra_asset.
                self.assertIn("pack-assets", MOD.describe("missing_asset", "missing common"))
                self.assertIn("--reuse-assets", MOD.describe("missing_asset", "missing common"))
                self.assertIn("[[assets]]", MOD.describe("extra_asset", "extra foo"))
            finally:
                for k, v in old_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v


class MockStoreTests(unittest.TestCase):
    def setUp(self):
        self.events: list[tuple[str, str, str | None]] = []
        self.blob_parts: dict[tuple[str, int], bytes] = {}
        self.submit_calls = 0
        self.force_incomplete_once = True
        self.stable_payload: dict | None = None
        self.registered_packages: list[dict] = []
        self.open_body: dict | None = None
        self.lock = threading.Lock()
        self.part_size = 512

        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def send_json(self, status: int, data: dict):
                raw = json.dumps(data).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def read_body(self) -> bytes:
                length = int(self.headers.get("Content-Length") or "0")
                return self.rfile.read(length) if length else b""

            def do_GET(self):
                auth = self.headers.get("Authorization")
                with outer.lock:
                    outer.events.append(("GET", self.path, auth))
                if self.path.endswith("/manage"):
                    self.send_json(
                        200,
                        {
                            "kind": "hosted" if "/gizlet.io/" in self.path else "github",
                            "repo": "gizlet.io/alice/demo" if "/gizlet.io/" in self.path else "github.com/alice/demo",
                            "id": "io.gizlet.demo",
                            "name": "Demo",
                            "next_build": 54,
                            "stable_tag": "v0.2.4-dev.48",
                            "previous_stable_tag": "v0.2.3-dev.39",
                            "dev": "v0.2.4-dev.53",
                            "share_url": "https://gizlet.test/alice/demo",
                            "latest_art": [
                                {"path": "store/icon.png", "url": "https://gizlet.test/icon.png"},
                                {"path": "store/device/icon-128.png", "url": "https://gizlet.test/device-icon.png"},
                            ],
                            "builds": [
                                {"build": 53, "tag": "v0.2.4-dev.53", "status": "ready", "role": "latest", "promotable": True, "platforms": ["gizlet-os"]},
                                {"build": 48, "tag": "v0.2.4-dev.48", "status": "ready", "role": "stable", "is_stable": True, "promotable": False},
                                {"build": 39, "tag": "v0.2.3-dev.39", "status": "ready", "role": "previous_stable", "is_previous_stable": True, "promotable": True},
                            ],
                        },
                    )
                    return
                self.send_json(404, {"error": {"code": "not_found", "message": "not found"}})

            def do_POST(self):
                raw = self.read_body()
                body = json.loads(raw) if raw else {}
                auth = self.headers.get("Authorization")
                with outer.lock:
                    outer.events.append(("POST", self.path, auth))
                if self.path == "/api/v1/hosted/inspect":
                    self.send_json(
                        200,
                        {
                            "id": "io.gizlet.demo",
                            "version": "0.2.4",
                            "files": ["store/icon.png", "store/device/icon-128.png"],
                            "packages": [{"target": "aarch64-unknown-linux-gnu", "tier": "lite", "platform": "gizlet-os"}],
                        },
                    )
                    return
                if self.path.endswith("/builds"):
                    outer.open_body = body
                    self.send_json(
                        201,
                        {
                            "build": 53,
                            "version": "0.2.4-dev.53",
                            "tag": "v0.2.4-dev.53",
                            "status": "reserved",
                            "part_size": outer.part_size,
                            "upload_token": "gzu_secret_token_53",
                            "missing_art": [],
                        },
                    )
                    return
                if self.path.endswith("/builds/53/submit"):
                    if auth != "Bearer gzu_secret_token_53":
                        self.send_json(401, {"error": {"code": "unauthorized", "message": "expected upload_token"}})
                        return
                    with outer.lock:
                        outer.submit_calls += 1
                        if outer.force_incomplete_once:
                            outer.force_incomplete_once = False
                            pkg = outer.registered_packages[0]
                            parts = max(1, (pkg["size"] + outer.part_size - 1) // outer.part_size)
                            self.send_json(
                                409,
                                {
                                    "error": {
                                        "code": "incomplete",
                                        "message": "1 file missing",
                                        "missing": [{"sha256": pkg["sha256"], "size": pkg["size"], "parts": parts}],
                                    }
                                },
                            )
                            return
                    self.send_json(
                        202,
                        {
                            "build": 53,
                            "tag": "v0.2.4-dev.53",
                            "status": "checking",
                            "status_url": f"http://127.0.0.1:{outer.port}/api/v1/gizlets/gizlet.io/alice/demo/releases/v0.2.4-dev.53",
                            "share_url": "https://gizlet.test/alice/demo",
                        },
                    )
                    return
                if self.path.endswith("/stable"):
                    outer.stable_payload = body
                    target = body.get("tag") or f"v0.2.4-dev.{body.get('build')}"
                    self.send_json(200, {"stable": target, "previous_stable": "v0.2.4-dev.48", "version": target.lstrip("v"), "status": "ready"})
                    return
                self.send_json(404, {"error": {"code": "not_found", "message": self.path}})

            def do_PUT(self):
                raw = self.read_body()
                auth = self.headers.get("Authorization")
                with outer.lock:
                    outer.events.append(("PUT", self.path, auth))
                if auth != "Bearer gzu_secret_token_53":
                    self.send_json(401, {"error": {"code": "unauthorized", "message": "expected upload_token"}})
                    return
                if self.path.endswith("/builds/53/packages"):
                    body = json.loads(raw)
                    outer.registered_packages = body["packages"]
                    missing = []
                    for pkg in body["packages"]:
                        parts = max(1, (pkg["size"] + outer.part_size - 1) // outer.part_size)
                        missing.append({"sha256": pkg["sha256"], "size": pkg["size"], "parts": parts})
                    self.send_json(200, {"build": 53, "status": "uploading", "part_size": outer.part_size, "missing": missing})
                    return
                if "/builds/53/blobs/" in self.path:
                    tail = self.path.split("/builds/53/blobs/", 1)[1]
                    sha, part_s = tail.split("/", 1)
                    with outer.lock:
                        outer.blob_parts[(sha, int(part_s))] = raw
                    self.send_json(201, {"sha256": sha, "size": len(raw)})
                    return
                self.send_json(404, {"error": {"code": "not_found", "message": self.path}})

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_four_step_upload_with_art_reuse_incomplete_retry_and_sync_stable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "gizlet.toml").write_text(
                'id = "io.gizlet.demo"\nname = "Demo"\nversion = "0.2.4"\nicon = "store/icon.png"\n'
                'hosted = "gizlet.io/alice/demo"\n\n'
                '[device]\nicon = "store/device/icon-128.png"\n\n'
                '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nentry = "bin/game"\n',
                encoding="utf-8",
            )
            dist = root / "dist"
            dist.mkdir()
            make_gzl(dist / "demo.gzl", version="0.2.4")

            old_env = {k: os.environ.get(k) for k in ("GIZLET_SITE", "GIZLET_API_KEY")}
            try:
                os.environ["GIZLET_SITE"] = f"http://127.0.0.1:{self.port}"
                os.environ["GIZLET_API_KEY"] = "gzk_user_key"

                # Upload without local store/icon.png or store/device/icon-128.png -> automatically reuses from latest_art
                rc = MOD.main(["--project", str(root), "upload"])
                self.assertEqual(rc, 0)
                self.assertEqual(
                    self.open_body["art"],
                    [
                        {"path": "store/icon.png", "reuse": True},
                        {"path": "store/device/icon-128.png", "reuse": True},
                    ],
                )
                self.assertEqual(self.submit_calls, 2)  # recovered from 409 incomplete
                self.assertEqual(len(self.registered_packages), 1)
                pkg = self.registered_packages[0]
                assembled = b"".join(v for (_, _), v in sorted(self.blob_parts.items(), key=lambda kv: kv[0][1]))
                self.assertEqual(hashlib.sha256(assembled).hexdigest(), pkg["sha256"])
                with zipfile.ZipFile(io.BytesIO(assembled)) as z:
                    self.assertEqual(json.loads(z.read("manifest.json"))["version"], "0.2.4-dev.53")

                # gizlet.toml version is NEVER mutated
                self.assertIn('version = "0.2.4"', (root / "gizlet.toml").read_text(encoding="utf-8"))

                # Synchronous stable pointer rollback & GitHub repo support
                rc_stable = MOD.main(["--repo", "github.com/alice/demo", "stable", "--tag", "v0.2.3-dev.39"])
                self.assertEqual(rc_stable, 0)
                self.assertEqual(self.stable_payload, {"tag": "v0.2.3-dev.39"})
                self.assertTrue(any(p == "/api/v1/gizlets/github.com/alice/demo/stable" for _, p, _ in self.events))

                # Legacy `version` subcommand is removed
                with self.assertRaises(SystemExit) as ctx:
                    MOD.parser().parse_args(["version", "0.3.0"])
                self.assertNotEqual(ctx.exception.code, 0)
            finally:
                for k, v in old_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v

    def test_upload_validates_device_art_locally_before_opening_build(self):
        def make_png(w: int, h: int) -> bytes:
            def chunk(kind: bytes, data: bytes) -> bytes:
                return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
            ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
            raw = b"".join(b"\x00" + b"\x10\x20\x30" * w for _ in range(h))
            return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 1)) + chunk(b"IEND", b"")

        old_env = {k: os.environ.get(k) for k in ("GIZLET_SITE", "GIZLET_API_KEY")}
        try:
            os.environ["GIZLET_SITE"] = f"http://127.0.0.1:{self.port}"
            os.environ["GIZLET_API_KEY"] = "gzk_user_key"

            # 1) Missing [device] fails locally before hitting /inspect or /builds.
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "gizlet.toml").write_text(
                    'id = "io.gizlet.demo"\nname = "Demo"\nversion = "0.2.4"\nicon = "store/icon.png"\n'
                    'hosted = "gizlet.io/alice/demo"\n\n'
                    '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nentry = "bin/game"\n',
                    encoding="utf-8",
                )
                (root / "dist").mkdir()
                make_gzl(root / "dist" / "demo.gzl", version="0.2.4")
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    rc = MOD.main(["--project", str(root), "upload"])
                self.assertEqual(rc, 1)
                self.assertIn("[device]", err.getvalue())
                self.assertIsNone(self.open_body)
                self.assertEqual(self.events, [])

            # 2) Wrong-size local [device].icon fails locally before POST /builds.
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "gizlet.toml").write_text(
                    'id = "io.gizlet.demo"\nname = "Demo"\nversion = "0.2.4"\nicon = "store/icon.png"\n'
                    'hosted = "gizlet.io/alice/demo"\n\n'
                    '[device]\nicon = "store/device/icon-128.png"\n\n'
                    '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nentry = "bin/game"\n',
                    encoding="utf-8",
                )
                (root / "store" / "device").mkdir(parents=True)
                (root / "store" / "icon.png").write_bytes(make_png(512, 512))
                (root / "store" / "device" / "icon-128.png").write_bytes(make_png(256, 256))
                (root / "dist").mkdir()
                make_gzl(root / "dist" / "demo.gzl", version="0.2.4")
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    rc = MOD.main(["--project", str(root), "upload"])
                self.assertEqual(rc, 1)
                self.assertIn("exact 128x128 PNG", err.getvalue())
                self.assertIn("prepare-art.py", err.getvalue())
                self.assertIsNone(self.open_body)
        finally:
            for k, v in old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_upload_validates_device_art_locally_before_opening_build(self):
        def make_png(w: int, h: int) -> bytes:
            def chunk(kind: bytes, data: bytes) -> bytes:
                return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
            ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
            raw = b"".join(b"\x00" + b"\x10\x20\x30" * w for _ in range(h))
            return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 1)) + chunk(b"IEND", b"")

        old_env = {k: os.environ.get(k) for k in ("GIZLET_SITE", "GIZLET_API_KEY")}
        try:
            os.environ["GIZLET_SITE"] = f"http://127.0.0.1:{self.port}"
            os.environ["GIZLET_API_KEY"] = "gzk_user_key"

            # 1) Missing [device] fails locally before hitting /inspect or /builds.
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "gizlet.toml").write_text(
                    'id = "io.gizlet.demo"\nname = "Demo"\nversion = "0.2.4"\nicon = "store/icon.png"\n'
                    'hosted = "gizlet.io/alice/demo"\n\n'
                    '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nentry = "bin/game"\n',
                    encoding="utf-8",
                )
                (root / "dist").mkdir()
                make_gzl(root / "dist" / "demo.gzl", version="0.2.4")
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    rc = MOD.main(["--project", str(root), "upload"])
                self.assertEqual(rc, 1)
                self.assertIn("[device]", err.getvalue())
                self.assertIsNone(self.open_body)
                self.assertEqual(self.events, [])

            # 2) Wrong-size local [device].icon fails locally before POST /builds.
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "gizlet.toml").write_text(
                    'id = "io.gizlet.demo"\nname = "Demo"\nversion = "0.2.4"\nicon = "store/icon.png"\n'
                    'hosted = "gizlet.io/alice/demo"\n\n'
                    '[device]\nicon = "store/device/icon-128.png"\n\n'
                    '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nentry = "bin/game"\n',
                    encoding="utf-8",
                )
                (root / "store" / "device").mkdir(parents=True)
                (root / "store" / "icon.png").write_bytes(make_png(512, 512))
                (root / "store" / "device" / "icon-128.png").write_bytes(make_png(256, 256))
                (root / "dist").mkdir()
                make_gzl(root / "dist" / "demo.gzl", version="0.2.4")
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    rc = MOD.main(["--project", str(root), "upload"])
                self.assertEqual(rc, 1)
                self.assertIn("exact 128x128 PNG", err.getvalue())
                self.assertIn("prepare-art.py", err.getvalue())
                self.assertIsNone(self.open_body)
        finally:
            for k, v in old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


class Schema5PatchedZipAndPackTests(unittest.TestCase):
    def test_patched_zip_schema5_emits_metadata_omits_local_size_sha_and_noop_on_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_gzl(Path(tmp) / "pm.gzl", app_id="io.gizlet.pm-demo", version="0.1.0", compress=True)
            resolved = [
                {
                    "name": "gamedata",
                    "title": "Game Data",
                    "titles": {"zh-CN": "游戏数据"},
                    "kind": "dir",
                    "mount": "",
                    "download": False,
                    "required": True,
                    "detect": [{"dirs": ["gtasa", "gtasa_zh"], "files": ["libGTASA.so", "CINFO.BIN"]}],
                },
                {
                    "name": "zh-patch",
                    "title": "Chinese UI",
                    "titles": {"zh-CN": "简体中文扩展包"},
                    "kind": "dir",
                    "mount": "patches/zh",
                    "download": True,
                    "required": False,
                    "size": 4096,
                    "sha256": "e" * 64,
                },
            ]
            patched = MOD.PatchedZip.open(p, "0.1.0-dev.12", resolved)
            self.assertTrue(patched.patched)
            self.assertTrue(patched.patched_assets)
            self.assertEqual(patched.target_schema, 5)
            assembled = patched.read_range(0, patched.size)
            self.assertEqual(hashlib.sha256(assembled).hexdigest(), patched.sha256)

            with zipfile.ZipFile(io.BytesIO(assembled)) as z:
                self.assertIsNone(z.testzip())
                manifest = json.loads(z.read("manifest.json").decode("utf-8"))
                self.assertEqual(manifest["schema"], 5)
                self.assertEqual(manifest["version"], "0.1.0-dev.12")
                self.assertEqual(len(manifest["assets"]), 2)
                a0, a1 = manifest["assets"]
                self.assertEqual(a0["name"], "gamedata")
                self.assertFalse(a0["download"])
                self.assertTrue(a0["required"])
                self.assertEqual(a0["title"], "Game Data")
                self.assertEqual(a0["titles"], {"zh-CN": "游戏数据"})
                self.assertEqual(a0["detect"][0]["files"], ["libGTASA.so", "CINFO.BIN"])
                self.assertNotIn("size", a0)
                self.assertNotIn("sha256", a0)

                self.assertEqual(a1["name"], "zh-patch")
                self.assertTrue(a1["download"])
                self.assertFalse(a1["required"])
                self.assertEqual(a1["size"], 4096)
                self.assertEqual(a1["sha256"], "e" * 64)

            # Re-opening with identical version + resolved assets is a strict no-op.
            p2 = Path(tmp) / "pm_v5.gzl"
            p2.write_bytes(assembled)
            noop = MOD.PatchedZip.open(p2, "0.1.0-dev.12", resolved)
            self.assertFalse(noop.patched)
            self.assertFalse(noop.patched_assets)
            self.assertEqual(noop.sha256, patched.sha256)

            # Authoritative replacement by default: dropping the download=false slot and leaving only
            # plain Schema 4 slots removes the deleted slot and auto-downgrades schema 5 -> 4.
            downgraded = MOD.PatchedZip.open(
                p2,
                "0.1.0-dev.13",
                [{"name": "zh-patch", "mount": "patches/zh", "size": 8192, "sha256": "f" * 64}],
            )
            self.assertTrue(downgraded.patched)
            self.assertEqual(downgraded.target_schema, 4)
            with zipfile.ZipFile(io.BytesIO(downgraded.read_range(0, downgraded.size))) as z:
                m_down = json.loads(z.read("manifest.json").decode("utf-8"))
                self.assertEqual(m_down["schema"], 4)
                self.assertEqual(
                    m_down["assets"],
                    [{"name": "zh-patch", "mount": "patches/zh", "size": 8192, "sha256": "f" * 64}],
                )

            # Explicit opt-in merge_hosted_only=True preserves download=false slot intact while updating hosted DLC hash.
            partial = MOD.PatchedZip.open(
                p2,
                "0.1.0-dev.14",
                [{"name": "zh-patch", "mount": "patches/zh", "download": True, "size": 8192, "sha256": "f" * 64}],
                merge_hosted_only=True,
            )
            self.assertTrue(partial.patched)
            self.assertEqual(partial.target_schema, 5)
            with zipfile.ZipFile(io.BytesIO(partial.read_range(0, partial.size))) as z:
                m2 = json.loads(z.read("manifest.json").decode("utf-8"))
                self.assertEqual(m2["schema"], 5)
                self.assertEqual(len(m2["assets"]), 2)
                self.assertEqual(m2["assets"][0]["name"], "gamedata")
                self.assertFalse(m2["assets"][0]["download"])
                self.assertNotIn("size", m2["assets"][0])
                self.assertEqual(m2["assets"][1]["sha256"], "f" * 64)
                self.assertEqual(m2["assets"][1]["size"], 8192)
                self.assertFalse(m2["assets"][1]["required"])

            # merge_hosted_only=True rejects non-hosted or unknown slot names.
            with self.assertRaises(MOD.Failure):
                MOD.PatchedZip.open(
                    p2,
                    "0.1.0-dev.15",
                    [{"name": "gamedata", "mount": "", "download": False}],
                    merge_hosted_only=True,
                )

    def test_pack_assets_skips_download_false_and_packs_optional_dlc(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "gizlet.toml").write_text(
                'id = "io.gizlet.pm-demo"\nname = "PM Demo"\nversion = "0.1.0"\n'
                'hosted = "gizlet.io/alice/pm-demo"\n\n'
                '[[assets]]\nname = "gamedata"\nmount = ""\nkind = "dir"\ndownload = false\nrequired = true\n'
                '[[assets.detect]]\ndirs = ["demo"]\nfiles = ["data.bin"]\n\n'
                '[[assets]]\nname = "zh-patch"\ntitle = "Chinese UI"\nmount = "patches/zh"\ndownload = true\nrequired = false\n\n'
                '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nrunner = "github.com/gizlet/runtime-pm"\nentry = "port.sh"\nassets = ["gamedata", "zh-patch"]\n',
                encoding="utf-8",
            )
            (root / "patches" / "zh").mkdir(parents=True)
            (root / "patches" / "zh" / "ui.txt").write_text("中文界面\n", encoding="utf-8")

            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                rc = MOD.main(["--project", str(root), "pack-assets", "--json"])
            self.assertEqual(rc, 0, stderr.getvalue())
            self.assertIn("Skipping local-only asset slot 'gamedata'", stderr.getvalue())
            packed = json.loads(stdout.getvalue())
            self.assertEqual(len(packed), 1)
            self.assertEqual(packed[0]["name"], "zh-patch")
            self.assertTrue((root / "dist" / "io.gizlet.pm-demo-assets-zh-patch.gzla").is_file())
            self.assertFalse((root / "dist" / "io.gizlet.pm-demo-assets-gamedata.gzla").exists())

            # Passing --source for a download = false slot must fail cleanly.
            err_buf = io.StringIO()
            with contextlib.redirect_stderr(err_buf):
                rc_bad = MOD.main(["--project", str(root), "pack-assets", "--source", f"gamedata={root}"])
            self.assertEqual(rc_bad, 1)
            self.assertIn("download = false", err_buf.getvalue())

            # Local-only project (all slots download=false) prints message + [] with --json and exits 0.
            local_only = Path(tmp) / "rom-only"
            local_only.mkdir()
            (local_only / "gizlet.toml").write_text(
                'id = "io.gizlet.s.aos"\nname = "AoS"\nversion = "0.1.0"\n'
                'hosted = "gizlet.io/alice/aos"\n\n'
                '[[assets]]\nname = "rom"\nmount = "rom/aos.gba"\nkind = "file"\ndownload = false\nrequired = true\n'
                '[[assets.detect]]\nextensions = [".gba"]\n\n'
                '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nrunner = "github.com/gizlet/runtime-rag"\nentry = "rom/aos.gba"\nassets = ["rom"]\n',
                encoding="utf-8",
            )
            out2, err2 = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out2), contextlib.redirect_stderr(err2):
                rc2 = MOD.main(["--project", str(local_only), "pack-assets", "--json"])
            self.assertEqual(rc2, 0, err2.getvalue())
            self.assertEqual(json.loads(out2.getvalue()), [])
            self.assertIn("Skipping local-only asset slot 'rom'", err2.getvalue())

    def test_publish_test_detect_subcommand_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "proj"
            root.mkdir()
            rom_bytes = b"\x00" * 160 + b"CASTLEVANIA2A2CJ" + b"\x00" * 256
            (root / "gizlet.toml").write_text(
                'id = "io.gizlet.s.aos"\nname = "Castlevania AoS"\nversion = "0.1.0"\n'
                '[[assets]]\nname = "rom"\nmount = "rom/aos.gba"\nkind = "file"\ndownload = false\nrequired = true\n'
                '[[assets.detect]]\nextensions = [".gba"]\nchecks = [{ offset = 160, equals = "CASTLEVANIA2" }, { offset = 172, equals = ["A2CJ", "A2CE"] }]\n\n'
                '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nrunner = "github.com/gizlet/runtime-rag"\nentry = "rom/aos.gba"\nassets = ["rom"]\n',
                encoding="utf-8",
            )
            roms = Path(tmp) / "roms"
            roms.mkdir()
            with zipfile.ZipFile(roms / "aos.zip", "w", compression=zipfile.ZIP_DEFLATED) as z:
                z.writestr("Castlevania.gba", rom_bytes)

            # Ensure offline execution works even with no API key / no config.
            old_key = os.environ.pop("GIZLET_API_KEY", None)
            try:
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    rc = MOD.main(["--project", str(root), "test-detect", str(roms), "--json"])
                self.assertEqual(rc, 0)
                parsed = json.loads(out.getvalue())
                self.assertEqual(len(parsed["slots"][0]["matches"]), 1)
                self.assertEqual(parsed["slots"][0]["matches"][0]["zip_entry"], "Castlevania.gba")

                empty = Path(tmp) / "empty"
                empty.mkdir()
                out_miss = io.StringIO()
                with contextlib.redirect_stdout(out_miss):
                    rc_miss = MOD.main(["--project", str(root), "test-detect", str(empty)])
                self.assertEqual(rc_miss, 1)
                self.assertIn("NO MATCH", out_miss.getvalue())
            finally:
                if old_key is not None:
                    os.environ["GIZLET_API_KEY"] = old_key


class Schema5UploadTests(unittest.TestCase):
    def setUp(self):
        self.open_bodies: list[dict] = []
        self.registered_packages: list[dict] = []
        self.blob_parts: dict[tuple[str, int], bytes] = {}
        self.mode = "mixed"  # "mixed" (local + optional DLC) or "local_only"
        self.build_seq = 10
        self.part_size = 512
        self.lock = threading.Lock()
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def send_json(self, status: int, data: dict):
                raw = json.dumps(data).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def read_body(self) -> bytes:
                length = int(self.headers.get("Content-Length") or "0")
                return self.rfile.read(length) if length else b""

            def do_GET(self):
                if self.path.endswith("/manage"):
                    tag = f"v0.1.0-dev.{outer.build_seq}"
                    self.send_json(
                        200,
                        {
                            "kind": "hosted",
                            "repo": "gizlet.io/alice/s5",
                            "id": "io.gizlet.s5",
                            "name": "S5",
                            "next_build": outer.build_seq + 1,
                            "stable_tag": None,
                            "dev": tag,
                            "share_url": "https://gizlet.test/alice/s5",
                            "latest_art": [],
                            "latest_reusable_assets": [],
                            "builds": [
                                {"build": outer.build_seq, "tag": tag, "status": "ready", "role": "latest", "promotable": True, "platforms": ["gizlet-os"]},
                            ],
                        },
                    )
                    return
                self.send_json(404, {"error": {"code": "not_found", "message": self.path}})

            def do_POST(self):
                raw = self.read_body()
                body = json.loads(raw) if raw else {}
                if self.path == "/api/v1/hosted/inspect":
                    if outer.mode == "mixed":
                        self.send_json(
                            200,
                            {
                                "id": "io.gizlet.s5",
                                "version": "0.1.0",
                                "files": [],
                                "assets": [
                                    {
                                        "name": "gamedata",
                                        "mount": "",
                                        "kind": "dir",
                                        "download": False,
                                        "required": True,
                                        "title": "Game Data",
                                        "titles": {"zh-CN": "游戏数据"},
                                        "detect": [{"dirs": ["s5"], "files": ["main.bin"]}],
                                    },
                                    {
                                        "name": "zh-patch",
                                        "mount": "patches/zh",
                                        "kind": "dir",
                                        "download": True,
                                        "required": False,
                                        "title": "Chinese Pack",
                                        "file": "io.gizlet.s5-assets-zh-patch.gzla",
                                    },
                                ],
                                "packages": [
                                    {"target": "aarch64-unknown-linux-gnu", "tier": "lite", "platform": "gizlet-os", "assets": ["gamedata", "zh-patch"], "schema": 5},
                                ],
                            },
                        )
                    else:
                        self.send_json(
                            200,
                            {
                                "id": "io.gizlet.s5",
                                "version": "0.1.0",
                                "files": [],
                                "assets": [
                                    {
                                        "name": "rom",
                                        "mount": "rom/game.gba",
                                        "kind": "file",
                                        "download": False,
                                        "required": True,
                                        "detect": [{"extensions": [".gba"], "checks": [{"offset": 160, "equals": "DEMO"}]}],
                                    },
                                ],
                                "packages": [
                                    {"target": "aarch64-unknown-linux-gnu", "tier": "lite", "platform": "gizlet-os", "assets": ["rom"], "schema": 5},
                                ],
                            },
                        )
                    return

                if self.path.endswith("/builds"):
                    with outer.lock:
                        outer.open_bodies.append(body)
                        outer.build_seq += 1
                        bn = outer.build_seq
                    if outer.mode == "mixed":
                        sent = body.get("assets") or []
                        # Server strictly rejects download=false slots if sent!
                        for item in sent:
                            if item.get("name") == "gamedata":
                                self.send_json(422, {"error": {"code": "extra_asset", "message": "gamedata has download=false"}})
                                return
                        dlc = sent[0]
                        missing_assets = [
                            {"sha256": dlc["sha256"], "size": dlc["size"], "parts": max(1, (dlc["size"] + outer.part_size - 1) // outer.part_size)}
                        ]
                        resolved = [
                            {
                                "name": "gamedata",
                                "mount": "",
                                "kind": "dir",
                                "download": False,
                                "required": True,
                                "title": "Game Data",
                                "titles": {"zh-CN": "游戏数据"},
                                "detect": [{"dirs": ["s5"], "files": ["main.bin"]}],
                            },
                            {
                                "name": "zh-patch",
                                "mount": "patches/zh",
                                "kind": "dir",
                                "download": True,
                                "required": False,
                                "title": "Chinese Pack",
                                "file": "io.gizlet.s5-assets-zh-patch.gzla",
                                "size": dlc["size"],
                                "sha256": dlc["sha256"],
                                "reused": False,
                            },
                        ]
                    else:
                        if body.get("assets"):
                            self.send_json(422, {"error": {"code": "extra_asset", "message": "no downloadable assets"}})
                            return
                        missing_assets = []
                        resolved = [
                            {
                                "name": "rom",
                                "mount": "rom/game.gba",
                                "kind": "file",
                                "download": False,
                                "required": True,
                                "detect": [{"extensions": [".gba"], "checks": [{"offset": 160, "equals": "DEMO"}]}],
                            }
                        ]
                    outer.current_missing_assets = missing_assets
                    self.send_json(
                        201,
                        {
                            "build": bn,
                            "version": f"0.1.0-dev.{bn}",
                            "tag": f"v0.1.0-dev.{bn}",
                            "status": "reserved",
                            "part_size": outer.part_size,
                            "upload_token": f"gzu_s5_{bn}",
                            "resolved_assets": resolved,
                            "missing_art": [],
                            "missing_assets": missing_assets,
                        },
                    )
                    return

                if self.path.endswith(f"/builds/{outer.build_seq}/submit"):
                    tag = f"v0.1.0-dev.{outer.build_seq}"
                    self.send_json(
                        202,
                        {
                            "build": outer.build_seq,
                            "tag": tag,
                            "status": "checking",
                            "status_url": f"http://127.0.0.1:{outer.port}/api/v1/gizlets/gizlet.io/alice/s5/releases/{tag}",
                            "share_url": "https://gizlet.test/alice/s5",
                        },
                    )
                    return
                self.send_json(404, {"error": {"code": "not_found", "message": self.path}})

            def do_PUT(self):
                raw = self.read_body()
                if self.path.endswith(f"/builds/{outer.build_seq}/packages"):
                    body = json.loads(raw)
                    outer.registered_packages = body["packages"]
                    missing = list(outer.current_missing_assets)
                    for pkg in body["packages"]:
                        parts = max(1, (pkg["size"] + outer.part_size - 1) // outer.part_size)
                        missing.append({"sha256": pkg["sha256"], "size": pkg["size"], "parts": parts})
                    self.send_json(200, {"build": outer.build_seq, "status": "uploading", "part_size": outer.part_size, "missing": missing})
                    return
                if f"/builds/{outer.build_seq}/blobs/" in self.path:
                    tail = self.path.split(f"/builds/{outer.build_seq}/blobs/", 1)[1]
                    sha, part_s = tail.split("/", 1)
                    with outer.lock:
                        outer.blob_parts[(sha, int(part_s))] = raw
                    self.send_json(201, {"sha256": sha, "size": len(raw)})
                    return
                self.send_json(404, {"error": {"code": "not_found", "message": self.path}})

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_upload_schema5_mixed_and_local_only_skips_unhosted_slots(self):
        old_env = {k: os.environ.get(k) for k in ("GIZLET_SITE", "GIZLET_API_KEY")}
        try:
            os.environ["GIZLET_SITE"] = f"http://127.0.0.1:{self.port}"
            os.environ["GIZLET_API_KEY"] = "gzk_user_key"

            # 1) Mixed: local gamedata (download=false) + optional DLC zh-patch (download=true, required=false)
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "gizlet.toml").write_text(
                    'id = "io.gizlet.s5"\nname = "S5"\nversion = "0.1.0"\n'
                    'hosted = "gizlet.io/alice/s5"\n\n'
                    '[[assets]]\nname = "gamedata"\ntitle = "Game Data"\ntitles = { zh-CN = "游戏数据" }\nmount = ""\nkind = "dir"\ndownload = false\nrequired = true\n'
                    '[[assets.detect]]\ndirs = ["s5"]\nfiles = ["main.bin"]\n\n'
                    '[[assets]]\nname = "zh-patch"\ntitle = "Chinese Pack"\nmount = "patches/zh"\ndownload = true\nrequired = false\n\n'
                    '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nrunner = "github.com/gizlet/runtime-pm"\nentry = "port.sh"\nassets = ["gamedata", "zh-patch"]\n',
                    encoding="utf-8",
                )
                (root / "patches" / "zh").mkdir(parents=True)
                (root / "patches" / "zh" / "ui.txt").write_text("hi\n", encoding="utf-8")
                dist = root / "dist"
                dist.mkdir()
                make_gzl(dist / "s5.gzl", app_id="io.gizlet.s5", version="0.1.0")
                pack_out = io.StringIO()
                with contextlib.redirect_stdout(pack_out), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(MOD.main(["--project", str(root), "pack-assets", "--json"]), 0)
                dlc_packed = json.loads(pack_out.getvalue())[0]

                self.mode = "mixed"
                # Drop a stray .gzla for the download=false slot to prove upload warns & ignores it.
                with zipfile.ZipFile(dist / "io.gizlet.s5-assets-gamedata.gzla", "w") as stray:
                    stray.writestr("asset.json", json.dumps({"schema": 1, "id": "io.gizlet.s5", "name": "gamedata", "mount": ""}))
                up_out, up_err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(up_out), contextlib.redirect_stderr(up_err):
                    self.assertEqual(MOD.main(["--project", str(root), "upload"]), 0)
                self.assertIn("schema 5 + 2 asset(s)", up_out.getvalue())
                self.assertIn("gamedata", up_err.getvalue())
                self.assertIn("download = false", up_err.getvalue())
                # Only download=true slot sent in POST /builds assets[]
                self.assertEqual(
                    self.open_bodies[-1]["assets"],
                    [{"name": "zh-patch", "size": dlc_packed["size"], "sha256": dlc_packed["sha256"]}],
                )
                pkg = self.registered_packages[0]
                assembled = b"".join(
                    data for (sha, _), data in sorted(self.blob_parts.items(), key=lambda kv: kv[0][1]) if sha == pkg["sha256"]
                )
                with zipfile.ZipFile(io.BytesIO(assembled)) as z:
                    m = json.loads(z.read("manifest.json"))
                    self.assertEqual(m["schema"], 5)
                    self.assertEqual(len(m["assets"]), 2)
                    self.assertFalse(m["assets"][0]["download"])
                    self.assertNotIn("size", m["assets"][0])
                    self.assertNotIn("sha256", m["assets"][0])
                    self.assertTrue(m["assets"][1]["download"])
                    self.assertFalse(m["assets"][1]["required"])
                    self.assertEqual(m["assets"][1]["sha256"], dlc_packed["sha256"])

            # 2) Local-only ROM shell: zero downloadable slots -> omits body.assets[], patches schema 5!
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "gizlet.toml").write_text(
                    'id = "io.gizlet.s5"\nname = "S5"\nversion = "0.1.0"\n'
                    'hosted = "gizlet.io/alice/s5"\n\n'
                    '[[assets]]\nname = "rom"\nmount = "rom/game.gba"\nkind = "file"\ndownload = false\nrequired = true\n'
                    '[[assets.detect]]\nextensions = [".gba"]\nchecks = [{ offset = 160, equals = "DEMO" }]\n\n'
                    '[[packages]]\ntarget = "aarch64-unknown-linux-gnu"\ntier = "lite"\nrunner = "github.com/gizlet/runtime-rag"\nentry = "rom/game.gba"\nassets = ["rom"]\n',
                    encoding="utf-8",
                )
                dist = root / "dist"
                dist.mkdir()
                make_gzl(dist / "s5-rom.gzl", app_id="io.gizlet.s5", version="0.1.0")
                self.mode = "local_only"
                self.blob_parts.clear()
                up_out2 = io.StringIO()
                with contextlib.redirect_stdout(up_out2):
                    self.assertEqual(MOD.main(["--project", str(root), "upload"]), 0)
                self.assertNotIn("assets", self.open_bodies[-1])
                self.assertIn("schema 5 + 1 asset(s)", up_out2.getvalue())
                pkg2 = self.registered_packages[0]
                assembled2 = b"".join(
                    data for (sha, _), data in sorted(self.blob_parts.items(), key=lambda kv: kv[0][1]) if sha == pkg2["sha256"]
                )
                with zipfile.ZipFile(io.BytesIO(assembled2)) as z:
                    m2 = json.loads(z.read("manifest.json"))
                    self.assertEqual(m2["schema"], 5)
                    self.assertEqual(m2["assets"][0]["kind"], "file")
                    self.assertFalse(m2["assets"][0]["download"])
                    self.assertNotIn("size", m2["assets"][0])
                    self.assertNotIn("sha256", m2["assets"][0])
        finally:
            for k, v in old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
