"""Minimal A2A command-line client: fetch an Agent Card and send one message.

Usage (from the agents/ directory):
  python scripts/a2a_call.py http://localhost:9001 "Analyze the requirements for an HR chatbot using RAG"
  python scripts/a2a_call.py http://localhost:9002 "..." --context ctx.json   # upstream outputs as JSON
  python scripts/a2a_call.py http://localhost:9001 --card-only
Options:
  --wait N       keep retrying the Agent Card for up to N seconds (agent still starting)
  --json         print the structured output as JSON instead of Markdown
  --out FILE     also write {"agent_key": output} to FILE (handy for chaining agents)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
import uuid

import httpx
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.helpers import get_data_parts, new_data_part, new_text_part
from a2a.types import a2a_pb2 as a2a


async def _resolve_card(hc: httpx.AsyncClient, url: str, wait: float) -> a2a.AgentCard:
    deadline = time.monotonic() + wait
    while True:
        try:
            return await A2ACardResolver(hc, url).get_agent_card()
        except Exception:
            if time.monotonic() >= deadline:
                raise
            await asyncio.sleep(0.5)


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url")
    ap.add_argument("text", nargs="?", default="")
    ap.add_argument("--context", help="JSON file with upstream agent outputs")
    ap.add_argument("--wait", type=float, default=0)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--card-only", action="store_true")
    args = ap.parse_args()

    async with httpx.AsyncClient(timeout=180) as hc:
        card = await _resolve_card(hc, args.url, args.wait)
        iface = card.supported_interfaces[0]
        print(f"Agent Card : {card.name} v{card.version}", file=sys.stderr)
        print(f"Interface  : {iface.protocol_binding} {iface.url} (A2A {iface.protocol_version})", file=sys.stderr)
        print(f"Skills     : {', '.join(f'{s.id} ({s.name})' for s in card.skills)}", file=sys.stderr)
        if args.card_only:
            return 0
        if not args.text:
            ap.error("text is required unless --card-only")

        context = json.load(open(args.context, encoding="utf-8")) if args.context else {}
        msg = a2a.Message(
            role=a2a.Role.ROLE_USER,
            message_id=str(uuid.uuid4()),
            context_id=f"cli-{uuid.uuid4().hex[:8]}",
            parts=[new_text_part(args.text), new_data_part({"execution_id": "cli", "context": context})],
        )
        client = ClientFactory(ClientConfig(httpx_client=hc, streaming=False)).create(card)
        started = time.perf_counter()
        task = None
        async for resp in client.send_message(a2a.SendMessageRequest(message=msg)):
            if resp.HasField("task"):
                task = resp.task
        elapsed = time.perf_counter() - started
        if task is None:
            print("No task returned", file=sys.stderr)
            return 2
        print(f"Task       : {task.id} -> {a2a.TaskState.Name(task.status.state)} in {elapsed:.1f}s\n", file=sys.stderr)
        if task.status.state != a2a.TaskState.TASK_STATE_COMPLETED:
            print(" ".join(p.text for p in task.status.message.parts if p.HasField("text")), file=sys.stderr)
            return 1
        artifact = task.artifacts[0]
        data = get_data_parts(artifact.parts)[0]
        if args.out:
            context[data["agent"]] = data["output"]
            with open(args.out, "w", encoding="utf-8") as fh:
                json.dump(context, fh, indent=2)
        if args.json:
            print(json.dumps(data["output"], indent=2, ensure_ascii=False))
        else:
            print("\n".join(p.text for p in artifact.parts if p.HasField("text")))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
