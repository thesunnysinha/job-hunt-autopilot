#!/usr/bin/env python3
"""Cut a release: bump the version and turn the Unreleased changelog entries into a dated release.

  python3 scripts/release.py <patch|minor|major> [--date YYYY-MM-DD] [--dry-run]

plugin.json `version` is the single source of truth (installed copies only update when it changes).
Refuses to run when Unreleased is empty. Prints the commit and tag commands; it never commits or tags.
"""
from __future__ import annotations

import argparse
import datetime
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "plugin"
MANIFEST = ROOT / ".claude-plugin" / "plugin.json"
CODEX_MANIFEST = ROOT / ".codex-plugin" / "plugin.json"
# Installs up to 0.42.1 read this repo-root copy for update notices.
POINTER = ROOT.parent / ".claude-plugin" / "plugin.json"
# Install commands that name the release tag.
PINNED = (ROOT.parent / "README.md", ROOT / "docs" / "CODEX.md")
CHANGELOG = ROOT / "CHANGELOG.md"
# Panel migrations added since the last release are tagged "unreleased" until the release names their version.
MIGRATE = ROOT / "scripts" / "jobhunt_migrate.py"
VER = re.compile(r'("version"\s*:\s*")(\d+)\.(\d+)\.(\d+)(")')


def bump(version: tuple[int, int, int], kind: str) -> tuple[int, int, int]:
    major, minor, patch = version
    return {"major": (major + 1, 0, 0), "minor": (major, minor + 1, 0), "patch": (major, minor, patch + 1)}[kind]


def unreleased(text: str) -> tuple[int, int, str]:
    m = re.search(r"^## \[Unreleased\]\s*\n", text, re.M)
    if not m:
        raise SystemExit("CHANGELOG.md has no '## [Unreleased]' section")
    nxt = re.search(r"^## \[", text[m.end():], re.M)
    end = m.end() + (nxt.start() if nxt else len(text) - m.end())
    return m.start(), end, text[m.end():end].strip()


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["patch", "minor", "major"])
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    manifest = MANIFEST.read_text()
    m = VER.search(manifest)
    if not m:
        raise SystemExit("plugin.json has no semver version")
    old = tuple(int(x) for x in m.group(2, 3, 4))
    new = ".".join(map(str, bump(old, a.kind)))  # type: ignore[arg-type]

    log = CHANGELOG.read_text()
    start, end, body = unreleased(log)
    if not body:
        raise SystemExit("Nothing under [Unreleased]: write the changes there first")
    if re.search(rf"^## \[{re.escape(new)}\]", log, re.M):
        raise SystemExit(f"CHANGELOG.md already has a section for {new}")

    out = log[:start] + f"## [Unreleased]\n\n## [{new}] - {a.date}\n\n{body}\n\n" + log[end:].lstrip("\n")
    print(f"{'.'.join(map(str, old))} -> {new} ({a.kind}), dated {a.date}")
    if a.dry_run:
        return 0
    MANIFEST.write_text(VER.sub(lambda mm: f"{mm.group(1)}{new}{mm.group(5)}", manifest, count=1))
    for other in (CODEX_MANIFEST, POINTER):
        if other.is_file():
            other.write_text(VER.sub(lambda mm: f"{mm.group(1)}{new}{mm.group(5)}", other.read_text(), count=1))
    for doc in PINNED:
        if doc.is_file():
            doc.write_text(re.sub(rf"\bv{re.escape('.'.join(map(str, old)))}\b", f"v{new}", doc.read_text()))
    if MIGRATE.is_file():
        MIGRATE.write_text(MIGRATE.read_text().replace('("unreleased",', f'("{new}",'))
    CHANGELOG.write_text(out)
    print(f"Next: git add -A && git commit -m 'Release {new}' && git tag v{new} && git push origin main --tags")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
