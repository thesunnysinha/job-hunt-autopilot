#!/usr/bin/env python3
"""Stable entry point for the workflow: python3 jobhunt_workflow.py <advance|plan|catchup|budget|recover|handover|expire|confirm|pace|routes|invites|lock> < input.json"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from jobhunt.cli import workflow_main  # noqa: E402

if __name__ == "__main__":
    sys.exit(workflow_main(sys.argv))
