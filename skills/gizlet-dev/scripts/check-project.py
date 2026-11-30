#!/usr/bin/env python3
"""Check a Gizlet project against the gizlet-dev conventions.

Usage: check-project.py [PROJECT_DIR]

Prints one line per finding with the guide that defines the rule, relative to
the gizlet-dev skill directory, then a summary. Exits 1 when it finds an error.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("check-project.py needs Python 3.11 or newer for tomllib.")

import tomllib

SETUP = "references/project-setup.md"
DEVELOPMENT = "references/development.md"
MIGRATION = "references/migration.md"
RELEASE = "references/release.md"
ASSETS = "references/cc0-assets.md"
SPEC = "https://github.com/gizlet/gizlet/blob/main/docs/gizlet-toml.md"

ID = re.compile(r"[a-z0-9_-]+(\.[a-z0-9_-]+)+")
VERSION = re.compile(r"[0-9][0-9A-Za-z.+-]{0,63}")
TARGET = re.compile(r"[a-z0-9_]+(-[a-z0-9_.]+){2,3}")
BUTTONS = ("dpad", "a", "b", "x", "y", "l", "r", "start", "select")
TIERS = ("lite", "full")
PLACEHOLDERS = ("PROJECT_NAME", "PURPOSE_SENTENCE", "RUN_DESCRIPTION", "BUILD_DESCRIPTION", "TEST_DESCRIPTION", "SKILL_REVISION")
LICENSES = ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING")
LOCKFILES = {"Cargo.toml": "Cargo.lock", "pubspec.yaml": "pubspec.lock"}
COMMANDS = ("run", "build", "test", "package")
STORE_RELEASE = "gizlet/.github/.github/workflows/store-release.yml@"

findings = []


def report(level, rule, message, guide):
    findings.append((level, rule, f"{message} See {guide}."))


def git(root, *arguments):
    return subprocess.run(["git", "-C", str(root), *arguments], capture_output=True, text=True)


def ignored(root, path):
    return git(root, "check-ignore", "-q", path).returncode == 0


def canonical(path):
    return isinstance(path, str) and not path.startswith("/") and all(part not in ("", ".", "..") for part in path.split("/"))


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


def check_packages(packages):
    if not isinstance(packages, list) or not packages:
        report("error", "packages", "gizlet.toml declares no [[packages]].", SPEC)
        return
    seen = set()
    for index, package in enumerate(packages):
        package = package if isinstance(package, dict) else {}
        target, tier, entry = (package.get(key) for key in ("target", "tier", "entry"))
        where = f"packages[{index}]"
        if not (isinstance(target, str) and TARGET.fullmatch(target)):
            report("error", "packages", f"{where} needs a target triple.", SPEC)
        if tier not in TIERS:
            report("error", "packages", f"{where} needs tier lite or full.", SPEC)
        if not canonical(entry):
            report("error", "packages", f"{where} needs an entry path relative to the package root.", SPEC)
        pair = (str(target), str(tier))
        if pair in seen:
            report("error", "packages", f"{where} repeats {pair[0]} {pair[1]}.", SPEC)
        seen.add(pair)


def check_controls(controls):
    if not isinstance(controls, list) or not controls:
        report("warn", "controls", "gizlet.toml lists no controls; describe the buttons the app uses.", SPEC)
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
    if not (isinstance(spec.get("version"), str) and VERSION.fullmatch(spec["version"])):
        report("error", "version", "gizlet.toml needs a version that starts with a digit, such as 0.1.0.", SPEC)
    check_packages(spec.get("packages"))
    if not spec.get("description"):
        report("warn", "description", "gizlet.toml has no description, so the Store keeps the gizlet unlisted.", SPEC)
    if not spec.get("icon"):
        report("warn", "icon", "gizlet.toml names no icon, so the Store keeps the gizlet unlisted.", SPEC)
    screenshots = spec.get("screenshots", [])
    screenshots = screenshots if isinstance(screenshots, list) else []
    if not screenshots:
        report("warn", "screenshots", "gizlet.toml lists no screenshots; add real 640x480 captures of the app.", SPEC)
    elif len(screenshots) > 8:
        report("error", "screenshots", "gizlet.toml lists more than 8 screenshots.", SPEC)
    files = [spec[key] for key in ("icon", "cover", "pattern") if key in spec] + screenshots
    about = spec.get("about", {})
    for language, page in (about.items() if isinstance(about, dict) else []):
        if not str(page).lower().endswith(".md"):
            report("error", "about", f"about.{language} must name a Markdown file.", SPEC)
        files.append(page)
    for file in files:
        if not (canonical(file) and (root / file).is_file()):
            report("error", "files", f"gizlet.toml names {file}, which is not a file in the repository.", SPEC)
    check_controls(spec.get("controls"))


def check_commands(root):
    dev = root / "scripts" / "dev.sh"
    if not dev.is_file():
        report("error", "dev-sh", "scripts/dev.sh is missing.", DEVELOPMENT)
    else:
        mode = git(root, "ls-files", "--stage", "--", "scripts/dev.sh").stdout
        if not os.access(dev, os.X_OK) or mode.startswith("100644"):
            report("error", "dev-sh", "scripts/dev.sh is not executable in the working tree or in Git.", DEVELOPMENT)
        text = dev.read_text(encoding="utf-8")
        missing = [command for command in COMMANDS if not re.search(rf"\b{command}\b", text)]
        if missing:
            report("error", "dev-sh", f"scripts/dev.sh does not handle: {', '.join(missing)}.", DEVELOPMENT)
    for manifest, lockfile in LOCKFILES.items():
        if (root / manifest).is_file() and (not (root / lockfile).is_file() or ignored(root, lockfile)):
            report("error", "lockfile", f"{manifest} needs a committed {lockfile}.", DEVELOPMENT)


def check_ci(top):
    workflows = sorted((top / ".github" / "workflows").glob("*.y*ml"))
    publishing = [workflow for workflow in workflows if STORE_RELEASE in workflow.read_text(encoding="utf-8")]
    if not publishing:
        report("error", "ci", "No workflow publishes through gizlet/.github's store-release.yml.", RELEASE)
        return
    if len(publishing) > 1:
        names = ", ".join(workflow.name for workflow in publishing)
        report("error", "ci", f"More than one workflow publishes to the Store: {names}.", MIGRATION)
    for workflow in publishing:
        text = workflow.read_text(encoding="utf-8")
        name = workflow.relative_to(top).as_posix()
        if "id-token: write" not in text:
            report("error", "ci", f"{name} does not grant id-token: write for the Store release.", RELEASE)
        if STORE_RELEASE + "latest" not in text:
            report("warn", "ci", f"{name} pins store-release.yml instead of using @latest.", RELEASE)
        if not re.search(r"\b(pull_request|issue_comment)\b", text):
            report("warn", "ci", f"{name} does not build pull requests.", MIGRATION)
        if "dev.sh" not in text:
            report("warn", "ci", f"{name} does not build through scripts/dev.sh.", MIGRATION)


def check_assets(root):
    assets = root / "assets"
    records = [root / "ASSETS.md", *assets.rglob("ASSETS.md"), *assets.rglob("CREDITS.md")] if assets.is_dir() else []
    if assets.is_dir() and not any(record.is_file() for record in records):
        report("warn", "assets", "assets/ has no ASSETS.md recording each third-party asset's source and license.", ASSETS)


def main():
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
    check_manifest(root)
    check_commands(root)
    check_ci(top)
    check_assets(root)
    findings.sort(key=lambda finding: finding[0] != "error")
    for level, rule, message in findings:
        print(f"{level:5}  {rule:11}  {message}")
    errors = sum(level == "error" for level, _, _ in findings)
    print(f"{errors} error(s), {len(findings) - errors} warning(s) in {root}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
