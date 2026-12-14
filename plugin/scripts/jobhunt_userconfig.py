#!/usr/bin/env python3
"""First-run settings from the plugin's options (Claude Code userConfig).

  python3 jobhunt_userconfig.py notice          SessionStart hook: tells the session which options are set
  python3 jobhunt_userconfig.py seed < in.json  in.json is {"profile": {...}} (panel profile/main, may be {})

Claude Code passes each option the user set at install (or with `claude plugin configure job-hunt-autopilot`) to the
plugin's hooks as CLAUDE_PLUGIN_OPTION_<KEY>. These values only prefill the profile: `seed` returns them for profile
fields that are still empty and never overwrites a value already on the panel, so the panel stays the source of truth.
Values are checked and clamped here; anything invalid is reported and left out. Stdlib only; writes nothing itself.
"""
from __future__ import annotations

import json
import os
import sys

# option key -> (profile field, kind, low, high)
OPTIONS = {
    "target_roles": ("roles", "text", None, None),
    "locations": ("locations", "text", None, None),
    "total_experience_years": ("totalExp", "number", 0, 50),
    "notice_days": ("noticeDays", "number", 0, 180),
    "quick_apply_only": ("quickApplyOnly", "bool", None, None),
    "parallel_platforms": ("parallelPlatforms", "int", 1, 6),
    "run_budget_minutes": ("runBudgetMinutes", "int", 0, 720),
    "referral_mode": ("referralMode", "choice", None, None),
}
CHOICES = {"referral_mode": ("contacts", "off")}
TEXT_MAX = 300


def _raw(key: str, env: dict) -> str | None:
    for name in (f"CLAUDE_PLUGIN_OPTION_{key.upper()}", f"CLAUDE_PLUGIN_OPTION_{key}"):
        v = env.get(name)
        if v is not None and str(v).strip() != "":
            return str(v).strip()
    return None


def read(env: dict | None = None) -> tuple[dict, list[str]]:
    """Return ({profile field: value}, [invalid option messages]) for the options the user set."""
    env = os.environ if env is None else env
    out: dict = {}
    bad: list[str] = []
    for key, (field, kind, lo, hi) in OPTIONS.items():
        v = _raw(key, env)
        if v is None:
            continue
        if kind == "text":
            v = " ".join(v.split())
            if len(v) > TEXT_MAX:
                bad.append(f"{key}: longer than {TEXT_MAX} characters")
                continue
            out[field] = v
        elif kind == "bool":
            low = v.lower()
            if low not in ("true", "false", "1", "0", "yes", "no"):
                bad.append(f"{key}: not true or false")
                continue
            out[field] = low in ("true", "1", "yes")
        elif kind == "choice":
            if v.lower() not in CHOICES[key]:
                bad.append(f"{key}: must be one of {', '.join(CHOICES[key])}")
                continue
            out[field] = v.lower()
        else:
            try:
                n = float(v)
            except ValueError:
                bad.append(f"{key}: not a number")
                continue
            if n != n or not lo <= n <= hi:
                bad.append(f"{key}: must be between {lo} and {hi}")
                continue
            if kind == "int":
                out[field] = int(n)
            else:
                out[field] = str(int(n)) if n == int(n) else f"{n:g}"  # profile number facts are strings
    return out, bad


def _empty(v) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "")


def seed(profile: dict, env: dict | None = None) -> dict:
    values, bad = read(env)
    fill = {f: v for f, v in values.items() if _empty(profile.get(f))}
    kept = sorted(f for f in values if f not in fill)
    return {"set": fill, "kept": kept, "invalid": bad}


def notice(env: dict | None = None) -> str:
    values, bad = read(env)
    if not values and not bad:
        return ""
    parts = []
    if values:
        parts.append("Job Hunt Autopilot first-run settings the user set in the plugin options: "
                     + json.dumps(values, ensure_ascii=False)
                     + ". setup-job-profile uses them for profile fields that are still empty (jobhunt_userconfig.py seed) and does not ask those questions again; the panel profile wins wherever it already has a value.")
    if bad:
        parts.append("Some plugin options were ignored: " + "; ".join(bad) + ".")
    return " ".join(parts)


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in ("notice", "seed"):
        print("usage: jobhunt_userconfig.py notice|seed", file=sys.stderr)
        return 2
    if argv[1] == "notice":
        text = notice()
        if text:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))
        return 0
    try:
        data = json.load(sys.stdin)
        profile = data.get("profile") or {}
        if not isinstance(profile, dict):
            raise ValueError("profile must be an object")
    except (json.JSONDecodeError, ValueError, AttributeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)[:300]}))
        return 2
    print(json.dumps(seed(profile), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
