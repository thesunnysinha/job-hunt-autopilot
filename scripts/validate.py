#!/usr/bin/env python3
"""Validate plugin structure and block personal data before commit or release."""
import json
import re
import subprocess
import sys
from pathlib import Path

repo = Path(__file__).resolve().parent.parent
root = repo / "plugin"  # the plugin itself; repo-level files (README, evals, tests) are read from repo
errors = []
KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

manifest = root / ".claude-plugin" / "plugin.json"
try:
    meta = json.loads(manifest.read_text())
    if not KEBAB.match(meta.get("name", "")):
        errors.append("plugin.json: name must be kebab-case")
    if not re.match(r"^\d+\.\d+\.\d+$", meta.get("version", "")):
        errors.append("plugin.json: version must be semver")
    icon = meta.get("icon")
    if icon and not (root / icon).is_file():
        errors.append(f"plugin.json: icon file not found: {icon}")
except Exception as e:
    errors.append(f"plugin.json unreadable: {e}")

for skill_dir in sorted((root / "skills").iterdir()):
    if not skill_dir.is_dir():
        continue
    md = skill_dir / "SKILL.md"
    if not md.exists():
        errors.append(f"{skill_dir.name}: missing SKILL.md")
        continue
    text = md.read_text()
    m = re.match(r"^---\nname: (.+)\ndescription: (.+)\n(?:[A-Za-z-]+: .+\n)*---\n", text)
    if not m:
        errors.append(f"{skill_dir.name}: SKILL.md needs frontmatter with name and description")
        continue
    if m.group(1).strip() != skill_dir.name:
        errors.append(f"{skill_dir.name}: frontmatter name must match folder")
    if len(m.group(2)) > 400:
        errors.append(f"{skill_dir.name}: description too long (max 400 chars)")

for agent in sorted((root / "agents").glob("*.md")) if (root / "agents").is_dir() else []:
    m = re.match(r"^---\nname: (.+)\ndescription: (.+)\n(?:[A-Za-z-]+: .+\n)*---\n", agent.read_text())
    if not m or m.group(1).strip() != agent.stem:
        errors.append(f"agents/{agent.name}: frontmatter name must match file name")

# The skill and agent counts named in the docs stay in step with the folders, and the Codex
# package carries exactly the shared skills and agents (plus its own helper skills).
CODEX_ONLY_SKILLS = {"job-hunt-pilot", "job-hunt-run", "job-hunt-schedule", "job-hunt-setup"}
skill_names = {d.name for d in (root / "skills").iterdir() if (d / "SKILL.md").is_file()}
agent_names = {p.stem for p in (root / "agents").glob("*.md")} if (root / "agents").is_dir() else set()
count_claims = [
    ("docs/CODEX.md", r"all\s+(\d+)\s+shared\s+skills", len(skill_names), "shared skills"),
    ("docs/CODEX.md", r"all\s+(\d+)\s+corresponding\s+project\s+agents", len(agent_names), "project agents"),
    ("../README.md", r"The\s+(\d+)\s+agents\s+behind\s+them", len(agent_names), "agents"),
]
for doc, pattern, actual, what in count_claims:
    try:
        said = re.findall(pattern, (root / doc).read_text())
    except OSError as e:
        errors.append(f"{doc} unreadable: {e}")
        continue
    if not said:
        errors.append(f"{doc}: the sentence giving the number of {what} is missing or reworded (validate.py looks for it)")
    for n in said:
        if int(n) != actual:
            errors.append(f"{doc}: says {n} {what}, the folder has {actual}")
codex_agents = root / ".codex" / "agents"
if not codex_agents.is_dir():
    errors.append(".codex/agents is missing")
else:
    codex_agent_names = {p.stem for p in codex_agents.glob("*.toml")}
    for name in sorted(agent_names - codex_agent_names):
        errors.append(f".codex/agents: no {name}.toml for agents/{name}.md")
    for name in sorted(codex_agent_names - agent_names):
        errors.append(f".codex/agents/{name}.toml has no agents/{name}.md")
codex_skills = root / "codex-skills"
if not codex_skills.is_dir():
    errors.append("codex-skills is missing")
else:
    codex_skill_names = {d.name for d in codex_skills.iterdir() if (d / "SKILL.md").is_file()}
    for name in sorted(skill_names - codex_skill_names):
        errors.append(f"codex-skills: shared skill {name} is missing")
    for name in sorted(codex_skill_names - skill_names - CODEX_ONLY_SKILLS):
        errors.append(f"codex-skills/{name} is not a shared skill or a known Codex helper")

