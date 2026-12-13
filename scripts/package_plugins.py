#!/usr/bin/env python3
"""Build the Claude and Codex release archives from the current Git commit."""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COMMON = (
    "LICENSE", "README.md", "THIRD_PARTY_NOTICES.md", "agents", "assets", "docs", "requirements-runtime.txt",
    "scripts/guardlib.py", "scripts/jobhunt", "scripts/jobhunt_crawl.py", "scripts/jobhunt_runcheck.py", "scripts/jobhunt_feeds.py", "scripts/jobhunt_followups.py", "scripts/jobhunt_formscan.py", "scripts/jobhunt_gates.py", "scripts/jobhunt_insights.py", "scripts/jobhunt_answers.py", "scripts/jobhunt_live.py", "scripts/jobhunt_match.py", "scripts/jobhunt_posting.py", "scripts/jobhunt_prep.py", "scripts/jobhunt_recipes.py", "scripts/jobhunt_referrals.py",
    "scripts/jobhunt_workflow.py", "scripts/shotprep.py", "skills",
)
HOSTS = {
    "claude": (
        ".claude-plugin", ".mcp.json", "hooks", "scripts/ensure-deps.sh",
        "scripts/guard.py", "scripts/jobhunt_migrate.py", "scripts/jobhunt_userconfig.py", "workflows",
    ),
    "codex": (
        ".agents/plugins/marketplace.json", ".codex-plugin", ".codex/agents", "codex-hooks", "codex-site",
        "codex-skills", "scripts/codex_gate.py", "scripts/codex_guard.py",
        "scripts/jobhunt_site.py",
    ),
}


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tag", help="Check that this release tag matches both plugin versions.")
    args = parser.parse_args()
    versions = {
        host: json.loads(git("show", f"HEAD:.{host}-plugin/plugin.json"))["version"]
        for host in HOSTS
    }
    if len(set(versions.values())) != 1:
        parser.error(f"Plugin manifest versions differ: {versions}")
    expected_tag = "v" + versions["claude"]
    if args.tag and args.tag != expected_tag:
        parser.error(f"Tag {args.tag} does not match plugin version {expected_tag}")

    archives = {
        f"job-hunt-autopilot-{host}.zip": git(
            "archive", "--format=zip", f"--prefix=job-hunt-autopilot-{host}/",
            "HEAD", "--", *COMMON, *paths,
        )
        for host, paths in HOSTS.items()
    }
    args.output.mkdir(parents=True, exist_ok=True)
    for name, payload in archives.items():
        output = args.output / name
        output.write_bytes(payload)
        print(output)


if __name__ == "__main__":
    main()
