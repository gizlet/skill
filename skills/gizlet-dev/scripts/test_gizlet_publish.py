#!/usr/bin/env python3
"""Unit tests for gizlet-publish.py (zero-copy ZIP patching, 4-step upload, sync stable pointer)."""

from __future__ import annotations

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
                            "latest_art": [{"path": "store/icon.png", "url": "https://gizlet.test/icon.png"}],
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
                            "files": ["store/icon.png"],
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

                # Upload without local store/icon.png -> automatically reuses from latest_art
                rc = MOD.main(["--project", str(root), "upload"])
                self.assertEqual(rc, 0)
                self.assertEqual(self.open_body["art"], [{"path": "store/icon.png", "reuse": True}])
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


if __name__ == "__main__":
    unittest.main()
