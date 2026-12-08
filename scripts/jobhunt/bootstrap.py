"""Finds pydantic when the SessionStart hook installed it into the plugin data folder.

Claude Code does not export CLAUDE_PLUGIN_DATA to commands run by the Bash tool, so this
looks at the variable first and then at the default data location. Imports no third-party code.
"""
from __future__ import annotations

import glob
import importlib.util
import os
import sys


def _candidates() -> list[str]:
    out = []
    data = os.environ.get("CLAUDE_PLUGIN_DATA")
    if data:
        out.append(os.path.join(data, "site"))
    home = os.path.expanduser("~")
    out += sorted(glob.glob(os.path.join(home, ".claude", "plugins", "data", "*job-hunt-autopilot*", "site")))
    return out


def ensure_pydantic() -> bool:
    """True when pydantic can be imported, after adding the plugin data site folder if needed."""
    if importlib.util.find_spec("pydantic") is not None:
        return True
    for path in _candidates():
        if os.path.isdir(path):
            sys.path.insert(0, path)
            if importlib.util.find_spec("pydantic") is not None:
                return True
            sys.path.remove(path)
    return False
