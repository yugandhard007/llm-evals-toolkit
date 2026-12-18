"""Fail an unsafe change on refund tools, using a scripted store and no model calls."""
import sys
from pathlib import Path

from llm_evals.cli import main

if __name__ == "__main__":
    version = sys.argv[1] if len(sys.argv) == 2 else "v2"
    if version not in ("v1", "v2"):
        raise SystemExit("Choose v1 or v2")
    config = Path(__file__).with_name(f"refund_{version}.yaml")
    raise SystemExit(main(["run", str(config), "--fail-on-gate"]))
