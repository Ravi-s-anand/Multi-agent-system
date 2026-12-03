"""Run with: python -m architecture_agent  (from the agents/ directory)."""
from agent_common import serve

from .spec import SPEC

if __name__ == "__main__":
    serve(SPEC)
