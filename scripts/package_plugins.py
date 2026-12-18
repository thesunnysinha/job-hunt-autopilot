#!/usr/bin/env python3
"""Build the Claude and Codex release archives from the current Git commit.

Each archive holds the plugin folder's files at its top (LICENSE and notices included), the repo's README, and a
marketplace file that points at the archive itself, so an extracted archive installs as a local marketplace.
Every entry carries the commit time, so the same commit always builds the same bytes.
"""
from __future__ import annotations

import argparse
import io
import json
import subprocess
import time
import zipfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
PLUGIN = "plugin"
# From the repo root, not the plugin folder.
REPO_FILES = ("README.md",)
# Paths inside the plugin folder.
COMMON = (
    "CHANGELOG.md", "LICENSE", "THIRD_PARTY_NOTICES.md", "agents", "assets", "docs", "requirements-runtime.txt",
    "scripts/guardlib.py", "scripts/guardscope.py", "scripts/jobhunt", "scripts/jobhunt_crawl.py", "scripts/jobhunt_runcheck.py", "scripts/jobhunt_feeds.py", "scripts/jobhunt_followups.py", "scripts/jobhunt_formscan.py", "scripts/jobhunt_gates.py", "scripts/jobhunt_insights.py", "scripts/jobhunt_answers.py", "scripts/jobhunt_live.py", "scripts/jobhunt_match.py", "scripts/jobhunt_outreach.py", "scripts/jobhunt_posting.py", "scripts/jobhunt_prep.py", "scripts/jobhunt_recipes.py", "scripts/jobhunt_referrals.py", "scripts/jobhunt_robots.py", "scripts/jobhunt_whatsnew.py",
    "scripts/jobhunt_workflow.py", "scripts/shotprep.py", "skills",
)
HOSTS = {
    "claude": (
        ".claude-plugin/plugin.json", ".mcp.json", "hooks", "scripts/ensure-deps.sh",
        "scripts/guard.py", "scripts/jobhunt_migrate.py", "scripts/jobhunt_userconfig.py", "scripts/jobhunt_telegram.py", "workflows",
    ),
    "codex": (
        ".codex-plugin", ".codex/agents", "codex-hooks", "codex-site",
        "codex-skills", "scripts/codex_gate.py", "scripts/codex_guard.py",
        "scripts/jobhunt_site.py",
    ),
}
# The repo's marketplace file for each host, written into the archive with the plugin at "./".
MARKETPLACE = {"claude": ".claude-plugin/marketplace.json", "codex": ".agents/plugins/marketplace.json"}


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=REPO)


def local_marketplace(host: str) -> bytes:
    data = json.loads(git("show", f"HEAD:{MARKETPLACE[host]}"))
    for plugin in data["plugins"]:
        if host == "claude":
            plugin["source"] = "./"
        else:
            plugin["source"]["path"] = "./"
    return (json.dumps(data, indent=2) + "\n").encode()


def plugin_relative(text: bytes) -> bytes:
    """Point repo-root doc links at the archive's top, where the plugin folder's files sit."""
    return text.replace(b"](plugin/", b"](").replace(b"`plugin/", b"`").replace(b'"plugin/', b'"')


def entry(name: str, when: tuple[int, ...], executable: bool = False) -> zipfile.ZipInfo:
    """A ZIP entry with Unix modes set explicitly; git writes mode 0, which unzip reads as no access."""
    info = zipfile.ZipInfo(name, date_time=when)  # type: ignore[arg-type]
    info.create_system = 3
    if name.endswith("/"):
        info.external_attr = (0o40755 << 16) | 0x10
        info.compress_type = zipfile.ZIP_STORED
    else:
        info.external_attr = (0o100755 if executable else 0o100644) << 16
        info.compress_type = zipfile.ZIP_DEFLATED
    return info


def archive(host: str, paths: tuple[str, ...]) -> bytes:
    prefix = f"job-hunt-autopilot-{host}/"
    when = time.gmtime(int(git("log", "-1", "--format=%ct", "HEAD")))[:6]
    payload = git("archive", "--format=zip", f"--prefix={prefix}", f"HEAD:{PLUGIN}", "--", *COMMON, *paths)
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(payload)) as src, zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        # git stamps entries in the builder's local time; restamp every entry with the commit time in UTC.
        for info in src.infolist():
            git_mode = info.external_attr >> 16
            z.writestr(entry(info.filename, when, executable=bool(git_mode & 0o111)), src.read(info))
        for name in REPO_FILES:
            z.writestr(entry(prefix + name, when), plugin_relative(git("show", f"HEAD:{name}")))
        z.writestr(entry(prefix + MARKETPLACE[host], when), local_marketplace(host))
    return buf.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tag", help="Check that this release tag matches both plugin versions.")
    args = parser.parse_args()
    versions = {
        host: json.loads(git("show", f"HEAD:{PLUGIN}/.{host}-plugin/plugin.json"))["version"]
        for host in HOSTS
    }
    if len(set(versions.values())) != 1:
        parser.error(f"Plugin manifest versions differ: {versions}")
    expected_tag = "v" + versions["claude"]
    if args.tag and args.tag != expected_tag:
        parser.error(f"Tag {args.tag} does not match plugin version {expected_tag}")

    archives = {f"job-hunt-autopilot-{host}.zip": archive(host, paths) for host, paths in HOSTS.items()}
    args.output.mkdir(parents=True, exist_ok=True)
    for name, payload in archives.items():
        output = args.output / name
        output.write_bytes(payload)
        print(output)


if __name__ == "__main__":
    main()
