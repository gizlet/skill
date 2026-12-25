#!/usr/bin/env python3
"""Generate prebuilt handheld PNG art (`[device]`) and validate Store art.

Usage:
  prepare-art.py [PROJECT_DIR]
  prepare-art.py --check [PROJECT_DIR]
  prepare-art.py --no-toml [--backend auto|pillow|sips|magick|ffmpeg] [PROJECT_DIR]

Reads top-level `icon`, `cover`, `screenshots`, and `pattern` from `gizlet.toml`,
generates exact-size center-cropped handheld PNGs (`128x128` icon, `640x360` cover,
`640x480` screenshots) under `store/device/` (or existing `[device]` paths), updates
the `[device]` table in `gizlet.toml`, and validates every image against the Store's
exact format, dimension, aspect ratio, and file-size rules.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

if sys.version_info < (3, 11):
    sys.exit("prepare-art.py needs Python 3.11 or newer for tomllib.")

import tomllib


def _load_store_art():
    helper_path = Path(__file__).resolve().parent / "store_art.py"
    spec = importlib.util.spec_from_file_location("gizlet_store_art", helper_path)
    if spec is None or spec.loader is None:
        sys.exit(f"prepare-art.py could not load {helper_path}.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


store_art = _load_store_art()

TABLE_HEADER_RE = re.compile(r"^[ \t]*\[\[?[ \t]*([A-Za-z0-9_\"'. \t-]+?)[ \t]*\]\]?[ \t]*(?:#[^\r\n]*)?\r?\n?$")
DEVICE_HEADER_RE = re.compile(r"^[ \t]*\[[ \t]*device[ \t]*\][ \t]*(?:#[^\r\n]*)?\r?\n?$")


def _scan_toml_line(line: str, quote: str | None, depth: int) -> tuple[str | None, int]:
    """Track multiline strings, inline comments and bracket nesting through one TOML line."""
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


def render_device_block(device: dict, newline: str = "\n") -> str:
    lines = ["[device]"]
    if device.get("icon"):
        lines.append(f"icon = {json.dumps(device['icon'])}")
    if device.get("cover"):
        lines.append(f"cover = {json.dumps(device['cover'])}")
    shots = device.get("screenshots") or []
    if shots:
        if len(shots) <= 2:
            joined = ", ".join(json.dumps(s) for s in shots)
            lines.append(f"screenshots = [{joined}]")
        else:
            lines.append("screenshots = [")
            for s in shots:
                lines.append(f"  {json.dumps(s)},")
            lines.append("]")
    return newline.join(lines) + newline


def update_device_section(text: str, device: dict | None) -> str:
    """Insert, replace, or remove the `[device]` table in `gizlet.toml` text."""
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)

    quote: str | None = None
    depth = 0
    first_table_idx: int | None = None
    device_start: int | None = None
    device_end: int | None = None

    for idx, line in enumerate(lines):
        if quote is None and depth == 0:
            if TABLE_HEADER_RE.fullmatch(line):
                if first_table_idx is None:
                    first_table_idx = idx
                if device_start is not None and device_end is None:
                    device_end = idx
                elif DEVICE_HEADER_RE.fullmatch(line):
                    device_start = idx
        quote, depth = _scan_toml_line(line, quote, depth)

    if device_start is not None and device_end is None:
        device_end = len(lines)

    block = render_device_block(device, newline) if device else ""

    if device_start is not None:
        assert device_end is not None
        prefix = lines[:device_start]
        suffix = lines[device_end:]
        if not block:
            while prefix and not prefix[-1].strip() and suffix and not suffix[0].strip():
                suffix.pop(0)
            return "".join(prefix) + "".join(suffix)
        if suffix and suffix[0].strip():
            block += newline
        return "".join(prefix) + block + "".join(suffix)

    if not block:
        return text

    insert_at = first_table_idx if first_table_idx is not None else len(lines)
    prefix = lines[:insert_at]
    suffix = lines[insert_at:]
    if prefix and not prefix[-1].endswith("\n"):
        prefix[-1] += newline
    if prefix and prefix[-1].strip():
        prefix.append(newline)
    if suffix and suffix[0].strip():
        block += newline
    return "".join(prefix) + block + "".join(suffix)


def _pillow_available() -> bool:
    try:
        import PIL.Image  # noqa: F401
        import PIL.ImageOps  # noqa: F401
        return True
    except ImportError:
        return False


def detect_backend(preferred: str = "auto") -> str:
    if preferred != "auto":
        if preferred == "pillow" and not _pillow_available():
            raise RuntimeError("Requested backend 'pillow' is not installed (pip install pillow).")
        if preferred == "sips" and not shutil.which("sips"):
            raise RuntimeError("Requested backend 'sips' is not available on PATH.")
        if preferred == "magick" and not (shutil.which("magick") or shutil.which("convert")):
            raise RuntimeError("Requested backend 'magick' (magick/convert) is not available on PATH.")
        if preferred == "ffmpeg" and not shutil.which("ffmpeg"):
            raise RuntimeError("Requested backend 'ffmpeg' is not available on PATH.")
        return preferred

    if _pillow_available():
        return "pillow"
    if shutil.which("sips"):
        return "sips"
    if shutil.which("magick") or shutil.which("convert"):
        return "magick"
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    raise RuntimeError(
        "No image resizer found. Install Pillow (`pip install pillow`), ImageMagick (`magick`), "
        "or `ffmpeg` (macOS already includes `sips`), or create the exact-size PNGs manually."
    )


def _crop_dimensions(src_w: int, src_h: int, dst_w: int, dst_h: int) -> tuple[int, int]:
    if src_w * dst_h > src_h * dst_w:
        return max(1, round(src_h * dst_w / dst_h)), src_h
    if src_w * dst_h < src_h * dst_w:
        return src_w, max(1, round(src_w * dst_h / dst_w))
    return src_w, src_h


def resize_cover_png(src: Path, dst: Path, width: int, height: int, *, backend: str) -> None:
    """Resize and center-crop `src` into an exact `width x height` PNG at `dst`."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=dst.parent, prefix=f".{dst.stem}.", suffix=".png")
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        if backend == "pillow":
            from PIL import Image, ImageOps

            with Image.open(src) as img:
                img = ImageOps.exif_transpose(img)
                if img.mode not in ("RGB", "RGBA"):
                    has_alpha = "A" in img.getbands() or "transparency" in img.info
                    img = img.convert("RGBA" if has_alpha else "RGB")
                fitted = ImageOps.fit(img, (width, height), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
                fitted.save(tmp_path, format="PNG", optimize=True, compress_level=9)
        elif backend == "sips":
            info = store_art.inspect_image_bytes(src.read_bytes())
            if info is None:
                raise RuntimeError(f"{src} is not a valid PNG, JPEG, or WebP image.")
            _, src_w, src_h = info
            crop_w, crop_h = _crop_dimensions(src_w, src_h, width, height)
            if (crop_w, crop_h) != (src_w, src_h):
                subprocess.run(
                    ["sips", "--cropToHeightWidth", str(crop_h), str(crop_w), str(src), "--out", str(tmp_path)],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                subprocess.run(
                    ["sips", "-z", str(height), str(width), "-s", "format", "png", str(tmp_path), "--out", str(tmp_path)],
                    check=True,
                    capture_output=True,
                    text=True,
                )
            else:
                subprocess.run(
                    ["sips", "-z", str(height), str(width), "-s", "format", "png", str(src), "--out", str(tmp_path)],
                    check=True,
                    capture_output=True,
                    text=True,
                )
        elif backend == "magick":
            cmd = shutil.which("magick") or shutil.which("convert")
            assert cmd is not None
            subprocess.run(
                [
                    cmd,
                    str(src),
                    "-auto-orient",
                    "-resize",
                    f"{width}x{height}^",
                    "-gravity",
                    "center",
                    "-extent",
                    f"{width}x{height}",
                    f"PNG:{tmp_path}",
                ],
                check=True,
                capture_output=True,
                text=True,
            )
        elif backend == "ffmpeg":
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(src),
                    "-vf",
                    f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,crop={width}:{height}",
                    "-frames:v",
                    "1",
                    str(tmp_path),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
        else:
            raise RuntimeError(f"Unsupported backend: {backend}")

        os.replace(tmp_path, dst)
    except subprocess.CalledProcessError as err:
        detail = (err.stderr or err.stdout or str(err)).strip()
        raise RuntimeError(f"{backend} failed converting {src.name} -> {dst.name}: {detail}") from None
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass


def _pick_device_path(existing: object, source_path: str, role: str, index: int | None = None) -> str:
    if (
        isinstance(existing, str)
        and existing != source_path
        and store_art.is_repo_path(existing)
        and store_art.PNG_EXT_RE.search(existing)
    ):
        return existing
    return store_art.default_device_path(role, index)


def plan_device_art(spec: dict) -> tuple[dict | None, list[tuple[str, str, str, int, int]]]:
    """Return `(device_table_or_None, jobs)` where each job is `(role, src_rel, dst_rel, w, h)`."""
    existing = spec.get("device") if isinstance(spec.get("device"), dict) else {}
    existing_shots = existing.get("screenshots") if isinstance(existing.get("screenshots"), list) else []

    device: dict = {}
    jobs: list[tuple[str, str, str, int, int]] = []

    icon = spec.get("icon")
    if isinstance(icon, str) and icon:
        dst = _pick_device_path(existing.get("icon"), icon, "device.icon")
        device["icon"] = dst
        rule = store_art.STORE_ART_RULES["device.icon"]
        jobs.append(("device.icon", icon, dst, rule["width"], rule["height"]))

    cover = spec.get("cover")
    if isinstance(cover, str) and cover:
        dst = _pick_device_path(existing.get("cover"), cover, "device.cover")
        device["cover"] = dst
        rule = store_art.STORE_ART_RULES["device.cover"]
        jobs.append(("device.cover", cover, dst, rule["width"], rule["height"]))

    raw_shots = spec.get("screenshots")
    if isinstance(raw_shots, list) and raw_shots:
        dev_shots: list[str] = []
        rule = store_art.STORE_ART_RULES["device.screenshot"]
        for idx, shot in enumerate(raw_shots):
            if not isinstance(shot, str) or not shot:
                continue
            prev = existing_shots[idx] if idx < len(existing_shots) else None
            dst = _pick_device_path(prev, shot, "device.screenshot", idx + 1)
            dev_shots.append(dst)
            jobs.append(("device.screenshot", shot, dst, rule["width"], rule["height"]))
        if dev_shots:
            device["screenshots"] = dev_shots

    return (device or None), jobs


def validate_project_art(root: Path, spec: dict) -> list[str]:
    """Validate `[device]` table structure and every declared web & handheld art file."""
    errors: list[str] = []
    _, table_errors = store_art.validate_device_table(spec)
    errors.extend(table_errors)
    for rel_path, roles in store_art.store_art_roles(spec).items():
        if not store_art.is_repo_path(rel_path):
            errors.append(f"{rel_path!r} is not a canonical relative path inside the repository.")
            continue
        _, file_errors = store_art.validate_image_file(rel_path, root / rel_path, roles)
        errors.extend(file_errors)
    return errors


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="prepare-art.py",
        description="Generate exact-size handheld PNG art ([device]) from gizlet.toml web art and validate all Store images.",
    )
    p.add_argument("project_dir", nargs="?", default=".", help="project directory containing gizlet.toml (default: .)")
    p.add_argument("--check", action="store_true", help="validate existing web and [device] art without modifying files")
    p.add_argument("--no-toml", action="store_true", help="generate handheld PNGs without editing gizlet.toml")
    p.add_argument(
        "--if-missing",
        action="store_true",
        help="keep existing [device] PNGs that already pass validation instead of regenerating them",
    )
    p.add_argument(
        "--backend",
        choices=("auto", "pillow", "sips", "magick", "ffmpeg"),
        default="auto",
        help="image resizing backend (default: auto)",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    root = Path(args.project_dir).resolve()
    toml_path = root / "gizlet.toml"
    if not toml_path.is_file():
        print(f"error: gizlet.toml is missing from {root}.", file=sys.stderr)
        return 1

    try:
        text = toml_path.read_bytes().decode("utf-8")
        spec = tomllib.loads(text)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as err:
        print(f"error: could not parse {toml_path}: {err}", file=sys.stderr)
        return 1

    if args.check:
        errors = validate_project_art(root, spec)
        for msg in errors:
            print(f"error: {msg}", file=sys.stderr)
        if errors:
            print(f"{len(errors)} art error(s) in {root}", file=sys.stderr)
            return 1
        print(f"All Store art in {root} passed validation.")
        return 0

    device_table, jobs = plan_device_art(spec)
    if not jobs:
        print("gizlet.toml declares no icon, cover, or screenshots; nothing to generate.")
        if spec.get("device") is not None and not args.no_toml:
            updated_text = update_device_section(text, None)
            parsed = tomllib.loads(updated_text)
            expected = {k: v for k, v in spec.items() if k != "device"}
            if parsed == expected:
                toml_path.write_bytes(updated_text.encode("utf-8"))
                print("Removed unused [device] table from gizlet.toml.")
        errors = validate_project_art(root, {k: v for k, v in spec.items() if k != "device"})
        for msg in errors:
            print(f"error: {msg}", file=sys.stderr)
        return 1 if errors else 0

    missing_sources = [src for _, src, _, _, _ in jobs if not (store_art.is_repo_path(src) and (root / src).is_file())]
    if missing_sources:
        for src in missing_sources:
            print(f"error: source art file {src} does not exist in {root}.", file=sys.stderr)
        return 1

    backend: str | None = None
    for role, src_rel, dst_rel, width, height in jobs:
        dst_path = root / dst_rel
        if args.if_missing and dst_path.is_file():
            _, existing_errors = store_art.validate_image_file(dst_rel, dst_path, [role])
            if not existing_errors:
                print(f"Kept {dst_rel} ({width}x{height} PNG)")
                continue
        if backend is None:
            try:
                backend = detect_backend(args.backend)
            except RuntimeError as err:
                print(f"error: {err}", file=sys.stderr)
                return 1
        try:
            resize_cover_png(root / src_rel, dst_path, width, height, backend=backend)
        except RuntimeError as err:
            print(f"error: {err}", file=sys.stderr)
            return 1
        size = dst_path.stat().st_size
        print(f"Generated {dst_rel} ({width}x{height} PNG, {size} bytes) from {src_rel} [{backend}]")

    updated_spec = {**spec, "device": device_table}
    if not args.no_toml and spec.get("device") != device_table:
        updated_text = update_device_section(text, device_table)
        try:
            parsed_new = tomllib.loads(updated_text)
        except tomllib.TOMLDecodeError as err:
            print(f"error: could not safely update gizlet.toml ({err}); add this section manually:", file=sys.stderr)
            print(render_device_block(device_table), file=sys.stderr)
            return 1
        if parsed_new != updated_spec:
            print("error: gizlet.toml round-trip check failed; add this section manually:", file=sys.stderr)
            print(render_device_block(device_table), file=sys.stderr)
            return 1
        toml_path.write_bytes(updated_text.encode("utf-8"))
        spec = parsed_new
        print("Updated [device] in gizlet.toml.")
    elif args.no_toml:
        spec = updated_spec
        print("Skipped editing gizlet.toml (--no-toml). Add or keep:")
        print(render_device_block(device_table).rstrip())

    errors = validate_project_art(root, spec)
    for msg in errors:
        print(f"error: {msg}", file=sys.stderr)
    if errors:
        print(f"{len(errors)} art error(s) in {root}", file=sys.stderr)
        return 1
    print(f"All Store art in {root} passed validation.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
