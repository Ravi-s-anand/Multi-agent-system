"""Export one execution from the running platform as JSON + a Markdown report (stdlib only).

Usage
  python scripts/export_execution.py <execution_id> [--api http://localhost:8080/api] [--out docs/samples] [--name hr-rag-chatbot]
  python scripts/export_execution.py latest            # newest execution

Writes <name>.execution.json (the full GET /api/executions/{id} payload: agent inputs/outputs,
A2A task ids, logs, final report) and <name>.report.md (the consolidated report).
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

AGENT_NAMES = {
    "requirement_analysis": "Requirement Analysis Agent",
    "architecture": "Architecture Design Agent",
    "security_risk": "Security & Risk Agent",
    "project_plan": "Project Planning Agent",
    "orchestrator": "Master Orchestrator",
}


def get(api: str, path: str) -> dict:
    with urllib.request.urlopen(f"{api.rstrip('/')}{path}", timeout=15) as r:  # noqa: S310 (local API)
        return json.load(r)


def report_markdown(e: dict) -> str:
    r = e["final_response"]
    lines = [
        f"# {r['title']}",
        "",
        f"- **Status:** {r['status']}",
        f"- **Execution id / A2A context:** `{e['id']}`",
        f"- **Generated:** {r['generated_at']}",
        f"- **Processing time:** {e['duration_seconds']} s",
        "",
        "## Business request",
        "",
        "> " + e["user_input"].replace("\n", "\n> "),
        "",
        "## Agent executions",
        "",
        "| # | Agent | Status | Duration | Attempts | A2A task id |",
        "|---|---|---|---|---|---|",
    ]
    for a in e["agent_executions"]:
        lines.append(f"| {a['sequence']} | {AGENT_NAMES.get(a['agent_name'], a['agent_name'])} | {a['agent_status']} | "
                     f"{a['duration_seconds'] if a['duration_seconds'] is not None else '-'} s | {a['attempts']} | "
                     f"`{a['a2a_task_id'] or '-'}` |")
    lines += ["", "---", ""]
    for s in r["sections"]:
        lines += [s["markdown"].strip(), "", f"_Source: {AGENT_NAMES.get(s['source_agent'], s['source_agent'])}_", "", "---", ""]
    return "\n".join(lines)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("execution_id", help="execution id, or 'latest'")
    p.add_argument("--api", default="http://localhost:8080/api", help="platform API base URL")
    p.add_argument("--out", default="docs/samples", help="output directory")
    p.add_argument("--name", help="file name prefix (default: execution id)")
    args = p.parse_args()

    exec_id = args.execution_id
    if exec_id == "latest":
        items = get(args.api, "/executions?limit=1")["items"]
        if not items:
            print("No executions found", file=sys.stderr)
            return 1
        exec_id = items[0]["id"]
    e = get(args.api, f"/executions/{exec_id}")
    if not e.get("final_response"):
        print(f"Execution {exec_id} has no report (status {e['execution_status']})", file=sys.stderr)
        return 1

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    name = args.name or exec_id
    (out / f"{name}.execution.json").write_text(json.dumps(e, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / f"{name}.report.md").write_text(report_markdown(e), encoding="utf-8")
    print(f"{e['execution_status']}: wrote {out / (name + '.execution.json')} and {out / (name + '.report.md')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
