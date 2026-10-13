#!/usr/bin/env python3
"""Rebuild workflows/cdmp-attachment-watcher.json from the checked-in export."""

import base64
import gzip
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "workflows" / "cdmp-attachment-watcher.json"
PARTS = sorted((ROOT / "workflows" / "source").glob("slice-*.b64"))
EXPECTED_SHA256 = "25c6de7be003dceffa864f299d7d5e935623f3e204f631f4c0ab67d8090637f4"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rebuild() -> bytes:
    if not PARTS:
        print("missing workflows/source/slice-*.b64", file=sys.stderr)
        raise SystemExit(1)
    payload = "".join(path.read_text().strip() for path in PARTS)
    try:
        raw = gzip.decompress(base64.b64decode(payload))
    except Exception as exc:
        print(f"could not rebuild the workflow export: {exc}", file=sys.stderr)
        raise SystemExit(1)
    digest = sha256(raw)
    if digest != EXPECTED_SHA256:
        print(f"rebuilt workflow hash mismatch: {digest}", file=sys.stderr)
        raise SystemExit(1)
    return raw


def main() -> int:
    if OUT.exists() and sha256(OUT.read_bytes()) == EXPECTED_SHA256:
        print("workflow export present")
        return 0
    raw = rebuild()
    OUT.write_bytes(raw)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
