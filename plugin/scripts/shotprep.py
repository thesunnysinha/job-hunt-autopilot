#!/usr/bin/env python3
"""Shrink a screenshot into a small data URL for the panel.

  shotprep.py <image> <out.json> [--max-bytes 120000]

Writes {"dataUrl": "data:image/jpeg;base64,...", "bytes": N}. Exit 2 if Pillow is missing or the image cannot be
made small enough. Never pass a screenshot of a page that shows a password, code or token.
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import sys


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("out")
    ap.add_argument("--max-bytes", type=int, default=120_000)
    a = ap.parse_args(argv)
    try:
        from PIL import Image
    except ImportError:
        print("Pillow is not installed", file=sys.stderr)
        return 2
    im = Image.open(a.image).convert("RGB")
    for width, quality in ((900, 70), (900, 55), (760, 55), (640, 45), (520, 40)):
        w = min(width, im.width)
        small = im.resize((w, max(1, round(im.height * w / im.width))))
        buf = io.BytesIO()
        small.save(buf, "JPEG", quality=quality, optimize=True)
        url = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        if len(url) <= a.max_bytes:
            with open(a.out, "w") as f:
                json.dump({"dataUrl": url, "bytes": len(url)}, f)
            return 0
    print("could not get under the size limit", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
