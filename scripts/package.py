#!/usr/bin/env python3
"""Create a source release using an explicit file allowlist."""

import argparse
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent.parent
ROOT_FILES = (
    "README.md", "LICENSE", "VERSION", "CHANGELOG.md", "CONTRIBUTING.md",
    "SECURITY.md", "config.example.json", ".gitignore", ".gitattributes", ".editorconfig",
)
RELEASE_FILES = ROOT_FILES + (
    "hooks/on-stop.py", "hooks/codex_rpc.py", "hooks/codex_state.py",
    "hooks/title_runtime.py", "hooks/codex_desktop.py", "hooks/desktop_title.mjs",
    "scripts/install.py", "scripts/package.py",
    "tests/test_install.py", "tests/test_title_logic.py", "tests/test_package.py",
    "tests/desktop_title.test.mjs",
    "docs/ARCHITECTURE.md", "docs/TROUBLESHOOTING.md", "docs/PRIVACY.md", "docs/PUBLISHING.md",
    "examples/hooks.windows.json", ".github/workflows/ci.yml",
    ".github/ISSUE_TEMPLATE/bug_report.yml", ".github/ISSUE_TEMPLATE/feature_request.yml",
)


def release_files(root):
    root = Path(root).resolve()
    files = [root / name for name in RELEASE_FILES]
    for path in files:
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError("Invalid release file: %s" % path.name)
    return sorted(files, key=lambda path: path.relative_to(root).as_posix())


def package(root=ROOT, output_dir=None):
    root = Path(root).resolve()
    version = (root / "VERSION").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?", version):
        raise ValueError("VERSION must contain a semantic version")
    files = release_files(root)
    output_dir = Path(output_dir) if output_dir is not None else root / "dist"
    destination = output_dir / ("codex-smart-title-v" + version + ".zip")
    if destination.exists():
        raise FileExistsError("Release already exists; choose a new output directory or version")
    output_dir.mkdir(parents=True, exist_ok=True)
    with ZipFile(destination, "x", compression=ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, "codex-smart-title/" + path.relative_to(root).as_posix())
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    try:
        destination = package(output_dir=args.output_dir)
    except (OSError, ValueError) as exc:
        parser.exit(1, "Packaging failed: %s\n" % exc)
    print(destination)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
