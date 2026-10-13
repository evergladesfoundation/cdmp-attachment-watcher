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
    "Time saved: checked applications",
    "Dedupe (static data)",
    "Should notify?",
    "Has new documents?",
    "Download PDF",
    "Get CDMP folder",
    "Create CDMP folder",
    "Upload to CDMP SharePoint",
    "Extract PDF text",
    "Summarize document",
    "Time saved: filed a document",
    "Build alert email",
    "Time saved: sent a change alert",
    "Send via Outlook (O365)",
    "Commit seen state",
]

ERROR_WORKFLOW = ROOT / "workflows" / "cdmp-error-notification.json"
ERROR_WORKFLOW_ID = "jbFkyBYy03DhWsj5"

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
    email = next(node for node in nodes if node.get("name") == "Build alert email")
    email_code = email.get("parameters", {}).get("jsCode", "")
    summary_markers = [
        "Summary:",
        "I don't have access to the actual PDF",
        "Based solely on the filename and metadata",
        "Keep summary only",
        "function summaryHtml",
    ]
    missing_markers = [marker for marker in summary_markers if marker not in email_code]
    if missing_markers:
        print("email summary section missing: " + ", ".join(missing_markers), file=sys.stderr)
        return 1
    summarize = next(node for node in nodes if node.get("name") == "Summarize document")
    system = summarize.get("parameters", {}).get("options", {}).get("system", "")
    if "limited summary" not in system:
        print("summary model instructions do not describe the limited summary", file=sys.stderr)
        return 1
    settings = data.get("settings") or {}
    if settings.get("timeSavedMode") != "dynamic":
        print("time saved is not dynamic", file=sys.stderr)
        return 1
    if settings.get("errorWorkflow") != ERROR_WORKFLOW_ID:
        print("error workflow is not linked", file=sys.stderr)
        return 1
    if not time_saved_ok(nodes, data["connections"]):
        return 1
    if not error_workflow_ok():
        return 1
    print(f"{data.get('name')} — {len(nodes)} nodes, {len(REQUIRED_PLANS)} plans")
    return 0


def node_by_name(nodes, name):
    return next(node for node in nodes if node.get("name") == name)


def time_saved_ok(nodes, connections) -> bool:
    expected = {
        "Time saved: checked applications": ("perItem", 2),
        "Time saved: filed a document": ("once", 15),
        "Time saved: sent a change alert": ("once", 5),
    }
    for name, (mode, minutes) in expected.items():
        node = node_by_name(nodes, name)
        if node.get("type") != "n8n-nodes-base.timeSaved":
            print(f"{name} is not a time saved node", file=sys.stderr)
            return False
        params = node.get("parameters") or {}
        if params.get("mode") != mode or params.get("minutesSaved") != minutes:
            print(f"{name} minutes do not match {minutes} {mode}", file=sys.stderr)
            return False
    links = {
        ("Fetch plan and attachments", 0): "Time saved: checked applications",
        ("Time saved: checked applications", 0): "Dedupe (static data)",
        ("Keep summary only", 0): "Time saved: filed a document",
        ("Time saved: filed a document", 0): "Loop one document",
        ("Has new documents?", 1): "Time saved: sent a change alert",
        ("Time saved: sent a change alert", 0): "Build alert email",
    }
    for (source, output), target in links.items():
        branch = connections.get(source, {}).get("main", [])
        if output >= len(branch) or not branch[output] or branch[output][0].get("node") != target:
            print(f"{source} does not connect to {target}", file=sys.stderr)
            return False
    return True


def error_workflow_ok() -> bool:
    if not ERROR_WORKFLOW.exists():
        print("missing error notification workflow", file=sys.stderr)
        return False
    data = json.loads(ERROR_WORKFLOW.read_text())
    nodes = data.get("nodes") or []
    names = [node.get("name") for node in nodes]
    for name in ("Error Trigger", "Build error email", "Send error email"):
        if name not in names:
            print("error workflow missing " + name, file=sys.stderr)
            return False
    trigger = node_by_name(nodes, "Error Trigger")
    if trigger.get("type") != "n8n-nodes-base.errorTrigger":
        print("error workflow does not start from the error trigger", file=sys.stderr)
        return False
    code = node_by_name(nodes, "Build error email").get("parameters", {}).get("jsCode", "")
    for marker in (
        "cdmp-alerts@evergladesfoundation.org",
        "[CDMP] Watcher failed",
        "The weekday run failed",
        "execution.url",
        "trigger.error",
    ):
        if marker not in code:
            print("error email is missing " + marker, file=sys.stderr)
            return False
    connections = data.get("connections") or {}
    expected_links = {
        "Error Trigger": "Build error email",
        "Build error email": "Send error email",
    }
    for source, target in expected_links.items():
        branch = connections.get(source, {}).get("main", [])
        if not branch or not branch[0] or branch[0][0].get("node") != target:
            print(f"{source} does not connect to {target}", file=sys.stderr)
            return False
    send = node_by_name(nodes, "Send error email")
    if send.get("type") != "n8n-nodes-base.microsoftOutlook":
        print("error email does not use Outlook", file=sys.stderr)
        return False
    return True


if __name__ == "__main__":
    raise SystemExit(main())
