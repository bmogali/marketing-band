#!/usr/bin/env python
"""Helper for cloud mode: list the agents to register on band.ai and validate
your agent_config.yaml.

Real registration happens in the band.ai console (https://app.band.ai): create
one agent per row below, then paste each agent's agent_id / api_key into
agent_config.yaml under the matching key.

Usage:
    python scripts/register_band_agents.py            # list + validate config
    python scripts/register_band_agents.py --check    # exit non-zero if invalid
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from marketing_band.agents.registry import AGENT_SPECS  # noqa: E402
from marketing_band.config import get_settings  # noqa: E402

# The orchestrator (campaign manager) also runs as a band agent in cloud mode.
ALL_KEYS = [s["key"] for s in AGENT_SPECS] + ["campaign_manager"]


def main() -> int:
    check = "--check" in sys.argv
    print("Agents to register on band.ai:\n")
    for spec in AGENT_SPECS:
        print(f"  • {spec['key']:18} {spec['role']:16} ({spec['framework']})")
    print(f"  • {'campaign_manager':18} {'orchestrator':16} (custom)\n")

    settings = get_settings()
    path = Path(settings.agent_config_path)
    if not path.exists():
        print(f"⚠  {path} not found. Copy agent_config.example.yaml -> "
              "agent_config.yaml and fill in credentials.")
        return 1 if check else 0

    import yaml

    data = yaml.safe_load(path.read_text()) or {}
    agents = data.get("agents", {})
    missing, placeholder = [], []
    for key in ALL_KEYS:
        entry = agents.get(key)
        if not entry:
            missing.append(key)
        elif "REPLACE_WITH" in str(entry.get("agent_id", "")) \
                or "REPLACE_WITH" in str(entry.get("api_key", "")):
            placeholder.append(key)

    if missing:
        print("❌ Missing config entries:", ", ".join(missing))
    if placeholder:
        print("⚠  Placeholder (unfilled) credentials:", ", ".join(placeholder))
    if not missing and not placeholder:
        print(f"✅ {path} looks complete for all {len(ALL_KEYS)} agents.")
        return 0
    return 1 if check else 0


if __name__ == "__main__":
    raise SystemExit(main())
