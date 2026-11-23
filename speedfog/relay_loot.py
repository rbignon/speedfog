"""Merge FogModWrapper's relay_loot.json into graph.json's relay block.

FogModWrapper reads what each boss gives from the final game params, so the
loot only exists after the build. It writes it to a side file, and this
module folds it into the graph's ``relay`` block (``relay.loot``) once the
build returns, so the seed ships a single description of the plugin.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from speedfog.constants import RELAY_LOOT_FLAG_BASE, RELAY_LOOT_FLAG_COUNT


class RelayLootError(Exception):
    """The relay loot cannot be merged into graph.json."""


def patch_graph_relay_loot(graph_path: Path, loot_path: Path) -> int:
    """Set ``relay.loot`` in graph.json from the side file, then delete it.

    Returns the number of loot entries merged.

    Raises:
        RelayLootError: the side file is missing or malformed, a received_flag
            falls outside the loot flag range, or the graph has no relay block.
    """
    if not loot_path.is_file():
        raise RelayLootError(
            f"{loot_path.name} not found: FogModWrapper did not write the relay loot"
        )
    try:
        loot: Any = json.loads(loot_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise RelayLootError(f"{loot_path.name} is not valid JSON: {e}") from e
    if not isinstance(loot, dict):
        raise RelayLootError(f"{loot_path.name} must be a JSON object")

    for key, entry in loot.items():
        flag = entry.get("received_flag") if isinstance(entry, dict) else None
        if (
            not isinstance(flag, int)
            or not RELAY_LOOT_FLAG_BASE
            <= flag
            < RELAY_LOOT_FLAG_BASE + RELAY_LOOT_FLAG_COUNT
        ):
            raise RelayLootError(
                f"relay loot {key}: received_flag {flag!r} is outside "
                f"[{RELAY_LOOT_FLAG_BASE}, {RELAY_LOOT_FLAG_BASE + RELAY_LOOT_FLAG_COUNT})"
            )

    with open(graph_path, encoding="utf-8") as f:
        graph: dict[str, Any] = json.load(f)
    relay = graph.get("relay")
    if not isinstance(relay, dict):
        raise RelayLootError(
            f"{graph_path.name} has no relay block to merge the loot into"
        )
    relay["loot"] = loot
    with open(graph_path, "w", encoding="utf-8") as f:
        json.dump(graph, f, indent=2)

    loot_path.unlink()
    return len(loot)
