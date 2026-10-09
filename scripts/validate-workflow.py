#!/usr/bin/env python3
"""Confirm the CDMP attachment watcher export is a complete n8n workflow."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / "workflows" / "cdmp-attachment-watcher.json"

REQUIRED_NODES = [
    "Schedule: weekdays 8am & 4pm",
    "Define watched plans",
    "Fetch plan and attachments",
    "Dedupe (static data)",
    "Should notify?",
    "Has new documents?",
    "Download PDF",
    "Get CDMP folder",
    "Create CDMP folder",
    "Upload to CDMP SharePoint",
    "Extract PDF text",
    "Summarize document",
    "Build alert email",
    "Send via Outlook (O365)",
    "Commit seen state",
]

REQUIRED_PLANS = [
    "CDMP20210005",
    "CDMP20230013",
    "CDMP20230016",
    "CDMP20230017",
    "CDMP20250016",
    "CDMP20250017",
    "CDMP20250019",
]


def main() -> int:
    data = json.loads(WORKFLOW.read_text())
    nodes = data.get("nodes") or []
    names = [node.get("name") for node in nodes]
    missing = [name for name in REQUIRED_NODES if name not in names]
    if missing:
        print("missing nodes: " + ", ".join(missing), file=sys.stderr)
        return 1
    if not data.get("connections"):
        print("workflow has no connections", file=sys.stderr)
        return 1
    define = next(node for node in nodes if node.get("name") == "Define watched plans")
    code = define.get("parameters", {}).get("jsCode", "")
    missing_plans = [plan for plan in REQUIRED_PLANS if plan not in code]
    if missing_plans:
        print("missing plans: " + ", ".join(missing_plans), file=sys.stderr)
        return 1
    print(f"{data.get('name')} — {len(nodes)} nodes, {len(REQUIRED_PLANS)} plans")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