# Version and changelog stay in step: plugin.json is the source of truth, CHANGELOG.md has one section per release.
try:
    ver = meta.get("version", "")
    log = (root / "CHANGELOG.md").read_text()
    heads = re.findall(r"^## \[([^\]]+)\]", log, re.M)
    releases = [h for h in heads if h != "Unreleased"]
    tup = lambda v: tuple(int(x) for x in v.split("."))
    if not heads or heads[0] not in ("Unreleased", ver):
        errors.append("CHANGELOG.md: top section must be [Unreleased] or the current version")
    if "Unreleased" not in heads:
        errors.append("CHANGELOG.md: missing [Unreleased] section")
    if ver and ver not in releases:
        errors.append(f"CHANGELOG.md: no section for plugin.json version {ver}")
    if releases and ver and tup(releases[0]) != tup(ver):
        errors.append(f"CHANGELOG.md: newest release {releases[0]} does not match plugin.json version {ver}")
    if any(tup(a) <= tup(b) for a, b in zip(releases, releases[1:], strict=False)):
        errors.append("CHANGELOG.md: releases must be newest first with no duplicates")
except (OSError, ValueError) as e:
    errors.append(f"CHANGELOG.md unreadable or malformed: {e}")

hooks = root / "hooks" / "hooks.json"
if hooks.exists():
    try:
        json.loads(hooks.read_text())
    except Exception as e:
        errors.append(f"hooks/hooks.json unreadable: {e}")
    for sh in (root / "scripts").glob("*.sh"):
        if sys.platform != "win32" and not sh.stat().st_mode & 0o111:
            errors.append(f"scripts/{sh.name} must be executable")

if hooks.exists():
    hj = json.loads(hooks.read_text())
    if "PreToolUse" not in hj.get("hooks", {}):
        errors.append("hooks/hooks.json: PreToolUse guard hook missing")
    if not (root / "scripts" / "guard.py").is_file() or not (root / "scripts" / "guardlib.py").is_file():
        errors.append("scripts/guard.py and scripts/guardlib.py are required by the guard hook")

for case in sorted((repo / "evals").glob("*/")) if (repo / "evals").is_dir() else []:
    if not (case / "prompt.md").exists() or not list((case / "graders").glob("*.md")):
        errors.append(f"evals/{case.name}: needs prompt.md and at least one grader")


dash = root / "skills" / "setup-dashboard" / "references" / "dashboard.html"
if not dash.is_file():
    errors.append("setup-dashboard: references/dashboard.html missing")
else:
    html = dash.read_text()
    for need in ('id="nav"', 'id="main"', "claude.use(\"db\")", "prefers-color-scheme", "data-theme"):
        if need not in html:
            errors.append(f"dashboard.html: missing {need}")
    if re.search(r"<script[^>]+src=|<link[^>]+href=\"http|@import", html):
        errors.append("dashboard.html: must be self-contained (no external scripts, styles or fonts)")
    if "\u2014" in html:
        errors.append("dashboard.html: no em dashes")

patterns = {
    "email address": re.compile(r"[\w.+-]+@(?!example\.com)[A-Za-z][\w-]*\.[A-Za-z][\w.]*"),
    "phone number": re.compile(r"(?<!\d)(\+?91[- ]?)?[6-9]\d{9}(?!\d)"),
    "artifact link": re.compile(r"claude\.ai/artifact/[A-Za-z0-9]+"),
    "password assignment": re.compile(r"(?i)password\s*[:=]\s*\S+"),
}
skip = {"LICENSE", "validate.py"}
# Only what can be committed: tracked files and new files git does not ignore.
try:
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                            cwd=repo, capture_output=True, check=True).stdout
except (OSError, subprocess.CalledProcessError):
    listed = None
names = [name.decode() for name in (listed or b"").split(b"\0") if name]
if listed is None:
    errors.append("cannot list files with git, personal-data scan did not run")
elif "scripts/validate.py" not in names:  # an ignored copy lists nothing, or not this repo's files
    errors.append("git does not list scripts/validate.py, personal-data scan did not run")
for f in (repo / name for name in names):
    if not f.is_file() or f.name in skip or f.suffix in {".plugin", ".zip"}:
        continue
    try:
        text = f.read_text()
    except UnicodeDecodeError:
        continue
    for label, pat in patterns.items():
        if pat.search(text):
            errors.append(f"{f.relative_to(repo)}: looks like it contains a {label}")

if errors:
    print("FAILED")
    for e in errors:
        print(" -", e)
    sys.exit(1)
print("OK")
