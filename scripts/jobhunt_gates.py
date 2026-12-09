#!/usr/bin/env python3
"""Stable entry point for the gates: python3 jobhunt_gates.py <fit|answer|safety|transition|tailor|drivepath|lint|reply|memory|account|sync|link> < input.json"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from jobhunt.cli import gates_main  # noqa: E402

if __name__ == "__main__":
    sys.exit(gates_main(sys.argv))
